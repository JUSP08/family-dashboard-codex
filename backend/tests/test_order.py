from datetime import date
from unittest import TestCase
from services.school_brief import school_lines
from services.family_speech import HIGH_DRILL, JOHNSON_DRILL

DAY = date(2026,12,17)

def event(title, n=17, **extra):
    return dict(title=title, date=f'2026-12-{n}', sources=['Family'], all_day=True, **extra)


class Order(TestCase):
    def test_order_and_scope(self):
        events = [event('JES field trip'),event('BMS quiz',18),event('BHS practice'),
                  event('BOE Meeting',20),event('Board of Education meeting'),
                  event('School budget discussion'),event('Dinner'),event('BMS optional trip'),
                  event('BMS homework due',private_followup=True),event('BHS quiz',briefing_eligible=False)]
        events[4].update(sources=['BHS Calendar'],all_day=False,start='2026-12-17T17:00:00Z')
        lines=school_lines(events,[],DAY,{})
        self.assertEqual(len(lines),3)
        for line,title in zip(lines,['BHS practice','BMS quiz','JES field trip']):
            self.assertIn(title,line)

    def test_three_school_days_after_today(self):
        events=[event('BHS assignment due',17),event('School closed',21),
                event('BMS exam',22),event('BMS concert',22),event('BHS quiz',24)]
        mail=[event('JES RSVP',23),event('BMS exam',22),event('BHS assignment due',17)]
        lines=school_lines(events,mail,DAY,{})
        self.assertEqual(len(lines),3)
        self.assertIn('assignment',lines[0])
        self.assertIn('Tuesday',lines[1])
        self.assertIn('Wednesday',lines[2])

    def test_drill(self):
        profile={'children':[dict(name='Alex',school='Bethel High School'),dict(name='Jo',school='Johnson Elementary')]}
        events=[event('BHS morning bus drill'),event('Johnson morning bus drill'),event('Johnson School: Bus evacuation drill')]
        attire=event('Johnson School: Wear closed-toe shoes and comfortable pants for the drill')
        lines=school_lines(events,[event(HIGH_DRILL),event(JOHNSON_DRILL),attire],DAY,profile)
        self.assertEqual(len(school_lines([], [attire],DAY,profile)),1)
        self.assertEqual(len(school_lines([events[0]], [attire],DAY,profile)),2)
        self.assertEqual(len(lines),1)
        self.assertIn('Alex and Jo',lines[0])
        self.assertIn('weather',lines[0])
        self.assertIn('non-slip',lines[0])

    def test_wrestling_conflict(self):
        rows=[dict(event(title),start=f'2026-12-17T14:{minute}:00-05:00',all_day=False)
              for title,minute in [('BHS Wrestling home meet',25),('BHS Wrestling match vs. Sample',45)]]
        line,=school_lines(rows,[],DAY,{})
        self.assertIn('2:25 PM and 2:45 PM',line)
        self.assertIn('Confirm',line)

    def test_deadlines_survive_routine_activity_limit(self):
        events=[event(f'BHS assembly {i}') for i in range(60)]
        lines=school_lines(events,[event('JES permission slip due',22)],DAY,{})
        self.assertIn('permission slip',lines[-1])
        self.assertLessEqual(len(' '.join(lines).split()),115)

    def test_group_by_child_before_due_date(self):
        profile = {'children': [
            dict(name='Sam', school='Bethel High School', grade=11),
            dict(name='Alex', school='Bethel Middle School', grade=8),
            dict(name='Pat', school='Bethel Middle School', grade=7),
            dict(name='Jo', school='Johnson Elementary', grade=5),
            dict(name='Lee', school='Rockwell Elementary', grade=2),
        ]}
        events = [event('RES field trip'),event('BMS quiz',children=['Pat']),
                  event('BMS 8th grade worksheet due',21),event('BHS practice'),
                  event('JES permission slip due',22),event('BMS exam',18,children=['Alex'])]
        lines = school_lines(events,[event('Alex, homework due today')],DAY,profile)
        expected = ['practice','homework','exam','worksheet','quiz','permission slip','field trip']
        self.assertEqual(len(lines),5)
        self.assertEqual(lines[1].count('Alex'),1)
        self.assertTrue(all(word in lines[1] for word in ['homework','exam','worksheet']))
        speech=' '.join(lines)
        positions=[speech.index(word) for word in expected]
        self.assertEqual(positions,sorted(positions))

    def test_one_address_across_calendar_and_mail(self):
        profile={'children':[dict(name='Sam',school='Rockwell Elementary',grade=1)]}
        homework=event('Sam, math workbook pages 15 and 16 are due. Return them to school.',
                       children=['Sam'],schoolTask=True)
        outfit=event('Rockwell: Dress like a snowperson for Frosty Friday',children=['Sam'])
        line,=school_lines([homework],[outfit],DAY,profile)
        self.assertEqual(line,'Sam, math workbook pages 15 and 16 are due. Return them to school. Dress like a snowperson for Frosty Friday.')

    def test_future_dates_and_shared_announcements(self):
        profile={'children':[dict(name='Sam',school='Bethel Middle School',grade=8),
                             dict(name='Jo',school='Bethel Middle School',grade=6)]}
        rows=[event('Bring sneakers',children=['Sam']),event('quiz due',18,children=['Sam']),
              event('Sam and Jo, bring lunch',children=['Sam','Jo']),
              event('Jo, pack gloves',children=['Jo'])]
        lines=school_lines([],rows,DAY,profile)
        self.assertIn('Sam, Bring sneakers. Tomorrow, quiz due.',lines)
        self.assertIn('Sam and Jo, bring lunch.',lines)
        self.assertIn('Jo, pack gloves.',lines)

    def test_adults_after_all_children_even_when_rsvp_names_an_older_child(self):
        profile={'children':[dict(name='Max',school='Bethel High School',grade=10),
                             dict(name='Pat',school='Bethel Middle School',grade=6),
                             dict(name='Jo',school='Johnson Elementary',grade=4),
                             dict(name='Sam',school='Rockwell Elementary',grade=1)]}
        rows=[event('BHS Parents, RSVP for practice',18),
              event('Johnson School: RSVP for Winter Chorus Concert by Dec 18',18,children=['Jo']),
              event('Rockwell: Dress like a snowperson for Frosty Friday',18,children=['Sam']),
              event('Pat, remind your parents to pack lunch',18,children=['Pat']),
              event('Max, bring sneakers',18,children=['Max'])]
        homework=event('Sam, math workbook pages 15 and 16 are due.',18,children=['Sam'],schoolTask=True)
        lines=school_lines([homework],rows,date(2026,12,18),profile)
        self.assertEqual(len(lines),5)
        self.assertTrue(lines[0].startswith('Max,'))
        self.assertTrue(lines[1].startswith('Pat,'))
        self.assertEqual(lines[2].count('Sam'),1)
        self.assertIn('workbook',lines[2])
        self.assertIn('Frosty Friday',lines[2])
        self.assertIn('Parents',lines[3])
        self.assertIn("Jo's winter chorus concert",lines[4])
