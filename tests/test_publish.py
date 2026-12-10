import json
import base64
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import scout
import publish

class PublishPrivacyTests(unittest.TestCase):
    def test_previous_best_survives_age_reclassification_and_missing_collection(self):
        job=scout.make_job('Studio','Product Designer','Worldwide','Design SaaS workflows','https://example.com/job','Employer')
        job.update(first_seen='2020-01-01T00:00:00+00:00',last_seen=scout.now(),published='2020-01-01T00:00:00+00:00',verification='Closed')
        previous=dict(jobs=[dict(job,priority='promising',notes='PRIVATE_NOTE_MARKER')])
        source=dict(jobs=[job],sources=[],last_run=None)
        result=publish.public_snapshot(source,previous)['jobs'][0]
        self.assertTrue(result['best_lead'])
        self.assertEqual(result['priority'],'archive')
        self.assertEqual(result['verification'],'Closed')
        missing=publish.public_snapshot(dict(jobs=[],sources=[],last_run=None),dict(jobs=[result]))['jobs'][0]
        self.assertTrue(missing['best_lead'])
        self.assertEqual(missing['verification'],'Closed')
        self.assertNotIn('PRIVATE_',json.dumps(missing))
        result['verification']='Application form found'
        missing=publish.public_snapshot(dict(jobs=[],sources=[],last_run=None),dict(jobs=[result]))['jobs'][0]
        self.assertEqual(missing['verification'],'Needs recheck')
        self.assertIsNone(missing['checked_at'])

    def test_account_configuration_never_publishes_privileged_keys(self):
        config=dict(enabled=True,url='https://example.supabase.co',provider='github')
        publish.validate_account_config(dict(config,publishableKey='sb_publishable_example'))
        def token(role):
            return 'header.'+base64.urlsafe_b64encode(json.dumps({'role':role}).encode()).decode().rstrip('=')+'.signature'
        publish.validate_account_config(dict(config,publishableKey=token('anon')))
        for key in ['sb_secret_PRIVATE_MARKER',token('service_role'),'database-password']:
            with self.assertRaises(ValueError):publish.validate_account_config(dict(config,publishableKey=key))
        with self.assertRaises(ValueError):publish.validate_account_config(dict(config,url='http://127.0.0.1',publishableKey='sb_publishable_example'))

    def test_html_and_scripts_cannot_mix_cached_releases(self):
        with tempfile.TemporaryDirectory(dir=scout.ROOT/'tests') as temp:
            root=Path(temp)
            (root/'app.js').write_text('first release',encoding='utf-8')
            html='<script src="./app.js" defer></script>'
            first=publish.version_assets(html,root)
            self.assertNotIn('src="./app.js"',first)
            self.assertEqual(first,publish.version_assets(html,root))
            (root/'app.js').write_text('second release',encoding='utf-8')
            second=publish.version_assets(html,root)
            self.assertNotEqual(first,second)
            for rendered,content in [(first,'first release'),(second,'second release')]:
                name=re.search(r'src="\./([^"]+)"',rendered).group(1)
                self.assertEqual((root/name).read_text('utf-8'),content)

    def test_private_tracking_profile_and_tokens_never_enter_public_snapshot(self):
        j=scout.make_job('Studio','Product Designer','Worldwide','Design SaaS workflows','https://example.com/job','Employer')
        j.update(first_seen=scout.now(),last_seen=scout.now(),state='applied',notes='PRIVATE_NOTE_MARKER',fit_evidence=['PRIVATE_PROFILE_MARKER'],fit_gaps=['PRIVATE_GAP_MARKER'],profile_match='PRIVATE_MATCH_MARKER',published=scout.now(),checked_at=scout.now(),verification='Application form found')
        data=publish.public_snapshot(dict(jobs=[j],sources=[],token='PRIVATE_TOKEN_MARKER',profile_loaded=True,last_run=None))
        raw=json.dumps(data)
        self.assertNotIn('PRIVATE_',raw)
        self.assertFalse(data['profile_loaded'])
        self.assertEqual(data['jobs'][0]['state'],'new')
        self.assertEqual(data['jobs'][0]['notes'],'')

    def test_raw_internal_source_errors_are_not_published(self):
        source=dict(name='Example',status='error',checked=scout.now(),detail='Error at C:/PRIVATE_WORKSPACE/secret')
        data=publish.public_snapshot(dict(jobs=[],sources=[source],last_run=None))
        self.assertNotIn('PRIVATE_WORKSPACE',json.dumps(data))

if __name__=='__main__':unittest.main()
