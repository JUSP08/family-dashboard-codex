"""Source-based morning briefing; schedule is opt-in and disabled by default."""
from __future__ import annotations
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, time as clock_time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from config import settings, PROJECT_ROOT
from services.state_service import get_full_state
from services.calendar_service import fetch_calendar_events
from services.bus_alert_service import get_bus_status
from services.home_assistant_service import _request
from services.school_email_service import get_school_email, start_school_email_worker
from services.sparkle_service import get_current_sparkle
from services.family_email_policy import local_settings, speaker_allowed, profile as family_profile
from services.bethel_hourly import weather_for
from services.family_speech import closing_for, unique_events, say_event, say_notices, spoken_date, queued_sparkle
from services.school_priority import email_order, school_order, upcoming_tasks, speech_limit

LOCAL = ZoneInfo('America/New_York')
ENABLED = os.getenv('MORNING_BRIEFING_ENABLED', 'false').lower() == 'true'
SCHEDULE = {'time':'07:30', 'days':['Monday','Tuesday','Wednesday','Thursday','Friday'],
            'timezone':'America/New_York','speaker':'All Speakers','enabled':ENABLED}
DB_PATH = Path(settings.sqlite_path).with_name('morning_briefing.db')
_lock = threading.Lock()
_started = False


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS briefings (day TEXT PRIMARY KEY, generated REAL, payload TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS deliveries (day TEXT PRIMARY KEY, attempted REAL, status TEXT)')
            yield db
    finally:
        db.close()


def next_weekday(now=None):
    now = now or datetime.now(LOCAL)
    day = now.date()
    if now.time() >= clock_time(7,30): day += timedelta(days=1)
    while day.weekday() >= 5: day += timedelta(days=1)
    return day


def calendar_for(day):
    state=get_full_state()
    start=datetime.combine(day,clock_time(),LOCAL)
    end=datetime.combine(day+timedelta(days=1),clock_time(),LOCAL)
    sources=[s for s in state.get('calendarSources',[]) if s.get('type')=='google_api']
    warnings=[]
    def fetch(source):
        try:
            data,status=fetch_calendar_events(source['id'],start.isoformat(),end.isoformat())
            if status != 200:return {**source,'items':[]},f"{source.get('label','Calendar')} could not be checked."
            warning=f"{source.get('label','Calendar')} has more events than the preview retrieved." if data.get('nextPageToken') else None
            return {**source,'items':data.get('items',[])},warning
        except Exception:return {**source,'items':[]},f"{source.get('label','Calendar')} could not be checked."
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(fetch,sources))
    if not sources: warnings.append('No connected calendar sources are configured.')
    warnings += [w for _,w in results if w]
    if family_profile():
        state['customEvents']=[e for e in state.get('customEvents',[]) if speaker_allowed(e) and (e.get('hermesOwner')!='school-email' or e.get('classification') in ('confirmed','general_interest'))]
    payload={'date':day.isoformat(),'sources':[s for s,_ in results],
             **{k:state.get(k,[]) for k in ('customEvents','hiddenEventIds','calendarFilters')}}
    try:
        process=subprocess.run(['node',str(PROJECT_ROOT/'ops/briefing-calendar-filter.mjs')],
            input=json.dumps(payload),capture_output=True,text=True,timeout=10,
            env={**os.environ,'TZ':'America/New_York'},check=True)
        events=json.loads(process.stdout)
    except Exception:
        events=[];warnings.append('Calendar filtering is unavailable; no schedule was inferred.')
    return events,warnings,[s.get('label','Calendar') for s in sources]


def spoken_event(event):
    if event['all_day']: return event['title']+'.'
    try:
        date=datetime.fromisoformat(event['start'].replace('Z','+00:00')).astimezone(LOCAL)
        label=date.strftime('%I:%M %p').lstrip('0')
    except (TypeError,ValueError):label='Time unspecified'
    return f"At {label}, {event['title']}."


