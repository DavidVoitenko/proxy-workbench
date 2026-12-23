"""Loopback restoration must preserve the reviewed country-to-exit assignments."""
import unittest
from urllib.parse import urlsplit

import httpx

from proxy_workbench.vpn.wake import interrupt
from tests.proxies.own import test_country_export_flow134 as flow
from tests.vpn.test_vpn_preview import URL


class CountryRestore(unittest.TestCase):
    # Reuse the guarded ServerFixture and synthetic session accounts. The
    # third account has matching country evidence but was never approved.
    start = flow.CountryExportFlow.start
    record = flow.CountryExportFlow.record
    assert_routes = flow.CountryExportFlow.assert_routes

    def setUp(self):
        flow.CountryExportFlow.setUp(self)
        self.reader = self.enterContext(httpx.Client(timeout=3, trust_env=False, follow_redirects=False))
        self.record(0, 'DE')
        self.record(1, 'NL')
        self.record(2, 'NL')

    def post(self, action, *, denied=False, **options):
        reply = self.client.post(URL, json=dict(action=action, **options))
        self.assertIn(reply.status_code, (400, 409) if denied else (200,))
        self.assertIn('no-store', reply.headers['cache-control'])
        if action == 'restore-status' or denied:
            for marker in (*flow.HOSTS, *flow.EXPECTED, 'alternate.invalid', 'echo.invalid',
                           'fixture-login-', 'fixture-password-', 'private-note', 'pwg_', '/sub/',
                           'policy_proof', 'destination_digest', str(self.home), '"DE"', '"NL"'):
                self.assertFalse(marker in reply.text, 'private route data in recovery response')
        return reply.json()

    def profile(self, url, kind, credentials):
        parts = urlsplit(url)
        self.assertTrue(parts.scheme == 'http' and parts.hostname == '127.0.0.1' and parts.port
                        and parts.path.startswith('/sub/pwg_') and not parts.query and not parts.fragment)
        reply = self.reader.get(url)
        self.assertEqual(reply.status_code, 200)
        self.assertIn('no-store', reply.headers['cache-control'])
        doc = reply.json()
        self.assert_routes(kind, doc, credentials)
        domains = ([rule.split(',')[1] for rule in doc['rules'][1:-1]] if kind == 'clash' else
                   [rule['domain'][0] for rule in doc['route']['rules'][1:-1]])
        self.assertEqual(domains, [pair['domain'] for pair in flow.ROUTES])
        return reply.content

    def suspend(self, kind, *, credentials=False):
        self.options = dict(selection=self.selection, format=kind, minutes=15, confirm=True,
                            include_credentials=credentials, confirm_credentials=credentials)
        self.original = self.post('issue', country_routes=flow.ROUTES, **self.options)
        self.before = self.profile(self.original['url'], kind, credentials)
        interrupt(self.server.app, 'sleep')
        self.assertFalse(self.post('status')['devices']['listening'])
        entry, = self.post('restore-status')['entries']
        self.assertIs(entry['country_routed'], True)
        self.assertIs(entry['destination_restricted'], True)
        self.assertFalse(entry['can_resume'])
        with self.assertRaises(httpx.ConnectError):
            self.reader.get(self.original['url'])
        interrupt(self.server.app, 'wake')
        self.assertFalse(self.post('status')['devices']['listening'])

    def review(self):
        report = self.post('restore-status')
        entry, = report['entries']
        self.assertIs(entry['country_routed'], True)
        self.assertIs(entry['destination_restricted'], True)
        self.assertFalse(entry['old_subscription_revivable'])
        self.assertTrue(entry['can_resume'])
        self.assertCountEqual(entry['resumable_selection'], self.selection)
        return dict(self.options, entry_id=entry['entry_id'], restore_revision=entry['restore_revision'],
                    delivery_revision=report['delivery']['revision'])

    def restore(self):
        request = dict(self.review(), country_routes=flow.ROUTES)
        restored = self.post('restore-issue', **request)
        self.assertFalse(restored['reused_token'] or restored['auto_activated'])
        self.assertNotEqual(restored['grant']['id'], self.original['grant']['id'])
        old, fresh = urlsplit(self.original['url']), urlsplit(restored['url'])
        self.assertTrue(old.path != fresh.path)
        after = self.profile(restored['url'], request['format'], request['include_credentials'])
        self.assertTrue(after == self.before, 'restored profile differs from approved bytes')
        # Present the old token at the new listener even if the OS changed its port.
        stale = self.reader.get(fresh._replace(path=old.path).geturl())
        self.assertEqual((stale.status_code, len(stale.content)), (404, 0))
        self.assertEqual(self.post('restore-status')['pending_count'], 0)
        self.post('restore-issue', denied=True, **request)

    def test_sing_box_requires_original_order_domains_countries_and_selection(self):
        self.suspend('sing-box')
        routes = flow.ROUTES
        plain = dict(schema=1, rules=[dict(match=pair['domain'], action='allow') for pair in routes])
        for change in (
                {}, dict(destination_policy=plain),
                dict(country_routes=routes[::-1]), dict(country_routes=routes[:1]),
                dict(country_routes=[dict(routes[0], domain='alternate.invalid'), routes[1]]),
                dict(country_routes=[dict(routes[0], country='NL'), dict(routes[1], country='DE')]),
                dict(country_routes=routes, selection=self.selection[:1]),
                dict(country_routes=routes, selection=[self.entries[0], self.entries[2]]),
                dict(country_routes=routes, confirm=False)):
            with self.subTest(fields=tuple(change)):
                self.post('restore-issue', denied=True, **dict(self.review(), **change))
                self.assertFalse(self.post('status')['devices']['listening'])
        self.restore()

    def test_clash_requires_fresh_credential_consent(self):
        self.suspend('clash', credentials=True)
        request = dict(self.review(), country_routes=flow.ROUTES, confirm_credentials=False)
        self.post('restore-issue', denied=True, **request)
        self.assertFalse(self.post('status')['devices']['listening'])
        self.restore()

    def test_exchanging_country_evidence_after_review_cannot_swap_the_exits(self):
        self.suspend('sing-box')
        request = dict(self.review(), country_routes=flow.ROUTES)
        self.record(0, 'NL', age=1)
        self.record(1, 'DE', age=1)
        self.post('restore-issue', denied=True, **request)
        self.assertFalse(self.post('status')['devices']['listening'])
