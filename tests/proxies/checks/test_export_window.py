"""A bounded public export retains the same measurements as the full ranking."""
from contextlib import closing
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


NOW = 1_800_000_000
PROFILE = 'synthetic'


class ExportWindowTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / 'proxies.sqlite3')))
        self.enterContext(patch.object(p.time, 'time', lambda: NOW))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        fixture.store_profile(self.conn, PROFILE, {'targets': [{'url': 'https://service.invalid/'}]})
        self.collection = db.create_collection(self.conn, 'Synthetic')
        self.originals = {}

    def add(self, i):
        # Repeated keys let the address tie-break decide the top cutoff.
        group = i % 8
        protocol = 'socks5' if group == 5 else 'http'
        proxy = f'{protocol}://node{i:03}.invalid:{8081 if group == 3 else 8080}'
        samples = [dict(target=0, attempt=n, ok=True, status=200, ms=i + n,
                        detail=f'замер {i}/{n} ], "samples": [' + 'x' * 100) for n in range(1, 13)]
        row = ws.measurement(proxy, now=NOW, age=1200 if group == 7 else 20,
                             reliability=0.25 if group == 6 else 1, country='DE' if group < 4 else 'FR',
                             latency=(50, 70, 30, 30, 70, 15, 20, 20)[group], samples=samples)
        row.update(score=(80, 80, 40, 90, 20, 45, 95, 98)[group], jitter_ms=group % 3,
                   speed={'mbps': (2, 0, None, 6, 2, 5, 3, None)[group]},
                   history={'checks': 4, 'passes': group % 4 + 1}, requests=12, successes=12)
        endpoint = fixture.add_candidate(self.conn, proxy, collection_id=self.collection)
        self.conn.execute(fixture.INSERT_SEEN, (proxy, 'main', endpoint))
        if group in (2, 6):
            self.conn.execute(fixture.INSERT_SEEN, (proxy, 'extra', endpoint))
        self.originals[proxy] = fixture.store_result(self.conn, (PROFILE, proxy, row),
                                                    collection_id=self.collection)
        return proxy

    def export(self, **options):
        report = p.export(self.conn, PROFILE, self.home / 'exports', collection_id=self.collection, **options)
        folder = Path(report['directory'])
        ranked = json.loads((folder / 'ranked.json').read_text(encoding='utf-8'))
        addresses = (folder / 'proxies.txt').read_text(encoding='utf-8').splitlines()
        self.assertEqual(addresses, [item['proxy'] for item in ranked])
        self.assertEqual(report['exported'], len(ranked))
        return report, ranked

    def check_measurement(self, item):
        proxy = item['proxy']
        original = self.originals[proxy]
        fields = original.keys() - {'access_id', 'access_revision'}
        self.assertEqual(item.keys() - fields, {
            'endpoint_id', 'reputation_status', 'reputation_sources', 'exit_ip', 'listed_in',
            'source_keys', 'recommended', 'exit_country', 'asn', 'provider', 'hosting', 'checks',
            'exit_timezone', 'exit_language', 'exit_timezone_basis',
            'passes', 'mbps', 'admitted', 'admission_reason', 'time_state', 'observation_state',
            'age_seconds', 'published_at', 'max_age_seconds', 'ttl_backfilled', 'detail'})
        self.assertEqual({k: item[k] for k in fields}, {k: original[k] for k in fields})
        self.assertEqual(item['endpoint_id'], db.endpoint_id(proxy))
        self.assertEqual(item['admission_reason'], 'OK')
        # This fixture records only the entry country, never the exit.
        for key in ('exit_timezone', 'exit_language', 'exit_timezone_basis'):
            self.assertIsNone(item[key])

    def test_top_preserves_full_rows_ties_and_pre_limit_totals_across_filters(self):
        for i in reversed(range(64)):
            self.add(i)
        outside = dict(ws.measurement('http://outside.invalid:8080', now=NOW), score=100)
        fixture.add_candidate(self.conn, outside['proxy'])
        fixture.store_result(self.conn, (PROFILE, outside['proxy'], outside))
        fixture.store_profile(self.conn, 'other', {})
        foreign = dict(outside, proxy='http://foreign.invalid:8080')
        fixture.store_result(self.conn, ('other', foreign['proxy'], foreign), collection_id=self.collection)
        cases = [('quality', 5, {}, 48), ('speed', 5, dict(protocol='http'), 40),
                 ('recommended', 5, dict(countries=('DE',), quick='speed'), 16),
                 ('uptime', 5, dict(query=':8080'), 40), ('stability', 5, dict(max_latency=50), 32),
                 ('bandwidth', 43, {}, 48)]
        for sort, limit, filters, count in cases:
            with self.subTest(sort=sort):
                full, ranked = self.export(sort=sort, **filters)
                report, page = self.export(sort=sort, top=limit, **filters)
                self.assertEqual(len(ranked), count)
                self.assertEqual(page, ranked[:limit])
                self.assertEqual([list(r) for r in page], [list(r) for r in ranked[:limit]])
                self.assertEqual((report['profile'], report['collection_id']), (PROFILE, self.collection))
                self.assertEqual((report['scope_candidates'], report['checked']), (64, 65))
                self.assertEqual(report['source_quality'], {
                    'main': {'checked': 64, 'passed': 56}, 'extra': {'checked': 16, 'passed': 8},
                    'unknown': {'checked': 1, 'passed': 1}})
                for field in ('scope', 'passed', 'admitted', 'rejected', 'admission_counts', 'breakdown',
                              'source_quality', 'reputation', 'anonymity', 'state', 'expires_at'):
                    self.assertEqual(report[field], full[field], field)
                self.assertEqual(sum(report['breakdown']['protocols'].values()), count)
                self.assertEqual(report['passed'], {'recommended': 32, 'uptime': 48}.get(sort, count))
                for item in page:
                    self.check_measurement(item)
                if sort == 'quality':
                    expected = [f'http://node{i:03}.invalid:8081' for i in (3, 11, 19, 27, 35)]
                    self.assertEqual([r['proxy'] for r in page], expected)

    def test_only_winners_need_provider_details_when_hosting_is_not_a_filter(self):
        for i in range(40):
            self.add(i)
        looked_up = []
        hosted = set()

        def provider(proxy):
            looked_up.append(proxy)
            return dict(asn=64501, org='Synthetic provider', hosting=proxy in hosted)

        _, page = self.export(top=3, sort='recommended', query=':8080', provider_of=provider)
        self.assertEqual(len(page), 3)
        self.assertEqual(set(looked_up), {item['proxy'] for item in page})
        for item in page:
            self.assertEqual((item['provider'], item['asn'], item['hosting']), ('Synthetic provider', 64501, False))
        # If hosting is an admission rule it must be evaluated before the cut.
        hosted.update(item['proxy'] for item in page)
        _, replacement = self.export(top=3, sort='recommended', query=':8080', provider_of=provider,
                                     exclude_hosting=True)
        self.assertEqual(len(replacement), 3)
        self.assertTrue(hosted.isdisjoint(item['proxy'] for item in replacement))

    def test_invalid_payloads_do_not_take_slots_or_affect_the_source_record(self):
        healthy = [self.add(i) for i in range(3)]
        spoof = dict(self.originals[healthy[0]], proxy='http://spoof.invalid:8080', score=1000)
        invalid = ['{broken', '[]', '{}', '{"proxy":""}', json.dumps(spoof)]
        for i, raw in enumerate(invalid, 8):
            proxy = self.add(i)
            self.conn.execute('UPDATE results SET payload=? WHERE proxy=?', (raw, proxy))
        # Preserve evidence of corrupt bytes even when samples are skipped.
        proxy = self.add(15)
        raw = json.dumps(dict(self.originals[proxy], score=1000)).encode().replace(b'xxxx', b'x\xffxx', 1)
        self.conn.execute('UPDATE results SET payload=CAST(? AS TEXT) WHERE proxy=?', (raw, proxy))
        limit = sys.get_int_max_str_digits()
        if limit:
            proxy = self.add(16)
            # A valid JSON integer that the full decoder cannot materialize,
            # hidden in the very array a summary-only read might omit.
            raw = json.dumps(dict(self.originals[proxy], score=1000, samples=[{'ms': 1}]))
            raw = raw.replace('"ms": 1}', '"ms": ' + '9' * (limit + 1) + '}')
            self.conn.execute('UPDATE results SET payload=? WHERE proxy=?', (raw, proxy))
        for top in (0, 2):
            with self.subTest(top=top):
                report, ranked = self.export(sort='quality', top=top)
                self.assertEqual([r['proxy'] for r in ranked], healthy[:top or None])
                self.assertEqual((report['checked'], report['passed']), (3, 3))
                self.assertEqual(report['source_quality'],
                                 {'main': {'checked': 3, 'passed': 3}, 'extra': {'checked': 1, 'passed': 1}})
