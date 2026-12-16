import unittest
from unittest.mock import patch
from datetime import date
from services import family_email_policy as f
from services import hermes_school_service as h

P={'children':[{'name':'Sam','confirmed_activities':['wrestling']},{'name':'Alex','confirmed_activities':['dance']},{'name':'Jo','confirmed_activities':['play']},{'name':'Riley','confirmed_activities':[]},{'name':'Morgan','confirmed_activities':[]}]}
class FamilyPolicyTests(unittest.TestCase):
 def test_partially_rejected_email_stays_in_review(self):
  message={'id':'x','subject':'School digest','source':'parentsquare.com','sent':'2026-12-02T12:00:00-05:00','text':'School notices'}
  result=h.outcomes_for({'items':[{'source_id':'x'},{'source_id':'x'}],'dispositions':[{'source_id':'x','status':'extracted'}]},[message],[{'source_id':'x'}])
  self.assertEqual(result['x']['status'],'needs_review')
 def test_source_whitespace_only(self):
  text='Time:\u00a03:00–4:30 p.m.\r\nPlease arrange pickup.'
  self.assertEqual(f.evidence_excerpt('Time: 3:00–4:30 p.m. Please arrange pickup.',text),text)
  with self.assertRaises(ValueError):f.evidence_excerpt('Time: 4:00–5:30 p.m. Please arrange pickup.',text)
 def test_confirmed_scope(self):
  with patch.object(f,'profile',return_value=P):
   source={'sent':'2026-12-02T12:00:00-05:00','subject':'BHS Wrestling'}
   self.assertTrue(f.validate_metadata({'title':'Sam wrestling','classification':'confirmed','children':['Sam']},source,date(2026,12,2))['briefing_eligible'])
   for child,title in [('Riley','Wrestling'),('Sam','Football'),('Jo','BMS Musical')]:
    with self.assertRaises(AssertionError):f.validate_metadata({'title':title,'classification':'confirmed','children':[child]},dict(source,subject=title),date(2026,12,2))
 def test_optional_calendar_not_speech(self):
  source={'id':'x','sent':'2026-12-02T12:00:00-05:00','subject':'BMS Spelling Bee','source':'parentsquare.com','text':'Tuesday December 8, 2026 from 3 to 4:30 PM.'}
  item={'source_id':'x','title':'BMS Spelling Bee','date':'2026-12-08','startTime':'15:00','endTime':'16:30','kind':'event','classification':'optional','children':['Alex','Riley'],'evidence':source['text']}
  with patch.object(f,'profile',return_value=P):
   accepted,rejected=h.validate({'items':[item]},[source],date(2026,12,2))
  self.assertEqual(rejected,0);self.assertEqual(accepted[0]['kind'],'event')
  self.assertTrue(accepted[0]['title'].startswith('Optional:'));self.assertFalse(f.speaker_allowed(accepted[0]))
 def test_ongoing_general_reminder(self):
  source={'id':'x','sent':'2026-11-30T12:00:00-05:00','subject':'Rockwell reminder','source':'parentsquare.com','text':'Please bring a winter coat, hat and gloves each day.'}
  item={'source_id':'x','title':'Morgan: bring winter gear','date':None,'kind':'reminder','classification':'general_interest','children':['Morgan'],'ongoing':True,'evidence':source['text']}
  with patch.object(f,'profile',return_value=P):
   accepted,rejected=h.validate({'items':[item]},[source],date(2026,12,2))
  self.assertEqual(rejected,0);self.assertTrue(accepted[0]['ongoing']);self.assertEqual(accepted[0]['expires'],'2026-12-14');self.assertTrue(f.speaker_allowed(accepted[0]))
