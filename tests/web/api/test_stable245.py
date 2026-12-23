"""The published results API rates confirmed, visible observations on loopback."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import stability as api_stability, v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quality, result_stability
from tests.web.api import test_fast_result_api as fast
from tests.support import web_support as ws, workbench_support as fixture


PROFILE = ws.profile_id()
COLLECTION = db.PUBLIC_COLLECTION_ID
WEEK = 7 * quality.DAY
GRANTS = frozenset(('read.results', 'read.results.detail'))


class StableResults(unittest.TestCase):
    def setUp(self):
        fast.FastResultApi.setUp(self)
        self.service = self.server.workbench_service
        self.keys = self.server.control_api.keys.principals
        self.keys['full'] = apiv1.Principal('full', permissions=GRANTS)
        self.keys['scoped'] = apiv1.Principal('scoped', permissions=GRANTS,
                                              collections=(COLLECTION,), pools=('only',))
        self.conn = self.enterContext(closing(proxytool.open_db(self.service.db_path)))
        fixture.store_profile(self.conn, PROFILE, ws.PROFILE_CONFIG)
        self.conn.commit()
        self.rows = []

    def add(self, number, replies='++++-', *, age=2, oldest=None, job=None, **changes):
        proxy = f'http://192.0.2.1:{1000 + number}'
        row = ws.measurement(proxy, now=self.now, age=age, country='DE', latency=number,
                             history=dict(checks=len(replies), passes=replies.count('+'), last_ok=self.now - age))
        row.update(changes)
        fixture.store_result(self.conn, (PROFILE, proxy, row))
        for i, outcome in enumerate(replies):
            when = oldest if oldest is not None and i == len(replies) - 1 else self.now - age - i
            self.observe(row, when, outcome, job=job)
        self.rows.append(row)
        return row

    def observe(self, row, at, outcome='+', *, job=None, **changes):
        sample = dict(target=0, attempt=1, ok=outcome == '+')
        if sample['ok']:
            sample['status'] = 200
        else:
            sample['error'] = 'TCP_REFUSED' if outcome == '-' else 'HTTP_503'
        saved = dict(row, checked_at=at, history=dict(last_ok=at if sample['ok'] else None), samples=[sample])
        saved.update(changes)
        proxytool.record_observation(self.conn, saved, job_id=job, endpoint_id=db.endpoint_id(row['proxy']),
                                     access=proxytool.PUBLIC_ACCESS, profile=PROFILE, profile_revision=1)

    def publish(self, *, extra=None):
        self.conn.commit()
        scope = exportsvc.ExportScope(identity=core.Scope(COLLECTION, PROFILE, 1))
        artifact = exportsvc.write_snapshot(self.exports, self.rows, scope=scope, now=self.now, extra=extra)
        return exportsvc.publish(artifact, self.exports, confirm=True).generation

    def request(self, *, key='full', status=200, tag=None, **options):
        headers = {'Authorization': 'Bearer ' + key}
        if tag:
            headers['If-None-Match'] = tag
        response = self.client.get('/v1/results', headers=headers, params=dict(
            dict(include_age=False, sort='speed', stable_only=True), **options))
        self.assertEqual(response.status_code, status, response.text[:300])
        if status == 304:
            self.assertFalse(response.content)
            self.assertEqual(response.headers['etag'], tag)
        return response

    def test_rule_scope_and_ordinary_list(self):
        good = self.add(1)
        # The shipped exporter strips both public access fields.
        good.pop('access_id')
        good.pop('access_revision')
        short = self.add(2, '++++', stable=True)
        self.add(3, '-++++')
        self.add(4, '+++--')
        self.add(5, '++++?')
        self.add(6, '+++++', oldest=self.now - WEEK)
        self.add(7, '+++++', oldest=self.now - 9)
        self.rows[-1]['checked_at'] -= 1
        neutral = self.add(8, '?++++-')
        for i, change in enumerate((dict(network_id='elsewhere'), dict(profile_id='another'),
                                    dict(profile_revision=2), dict(access_id='other'), dict(collection_id='other'),
                                    dict(generation='other'), dict(confirmed=False)), 1):
            self.observe(short, self.now - 30 - i, **change)
            if 'confirmed' not in change:
                self.rows.append(dict(good, **change))
        self.publish()
        with patch.object(self.service, 'connection', side_effect=AssertionError('no observations needed')):
            plain = self.request(key='reader', stable_only=False).json()
            self.assertEqual(plain['total'], len(self.rows))
            self.request(key='reader', status=403)
            self.request(stable_only='sometimes', status=400)
            self.request(stable_only=['true', 'false'], status=400)
        body = self.request().json()
        self.assertEqual([r['proxy'] for r in body['items']], [good['proxy'], neutral['proxy']])
        self.assertEqual(self.request(max_latency_ms=5, country='DE').json()['total'], 1)
        self.assertEqual(self.request(profile_revision=2).json()['total'], 0)
        self.assertEqual(self.request(profile_id='another').json()['total'], 0)
        self.assertEqual(self.request(collection_id='other').json()['total'], 0)
        self.assertNotIn('samples', body['items'][0])
        self.publish(extra={'request_profile_digest': 'different'})
        self.assertEqual(self.request().json()['total'], 0)

    def test_cursor_and_validator_change_even_for_a_swap_on_later_pages(self):
        self.add(1)
        leaving = self.add(2, oldest=self.now - WEEK + 4)
        entering = self.add(3, '++++--', oldest=self.now - WEEK + 4)
        self.publish()
        first = self.request(limit=1)
        tag = first.headers['etag']
        cursor = first.json()['next_cursor']
        self.assertEqual(first.json()['total'], 2)
        self.request(limit=1, tag=tag, status=304)
        self.request(limit=1, cursor=cursor, stable_only=False, status=409)
        second = self.request(limit=1, cursor=cursor)
        self.assertEqual(second.json()['items'][0]['proxy'], leaving['proxy'])
        self.now += 4
        fresh = self.request(limit=1, tag=tag)
        self.assertEqual(fresh.json()['items'], first.json()['items'])
        self.assertEqual(fresh.json()['total'], 2)
        self.assertNotEqual(fresh.headers['etag'], tag)
        self.request(limit=1, cursor=cursor, tag=second.headers['etag'], status=409)
        page = self.request(limit=1, cursor=fresh.json()['next_cursor'])
        self.assertEqual(page.json()['items'][0]['proxy'], entering['proxy'])
        self.now -= 4
        self.request(limit=1, tag=tag, status=304)
        self.now += 900
        self.assertEqual(self.request(limit=1, tag=tag).json()['total'], 0)

    def test_scoped_jobs_permission_recheck_and_rate_limit(self):
        store = jobs.JobStore(self.conn)
        job = store.submit('check', jobs.Scope(COLLECTION, PROFILE, 1, filters={'pool_id': 'only'}))
        self.add(1, job=job.id)
        self.add(2)
        self.publish()
        self.assertEqual(self.request().json()['total'], 2)
        self.assertEqual(self.request(key='scoped').json()['total'], 1)
        self.keys['scoped'] = replace(self.keys['scoped'], pools=('different',))
        self.assertEqual(self.request(key='scoped').json()['total'], 0)
        self.keys['once'] = apiv1.Principal('once', permissions=GRANTS, rate_limit=(1, 60))
        tag = self.request(key='once').headers['etag']
        self.request(key='once', tag=tag, status=429)
        original = api_stability.select

        def revoke(*args):
            answer = original(*args)
            self.keys['full'] = replace(self.keys['full'], permissions=frozenset(('read.results',)))
            return answer

        with patch.object(api_stability, 'select', side_effect=revoke):
            self.request(tag=tag, status=403)

    def test_batch_history_reused_until_commit_and_one_pinned_read(self):
        for i in range(120):
            self.add(i)
        self.publish()
        sql = []
        original = self.service.connection

        def traced():
            conn = original()
            conn.set_trace_callback(sql.append)
            return conn

        read = result_stability.stable_addresses

        def commit(conn, *args, **kwargs):
            self.assertTrue(conn.in_transaction)
            with closing(sqlite3.connect(self.service.db_path)) as writer, writer:
                writer.execute('DELETE FROM observations WHERE endpoint_id=?',
                                  (db.endpoint_id(self.rows[-1]['proxy']),))
            return read(conn, *args, **kwargs)

        with patch.object(self.service, 'connection', side_effect=traced):
            with patch.object(result_stability, 'stable_addresses', side_effect=commit):
                first = self.request(limit=5)
            self.assertEqual(first.json()['total'], 120)
            updated = self.request(limit=5, tag=first.headers['etag'])
            self.assertEqual(updated.json()['total'], 119)
            self.assertEqual(sum('FROM observations' in s for s in sql), 6)
            sql.clear()
            self.request(limit=5, tag=updated.headers['etag'], status=304)
            self.request(limit=5, cursor=updated.json()['next_cursor'])
            self.assertFalse(sql)
        self.publish()
        self.request(limit=5, cursor=updated.json()['next_cursor'], status=409)

    def test_missing_history_or_different_targets_do_not_fall_back_to_lifetime_score(self):
        self.add(1, '+++++')
        self.publish(extra={'targets': [{'url': 'https://unrelated.invalid/'}]})
        self.assertEqual(self.request().json()['total'], 0)
        self.publish(extra={'targets': [{'url': proxytool.public_url(t['url'])}
                                       for t in ws.PROFILE_CONFIG['targets']]})
        first = self.request()
        self.assertEqual(first.json()['total'], 1)
        with patch.object(self.service, 'db_path', self.exports / 'absent.db'):
            self.assertEqual(self.request(tag=first.headers['etag']).json()['total'], 0)
        with self.conn:
            self.conn.execute('UPDATE profiles SET revision=2 WHERE id=?', (PROFILE,))
        self.assertEqual(self.request(tag=first.headers['etag']).json()['total'], 0)
        self.assertEqual(self.request(stable_only=False).json()['total'], 1)

    def test_openapi(self):
        operation = apiv1.openapi_document()['paths']['/v1/results']['get']
        self.assertEqual(operation, json.loads(apiv1.openapi_path().read_text())['paths']['/v1/results']['get'])
        params = operation['parameters'][0]['schema']['properties']
        self.assertEqual(params['stable_only']['type'], 'boolean')
        self.assertIn('stable_only requires read.results.detail', operation['description'])
