"""Signed notes with disposable keys and the regular owner and HTTPS recipient routes."""
import base64
import contextlib
import io
import json
import os
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.vpn.sharing import invite_guides as guides
from tests.vpn.sharing import test_invite_flow135 as fixture


SING = 'https://sing-box.sagernet.org/'
CLASH = 'https://github.com/MetaCubeX/ClashMetaForAndroid'
ANDROID = dict(language='en', platform='android', client='sing-box', url=SING,
               note='Choose "sing-box" in Google Play. Check the publisher.')
ROWS = [ANDROID, dict(ANDROID, language='ru', note='Проверьте издателя в Google Play.'),
        dict(ANDROID, platform='ios', note='Open the App Store on your iPhone.'),
        dict(ANDROID, client='clash', url=CLASH, note='Check the Android release.'),
        dict(ANDROID, client='clash', platform='linux', url=None, note='Ask for the Linux package.')]


class SignedGuides(unittest.TestCase):
    start = fixture.InvitationFlow.start
    grant = fixture.InvitationFlow.grant
    post = fixture.InvitationFlow.post
    invite = fixture.InvitationFlow.invite

    def setUp(self):
        fixture.InvitationFlow.setUp(self)
        self.now = int(time.time())
        self.file = self.home / 'input.json'
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw().hex()
        self.enterContext(patch.dict(os.environ, {guides.PUBLIC_KEY: self.public}))
        self.data = self.server.app.vpn_preview.subscriptions._data

    def signed(self, **updates):
        doc = dict(schema=1, revision=7, issued_at=self.now - 60, expires_at=self.now + 120, entries=ROWS)
        doc.update(updates)
        signature = self.key.sign(guides.signing_bytes(doc))
        return json.dumps(dict(doc, signature=base64.b64encode(signature).decode('ascii')), ensure_ascii=False)

    def install(self, raw, expected=None):
        self.file.write_text(raw, encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            from proxy_workbench import __main__ as entry
            result = entry.main(['invite-guides', '--data', str(self.data), '--install', str(self.file)])
        response = json.loads(out.getvalue())
        self.assertEqual(result, int(bool(expected)), response)
        if expected:
            self.assertEqual(response, dict(ok=False, code=expected))
        else:
            self.assertEqual(response, dict(ok=True, revision=json.loads(raw)['revision']))

    def test_invalid_even_when_signed(self):
        original = self.signed()
        for raw in (original.replace('Google Play', 'Other'), original.replace('"android"', '"ios"'),
                    original.replace('"language": "en"', '"language": "ru"'),
                    original.replace('"schema":', '"schema": 1, "schema":'), self.signed(extra='x')):
            self.install(raw, 'invalid_signed_catalog')
        with patch.dict(os.environ, {guides.PUBLIC_KEY: Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()}):
            self.install(original, 'invalid_signed_catalog')
        self.install(self.signed(revision=True), 'invalid_catalog')
        self.install(self.signed(expires_at=self.now), 'expired')
        self.install(self.signed(issued_at=self.now + 60), 'not_yet_valid')
        self.install('x' * 16385, 'invalid_file')
        for change in (dict(language='de'), dict(language=[]), dict(client='clash'), dict(html='markup'),
                       dict(platform='linux'), dict(note='<script>'), dict(note='private.invalid'),
                       dict(note='https://example.invalid/sub/pwg_secret'), dict(note='inv_secret'),
                       dict(url=SING + '?token=secret'), dict(url=SING + '#inv_secret'),
                       dict(url=SING + 'sub/pwg_secret'), dict(url=SING.replace('//', '//user:pw@')),
                       dict(url=SING + '%3Fsecret'), dict(url=SING + '\n'), dict(url=CLASH)):
            self.install(self.signed(entries=[dict(ANDROID, **change)]), 'invalid_guide')
        self.install(self.signed(entries=[ANDROID, ANDROID]), 'invalid_guide')
        self.assertFalse((self.data / 'invite-guides').exists())

    def test_rollback_lifetime_and_revalidation_on_https(self):
        _, ticket = self.invite()
        with patch.dict(os.environ):
            del os.environ[guides.PUBLIC_KEY]
            self.assertNotIn('data-guides', self.remote.get('/invite').text)
        self.install(self.signed())
        landing = self.remote.get('/invite')
        self.assertIn('no-store', landing.headers['cache-control'])
        self.assertIn('Check the publisher', landing.text)
        for secret in (self.public, 'signature', ticket, 'pwg_', str(self.home)):
            self.assertNotIn(secret, landing.text)
        self.install(self.signed(revision=8, expires_at=self.now + 60, entries=[ROWS[-1]]))
        self.install(self.signed(), 'revision_not_newer')
        self.install(self.signed(revision=8), 'revision_not_newer')
        self.assertIn('Ask for the Linux package', self.remote.get('/invite').text)
        self.file.write_text(self.signed(), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'revision_not_newer'):
            guides.install(self.data, self.file, now=self.now + 60)
        with patch.object(self.server.app.vpn_preview.subscriptions, '_clock', return_value=self.now + 60):
            self.assertIn('data-guides="{}"', self.remote.get('/invite').text)
        with patch.dict(os.environ):
            del os.environ[guides.PUBLIC_KEY]
            self.assertIn('data-guides="{}"', self.remote.get('/invite').text)
        latest = max((self.data / 'invite-guides').glob('*.json'))
        latest.write_text(self.signed(), encoding='utf-8')
        self.assertIn('data-guides="{}"', self.remote.get('/invite').text)
        self.install(self.signed(revision=9), 'invalid_store')

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_selection_expiry_and_claim(self):
        from playwright.sync_api import expect, sync_playwright

        self.install(self.signed())
        issued = self.post('invite', **self.options, confirm_share=True)
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/') else r.abort())
        page = context.new_page()
        requests, errors = [], []
        page.on('request', lambda r: requests.append(r.url))
        page.on('pageerror', lambda e: errors.append(type(e).__name__))
        page.set_default_timeout(5000)
        page.clock.install()
        page.goto(issued['invitation'])
        hint = page.locator('#guide')
        links = page.locator('#sources a')
        expect(hint).to_contain_text('Signed installation guide · revision 7')
        expect(hint).to_contain_text(ANDROID['note'])
        expect(links).to_have_count(2)
        page.select_option('#client', 'sing-box')
        expect(links).to_have_attribute('href', SING)
        expect(links).to_have_attribute('rel', 'noopener noreferrer')
        expect(links).to_have_attribute('target', '_blank')
        page.select_option('#language', 'ru')
        expect(hint).to_contain_text(ROWS[1]['note'])
        page.select_option('#platform', 'ios')
        expect(hint).to_contain_text('нет действующей')
        expect(links).to_have_count(0)
        page.select_option('#language', 'en')
        expect(hint).to_contain_text(ROWS[2]['note'])
        page.select_option('#client', 'clash')
        expect(links).to_have_count(0)
        page.select_option('#platform', 'linux')
        expect(hint).to_contain_text(ROWS[-1]['note'])
        expect(links).to_have_count(0)
        page.select_option('#platform', 'android')
        expect(links).to_have_attribute('href', CLASH)
        self.assertFalse(any('inv_' in value or 'pwg_' in value for value in requests))
        self.assertTrue(all(value.startswith(self.tls.origin + '/invite') for value in requests))
        page.clock.fast_forward(121000)
        expect(hint).to_contain_text('No current signed instructions')
        expect(links).to_have_count(0)
        page.select_option('#language', 'ru')
        expect(links).to_have_count(0)
        page.locator('#claim').click()
        expect(page.locator('#check')).to_be_visible()
        page.locator('#check').click()
        expect(page.locator('#copy')).to_be_enabled()
        new = self.post('invite', **self.options, confirm_share=True)
        latest = max((self.data / 'invite-guides').glob('*.json'))
        latest.write_text(self.signed().replace('Google Play', 'private.invalid'), encoding='utf-8')
        page.goto(new['invitation'])
        expect(hint).to_contain_text('No current signed instructions')
        expect(links).to_have_count(0)
        self.assertNotIn('private.invalid', page.content())
        self.assertEqual(errors, [])
