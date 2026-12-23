"""Loopback country subscriptions pin the approved exit for each destination."""
from urllib.parse import urlsplit
import unittest

import httpx

from tests.proxies.own import test_country_export_flow134 as export
from tests.vpn.test_vpn_preview import URL


class CountrySubscription(unittest.TestCase):
    start = export.CountryExportFlow.start
    record = export.CountryExportFlow.record
    assert_routes = export.CountryExportFlow.assert_routes

    def setUp(self):
        export.CountryExportFlow.setUp(self)
        self.record(0, 'DE')
        self.record(1, 'NL')
        self.reader = self.enterContext(httpx.Client(timeout=5, trust_env=False))

    def post(self, action, *, denied=False, **options):
        reply = self.client.post(URL, json=dict(action=action, **options))
        self.assertEqual(reply.status_code, 400 if denied else 200)
        self.assertIn('no-store', reply.headers['cache-control'])
        if denied or action != 'country-export':
            for marker in (*export.HOSTS, *export.EXPECTED, 'fixture-login-', 'fixture-password-',
                           'echo.invalid', 'private-note', 'country_routes', str(self.home)):
                self.assertNotIn(marker, reply.text)
        if denied or action in ('status', 'renew'):
            self.assertNotIn('pwg_', reply.text)
            self.assertNotIn('content', reply.json())
            self.assertNotIn('url', reply.json())
        return reply.json()

    def options(self, kind, credentials=False):
        return dict(format=kind, selection=self.selection, country_routes=export.ROUTES,
                    confirm=True, include_credentials=credentials, confirm_credentials=credentials)

    def issue(self, kind, *, credentials=False):
        answer = self.post('issue', minutes=15, **self.options(kind, credentials))
        location = urlsplit(answer['url'])
        self.assertEqual((location.scheme, location.hostname), ('http', '127.0.0.1'))
        return answer

    def get(self, issued, *, denied=False):
        reply = self.reader.get(issued['url'])
        self.assertEqual(reply.status_code, 404 if denied else 200)
        self.assertIn('no-store', reply.headers['cache-control'])
        if denied:
            self.assertEqual(reply.content, b'')
            self.assertNotIn('subscription-userinfo', reply.headers)
        return reply

    def test_delivery_matches_export_and_only_country_grants_have_the_status_hint(self):
        ordinary = self.options('clash')
        del ordinary['country_routes']
        plain = self.post('issue', minutes=15, **ordinary)
        policy = dict(schema=1, rules=[dict(match='shop.invalid', action='allow')])
        restricted = self.post('issue', minutes=15, destination_policy=policy, **ordinary)
        routed = []
        for kind, credentials in (('clash', False), ('sing-box', True)):
            with self.subTest(kind=kind):
                profile = self.post('country-export', **self.options(kind, credentials))
                answer = self.issue(kind, credentials=credentials)
                routed.append(answer['grant']['id'])
                response = self.get(answer)
                self.assertEqual(response.content, profile['content'].encode('utf-8'))
                self.assert_routes(kind, response.json(), credentials)
                if not credentials:
                    for marker in ('fixture-login-', 'fixture-password-'):
                        self.assertNotIn(marker, response.text)
                self.post('renew', id=answer['grant']['id'], minutes=20, confirm=True)
                self.assertEqual(self.get(answer).content, response.content)
        served = self.post('status')['devices']['served']
        indexed = {entry['grant']['id']: entry['grant'] for entry in served}
        self.assertEqual(set(indexed), {*routed, plain['grant']['id'], restricted['grant']['id']})
        for identifier in routed:
            self.assertIs(indexed[identifier]['country_routed'], True)
        for answer in (plain, restricted):
            self.assertFalse(indexed[answer['grant']['id']].get('country_routed'))

    def assert_binding_rejected(self, first, second):
        # Exercise renewal independently of the revocation triggered by a failed GET.
        self.get(first, denied=True)
        self.post('renew', denied=True, id=second['grant']['id'], minutes=20, confirm=True)
        self.get(second, denied=True)
        self.post('renew', denied=True, id=first['grant']['id'], minutes=20, confirm=True)
        self.assertFalse(self.post('status')['devices']['served'])

    def test_swapping_two_confirmed_countries_does_not_swap_a_live_subscription(self):
        first = self.issue('clash')
        second = self.issue('sing-box', credentials=True)
        self.get(first)
        self.get(second)
        self.record(0, 'NL', age=1)
        self.record(1, 'DE', age=1)
        self.assert_binding_rejected(first, second)

    def test_new_single_source_reading_invalidates_delivery_even_when_country_code_matches(self):
        first = self.issue('sing-box')
        second = self.issue('clash', credentials=True)
        self.get(first)
        self.get(second)
        self.record(2, 'NL', age=1)  # A confirmed alternative was never selected.
        self.record(1, 'NL', evidence='single', age=1)
        self.assert_binding_rejected(first, second)
        self.record(1, 'NL', age=0.25)
        for answer in (first, second):
            self.get(answer, denied=True)

    def test_single_country_is_file_only_and_destination_policies_cannot_be_combined(self):
        options = self.options('clash')
        one = dict(options, selection=self.selection[:1], country_routes=export.ROUTES[:1])
        profile = self.post('country-export', **one)
        self.assertIn('shop.invalid', profile['content'])
        self.assertNotIn('fixture-password-', profile['content'])
        self.post('issue', denied=True, minutes=15, **one)
        same = [dict(route, country='DE') for route in export.ROUTES]
        self.post('issue', denied=True, minutes=15, **dict(one, country_routes=same))
        policy = dict(schema=1, rules=[dict(match='shop.invalid', action='allow')])
        self.post('issue', denied=True, minutes=15, destination_policy=policy, **options)
        self.post('issue', denied=True, minutes=15, **dict(options, include_credentials=True))
        self.assertFalse(self.post('status')['devices']['listening'])
