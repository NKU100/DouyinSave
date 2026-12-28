import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from module_ci.contract import Context, load_profile
from scripts import acceptance
from ci import douyin


class AdapterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ctx = Context(self.root, self.root, load_profile('douyin'))
        self.metadata = dict(version_code=410701, version_name='41.7.0', sha256='a'*64,
                             url='https://lf9-apk.ugapk.cn/package/apk/aweme/5072_410701/sample.apk')
        self.candidate = dict(identity=dict(packageName=self.ctx.profile['packageName'], versionCode=410701,
                                            apkFiles=[dict(role='base',sha256='a'*64)]),
                              versionName='41.7.0',
                              bundle=self.ctx.write('bundle.json', {'metadata':self.metadata}))
        self.status = dict(versionCode=410701, result='passed', apkSha256='a'*64, moduleSha256='b'*64,
                           nativeBaseline='no new video', videoSha256='c'*64, duration=7.1,
                           longPress=dict(hookMatched=True, softwareWindowApplied=True, entryRestored=True,
                                          entryCounts={'native baseline':0, 'module save':1}),
                           android=dict(media=True, apks=['a'*64]))
        self.payload = dict(candidate=self.candidate, module={'sha256':'b'*64},
                            checkReport=self.ctx.write('check.json', {'required':['a'*64]}),
                            baseline=self.ctx.write('baseline.json', dict(nativeBaseline='no new video', count=0)))

    def judge(self, **extra):
        obs = self.ctx.write('enabled.json', dict(self.status, **extra))
        return douyin.judge(self.ctx, dict(self.payload, enabled=obs))

    def test_save_requires_binding_media_and_exact_checked_module(self):
        self.assertEqual(self.judge()['verdict'], 'verified')
        for fields in [dict(android={'media':False, 'apks':['a'*64]}), dict(android={'media':True,'apks':[]}),
                       dict(moduleSha256='d'*64), dict(apkSha256='e'*64), dict(duration=0),
                       dict(longPress=dict(self.status['longPress'],entryCounts={'native baseline':1,'module save':1}))]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.judge(**fields)

    def test_ui_or_network_unavailable_must_not_invalidate(self):
        self.assertEqual(self.judge(result='failed', validationFailure=False, stage='module app startup',
                                    signals=['login_screen'])['verdict'], 'unavailable')
        self.assertEqual(self.judge(result='failed', validationFailure=True, stage='module save',
                                    signals=[], network={'active_default':False})['verdict'], 'unavailable')
        self.assertEqual(self.judge(result='failed', validationFailure=True, stage='video validation',
                                    signals=[])['verdict'], 'rejected')

    def test_mismatched_download_report_cannot_be_recorded(self):
        self.candidate['identity']['versionCode'] += 1
        with self.assertRaises(ValueError):
            douyin.metadata_for(self.ctx, self.candidate)

    def test_missing_pinned_runtime_sample_must_not_be_ignored(self):
        apk = self.root / 'fixture.apk'
        apk.write_bytes(b'wrong')
        with self.assertRaises(ValueError):
            douyin.checked_fixture(apk, 'f'*64)

    def test_archive_keeps_native_proof_format(self):
        folder = self.root / 'compatibility'
        folder.mkdir()
        (folder / 'versions.json').write_text('[410701]')
        (folder / 'regression.json').write_text(json.dumps([self.metadata]))
        payload = dict(candidate=self.candidate, proof=self.judge()['proof'], action='register', reuseKey='8'*64)
        with patch.object(douyin, 'HISTORY', folder), patch.dict('os.environ', GITHUB_RUN_ID='91',
                                                                 GITHUB_RUN_ATTEMPT='2'):
            changes = douyin.record(self.ctx, payload)['changes']
            self.assertEqual(len(changes), 1)
            self.assertTrue(changes[0]['path'].startswith('compatibility/acceptance/410701-'))
            self.assertFalse(douyin.lookup(self.ctx, payload)['hit'])
            record = self.ctx.read(changes[0]['after'])
            target = acceptance.record_path(folder, record['inputs'])
            target.parent.mkdir()
            target.write_text(json.dumps(record))
            self.assertTrue(douyin.lookup(self.ctx, payload)['hit'])
            self.assertFalse(douyin.lookup(self.ctx, dict(payload, reuseKey='9'*64))['hit'])
