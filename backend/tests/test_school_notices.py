from datetime import date
from unittest import TestCase
from unittest.mock import patch
from services import school_email_service as mail, school_notice_rules as rules
from services import hermes_school_service as worker, family_email_policy as family
from services.school_brief import school_lines

DAY=date(2026,12,18)
PROFILE={'children':[dict(name='Sam',school='Rockwell Elementary',grade=1,confirmed_activities=[]),
                     dict(name='Jo',school='Johnson Elementary',grade=4,confirmed_activities=[])],
         'review_preferences':{'homework_in_briefing':True}}


class NoticeTests(TestCase):
    def test_private_digest_and_credentials(self):
        for text in ['Impact code abc123', 'Team code: SECRET', 'code 987654', 'token=1234xyz']:
            self.assertEqual(mail.filtered_sections(text),'')
        safe='January 15, 19, 20, 21 - Midterm Exams (Early Dismissal for Students)'
        self.assertEqual(mail.filtered_sections('Medical report\n'+safe+'\nAccess ID: example'),safe)
        self.assertIn('Bring lunch',mail.filtered_sections('1. Password reset\n2. Bring lunch'))

    def test_mixed_digest_homework(self):
        m=dict(id='x',source='parentsquare.com',subject='Rockwell digest',sent='2026-12-11',
               text='1. In Grade 1 Homeroom\n## Homework\n<u>Math</u>: Workbook\u00a0 **pages 21+22**. Complete the page, tear it out, and return it to school by\u00a0 **Friday 12/18.**')
        task,=rules.workbook(m,PROFILE,DAY)
        with patch.object(family,'profile',return_value=PROFILE):
            rows,rejected=worker.validate({'items':[task]},[m],DAY)
        self.assertEqual(rejected,0)
        self.assertTrue(rows[0]['briefing_eligible'])
        self.assertEqual(rules.workbook_key(task),rules.workbook_key(dict(task,title='workbook pages 21–22')))
        self.assertFalse(list(rules.workbook(dict(m,review_required=True),PROFILE,DAY)))
        self.assertFalse(list(rules.workbook(dict(m,text=m['text'].replace('Friday','Monday')),PROFILE,DAY)))
        self.assertFalse(list(rules.workbook(m,PROFILE,date(2026,12,19))))
        self.assertFalse(list(rules.workbook(m,dict(PROFILE,children=PROFILE['children']*2),DAY)))

    def test_tomorrow_calendar_task_without_feed(self):
        row=dict(title='Sam, math workbook pages 21 and 22 are due. Tear them out and return them to school',
                 schoolTask=True,date=DAY.isoformat(),all_day=True,sources=['school'],children=['Sam'])
        line,=school_lines([row],[],DAY,PROFILE)
        self.assertIn('Sam, math workbook pages 21 and 22',line)

    def test_logistics(self):
        text='Home meet 2:25 set up, 4pm weigh in (everyone) 4:30 start'
        for start in ['14:25','16:00']:
            self.assertTrue(rules.logistics_as_start('BHS home meet',start,text))
        self.assertFalse(rules.logistics_as_start('BHS home meet','16:30',text))
        self.assertTrue(rules.logistics_as_start('Tournament','07:15','7:15am bus. Wrestling starts after 9'))

    def test_grade_and_time(self):
        rows=[dict(title='GR '+grade+' Winter Chorus Concert',sources=['JES Calendar'],all_day=False,
                   start='2026-12-18T'+time+':00-05:00') for grade,time in [('4 & 5','12:00'),('3','13:15')]]
        line,=school_lines(rows,[],DAY,PROFILE)
        self.assertIn('12 PM',line)
        self.assertIn('Johnson',line)

    def test_recap_cannot_duplicate_or_erase_session(self):
        item=dict(kind='event',title='Rockwell Elementary Spirit Week',date=DAY.isoformat(),
                  startTime='',endTime='',cancelled=False,source_received='2026-12-11',url='local')
        copy=dict(item,title='Rockwell Spirit Week begins',source_received='2026-12-15')
        events,_,_=worker.reconcile([], [item,copy])
        self.assertEqual(len(events),1)
        self.assertFalse(worker.reconcile(events,[item,copy])[1])
        self.assertFalse(rules.same_notice(item,dict(copy,title='Johnson Spirit Week')))
        self.assertFalse(rules.same_notice(item,dict(copy,title='Rockwell Spirit Week wear red')))
        self.assertFalse(rules.same_notice(dict(item,startTime='12:00'),dict(copy,startTime='13:00')))

    def test_different_sessions_survive_fuzzy_matching(self):
        for first,second in [('Grade 3','Grade 4'),('Varsity','JV')]:
            def row(label):
                return dict(title='School winter performance '+label,date=DAY.isoformat())
            self.assertFalse(worker.same_event(row(first),row(second)))

    def test_midterm_dates_require_explicit_evidence_and_enrollment(self):
        text='January 15, 19, 20, 21 - Midterm Exams (Early Dismissal for Students)'
        msg=dict(id='x',text=text,source='parentsquare.com',sent='2026-12-11',subject='BHS newsletter')
        profile={'children':[dict(name='Max',school='Bethel High School',confirmed_activities=[]),
                             dict(name='Sam',school='Bethel Middle School',confirmed_activities=[])]}
        item=dict(kind='event',title='BHS midterm exams and early dismissal',classification='confirmed',
                  date='2027-01-19',source_id='x',children=['Max'],evidence=text)
        with patch.object(family,'profile',return_value=profile):
            accepted,rejected=worker.validate({'items':[item,dict(item,children=['Sam']),
                dict(item,date='2027-01-22')]},[msg],DAY)
        self.assertEqual((len(accepted),rejected),(1,2))
