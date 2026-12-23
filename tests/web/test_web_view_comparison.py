"""Saved-view comparisons against the actual paged table, on local fixtures."""
from contextlib import closing
import json
import math
import shutil
import sqlite3
import statistics
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


MANAGE = '/api/views/manage'
COMPARE = '/api/views/compare'
BUCKETS = ('fresh', 'stale', 'failed', 'rejected', 'unknown')
NOW = 1_800_000_000


def ref(view):
    return dict(id=view['id'], revision=view['revision'])


def metrics(rows):
    latency = sorted(v for row in rows if type(v := row.get('latency_ms')) in (int, float)
                     and math.isfinite(v) and v >= 0)
    return dict(rows=len(rows), addresses=len({row['proxy'] for row in rows}),
                latency_samples=len(latency), median_ms=statistics.median(latency) if latency else None,
                p95_ms=latency[math.ceil(0.95 * len(latency)) - 1] if latency else None,
                **{key: sum(row['freshness'] == key for row in rows) for key in BUCKETS})


def expected(left, right, *, published=True):
    a, b = [{row['proxy'] for row in rows} for rows in (left, right)]
    return dict(as_of=NOW, published=published, left=metrics(left), right=metrics(right),
                overlap=dict(left_only=len(a - b), right_only=len(b - a), shared=len(a & b), union=len(a | b)))


def measurement(i, **options):
    return ws.measurement(f'http://item{i:03}.invalid:8080', now=NOW, **options)


