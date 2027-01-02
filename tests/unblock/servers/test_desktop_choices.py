"""Desktop choices against the shipped page, with a local service double."""
import os
from pathlib import Path
import struct
import tempfile
import time
import unittest
from unittest import mock
import zlib

from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub, node, passed


def _png_bytes(width=32, height=32):
    def chunk(kind, data):
        crc = zlib.crc32(kind + data) & 0xffffffff
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', crc)
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    raw = b''.join(b'\x00' + b'\xff\xff\xff' * width for _ in range(height))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')


def _webp_bytes(width=32, height=32):
    # Minimal valid VP8X header carrying canvas dimensions (10-byte chunk payload -> 30 bytes total).
    payload = b'\x00\x00\x00\x00' + (width - 1).to_bytes(3, 'little') + (height - 1).to_bytes(3, 'little')
    return b'RIFF' + struct.pack('<I', 4 + 8 + len(payload)) + b'WEBP' + b'VP8X' + struct.pack('<I', len(payload)) + payload


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Choices(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.web.panels import OwnerPanelsMixin

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub = Stub()
        self.stub.state.update(
            auto=dict(asked=False, running=False, steps=[], code=None),
            options=dict(mode='all', domains=[], direct_domains=[], hide_address=False, device=False),
        )
        self.addCleanup(self.assertEqual, self.stub.refused, [])
        playwright = self.enterContext(sync_playwright())
        self.browser = playwright.chromium.launch(headless=True, args=[
            '--disable-gpu', '--disable-background-networking', '--disable-sync'])
        self.addCleanup(self.browser.close)
        self.page = self._new_page('en-US')

    def _new_page(self, locale='en-US', viewport=None, init_script=None):
        page = self.browser.new_page(
            locale=locale,
            service_workers='block',
            viewport=viewport or dict(width=1440, height=900),
        )
        page.set_default_timeout(8000)
        if init_script:
            page.add_init_script(init_script)
        page.route('**/*', self.route)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(page.close)
        return page

    def route(self, route):
        request = route.request
        if not request.url.startswith(self.url):
            return route.abort()
        if request.url != self.url + 'api/unblock':
            return route.continue_()
        body = request.post_data_json
        self.assertNotIn(body['action'], ('start', 'auto.start'))
        route.fulfill(json=self.stub.handle(body))

    def open(self, sheet='', page=None):
        target = page or self.page
        target.goto(self.url + ('?ob=' + sheet if sheet else '') + '#unblock')
        target.locator('#ob-' + (sheet.split('/', 1)[0] or 'home')).wait_for()

    def test_simple_view_returns_without_changing_the_connection(self):
        from playwright.sync_api import expect
        self.page.goto(self.url)
        self.page.locator('#first-run-unblock').click()
        toggle = self.page.locator('#ob-simple')
        expect(toggle).to_be_visible()
        expect(toggle).to_have_attribute('aria-pressed', 'false')
        self.assertEqual(toggle.evaluate('el => getComputedStyle(el).textDecorationLine'), 'none')
        toggle.click()
        expect(toggle).to_have_attribute('aria-pressed', 'true')
        expect(toggle).to_have_text('Full view')
        expect(self.page.locator('#ob-connect')).to_be_visible()
        expect(self.page.locator('#ob-tile-country')).to_be_hidden()
        self.page.reload()
        expect(toggle).to_have_text('Full view')
        expect(toggle).to_have_attribute('aria-pressed', 'true')
        toggle.click()
        expect(toggle).to_have_attribute('aria-pressed', 'false')
        expect(self.page.locator('#ob-tile-country')).to_be_visible()
        expect(self.page.locator('#ob-home-ways')).to_be_visible()
        self.assertEqual(self.stub.actions(), [])

    def test_server_country_source_and_check_time(self):
        from playwright.sync_api import expect
        now = int(time.time()) - 120
        self.stub.state['nodes'] = [
            node(1, name='Exit Node', country='DE', country_checked=True, promised=None, last=dict(ok=True, latency_ms=42, code=None, at=now)),
            node(2, name='Promised Node', country='NL', country_checked=False, promised='NL', last=dict(ok=True, latency_ms=65, code=None, at=now)),
            node(3, name='Public Node', country='PL', country_checked=False, promised=None, source='public', last=dict(ok=True, latency_ms=80, code=None, at=now)),
            node(4, name='Named Node', country='FR', country_checked=False, promised=None, source='personal', last=None),
            node(5, name='Unknown Node', country=None, country_checked=False, promised=None, source='personal', last=None),
        ]
        self.stub.state['session'].update(
            running=True, phase='connected', port=17890, way='key', sites='connection',
            device=False, address_hidden=True, since=now,
            current=dict(id='n1', name='Exit Node', country='DE', latency_ms=42, source='personal', tool=None),
        )
        self.stub.replies['countries'] = dict(ok=True, countries=[dict(country='DE', count=1, working=1, own=1, latency_ms=42)], usual=[], chosen='', read_at=now, unnamed=0, due=False, read_asks=False, order='speed', banned=0, reading=False)
        self.stub.replies['countries.servers'] = lambda body: dict(
            ok=True, country='DE', known=1, left=0, can_more=False, banned=0,
            servers=[dict(id='n1', name='Exit Node', own=True, star=False, ok=True, latency_ms=42, at=now, checked=True)],
        )

        # Connected hero card must not repeat country name already shown in #ob-place-name.
        self.open()
        expect(self.page.locator('#ob-place-name')).to_have_text('Germany')
        speed_text = self.page.locator('#ob-place-speed').inner_text()
        self.assertEqual(speed_text.replace('\u00a0', ' '), 'Fast connection · 42 ms')
        told = self.page.locator('#ob-place').get_attribute('title')
        self.assertIn('Country checked', told)
        self.assertIn(' · Checked ', told)
        self.assertNotIn('Germany', speed_text + told)

        # My servers shows country, provenance and check date for every row.
        self.open('keys')
        places = self.page.locator('#ob-nodes .ob-server-place').all_inner_texts()
        self.assertEqual(len(places), 5)
        self.assertTrue('Germany' in places[0] and 'Country checked' in places[0] and 'Checked ' in places[0], places[0])
        self.assertTrue('Netherlands' in places[1] and 'Country by the list' in places[1] and 'Checked ' in places[1], places[1])
        self.assertTrue('Poland' in places[2] and 'Country by the list' in places[2] and 'Checked ' in places[2], places[2])
        self.assertTrue('France' in places[3] and 'Country by the name or address' in places[3] and 'Not checked yet' in places[3], places[3])
        self.assertTrue('Country unknown' in places[4] and 'Not checked yet' in places[4], places[4])

        # Country server row must not duplicate country name or check timestamp.
        self.open('country/DE')
        row_text = self.page.locator('#ob-country-servers .ob-line-text small').first.inner_text()
        self.assertIn('Country checked', row_text)
        self.assertNotIn('Germany', row_text)
        self.assertNotIn('Checked ', row_text)

    def test_optional_network_choices_require_a_press_and_fit_a_phone(self):
        from playwright.sync_api import expect
        self.stub.state['options'].update(weak_link=False, strict_network=False, two_paths=False)
        self.stub.replies.update({
            'stealth.find': dict(ok=True, code='found', suspect='sni_blocked', method='records', confirm='trial'),
            'dnsguard.status': dict(ok=True, provider='off'),
            'dnsguard.set': lambda body: dict(ok=True, checked=body['provider'] != 'off', provider=body['provider'], ms=28),
            'strong.status': dict(ok=False, code='program_missing'),
        })
        page = self.page
        page.set_viewport_size(dict(width=390, height=844))
        self.open('routes')
        page.locator('#ob-routes-more').evaluate('(row) => row.open = true')
        expect(page.locator('#ob-stealth-find')).to_be_visible()
        self.assertNotIn('stealth.find', self.stub.actions())
        page.locator('#ob-stealth-find').click()
        expect(page.locator('#ob-stealth-use')).to_be_visible()
        self.assertNotIn('stealth.use', self.stub.actions())
        page.locator('#ob-stealth-forget').click()
        expect(page.locator('#ob-stealth-use')).to_be_hidden()
        self.open('dns')
        select = page.locator('#ob-dnsguard-service')
        expect(select).to_be_enabled()
        expect(select).to_have_value('off')
        select.select_option('quad9')
        self.assertNotIn('dnsguard.set', self.stub.actions())
        page.locator('#ob-dnsguard-save').click()
        expect(page.locator('#ob-dnsguard-message')).to_contain_text('28')
        select.select_option('off')
        page.locator('#ob-dnsguard-save').click()
        expect(page.locator('#ob-dnsguard-save')).to_be_hidden()
        self.assertEqual([row['provider'] for row in self.stub.calls if row['action'] == 'dnsguard.set'], ['quad9', 'off'])
        self.open('own')
        variant = page.locator('#ob-own-variant')
        expect(variant).to_have_value('normal')
        variant.select_option('strong')
        expect(page.locator('#ob-strong-message')).to_contain_text('Go')
        self.assertNotIn('strong.preview', self.stub.actions())
        page.locator('#ob-strong-normal').click()
        expect(variant).to_have_value('normal')
        expect(page.locator('#ob-own-form')).to_be_visible()
        self.assertTrue(page.locator('#ob-panel').evaluate('(panel) => panel.scrollWidth <= panel.clientWidth'))

    def test_three_entrances_need_a_matching_review_and_clear_both_codes_on_close(self):
        from playwright.sync_api import expect
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>'
        self.stub.replies.update({
            'strong.status': dict(ok=True, available=True),
            'strong.preview': dict(ok=True, confirm='reviewed', port=443, awg_port=51820,
                                   version='fixture', cover='example.org', fingerprint='example'),
            'strong.install': dict(ok=True, folder='fixture', kits={
                device: dict(text=device, qr=svg) for device in ('computer', 'phone')}),
        })
        self.open('own')
        page = self.page
        page.locator('#ob-own-variant').select_option('strong')
        page.locator('#ob-own-host').fill('vpn.example.org')
        page.locator('#ob-own-identity').fill('example')
        preview = page.locator('#ob-own-form button[type=submit]')
        preview.click()
        expect(page.locator('#ob-strong-review')).to_contain_text('51820')
        install = page.locator('#ob-strong-install')
        expect(install).to_be_disabled()
        page.locator('#ob-strong-agree').check()
        page.locator('#ob-own-host').fill('another.example.org')
        expect(install).to_be_hidden()
        self.assertNotIn('strong.install', self.stub.actions())
        preview.click()
        expect(install).to_be_disabled()
        page.locator('#ob-strong-agree').check()
        install.click()
        expect(page.locator('#ob-strong-kits img')).to_have_count(2)
        self.assertEqual([row for row in self.stub.calls if row['action'] == 'strong.install'],
                         [dict(action='strong.install', confirm='reviewed', agree=True)])
        page.keyboard.press('Escape')
        expect(page.locator('#ob-strong-kits img')).to_have_count(0)

    def test_site_sets_preview_consent_precedence_and_exact_restore(self):
        from playwright.sync_api import expect
        personal_options = dict(
            mode='except', domains=['steamcontent.com'], direct_domains=['bank.example'],
            hide_address=False, device=False,
        )
        self.stub.state['options'] = dict(personal_options)
        self.open('routes')

        # Subdomain notice sits beside both site list fields.
        self.assertEqual(self.page.locator('#ob-domains-box small').inner_text(), 'Each entry includes all subdomains.')
        self.assertEqual(self.page.locator('#ob-direct-box small').inner_text(), 'Each entry includes all subdomains.')

        sets = self.page.locator('#ob-sets')
        sets.locator('> summary').click()
        labels = sets.locator('#ob-set-list label')
        expect(labels).to_have_count(6)
        # All 6 sets are shown in full before enabling.
        full_text = sets.inner_text()
        for word in ('youtube.com', 'instagram.com', 'chatgpt.com', 'slack.com', 'store.steampowered.com', 'steamcontent.com', 'soundcloud.com'):
            self.assertIn(word, full_text)

        # Turn on games set: personal steamcontent.com stays in VPN list and overrides games direct list.
        sets.locator('input[value="games"]').check()
        plan = self.page.locator('#ob-set-plan')
        expect(plan).to_be_visible()
        expect(self.page.locator('#ob-set-vpn')).to_contain_text('steamcontent.com')
        expect(self.page.locator('#ob-set-vpn')).to_contain_text('store.steampowered.com')
        expect(self.page.locator('#ob-set-direct')).to_contain_text('download.epicgames.com')
        expect(self.page.locator('#ob-set-direct')).not_to_contain_text('steamcontent.com')
        expect(self.page.locator('#ob-set-direct')).to_contain_text('Each site will see your address.')

        # Bypass requires explicit consent before saving.
        expect(self.page.locator('#ob-set-approval')).to_be_visible()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-set-warning')).to_contain_text('tick the box to confirm')
        self.assertNotIn('save_options', self.stub.actions())

        self.page.locator('#ob-set-agree').check()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        saved_call = next(call for call in reversed(self.stub.calls) if call['action'] == 'save_options')
        self.assertEqual(saved_call['mode'], 'except')
        self.assertIn('steamcontent.com', saved_call['domains'])
        self.assertNotIn('steamcontent.com', saved_call['direct_domains'])
        self.assertIn('download.epicgames.com', saved_call['direct_domains'])
        self.stub.state['options'].update(
            mode=saved_call['mode'], domains=saved_call['domains'], direct_domains=saved_call['direct_domains'],
        )

        # Reopen: active set opens automatically and turning it off restores exact previous state without consent prompt.
        self.open('routes')
        expect(self.page.locator('#ob-sets')).to_have_attribute('open', '')
        self.page.locator('#ob-set-list input[value="games"]').uncheck()
        expect(self.page.locator('#ob-set-approval')).to_be_hidden()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        restored = next(call for call in reversed(self.stub.calls) if call['action'] == 'save_options')
        self.assertEqual(restored['mode'], personal_options['mode'])
        self.assertEqual(restored['domains'], personal_options['domains'])
        self.assertEqual(restored['direct_domains'], personal_options['direct_domains'])

    def test_routes_show_saved_choices_and_can_revoke_them(self):
        from playwright.sync_api import expect
        self.stub.state['options'].update(use_tor=True, use_warp=True, kill_switch=True)
        self.open('routes')
        self.page.locator('#ob-routes-more > summary').click()
        for box in ('use-tor', 'use-warp', 'kill'):
            check = self.page.locator('#ob-' + box)
            self.assertTrue(check.is_checked(), box)
            check.uncheck()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        saved = next(call for call in self.stub.calls if call['action'] == 'save_options')
        for name in ('use_tor', 'use_warp', 'kill_switch'):
            self.assertIs(saved.get(name), False, name)

    def test_state_refresh_does_not_close_the_site_set_being_read(self):
        from playwright.sync_api import expect
        self.open('routes')
        sets = self.page.locator('#ob-sets')
        sets.locator('> summary').click()
        self.stub.state['options'].update(mode='except')
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(self.page.locator('#ob-direct-box')).to_be_visible()
        self.assertTrue(sets.evaluate('node => node.open'))

    def test_editing_one_site_keeps_other_personal_rules_exact(self):
        from playwright.sync_api import expect
        original = ['192.0.2.0/24', 'www.example.org']
        self.stub.state['options'].update(mode='blocked', domains=original)
        self.open('routes')
        self.page.locator('#ob-sets > summary').click()
        self.page.locator('#ob-set-list input[value="work"]').check()
        self.page.locator('#ob-domains').fill('\n'.join([*original, 'new.example']))
        self.page.locator('#ob-set-agree').check()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        saved = next(call for call in self.stub.calls if call['action'] == 'save_options')
        self.assertEqual(saved['domains'][:3], [*original, 'new.example'])

    def test_site_sets_yield_to_protection_and_can_be_turned_off(self):
        from playwright.sync_api import expect
        self.stub.state['options'] = dict(mode='all', domains=[], direct_domains=[], hide_address=False, device=False)
        self.open('routes')
        self.page.locator('#ob-sets > summary').click()
        self.page.locator('#ob-set-list input[value="refuse"]').check()
        self.page.locator('#ob-set-agree').check()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        last = next(call for call in reversed(self.stub.calls) if call['action'] == 'save_options')
        self.stub.state['options'].update(mode=last['mode'], domains=last['domains'], direct_domains=last['direct_domains'])

        # Enable hide_address protection: active set stays uncheckable, cannot add new sets, and clearing saves cleanly.
        self.stub.state['options']['hide_address'] = True
        self.stub.state['options']['kill_switch'] = True
        self.open('routes')
        expect(self.page.locator('#ob-set-warning')).to_contain_text('unavailable with the current protection')
        expect(self.page.locator('#ob-set-list input[value="video"]')).to_be_disabled()
        expect(self.page.locator('#ob-set-list input[value="refuse"]')).not_to_be_disabled()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-set-warning')).to_be_visible()

        self.page.locator('#ob-set-list input[value="refuse"]').uncheck()
        expect(self.page.locator('#ob-set-approval')).to_be_hidden()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        cleared = next(call for call in reversed(self.stub.calls) if call['action'] == 'save_options')
        self.assertEqual(cleared['mode'], 'all')
        self.assertEqual(cleared['direct_domains'], [])

    def test_server_qr_stays_text_and_respects_the_paste_limit(self):
        from playwright.sync_api import expect
        self.page.add_init_script("""
          window.BarcodeDetector = class {
            async detect() { return [{rawValue:'https://example.org/a#<svg/onload=window.qrRan=1>'}]; }
          };
        """)
        self.open('more-keys')
        self.page.locator('#ob-qr-read > summary').click()
        file = self.page.locator('#ob-qr-file')
        image = dict(name='qr.png', mimeType='image/png', buffer=_png_bytes())
        file.set_input_files(image)
        field = self.page.locator('#ob-text')
        expect(field).to_have_value('https://example.org/a#<svg/onload=window.qrRan=1>')
        self.assertIsNone(self.page.evaluate('window.qrRan'))
        self.assertEqual(self.page.locator('#ob-add svg[onload]').count(), 0)
        field.evaluate('el => { el.value = "x".repeat(el.maxLength - 2); }')
        file.set_input_files(image)
        expect(file).to_be_enabled()
        self.assertTrue(field.evaluate('el => el.value.length === el.maxLength - 2'))
        self.assertEqual(self.stub.actions(), [])

    def test_server_qr_reads_file_paste_drop_camera_and_handles_errors(self):
        from playwright.sync_api import expect
        mock_qr = """
        window.__qrPayloads = [{rawValue: 'vless://11111111-2222-3333-4444-555555555555@example.com:443#One'}];
        window.__cameraStopped = 0;
        window.__cameraFail = false;
        window.createImageBitmap = async () => ({close() {}});
        window.BarcodeDetector = class {
          static async getSupportedFormats() { return ['qr_code']; }
          async detect() { return window.__qrPayloads; }
        };
        if (!navigator.mediaDevices) Object.defineProperty(navigator, 'mediaDevices', {value: {}, configurable: true});
        Object.defineProperty(HTMLMediaElement.prototype, 'srcObject', {
          get() { return this.__src || null; },
          set(v) { this.__src = v; },
          configurable: true,
        });
        navigator.mediaDevices.getUserMedia = async () => {
          if (window.__cameraFail) throw new Error('denied');
          return {getTracks: () => [{stop: () => { window.__cameraStopped++; }}]};
        };
        HTMLMediaElement.prototype.play = async () => {};
        """
        page = self._new_page('en-US', init_script=mock_qr)
        self.open('more-keys', page=page)
        page.locator('#ob-qr-read > summary').click()
        expect(page.locator('#ob-qr-tools')).to_be_visible()

        # 1. File input with valid PNG (never submits automatically).
        png = _png_bytes()
        page.locator('#ob-qr-file').set_input_files(dict(name='qr.png', mimeType='image/png', buffer=png))
        expect(page.locator('#ob-qr-status')).to_contain_text('The link is in the field')
        expect(page.locator('#ob-text')).to_have_value('vless://11111111-2222-3333-4444-555555555555@example.com:443#One')
        self.assertEqual(self.stub.actions(), [])

        # 2. Paste valid WebP when field is non-empty -> appends on a new line.
        webp = list(_webp_bytes())
        page.evaluate("""bytes => {
          window.__qrPayloads = [{rawValue: 'ss://YWVzLTEyOC1nY206cGFzcw@example.org:8388#Two'}];
          const dt = new DataTransfer();
          dt.items.add(new File([new Uint8Array(bytes)], 'qr.webp', {type: 'image/webp'}));
          const ev = new Event('paste', {bubbles: true, cancelable: true});
          Object.defineProperty(ev, 'clipboardData', {value: dt});
          document.querySelector('#ob-add').dispatchEvent(ev);
        }""", webp)
        expect(page.locator('#ob-text')).to_have_value(
            'vless://11111111-2222-3333-4444-555555555555@example.com:443#One\nss://YWVzLTEyOC1nY206cGFzcw@example.org:8388#Two'
        )

        # 3. Drop PNG with empty MIME type succeeds via magic bytes.
        page.evaluate("""bytes => {
          window.__qrPayloads = [{rawValue: 'trojan://pw@example.net:443#Three'}];
          const dt = new DataTransfer();
          dt.items.add(new File([new Uint8Array(bytes)], 'drop.bin', {type: ''}));
          const ev = new Event('drop', {bubbles: true, cancelable: true});
          Object.defineProperty(ev, 'dataTransfer', {value: dt});
          document.querySelector('#ob-add').dispatchEvent(ev);
        }""", list(png))
        expect(page.locator('#ob-text')).to_have_value(
            'vless://11111111-2222-3333-4444-555555555555@example.com:443#One\n'
            'ss://YWVzLTEyOC1nY206cGFzcw@example.org:8388#Two\n'
            'trojan://pw@example.net:443#Three'
        )

        # 4. Oversized dimensions & bad payload errors.
        big_png = _png_bytes(9000, 9000)
        page.locator('#ob-qr-file').set_input_files(dict(name='huge.png', mimeType='image/png', buffer=big_png))
        expect(page.locator('#ob-qr-status')).to_contain_text('up to 8 MB and 16 megapixels')
        page.evaluate("window.__qrPayloads = [{rawValue: 'javascript:alert(1)'}]")
        page.locator('#ob-qr-file').set_input_files(dict(name='bad.png', mimeType='image/png', buffer=png))
        expect(page.locator('#ob-qr-status')).to_contain_text('No single server link found')

        # 5. Camera scan fills field and stops tracks; denied camera shows error.
        page.evaluate("window.__qrPayloads = [{rawValue: 'https://sub.example.org/list'}]")
        page.locator('#ob-qr-camera').click()
        expect(page.locator('#ob-text')).to_have_value(
            'vless://11111111-2222-3333-4444-555555555555@example.com:443#One\n'
            'ss://YWVzLTEyOC1nY206cGFzcw@example.org:8388#Two\n'
            'trojan://pw@example.net:443#Three\n'
            'https://sub.example.org/list'
        )
        self.assertGreaterEqual(page.evaluate('window.__cameraStopped'), 1)

        page.evaluate("window.__cameraFail = true")
        page.locator('#ob-qr-camera').click()
        expect(page.locator('#ob-qr-status')).to_contain_text('Cannot access the camera')

        # 6. Unsupported browser keeps its status even after typing or toggling.
        no_qr = self._new_page('en-US', init_script='delete window.BarcodeDetector;')
        self.open('more-keys', page=no_qr)
        no_qr.locator('#ob-qr-read > summary').click()
        expect(no_qr.locator('#ob-qr-tools')).to_be_hidden()
        expect(no_qr.locator('#ob-qr-status')).to_contain_text('cannot read QR codes')
        no_qr.locator('#ob-text').fill('vless://a@b:443#X')
        expect(no_qr.locator('#ob-qr-status')).to_contain_text('cannot read QR codes')
        no_qr.locator('#ob-qr-read > summary').click()
        no_qr.locator('#ob-qr-read > summary').click()
        expect(no_qr.locator('#ob-qr-status')).to_contain_text('cannot read QR codes')

        # 7. BarcodeDetector returning no qr_code format disables itself honestly.
        empty_fmt = self._new_page('en-US', init_script="""
          window.BarcodeDetector = class {
            static async getSupportedFormats() { return ['ean_13']; }
            async detect() { return []; }
          };
        """)
        self.open('more-keys', page=empty_fmt)
        empty_fmt.locator('#ob-qr-read > summary').click()
        expect(empty_fmt.locator('#ob-qr-tools')).to_be_hidden()
        expect(empty_fmt.locator('#ob-qr-status')).to_contain_text('cannot read QR codes')

    def test_newcomer_empty_states_and_actionable_buttons(self):
        from playwright.sync_api import expect
        self.page.goto(self.url)
        expect(self.page.locator('#first-run-unblock small')).to_have_text('Use a free VPN for websites and apps.')
        expect(self.page.locator('#first-run-scan small')).to_have_text('Check proxy addresses and save the ones that work.')
        self.page.locator('#first-run-unblock').click()
        self.open('keys')
        expect(self.page.locator('#ob-keys-empty')).to_contain_text('Add a server link or read a QR code.')
        add_btn = self.page.locator('#ob-add-server')
        expect(add_btn).to_be_visible()
        expect(add_btn).to_have_text('Add a server')
        add_btn.click()
        expect(self.page.locator('#ob-more-keys')).to_have_attribute('open', '')

        # Russian wording spot check.
        ru = self._new_page('ru-RU')
        self.open('keys', page=ru)
        expect(ru.locator('#ob-add-server')).to_have_text('Добавить сервер')
        expect(ru.locator('#ob-keys-empty')).to_contain_text('Добавьте ссылку сервера или прочитайте QR-код.')
        self.open('routes', page=ru)
        ru.locator('#ob-sets > summary').click()
        expect(ru.locator('#ob-sets')).to_contain_text('Сайты, которые не любят VPN')
        self.assertEqual(ru.locator('#ob-domains-box small').inner_text(), 'Запись действует на все поддомены.')
