"""Private saved history through the loopback API and normal CLI. No probes."""
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quality, result_stability
from tests.proxies.results import test_bulk154 as bulk


WEEK = 7 * quality.DAY


class StableSaved(unittest.TestCase):
    member = bulk.SavedBatch.member
    poll = bulk.SavedBatch.poll
    batch = bulk.SavedBatch.batch
    compare = bulk.SavedBatch.compare
    add = bulk.SavedBatch.add

    def setUp(self):
        bulk.SavedBatch.setUp(self)
        self.job = jobs.JobStore(self.conn).submit(
            'check', jobs.Scope(self.group, 'saved', 1, filters={'pool_id': 'selected'}))
        self.conn.commit()

    def save(self, address, outcomes='++++-', *, oldest=None, age=10, job=True, checks=None):
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.history',json(?)) WHERE proxy=?",
                          (json.dumps(dict(checks=len(outcomes) if checks is None else checks)), address))
        row = json.loads(self.conn.execute("SELECT payload FROM results WHERE proxy=?", (address,)).fetchone()[0])
        for i, outcome in enumerate(outcomes):
            at = oldest if oldest and i == len(outcomes) - 1 else self.now - age - i
            sample = dict(target=0, attempt=1, ok=outcome == '+')
            if sample['ok']:
                sample['status'] = 200
            else:
                sample['error'] = 'TCP_REFUSED' if outcome == '-' else 'HTTP_503'
            verdict = dict(row, checked_at=at, history=dict(last_ok=at if sample['ok'] else None),
                           check_passed=sample['ok'], samples=[sample], notes='private-marker')
            proxytool.record_observation(self.conn, verdict, job_id=self.job.id if job else None,
                                         endpoint_id=db.endpoint_id(address), access=proxytool.PUBLIC_ACCESS,
                                         profile='saved', profile_revision=1)
        self.conn.commit()

    def test_select_before_want_keep_prefix_latency_ttl_and_group_order(self):
        self.save(self.first, '++++')
        self.save(self.second, '++++?')
        fast = self.add(10003, 'DE', 12, ttl=310)
        slow = self.add(10004, 'DE', 13, ttl=410)
        self.save(fast)
        self.save(slow, '+++++')
        groups = [dict(want=1), dict(want=1, max_items=2, stable_only=True),
                  dict(want=1, stable_only=True, sort='latency', countries='DE', max_latency_ms=12),
                  dict(want=2, stable_only=True, protocol='http', min_valid_seconds=310),
                  dict(want=3, stable_only=True), dict(want=1, stable_only=False, max_items=2)]
        rows = self.batch(groups)
        self.assertEqual([[r['proxy'] for r in group['items']] for group in rows],
                         [[slow], [], [fast], [slow], [slow, fast], [self.second]])
        self.compare(groups, rows)
        self.assertEqual(rows[1]['eligible'], 2)
        self.assertTrue(rows[1]['stable_only'])
        self.assertNotIn('stable_only', rows[0])
        self.assertNotIn('history', json.dumps(rows))
        self.assertEqual(self.poll(stable_only=False).json()['items'], self.poll().json()['items'])

    def test_rolling_window_entry_exit_and_etag_even_from_empty(self):
        self.save(self.second, '++++--', oldest=self.now - WEEK + 5)
        stable = dict(stable_only=True, min_valid_seconds=60)
        initial = self.poll(**stable)
        self.assertEqual(initial.json()['found'], 0)
        tag = initial.headers['etag']
        self.poll(tag)
        self.now += 4
        with patch.object(result_stability.PrivateRatings, '_records', side_effect=AssertionError('rescan')):
            self.poll(tag, 304, **stable)
        self.now += 1
        updated = self.poll(tag, **stable)
        self.assertEqual(updated.json()['found'], 1)
        self.now += 115
        self.assertEqual(self.poll(updated.headers['etag'], **stable).json()['found'], 0)
        self.now -= 120
        self.save(self.first, oldest=self.now - WEEK + 1)
        response = self.poll(tag, **stable)
        self.assertEqual(response.json()['found'], 1)
        self.now += 1
        self.assertEqual(self.poll(response.headers['etag'], **stable).json()['found'], 0)

    def test_scope_and_revocation_after_selection(self):
        self.save(self.first)
        self.save(self.second, job=False)
        params = dict(want=2, stable_only=True)
        self.keys.principals['reader'] = replace(self.reader, pools=('selected',))
        reply = self.poll(**params)
        self.assertEqual([i['proxy'] for i in reply.json()['items']], [self.first])
        denied = replace(self.reader, pools=('another',))
        self.keys.principals['reader'] = denied
        self.assertEqual(self.poll(reply.headers['etag'], **params).json()['found'], 0)
        self.keys.principals['reader'] = replace(self.reader, collections=())
        self.assertEqual(self.poll(**params).json()['found'], 2)
        original = result_stability.PrivateRatings.select

        def narrow(ratings, ids):
            self.keys.principals['reader'] = denied
            return original(ratings, ids)

        with patch.object(result_stability.PrivateRatings, 'select', narrow):
            self.poll(status=403, **params)
            self.keys.principals['reader'] = self.reader
            self.batch([params], status=403)
        self.keys.principals['reader'] = self.reader
        self.conn.execute("UPDATE job SET collection_id='another'")
        self.conn.commit()
        self.assertEqual(self.poll(**params).json()['found'], 0)

    def test_mixed_groups_recompute_after_clock_crosses_history_boundary(self):
        self.save(self.first, '++++--', oldest=self.now - WEEK + 5)
        self.save(self.second, oldest=self.now - WEEK + 5)
        original = result_stability.PrivateRatings.select
        final = self.now + 5

        def advance(ratings, ids):
            selected = original(ratings, ids)
            self.now = final
            return selected

        groups = [dict(want=1, stable_only=True), dict(want=1), dict(want=1, stable_only=True, sort='latency')]
        with patch.object(result_stability.PrivateRatings, 'select', advance):
            result = self.batch(groups)
        self.assertEqual([g['items'][0]['proxy'] for g in result], [self.first, self.second, self.first])
        self.compare(groups, result)

    def test_cli_shortfall_batch_switch_and_closed_schema(self):
        self.save(self.first)
        source = self.home / 'filter.json'
        source.write_text(json.dumps(dict(self.profile, groups=[dict(want=1), dict(want=1, stable_only=True)])))

        def run(code, *options):
            out = StringIO()
            with (redirect_stdout(out), redirect_stderr(StringIO()), patch.object(proxytool.time, 'time', return_value=self.now)):
                rc = __main__.main(['quick-find', '--data', str(self.home), '--collection', self.group,
                                    '--json', *options])
            self.assertEqual(rc, code)
            return json.loads(out.getvalue()) if code != 2 else None

        single = ('--profile', 'saved', '--want', '2', '--stable-only')
        run(2, *single)
        result = run(1, *single, '--cached-only')
        self.assertEqual((result['requests'], result['bytes'], result['missing']), (0, 0, 1))
        self.assertEqual(result['items'], self.poll(stable_only=True).json()['items'])
        for flags, expected in (([], self.second), (['--stable-only'], self.first)):
            groups = run(0, '--cached-batch', str(source), *flags)['groups']
            self.assertEqual([g['items'][0]['proxy'] for g in groups], [expected, self.first])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)
        for value in (1, 'true', None):
            self.batch([dict(want=1, stable_only=value)], 400)
        self.poll(stable_only=['true', 'false'], status=400)
        self.poll(stable_only='sometimes', status=400)
        paths = json.loads(apiv1.openapi_path().read_text())['paths']
        for route in ('/v1/collections/{id}/matches', '/v1/collections/{id}/matches/batch'):
            self.assertEqual(paths[route], apiv1.openapi_document()['paths'][route])

    def test_strict_verdict_job_and_access_identity_and_exclusive_day(self):
        self.save(self.first, '+++++', age=quality.DAY - 1)
        self.save(self.second, '+++++', age=quality.DAY)
        params = dict(want=1, stable_only=True)
        initial = self.poll(**params)
        self.assertEqual([x['proxy'] for x in initial.json()['items']], [self.first])
        self.now += 1
        self.assertEqual(self.poll(initial.headers['etag'], **params).json()['found'], 0)
        self.now -= 1
        saved_id, raw = self.conn.execute(
            'SELECT id,verdict FROM observations WHERE endpoint_id=? ORDER BY started_at LIMIT 1',
            (db.endpoint_id(self.first),)).fetchone()
        for change in (dict(profile_id='other'), dict(collection_id='other'), dict(profile_revision=True),
                       dict(network_id='other'), dict(access_id='other'), dict(access_revision=2),
                       dict(access_ref='marker'), dict(job_id='other'), dict(generation='other'),
                       dict(endpoint_id='other'), dict(confirmed=False)):
            with self.subTest(change=change):
                self.conn.execute('UPDATE observations SET verdict=? WHERE id=?',
                                  (json.dumps(dict(json.loads(raw), **change)), saved_id))
                self.conn.commit()
                self.assertEqual(self.poll(**params).json()['found'], 0)
        self.conn.execute('UPDATE observations SET verdict=?, access_revision=2 WHERE id=?', (raw, saved_id))
        self.conn.commit()
        self.assertEqual(self.poll(**params).json()['found'], 0)
        self.conn.execute('UPDATE observations SET access_revision=1, profile_revision=2 WHERE id=?', (saved_id,))
        self.conn.commit()
        self.assertEqual(self.poll(**params).json()['found'], 0)

    def test_legacy_recency_and_missing_or_ambiguous_evidence(self):
        self.save(self.first, '+++++')
        self.save(self.second, '+++++', oldest=self.now - 11)
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("UPDATE results SET job_id='new', payload=json_remove(json_set(payload,'$.checked_at',?),"
                          "'$.history') WHERE proxy=?", (self.now - 1, self.first))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='new'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        groups = [dict(want=2), dict(want=2, stable_only=True)]
        self.assertEqual([g['found'] for g in self.batch(groups)], [2, 0])
        self.conn.execute("DELETE FROM results WHERE job_id='new'")
        self.conn.commit()
        stable = self.poll(stable_only=True)
        self.assertNotIn('etag', stable.headers)
        self.assertEqual([row['proxy'] for row in stable.json()['items']], [self.first])
        self.conn.execute('ALTER TABLE observations RENAME TO old_log')
        self.conn.commit()
        self.assertEqual([g['found'] for g in self.batch(groups)], [2, 0])

    def test_limits_and_no_history_work_when_disabled_or_already_scored(self):
        self.save(self.first, checks=6)
        self.save(self.second, '++++++++--', checks=100)
        with patch.object(result_stability.PrivateRatings, '_records', side_effect=AssertionError('history')):
            self.batch([dict(want=1), dict(want=2, stable_only=False)])
            self.poll(stable_only=False)
        groups = [dict(want=2, stable_only=True)] * 8
        with patch.object(quality, '_observation', wraps=quality._observation) as decode:
            rows = self.batch(groups)
            self.assertEqual(decode.call_count, 15)
        self.assertTrue(all([item['proxy'] for item in g['items']] == [self.second] for g in rows))
        for name, value in (('BYTE_LIMIT', 8), ('VERDICT_LIMIT', 8), ('HISTORY_CANDIDATES', 9)):
            with patch.object(quality, name, value):
                self.assertEqual(self.poll(stable_only=True).json()['found'], 0)

    def test_ordered_pages_find_stable_rows_after_unqualified_prefix(self):
        for port in range(11000, 11100):
            self.add(port, 'NL', port - 11000, ttl=12000 - port)
        for port in (11080, 11098, 11099):
            self.save(f'http://192.0.2.1:{port}')
        groups = [dict(want=2, countries='NL', sort='latency', stable_only=True),
                  dict(want=2, countries='NL', stable_only=True, max_items=98),
                  dict(want=1, countries='NL', stable_only=True, max_items=80)]
        rows = self.batch(groups)
        self.assertEqual([g['found'] for g in rows], [2, 1, 0])
        self.assertEqual([i['latency_ms'] for i in rows[0]['items']], [80, 98])
        self.compare(groups, rows)

    def test_pinned_history_then_revalidate_commit_and_future_dates(self):
        self.save(self.first)
        original = result_stability.PrivateRatings._records

        def write(ratings, candidates):
            self.assertTrue(ratings.conn.in_transaction)
            with closing(self.service.writable_connection()) as writer, writer:
                writer.execute('DELETE FROM observations')
            return original(ratings, candidates)

        with patch.object(result_stability.PrivateRatings, '_records', write):
            initial = self.poll(stable_only=True)
        self.assertEqual(initial.json()['found'], 1)
        self.assertEqual(self.poll(initial.headers['etag'], stable_only=True).json()['found'], 0)
        future = self.member(11000, 300, checked=1)
        self.save(future, '+++++', age=-1)
        self.assertNotIn('etag', self.poll(stable_only=True).headers)
        self.now += 1
        self.assertEqual(self.poll(stable_only=True).json()['found'], 1)

    def test_long_private_histories_stop_at_decisions_and_keep_cli_and_api_order(self):
        expired = self.add(11000, 'DE', 1, ttl=-1)
        refused = self.add(11001, 'DE', 2)
        fast = self.add(11002, 'DE', 3)
        slow = self.add(11003, 'DE', 4)
        self.save(expired, '+' * 80)
        self.save(refused, '-' + '+' * 79)
        self.save(fast, '?' * 12 + '+' * 68)
        self.save(slow, '++++++++--' + '+' * 70)
        query = dict(want=2, stable_only=True, sort='latency', countries='DE')
        # Count actual verdicts delivered by SQLite, including those a
        # grouping iterator would drain without ever decoding their JSON.
        delivered = {}
        connect = self.service.connection

        def measured(*args, **kwargs):
            conn = connect(*args, **kwargs)
            factory = conn.row_factory

            def count(cursor, row):
                if len(row) == 4 and cursor.description[1][0] == 'started_at' and isinstance(row[2], bytes):
                    delivered[row[0]] = delivered.get(row[0], 0) + 1
                return factory(cursor, row)

            conn.row_factory = count
            return conn

        with patch.object(self.service, 'connection', measured):
            group, again = self.batch([query, query])
        self.assertEqual(group, again)
        self.assertEqual([item['proxy'] for item in group['items']], [fast, slow])
        self.assertEqual(delivered, {db.endpoint_id(refused): 1, db.endpoint_id(fast): 23, db.endpoint_id(slow): 11})
        self.compare([query], [group])
        with (redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err,
              patch.object(proxytool.time, 'time', return_value=self.now)):
            code = __main__.main(['quick-find', '--data', str(self.home), '--collection', self.group,
                                  '--profile', 'saved', '--cached-only', '--stable-only', '--sort', 'latency',
                                  '--country', 'DE', '--want', '2', '--json'])
        self.assertEqual(code, 0, err.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual((result['items'], result['requests'], result['bytes']), (group['items'], 0, 0))
        with patch.object(sqlite3, 'sqlite_version_info', (3, 42, 0)):
            self.assertEqual(self.batch([query]), [group])
        with self.conn:
            self.conn.execute('DROP INDEX observations_endpoint_started')
        self.assertEqual(self.batch([query]), [group])

    def test_long_history_caps_count_all_visible_bytes_and_only_visible_rows(self):
        self.keys.principals['reader'] = replace(self.reader, pools=('selected',))
        self.save(self.first, '+' * 64)
        self.save(self.first, '-', age=200, job=False, checks=64)
        with self.conn:
            self.conn.execute("UPDATE observations SET verdict=zeroblob(?) WHERE job_id IS NULL",
                              (quality.VERDICT_LIMIT + 1,))
        size, = self.conn.execute('SELECT sum(length(CAST(verdict AS BLOB))) FROM observations '
                                  'WHERE job_id IS NOT NULL').fetchone()
        for limit, budget, found in ((64, size, 1), (64, size - 1, 0), (63, size, 0)):
            with (patch.object(quality, 'HISTORY_CANDIDATES', limit), patch.object(quality, 'BYTE_LIMIT', budget)):
                self.assertEqual(self.poll(stable_only=True).json()['found'], found)
        with self.conn:
            self.conn.execute('UPDATE observations SET verdict=zeroblob(?) WHERE started_at=?',
                              (quality.VERDICT_LIMIT + 1, self.now - 73))
        self.assertEqual(self.poll(stable_only=True).json()['found'], 0)

    def test_tie_at_tenth_confirmed_check_reopens_long_history_on_etag_boundary(self):
        self.save(self.first, '+' * 10, oldest=self.now - WEEK + 2)
        self.save(self.first, '+', age=WEEK - 2)
        self.save(self.first, '+' * 40, age=WEEK + 1, checks=51)
        first = self.poll(stable_only=True)
        self.assertEqual(first.json()['found'], 0)
        self.now += 1
        self.poll(first.headers['etag'], 304, stable_only=True)
        self.now += 1
        updated = self.poll(first.headers['etag'], stable_only=True)
        self.assertEqual([item['proxy'] for item in updated.json()['items']], [self.first])