def sparkle_for(day, now=None):
    now=now or datetime.now(LOCAL)
    if day != now.date():
        card=queued_sparkle(day,now)
        if card:
            return dict(available=True,pending=True,content=card,speech="Today's Sparkle: "+card)
        return {'available':False,'pending':True,'content':None,
                'speech':"The day's Sparkle will be selected that morning."}
    try:
        result=get_current_sparkle(today_key=day.isoformat())
        if result.get('success') and result.get('source')=='local' and result.get('content'):
            return {'available':True,'content':result['content'],
                    'speech':"Today's Sparkle: "+result['content']}
    except Exception:pass
    return {'available':False,'content':None,'speech':"Today's Sparkle is temporarily unavailable."}



def optional_event(e):
    return bool(e.get('optional') or re.search(
        r'^\s*(?:optional\b|\[optional\]|\(optional\))|(?:\s|^)(?:\[optional\]|\(optional\))\s*$',
        e.get('title',''),re.I))

def speech_order(e):
    from services.family_speech import clock
    start=None if e.get('all_day') else clock(e)
    return (optional_event(e),start is None,start.timestamp() if start else 0)

def schedule_lines(agenda,reminders,notices,profile):
    from services.family_speech import name_for
    # Calendar notices for the same drill arrive separately from the email reminders.
    school=list(reminders)
    titles=['BHS morning bus drill \u2022 sneakers + pants if riding',
            'Johnson morning bus drill \u2022 sneakers + comfortable pants',
            'Johnson School: Bus evacuation drill']
    drills={e['title']:e for e in school if e['title'] in titles and e.get('all_day')
            and not e.get('cancelled') and not optional_event(e)}
    if all(t in drills for t in titles[:2]):
        high=name_for(drills[titles[0]],profile,'Bethel High School')
        elem=name_for(drills[titles[1]],profile,'Johnson Elementary')
        if high and elem and high!=elem:
            line=(f"{high} and {elem}, you both have bus drills scheduled for this morning. "
                  "If you're riding the bus, wear comfortable pants and closed-toe shoes with flat, non-slip soles. "
                  f"{high}, yours depends on the weather.")
            school=[dict(e,combined_drill=line) if e is drills[titles[0]] else e
                    for e in school if e is drills[titles[0]] or e not in drills.values()]
    selected=sorted(agenda,key=speech_order)[:5]+sorted(school,key=speech_order)[:3]
    lines=[]
    optional=[]
    for e in sorted(selected,key=speech_order):
        line=e.get('combined_drill') or say_event(e,profile)
        (optional if optional_event(e) else lines).append(line)
    return lines+notices+optional


def generate(day):
    weather=weather_for(day)
    events,warnings,sources=calendar_for(day)
    reminders=[];agenda=[]
    for event in unique_events(events):
        if not speaker_allowed(event):continue
        school = re.search(r'\b(school|BHS|BMS|JES|RES|Johnson|Rockwell|Berry)\b',' '.join(event['sources'])+' '+event['title'],re.I)
        reminder = school and (event['all_day'] or re.search(r'\b(bring|wear|pack|permission|deadline|early dismissal|no school|closed)\b',event['title'],re.I))
        (reminders if reminder else agenda).append(event)
    reminders=school_order(reminders)
    bus=get_bus_status()
    bus_issue=not bus['connected'] or bool(bus['warnings'])
    bus_text=('Bus alerts need attention. '+ ' '.join(bus['warnings'][:2])) if bus_issue else 'Connected'
    profile=family_profile() or {}
    greeting=f"Good morning, {local_settings().get('greeting', 'family')}! It's {spoken_date(day)}."
    pieces=[greeting,weather.get('spoken') or weather['summary']]
    if warnings:pieces.append('Some calendar information is incomplete.')
    school_email=get_school_email(day)
    eligible=[i for i in school_email['items'] if speaker_allowed(i)]
    try:
        advance=list(upcoming_tasks(get_full_state().get('customEvents',[]),day))
    except Exception:
        advance=[]
        warnings.append('Upcoming assignments could not be checked.')
    spoken_items=email_order(eligible+advance,day)
    limit=speech_limit(spoken_items,day)
    notices=say_notices(spoken_items[:limit],day,profile)
    lines=schedule_lines(agenda,reminders,notices,profile)
    pieces.extend(lines)
    if bus_issue:pieces.append(bus_text)
    sparkle=sparkle_for(day)
    closing=closing_for(day)
    ending=sparkle['speech']+'\n\n'+closing
    pieces.append(ending)
    speech='\n\n'.join(pieces)
    if len(speech)>2800:
        pieces=[greeting,weather.get('spoken') or weather['summary']]
        if warnings:pieces.append('Some calendar information is incomplete.')
        if bus_issue:pieces.append(bus_text)
        for line in lines:
            if sum(map(len,pieces))+len(line)+len(ending)<2680:
                pieces.append(line)
        pieces.append(ending)
        speech='\n\n'.join(pieces)
    return {'date':day.isoformat(),'speech_version':8,'generated_at':time.time(),'weather':weather,'agenda':agenda,
            'school_reminders':reminders,'calendar_sources':sources,'warnings':warnings,
            'bus':{'checked_at':bus['checked_at'],'connected':bus['connected'],'warnings':bus['warnings'],'summary':bus_text},
            'speech':speech,'schedule':SCHEDULE,'school_email':school_email,'sparkle':sparkle,
            'school_note':'Calendar reminders and selected school, ParentSquare, PowerSchool and sportsYou notices. Hermes interprets emails through OpenRouter when configured as owner. Check source emails for details; attachments and private student reports are excluded.',
            'estimated_seconds':round(len(speech.split())/2.4)}


