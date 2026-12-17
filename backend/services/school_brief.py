"""Select school-only speech without changing calendar entries or delivery state."""
import re
from datetime import date, timedelta
from services.family_email_policy import speaker_allowed
from services.family_speech import clock, name_for, natural, say_event, say_item, unique_events
from services.school_priority import allowed

WINDOW = 21
LEVELS = (r'BHS|high school', r'BMS|middle school',
          r'JES|RES|BES|Johnson|Rockwell|Berry|elementary')
SKIP = re.compile(r'\b(BOE|board of (?:education|ed)|school board|budget|tentative|optional|'
                  r'if participating|committee meeting|board meeting)\b', re.I)
DUE = re.compile(r'\b(due(?! to )|deadline|RSVP|assessment|quiz|test|exam|homework|assignment|'
                 r'worksheet|permission slip|submit|turn in|register by|sign up by|return by|pay by|complete by|forms? by)\b', re.I)
CLOSED = re.compile(r'\b(no school|schools? (?:is |are )?closed|no classes|no students|'
                    r'(?:winter|spring|holiday|thanksgiving|february|april) (?:break|recess|vacation))\b', re.I)
ACTION = re.compile(r'\b(bring|wear|dress|pack|pickup|pick up|drill|delayed|delay|early dismissal|'
                    r'half day|no late bus|cancelled|canceled|rescheduled|concert|match|meet|'
                    r'game|practice|rehearsal|field trip|assembly|performance|competition)\b', re.I)


def level(row, profile):
    schools = ' '.join(p.get('school','') for p in profile.get('children',[])
                       if p.get('name') in (row.get('children') or []))
    for field in (row['title'], row.get('school') or '', schools, ' '.join(row.get('sources',[]))):
        for i, pattern in enumerate(LEVELS):
            if re.search(r'\b(?:'+pattern+r')\b',field,re.I):
                return i
    return 3


def child_order(row, line, profile):
    """Use the private profile order. Unassigned school notices follow individual ones."""
    children = profile.get('children', [])
    names = row.get('children') or []
    text = row.get('title', '') + ' ' + line
    for i, child in enumerate(children):
        name = child.get('name')
        if name and (name in names or re.search(r'\b'+re.escape(name)+r'\b', text, re.I)):
            return i
    grades = re.findall(r'\bgrades?\s+(\d{1,2})\b|\b(\d{1,2})(?:st|nd|rd|th)[ -]grade\b', text, re.I)
    targets = {a or b for a,b in grades}
    for i, child in enumerate(children):
        if str(child.get('grade')) in targets:
            return i
    context = ' '.join([text, row.get('school') or '', *row.get('sources',[])])
    for alias, campus in [('JES','Johnson'),('RES','Rockwell'),('BES','Berry')]:
        if re.search(r'\b(?:'+alias+'|'+campus+r')\b',context,re.I):
            return next((i for i,c in enumerate(children)
                         if campus.casefold() in c.get('school','').casefold()),len(children))
    return len(children)


def horizon(day, closed):
    remaining = 3
    for offset in range(1,WINDOW):
        when = day + timedelta(days=offset)
        if when.weekday()<5 and when not in closed:
            remaining -= 1
            if not remaining:
                break
    return when


def render(row, when, day, profile):
    title = row['title']
    if when == day and not row['mail']:
        return say_event(row,profile)
    label = 'today' if when == day else 'tomorrow' if (when-day).days == 1 else when.strftime('%A, %B ')+str(when.day)
    item = dict(row, text=title, date=when.isoformat())
    line = say_item(item,day,profile)
    if when != day and natural(title) in line and not re.search(
            r'\b(?:tomorrow|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d+)\b',line,re.I):
        line = label[0].upper()+label[1:] + ', ' + line
    return line


