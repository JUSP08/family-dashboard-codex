import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch, MagicMock

from services import codex_school as c, hermes_school_service as h, school_email_service as mail

MSG = dict(id='private-mail-id',source='parentsquare.com',subject='Science',
           sent='2026-12-14',text='Example school science fair December 18 at 4 PM.')


class CodexSchoolTests(unittest.TestCase):
    def test_isolation_and_source_mapping(self):
        def reply(cmd, **kwargs):
            self.assertEqual(cmd[-1],'-')
            self.assertNotIn(MSG['text'],str(cmd))
            self.assertNotIn(MSG['id'],kwargs['input'])
            self.assertNotIn('SCHOOL_TEST_SECRET',kwargs['env'])
            self.assertIn('read-only',cmd)
            self.assertIn('--ephemeral',cmd)
            self.assertIn('shell_tool',cmd)
            (kwargs['cwd']/'result.json').write_text(json.dumps({
                'items':[{'source_id':'1'}],'dispositions':[{'source_id':'1'}]}))
        with patch.dict(os.environ,SCHOOL_TEST_SECRET='synthetic'),patch.object(c.subprocess,'run',side_effect=reply):
            raw=c.extract('test',[MSG],date.today())['result']
        for rows in raw.values():
            self.assertEqual(rows[0]['source_id'],MSG['id'])

    def test_missing_disposition_fails(self):
        def incomplete(cmd, **kwargs):
            (kwargs['cwd']/'result.json').write_text('{"items":[],"dispositions":[]}')
        with patch.object(c.subprocess,'run',side_effect=incomplete),self.assertRaises(ValueError):
            c.extract('test',[MSG],date.today())

    def test_credential_body_filtered(self):
        self.assertTrue(mail.SENSITIVE_BODY.search('Your one-time code is 123456'))
        self.assertTrue(mail.SENSITIVE_BODY.search('Access ID for the portal'))
        self.assertFalse(mail.SENSITIVE_BODY.search('Bring a coat for recess.'))

    def test_inactive_worker_cannot_read_or_write(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(h,'HOME',Path(folder)), \
             patch.dict(sys.modules,fcntl=MagicMock()),patch.object(h.mail,'read_mail') as read, \
             patch.object(h,'save_full_state') as write,patch.object(h,'configured_owner',return_value='codex'):
            with self.assertRaises(PermissionError):
                h.run(apply=True,owner='hermes')
            read.assert_not_called()
            write.assert_not_called()

    def test_handoff_and_cached_scan(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(h,'HOME',Path(folder)), \
             patch.object(h,'STATE',Path(folder)/'state.json'),patch.dict(sys.modules,fcntl=MagicMock()), \
             patch.object(h.family,'profile',return_value={'children':[{'name':'Sam'}]}), \
             patch.object(h,'get_full_state',return_value={}),patch.object(h,'save_full_state') as write, \
             patch.object(h.mail,'read_mail',return_value=([MSG],False)),patch.object(h.mail,'save') as feed, \
             patch.object(h,'configured_owner',side_effect=['codex','hermes','codex','codex']), \
             patch.object(h,'interpret') as model:
            initial=json.dumps({'messages':{MSG['id']:h.message_fingerprint(MSG)},'items':[]})
            h.STATE.write_text(initial)
            with self.assertRaises(PermissionError):
                h.run(apply=True,owner='codex')
            feed.assert_not_called()
            self.assertEqual(h.STATE.read_text(),initial)
            h.run(apply=True,owner='codex')
            self.assertEqual(feed.call_args.args[0]['processing'],'codex-chatgpt')
            model.assert_not_called()
            write.assert_not_called()
