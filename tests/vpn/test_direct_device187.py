"""Private country subscriptions with separately approved exact DIRECT names."""
from dataclasses import replace
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import interrupt
from tests.vpn import test_country_browser134 as browser, test_country_restore134 as restore
from tests.native import test_country_subscription134 as sub
from tests.vpn.test_direct_sites170 import DIRECT, ROUTES
from tests.vpn.test_vpn_restore_browser import REPLACE, TRUST


APPROVAL = dict(confirm_direct=True, approved_direct=DIRECT, confirm_direct_subscription=True)


class DirectSubscription(unittest.TestCase):
    start = restore.CountryRestore.start
    record = restore.CountryRestore.record
    review = restore.CountryRestore.review
    get = sub.CountrySubscription.get

    def setUp(self):
        restore.CountryRestore.setUp(self)
        self.preview = self.server.app.vpn_preview
        self.options = dict(format='clash', selection=self.selection, country_routes=ROUTES,
                            include_credentials=False, confirm_credentials=False, minutes=15,
                            confirm=True, **APPROVAL)

    def post(self, action, *, denied=False, **options):
        result = restore.CountryRestore.post(self, action, denied=denied, **options)
        if denied or action != 'country-export':
            self.assertNotIn('own.invalid', str(result))
        return result

    def test_only_local_exact_subscriptions_with_both_confirmations_before_credentials(self):
        with patch.object(self.desk._session, 'get', side_effect=AssertionError('premature credential read')):
            for field in (*APPROVAL, 'confirm', 'country_routes'):
                request = dict(self.options)
                del request[field]
                self.post('issue', denied=True, **request)
            for change in (dict(approved_direct=DIRECT[::-1]), dict(approved_direct=DIRECT[:1]),
                           dict(approved_direct=['other.invalid', DIRECT[1]]), dict(confirm_direct=1),
                           dict(confirm_direct_subscription=1), dict(confirm_direct_subscription=False),
                           dict(format='links'), dict(format='base64'), dict(country_routes=ROUTES[:2]),
                           dict(selection=self.selection[:1], country_routes=[ROUTES[0], *ROUTES[2:]])):
                self.post('issue', denied=True, **dict(self.options, **change))
            with patch.object(self.preview.share, 'ready', 'ready'), patch.object(
                    self.preview.share, 'require_https_exits', side_effect=AssertionError('unexpected sharing')):
                self.post('invite', denied=True, confirm_share=True, **self.options)
            router = dict(self.options, max_exits=2, max_bytes=65536)
            for key in ('minutes', 'format', 'confirm_direct_subscription'):
                del router[key]
            self.post('router-export', denied=True, **router)
            self.assertFalse(self.post('status')['devices']['listening'])

    def test_same_profile_on_every_read_and_explicit_reapproval_to_renew(self):
        for kind in ('clash', 'sing-box'):
            options = dict(self.options, format=kind)
            issued = self.post('issue', **options)
            self.assertTrue(issued['grant']['direct_routed'])
            key = issued['grant']['id']
            del options['minutes'], options['confirm_direct_subscription']
            profile = self.post('country-export', **options)['content'].encode()
            reply = self.get(issued)
            self.assertEqual(reply.content, profile)
            cached = self.reader.get(issued['url'], headers={'If-None-Match':reply.headers['etag']})
            self.assertEqual((cached.status_code, cached.content), (304, b''))
            renewal = dict(id=key, minutes=25, confirm=True)
            with patch.object(self.desk._session, 'get', side_effect=AssertionError('premature credential read')):
                for consent in ({}, dict(APPROVAL, approved_direct=DIRECT[::-1]),
                                dict(APPROVAL, confirm_direct_subscription=False)):
                    self.post('renew', denied=True, **renewal, **consent)
                owner = self.preview.subscriptions
                with self.assertRaises(VpnError):
                    owner._store.renew(key, ttl=3600, available=owner._pool.candidates())
            state = self.post('renew', **renewal, **APPROVAL)
            row, = state['served']
            self.assertEqual(row['grant']['renewals'], 1)
            self.assertEqual(self.get(issued).content, profile)
            # Desktop stops the listener when its final link is revoked.
            self.assertFalse(self.post('revoke', id=key, confirm=True)['listening'])
            with self.assertRaises(httpx.ConnectError):
                self.reader.get(issued['url'])

    def test_same_names_with_changed_targets_or_composition_cannot_refresh_even_with_etag(self):
        for change in ('plan', 'refresh', 'country'):
            issued = self.post('issue', **self.options)
            reply = self.get(issued)
            served, = self.preview.subscriptions._served.values()
            with self.assertRaises(VpnError):
                self.preview.subscriptions._check_shared(served)
            if change == 'plan':
                served.country_plan = replace(served.country_plan, codes=('DIRECT', 'NL', 'DE', 'DIRECT'),
                                              approved_direct=('shop.invalid', DIRECT[1]))
            elif change == 'refresh':
                served.refresh = replace(served.refresh, positions=(2,), limit=1)
            else:
                self.record(1, 'FR', age=1)
            response = self.reader.get(issued['url'], headers={'If-None-Match':reply.headers['etag']})
            self.assertEqual((response.status_code, response.content), (404, b''))
            self.assertNotIn('etag', response.headers)
            self.assertFalse(self.post('status')['devices']['served'])

    def test_restore_requires_the_same_mapping_and_new_consent(self):
        issued = self.post('issue', **self.options)
        profile = self.get(issued).content
        interrupt(self.server.app, 'sleep')
        interrupt(self.server.app, 'wake')
        for change in (dict(confirm_direct_subscription=False), dict(approved_direct=DIRECT[:1]),
                       dict(selection=[self.entries[0], self.entries[2]]),
                       dict(country_routes=[*ROUTES[:2], dict(domain='new.invalid', country='DIRECT')],
                            approved_direct=['new.invalid'])):
            self.post('restore-issue', denied=True, **dict(self.review(), **change))
        no_direct = dict(self.review(), country_routes=ROUTES[:2])
        for key in APPROVAL:
            del no_direct[key]
        self.post('restore-issue', denied=True, **no_direct)
        request = self.review()
        fresh = self.post('restore-issue', **request)
        self.assertNotEqual(fresh['url'], issued['url'])
        self.assertEqual(self.get(fresh).content, profile)
        self.post('restore-issue', denied=True, **request)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DirectDesktop(unittest.TestCase):
    setUp = browser.CountryBrowser.setUp
    button = staticmethod(browser.CountryBrowser.button)
    choose = browser.CountryBrowser.choose
    request = browser.CountryBrowser.request
    read = browser.CountryBrowser.read
    review = browser.CountryBrowser.review

    def test_cancel_review_renew_and_replace(self):
        from playwright.sync_api import expect

        issue = self.choose('sing-box', 'Create local subscription')
        text = 'DE shop.invalid\nNL news.invalid\nDIRECT own.invalid\nDIRECT www.own.invalid'
        self.panel.get_by_label('Country and site').fill(text)
        trust = self.panel.get_by_label(TRUST)
        trust.check()
        expect(issue).to_be_disabled()
        opt = self.panel.get_by_label('Include DIRECT in this local subscription')
        opt.check()
        notices = []
        self.page.once('dialog', lambda d: (notices.append(d.message), d.dismiss()))
        issue.click()
        expect(opt).not_to_be_checked()
        expect(trust).not_to_be_checked()
        expect(self.link).to_have_count(0)
        self.page.on('dialog', lambda d: (notices.append(d.message), d.accept()))
        trust.check()
        opt.check()
        with self.request('issue') as result:
            issue.click()
        self.assertTrue(result.value.request.post_data_json['confirm_direct_subscription'])
        expect(self.link).to_be_visible()
        url = self.link.input_value()
        before = self.read(url)
        self.assertIn('own.invalid', before)
        self.panel.get_by_label('To renew, enter the original DIRECT domains').fill('\n'.join(DIRECT))
        with self.request('renew') as result:
            self.panel.get_by_role('button', name='Change lifetime ·').click()
        self.assertEqual(result.value.status, 200)
        expect(self.panel).to_contain_text('Lifetime updated')
        interrupt(self.server.app, 'sleep')
        interrupt(self.server.app, 'wake')
        self.review()
        for provider in ('Alpha', 'Beta'):
            self.restore.get_by_role('checkbox', name=provider).check()
        self.restore.get_by_label('Country and site').fill(text)
        self.restore.get_by_label(TRUST).check()
        with self.request('restore-issue') as result:
            self.button(self.restore, REPLACE).click()
        self.assertEqual(result.value.status, 200)
        expect(self.link).to_be_visible()
        self.assertEqual(self.read(self.link.input_value()), before)
        self.read(url, revoked=True)
        self.assertEqual(sum('public IP' in msg and 'www.own.invalid' in msg for msg in notices), 4)
