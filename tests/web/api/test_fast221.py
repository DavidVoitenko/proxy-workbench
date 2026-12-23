"""CLI and authenticated API select by the timing of the admitted observation only."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import sqlite3
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.proxies.results import test_cached_private159 as fixture
from tests.web.api.test_apiv1_service import FakeKeys


class FastSaved(unittest.TestCase):
    member = fixture.CachedPrefix.member

    def setUp(self):
        fixture.CachedPrefix.setUp(self)
        permissions = frozenset({'collections.read', 'read.results', 'read.results.detail'})
        keys = FakeKeys([apiv1.Principal('reader', permissions=permissions, collections=(self.group,)),
                         apiv1.Principal('other', permissions=permissions, collections=('other',)),
                         apiv1.Principal('limited', permissions=permissions - {'read.results.detail'})])
        self.service = api.WorkbenchService(self.home)
        self.addCleanup(self.service._progress_version.close)
        self.service.clock = lambda: self.now
        self.client = apiv1.ApiV1(self.service, keys)

    def add(self, port, ms, ttl=600):
        address = self.member(port, 'NL', ttl=ttl)
        if ms is not None:
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',json(?)) WHERE proxy=?",
                              (json.dumps(ms), address))
        return address

    def read(self, want, *, tag=None, key='reader', status=200, **query):
        headers = {'Host': '127.0.0.1', 'Authorization': 'Bearer ' + key}
        if tag:
            headers['If-None-Match'] = tag
        response = self.client.handle(apiv1.Request(
            'GET', f'/v1/collections/{self.group}/matches', headers=headers,
            query=urlencode(dict(profile_id='personal', profile_revision=1, want=want, **query))))
        self.assertEqual(response.status_code, status, response.body[:160])
        return response

    def cli(self, want, *options, status=0, cached=True, plain=False):
        args = ['quick-find', '--data', str(self.home), '--collection', self.group, '--profile', 'personal',
                '--want', str(want), *options]
        if cached:
            args.append('--cached-only')
        if not plain:
            args.append('--json')
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = __main__.main(args)
        self.assertEqual(code, status, err.getvalue())
        if code == 2:
            self.assertEqual(out.getvalue(), '')
            return
        return out.getvalue().splitlines() if plain else json.loads(out.getvalue())

    def test_full_prefix_before_want_even_across_batches_and_default_decode_budget(self):
        self.conn.execute('BEGIN')
        slow = [self.add(10000 + i, 300, 3000 - i) for i in range(400)]
        late = self.add(10400, 1.25, 200)
        beyond = self.add(10401, 0, 5000)
        self.conn.commit()
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            for read in (lambda: self.cli(20, '--max-items', '401'), lambda: self.read(20, max_items=401).json()):
                decode.reset_mock()
                items = read()['items']
                self.assertEqual([item['proxy'] for item in items], slow[:20])
                self.assertFalse(any('latency_ms' in item for item in items))
                if sqlite3.sqlite_version_info >= (3, 38):
                    self.assertLessEqual(decode.call_count, 20)
        for response in (self.cli(1, '--sort', 'latency', '--max-items', '401'),
                         self.read(1, sort='latency', max_items=401).json(),
                         self.cli(1, '--max-latency-ms', '1.25', '--max-items', '401'),
                         self.read(1, max_latency_ms=1.25, max_items=401).json()):
            self.assertEqual((response['eligible'], response['found'], response['requests']), (401, 1, 0))
            self.assertEqual(response['items'][0]['proxy'], late)
            self.assertEqual(response['items'][0]['latency_ms'], 1.25)
        self.assertEqual(self.cli(2, '--sort', 'latency', plain=True), [beyond, late])

    def test_unknowns_last_tie_breaks_and_inclusive_bound_without_implicit_sort(self):
        unknown = [self.add(10000 + i, ms, 1000) for i, ms in enumerate((None, True, -1, '1'))]
        first = self.add(10004, 9.5)
        second = self.add(10005, 9.5)
        long = self.add(10006, 9.5, 800)
        zero = self.add(10007, 0, 180)
        self.conn.commit()
        for response in (self.cli(8, '--sort', 'latency'), self.read(8, sort='latency').json()):
            rows = response['items']
            self.assertEqual([r['proxy'] for r in rows], [zero, long, first, second, *unknown])
            self.assertTrue(all('latency_ms' not in row for row in rows[-4:]))
        for response in (self.cli(5, '--max-latency-ms', '9.5', status=1), self.read(5, max_latency_ms=9.5).json()):
            self.assertEqual([r['proxy'] for r in response['items']], [long, first, second, zero])
            self.assertEqual(response['missing'], 1)
        self.assertEqual(self.cli(1, '--max-latency-ms', '9.49', '--sort', 'latency', plain=True), [zero])

    def test_time_scope_permissions_and_conditional_refresh(self):
        first = self.add(10000, 5, 120)
        second = self.add(10001, 10, 300)
        future = self.add(10002, 1, 180)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, future))
        self.conn.commit()
        options = dict(sort='latency', min_valid_seconds=30)
        initial = self.read(1, **options)
        self.assertNotIn('ETag', dict(initial.headers))
        self.assertEqual(initial.json()['items'][0]['proxy'], first)
        self.now += 1
        current = self.read(1, **options)
        self.assertEqual(current.json()['items'][0]['proxy'], future)
        tag = dict(current.headers)['ETag']
        with patch.object(quick_find, '_cached_candidates', side_effect=AssertionError('rescanned')):
            self.assertEqual(self.read(1, tag=tag, status=304, **options).body, b'')
        self.assertEqual(self.read(1, tag=tag, min_valid_seconds=30).json()['items'][0]['proxy'], second)
        self.assertEqual(self.read(1, tag=tag, max_latency_ms=.5, **options).json()['missing'], 1)
        for key, status in [('other', 404), ('limited', 403)]:
            denied = self.read(1, tag=tag, key=key, status=status, **options)
            self.assertNotIn(b'192.0.2.', denied.body)
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(future),))
        self.conn.commit()
        valid = self.read(1, tag=tag, **options)
        self.assertEqual(valid.json()['items'][0]['proxy'], first)
        self.now += 89
        self.assertEqual(self.read(1, tag=dict(valid.headers)['ETag'], **options).json()['items'][0]['proxy'], second)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(second),))
        self.conn.commit()
        self.assertEqual(self.read(1, **options).json()['found'], 0)

    def test_delivery_replaces_expired_fastest_and_keeps_country(self):
        self.add(10000, 0, 110)
        valid = self.add(10001, 10, 300)
        self.conn.commit()
        self.args.want = 1
        with patch.object(self.work, 'clock', side_effect=[self.now, self.now + 10, self.now + 10]):
            result = quick_find.cached(self.work, self.args, (), cap=5000, sort='latency', min_valid_seconds=100)
        self.assertEqual([(r['proxy'], r['country']) for r in result['items']], [(valid, 'NL')])

    def test_legacy_newer_measurement_without_timing_cannot_borrow_an_older_win(self):
        previous = self.add(10000, 1)
        current = self.add(10001, 10)
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("""UPDATE results SET job_id='new',
                          payload=json_remove(json_set(payload,'$.checked_at',?), '$.latency_ms')
                          WHERE proxy=?""", (self.now - 1, previous))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='new'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        self.assertEqual(self.cli(2, '--sort', 'latency', plain=True), [current, previous])
        answer = self.read(2, sort='latency', max_latency_ms=10)
        self.assertEqual([r['proxy'] for r in answer.json()['items']], [current])
        self.assertNotIn('ETag', dict(answer.headers))

    def test_schema_documents_only_optional_timing(self):
        spec = apiv1.openapi_document()['paths']['/v1/collections/{id}/matches']['get']
        query = next(p for p in spec['parameters'] if p['name'] == 'filter')['schema']['properties']
        self.assertEqual(query['sort']['enum'], ['latency'])
        self.assertEqual(query['max_latency_ms']['exclusiveMinimum'], 0)
        schema = spec['responses']['200']['content']['application/json']['schema']
        row = schema['properties']['items']['items']
        self.assertIn('latency_ms', row['properties'])
        self.assertNotIn('latency_ms', row['required'])

    def test_invalid_options_never_start_a_job(self):
        for invalid in ('NaN', 'inf', '-1', '0', '600001'):
            self.cli(1, '--max-latency-ms', invalid, status=2)
            self.read(1, status=400, max_latency_ms=invalid)
        self.read(1, sort='unknown', status=400)
        self.cli(1, '--sort', 'unknown', status=2)
        self.cli(1, '--sort', 'latency', cached=False, status=2)
        self.cli(1, '--max-latency-ms', '100', cached=False, status=2)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)
