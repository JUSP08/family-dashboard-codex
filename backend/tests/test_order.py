from unittest.mock import patch
from unittest import TestCase
from datetime import date
from services import morning_briefing_service as m
def event(title,start=None):
 return dict(title=title,start=start,all_day=not start,sources=['Family'])
class Order(TestCase):
 def test_order(self):
  agenda=[event('Optional: Shop'),event('Dinner','2026-12-18T00:00:00Z'),event('Festival'),event('Trip (optional)','2026-12-17T08:00:00-05:00'),event('Breakfast','2026-12-17T07:45:00-05:00')]
  school=[event('Assembly'),event('School pickup','2026-12-17T15:00:00-05:00')]
  lines=m.schedule_lines(agenda,school,['Notice.'],{})
  for line,title in zip(lines,['Breakfast','School pickup','Dinner','Festival','Assembly','Notice','Trip','Shop'],strict=True):
   self.assertIn(title,line)
 def test_shortened(self):
  for n in [3,3200]:
   events=[event('Assembly'),event('X'*n),event('Family walk (optional)'),event('Optional: School trip'),event('Dinner','2026-12-17T19:00:00-05:00'),event('School pickup','2026-12-17T15:00:00-05:00')]
   with patch.object(m,'get_full_state',return_value={}),patch.object(m,'weather_for',return_value={'summary':'Sunny'}),patch.object(m,'calendar_for',return_value=(events,[],[])),patch.object(m,'get_bus_status',return_value=dict(connected=True,warnings=[],checked_at=1)),patch.object(m,'get_school_email',return_value={'items':[]}),patch.object(m,'sparkle_for',return_value={'speech':'Sparkle here.'}):
    speech=m.generate(date(2026,12,17))['speech']
    self.assertNotIn('School trip',speech)
    indexes=[speech.index(x) for x in ['School pickup','Dinner','Assembly','Family walk','Sparkle here']]
    self.assertEqual(indexes,sorted(indexes))
    self.assertLessEqual(len(speech),2800)
 def test_drill(self):
  profile={'children':[dict(name='Alex',school='Bethel High School'),dict(name='Jo',school='Johnson Elementary')]}
  events=[event('BHS morning bus drill \u2022 sneakers + pants if riding'),event('Johnson morning bus drill \u2022 sneakers + comfortable pants'),event('Johnson School: Bus evacuation drill')]
  lines=m.schedule_lines([],events,[],profile)
  self.assertEqual(len(lines),1)
  self.assertIn('Alex and Jo',lines[0])
  self.assertEqual(len(m.schedule_lines([],events,[],{})),3)
