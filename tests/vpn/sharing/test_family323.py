"""One private HTTPS invitation from the owner's desktop to a disposable recipient."""
import base64
import hmac
import json
import os
import shutil
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx

from proxy_workbench.vpn.sharing import (
    device_attention, usage as device_usage, invite_page as vpn_invite_page, server as vpn_subscription,
)
from tests.project import test_device247 as activation
from tests.project import test_handoff225 as handoff
from tests.vpn.sharing import test_invite_links139 as links
from tests.support import web_support


@unittest.skipUnless(shutil.which('node'), 'node required for the recipient script')
class InstallationHint(unittest.TestCase):
    def test_fragment_only_suggests_an_app_and_never_controls_import(self):
        dom = links.DOM.replace("hash:'#'+ticket", "hash:'#'+ticket+override.hint").replace(
            'await elements.claim.click();', """
            const guide = elements.guide.textContent;
            if (!elements.claim.disabled) await elements.claim.click();"""
        ).replace('return {e:elements,', 'return {guide, e:elements,')
        web_support.node_ok('const script=' + json.dumps(vpn_invite_page.script().decode()) +
                            ';const media=' + json.dumps(vpn_subscription._TYPES) + ';\n' + dom + r"""
        (async()=>{
          for (const hint of ['~unknown','~clash~links','~clash?extra','~sing-box/']) {
            const page = await recipient('clash', {hint});
            assert.equal(page.e.claim.disabled, true);
            assert.equal(page.calls.length, 0);
          }
          const page = await recipient('sing-box', {hint:'~base64'});
          assert.match(page.guide, /Hiddify/);
          assert.doesNotMatch(page.e.guide.textContent, /Hiddify/);
          assert.equal(page.e.open.textContent, 'Open in sing-box');
          await page.e.check.click();
          await page.e.open.click();
          assert.deepEqual(page.handoffs,
            ['sing-box://import-remote-profile?url=' + encodeURIComponent(page.address) + '#Proxy%20Workbench']);
          page.privatePage();
        })();
        """)