def combine_announcements(entries, profile):
    """Combine personal reminders after ranking, preserving shared and adult notices."""
    children = profile.get('children', [])
    blocks = []
    personal = {}
    adults = []
    for index, line, recipients in entries:
        # An adult reminder may name a child or school without addressing the child.
        if re.search(r'\b(?:grown[ -]?ups|parents|guardians|adults)\b',line,re.I) and not re.search(
                r'\b(?:ask|tell|remind|have) (?:a |your )?(?:parents?|guardians?|adults?)\b',line,re.I):
            adults.append(line)
            continue
        named = [c['name'] for c in children if c.get('name') and
                 re.search(r'\b'+re.escape(c['name'])+r'\b',line,re.I)]
        if index >= len(children) or len(set(named).union(recipients)) > 1:
            blocks.append((None,[line]))
            continue
        child = children[index]
        name = child.get('name')
        if not name:
            blocks.append((None,[line]))
            continue
        # Strip a direct address only, never a name used as part of the event.
        address = (r'^((?:Tomorrow|Today|\w+day, \w+ \d{1,2}), )?'
                   +re.escape(name)+r'\s*[:,]\s*')
        body = re.sub(address,r'\1',line,flags=re.I)
        if named and body == line:
            blocks.append((None,[line]))
            continue
        if index not in personal:
            personal[index] = []
            blocks.append((child,personal[index]))
        personal[index].append((line,body))

    lines = []
    for child,parts in blocks:
        if child is None or len(parts)==1:
            lines.append(parts[0] if child is None else parts[0][0])
            continue
        sentences = []
        for _,body in parts:
            campus = child.get('school','').split()
            if campus:
                body = re.sub(r'^'+re.escape(campus[0])+r'(?: School)?:\s*(?=dress|wear|bring|pack)',
                              '',body,flags=re.I)
            if body and body.casefold() not in {s.casefold() for s in sentences}:
                sentences.append(body[:1].upper()+body[1:] if sentences else body)
        if sentences:
            lines.append(child['name']+', '+' '.join(sentences))
    return lines + adults


