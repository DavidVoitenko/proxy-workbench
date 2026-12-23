"""One-shot DIRECT exceptions in otherwise closed country profiles, on loopback fixtures."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core, country_routes as vpn_country_routes
from tests.vpn import test_country_browser134 as browser
from tests.proxies.own import test_country_export_flow134 as flow
from tests.vpn.test_vpn_preview import URL
from tests.vpn.test_vpn_restore_browser import TRUST


DIRECT = ['own.invalid', 'www.own.invalid']
ROUTES = [*flow.ROUTES, *(dict(domain=name, country='DIRECT') for name in DIRECT)]


class DirectSites(unittest.TestCase):
    start = flow.CountryExportFlow.start
    record = flow.CountryExportFlow.record

    def setUp(self):
        flow.CountryExportFlow.setUp(self)
        self.record(0, 'DE')
        self.record(1, 'NL')
        self.body = dict(action='country-export', selection=self.selection, confirm=True, format='clash',
                         include_credentials=False, confirm_credentials=False, country_routes=ROUTES,
                         approved_direct=DIRECT, confirm_direct=True)

    def send(self, body, *, denied=False):
        reply = self.client.post(URL, json=body)
        self.assertEqual(reply.status_code, 400 if denied else 200)
        self.assertIn('no-store', reply.headers['cache-control'])
        self.assertNotIn('fixture-password-', reply.text)
        if denied or body['action'] != 'country-export':
            for marker in ('own.invalid', 'content', 'filename', 'shop.invalid'):
                self.assertNotIn(marker, reply.text)
        return reply.json()

    def test_device_files_keep_exact_names_and_deny_defaults_then_forget_consent(self):
        check = dict(self.body, action='formats')
        del check['format']
        report = self.send(check)
        for kind in ('clash', 'sing-box'):
            self.assertEqual(report['formats'][kind]['export'], 'ready')
            body = dict(self.body, format=kind)
            original = dict(body, country_routes=flow.ROUTES)
            del original['approved_direct'], original['confirm_direct']
            before = self.send(original)
            data = json.loads(self.send(body)['content'])
            prior = json.loads(before['content'])
            self.assertEqual(self.send(original), before)
            self.assertNotIn('DIRECT', before['content'])
            if kind == 'clash':
                prior['rules'][-1:-1] = ['DOMAIN,' + name + ',DIRECT' for name in DIRECT]
            else:
                prior['outbounds'].append(dict(type='direct', tag='DIRECT'))
                prior['route']['rules'][-1:-1] = [
                    dict(domain=[name], action='route', outbound='DIRECT') for name in DIRECT]
            self.assertEqual(data, prior)
            self.send(dict(body, confirm_direct=False), denied=True)
        self.send(dict(action='status'))

    def test_only_exact_and_current_approvals_before_secrets(self):
        with patch.object(self.desk._session, 'get', side_effect=AssertionError('premature secret read')):
            for field in ('confirm_direct', 'approved_direct', 'country_routes', 'confirm'):
                body = dict(self.body)
                del body[field]
                self.send(body, denied=True)
            for value in (False, 1, None, 'true'):
                self.send(dict(self.body, confirm_direct=value), denied=True)
            for names in (DIRECT[:1], DIRECT[::-1], ['else.invalid', DIRECT[1]], [], None, True, DIRECT[0]):
                self.send(dict(self.body, approved_direct=names), denied=True)
            for domain in ('*.own.invalid', 'own.invalid/24', '192.0.2.1', 'own.invalid:443', 'xn--a.invalid',
                           'SHOP.INVALID.', 'www.own.invalid,REJECT', 'https://own.invalid', 'own.invalid\n'):
                self.send(dict(self.body, approved_direct=[domain.lower().rstrip('.')],
                               country_routes=[*flow.ROUTES, dict(domain=domain, country='DIRECT')]), denied=True)
            self.send(dict(self.body, country_routes=ROUTES[2:]), denied=True)
            self.send(dict(self.body, country_routes=flow.ROUTES), denied=True)
            self.send(dict(self.body, action='issue', minutes=15), denied=True)
            self.send(dict(self.body, action='export'), denied=True)
            for kind in ('links', 'base64'):
                self.send(dict(self.body, format=kind), denied=True)
            self.record(1, 'FR', age=1)
            self.send(self.body, denied=True)

    def test_independent_byte_review_rejects_broader_direct_access(self):
        render = vpn_country_routes.render

        def changed(kind, *args, **kwargs):
            doc = json.loads(render(kind, *args, **kwargs).to_bytes())
            if kind == 'clash':
                doc['rules'][1] = 'DOMAIN,shop.invalid,DIRECT'
            else:
                doc['outbounds'][-1]['override_address'] = 'else.invalid'
            return vpn_core._encode(doc)

        with patch.object(vpn_country_routes, 'render', side_effect=changed):
            for kind in ('clash', 'sing-box'):
                self.send(dict(self.body, format=kind), denied=True)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DirectSitesBrowser(unittest.TestCase):
    setUp = browser.CountryBrowser.setUp
    button = staticmethod(browser.CountryBrowser.button)
    choose = browser.CountryBrowser.choose
    request = browser.CountryBrowser.request

    def test_preset_preview_cancellation_edit_and_download(self):
        from playwright.sync_api import expect

        save = self.choose('sing-box', 'Save device profile')
        field = self.panel.get_by_label('Country and site')
        trust = self.panel.get_by_label(TRUST)
        base = self.panel.get_by_label('Your domain without www')
        add = self.button(self.panel, 'Add domain and www to DIRECT')
        base.fill('*.own.invalid')
        expect(add).to_be_disabled()
        base.fill('Own.Invalid.')
        add.click()
        preview = self.panel.locator('#vpn-country-preview')
        for label in ('shop.invalid → DE', 'news.invalid → NL', 'own.invalid → DIRECT',
                      'www.own.invalid → DIRECT', 'public IP'):
            expect(preview).to_contain_text(label)
        expect(trust).not_to_be_checked()
        trust.check()
        expect(self.button(self.panel, 'Create local subscription')).to_be_disabled()
        requests = []
        self.page.on('request', lambda req: requests.append(req.post_data_json) if req.url.endswith(URL) else None)
        notices = []
        self.page.once('dialog', lambda dialog: (notices.append(dialog.message), dialog.dismiss()))
        save.click()
        self.assertTrue(all(name in notices[0] for name in DIRECT))
        self.assertFalse(any(row.get('action') == 'country-export' for row in requests))
        expect(trust).not_to_be_checked()
        trust.check()
        field.fill('DE shop.invalid\nNL news.invalid\nDIRECT own.invalid')
        expect(trust).not_to_be_checked()
        expect(preview).not_to_contain_text('www.own.invalid')
        trust.check()
        self.page.on('dialog', lambda dialog: (notices.append(dialog.message), dialog.accept()))
        with self.request('country-export') as reply, self.page.expect_download() as downloading:
            save.click()
        self.assertEqual(reply.value.status, 200)
        self.assertNotIn('www.own.invalid', notices[1])
        self.assertIn('own.invalid', notices[1])
        self.assertEqual(reply.value.request.post_data_json['approved_direct'], ['own.invalid'])
        self.assertTrue(reply.value.request.post_data_json['confirm_direct'])
        data = json.loads(downloading.value.path().read_bytes())
        self.assertEqual(data['route']['rules'][-2], dict(domain=['own.invalid'], action='route', outbound='DIRECT'))
        expect(trust).not_to_be_checked()
