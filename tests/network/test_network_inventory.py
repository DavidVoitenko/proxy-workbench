"""Integration tests for proxy_workbench.network.overlap.inventory."""
from contextlib import closing
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import facts, overlap
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from tests.proxies.own.test_network_outcome_summary import NOW, URL, item
from tests.network.test_network_overlap import asn


def acc(n):
    return f'acc_{n:024x}'


def rec(provider, host, checks=0, passed=0, *, n=1, storage='session', rev=1, **kw):
    if 'history' not in kw and 'history_revision' not in kw:
        kw['history_revision'] = rev
    return item(provider, host, checks, passed, item_id=acc(n), revision=rev, storage=storage, **kw)


def out(n, storage, rev, prefix, asn_num, shared, checks, passed):
    return dict(id=acc(n) if type(n) is int else n, storage=storage, revision=rev,
                prefix=prefix, asn=asn_num, shared=shared, checks=checks, passed=passed)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        for obj, func in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo'),
                          (socket, 'gethostbyname'), (socket, 'gethostbyname_ex'), (socket, 'gethostbyaddr'),
                          (socket, 'getnameinfo')):
            guard = self.enterContext(patch.object(obj, func, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.index = geoip.AsnDB([asn('192.0.2.0', '192.0.2.255', 64496, 'One'),
                                  asn('198.51.100.0', '198.51.100.255', 64496, 'One'),
                                  asn('2001:db8::', '2001:db8:0:1:ffff:ffff:ffff:ffff', 64497, 'Two')])

    def _facts(self, body):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'facts.csv'
        path.write_text('network,asn,as_name,as_type\n' + body, encoding='utf-8')
        return facts.NetworkFacts.from_file(path)

    def test_contract_order_prefixes_sharing_neutral_and_truncation(self):
        neutral_only = dict(observations=3, access_failures=0, site_failures=2, inconclusive=1, last_check_at=NOW - 10, last_definite_at=None)
        mixed = dict(observations=8, access_failures=1, site_failures=1, inconclusive=1, last_check_at=NOW - 20, last_definite_at=NOW - 20)
        rows = [
            rec('Alpha', '192.0.2.1', 6, 5, unknown=2, n=1, rev=2, stability=mixed),
            rec('Beta', '::ffff:192.0.2.2', 4, 1, n=2, storage='system'),
            rec('Alpha', '2001:0DB8::1', 3, 2, n=3, storage='file'),
            rec('', '2001:db8::2', 1, 1, n=4),
            rec('Gamma', '2001:db8:0:1::9', 0, 0, unknown=3, n=5, stability=neutral_only),
            rec('Alpha', '192.0.2.9', n=6, storage='file', history=None, status='unchecked'),
            rec('Beta', 'proxy.invalid', 5, 5, n=7),
        ]
        res = overlap.inventory(rows, self.index, now=NOW)
        self.assertEqual((set(res), res['truncated']), ({'rows', 'truncated'}, False))
        self.assertEqual(res['rows'], [
            out(1, 'session', 2, '192.0.2.0/24', 64496, True, 10, 6),
            out(2, 'system', 1, '192.0.2.0/24', 64496, True, 10, 6),
            out(3, 'file', 1, '2001:db8::/64', 64497, False, 4, 3),
            out(4, 'session', 1, '2001:db8::/64', 64497, False, 4, 3),
            out(5, 'session', 1, '2001:db8:0:1::/64', 64497, False, 0, 0),
            out(6, 'file', 1, '192.0.2.0/24', 64496, True, 10, 6),
            out(7, 'session', 1, None, None, False, 0, 0),
        ])
        with patch.object(overlap, 'MAX_ITEMS', 2):
            part = overlap.inventory(rows, self.index, now=NOW)
            self.assertEqual((part['truncated'], len(part['rows'])), (True, 2))
        # MAX_PROVIDERS applies to the pairwise matrix, not the linear
        # inventory projection, which must keep every addressable row.
        with patch.object(overlap, 'MAX_PROVIDERS', 2):
            self.assertEqual(overlap.inventory(rows, self.index, now=NOW), res)
        with patch.object(overlap, 'time', SimpleNamespace(monotonic=Mock(side_effect=[0, 0.1, 2.0]))):
            part = overlap.inventory(rows, self.index, now=NOW)
            self.assertEqual((part['truncated'], len(part['rows'])), (True, 1))

    def test_storages_duplicates_revisions_and_asn_conflicts(self):
        local_facts = self._facts('198.51.100.0/24,64499,Conflict,hosting\n203.0.113.0/24,64501,Four,isp\n')
        rows = [
            rec('A', '192.0.2.1', 4, 3, n=1, storage='session'),
            rec('A', '192.0.2.2', 2, 2, n=1, storage='system'),
            rec('B', '192.0.2.3', 3, 1, n=1, storage='file'),
            rec('A', '192.0.2.4', 5, 4, n=2),
            rec('A', '::ffff:192.0.2.4', 5, 4, n=2),
            rec('A', '192.0.2.5', 9, 0, n=3, storage='file', rev=1),
            rec('A', '192.0.2.5', 6, 5, n=3, storage='file', rev=2),
            rec('A', '192.0.2.6', 7, 7, n=4, storage='system'),
            rec('A', '192.0.2.6', 7, 0, n=4, storage='system'),
            rec('A', '198.51.100.10', 2, 1, n=5),
            rec('A', '203.0.113.10', 1, 1, n=6),
        ]
        res = overlap.inventory(rows, self.index, facts=local_facts, now=NOW)
        # Same-storage, same-revision histories disagree about 192.0.2.6.
        # Neither is eligible, and consumers must reject this partial report.
        self.assertEqual((res['truncated'], len(res['rows'])), (True, len(rows)))
        clean = overlap.inventory(rows[:7]+rows[9:], self.index, facts=local_facts, now=NOW)
        self.assertFalse(clean['truncated'])
        self.assertTrue(all(r['checks'] == 20 and r['passed'] == 15 and r['shared'] for r in res['rows'][:9]))
        self.assertEqual([(r['id'], r['storage'], r['revision']) for r in res['rows'][:3]],
                         [(acc(1), 'session', 1), (acc(1), 'system', 1), (acc(1), 'file', 1)])
        self.assertEqual((res['rows'][9]['asn'], res['rows'][10]['asn']), (None, 64501))

    def test_single_lookup_per_ip_no_dns_and_privacy(self):
        local_facts = self._facts('192.0.2.0/24,64496,192.0.2.17:secret-org,isp\n')
        rows = [
            rec('Safe', '192.0.2.17', 2, 2, n=1, port=8000, username='private-login', note='private-note',
                sites=[{'origin': 'https://private-site.invalid'}]),
            rec('Safe', '192.0.2.17', 1, 0, n=2, storage='system', port=9000, scheme='socks5'),
            rec('Safe', '::ffff:192.0.2.17', 1, 1, n=3, storage='file', port=7000),
            rec('Safe', '2001:0DB8:0000:0000:0000:0000:0000:0001', 1, 1, n=4),
            rec('Safe', '2001:db8::1', 1, 0, n=5, storage='file'),
            rec('Safe', 'proxy.invalid', 1, 1, n=6),
            dict(item('http://secret-provider.invalid/p', '192.0.2.17', 1, 1,
                      item_id='sec_0123456789abcdef0123456789abcdef', revision=1, history_revision=1, storage='session'),
                 proxy='http://user:secret-pass@192.0.2.17:8123'),
        ]
        with patch.object(self.index, 'lookup', wraps=self.index.lookup) as asn_lookup, \
                patch.object(local_facts, 'lookup', wraps=local_facts.lookup) as fact_lookup:
            res = overlap.inventory(rows, self.index, facts=local_facts, now=NOW)
        self.assertEqual((asn_lookup.call_count, fact_lookup.call_count), (2, 2))
        dumped = json.dumps(res)
        for secret in ('192.0.2.17', '2001:db8::1', 'secret-org', 'secret-pass', 'secret-provider',
                       'private-login', 'private-note', 'private-site', 'sec_0123', '8123'):
            self.assertNotIn(secret, dumped)
        failing = SimpleNamespace(lookup=Mock(side_effect=OSError('db-secret-leak')))
        self.assertNotIn('db-secret-leak', json.dumps(overlap.inventory(rows[:1], failing, now=NOW)))

    def test_staleness_invalid_data_and_now_validation(self):
        stale = dict(observations=5, access_failures=0, site_failures=0, inconclusive=0, last_check_at=NOW - 10, last_definite_at=NOW - overlap.WINDOW_SECONDS - 1)
        future = dict(stale, last_check_at=NOW + 10, last_definite_at=NOW - 10)
        rows = [
            rec('A', '192.0.2.1', 5, 5, n=1, status='delete_pending'),
            rec('A', '192.0.2.2', 5, 5, n=2, status='expired'),
            rec('A', '192.0.2.3', 5, 5, n=3, expires='2027-01-14'),
            rec('A', '192.0.2.4', 5, 5, n=4, stability=stale),
            rec('A', '192.0.2.5', 5, 5, n=5, stability=future),
            rec('A', '192.0.2.6', 5, 5, n=6, last_ok=NOW - overlap.WINDOW_SECONDS - 5),
            rec('A', '192.0.2.7', 3, 4, n=7),
            rec('A', '192.0.2.8', 3, 2, n=8, rev=2, history_revision=1),
            rec('A', '192.0.2.9', 3, 2, n=9, access_revision=2),
            item('A', '192.0.2.10', 3, 2, item_id='bad-id', revision=1, history_revision=1, storage='session'),
            rec('A', '192.0.2.11', 3, 2, n=10, storage='cloud'),
            rec('A', '192.0.2.12', 3, 2, n=11, rev=True),
            None,
            rec('A', '192.0.2.13', 4, 3, n=12),
            rec('A', '192.0.2.14', 2, 0, n=13, last_ok=NOW - 10 * 86400),
        ]
        res = overlap.inventory(rows, self.index, now=NOW)
        self.assertTrue(res['truncated'])
        self.assertEqual(len(res['rows']), len(rows))
        self.assertEqual((res['rows'][9]['id'], res['rows'][10]['storage'], res['rows'][11]['revision']), (None, None, None))
        self.assertEqual(res['rows'][12], out(None, None, None, None, None, False, 0, 0))
        self.assertEqual((res['rows'][-1]['checks'], res['rows'][-1]['passed']), (6, 3))
        for bad in ('bad-id', 'cloud'):
            self.assertNotIn(bad, json.dumps(res))
        for bad_now in (True, False, -1, float('nan'), float('inf'), 'now'):
            with self.subTest(now=bad_now), self.assertRaises(ValueError):
                overlap.inventory([], now=bad_now)

    def test_integration_with_real_personal_history_across_storages(self):
        items = []
        stores = [('session', [(acc(10), 'Alpha', 'http://192.0.2.10:8080'), (acc(11), 'Alpha', 'http://198.51.100.10:8080')],
                   [(acc(10), 'proxy_error', 8 * personal_history.DAY), (acc(10), 'passed', 100),
                    (acc(10), 'proxy_error', 80), (acc(10), 'blocked', 70), (acc(10), 'rate_limit', 60), (acc(11), 'passed', 50)]),
                  ('file', [(acc(10), 'Beta', 'http://192.0.2.20:8080')], [(acc(10), 'auth_failed', 40), (acc(10), 'service_error', 30)])]
        for storage, entries, events in stores:
            conn = self.enterContext(closing(personal._connect(':memory:')))
            for key, provider, proxy in entries:
                eid = db.endpoint_id(proxy)
                conn.execute('INSERT OR IGNORE INTO endpoints VALUES(?,?)', (eid, proxy))
                conn.execute("INSERT INTO accesses VALUES(?,?,'none',NULL,1,?,NULL)", (key, eid, NOW - 10 * personal_history.DAY))
                conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,1,?,'','',0)", (key, provider))
            for key, status, dt in events:
                personal_history.record(conn, key, 1, URL, status, 20, NOW - dt)
            histories = personal_history.summary(conn, now=NOW)
            items.extend(dict(personal._public(r, storage), history=histories.get(r['id'])) for r in personal._records(conn))
        res = overlap.inventory(items, self.index, now=NOW)
        self.assertFalse(res['truncated'])
        self.assertEqual(res['rows'], [
            out(10, 'session', 1, '192.0.2.0/24', 64496, True, 3, 1),
            out(11, 'session', 1, '198.51.100.0/24', 64496, False, 1, 1),
            out(10, 'file', 1, '192.0.2.0/24', 64496, True, 3, 1),
        ])
