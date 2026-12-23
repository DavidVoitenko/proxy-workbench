"""Private owner receipts. Real Desktop requests with synthetic Reach exchanges."""
import json
import os
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn.sharing import reach_receipts as receipts
from tests.vpn import test_vpn_preview as fixture
from tests.support.web_support import ServerFixture


class Receipts(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1',
                                     PROXY_WORKBENCH_DATA=str(self.home)))
        self.open_server()
        self.share.ready = 'ready'
        self.share.settings = SimpleNamespace(origin='https://127.0.0.1:8443', port=8443, check_ports=(8444,))
        self.store = self.home / 'vpn-reach' / 'history.sqlite3'

    def open_server(self):
        self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.preview = self.server.app.vpn_preview
        self.share = self.preview.share

    def post(self, action, expected=200, **body):
        response = self.server.client.post(fixture.URL, json=dict(action=action, **body))
        self.assertEqual(response.status_code, expected, response.text[:100])
        self.assertEqual(response.headers['cache-control'], 'no-store')
        return response.json()

    def check(self, confirmed=True):
        reach = self.share._reach
        peer = '127.0.0.1'
        link = reach.issue(ports=(8443, 8444))
        challenge = reach.begin(link['ticket'], peer=peer, variants=True)
        proof = reach.proof(link['id'], 8444, peer) if confirmed else None
        reach.finish(challenge, peer=peer, proofs=[proof])
        self.secrets = [peer, link['ticket'], link['id'], challenge, proof]
        status = self.post('reach-status')
        return dict(id=link['id'], digest=receipts._history_digest(status), confirm=True)

    def issue(self, options):
        result = self.post('reach-receipt', **options)
        self.assertEqual(set(result), {'receipt'})
        return dict(result['receipt'], digest=options['digest'])

    def verify(self, *rows):
        return self.post('reach-verify', receipts=list(rows))['verdict']

    def test_only_the_current_report_can_be_saved_once(self):
        options = self.check()
        for change in (dict(confirm=1), dict(extra=True), dict(digest='bad')):
            self.post('reach-receipt', 400, **(options | change))
        for change in (dict(id='0'*32), dict(digest='0'*64)):
            self.post('reach-receipt', 409, **(options | change))
        self.assertFalse(self.store.exists())
        first = self.issue(options)
        self.assertEqual(first, self.issue(options))
        self.assertEqual(first['number'], 1)
        for marker in self.secrets + [options['digest']]:
            self.assertNotIn(marker.encode(), self.store.read_bytes())
            self.assertNotIn(marker, json.dumps({k:v for k,v in first.items() if k != 'digest'}))
        if os.name == 'posix':
            self.assertEqual(self.store.stat().st_mode & 0o077, 0)
        self.assertFalse(self.share._server)
        self.assertEqual(self.verify(first), 'verified')
        self.assertEqual(self.verify(first | dict(digest='0'*64)), 'changed')
        self.assertEqual(self.verify(first | dict(tag='0'*64)), 'changed')
        self.assertEqual(self.verify(first | dict(number=2)), 'changed')
        self.assertEqual(self.verify(first | dict(stamp='0'*64)), 'changed')
        self.assertEqual(self.verify(first | dict(stamp='0'*64, tag='0'*64)), 'unknown')
        for bad in ([], [first]*13, [first | dict(number=True)], [first | dict(v=True)],
                    [first | dict(stamp='0'*63)], [first | dict(url='marker')]):
            self.post('reach-verify', 400, receipts=bad)
        second = self.issue(self.check(False))
        self.post('reach-receipt', 409, **options)
        self.assertEqual(second['number'], 2)
        self.assertEqual(self.verify(second, first), 'reverse')
        self.assertEqual(self.verify(first, first), 'duplicate')
        self.assertEqual(self.verify(first, second), 'verified')
        self.preview.restore._owner_id = 'another-owner'
        self.assertEqual(self.verify(first), 'unknown')
        self.preview.restore._owner_id = None
        self.share.settings.origin = 'https://127.0.0.2:8443'
        self.assertEqual(self.verify(first), 'different')
        other = self.issue(self.check())
        self.share.settings = None
        self.assertEqual(self.verify(first, other), 'different')
        self.assertEqual(self.verify(first, second), 'verified')

    def test_pending_unused_missing_and_inaccessible_records(self):
        reach = self.share._reach
        link = reach.issue(ports=(8443, 8444))
        reach.begin(link['ticket'], peer='127.0.0.1', variants=True)
        status = self.post('reach-status')
        options = dict(id=link['id'], digest=receipts._history_digest(status), confirm=True)
        self.post('reach-receipt', 409, **options)
        self.assertFalse(self.store.exists())
        for started in (True, False):
            if not started:
                link = reach.issue(ports=(8443, 8444))
            status = self.post('reach-revoke', id=link['id'], confirm=True)
            self.assertEqual(len(status['session']['attempts']), int(started))
            result = self.issue(dict(id=link['id'], digest=receipts._history_digest(status), confirm=True))
            self.assertEqual(self.verify(result), 'verified')
        self.store.rename(self.store.with_suffix('.offline'))
        self.assertEqual(self.verify(result), 'unknown')
        self.assertFalse(self.store.exists())

    def test_read_only_lookup_bound_and_corruption(self):
        row = dict(v=1, number=1, stamp='0'*64, tag='1'*64, digest='2'*64)
        self.assertEqual(self.verify(row), 'unknown')
        self.assertFalse(self.store.parent.exists())
        with patch.object(receipts, '_WINDOW', 2):
            first, second, third = (self.issue(self.check()) for _ in range(3))
            self.assertEqual(self.verify(first), 'stale')
            self.assertEqual(self.verify(second, third), 'verified')
            with sqlite3.connect(self.store) as db:
                self.assertEqual(db.execute('SELECT high,length(servers) FROM issuer_v1').fetchall(), [(3, 64)])
                db.execute('UPDATE issuer_v1 SET high=2')
            db.close()
            self.assertEqual(self.verify(second), 'unknown')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_browser_after_desktop_restart_without_sharing(self):
        from playwright.sync_api import expect, sync_playwright

        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)

        def desktop():
            base = str(self.server.client.base_url).rstrip('/') + '/'
            context = chrome.new_context(locale='en-US', service_workers='block', accept_downloads=True)
            self.addCleanup(context.close)
            context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
            page = context.new_page()
            page.set_default_timeout(10000)
            page.goto(base + '#sources')
            page.locator('#vpn-preview').get_by_role('button', name='VPN setup', exact=True).click()
            return page

        self.check()
        page = desktop()
        save = page.locator('#reach-saveReceipt')
        page.once('dialog', lambda d: d.dismiss())
        save.click()
        self.assertFalse(self.store.exists())
        saved = []
        for number in [1, 1, 2, 3]:
            if number > 1:
                self.check(False)
                with page.expect_response(lambda r: r.url.endswith(fixture.URL) and
                                           r.request.post_data_json['action'] == 'reach-status'):
                    page.locator('#reach-refresh').click()
            page.once('dialog', lambda d: d.accept())
            with page.expect_download() as downloaded:
                save.click()
            path = self.home / f'private-marker-{len(saved)}.json'
            downloaded.value.save_as(path)
            raw = path.read_text()
            self.assertEqual(json.loads(raw)['receipt']['number'], number)
            self.assertEqual(downloaded.value.suggested_filename, 'https-checks.json')
            for marker in filter(None, self.secrets):
                self.assertNotIn(marker, raw)
            saved.append(path)
        self.assertEqual(saved[0].read_bytes(), saved[1].read_bytes())
        page.close()
        self.server.close()
        self.open_server()
        page = desktop()
        panel = page.locator('#reach-compare')
        panel.locator('summary').click()
        expect(page.locator('#reach-issue')).to_have_count(0)
        picker = panel.locator('input')
        display = panel.get_by_role('status')
        output = panel.get_by_role('button', name='Save comparison (JSON)')
        requests = []
        page.on('request', lambda req: requests.append(req.post_data_json)
                if req.method == 'POST' and req.url.endswith(fixture.URL) else None)
        for i, count in [(0, 1), (1, 1), (3, 2)]:
            picker.set_input_files(saved[i])
            expect(display).to_contain_text(f'{count}/12')
            expect(display).to_contain_text('Latest receipt · #3')
        expect(panel).to_contain_text('Skipped receipts · 1')
        expect(panel).to_contain_text('An older receipt')
        with page.expect_download() as downloaded:
            output.click()
        raw = downloaded.value.path().read_text()
        result = json.loads(raw)
        self.assertEqual(result['order'], 'receipt_issuance')
        self.assertTrue(result['same_server_verified'])
        self.assertFalse(result['same_device_verified'])
        self.assertEqual(result['sessions'][1]['attempts'][0]['changes'], [None, None])
        self.assertEqual(result['ports'][1]['lost'], 0)
        for marker in ('private-marker', '"stamp"', '"tag"', '"digest"', '127.0.0.1',
                       json.loads(saved[0].read_text())['receipt']['tag']):
            self.assertNotIn(marker, raw + panel.inner_html())
        picker.set_input_files(saved[2])
        expect(display).to_contain_text('Receipts out of order')
        expect(output).to_be_disabled()
        for i in (0, 2):
            picker.set_input_files(saved[i])
            expect(display).to_contain_text(f'{1+i//2}/12')
        expect(panel).to_contain_text('Confirmation lost since the previous check')
        altered = json.loads(saved[3].read_text())
        altered['attempts'][0]['rtt_ms'] += 1
        saved[3].write_text(json.dumps(altered))
        picker.set_input_files(saved[3])
        expect(display).to_contain_text('report or receipt has changed')
        expect(output).to_be_disabled()
        picker.set_input_files(saved[0])
        expect(display).to_contain_text('1/12')
        del altered['receipt']
        saved[3].write_text(json.dumps(altered))
        picker.set_input_files(saved[3])
        expect(display).to_contain_text('separately')
        picker.set_input_files(saved[3])
        expect(display).to_contain_text('No receipt')
        for body in requests:
            if body != {'action':'wake-status'}:
                self.assertEqual(body['action'], 'reach-verify')
                for item in body['receipts']:
                    self.assertEqual(set(item), {'v', 'number', 'stamp', 'tag', 'digest'})
