import unittest
from datetime import date
from services.school_priority import email_order, school_order, upcoming_tasks
day=date(2026,12,16)
def row(title,n=16,**extra):
    return dict(date=f'2026-12-{n}',title=title,text=title,**extra)
class Ranking(unittest.TestCase):
    def test_deadlines(self):
        a=[row('Bring a full water bottle',ongoing=True),row('Concert RSVP',18),row('Worksheet due',17),row('Bus drill',17)]
        self.assertEqual([r['title'] for r in email_order(a,day)][:3],['Bus drill','Worksheet due','Concert RSVP'])
    def test_water(self):
        a=[row('BMS: Bring a full water bottle',ongoing=True),row('Bring water and a reusable water bottle',ongoing=True),row('Bring gloves and water',ongoing=True)]
        self.assertEqual(len(email_order(a,day)),2)
    def test_scope(self):
        a=row('Johnson School: Wear closed-toe shoes and comfortable pants for the drill')
        b=row('Johnson School: Wear closed-toe, flat non-slip shoes and pants for the bus drill')
        c=row('BMS: Wear closed-toe shoes and comfortable pants for the drill')
        self.assertEqual(len(email_order([a,b,c,dict(b,date='2026-12-17')],day)),3)
    def test_privacy(self):
        for r in [row('Optional: dance'),row('test',briefing_eligible=False),row('test',private_followup=True),row('test',classification='optional'),row('medical note'),row('IEP meeting')]:
            self.assertFalse(email_order([r],day))
            self.assertFalse(school_order([r]))
    def test_dates(self):
        self.assertEqual(email_order([row('Past',15),row('Future',25)],day),[])
    def test_tomorrow(self):
        a=row('Worksheet due',17,sourceKind='verified-school-task',classification='confirmed',briefing_eligible=True)
        self.assertEqual(len(list(upcoming_tasks([a],day))),1)
        self.assertEqual(list(upcoming_tasks([a],date(2026,12,17))),[])
    def test_agenda(self):
        self.assertEqual(school_order([row('regular'),row('assessment'),row('school closed')])[0]['title'],'school closed')
    def test_urgent_four(self):
        from services.school_priority import speech_limit
        rows=[row('Bus drill',17),row('BHS drill',17),row('Homework due',17),row('RSVP',18),row('Water',16)]
        self.assertEqual(speech_limit(rows,day),4)
        self.assertEqual(speech_limit(rows*2,day),4)
        self.assertEqual(speech_limit([row('drill')]*8,day),5)