def get_briefing(date_text=None, force=False):
    now=datetime.now(LOCAL)
    default_day=now.date() if ENABLED and now.weekday()<5 and now.hour<12 else next_weekday(now)
    day=datetime.fromisoformat(date_text).date() if date_text else default_day
    if not now.date() <= day <= now.date()+timedelta(days=7): raise ValueError('Choose today or a date within the next seven days')
    with _lock:
        with connect() as db:
            row=db.execute('SELECT generated,payload FROM briefings WHERE day=?',(day.isoformat(),)).fetchone()
        if not force and row and time.time()-row['generated']<300 and json.loads(row['payload']).get('speech_version')==8:
            result=json.loads(row['payload']);result['schedule']=SCHEDULE;return with_delivery(result)
        result=generate(day)
        with connect() as db:
            db.execute('INSERT OR REPLACE INTO briefings VALUES (?,?,?)',(day.isoformat(),result['generated_at'],json.dumps(result)))
            db.execute('DELETE FROM briefings WHERE day < ?',((now.date()-timedelta(days=30)).isoformat(),))
        return with_delivery(result)


def with_delivery(result):
    with connect() as db:
        row=db.execute('SELECT status,attempted FROM deliveries WHERE day=?',(result['date'],)).fetchone()
    result['delivery']=dict(row) if row else None
    return result


def is_due(now):
    return ENABLED and now.weekday()<5 and now.hour==7 and 30<=now.minute<35


def deliver_due(now=None):
    now=now or datetime.now(LOCAL)
    if not is_due(now):return 'disabled_or_outside_window'
    day=now.date().isoformat()
    # Claim before any speech: restarts and uncertain responses never cause a duplicate.
    with connect() as db:
        if db.execute('SELECT day FROM deliveries WHERE day=?',(day,)).fetchone():return 'already_attempted'
        db.execute('INSERT INTO deliveries VALUES (?,?,?)',(day,time.time(),'preparing'))
    status='failed'
    try:
        briefing=get_briefing(day,force=True)
        if not is_due(datetime.now(LOCAL)):
            status='missed_window'
        elif get_bus_status().get('active'):
            status='skipped_for_bus_alert'
        else:
            # Avoid interrupting the higher-priority bus alert. Fixed target and fixed TTS provider.
            speaker=_request('GET','/api/states/media_player.all_speakers')
            if speaker.get('state') in ('playing','buffering','unavailable','unknown'):
                status='speaker_busy_or_unavailable'
            else:
                _request('POST','/api/services/tts/speak',{'entity_id':'tts.google_translate_en_com',
                    'media_player_entity_id':'media_player.all_speakers','message':briefing['speech'],'cache':False})
                status='speech_action_completed'
    except Exception: status='failed_or_unconfirmed'
    with connect() as db:db.execute('UPDATE deliveries SET status=? WHERE day=?',(status,day))
    return status


def start_morning_briefing():
    global _started
    start_school_email_worker()
    if _started or not ENABLED:return
    _started=True
    def loop():
        while True:
            try:deliver_due()
            except Exception:pass
            time.sleep(20)
    threading.Thread(target=loop,name='morning-briefing',daemon=True).start()
