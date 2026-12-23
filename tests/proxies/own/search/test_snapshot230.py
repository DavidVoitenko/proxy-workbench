"""One HTTP selection from multiple authorized private jobs, tested on a loopback server."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.own.search import api as private_find_api, matches as private_matches
from tests.proxies.jobs import test_batch229 as batch, test_readwatch213 as fixture
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class Snapshot(unittest.TestCase):
    another = batch.BatchWatch.another
    done = batch.BatchWatch.done
    cli = batch.BatchWatch.cli
    complete = fixture.PrivateWatch.complete

    def setUp(self):
        batch.BatchWatch.setUp(self)
        self.http = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{self.port}', trust_env=False))

    def read(self, option='', *, ids=None, key=OWNER, tag=None, status=200):
        headers = {'Authorization': 'Bearer ' + key}
        if tag:
            headers['If-None-Match'] = tag
        ids = ids or self.ids
        answer = self.http.get('/v1/jobs/progress?ids=' + ','.join(ids) + option, headers=headers)
        self.assertEqual(answer.status_code, status, answer.text[:250])
        for token in (OWNER, 'private-note', 'service.invalid', 'find_request'):
            self.assertNotIn(token, answer.text)
        return answer

    def test_cli_one_get_and_no_cursor_or_event_leak(self):
        self.done(0)
        self.done(1)
        timings(self.conn, [(5, FIRST), (17, SECOND)])
        output, = self.cli('--snapshot-matches', '--max-requests', '1', '--sort', 'latency',
                           '--max-latency-ms', '8', '--min-valid-seconds', '90')
        self.assertEqual(output['type'], 'matches.snapshot')
        self.assertEqual([row['job_id'] for row in output['jobs']], self.ids)
        first, second = output['jobs']
        self.assertEqual([row['proxy'] for row in first['items']], [FIRST])
        self.assertEqual(first['items'][0]['latency_ms'], 5)
        self.assertEqual(second['items'], [])
        self.assertEqual(first['as_of'], second['as_of'])
        self.assertEqual(self.cli('--snapshot-matches', key='foreign', expected=2), [])
        self.assertEqual(self.cli('--snapshot-matches', '--resume', str(self.home / 'cursor'), expected=2), [])
        self.assertFalse((self.home / 'cursor').exists())

    def test_ordinary_progress_is_address_free_and_scope_is_checked_first(self):
        self.done(0)
        self.done(1)
        self.assertNotIn(FIRST, self.read().text)
        self.read('&matches=true', key='limited', status=403)
        raw = self.read('&matches=true', key='foreign').json()
        self.assertEqual(raw['visible'], 0)
        self.assertEqual([row['status'] for row in raw['items']], [404, 404])
        for option in ('&match_limit=3', '&matches=true&match_limit=0', '&matches=true&match_limit=1001',
                       '&matches=true&matches=false', '&matches=true&match_limit=1&match_limit=2',
                       '&min_valid_seconds=0', '&matches=true&max_latency_ms=0', '&matches=true&sort=bad'):
            self.read(option, status=400)
        extra = self.store.submit('check', self.store.job(self.job).scope, [jobs.QueueItem('ineligible')])
        failure = self.read('&matches=true', ids=[self.job, extra.id], status=400)
        self.assertNotIn(FIRST, failure.text)
        mixed = self.read('&matches=true', ids=[self.job, 'not-found']).json()
        self.assertEqual(mixed['visible'], 1)
        self.assertNotIn('matches', mixed['items'][1])

    def test_same_snapshot_scope_and_validity_during_group_read(self):
        self.done(0)
        self.done(1)
        original = private_find_api.matches
        changed = False

        def change(*args, **kwargs):
            nonlocal changed
            result = original(*args, **kwargs)
            if not changed:
                changed = True
                with closing(sqlite3.connect(args[0].db_path)) as writer:
                    writer.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
                    writer.commit()
            return result

        with patch.object(private_find_api, 'matches', change):
            first = self.read('&matches=true')
        self.assertEqual([r['matches']['found'] for r in first.json()['items']], [1, 1])
        after = self.read('&matches=true', tag=first.headers['etag'])
        self.assertEqual([r['matches']['found'] for r in after.json()['items']], [0, 0])

    def test_conditional_wait_uses_a_group_tag_and_never_reuses_an_expired_answer(self):
        self.complete(FIRST, lifetime=100)
        self.complete(SECOND, lifetime=200)
        option = '&matches=true&match_limit=1&min_valid_seconds=80'
        first = self.read(option)
        self.assertEqual(first.json()['items'][0]['matches']['items'][0]['proxy'], FIRST)
        tag = first.headers['etag']
        with patch.object(private_matches, '_member_query', side_effect=AssertionError('unexpected scan')):
            self.assertEqual(self.read(option + '&wait_s=.02', tag=tag, status=304).content, b'')
        self.read(option, ids=list(reversed(self.ids)), tag=tag)
        self.read('&matches=true', tag=tag)
        self.now += 20
        next_page = self.read(option, tag=tag)
        self.assertEqual(next_page.json()['items'][0]['matches']['items'][0]['proxy'], SECOND)
        self.read(option, tag=next_page.headers['etag'], status=304)
        self.read(option, tag=next_page.headers['etag'], key='limited', status=403)

    def test_crossing_margin_while_reading_second_job_refills_first(self):
        self.complete(FIRST, lifetime=100)
        self.complete(SECOND, lifetime=200)
        original = private_find_api.matches

        def tick(service, store, job, **kwargs):
            if job.id == self.ids[1]:
                self.now += 20
            return original(service, store, job, **kwargs)

        with patch.object(private_find_api, 'matches', tick):
            page = self.read('&matches=true&match_limit=1&min_valid_seconds=80')
        left, right = page.json()['items']
        self.assertEqual(left['matches']['as_of'], right['matches']['as_of'])
        self.assertEqual([r['proxy'] for r in left['matches']['items']], [SECOND])
        self.assertNotIn('etag', page.headers)

    def test_key_restricted_while_reading_does_not_receive_earlier_selections(self):
        self.done(0)
        self.done(1)
        original = private_find_api.matches
        owner = self.keys.principals[OWNER]

        def revoked(*args, **kwargs):
            result = original(*args, **kwargs)
            self.keys.principals[OWNER] = replace(owner, permissions=frozenset({'jobs.read'}))
            return result

        with patch.object(private_find_api, 'matches', revoked):
            answer = self.read('&matches=true', status=403)
        self.assertNotIn('192.0.2.', answer.text)
        schema = apiv1.openapi_document()['paths']['/v1/jobs/progress']['get']
        self.assertTrue(any(p['name'] == 'match_limit' for p in schema['parameters']))
        self.assertIn('matches', json.dumps(schema))
