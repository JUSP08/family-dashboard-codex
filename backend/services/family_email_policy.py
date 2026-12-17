"""Explicit family preferences for school interpretation; no network or device writes."""
import json,re
from pathlib import Path
from datetime import datetime,timedelta
PROFILE_PATH=Path.home()/'.config/family-dashboard-school-email/family-profile.json'
def local_settings():
    path=PROFILE_PATH.with_name('dashboard-settings.json')
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

def profile():
    if not PROFILE_PATH.exists():return None
    return json.loads(PROFILE_PATH.read_text())

def dismissed_reason(item):
    rules=(profile() or {}).get('review_preferences',{})
    title=item.get('title','').lower()
    subject=item.get('source_subject',item.get('subject','')).lower()
    received=item.get('source_received',item.get('sent',''))[:10]
    cutoff=rules.get('completed_through','')
    if not cutoff or not received:return None
    school_year_end=str(int(cutoff[:4])+(int(cutoff[5:7])>=7))+'-06-30'
    if received<=school_year_end and rules.get('omit_bms_yearbooks') and re.search(r'yearbook|recognition.ad',title) and re.search(r'\bbms\b|middle school',title+' '+subject):
        return 'User declined these yearbook and recognition-ad reminders.'
    if received>cutoff:return None
    if rules.get('wrestling_registration_complete') and 'wrestling' in title+' '+subject and re.search(r'sign.up|registration|physical|eligibility',title):
        return 'User confirmed wrestling registration and eligibility paperwork are complete.'
    if rules.get(local_settings().get('soccer_key')) and 'u15 bethel girls' in title+' '+subject:
        return 'User confirmed soccer season and all follow-up obligations are complete.'
    if rules.get(local_settings().get('musical_key')) and re.search(r'high school musical|\bhsm\b|\bbms musical\b',title+' '+subject):
        return 'User confirmed musical production and all follow-up obligations are complete.'
    return None

def outcome_override(source_id):
    return (profile() or {}).get('message_resolutions',{}).get(source_id)

def reminder_order(item):
    homework=bool(re.search(r'homework|workbook|assignment',item.get('title',''),re.I))
    return (item['date'],not homework,item.get('ongoing',False))
def evidence_excerpt(evidence,text):
    if not isinstance(evidence,str) or len(evidence)<20:raise ValueError('Missing evidence')
    if evidence in text:return evidence
    # Accept whitespace differences only; persist the actual original source span.
    parts=re.split(r'\s+',evidence.strip())
    match=re.search(r'\s+'.join(re.escape(p) for p in parts),text)
    if not match:raise ValueError('Unsupported evidence')
    return match[0]
def instructions():
    p=profile()
    if not p:return ''
    policy=local_settings().get('school_instructions',
        "Classify each item as confirmed, optional or general_interest. Include children and ongoing. "
        "Require explicit evidence of participation. Leave uncertain cases for review. ")
    return policy+json.dumps(p)

def validate_metadata(item,source,today):
    p=profile()
    if not p:return {}
    category=item.get('classification');children=item.get('children',[])
    assert category in ('confirmed','optional','general_interest')
    known={c['name']:c for c in p['children']}
    assert isinstance(children,list) and all(c in known for c in children)
    title=item['title'].lower();body=(title+' '+source['subject']).lower()
    settings=local_settings()
    if category=='confirmed':
        assert children
        for child in children:
            activities=known[child]['confirmed_activities']
            rules=p.get('review_preferences',{})
            homework=rules.get('homework_in_briefing') and item['kind']=='reminder' and re.search(r'homework|workbook|assignment',body)
            football=child==settings.get('football_child') and rules.get(settings.get('football_key')) and 'football' in body and re.search(r'banquet|equipment|locker|clean.?out|return',body) and not re.search(r'practice|lifting|workout',title)
            # Published school-wide midterms are not extracurricular enrollment.
            midterms = (item.get('kind')=='event' and 'midterm exams' in title
                        and known[child].get('school')=='Bethel High School'
                        and re.search(r'\b(?:bhs|bethel high school)\b',source['subject'],re.I)
                        and re.search(r'\bmidterm exams\b',item.get('evidence',''),re.I))
            assert homework or midterms or football or any(re.search(r'\b'+re.escape(a)+r'\w*',body) for a in activities if a!='play') or (child==settings.get('play_child') and 'johnson' in body and 'play' in body)
    assert not (settings.get('play_child') in children and ('bms musical' in body or 'high school musical' in body))
    ongoing=item.get('ongoing') is True
    assert not ongoing or (category=='general_interest' and item['kind']=='reminder')
    expires=(datetime.fromisoformat(source['sent']).date()+timedelta(days=14)).isoformat() if ongoing else None
    if ongoing:assert expires>=today.isoformat()
    private=bool(re.search(r'college board|security incident',body))
    volunteer=bool(re.search(r'volunteer|donation|toy drive|food drive',title))
    if p.get('review_preferences',{}).get('volunteer_optional') and volunteer:
        category='optional'
    return {'classification':category,'children':children,'briefing_eligible':not private and category in ('confirmed','general_interest'),'ongoing':ongoing,'expires':expires,'private_followup':private}
def speaker_allowed(item):
    if re.match(r'^\s*(optional\b|if participating\b)',item.get('title',item.get('text','')),re.I):return False
    return item.get('briefing_eligible',True) is not False
