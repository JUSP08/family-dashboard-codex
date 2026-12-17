"""Rules for interpreting repeated notices without collapsing distinct sessions."""
import re
from datetime import date, timedelta


def topic(title):
    text = title.lower()
    campus = re.search(r'\b(rockwell|johnson|berry|bhs|bms|bethel high school|bethel middle school)\b',text)
    if not campus or re.search(r'\b(cancel+ed|tentative|rescheduled|makeup|donat\w*|bring|wear|rsvp|class|grade|gr|visit|volunteer|camping|registration|deadline|tickets?)\b',text):
        return None
    school = {'bethel high school':'bhs','bethel middle school':'bms'}.get(campus[0],campus[0])
    for pattern,kind in [(r'spirit week','spirit'),(r'(?:pj|pajama) day','pajamas'),
                         (r'holiday shop(?:pe)?','shop'),(r'bus (?:evacuation )?drill','drill'),
                         (r'early dismissal|half day','dismissal'),
                         (r'winter chorus|winter sing.a.long','chorus')]:
        if re.search(r'\b(?:'+pattern+r')\b',text):
            return school,kind
    return None


def same_notice(a,b):
    key=topic(a['title'])
    if not key or key!=topic(b['title']) or a['date']!=b['date']:
        return False
    if a.get('children') and b.get('children') and set(a['children'])!=set(b['children']):
        return False
    return not any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('startTime','endTime','location'))


def workbook(message, profile, today):
    """Recover only explicit, unambiguous homeroom assignments from mixed digests."""
    text=message['text']
    if (message['source']!='parentsquare.com' or message.get('review_required')
            or not profile.get('review_preferences',{}).get('homework_in_briefing')):
        return
    for section in re.split(r'(?m)(?=^\d+\. )',text):
        grades=re.findall(r'\bGrade\s+(\d+)\s+Homeroom\b',section,re.I)
        if len(grades)!=1 or not re.search(r'\bhomework\b',section,re.I):
            continue
        children=[c for c in profile.get('children',[]) if str(c.get('grade'))==grades[0]]
        if len(children)!=1:
            continue
        child=children[0]
        campus=child.get('school','').split()
        if not campus or not re.search(r'\b'+re.escape(campus[0])+r'\b',message['subject']+' '+section,re.I):
            continue
        match=re.search(r'math(?:</u>)?[:\s*]+workbook[\s*]+pages\s+(\d{1,3})\s*(?:\+|and|&|–|-)\s*(\d{1,3})'
                        r'[^\n]{0,95}?return it to school by\s*\**(Monday|Tuesday|Wednesday|Thursday|Friday)\s+(\d{1,2})/(\d{1,2})\b',section,re.I)
        if not match or re.search(r'\b(optional|cancel+ed|postponed|no homework|instead)\b',section,re.I):
            continue
        first,last,weekday,month,day=match.groups()
        if int(last)!=int(first)+1:
            continue
        sent=date.fromisoformat(message['sent'][:10])
        for n in range(15):
            due=sent+timedelta(days=n)
            if due<today or (due.month,due.day)!=(int(month),int(day)) or due.strftime('%A').lower()!=weekday.lower():
                continue
            yield dict(title=f"{child['name']}, math workbook pages {first} and {last} are due. Tear them out and return them to school",
                       date=due.isoformat(),children=[child['name']],classification='confirmed',
                       source_id=message['id'],kind='reminder',evidence=match[0],ongoing=False)


def workbook_key(row):
    title=row.get('title','')
    match=re.search(r'\bworkbook\s+pages?\s+(\d+)\s*(?:and|&|\+|–|-)\s*(\d+)',title,re.I)
    if match and row.get('children'):
        return (row.get('date'),tuple(sorted(row['children'])),match.groups())


def logistics_as_start(title, start, evidence):
    """Hold match starts that actually describe setup, bus departure or weigh-in."""
    if not start or not re.search(r'\b(match|meet|tournament|duals?)\b',title,re.I):
        return False
    if re.search(r'\b(bus departure|setup only|weigh.in only)\b',title,re.I):
        return False
    hour,minute=map(int,start.split(':'))
    clock=rf'(?<![\d:])(?:{hour}|0?{hour%12 or 12})'+(rf':{minute:02}' if minute else r'(?::00)?')
    clock+=r'(?![\d:])\s*(?:[ap]\.?m\.?)?'
    task=r'\b(?:set\s*up|weigh[ -]?in|bus|depart(?:ure)?|arrival)\b'
    return bool(re.search(clock+r'[ \t:-]*'+task+'|'+task+r'[ \t:-]*(?:at )?'+clock,evidence,re.I))


def distinct_sessions(a,b):
    """Do not let fuzzy title matching combine different grades or teams."""
    def qualifiers(row):
        title=row['title'].lower()
        grades=re.search(r'\b(?:gr\.?|grades?)\s+(\d{1,2}(?:\s*(?:&|and|,)\s*\d{1,2})*)',title)
        team=re.search(r'\b(jv|junior varsity|varsity)\b',title)
        return (set(re.findall(r'\d+',grades[1])) if grades else set(),
                ('jv' if team[1]=='junior varsity' else team[1]) if team else '')
    return any(left and right and left!=right for left,right in zip(qualifiers(a),qualifiers(b)))
