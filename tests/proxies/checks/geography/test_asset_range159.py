"""Approved CLI and owner downloads using only temporary keys and loopback TLS."""
import json
import os
import sys
from threading import Event
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import releases as asset_catalog
from proxy_workbench.proxies.checks.geography import geoip
from tests.delivery.catalog import test_asset196 as pairs, test_mirror231 as desktop
from tests.proxies.checks.geography import test_mirrors155 as tls
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_catalog149 import Response


_FIRST = tls.FIRST
_TAG = f'"{_FIRST}"'
_DATA = dict(tls.SERIAL, core=False, desktop=False)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DataMirrors(unittest.TestCase):
    def setUp(self):
        self.case = tls.MirrorGroup()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.plans(_FIRST)
        self.fx = self.case.fx
        self.stage = self.fx.app.cache / ('.pwb-resume-' + self.fx.assets['catalog_sha256'])
        self.final = self.fx.app.cache / 'v7'

    def cli(self, *args):
        rc, text = self.fx.app.invoke('asset-catalog', 'update-set', '--with-filter', '--data', self.fx.data,
                                     '--version', 7, '--confirm-sha256', self.fx.assets['catalog_sha256'], *args)
        result = json.loads(text)
        self.assertEqual(rc, 0 if result['ok'] else 1, result)
        return result

    def test_geoip_exact_tls_range_then_same_offline_set_approval(self):
        case = self.case
        case.cut = {(_FIRST, geoip.DB_NAME): Event()}
        args = ('--preview', '--resume', '--mirror', f'https://{_FIRST}/files')
        self.assertEqual(self.cli(*args)['code'], 'download_failed')
        self.assertFalse(self.final.exists())
        case.unchanged()
        self.assertFalse((self.stage / geoip.DB_NAME).exists())
        case.cut.clear()
        case.calls.clear()
        plan = self.cli(*args)
        self.assertEqual(plan['code'], 'set_planned')
        self.assertEqual(case.calls[0], (_FIRST, geoip.DB_NAME, 'bytes=13-', _TAG))
        self.assertEqual(plan['reused_assets'], ['check_bundle', 'filter'])
        self.assertEqual((self.final / geoip.DB_NAME).read_bytes(), case.files[geoip.DB_NAME])
        self.assertEqual({p.name for p in self.final.iterdir()}, {p.name for p in (self.fx.home / 'v7').iterdir()})
        case.unchanged()
        case.calls.clear()
        self.assertEqual(self.cli('--preview')['set_sha256'], plan['set_sha256'])
        self.assertEqual(self.cli('--apply-set', plan['set_sha256'])['code'], 'set_applied')
        self.assertEqual(case.calls, [])

    def test_cancel_filter_and_restart_desktop_require_new_confirmation(self):
        case = self.case
        case.cancel(_DATA, 'filter.json')
        saved = self.stage / '.pwb-filter.part'
        before = saved.read_bytes()
        self.assertTrue(before.endswith(case.files['filter.json'][:13]))
        if os.name == 'posix':
            self.assertEqual(saved.stat().st_mode & 0o077, 0)
        old = case.approval(_DATA)
        case.restart()
        case.cut.clear()
        case.post(old, 'download_plan_mismatch')
        plan = case.post(_DATA, 'preparation_planned')
        self.assertEqual(plan['asset_progress']['saved'], ['check_bundle'])
        self.assertIn('filter', plan['asset_progress']['remaining'])
        self.assertEqual(before, saved.read_bytes())
        self.assertEqual(case.calls, [])
        case.post(case.approval(_DATA), 'updates_cached')
        self.assertEqual(case.calls[0], (_FIRST, 'filter.json', 'bytes=13-', _TAG))
        self.assertFalse(self.stage.exists())
        case.unchanged()

    def test_set_panel_changed_mirror_never_receives_old_validator_or_range(self):
        case = self.case
        self.app = self.fx.app

        def post(payload, code):
            self.server = case.server
            return desktop.DesktopSet.post(self, payload, code)

        def review():
            return desktop.approval('set-download', post(dict(action='set-plan'), 'set_mirrors'))

        case.cut = {(_FIRST, 'source_bundle.json'): Event()}
        post(review(), 'download_failed')
        case.restart()
        case.plans(tls.SECOND)
        post(review(), 'set_planned')
        self.assertEqual(case.calls, [(tls.SECOND, 'source_bundle.json', None, None)])
        case.unchanged()


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class PairRanges(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        client = pairs.PairUpdate()
        self.addCleanup(client.doCleanups)
        client.setUp()
        client.publish(7)
        self.app = client.app
        self.update = client.update
        self.body = (self.app.home / 'v7' / 'source_bundle.json').read_bytes()
        self.stage = self.app.cache / ('.pwb-resume-' + self.app.pins[7])
        self.part = self.stage / '.pwb-source_bundle.part'
        self.reply = []
        self.requests = []

        def mirror(host, path, deadline, **headers):
            if path.endswith('/source_bundle.json'):
                self.requests.append(headers)
                return self.reply.pop(0)
            return self.app.reply(host, path, deadline)

        self.app.http.side_effect = mirror

    def run_preview(self, *replies, resume=True):
        self.reply.extend(replies)
        flags = ['--resume'] if resume else []
        return self.update(7, '--preview', '--mirror', 's3:backup-bucket', *flags)

    def cut(self, *, resume=True):
        result = self.run_preview(Response(self.body[:13], **{'Content-Length': str(len(self.body)),
                                  'Accept-Ranges': 'bytes', 'ETag': '"one"'}), resume=resume)
        self.assertEqual(result['code'], 'download_failed')
        self.assertFalse((self.app.cache / 'v7').exists())
        self.assertFalse(self.app.selection.exists())
        self.assertEqual(self.requests.pop(), {})

    def suffix(self, start=13, *, body=None, **extra):
        size = len(self.body)
        headers = {'ETag': '"one"', 'Content-Range': f'bytes {start}-{size-1}/{size}',
                   'Content-Length': str(size-start)}
        return Response(self.body[start:] if body is None else body, 206, **{**headers, **extra})

    def test_large_signed_filter_ctrl_c_and_range_without_strong_tag(self):
        class Interrupt(Response):
            def read(self, size):
                if self.tell():
                    raise KeyboardInterrupt
                return super().read(size)

        app = self.app
        source = app.home / 'filter.json'
        raw = json.dumps(dict(kind='proxy-workbench-domain-blocklist', schema=1, block=['ads.example.test'],
                              exceptions=[])).encode() + b' ' * (2 * 1024**2)
        source.write_bytes(raw)
        release = app.asset('create', 8, '--output', app.home / 'v8', '--key-stdin', '--asset', 'filter', source,
                            '--asset', 'check_bundle', app.home / 'checks.json',
                            '--asset', 'source_bundle', app.home / 'sources.json')
        app.pins[8] = release['catalog_sha256']
        requests = []
        interrupted = Interrupt(raw, **{'Content-Length': str(len(raw)), 'ETag': 'W/"weak"', 'Accept-Ranges': 'bytes'})

        def mirror(host, path, deadline, **headers):
            if not path.endswith('/filter.json'):
                return app.reply(host, path, deadline)
            requests.append(headers)
            if len(requests) == 1:
                return interrupted
            return Response(raw[offset:], 206, **{'Content-Range': f'bytes {offset}-{len(raw)-1}/{len(raw)}'})

        app.http.side_effect = mirror
        flags = ('--preview', '--mirror', 's3:backup-bucket', '--resume')
        with self.assertRaises(KeyboardInterrupt):
            self.update(8, *flags)
        offset = 1024**2
        self.assertTrue(self.update(8, *flags)['ok'])
        self.assertEqual(requests, [{}, dict(offset=offset)])
        self.assertEqual((app.cache / 'v8' / 'filter.json').read_bytes(), raw)

    def test_no_checkpoint_without_opt_in_and_repeated_interruption_advances(self):
        self.cut(resume=False)
        self.assertFalse(self.stage.exists())
        self.cut()
        self.assertEqual(self.run_preview(self.suffix(body=self.body[13:22]))['code'], 'download_failed')
        plan = self.run_preview(self.suffix(22))
        self.assertEqual(self.requests, [dict(offset=13, if_range='"one"'), dict(offset=22, if_range='"one"')])
        self.assertEqual(plan['select_sha256'], self.update(7, '--preview')['select_sha256'])

    def test_416_one_full_retry_and_200_replaces_prefix(self):
        self.cut()
        result = self.run_preview(Response(status=416), Response(self.body))
        self.assertTrue(result['ok'])
        self.assertEqual(self.requests, [dict(offset=13, if_range='"one"'), {}])

    def test_bad_span_validator_size_or_digest_never_publish_retry_from_zero(self):
        for reply in [self.suffix(12), self.suffix(ETag='"two"'), self.suffix(ETag=None),
                      self.suffix(**{'Content-Encoding': 'gzip'}), self.suffix(**{'Transfer-Encoding': 'chunked'}),
                      self.suffix(body=b'!' + self.body[14:]), Response(status=416, **{'Content-Range': 'bytes */1'})]:
            with self.subTest(headers=reply.getheader):
                self.cut()
                self.assertEqual(self.run_preview(reply)['code'], 'asset_mismatch')
                self.assertEqual(self.requests.pop(), dict(offset=13, if_range='"one"'))
                self.assertFalse(self.part.exists())
                self.assertFalse(self.app.selection.exists())
                self.assertFalse((self.app.cache / 'v7').exists())
        self.cut()
        self.assertTrue(self.run_preview(Response(self.body))['ok'])
        self.assertEqual(self.requests, [dict(offset=13, if_range='"one"')])

    def test_unsafe_or_changed_checkpoint_signature_and_expiry_stop_before_http(self):
        self.cut()
        self.app.http.reset_mock()
        signature = self.stage / 'catalog.sig'
        raw = signature.read_bytes()
        signature.write_bytes(bytes(64))
        self.assertEqual(self.run_preview()['code'], 'invalid_catalog_signature')
        signature.write_bytes(raw)
        expires = json.loads((self.stage / 'catalog.json').read_bytes())['expires_at']
        with patch.object(asset_catalog.time, 'time', return_value=expires):
            self.assertEqual(self.run_preview()['code'], 'catalog_expired')
        link = self.app.home / 'outside'
        os.link(self.part, link)
        self.assertEqual(self.run_preview()['code'], 'unsafe_path')
        link.unlink()
        scan = asset_catalog._saved_assets

        def change(*args, **kwargs):
            result = scan(*args, **kwargs)
            self.part.write_bytes(b'changed')
            return result

        with patch.object(asset_catalog, '_saved_assets', change):
            self.assertEqual(self.run_preview()['code'], 'changed_file')
        self.assertEqual(self.part.read_bytes(), b'changed')
        self.app.http.assert_not_called()

    def test_stale_identity_and_corrupt_prefix_restart_without_range(self):
        self.cut()
        header, data = self.part.read_bytes().split(b'\n', 1)
        self.part.write_bytes(json.dumps(dict(json.loads(header), asset='0'*64)).encode() + b'\n' + data)
        self.cut()
        self.part.write_bytes(self.part.read_bytes()[:-1] + b'!')
        self.assertTrue(self.run_preview(Response(self.body))['ok'])
        self.assertEqual(self.requests, [{}])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class OwnerBrowser(desktop.Release, unittest.TestCase):
    def test_confirm_again_after_reload_and_resume_check_rules(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        self.prepare()
        self.configure(7, mirror=True)
        rules = (self.app.home / 'v7' / 'check_bundle.json').read_bytes()
        requests = []

        def mirror(host, path, deadline, **headers):
            if host == 's3.amazonaws.com' and path.endswith('/check_bundle.json'):
                requests.append(headers)
                if len(requests) == 1:
                    return Response(rules[:17], **{'Content-Length': str(len(rules))})
                return Response(rules[17:], 206, **{'Content-Range': f'bytes 17-{len(rules)-1}/{len(rules)}'})
            return self.app.reply(host, path, deadline)

        self.app.http.side_effect = mirror
        area = self.page.locator('#asset-review')
        self.page.on('dialog', lambda dialog: dialog.accept())
        for attempt in range(2):
            PersonalBrowser.button(area, 'Signed data set').click()
            PersonalBrowser.button(area, 'Review approved mirrors').click()
            expect(area).to_contain_text('s3:backup-bucket')
            self.assertEqual(len(requests), attempt)
            PersonalBrowser.button(area, 'Download or resume and verify').click()
            if not attempt:
                expect(area.get_by_role('status')).to_contain_text('Download interrupted')
                self.page.reload()
        expect(area.get_by_role('status')).to_contain_text('Target release 7')
        self.assertEqual(requests, [{}, dict(offset=17)])
        self.assertFalse(self.app.selection.exists())
        self.assertFalse(self.db.exists())
