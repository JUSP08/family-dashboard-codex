import json
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch, MagicMock
from services import school_email_service as s

class SchoolEmailTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.home=patch.object(s,'HOME',Path(self.temp.name));self.home.start()
    def tearDown(self):self.home.stop();self.temp.cleanup()
    def test_stale_and_wrong_day_omitted(self):
        for day,stamp in [('2026-11-09',time.time()),('2026-11-10',time.time()-22000)]:
            s.save({'date':day,'checked_at':stamp,'items':[{'text':'old'}]})
            self.assertEqual(s.get_school_email(date(2026,11,10))['items'],[])
    def test_sources_evidence_dates_and_private_text(self):
        messages=[{'id':'abc','text':'Bring snacks for rehearsal.','subject':'Rehearsal','sent':'2026-11-09','source':'parentsquare.com'}]
        good={'source_id':'abc','date':'2026-11-10','text':'Bring snacks for rehearsal.','evidence':'Bring snacks for rehearsal.'}
        variants=[dict(good,source_id='fake'),dict(good,date='2026-11-09'),dict(good,evidence='Invented source evidence'),dict(good,text='Read the medical report now.')]
        self.assertEqual(len(s.validate_items([good,good]+variants,messages,date(2026,11,10))),1)
    def test_readonly_peek_and_sender_allowlist(self):
        (s.HOME/'credentials.json').write_text(json.dumps({'username':'test','app_password':'fake'}))
        client=MagicMock();client.__enter__.return_value=client
        client.select.return_value=('OK',[])
        mail=b'From: School <notice@parentsquare.com>\r\nSubject: Bring snacks\r\nDate: Mon, 09 Nov 2026 12:00:00 -0500\r\nContent-Type: text/plain\r\n\r\nBring snacks for rehearsal.'
        client.uid.side_effect=[('OK',[b'1']),('OK',[(b'1 (X-GM-MSGID 123)',mail)])]
        with patch.object(s.imaplib,'IMAP4_SSL',return_value=client):
            messages,_=s.read_mail()
        client.select.assert_called_once_with('"[Gmail]/All Mail"',readonly=True)
        self.assertEqual(client.uid.call_args.args[2],'(X-GM-MSGID BODY.PEEK[]<0.200000>)')
        self.assertEqual(len(messages),1)
        client.store.assert_not_called()
    def test_school_platform_notices_and_private_subjects(self):
        (s.HOME/'credentials.json').write_text(json.dumps({'username':'test','app_password':'fake'}))
        client=MagicMock()
        client.__enter__.return_value=client
        client.select.return_value=('OK',[])
        accepted=['parentsquare.com','powerschool.com','rackspace.powerschool.com']
        cases=[(domain,'Assembly') for domain in accepted + ['fakepowerschool.com','parentsquare.com.invalid']]
        cases.extend(('rackspace.powerschool.com',subject) for subject in [
            'PowerSchool Password Reset Request','Form Response Confirmation for Student',
            'Grade report','Grades and Attendance','Parent account information has changed'])
        def uid(command,*args):
            if command=='search':
                for domain in accepted:
                    self.assertIn('from:'+domain,args[-1])
                return 'OK',[b' '.join(str(i).encode() for i in range(len(cases)))]
            domain,subject=cases[int(args[0])]
            mail=(f'From: notice@{domain}\r\nSubject: {subject}\r\n'
                  'Date: Mon, 09 Nov 2026 12:00:00 -0500\r\n\r\nAssembly November 12 at noon.')
            return 'OK',[(b'1 (X-GM-MSGID '+args[0]+b')',mail.encode())]
        client.uid.side_effect=uid
        with patch.object(s.imaplib,'IMAP4_SSL',return_value=client):
            messages,_=s.read_mail()
        self.assertEqual([m['source'] for m in messages],accepted)

    def test_links_and_addresses_removed(self):
        self.assertEqual(s.clean_text('Visit https://private/link?token=secret or person@example.com'),'Visit [link] or [email]')
        self.assertEqual(s.clean_text('We&#x27;re IN!'),"We're IN!")
    def test_more_than_sixty_messages_are_scanned(self):
        (s.HOME/'credentials.json').write_text(json.dumps({'username':'test','app_password':'fake'}))
        client=MagicMock();client.__enter__.return_value=client;client.select.return_value=('OK',[])
        raw=b'From: Team <noreply@sportsyou.com>\r\nSubject: Practice\r\nDate: Mon, 09 Nov 2026 12:00:00 -0500\r\nContent-Type: text/plain\r\n\r\nPractice November 12 at 3 PM.'
        def uid(command,*args):
            if command=='search':return 'OK',[b' '.join(str(i).encode() for i in range(1,72))]
            return 'OK',[(b'1 (X-GM-MSGID '+args[0]+b')',raw)]
        client.uid.side_effect=uid
        with patch.object(s.imaplib,'IMAP4_SSL',return_value=client):messages,partial=s.read_mail()
        self.assertEqual(len(messages),71);self.assertFalse(partial)
    def test_html_only_team_notice_is_not_skipped(self):
        (s.HOME/'credentials.json').write_text(json.dumps({'username':'test','app_password':'fake'}))
        client=MagicMock();client.__enter__.return_value=client;client.select.return_value=('OK',[])
        raw=b'From: Team <noreply@sportsyou.com>\r\nSubject: Practice\r\nDate: Mon, 09 Nov 2026 12:00:00 -0500\r\nContent-Type: text/html\r\n\r\n<script>bad()</script><p>Practice November 12 at 3 PM.</p>'
        client.uid.side_effect=[('OK',[b'1']),('OK',[(b'1 (X-GM-MSGID 123)',raw)])]
        with patch.object(s.imaplib,'IMAP4_SSL',return_value=client):messages,_=s.read_mail()
        self.assertEqual(len(messages),1);self.assertIn('Practice November 12',messages[0]['text']);self.assertNotIn('bad()',messages[0]['text'])
    def test_local_dates_and_optional_participation(self):
        message={'id':'abc','source':'parentsquare.com','sent':'2026-11-09T18:00:00-05:00','subject':'School digest','text':'Ski Club Registration: November 13 Deadline\nBring costume by Monday\nPractice November 10-13\nMeeting January 25 at 6 PM'}
        result=s.extract_local([message],date(2026,11,10))
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['date'],'2026-11-13')
        self.assertIn('If this applies',result[0]['text'])
    def test_refresh_uses_local_extraction_only(self):
        with patch.object(s,'read_mail',return_value=([],False)):
            result=s.refresh(date(2026,11,10))
        self.assertEqual(result['processing'],'server-only')
        self.assertFalse(hasattr(s,'requests'))
    def test_events_not_announced_before_their_day(self):
        message={'id':'abc','source':'sportsyou.com','sent':'2026-11-09T18:00:00-05:00','subject':'Team news','text':'Football game November 14 at 11 AM'}
        self.assertEqual(s.extract_local([message],date(2026,11,10)),[])
        self.assertEqual(len(s.extract_local([message],date(2026,11,14))),1)

if __name__=='__main__':unittest.main()