def school_lines(events, mail, day, profile):
    rows = []
    closures = set()
    for is_mail, items in ((False,unique_events(events)),(True,mail)):
        for raw in items:
            title = (raw.get('title') or raw.get('text') or '').strip()
            row = dict(raw,title=title,mail=is_mail)
            if (not title or len(title)>300 or not allowed(row) or not speaker_allowed(row) or row.get('optional')
                    or SKIP.search(title) or SKIP.search(row.get('text',''))):
                continue
            try:
                when = date.fromisoformat(row.get('date',day.isoformat()))
            except (TypeError,ValueError):
                continue
            group = level(row,profile)
            # Imported school calendars list separate concert sessions for each grade.
            session = re.match(r'^(?:GR|Grades?)\.?\s+(\d{1,2}(?:\s*(?:&|and|,)\s*\d{1,2})*)\s+.*concert\b',title,re.I)
            if session and group==2 and 'JES Calendar' in row.get('sources',[]):
                enrolled = [c for c in profile.get('children',[]) if c.get('school')=='Johnson Elementary']
                grades = set(re.findall(r'\d+',session[1]))
                matching = [c['name'] for c in enrolled if str(c.get('grade')) in grades]
                if enrolled and not matching:
                    continue
                if matching:
                    row['children']=matching
                    row['title']='Johnson School '+title[session.end(1):].strip()
            if group == 3 and not (is_mail or row.get('schoolTask') or re.search(
                    r'\b(schools?|district|BPS)\b',title+' '+' '.join(row.get('sources',[])),re.I)):
                continue
            if group == 3:
                index = child_order(row,'',profile)
                children = profile.get('children',[])
                if index < len(children):
                    group = level({'title':children[index].get('school','')},profile)
            if CLOSED.search(title) and not row.get('cancelled'):
                closures.add(when)
            if not row.get('continuation') or CLOSED.search(title):
                rows.append((group,when,row))

    last = horizon(day,closures)
    selected = {}
    positions = {}
    recipients = {}
    drills = {}
    wrestling = []
    johnson_bus = any(
        when == day and not row.get('cancelled') and
        re.search(r'\bJohnson\b.*\bbus (?:evacuation )?drill\b',row['title'],re.I)
        for _,when,row in rows
    )
    for group,when,row in rows:
        title = row['title']
        due = DUE.search(title) or row.get('schoolTask')
        if not day <= when <= last or (when != day and not due):
            continue
        if row.get('ongoing') and not due:
            continue
        timed = not row.get('all_day',True) and clock(row)
        if not (due or timed or ACTION.search(title) or CLOSED.search(title)):
            continue
        if not row.get('cancelled') and not re.search(r'cancel+ed|rescheduled',title,re.I) and when == day:
            if johnson_bus and re.fullmatch(
                    r'Johnson(?: School)?: wear closed-toe(?:, flat non-slip)? shoes and '
                    r'(?:comfortable )?pants for the drill[.!]?',title,re.I):
                continue
            if re.search(r'\bbus (?:evacuation )?drill\b',title,re.I) and group in (0,2) and re.search(r'\b(BHS|Johnson)\b',title,re.I):
                drills.setdefault(group,[]).append(row)
                continue
            if timed and re.fullmatch(r'BHS wrestling (?:home meet|match vs\.? .+)',title,re.I):
                wrestling.append(row)
                continue
        key = re.sub(r'\W+',' ',title.casefold()).strip()
        key = re.sub(r'^reminder ', '',key)
        key = re.sub(r'^(?:bethel )?(?:high school|middle school|bhs|bms) ','',key)
        key = re.sub(r'^(?:reminder|remember to) ','',key)
        key = re.sub(r'\s+(?:today|tomorrow)$','',key)
        if group == 2:
            site = re.search(r'\b(Johnson|JES|Rockwell|RES|Berry|BES)\b', title+' '+' '.join(row.get('sources',[])),re.I)
            if site:
                campus = {'jes':'johnson','res':'rockwell','bes':'berry'}.get(site[0].lower(),site[0].lower())
                key = campus+' '+re.sub(r'^(johnson|jes|rockwell|res|berry|bes) (?:school )?', '',key)
        identity = (group,when,key,bool(row.get('cancelled')))
        line = render(row,when,day,profile)
        urgent = due or CLOSED.search(title) or row.get('cancelled') or re.search(
            r'\b(drill|early dismissal|delay|delayed|no late bus|cancel+ed)\b',title,re.I)
        rank = 0 if urgent else 1 if timed else 2
        positions[identity] = min(positions.get(identity,len(profile.get("children",[]))), child_order(row,line,profile))
        recipients.setdefault(identity,set()).update(row.get('children') or [])
        previous = selected.get(identity)
        if previous and previous[2] and timed and previous[2]!=timed:
            line = natural(title)+'. Check the calendar for conflicting times.'
        elif previous and (previous[2] or not timed):
            continue
        selected[identity] = (rank,line,timed)

    if drills:
        labels = []
        for group in sorted(drills):
            school = 'Bethel High School' if group == 0 else 'Johnson Elementary'
            labels.append(name_for(drills[group][0],profile,school) or school)
        line = ' and '.join(labels)+', bus drill today. If riding, wear comfortable pants and closed-toe, flat, non-slip shoes.'
        if any('weather' in r['title'].lower() for r in drills.get(0,[])):
            line += ' The high school drill depends on weather.'
        positions['drill'] = child_order(drills[min(drills)][0],line,profile)
        selected['drill'] = (0,line,None)
    if wrestling:
        times = sorted(set(clock(r) for r in wrestling))
        if len(times)>1:
            labels = ' and '.join(t.strftime('%I:%M %p').lstrip('0') for t in times)
            line = f'BHS wrestling lists {labels}. Confirm the start time.'
        else:
            line = say_event(max(wrestling,key=lambda r:len(r['title'])),profile)
        positions['wrestling'] = child_order(wrestling[0],line,profile)
        selected['wrestling'] = (1,line,times[0])

    def order(key):
        group,when = key[:2] if isinstance(key,tuple) else (min(drills) if key=='drill' else 0,day)
        rank,_,start = selected[key]
        return group,positions[key],when,rank,start.timestamp() if start else 0

    # Reserve space for deadlines and safety items before routine activities.
    budget = 115 - sum(len(line.split()) for rank,line,_ in selected.values() if rank==0)
    entries = []
    seen = set()
    for key in sorted(selected,key=order):
        rank,line,_ = selected[key]
        if rank:
            if len(line.split())>budget:
                continue
            budget -= len(line.split())
        if line not in seen:
            entries.append((positions[key],line,recipients.get(key,())))
            seen.add(line)
    return combine_announcements(entries,profile)
