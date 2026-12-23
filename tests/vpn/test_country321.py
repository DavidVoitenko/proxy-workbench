"""Batch DIRECT presets through the guarded loopback preview API."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.wake import interrupt
from tests.vpn import test_direct_device187 as device
from tests.proxies.own.test_country_export_flow134 import ROUTES


PAIR_SET = dict(country='DIRECT', domains_with_www=['Own.Invalid.', 'second.invalid'])
NAMES = ['own.invalid', 'www.own.invalid', 'second.invalid', 'www.second.invalid', 'files.invalid']
BATCH = [ROUTES[0], PAIR_SET, ROUTES[1], dict(domain='files.invalid', country='DIRECT')]
MANUAL = [ROUTES[0], *(dict(domain=name, country='DIRECT') for name in NAMES[:-1]), *BATCH[2:]]


class DirectPresets(unittest.TestCase):
    start = device.DirectSubscription.start
    record = device.DirectSubscription.record
    review = device.DirectSubscription.review
    get = device.DirectSubscription.get
    post = device.DirectSubscription.post

    def setUp(self):
        device.DirectSubscription.setUp(self)
        self.options.update(country_routes=BATCH, approved_direct=NAMES)
        self.export = dict(self.options)
        del self.export['minutes'], self.export['confirm_direct_subscription']

    def test_exact_profiles_match_manual_rules_in_both_formats(self):
        check = dict(self.export)
        del check['format']
        report = self.post('formats', **check)
        for kind in ('clash', 'sing-box'):
            self.assertEqual(report['formats'][kind]['export'], 'ready')
            options = dict(self.export, format=kind)
            actual = self.post('country-export', **options)
            manual = self.post('country-export', **dict(options, country_routes=MANUAL))
            self.assertEqual(actual, manual)

    def test_full_consent_and_no_conflicts_before_credentials(self):
        long_base = '.'.join(['a' * 63] * 3 + ['b' * 58])
        with patch.object(self.desk._session, 'get', side_effect=AssertionError('premature credential read')):
            for names in (NAMES[::2], NAMES[::-1], NAMES[:-1], [*NAMES, 'other.invalid']):
                self.post('country-export', denied=True, **dict(self.export, approved_direct=names))
            for row, names in (
                (dict(PAIR_SET, country='DE'), NAMES),
                (dict(PAIR_SET, domain='own.invalid'), NAMES),
                (dict(PAIR_SET, domains_with_www=[]), NAMES[-1:]),
                (dict(PAIR_SET, domains_with_www=['own.invalid', None]), [*NAMES[:2], NAMES[-1]]),
                (dict(PAIR_SET, domains_with_www=[long_base]), [long_base, 'www.' + long_base, NAMES[-1]]),
                (dict(PAIR_SET, domains_with_www='own.invalid'), [*NAMES[:2], NAMES[-1]]),
                (dict(PAIR_SET, domains_with_www=['own.invalid', 'OWN.INVALID.']), [*NAMES[:2]] * 2 + NAMES[-1:]),
                (dict(PAIR_SET, domains_with_www=['WWW.own.invalid.']),
                 ['www.own.invalid', 'www.www.own.invalid', NAMES[-1]]),
            ):
                options = dict(self.export, country_routes=[ROUTES[0], row, *BATCH[2:]], approved_direct=names)
                self.post('country-export', denied=True, **options)
            for extra in (dict(country='NL', domain='WWW.Own.Invalid.'), dict(country='DE', domain='second.invalid')):
                self.post('country-export', denied=True, **dict(self.export, country_routes=[*BATCH, extra]))
            self.post('issue', denied=True, **dict(self.options, confirm_direct_subscription=False))

    def test_limit_counts_all_generated_names_and_later_rules(self):
        bases = [f'site{i}.invalid' for i in range(127)]
        names = [name for base in bases for name in (base, 'www.' + base)]
        routes = [dict(country='DIRECT', domains_with_www=bases), *ROUTES]
        options = dict(self.export, country_routes=routes, approved_direct=names)
        profile = json.loads(self.post('country-export', **options)['content'])
        self.assertEqual(profile['rules'][1:-3], [f'DOMAIN,{name},DIRECT' for name in names])
        more = [*routes, dict(domain='extra.invalid', country='DE')]
        self.post('country-export', denied=True, **dict(options, country_routes=more))

    def test_renew_and_restore_bind_every_expanded_name(self):
        issued = self.post('issue', **self.options)
        profile = self.get(issued).content
        renew = dict(id=issued['grant']['id'], minutes=25, confirm=True,
                     confirm_direct=True, confirm_direct_subscription=True)
        self.post('renew', denied=True, approved_direct=NAMES[::2], **renew)
        self.post('renew', approved_direct=NAMES, **renew)
        self.assertEqual(self.get(issued).content, profile)
        interrupt(self.server.app, 'sleep')
        interrupt(self.server.app, 'wake')
        restored = self.post('restore-issue', **dict(self.review(), country_routes=MANUAL))
        self.assertEqual(self.get(restored).content, profile)
