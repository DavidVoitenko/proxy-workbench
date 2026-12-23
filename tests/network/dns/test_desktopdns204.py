"""Approved transfer → Desktop → real loopback TLS measurement and atomic pair."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.dns import lab as dns_lab
from proxy_workbench.base import file_vault
from tests.network.dns import test_region_dns185 as fixture


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class DesktopRegionalDNS(unittest.TestCase):
    free_port = staticmethod(fixture.RegionalDesktopPair.free_port)
    serve = fixture.RegionalDesktopPair.serve
    answers = staticmethod(fixture.RegionalDesktopPair.answers)
    select_dns = fixture.RegionalDesktopPair.select_dns
    post = fixture.RegionalDesktopPair.post

    def setUp(self):
        fixture.RegionalDesktopPair.setUp(self)  # includes the offline guard and a private vault
        self.sender = self.data / 'sender'
        self.sender.mkdir(mode=0o700)
        self.stage = self.data / 'dns-region'
        if os.name == 'nt':
            from proxy_workbench.base.storage.private_windows import _Windows
            _Windows(self.stage)._mkdir(self.stage)
        else:
            self.stage.mkdir(mode=0o700)
        self.approval = self.stage / 'approval.json'
        self.prepare(7, 'dot')
        item, = self.post(dict(action='status'))['accounts']
        self.preview = dict(action='region-preview', ids=[item['id']], expected_accesses=[['file', item['revision']]])

    def prepare(self, revision, transport, **previous):
        self.select_dns(transport)
        with patch.object(self, 'data', self.sender):
            fixture.RegionalDesktopPair.install(self, revision, transport)
        release = self.sender / 'package.json'
        digest = hashlib.sha256(release.read_bytes()).hexdigest()
        args = ['region-presets', 'import-dns', str(release), '--data', str(self.data), '--country', 'DE',
                '--public-key', self.key, '--sha256', digest]
        with redirect_stdout(StringIO()) as preview:
            self.assertEqual(__main__.main(args), 0)
        with redirect_stdout(StringIO()):
            self.assertEqual(__main__.main(args + ['--confirm-import', json.loads(preview.getvalue())['preview_sha256']]), 0)
        approval = dict(schema=1, country='DE', profile='office', revision=revision, public_key=self.key,
                        release_sha256=digest, binding_sha256=json.loads(self.saved.read_bytes())['binding_sha256'],
                        ca_sha256=hashlib.sha256(self.ca_file.read_bytes()).hexdigest(), **previous)
        for name, blob in [('device.yaml', self.source.read_bytes()), ('gateway.json', self.saved.read_bytes()),
                           ('lab-ca.pem', self.ca_file.read_bytes()), ('cases.json', self.questions.read_bytes()),
                           ('approval.json', json.dumps(approval).encode())]:
            path = self.stage / name
            if os.name == 'nt' and not path.exists():
                from proxy_workbench.network.dns import lab_windows as dns_lab_windows
                dns_lab_windows.publish_file(path, self.stage.lstat(), blob, lambda: None)
            else:
                path.write_bytes(blob)
            path.chmod(0o600)

    def approved(self):
        reply = self.post(self.preview)
        self.assertNotIn(self.key, str(reply))
        self.assertEqual(reply['region']['server'], self.server.address)
        self.assertNotIn('report', reply)
        return dict(self.preview, action='region-apply', review=reply['review'], confirm=True)

    def test_exact_consent_session_and_private_files(self):
        for change in (dict(server=self.server.address), dict(public_key=self.key), dict(path=str(self.stage)),
                       dict(confirm=1), dict(review='wrong'), dict(expected_accesses=[['file', True]])):
            body = self.approved()
            self.post(dict(body, **change), 400)
            self.post(body, 400)
        body = self.approved()
        self.post({}, route='vault-lock')
        self.post(dict(password=fixture.desktop.fixture.broker.PASSWORD), route='vault-unlock')
        self.post(body, 400)
        body = self.approved()
        (self.stage / 'cases.json').write_bytes(self.questions.read_bytes() + b' ')
        self.post(body, 400)
        original = json.loads(self.approval.read_bytes())
        for field in ('release_sha256', 'binding_sha256', 'public_key', 'ca_sha256', 'profile', 'server'):
            self.approval.write_text(json.dumps(dict(original, **{field: '0' * 64})))
            self.post(self.preview, 400)
        self.approval.write_text(json.dumps(original))
        body = self.approved()
        fixture.RegionalDesktopPair.install(self, 8, 'dot')
        self.post(body, 400)
        self.assertEqual(self.server.received, [])
        self.assertFalse(self.folder.exists())

    def test_bad_signature_even_when_file_digest_matches(self):
        old, = (self.data / 'region-presets').glob('*.json')
        release = json.loads(old.read_bytes())
        release['countries']['DE']['warning']['en'] = 'Changed'
        raw = json.dumps(release).encode()
        digest = hashlib.sha256(raw).hexdigest()
        old.write_bytes(raw)
        old.rename(old.with_name(f'{7:016d}-{digest}.json'))
        approval = json.loads(self.approval.read_bytes())
        self.approval.write_text(json.dumps(dict(approval, release_sha256=digest)))
        self.post(self.preview, 400)
        self.assertEqual(self.server.received, [])
        self.assertFalse(self.folder.exists())

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'atomic exchange')
    def test_new_confirmation_measurements_and_atomic_refresh(self):
        first = self.approved()
        self.assertEqual(self.server.received, [])
        saved = self.post(first)
        self.assertEqual(saved['report']['profile']['status'], 'written')
        self.post(first, 400)
        self.assertEqual(len(self.server.received), 2)
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        self.prepare(8, 'doh', previous_revision=7, previous_binding_sha256=saved['region']['binding_sha256'])
        self.post(first, 400)
        with patch.object(self.server, 'zone', self.answers(A=[])):
            failed = self.post(self.approved())['report']
        self.assertEqual(failed['profile']['status'], 'refused')
        self.assertEqual(failed['summary']['outcomes'], {'answer_mismatch': 2})
        real = dns_lab._run_single

        def race(*args):
            result = real(*args)
            self.approval.write_bytes(self.approval.read_bytes() + b' ')
            return result

        with patch.object(dns_lab, '_run_single', race):
            self.assertEqual(self.post(self.approved(), 409)['code'], 'preview_expired')
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.folder.iterdir()})
        updated = self.post(self.approved())
        self.assertEqual(updated['report']['profile']['status'], 'updated')
        self.assertEqual(updated['report']['summary']['latency_ms']['samples'], 2)
        self.assertEqual(updated['region']['revision'], 8)
        pair = json.loads((self.folder / 'gateway.json').read_bytes())
        self.assertEqual((pair['server'], pair['transport']), (self.server.address, 'doh'))
        self.assertEqual(updated['region']['binding_sha256'], pair['binding_sha256'])
        self.assertEqual(self.post(self.approved())['report']['profile']['status'], 'unchanged')
        self.assertIsNone(self.post({}, route='listener-status')['listener'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_review_confirm_report_and_reopen(self):
        from playwright.sync_api import expect, sync_playwright
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        url = f'http://127.0.0.1:{self.web.server.server_port}/'
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(8000)
        errors = []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        page.goto(url + '#gateway')
        card = page.locator('#dns-gateway')

        def click(name):
            card.get_by_role('button', name=name, exact=True).click()

        click('Check status')
        card.locator('select').select_option(index=1)
        click('Review signed DNS revision')
        expect(card).to_contain_text('DE · office · v7')
        expect(card).to_contain_text(self.server.address)
        expect(card).to_contain_text('Review')
        self.assertEqual(self.server.received, [])
        expect(card.get_by_role('button', name='Measure and apply DNS')).to_be_disabled()
        card.get_by_role('checkbox').check()
        click('Measure and apply DNS')
        expect(card).to_contain_text('2/2')
        expect(card).to_contain_text('p95')
        self.assertEqual(len(self.server.received), 2)
        pin = json.loads((self.folder / 'gateway.json').read_bytes())['binding_sha256']
        expect(card).to_contain_text(pin)
        click('Check status')
        card.locator('select').select_option(index=1)
        card.locator('input[type=text]').fill(pin)
        click('Review without DNS queries')
        expect(card.get_by_role('button', name='Start personal gateway')).to_be_disabled()
        self.assertFalse(errors)
