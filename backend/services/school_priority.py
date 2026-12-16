"""Pure ranking. Only consume records already approved for family speech."""
import re
from datetime import date

def priority(text):
    if re.search(r'\b(drill|rescheduled|moved|cancell?ed|early dismissal|closed|no school|delayed|no late bus|pickup)\b', text, re.I):
        return 0
    if re.search(r'\b(rsvp|by tomorrow|due|deadline|assessment|quiz|homework|worksheet|assignment|workbook|permission)\b', text, re.I):
        return 1
    return 2

def allowed(row):
    if row.get('private_followup') is True or row.get('briefing_eligible') is False:
        return False
    if row.get('classification') not in (None, '', 'confirmed', 'general_interest'):
        return False
    return not any(re.search(r'^\s*(optional\b|if participating\b)|\b(IEP|504|medical|discipline|report card|grade report|diagnosis|password|concussion)\b|https?://|@', str(row.get(k,'')), re.I) for k in ('text','title'))

def upcoming_tasks(events, day):
    for e in events:
        if e.get('sourceKind')!='verified-school-task' or not allowed(e):
            continue
        if e.get('classification')!='confirmed' or e.get('briefing_eligible') is not True:
            continue
        try:
            when=date.fromisoformat(e['date'])
        except (KeyError, ValueError, TypeError):
            continue
        if (when-day).days==1 and priority(e['title'])==1:
            yield dict(e,text='Tomorrow: '+e['title']+'.')

def school_order(events):
    return sorted((e for e in events if allowed(e)),key=lambda e:priority(e['title']))

def email_order(items, day):
    selected={}
    for row in items:
        if not allowed(row) or not row.get('text'):
            continue
        title=row.get('title') or row['text']
        try:
            when=date.fromisoformat(row.get('date',day.isoformat()))
        except (TypeError,ValueError):
            continue
        offset=(when-day).days
        if offset<0 or offset>7:
            continue
        key=re.sub(r'\W+',' ',title.casefold()).strip()
        # Merge school-specific preparation repeats, never two schools or two dates.
        if re.search(r'\bdrill\b',title,re.I) and re.search(r'\bshoes\b',title,re.I) and re.search(r'\bpants\b',title,re.I):
            school=re.search(r'\b(Johnson|BMS|BHS|Berry|Rockwell)\b',title,re.I)
            if school:
                if re.fullmatch(r'(?:johnson|bhs|bms|berry|rockwell)(?: school)?: wear closed-toe(?:, flat non-slip)? shoes and (?:comfortable )?pants for the (?:bus )?drill[.!]?',title,re.I):
                    key=(school[1].lower(),'drill attire')
        if row.get('ongoing') and re.fullmatch(r'(?:[\w .]+:\s*)?bring (?:water and )?a (?:full |reusable )?water bottle[.!]?',title,re.I):
            key='water only'
            row={**row,'text':'Remember a full reusable water bottle.'}
        identity=(when,key)
        rank=priority(title)
        score=(3 if row.get('ongoing') else (0 if rank<2 and offset<=2 else 1 if offset==0 else 2),offset,rank)
        previous=selected.get(identity)
        if previous is None or len(row['text'])>len(previous[1]['text']):
            selected[identity]=(score,row)
    return [row for _,row in sorted(selected.values(),key=lambda pair:pair[0])]

def speech_limit(rows,day):
    urgent=0
    for r in rows:
        if r.get('ongoing') or priority(r.get('title') or r['text'])>1:
            break
        if (date.fromisoformat(r.get('date',day.isoformat()))-day).days>2:
            break
        urgent+=1
    return min(5,max(3,urgent))
