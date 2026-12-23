"""Printed invitation guides through the local owner API and Chrome, using disposable keys."""
import hashlib
import os
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import invite_guides as guides
from tests.vpn.sharing import test_guides237 as signed
from tests.vpn import test_vpn_preview as desktop


class PrintedGuides(unittest.TestCase):
    def setUp(self):
        self.case = signed.SignedGuides()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_local_read_revalidates_publisher_revision_and_expiry(self):
        case = self.case
        body = {'action': 'invite-guides'}
        self.assertEqual(case.owner.post(desktop.URL, json=body, headers={'X-Workbench-Token': ''}).status_code, 403)
        case.post('invite-guides', 400, url='https://example.invalid')
        with patch.dict(os.environ):
            del os.environ[guides.PUBLIC_KEY]
            self.assertIsNone(case.post('invite-guides')['guides'])
        self.assertEqual(case.post('invite-guides'), {'guides': {}})
        case.install(case.signed())
        case.install(case.signed(revision=8, entries=[signed.ROWS[-1]]))
        reply = case.owner.post(desktop.URL, json=body)
        self.assertIn('no-store', reply.headers['cache-control'])
        current = reply.json()['guides']
        self.assertEqual(current['revision'], 8)
        self.assertEqual(current['entries'], [signed.ROWS[-1]])
        self.assertEqual(current['expires_at'], case.now + 120)
        for secret in (case.public, 'signature', 'inv_', 'pwg_', str(case.home)):
            self.assertNotIn(secret, reply.text)
        with patch.object(case.server.app.vpn_preview.subscriptions, '_clock', return_value=current['expires_at']):
            self.assertEqual(case.post('invite-guides'), {'guides': {}})
        with patch.dict(os.environ, {guides.PUBLIC_KEY: 'a' * 64}):
            self.assertEqual(case.post('invite-guides'), {'guides': {}})
        # Even correctly signed files with matching digests must satisfy the note and URL policy.
        for revision, change in enumerate((dict(url=signed.SING + '?id=secret'), dict(note='<img src=x>')), 9):
            raw = case.signed(revision=revision, entries=[dict(signed.ANDROID, **change)]).encode()
            path = case.data / 'invite-guides' / f'{revision:016d}-{hashlib.sha256(raw).hexdigest()}.json'
            path.write_bytes(raw)
            self.assertEqual(case.post('invite-guides'), {'guides': {}})

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_print_from_issue_panel_and_save_pdf(self):
        from playwright.sync_api import expect, sync_playwright

        case = self.case
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        owner = str(case.owner.base_url).rstrip('/') + '/'
        context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(owner) else r.abort())
        blocked, errors = [], []
        context.on('request', lambda r: blocked.append(True) if not r.url.startswith(owner) else None)
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(type(e).__name__))
        page.set_default_timeout(10000)
        page.goto(owner + '#sources')
        panel = page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        panel.get_by_role('checkbox', name='QA').check()
        panel.get_by_label('Device profile format').select_option('clash')
        panel.get_by_label('I trust these personal proxies for this operation.').check()
        page.once('dialog', lambda d: d.accept())
        preview = panel.locator('#invite-print-guide')
        with patch.dict(os.environ):
            del os.environ[guides.PUBLIC_KEY]
            panel.get_by_role('button', name='Invite a device via HTTPS', exact=True).click()
            expect(preview).to_contain_text('mobile-kit')
        # Capture only the isolated print document. No native printer or output file.
        page.evaluate("""() => {
          new MutationObserver(() => {
            const frame = document.querySelector('#vpn-preview iframe');
            if (frame) frame.contentWindow.print = () => {
              window.printed = frame.contentDocument.documentElement.outerHTML;
              document.body.dataset.printed = 'yes';
              frame.contentWindow.dispatchEvent(new Event('afterprint'));
            };
          }).observe(document.querySelector('#vpn-preview'), {childList:true, subtree:true});
        }""")
        sheet = context.new_page()

        def capture():
            page.evaluate('delete document.body.dataset.printed')
            panel.get_by_role('button', name='Print invitation', exact=True).click()
            expect(page.locator('body')).to_have_attribute('data-printed', 'yes')
            html = page.evaluate('window.printed')
            self.assertFalse(any(secret in html for secret in ('inv_', 'pwg_', case.public, 'signature', '<script')))
            sheet.set_content(html)
            expect(panel.locator('iframe')).to_have_count(0)
            qr = panel.get_by_role('img', name='One-time invitation')
            self.assertTrue(sheet.locator('svg path').get_attribute('d') == qr.locator('path').get_attribute('d'))
            return sheet.locator('body').inner_text()

        with patch.dict(os.environ):
            del os.environ[guides.PUBLIC_KEY]
            self.assertIn('mobile-kit', capture())
        case.install(case.signed())
        text = capture()
        self.assertIn('revision 7', text)
        self.assertIn('Guide valid until', text)
        self.assertIn(signed.ROWS[3]['note'], text)
        self.assertIn('access to the profile only', text)
        self.assertNotIn(signed.ANDROID['note'], text)
        self.assertNotIn('mobile-kit', text)
        publisher = sheet.locator('a')
        expect(publisher).to_have_text(signed.CLASH)
        expect(publisher).to_have_attribute('href', signed.CLASH)
        expect(publisher).to_have_attribute('rel', 'noopener noreferrer')
        pdf = sheet.pdf(format='A4')
        self.assertTrue(pdf.startswith(b'%PDF') and signed.CLASH.encode() in pdf)
        self.assertFalse(any(value in pdf for value in (signed.SING.encode(), b'inv_', b'pwg_')))
        panel.locator('#invite-print-platform').select_option('linux')
        expect(preview).to_contain_text(signed.ROWS[-1]['note'])
        self.assertIn(signed.ROWS[-1]['note'], capture())
        expect(publisher).to_have_count(0)
        panel.locator('#invite-print-platform').select_option('ios')
        self.assertIn('No current signed instructions', capture())
        expect(publisher).to_have_count(0)
        panel.locator('#invite-print-platform').select_option('android')
        panel.locator('#invite-print-language').select_option('ru')
        self.assertIn('нет действующей', capture())
        expect(publisher).to_have_count(0)
        note = 'Проверьте версию для Android.'
        case.install(case.signed(revision=8, entries=[dict(signed.ROWS[3], language='ru', note=note)]))
        text = capture()
        self.assertIn(note, text)
        self.assertIn('версия 8', text)
        self.assertIn('Инструкция действует до', text)
        expect(publisher).to_have_attribute('href', signed.CLASH)
        with patch.object(case.server.app.vpn_preview.subscriptions, '_clock', return_value=case.now + 120):
            self.assertIn('нет действующей', capture())
            expect(publisher).to_have_count(0)
        panel.get_by_label('Device profile format').select_option('sing-box')
        panel.get_by_label('I trust these personal proxies for this operation.').check()
        case.install(case.signed(revision=9))
        page.once('dialog', lambda d: d.accept())
        panel.get_by_role('button', name='Invite a device via HTTPS', exact=True).click()
        expect(preview).to_contain_text(signed.ANDROID['note'])
        panel.locator('#invite-print-platform').select_option('ios')
        self.assertIn(signed.ROWS[2]['note'], capture())
        expect(publisher).to_have_attribute('href', signed.SING)
        # Cross the guide deadline while rendering the QR, before handing the sheet to print().
        page.evaluate("""() => {
          const realQR = makeQR, now = Date.now;
          makeQR = (...args) => {
            const svg = realQR(...args);
            makeQR = realQR;
            Date.now = () => now() + 121000;
            setTimeout(() => { Date.now = now; }, 0);
            return svg;
          };
        }""")
        self.assertIn('No current signed instructions', capture())
        expect(publisher).to_have_count(0)
        panel.locator('#invite-print-platform').select_option('android')
        self.assertIn(signed.ANDROID['note'], capture())
        latest = max((case.data / 'invite-guides').glob('*.json'))
        latest.write_text(case.signed(revision=9).replace('Google Play', 'private.invalid'), encoding='utf-8')
        text = capture()
        self.assertIn('No current signed instructions', text)
        self.assertNotIn('private.invalid', text)
        expect(publisher).to_have_count(0)
        self.assertEqual((blocked, errors), ([], []))
