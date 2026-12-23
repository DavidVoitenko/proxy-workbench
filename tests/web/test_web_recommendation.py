"""Preserve the original recommended ranking across batches and result pages."""
from collections import Counter
from contextlib import closing
import gc
import json
import math
import shutil
import sqlite3
import unittest
from unittest.mock import patch
import weakref

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


NOW = 1_800_000_000
A, B, C, D, E = ('PRIVATE-' + name for name in ('z-first', 'a-mirror', 'independent', 'unknown', 'old'))
FAMILIES = {A: 'PRIVATE-publisher', B: 'PRIVATE-publisher', D: '', E: None}
QUALITY = {
    A: dict(passed=47, checked=73),
    B: dict(passed=3, checked=61),
    C: dict(passed=0, checked=19),
    E: dict(passed=3, checked=9),
    'PRIVATE-outside-page': dict(passed=98, checked=100),
}
# First-seen metadata can be absent, or be the only trace of a legacy source.
PROVENANCE = (
    (None, ()), (A, (B, A)), (B, (C, D, B)), (None, (D, A, C)),
    (E, ()), (D, (D,)), (A, (B, C)), (None, (E, D, C, B, A)),
)


def reference(row, primary, seen, multiplicity, families, quality, threshold):
    """Independent arithmetic and source ordering from the pre-optimization GUI."""
    # The original profile JOIN repeats the primary source for each result
    # revision, but adds each other source only once. The UI shows unique keys.
    keys = [primary] * multiplicity if primary else []
    keys.extend(key for key in sorted(seen) if key != primary)
    publishers = {families.get(key) or key for key in seen}
    rates = {k: (v['passed'] + 1) / (v['checked'] + 10) for k, v in quality.items()}
    best = max(rates.values(), default=1)
    known = [rates[key] for key in keys if key in rates]
    relative = (sum(known) / len(known)) / best if known else 0.5
    history = row.get('history')
    if history:
        checks, passes = history['checks'], history['passes']
    else:
        reliability = row['min_target_reliability']
        checks = 1
        passes = int(reliability > 0 and reliability + 1e-12 >= threshold
                     and row.get('reputation', {}).get('status') not in ('listed', 'local_denied'))
    value = row.get('score') or 0
    uptime = 0.5 + 0.5 * (passes / checks if checks else 0)
    rarity = 0.5 + 0.5 * (1 / math.sqrt(max(1, len(publishers))))
    source = 0.5 + 0.5 * relative
    score = round(value * uptime * rarity * source, 5)
    explanation = dict(quality=value, checks=checks, passes=passes, history_estimated=not history,
                       families=len(publishers), known_sources=len(known), source_relative=relative,
                       uptime_factor=uptime, rarity_factor=rarity, source_factor=source, score=score)
    return dict(proxy=row['proxy'], access_revision=row['access_revision'], recommended=score,
                source_keys=list(dict.fromkeys(keys)), recommendation=explanation)


