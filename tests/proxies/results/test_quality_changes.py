"""Local comparison of synthetic checks, without storage or probing."""
import json
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.results.quality_changes import Changes


class QualityChangesTests(unittest.TestCase):
    def setUp(self):
        self.changes = Changes()

    def observe(self, proxy, at, passed, *, previous=False, **fields):
        self.changes.observe(db.endpoint_id(proxy), at, passed, dict(proxy=proxy, **fields),
                             previous=previous)

    def test_empty_result_has_all_totals(self):
        self.assertEqual(self.changes.result(), dict(
            rows=[], totals=dict(regressed=0, recovered=0, steady_pass=0, steady_fail=0,
                                 only_current=0, only_previous=0)))

    def test_every_group_in_proxy_order_with_missing_windows_preserved(self):
        cases = [
            ('socks5://[2001:db8::1]:1080', True, False, 'regressed'),
            ('socks4://192.0.2.1:1080', False, True, 'recovered'),
            ('https://proxy.example:443', True, True, 'steady_pass'),
            ('http://192.0.2.2:3128', False, False, 'steady_fail'),
            ('http://192.0.2.3:3128', None, False, 'only_current'),
            ('http://192.0.2.4:3128', True, None, 'only_previous'),
        ]
        for proxy, before, after, _ in cases:
            if after is not None:
                self.observe(proxy, 20, after)
            if before is not None:
                self.observe(proxy, 10, before, previous=True)
        result = self.changes.result()
        self.assertEqual(result['totals'], {group: 1 for _, _, _, group in cases})
        self.assertEqual([(r['proxy'], r['group']) for r in result['rows']],
                         sorted((proxy, group) for proxy, _, _, group in cases))
        for row, (_, before, after, _) in zip(result['rows'], sorted(cases)):
            for key, passed in (('previous', before), ('current', after)):
                if passed is None:
                    self.assertIsNone(row[key])
                else:
                    self.assertIs(row[key]['passed'], passed)
        self.assertEqual(self.changes.result(), result)

    def test_latest_check_wins_per_window_and_first_insert_visited_wins_ties(self):
        proxy = 'http://192.0.2.1:8080'
        self.observe(proxy, 20, False)
        self.observe(proxy, 10, False, previous=True, error='HTTP_502', latency_ms=300)
        self.observe(proxy, 22.5, True, latency_ms=0, error='DNS_TIMEOUT')
        self.observe(proxy, 10, True, previous=True)
        self.observe(proxy, 22.5, False, error='TCP_TIMEOUT')
        self.observe(proxy, 21, False)
        self.observe(proxy, 9, True, previous=True)
        self.assertEqual(self.changes.result()['rows'], [dict(
            proxy=proxy, group='recovered',
            previous=dict(at=10, passed=False, latency_ms=None, reason='http5'),
            current=dict(at=22.5, passed=True, latency_ms=0, reason=None))])

    def test_successful_checks_only_report_finite_nonnegative_numeric_latency(self):
        for index, value in enumerate((True, False, -1, float('inf'), float('-inf'), float('nan'),
                                       '12', None, {}, 10**400, 0, 7.5, 13)):
            self.observe(f'http://proxy.example:{1000 + index}', 20, True, latency_ms=value)
        result = self.changes.result()
        self.assertEqual([r['current']['latency_ms'] for r in result['rows']], [None] * 10 + [0, 7.5, 13])
        json.dumps(result, allow_nan=False)

    def test_remote_dns_scheme_is_distinct_from_socks5(self):
        self.observe('socks5h://proxy.example:1080', 20, True)
        self.observe('socks5://proxy.example:1080', 10, True, previous=True)
        self.assertEqual([(r['proxy'], r['group']) for r in self.changes.result()['rows']], [
            ('socks5://proxy.example:1080', 'only_previous'),
            ('socks5h://proxy.example:1080', 'only_current')])

    def test_rejects_unsafe_and_noncanonical_addresses(self):
        for proxy in (None, '', '192.0.2.1:80', 'https://proxy.example:080',
                      'http://user:private@proxy.example:80', 'https://proxy.example:443/',
                      'http://proxy.example:80/private', 'http://proxy.example:80?token=private',
                      'http://proxy.example:80#private', 'http://proxy.\nexample:80',
                      'http://[fe80::1%private]:80', 'http://[fe80::1%\x00]:80',
                      'socks4h://proxy.example:1080', 'http://proxy.example:99999'):
            with self.subTest(proxy=proxy):
                self.observe(proxy, 10, True)
                self.assertEqual(self.changes.result()['rows'], [])

    def test_failure_reasons_do_not_expose_payload_or_sample_text(self):
        proxy = 'https://proxy.example:443'
        self.observe(proxy, 10, False, previous=True, error='SOURCE_PRIVATE_MARKER',
                     note='private', access_id='private', history={'private': True})
        self.observe(proxy, 20, False, error='private', samples=[
            dict(ok=True, error_code='HTTP_401'), dict(ok=False, error='DNS_TIMEOUT', text='private')])
        self.assertEqual(self.changes.result()['rows'], [dict(
            proxy=proxy, group='steady_fail',
            previous=dict(at=10, passed=False, latency_ms=None, reason='other'),
            current=dict(at=20, passed=False, latency_ms=None, reason='dns'))])