class ViewComparisonTests(unittest.TestCase):
    def start(self, rows, *, publish=True):
        self.home = ws.build_data(rows, now=NOW, publish=publish)
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app
        clock = patch.object(gui.time, 'time', return_value=NOW)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def saved(self, name, **query):
        response = self.client.post(MANAGE, json=dict(op='create', name='PRIVATE-' + name,
                                                     query=query, columns=['proxy', 'country']))
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()['view']

    def compare(self, body, status=200, code=None, **options):
        response = self.client.post(COMPARE, json=body, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        for private in ('PRIVATE-', 'example.com', 'example.org', '.invalid', ws.profile_id(),
                        'Traceback', 'sqlite3.', 'malformed JSON', str(self.home)):
            self.assertNotIn(private, response.text)
        data = response.json()
        if status != 200:
            self.assertIn('error', data)
            if code:
                self.assertEqual(data['code'], code)
            return data
        self.assertEqual(set(data), {'as_of', 'published', 'left', 'right', 'overlap'})
        self.assertEqual(data['as_of'], NOW)
        self.assertIs(type(data['published']), bool)
        self.assertEqual(set(data['overlap']), {'left_only', 'shared', 'right_only', 'union'})
        for side in ('left', 'right'):
            self.assertEqual(set(data[side]), set(metrics([])))
            self.assertEqual(sum(data[side][key] for key in BUCKETS), data[side]['rows'])
        return data

    def table(self, view):
        rows = []
        while True:
            query = dict(view['query'], limit=50, offset=len(rows))
            response = self.client.post('/api/results/query', json=dict(query=query))
            self.assertEqual(response.status_code, 200, response.text[:200])
            page = response.json()
            rows.extend(page['rows'])
            if len(rows) == page['total']:
                return rows
            self.assertTrue(page['rows'] and len(rows) < page['total'])

    def files(self):
        return {p.relative_to(self.home): ws.file_snapshot(p)
                for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

    def test_comparison_matches_every_page_and_counts_distinct_addresses(self):
        rows, entries = [], {}
        for i in range(1, 321):
            row = measurement(i, country='DE' if i % 11 else 'FR', latency=i / 2,
                              age=3600 if i % 31 == 2 else 20,
                              error='PRIVATE-failure' if i % 31 == 3 else None)
            if i % 31 == 4:
                row.pop('checked_at')
                row.pop('valid_until')
            if i % 31 == 5:
                row['min_target_reliability'] = 0.1
            row.update(speed={'mbps': i % 13}, published=(i != 6))
            entries[row['proxy']] = dict(favorite=i % 7 != 0, tags=['PRIVATE-tag'] if i % 17 else [],
                                         note='PRIVATE-note' if i % 5 else '')
            rows.append(row)
        self.start(rows)
        self.app.annotations.write(dict(entries=entries))
        with closing(proxytool.open_db(self.path)) as conn, conn:
            collection = db.create_collection(conn, 'PRIVATE-list')
            for i, row in enumerate(rows, 1):
                if i % 19:
                    db.add_member(conn, collection, db.endpoint_id(row['proxy']))
            db.add_scope_exclusion(conn, rows[7]['proxy'])
            fixture.store_result(conn, (ws.profile_id(), rows[0]['proxy'], dict(rows[0], latency_ms=900)),
                                 access_revision=2)
        left = self.saved('All', view='all', collection=collection, mark='favorite', tag='private-TAG',
                          quick='speed', country='DE', q=':8080', sort='recommended')
        right = self.saved('Fresh', view='fresh', mark='noted', quick='http', max_latency=150, sort='speed')
        a, b = self.table(left), self.table(right)
        self.assertGreater(min(len(a), len(b)), 100)
        self.assertEqual({row['freshness'] for row in a}, set(BUCKETS))
        self.assertEqual({row['freshness'] for row in b}, {'fresh'})
        self.assertGreater(len(a), len({row['proxy'] for row in a}))
        self.assertTrue(all(n > 0 for n in expected(a, b)['overlap'].values()))
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as observer:
            version = observer.execute('PRAGMA data_version').fetchone()[0]
            before = self.files()
            self.assertEqual(self.compare(dict(left=ref(left), right=ref(right))), expected(a, b))
            self.assertEqual(self.compare(dict(left=ref(right), right=ref(left))), expected(b, a))
            self.assertEqual(observer.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(self.files(), before)

    def test_legacy_valid_zero_even_median_nearest_rank_and_missing_latency(self):
        times = [*range(19), 999, None, False, True, '12', -1, None]
        rows = [measurement(i, latency=value, country='DE' if i < 20 else 'FR') for i, value in enumerate(times)]
        self.start(rows, publish=False)
        left = self.saved('All', view='all')
        right = self.saved('Unknown latencies', view='all', country='FR')
        reference = expected(self.table(left), self.table(right), published=False)
        # A JSON number may overflow to infinity on decode. It is not a sample.
        with closing(sqlite3.connect(self.path)) as conn, conn:
            row = rows[20]
            raw = json.dumps(row).replace('"latency_ms": null', '"latency_ms": 1e309')
            conn.execute('UPDATE results SET payload=? WHERE proxy=?', (raw, row['proxy']))
        result = self.compare(dict(left=ref(left), right=ref(right)))
        self.assertEqual(result, reference)
        for side, values in [('left', (20, 9.5, 18)), ('right', (0, None, None))]:
            self.assertEqual(tuple(result[side][k] for k in ('latency_samples', 'median_ms', 'p95_ms')), values)
        self.assertEqual(result['overlap'], dict(left_only=20, shared=6, right_only=0, union=26))
        empty = self.saved('Empty', view='failed')
        no_match = self.saved('None', view='all', q='no-match')
        self.assertEqual(self.compare(dict(left=ref(empty), right=ref(no_match))),
                         expected([], [], published=False))

    def test_one_snapshot_for_measurements_clock_annotations_and_exclusions(self):
        rows = [measurement(i, age=20, valid_for=21, latency=i * 10) for i in range(1, 5)]
        self.start(rows)
        marks = {r['proxy']: dict(favorite=True, tags=['PRIVATE-tag']) for r in rows}
        self.app.annotations.write(dict(entries=marks))
        left = self.saved('Left', view='fresh', mark='favorite')
        right = self.saved('Right', view='fresh', tag='PRIVATE-tag')
        body = dict(left=ref(left), right=ref(right))
        before = expected(self.table(left), self.table(right))
        self.assertEqual(before['overlap']['shared'], 4)
        # The table reads have warmed the publication cache, so the first
        # admission below is part of the comparison itself.
        admit = gui.admission.admit
        moments = []

        def change_during_read(row, scope, access, policy, now, **kwargs):
            if not moments:
                with closing(sqlite3.connect(self.path)) as writer, writer:
                    writer.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',999) WHERE proxy=?",
                                   (rows[0]['proxy'],))
                    db.add_scope_exclusion(writer, rows[1]['proxy'])
                marks[rows[2]['proxy']]['tags'] = []
                self.app.annotations.write(dict(entries=marks))
                self.clock.return_value = NOW + 100
            moments.append(now)
            return admit(row, scope, access, policy, now, **kwargs)

        with patch.object(gui.admission, 'admit', side_effect=change_during_read), \
                patch.object(self.app, 'read_connection', wraps=self.app.read_connection) as opened:
            result = self.compare(body)
        self.assertEqual(set(moments), {NOW})
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(result, before)
        self.clock.return_value = NOW
        after = expected(self.table(left), self.table(right))
        self.assertEqual((after['left']['rows'], after['right']['rows']), (3, 2))
        self.assertEqual(self.compare(body), after)

    def test_equivalent_views_respect_legacy_exclusions_without_migrating_on_read(self):
        rows = [measurement(i, latency=i * 10) for i in range(4)]
        self.start(rows)
        self.app.scope_exclusions_doc.write(dict(exclusions=[dict(proxy=rows[0]['proxy'])]))
        a = self.saved('One', view='all', sort='quality')
        b = self.saved('Two', view='all', sort='speed')
        visible = [dict(row, freshness='fresh') for row in rows[1:]]
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as conn:
            version = conn.execute('PRAGMA data_version').fetchone()[0]
            before = self.files()
            self.assertEqual(self.compare(dict(left=ref(a), right=ref(b))), expected(visible, visible))
            self.assertEqual(conn.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(self.files(), before)
            self.assertEqual(conn.execute('SELECT count(*) FROM candidate_scope_exclusion').fetchone()[0], 0)

    def test_individual_nonfresh_tabs_use_only_their_own_measurements(self):
        rows = [measurement(1, age=3000, latency=100), measurement(2, error='PRIVATE-failed', latency=0),
                measurement(3, reliability=0.1, latency=23), measurement(4, latency=52), measurement(5)]
        del rows[3]['checked_at'], rows[3]['valid_until']
        self.start(rows)
        for first, second in [('stale', 'failed'), ('rejected', 'unknown')]:
            a, b = self.saved(first, view=first), self.saved(second, view=second)
            left, right = self.table(a), self.table(b)
            self.assertEqual([r['freshness'] for r in left + right], [first, second])
            self.assertEqual(self.compare(dict(left=ref(a), right=ref(b))), expected(left, right))

    def test_auth_validation_unavailable_view_and_revision_conflicts(self):
        self.start([measurement(1)])
        a = self.saved('A', view='all')
        b = self.saved('B', view='fresh')
        request = dict(left=ref(a), right=ref(b))
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.compare(request, 403, headers=headers)
        for invalid in ([], {}, dict(left=ref(a)), dict(request, extra=True), dict(request, right=ref(a)),
                        dict(request, left=a), dict(request, right={'id': b['id']}),
                        dict(request, left=dict(ref(a), revision='')), dict(request, right=None)):
            self.compare(invalid, 400)
        stored = self.app.views.read()
        stored['views'].append(dict(id='blocked', name='PRIVATE-hidden',
                                    query=dict(q='user:PRIVATE-password@example.invalid'), columns=['proxy']))
        self.app.views.write(stored)
        hidden = self.client.get(MANAGE).json()['views'][-1]
        self.assertIs(hidden['unavailable'], True)
        self.compare(dict(request, left=ref(hidden)), 400)
        self.compare(dict(request, right=dict(ref(b), revision=a['revision'])), 409, 'view_changed')
        self.client.post(MANAGE, json=dict(op='rename', name='PRIVATE-new', **ref(a))).raise_for_status()
        self.compare(request, 409, 'view_changed')
        renamed = self.client.get(MANAGE).json()['views'][0]
        self.client.post(MANAGE, json=dict(op='delete', **ref(b))).raise_for_status()
        self.compare(dict(left=ref(renamed), right=ref(b)), 409, 'view_changed')

    def test_missing_collection_and_missing_or_broken_snapshots_never_compare_as_empty(self):
        self.start([measurement(1)])
        a = self.saved('A', view='fresh')
        b = self.saved('B', view='all')
        missing = self.saved('C', collection='PRIVATE-no-such-list')
        self.compare(dict(left=ref(a), right=ref(missing)), 409, 'collection_missing')
        pair = dict(left=ref(a), right=ref(b))
        pointer = self.home / 'exports' / 'current.json'
        pointer.write_text('{"generation":".generation-PRIVATE-missing"}', encoding='utf-8')
        self.compare(pair, 409, 'snapshot_unavailable')
        (self.home / 'exports').rename(self.home / 'past')
        (self.home / 'last-profile.txt').rename(self.home / 'past-profile.txt')
        self.compare(pair, 409, 'snapshot_unavailable')
        (self.home / 'past-profile.txt').rename(self.home / 'last-profile.txt')
        self.path.rename(self.home / 'past.sqlite3')
        self.compare(pair, 409, 'snapshot_unavailable')