class RecommendationTests(unittest.TestCase):
    def start(self, size, *, quality=QUALITY, revisions=False):
        self.quality, self.families = quality, dict(FAMILIES)
        self.rows, self.sources, marks = [], {}, {}
        # Reverse insertion order so equal scores must use the proxy tie-break.
        for i in reversed(range(1, size + 1)):
            proxy = f'http://item{i:04}.invalid:8080'
            row = ws.measurement(proxy, now=NOW, age=3600 if i % 41 == 0 else 20,
                                 reliability=0.75 if i % 43 == 0 else 1, latency=i,
                                 country='FR' if i % 17 == 0 else 'DE')
            row.update(score=0 if i % 11 == 0 else (i * 13) % 97 + 0.1234567,
                       published=i % 31 != 0, speed={'mbps': i % 19})
            if i % 47 == 0:
                row.pop('score')
            checks = 3 + i % 13
            row['history'] = dict(checks=checks, passes=(i * 5) % (checks + 1))
            if i % 7 == 0 or i % 43 == 0:
                row.pop('history')
            elif i % 13 == 0:
                row['history'] = {}
            elif i % 53 == 0:
                row['history'] = dict(checks=0, passes=0)
            if i in (8, 16):
                # The higher raw value must not win when the public five-place
                # scores tie. Both addresses have no source metadata.
                row.update(score=80 + i / 8_000_000, history=dict(checks=3, passes=2))
            marks[proxy] = dict(favorite=i % 23 != 0, note='PRIVATE-note', tags=['PRIVATE-tag'])
            self.sources[proxy] = PROVENANCE[i % len(PROVENANCE)]
            self.rows.append(row)
        self.home = ws.build_data(self.rows, now=NOW, extra_status=dict(source_quality=quality))
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        self.eligible = set()
        with closing(proxytool.open_db(self.path)) as conn, conn:
            group = db.create_collection(conn, 'PRIVATE-group')
            conn.executemany('INSERT INTO source_identity(source_id, family_id) VALUES (?, ?)', self.families.items())
            for row in self.rows:
                i, address = row['latency_ms'], row['proxy']
                primary, seen = self.sources[address]
                if primary:
                    conn.execute('INSERT INTO candidate_meta(proxy, source) VALUES (?, ?)', (address, primary))
                conn.executemany(fixture.INSERT_SEEN, [(address, key, db.endpoint_id(address)) for key in seen])
                if i % 29:
                    db.add_member(conn, group, db.endpoint_id(address))
                if i % 37 == 0:
                    db.add_scope_exclusion(conn, address)
                if all(i % factor for factor in (17, 19, 23, 29, 31, 37)):
                    self.eligible.add(address)
            if revisions:
                original = self.rows[-1]
                extra = dict(original, score=89.876543, access_revision=2)
                fixture.store_result(conn, (ws.profile_id(), original['proxy'], extra), access_revision=2)
                self.rows.append(extra)
                # A row in another profile must not increase primary-source weight.
                fixture.store_result(conn, ('different-profile', original['proxy'], original))
            conn.commit()
        self.multiplicity = Counter(row['proxy'] for row in self.rows)
        self.query = dict(view='all', sort='recommended', collection=group, country='DE',
                          quick='speed', mark='favorite', min_success=0.85)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app
        self.app.annotations.write(dict(entries=marks))
        clock = patch.object(gui.time, 'time', return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)

    def expected(self, *, fresh=False, threshold=0.85):
        result = []
        for row in self.rows:
            proxy = row['proxy']
            if proxy not in self.eligible:
                continue
            if fresh and (row['access_revision'] != 1 or row['valid_until'] <= NOW
                          or row['min_target_reliability'] < threshold):
                continue
            result.append(reference(row, *self.sources[proxy], self.multiplicity[proxy],
                                    self.families, self.quality, threshold))
        return sorted(result, key=lambda item: (-item['recommended'], item['proxy']))

    def page(self, **options):
        response = self.client.get('/api/results', params=dict(self.query, **options))
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def check_rows(self, rows, expected):
        self.assertEqual([(r['proxy'], r['access_revision']) for r in rows],
                         [(r['proxy'], r['access_revision']) for r in expected])
        for item, wanted in zip(rows, expected):
            self.assertEqual(item['source_keys'], wanted['source_keys'])
            self.assertEqual(item['recommended'], wanted['recommended'])
            self.assertEqual(item['recommendation'], wanted['recommendation'])
            explanation = item['recommendation']
            self.assertIs(type(explanation['history_estimated']), bool)
            self.assertTrue(all(type(v) in (float, int) for k, v in explanation.items() if k != 'history_estimated'))
            self.assertNotIn('PRIVATE-', json.dumps(explanation))
            self.assertNotIn('proxy', explanation)

    def files(self):
        return {p.relative_to(self.home): ws.file_snapshot(p)
                for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

    def test_exact_rank_and_explanation_across_batches_pages_ties_and_revisions(self):
        self.start(830, revisions=True)
        expected = self.expected()
        self.assertGreater(len(expected), 500)
        self.assertGreater(sum(item['recommended'] == 0 for item in expected), 25)
        self.assertEqual(sum(r['access_revision'] == 2 for r in expected), 1)
        tied = [item['proxy'] for item in expected if item['recommended'] == 50]
        self.assertLess(tied.index('http://item0008.invalid:8080'), tied.index('http://item0016.invalid:8080'))
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as reader:
            version = reader.execute('PRAGMA data_version').fetchone()[0]
            before = self.files()
            for offset in range(0, len(expected), 137):
                with self.subTest(offset=offset):
                    page = self.page(offset=offset, limit=137)
                    self.assertEqual(page['total'], len(expected))
                    self.check_rows(page['rows'], expected[offset:offset + 137])
            self.assertEqual(self.page(offset=len(expected), limit=50)['rows'], [])
            self.assertEqual(reader.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(self.files(), before)

    def test_fresh_download_keeps_ranking_without_exposing_explanations_or_metadata(self):
        self.start(830, revisions=True)
        expected = self.expected(fresh=True)
        self.assertGreater(len(expected), 500)
        page = self.page(view='fresh', offset=490, limit=50, matrix=1)
        self.check_rows(page['rows'], expected[490:540])
        self.assertEqual([r['proxy'] for r in page['matrix']], [r['proxy'] for r in expected[490:540]])
        body = dict(query=dict(self.query, view='fresh', offset=490, limit=50),
                    scope_digest=page['scope_digest'], format='json')
        response = self.client.post('/api/results/fresh-download', json=body)
        self.assertEqual(response.status_code, 200, response.text[:200])
        self.assertNotIn('PRIVATE-', response.text)
        records = response.json()
        self.assertEqual([r['proxy'] for r in records], [r['proxy'] for r in expected])
        fields = {'proxy', 'country', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability'}
        self.assertTrue(all(set(r) == fields for r in records))
        for sort in gui.RESULT_ORDERS.keys() - {'recommended'}:
            self.assertTrue(all('recommendation' not in row for row in self.page(sort=sort)['rows']))

    def test_plain_and_matrix_pages_sign_the_same_complete_measurement(self):
        self.start(8, revisions=True)
        saved = self.rows[-2]
        samples = [dict(target=i % 2, attempt=i // 2 + 1, ok=True, status=200, elapsed_ms=i + 1,
                        bytes=1200, detail='PRIVATE-attempt }], "samples": [' + 'тест' * 40)
                   for i in range(200)]
        saved.update(samples=samples, requests=len(samples), successes=len(samples))

        def store():
            with closing(sqlite3.connect(self.path)) as conn, conn:
                conn.execute('UPDATE results SET payload=? WHERE profile=? AND proxy=? AND access_revision=?',
                             (json.dumps(saved, ensure_ascii=False), ws.profile_id(),
                              saved['proxy'], saved['access_revision']))

        def detail(token, status=200):
            response = self.client.post('/api/result-detail', json=dict(
                proxy=saved['proxy'], detail_token=token, query=self.query))
            self.assertEqual(response.status_code, status)
            return response.json()

        def pages(sort, view):
            options = dict(sort=sort, view=view, detail_tokens=1, explain=1, regions=1)
            plain = self.page(**options)
            expanded = self.page(**options, matrix=1)
            matrix = expanded.pop('matrix')
            self.assertEqual(plain, expanded)
            self.assertTrue(all('samples' not in row for row in plain['rows']))
            index = next(i for i, row in enumerate(plain['rows'])
                         if row['proxy'] == saved['proxy'] and row['access_revision'] == saved['access_revision'])
            self.assertEqual(len(matrix[index]['cells']), len(samples))
            return plain['rows'][index].pop('detail_token'), plain

        store()
        token, before = pages('recommended', 'all')
        self.assertEqual(pages('speed', 'fresh')[0], token)
        self.assertEqual(detail(token)['samples'], samples)

        # A change invisible in both the table and matrix still invalidates the signed row.
        samples[-1]['bytes'] += 1
        store()
        self.assertEqual(detail(token, 409)['code'], 'measurement_changed')
        new_token, after = pages('recommended', 'all')
        self.assertNotEqual(token, new_token)
        self.assertEqual(before, after)
        self.assertEqual(detail(new_token)['samples'], samples)

    def test_large_attempts_are_not_decoded_for_summary_but_bad_bytes_still_count(self):
        self.start(8)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            for i, row in enumerate(self.rows):
                samples = [dict(target=0, attempt=1, ok=True, status=200, detail='sample-' + 'x' * 4096)]
                payload = json.dumps(dict(row, samples=samples)).encode()
                if i == 0:
                    payload = payload.replace(b'sample-', b'sample-\xff')
                conn.execute('UPDATE results SET payload=CAST(? AS TEXT) WHERE profile=? AND proxy=?',
                             (payload, ws.profile_id(), row['proxy']))
        loads = gui._decode_measurement
        decoded = []

        def watch(raw):
            row = loads(raw)
            decoded.append('samples' in row)
            return row

        with patch.object(gui, '_decode_measurement', side_effect=watch):
            summary = self.page(sort='recommended', view='all', detail_tokens=1)
            self.assertTrue(decoded)
            self.assertFalse(any(decoded))
        expanded = self.page(sort='recommended', view='all', detail_tokens=1, matrix=1)
        self.assertEqual(len(expanded.pop('matrix')), 7)
        self.assertEqual(summary, expanded)
        self.assertEqual(summary['skipped_invalid'], 1)

    def test_deep_browser_pages_match_full_ranking_and_open_the_exact_measurements(self):
        self.start(3100, revisions=True)
        # Put both revisions of the same address at the start of the zero-score
        # ties, with visibly different attempts despite identical timestamps.
        first, second = self.rows[-2:]
        second.update(samples=[dict(target=0, attempt=1, ok=False, status=407, elapsed_ms=29)],
                      successes=0, requests=1, reliability=0, min_target_reliability=0)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            for row in (first, second):
                row['score'] = 0
                conn.execute('UPDATE results SET payload=? WHERE profile=? AND proxy=? AND access_revision=?',
                             (json.dumps(row), ws.profile_id(), row['proxy'], row['access_revision']))

        full = self.app.scoped_rows

        def slice_after_ranking(plan, *, offset, limit, **kwargs):
            rows, total, _, config = full(plan, **kwargs)
            page = rows[offset:offset + limit]
            return page, total, len(page), config

        for view in ('all', 'fresh'):
            with self.subTest(view=view):
                expected = self.expected(fresh=view == 'fresh')
                index = next(i for i, row in enumerate(expected) if row['proxy'] == first['proxy'])
                offset = index // 50 * 50
                self.assertGreaterEqual(offset, 2000)
                options = dict(view=view, offset=offset, limit=50, detail_tokens=1, explain=1,
                               regions=1, fresh_file=1, matrix=1)
                with patch.object(self.app, 'scoped_rows', slice_after_ranking):
                    reference_page = self.page(**options)
                page = self.page(**options)
                self.assertEqual(page, reference_page)
                self.check_rows(page['rows'], expected[offset:offset + 50])
                self.assertTrue(all('samples' not in r for r in page['rows']))
                records = [first, second] if view == 'all' else [first]
                for i, saved in enumerate(records, index - offset):
                    row, matrix = page['rows'][i], page['matrix'][i]
                    self.assertEqual((row['country_match'], row['favorite'], row['note'], row['tags']),
                                     ('endpoint', True, 'PRIVATE-note', ['PRIVATE-tag']))
                    self.assertEqual([cell['ok'] for cell in matrix['cells']], [s['ok'] for s in saved['samples']])
                    response = self.client.post('/api/result-detail', json=dict(
                        proxy=row['proxy'], detail_token=row['detail_token'], query=dict(self.query, view=view)))
                    self.assertEqual(response.status_code, 200)
                    detail = response.json()
                    self.assertEqual(detail['access_revision'], saved['access_revision'])
                    self.assertEqual(detail['samples'], saved['samples'])
                    outcomes = ['passed', 'passed'] if saved is first else ['proxy_auth']
                    self.assertEqual(detail['attempt_outcomes'], outcomes)

    def test_deep_page_releases_scored_rows_and_reads_the_page_in_batches(self):
        self.start(3100)
        matches, connect = self.app._result_matches, self.app.read_connection
        retained, statements = [], []

        class TrackedRow(dict):
            pass

        def tracked(*args, **kwargs):
            refs = []
            for row, verdict, bucket in matches(*args, **kwargs):
                item = TrackedRow(row)
                refs.append(weakref.ref(item))
                yield item, verdict, bucket
            # Inspect before the ranker discards the prefix. Count live objects,
            # independent of interpreter allocation sizes and elapsed time.
            gc.collect()
            retained.append(sum(ref() is not None for ref in refs))

        def traced():
            conn = connect()
            conn.set_trace_callback(statements.append)
            return conn

        with patch.object(self.app, '_result_matches', tracked), patch.object(self.app, 'read_connection', traced):
            page = self.page(offset=2000, limit=50, matrix=1, detail_tokens=1)
        self.assertEqual(len(page['rows']), 50)
        self.assertLess(max(retained), 512)
        reads = [sql for sql in statements if 'from results' in ' '.join(sql.lower().split())]
        self.assertLess(len(reads), 10)

    def test_history_sources_and_publisher_mirrors_are_read_again_without_republication(self):
        self.start(8)
        initial = self.page()
        self.check_rows(initial['rows'], self.expected())
        row = self.rows[-1]
        address = row['proxy']
        recorded = next(item for item in initial['rows'] if item['proxy'] == address)
        self.assertEqual(recorded['source_keys'], [A, B])
        self.assertEqual(recorded['recommendation']['families'], 1)
        self.assertEqual(recorded['recommendation']['known_sources'], 2)
        row['history'] = dict(checks=100, passes=1)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('UPDATE results SET payload=? WHERE proxy=?', (json.dumps(row), address))
        changed = self.page()
        self.check_rows(changed['rows'], self.expected())
        self.assertEqual(changed['generation'], initial['generation'])
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(fixture.INSERT_SEEN, (address, C, db.endpoint_id(address)))
            conn.execute('UPDATE source_identity SET family_id=? WHERE source_id=?', ('another', B))
        self.families[B] = 'another'
        self.sources[address] = (A, (B, A, C))
        latest = self.page()
        self.check_rows(latest['rows'], self.expected())
        updated = next(item for item in latest['rows'] if item['proxy'] == address)
        self.assertEqual(updated['recommendation']['families'], 3)
        self.assertNotEqual(updated['recommended'], recorded['recommended'])

    def test_missing_source_quality_and_estimated_history_follow_the_active_threshold(self):
        self.start(60, quality={})
        for minimum in (0.7, 0.85):
            with self.subTest(minimum=minimum):
                page = self.page(min_success=minimum, limit=100)
                self.check_rows(page['rows'], self.expected(threshold=minimum))
                for item in page['rows']:
                    why = item['recommendation']
                    self.assertEqual((why['source_relative'], why['known_sources'], why['source_factor']), (0.5, 0, 0.75))
                legacy = next(r for r in page['rows'] if r['latency_ms'] == 43)['recommendation']
                self.assertEqual((legacy['checks'], legacy['passes'], legacy['history_estimated']),
                                 (1, int(minimum < 0.75), True))

    def test_source_queries_are_batched_instead_of_one_per_result(self):
        self.start(830)
        statements = []
        connect = self.app.read_connection

        def traced():
            conn = connect()
            conn.set_trace_callback(statements.append)
            return conn

        with patch.object(self.app, 'read_connection', side_effect=traced):
            for limit in (1, 200):
                statements.clear()
                page = self.page(limit=limit)
                self.assertEqual(len(page['rows']), limit)
                source_queries = [sql for sql in statements if any(name in sql.lower() for name in
                                  ('candidate_meta', 'candidate_seen', 'source_identity'))]
                self.assertTrue(source_queries)
                self.assertLessEqual(len(source_queries), 12)
                self.assertLess(len(statements), 30)
            # A narrow search should not build the source map or count
            # publisher families across all the unrelated collected addresses.
            statements.clear()
            filtered = self.page(q='item000', limit=4)
            wanted = [r for r in self.expected() if 'item000' in r['proxy']]
            self.check_rows(filtered['rows'], wanted[:4])
            reads = [sql.lower() for sql in statements if 'candidate_seen' in sql.lower()
                     or 'candidate_meta' in sql.lower()]
            self.assertTrue(reads)
            for sql in reads:
                self.assertIn('where', sql)
                self.assertNotIn('item0800.invalid', sql)