class FamilyInvitation(unittest.TestCase):
    start = handoff.Handoff.start
    grant = handoff.Handoff.grant
    post = handoff.Handoff.post
    claim = handoff.Handoff.claim
    record = handoff.Handoff.record
    activate = handoff.Handoff.activate
    devices = handoff.Handoff.devices
    compose = handoff.Handoff.compose
    counts = handoff.Handoff.counts
    interrupt = handoff.Handoff.interrupt

    def setUp(self):
        handoff.Handoff.setUp(self)
        self.enterContext(patch.object(self.preview, '_clock', lambda: self.now))
        self.options.update(selection=self.entries[:1], minutes=1440, device_limit_mb=12)

    def advance(self, seconds):
        self.now += seconds
        self.record(0, 'DE')

    def test_sing_box_update_keeps_the_verified_page_on_its_original_revision(self):
        # Replay the request order observed in SFA 1.14.10 on loopback.
        # Only the separate Android run can check the file saved by the app.
        self.options.update(format='sing-box', selection=self.entries[:2])
        del self.options['device_limit_mb']
        issued = self.post('invite', **self.options, confirm_share=True)
        key = issued['grant']['id']
        claim = self.claim(urlsplit(issued['invitation']).fragment).json()
        page = activation.Activation.check(self, claim)
        self.assertEqual(page.status_code, 200)
        challenge = bytes.fromhex(page.headers[activation.HEADER])
        activation.Activation.receive(self, hmac.digest(challenge, page.content, 'sha256').hex())
        checked = self.devices()[key]
        self.assertIsInstance(checked['activation']['verified_at'], int)
        self.assertEqual(checked['profile_refresh']['number'], 0)
        self.assertEqual(checked['delivery']['reply'], 'waiting')

        self.assertEqual(self.remote.get(claim['url']).content, page.content)
        created = self.devices()[key]
        self.assertEqual(created['profile_refresh']['number'], 1)
        self.assertEqual(created['delivery']['reply'], 'sent')
        saved = self.compose(key, 0, [1], 1)
        self.assertTrue(saved['pending'])
        pending = self.devices()[key]
        self.assertEqual(pending['profile_refresh']['result'], 'waiting')
        self.assertFalse(pending['handoff']['files']['profile']['full']['current'])

        updated = self.remote.get(claim['url'])
        self.assertEqual(updated.status_code, 200)
        self.assertNotEqual(updated.content, page.content)
        current = self.devices()[key]
        self.assertEqual(current['activation'], checked['activation'])
        self.assertEqual(current['profile_refresh']['number'], 2)
        files = current['handoff']['files']
        self.assertEqual(files['page_profile']['full'],
                         dict(checked['handoff']['files']['page_profile']['full'], current=False))
        self.assertTrue(files['profile']['full']['current'])
        self.assertEqual(files['profile']['full']['revision'], 1)
        self.assertEqual(files['profile']['full']['members'], saved['members'][:1])

    def test_only_user_navigation_can_open_an_invitation_from_another_site(self):
        issued = self.post('invite', **self.options, confirm_share=True)
        ticket = urlsplit(issued['invitation']).fragment
        for site in ('cross-site', 'same-site'):
            headers = {'Sec-Fetch-Site': site, 'Sec-Fetch-Mode': 'navigate',
                       'Sec-Fetch-Dest': 'document', 'Sec-Fetch-User': '?1'}
            response = self.remote.get('/invite', headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertIn('no-store', response.headers['cache-control'])
            self.assertTrue(all(value not in response.text for value in (ticket, 'pwg_', 'grt_')))
            for name in ('Sec-Fetch-User', 'Sec-Fetch-Mode', 'Sec-Fetch-Dest'):
                incomplete = {k: v for k, v in headers.items() if k != name}
                blocked = self.remote.get('/invite', headers=incomplete)
                self.assertEqual(blocked.status_code, 403)
                if name == 'Sec-Fetch-User':
                    self.assertIn('Open the original link directly', blocked.text)
                    self.assertIn('Откройте исходную ссылку', blocked.text)
                    self.assertNotIn(ticket, blocked.text)
                else:
                    self.assertFalse(blocked.content)
            for name, value in (('Sec-Fetch-Dest', 'iframe'), ('Sec-Fetch-Mode', 'cors'),
                                ('Sec-Fetch-User', '?0'), ('Cookie', 'demo'), ('Authorization', 'demo')):
                self.assertEqual(self.remote.get('/invite', headers={**headers, name: value}).status_code, 403)
            self.assertEqual(self.remote.get('/invite.js', headers=headers).status_code, 403)
            request = self.remote.post('/claim', headers=dict(headers, Origin=self.tls.origin), json={'ticket': ticket})
            self.assertEqual(request.status_code, 403)
        self.assertEqual(self.devices()[issued['grant']['id']]['invitation'], 'pending')
        claim = self.claim(ticket)
        self.assertEqual(claim.status_code, 200)
        self.assertEqual(self.remote.get(claim.json()['url'], headers=headers).status_code, 403)
        self.assertEqual(self.claim(ticket).status_code, 404)

    def test_named_device_three_days_since_last_external_check_after_renewals(self):
        key, url = self.activate()
        self.post('label', id=key, name='Family tablet', confirm=True)
        self.advance(59)
        self.assertEqual(self.remote.get(url, headers=handoff.PAGE).status_code, 200)
        self.advance(3540)
        self.assertNotIn('refresh_gap', self.devices()[key])
        self.advance(1)
        self.assertEqual(self.remote.get(url, headers=handoff.STARTUP).status_code, 200)
        self.assertEqual(self.devices()[key]['refresh_gap'], {'hours': 1, 'first': True})
        first = self.remote.get(url)
        self.assertEqual(first.status_code, 200)
        self.assertNotIn('refresh_gap', self.devices()[key])
        self.compose(key, 0, [1], 1)  # Four-hour interval, same profile.
        self.advance(4 * 3600 - 1)
        self.assertNotIn('refresh_gap', self.devices()[key])
        self.advance(1)
        self.assertEqual(self.devices()[key]['refresh_gap'], {'hours': 4, 'first': False})
        conditional = {'If-None-Match': first.headers['etag']}
        self.assertEqual(self.remote.get(url, headers=conditional).status_code, 304)
        self.assertNotIn('refresh_gap', self.devices()[key])
        checked = int(self.now)
        self.advance(3600)
        with self.interrupt(), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(url)
        self.assertEqual(self.devices()[key]['profile_refresh']['result'], 'write_failed')
        for hours in (16, 20, 20):
            self.advance(hours * 3600)
            self.post('renew', id=key, minutes=1440, confirm=True)
        self.advance(15 * 3600)
        before = self.counts(key)
        for _ in range(2):
            row = self.devices()[key]
            self.assertEqual(row['device_name'], 'Family tablet')
            self.assertEqual(row['refresh_gap'], {'hours': 72, 'first': False})
            self.assertEqual(row['profile_refresh']['checked_at'], checked)
            self.assertNotIn('needs_attention', row)
            self.assertTrue(all(v not in json.dumps(row) for v in ('inv_', 'pwg_', self.tls.origin)))
        self.assertEqual(self.counts(key), before)
        self.assertEqual(self.remote.get(url, headers=conditional).status_code, 304)
        self.assertNotIn('refresh_gap', self.devices()[key])
        self.assertNotIn('needs_attention', self.devices()[key])
        fresh, _ = self.activate()
        self.post('revoke', id=key, confirm=True)
        self.assertEqual(self.remote.get(url).status_code, 404)
        self.assertEqual(set(self.devices()), {fresh})
        self.assertNotIn('refresh_gap', self.devices()[fresh])

    def test_expiry_and_clock_errors_do_not_create_attention(self):
        key, url = self.activate(minutes=60)
        row = self.devices()[key]
        for now in (None, False, -1, row['activation']['at'] - 1):
            self.assertIsNone(device_attention.invitation_gap(row, at=now))
        self.advance(3600)
        self.assertNotIn(key, self.devices())
        self.assertEqual(self.remote.get(url).status_code, 404)

    def test_gateway_budget_stops_only_the_invited_device(self):
        key, url = self.activate()
        other, _ = self.activate()
        ledger = device_usage.DeviceUsageStore(self.home, clock=self.preview._now)
        ledger.start_session(key, 'ses_family', source_kind='local_gateway',
                             meter_id='gw-' + 'b' * 32, require_access=True)
        ledger.end_session('ses_family', bytes_up=200_000, bytes_down=11_800_000, requests=1)
        review = self.remote.post('/invite/status', headers={'Origin': self.tls.origin},
                                  json={'token': url.rsplit('/', 1)[-1]})
        self.assertEqual(review.status_code, 200)
        self.assertEqual((review.json()['remaining'], review.json()['port']), (0, 'exhausted'))
        self.assertEqual(self.devices()[key]['delivery'], review.json())
        blocked = self.owner.post('/api/personal/connect', json={
            'ids': [self.entries[0]['id']], 'confirm': True, 'hard_limit': True, 'device_id': key})
        self.assertEqual(blocked.json().get('code'), 'budget_exhausted')
        self.assertIsNone(self.desk.listener)
        self.assertEqual(ledger.check_access(other)['remaining_bytes'], 12_000_000)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_android_chrome(self):
        self.browser_flow('clash')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_signed_hiddify_android(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        from proxy_workbench.vpn.sharing import invite_guides as vpn_invite_guides
        from tests.vpn.sharing.test_guides237 import SignedGuides
        self.now = int(self.now) + 1
        self.file, self.data = self.home / 'catalog.json', self.home
        self.key = Ed25519PrivateKey.generate()
        public = self.key.public_key().public_bytes_raw().hex()
        self.enterContext(patch.dict(os.environ, {vpn_invite_guides.PUBLIC_KEY: public}))
        row = {'language': 'ru', 'platform': 'android', 'client': 'hiddify',
               'url': 'https://hiddify.com/app/How-to-install-Hiddify-app/',
               'note': 'Проверьте издателя Hiddify.'}
        SignedGuides.install(self, SignedGuides.signed(self, entries=[dict(row, platform='ios')]), 'invalid_guide')
        SignedGuides.install(self, SignedGuides.signed(self, entries=[row]))
        self.browser_flow('base64')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_WEBKIT') == '1', 'WebKit tests are opt-in')
    def test_ios_webkit(self):
        self.browser_flow('sing-box')

    def browser_flow(self, kind):
        from playwright.sync_api import expect, sync_playwright
        ios = kind == 'sing-box'
        runtime = self.enterContext(sync_playwright())
        if ios:
            browser = runtime.webkit.launch(
                headless=True, executable_path=os.environ.get('PROXY_WORKBENCH_TEST_WEBKIT_EXECUTABLE'))
        else:
            browser = runtime.chromium.launch(channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
                '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(browser.close)
        owner = str(self.owner.base_url).rstrip('/') + '/'
        errors = []

        def page_for(origin, message=None, **options):
            context = browser.new_context(service_workers='block', **options)
            self.addCleanup(context.close)
            context.set_default_timeout(10000)
            context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin) else r.abort())
            context.on('request', lambda r: errors.append('outside')
                       if not r.url.startswith(origin) and r.url != message else None)
            # Never touch the system clipboard or start a native client.
            context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
              value:{writeText:async text => {window.copied=text;}}
            });""")
            page = context.new_page()
            page.on('pageerror', lambda e: errors.append(type(e).__name__))
            return page

        lang, platform = ('en', 'ios') if ios else ('ru', 'android')
        desktop = page_for(owner, locale='en-US')
        desktop.goto(owner + '#sources')
        panel = desktop.locator('#vpn-preview')

        def button(name):
            return panel.get_by_role('button', name=name, exact=True)

        button('VPN setup').click()
        panel.get_by_role('checkbox', name='QA').check()
        panel.get_by_label('Device profile format').select_option(kind)
        panel.get_by_label('Lifetime in minutes').fill('1440')
        panel.get_by_label('Optional device limit in MB').fill('12')
        panel.get_by_label('I trust these personal proxies for this operation.').check()
        desktop.once('dialog', lambda d: d.accept())
        button('Invite a device via HTTPS').click()
        expect(panel).to_contain_text('Waiting for activation')
        key, = self.devices()
        cut = key[-8:]
        pending = self.devices()[key]['grant']
        self.assertEqual(pending['expires_at'] - pending['created_at'], 1440 * 60)
        usage = device_usage.DeviceUsageStore(self.home, read_only=True, clock=self.preview._now)
        self.assertEqual(usage.check_access(key)['remaining_bytes'], 12_000_000)
        panel.get_by_label('Device name · ' + cut).fill('Family tablet')
        button('Save name · ' + cut).click()
        expect(panel).to_contain_text('Device name saved')
        desktop.select_option('#invite-print-language', lang)
        desktop.select_option('#invite-print-platform', platform)
        panel.get_by_text('Add screenshots to the guide (optional)', exact=True).click()
        # A cropped, non-secret fixture label exercises the owner's existing screenshot flow.
        sample = panel.get_by_text('Install the app', exact=True).first.screenshot()
        panel.get_by_label('Install the app', exact=True).set_input_files(
            {'name': 'private-test.png', 'mimeType': 'image/png', 'buffer': sample})
        desktop.once('dialog', lambda d: d.accept())
        button('Attach to this invitation').click()
        expect(panel).to_contain_text('Screenshots attached')
        desktop.evaluate("""() => {
          new MutationObserver(() => {
            const frame = document.querySelector('#vpn-preview iframe');
            if (frame) frame.contentWindow.print = () => {
              window.sheet = frame.contentDocument.documentElement.outerHTML;
              document.body.dataset.printed = 'yes';
              frame.contentWindow.dispatchEvent(new Event('afterprint'));
            };
          }).observe(document.querySelector('#vpn-preview'), {childList:true, subtree:true});
        }""")
        button('Print invitation').click()
        expect(desktop.locator('body')).to_have_attribute('data-printed', 'yes')
        sheet = desktop.evaluate('window.sheet')
        if kind == 'base64':
            self.assertTrue('Проверьте издателя Hiddify.' in sheet and 'версия 7' in sheet)
        self.assertTrue(all(marker not in sheet for marker in ('inv_', 'pwg_', 'Family tablet', 'private-test.png')))
        self.assertTrue(('Check connection' if ios else 'Проверить подключение') in sheet)
        self.assertIn('data:image/png;base64,', sheet)
        if not ios:
            paper = desktop.context.new_page()
            paper.set_content(sheet)
            path = self.home / 'invitation.pdf'
            paper.pdf(path=path, format='A4')
            pdf = path.read_bytes()
            self.assertTrue(pdf.startswith(b'%PDF') and pdf.rstrip().endswith(b'%%EOF'))
            self.assertFalse(any(value in pdf for value in (b'inv_', b'pwg_', b'private-test.png')))
            paper.close()
        link = web_support.decode_qr(sheet)
        button('Copy invitation').click()
        self.assertTrue(desktop.evaluate('window.copied') == link)
        self.assertEqual(self.counts(key), (0, 0))

        device = runtime.devices['iPhone 13' if ios else 'Pixel 5']
        message = 'http://127.0.0.1:12345/message'
        phone = page_for(self.tls.origin + '/', message, locale='en-US' if ios else 'ru-RU',
                         ignore_https_errors=ios, **device)
        mail = '<meta name="viewport" content="width=device-width, initial-scale=1">'
        mail += f'<a style="display:block;padding:28px" href="{link}">Open</a>'
        phone.route(message, lambda r: r.fulfill(content_type='text/html', body=mail))
        phone.goto(message)
        with phone.expect_response(self.tls.origin + '/invite') as landing:
            phone.get_by_role('link').tap()
        if ios and 'sec-fetch-user' not in landing.value.request.all_headers():
            # WebKit may omit the gesture. Open the original QR in a new tab.
            self.assertEqual(landing.value.status, 403)
            expect(phone.locator('body')).to_contain_text('Open the original link directly')
            self.assertEqual(self.devices()[key]['invitation'], 'pending')
            phone = phone.context.new_page()
            phone.on('pageerror', lambda e: errors.append(type(e).__name__))
            self.assertEqual(phone.goto(link).status, 200)
        else:
            self.assertEqual(landing.value.status, 200)
        expect(phone.locator('#language')).to_have_value(lang)
        expect(phone.locator('#platform')).to_have_value(platform)
        note, publisher = {'sing-box': ('App Store', 'sing-box'), 'clash': ('mobile-kit', 'Clash Meta for Android'),
                           'base64': ('Проверьте издателя Hiddify.', 'Hiddify')}[kind]
        expect(phone.locator('#guide')).to_contain_text(note)
        expect(phone.locator('#sources a')).to_have_count(1)
        expect(phone.locator('#sources a')).to_have_text(publisher)
        phone.locator('#transfer summary').click()
        self.assertTrue(web_support.decode_qr(phone.locator('#code').inner_html()) == link)
        self.assertTrue(phone.url == self.tls.origin + '/invite')
        self.assertEqual(self.devices()[key]['invitation'], 'pending')
        with phone.expect_response('**/claim') as claim:
            phone.locator('#claim').click()
        self.assertEqual(claim.value.status, 200)
        png = base64.b64decode(claim.value.json()['pictures']['installImage'])
        self.assertNotIn(b'eXIf', png)
        expect(phone.locator('#copy')).to_be_disabled()
        expect(phone.locator('#pictures figcaption')).to_have_text('Install the app' if ios else 'Установка приложения')
        ticket, hint = urlsplit(link).fragment.split('~')
        self.assertEqual(hint, kind)
        self.assertEqual(self.claim(ticket).status_code, 404)
        with phone.expect_response('**/invite/verified') as verified:
            phone.locator('#check').click()
        self.assertEqual(verified.value.status, 204)
        self.assertIsInstance(self.devices()[key]['activation']['verified_at'], int)
        if kind == 'base64':
            expect(phone.locator('#open')).to_be_hidden()
            phone.select_option('#client', 'hiddify')
            expect(phone.locator('#open')).to_have_text('Открыть в Hiddify')
            expect(phone.locator('#sources a')).to_have_count(0)
        phone.locator('#copy').click()
        self.assertTrue(phone.evaluate('window.copied') == claim.value.json()['url'])
        url = claim.value.json()['url']
        with phone.expect_response('**/invite/status') as summary:
            phone.locator('#review').click()
        info = summary.value.json()
        self.assertEqual((info['reply'], info['remaining'], info['observed']), ('waiting', 12_000_000, False))
        self.assertEqual(int(info['expires_at']), pending['expires_at'])
        self.assertNotIn('Family tablet', phone.content())
        self.assertNotIn('refresh_gap', info)
        expect(phone.locator('#delivery')).to_contain_text('Route use is unconfirmed' if ios else
                                                          'Использование маршрута не подтверждено')
        phone.locator('#trouble').click()
        expect(phone.locator('#verdict')).to_contain_text('owner' if ios else 'владельцу')
        check = button('Check activation · ' + cut)
        check.click()
        expect(panel).to_contain_text('No external profile request since the page download')
        self.assertEqual(self.counts(key), (1, 1))
        self.now += 3600
        check.click()
        expect(panel).to_contain_text('Family tablet · Activated 1 hour ago')
        expect(panel).to_contain_text('Ask the recipient to refresh the subscription in the app')
        self.entries = self.selection
        self.advance(1)
        first = self.remote.get(url)
        self.assertEqual(first.status_code, 200)
        check.click()
        expect(panel).to_contain_text('Server sent the full profile')
        expect(panel).not_to_contain_text('Activated 1 hour ago')
        self.advance(7200)
        check.click()
        expect(panel).to_contain_text('Family tablet · Last successful profile request')
        expect(panel).to_contain_text('2 hours ago')
        for hours in (18, 20, 20):
            self.advance(hours * 3600)
            panel.get_by_label('Minutes from now · ' + cut).fill('1440')
            desktop.once('dialog', lambda d: d.accept())
            with desktop.expect_response(lambda r: r.url.endswith('/api/personal/vpn-preview') and
                                         r.request.post_data_json.get('action') == 'renew') as renewed:
                button('Change lifetime · ' + cut).click()
            self.assertEqual(renewed.value.status, 200)
        self.advance(12 * 3600)
        button('Refresh').click()
        expect(panel).to_contain_text('Family tablet · Last successful profile request')
        expect(panel).to_contain_text('3 days ago')
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': first.headers['etag']}).status_code, 304)
        check.click()
        expect(panel).to_contain_text('HTTP 304 · no file sent')
        expect(panel).to_contain_text('Client receipt and import are unconfirmed')
        expect(panel).not_to_contain_text('Last successful profile request')
        self.assertEqual(self.counts(key), (3, 2))
        self.options.update(selection=self.selection)
        other, _ = self.activate()
        desktop.once('dialog', lambda d: d.accept())
        button('Revoke · ' + cut).click()
        expect(check).to_have_count(0)
        self.assertEqual(self.remote.get(url).status_code, 404)
        self.assertEqual(set(self.devices()), {other})
        self.assertEqual(errors, [])
