import unittest
from unittest.mock import patch
from datetime import date,datetime
from services import morning_briefing_service as m
from services.family_speech import unique_events,say_event,say_item,natural,queued_sparkle
D=date(2026,12,16)
PROFILE={'children':[dict(name='Sam',school='Bethel High School',confirmed_activities=['wrestling']),dict(name='Alex',school='Bethel Middle School',confirmed_activities=['dance'])]}
def event(title,at='2026-12-17T00:00:00Z'):
    return dict(title=title,start=at,sources=['school'],all_day=False)
class Speech(unittest.TestCase):
    def test_concert(self):
        a=event('Bethel High School Winter Concert')
        b=event('BHS Winter Concert 6:00 PM','2026-12-16T19:00:00-05:00')
        rows=list(unique_events([b,a]))
        self.assertEqual(len(rows),1)
        self.assertIn('7 PM',say_event(rows[0],{}))
        self.assertNotIn('6:00',say_event(rows[0],{}))
        self.assertEqual(len(list(unique_events([a,dict(b,cancelled=True)]))),2)
        self.assertEqual(len(list(unique_events([a,dict(b,start="2026-12-16T23:00:00Z")]))),2)
    def test_names(self):
        self.assertIn('Alex, dance at Danceline starts',say_event(event('Alex @ Danceline'),PROFILE))
        self.assertIn("Sam, you've got wrestling",say_event(event('BHS Wrestling practice'),PROFILE))
        self.assertNotIn('Sam',say_event(event('BHS Wrestling practice'),{}))
        self.assertIn('Thursday, December 17th',natural('Due 2026-12-17'))
    def test_preview(self):
        with patch('services.sparkle_service._load_json_state',side_effect=[{'date':'2026-12-15'},{'source':'local','items':[{'content':'Next card'}]}]):
            self.assertEqual(queued_sparkle(D,datetime(2026,12,15)),'Next card')
    def test_no_housekeeping(self):
        for n in (1,4000):
            mail={'items':[dict(title=str(i),text='Notice '+str(i)) for i in range(6)],'warning':'Some school calendar changes need review in Hermes.'}
            with patch.object(m,'get_full_state',return_value={}),patch.object(m,'weather_for',return_value={'summary':'Sunny'}),patch.object(m,'calendar_for',return_value=([event('x'*n)],[],[])),patch.object(m,'get_bus_status',return_value=dict(connected=True,warnings=[],checked_at=1)),patch.object(m,'get_school_email',return_value=mail),patch.object(m,'sparkle_for',return_value={'speech':'Example sparkle.'}):
                result=m.generate(D)
                self.assertEqual(result['school_email']['warning'],mail['warning'])
                self.assertNotRegex(result['speech'],'Hermes|dashboard|monitoring is connected|approaching')
                self.assertLessEqual(len(result['speech']),2800)
                self.assertTrue(result['speech'].endswith('Example sparkle.\n\n'+m.closing_for(D)))
                self.assertEqual(result['speech'].count(m.closing_for(D)),1)
    def test_daily_closing(self):
        from datetime import timedelta
        from services.family_speech import MORNING_CLOSINGS
        n=len(MORNING_CLOSINGS)
        self.assertGreaterEqual(n,60)
        days=[D+timedelta(days=i) for i in range(n)]
        lines=[m.closing_for(day) for day in days]
        self.assertEqual(len(set(lines)),n)
        self.assertTrue(all(line.strip() and len(line)<200 for line in lines))
        self.assertEqual(lines,[m.closing_for(day) for day in days])
        self.assertEqual(lines[0],m.closing_for(D+timedelta(days=n)))
        self.assertNotEqual(lines[-1],lines[0])
    def test_drills(self):
        from services.family_speech import say_notices,HIGH_DRILL,JOHNSON_DRILL
        profile=dict(children=PROFILE['children']+[dict(name='Jo',school='Johnson Elementary')])
        a=dict(title=HIGH_DRILL,date='2026-12-17')
        b=dict(title=JOHNSON_DRILL,date=a['date'])
        for rows in ([a,b],[b,a]):
            line,=say_notices(rows,D,profile)
            self.assertIn('Sam and Jo',line)
            self.assertIn('tomorrow',line)
            self.assertIn('closed-toe shoes with flat, non-slip soles',line)
            self.assertIn('Sam, yours is in the morning if the weather',line)
    def test_separate_drills(self):
        from services.family_speech import say_notices,HIGH_DRILL,JOHNSON_DRILL
        profile=dict(children=PROFILE['children']+[dict(name='Jo',school='Johnson Elementary')])
        a=dict(title=HIGH_DRILL,date='2026-12-17')
        b=dict(title=JOHNSON_DRILL,date=a['date'])
        for rows,p in [([a],profile),([a,b],{}),([a,dict(b,date='2026-12-18')],profile),([a,dict(b,cancelled=True)],profile)]:
            self.assertEqual(say_notices(rows,D,p),[say_item(r,D,p) for r in rows])
