"""Resume an interrupted group wait through the public API on loopback."""
import asyncio
from contextlib import closing
from io import StringIO
import json
import sqlite3
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import job_reads as api_job_reads, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.own.search import test_snapshot230 as prior
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class GroupRestart(unittest.TestCase):
    read = prior.Snapshot.read
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    cli = prior.Snapshot.cli

    def setUp(self):
        with patch.object(apiv1, 'make_server', wraps=apiv1.make_server) as start:
            prior.Snapshot.setUp(self)
        self.service = start.call_args.kwargs['service']
        self.path = self.home / 'group.wait'
        self.options = ('--snapshot-matches', '--until-matches', '1', '--min-valid-seconds', '30',
                        '--max-requests', '3', '--max-seconds', '60')
        self.resume = (*self.options, '--resume-matches', str(self.path))

    def watch(self, output, **kwargs):
        return asyncio.run(watch_jobs.watch_jobs(
            self.ids, api_port=self.port, snapshot_matches=True, until_matches=1, min_valid_seconds=30,
            max_seconds=60, wait_s=1, max_requests=3, output=output, **kwargs))

    def pause(self):
        self.done(0)
        deliver = watch_jobs._deliver_snapshot
        output = StringIO()

        def cancel(*args, **kwargs):
            self.assertFalse(deliver(*args, **kwargs)[0])
            raise asyncio.CancelledError

        with patch.object(watch_jobs, '_deliver_snapshot', cancel), self.assertRaises(asyncio.CancelledError):
            self.watch(output, match_checkpoint=self.path)
        self.assertEqual(output.getvalue(), '')
        raw = self.path.read_text()
        for value in (*self.ids, FIRST, SECOND, OWNER, 'private-note', 'find_request', 'W/"', str(self.home)):
            self.assertNotIn(value, raw)
        state = json.loads(raw)
        self.assertEqual(state['requests'], 2)
        self.assertEqual(state['seq'], [self.store.last_seq(job) for job in self.ids])
        self.assertLess(state['budget'], 8 * 1024**2)
        return state

    def test_scope_only_for_complete_visible_match_group_and_stable_across_progress(self):
        option = '&matches=true'
        self.assertNotIn('match_scope', self.read().json())
        self.assertNotIn('match_scope', self.read(option, ids=[self.job, 'missing']).json())
        self.assertNotIn('match_scope', self.read(option, key='foreign').json())
        scope = self.read(option).json()['match_scope']
        self.assertRegex(scope, '^[0-9a-f]{64}$')
        self.done(0)
        self.assertEqual(self.read(option + '&match_limit=1').json()['match_scope'], scope)
        self.assertNotEqual(self.read(option, ids=self.ids[::-1]).json()['match_scope'], scope)
        self.assertEqual(json.loads(apiv1.openapi_path().read_text()), apiv1.openapi_document())

    def test_python_to_cli_first_request_is_fresh_and_checkpoint_closes(self):
        state = self.pause()
        self.done(1)
        self.now += 1
        requests = []
        send = httpx.AsyncClient.send

        async def record(client, request, **kwargs):
            requests.append(request)
            return await send(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, 'send', record):
            result, = self.cli(*self.resume)
            self.assertEqual(self.cli(*self.resume, expected=2), [])
            self.assertEqual(self.error, 'checkpoint_closed')
        request, = requests
        self.assertEqual((request.method, request.url.path), ('GET', '/v1/jobs/progress'))
        self.assertNotIn('if-none-match', request.headers)
        self.assertEqual(dict(request.url.params), dict(ids=','.join(self.ids), matches='true',
                                                         match_limit='1', min_valid_seconds='30'))
        self.assertEqual([row['items'][0]['proxy'] for row in result['jobs']], [FIRST, SECOND])
        self.assertEqual(result['as_of'], self.now)
        self.assertNotIn('match_scope', result)
        final = json.loads(self.path.read_text())
        self.assertEqual(final['requests'], 1)
        self.assertEqual(final['deadline'], state['deadline'])
        self.assertLess(final['budget'], state['budget'])
        self.assertTrue(final['closed'])

    def test_disappeared_result_cannot_complete_group(self):
        self.pause()
        self.done(1)
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (db.endpoint_id(FIRST),))
        self.conn.commit()
        self.assertEqual(self.cli(*self.resume, expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')
        self.assertTrue(json.loads(self.path.read_text())['closed'])

    def test_key_order_options_and_mode_checked_before_network(self):
        state = self.pause()
        saved = self.path.read_bytes()
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            with patch.object(self, 'ids', self.ids[::-1]):
                self.assertEqual(self.cli(*self.resume, expected=2), [])
                self.assertEqual(self.error, 'checkpoint_mismatch')
            for extra, key in (((), 'foreign'), (('--max-requests', '4'), OWNER),
                               (('--sort', 'latency'), OWNER), (('--min-valid-seconds', '20'), OWNER)):
                self.assertEqual(self.cli(*self.resume, *extra, key=key, expected=2), [])
                self.assertEqual(self.error, 'checkpoint_mismatch')
            with patch.object(self, 'ids', [self.job]):
                self.assertEqual(self.cli('--matches', *self.resume[1:], expected=2), [])
                self.assertEqual(self.error, 'invalid_checkpoint')
            self.assertEqual(self.path.read_bytes(), saved)
            self.path.write_text(json.dumps(dict(state, seq=[0, 0])))
            self.assertEqual(self.cli(*self.resume, expected=2), [])
            self.assertEqual(self.error, 'checkpoint_mismatch')

    def test_same_ids_replaced_job_or_older_journal_is_refused(self):
        state = self.pause()
        self.done(1)
        self.conn.execute('UPDATE job SET created_at=created_at+1 WHERE id=?', (self.ids[1],))
        self.conn.commit()
        self.assertEqual(self.cli(*self.resume, expected=2), [])
        self.assertEqual(self.error, 'checkpoint_mismatch')
        self.conn.execute('UPDATE job SET created_at=created_at-1 WHERE id=?', (self.ids[1],))
        self.conn.execute('DELETE FROM job_event WHERE job_id=? AND seq=?', (self.job, state['seq'][0]))
        self.conn.commit()
        self.assertEqual(self.cli(*self.resume, expected=2), [])
        self.assertEqual(self.error, 'cursor_ahead')
        self.assertEqual(json.loads(self.path.read_text())['seq'], state['seq'])

    def test_identical_jobs_in_another_workspace_are_refused(self):
        self.pause()
        self.done(1)
        other = self.home / 'clone'
        other.mkdir()
        path = other / 'proxies.sqlite3'
        with closing(sqlite3.connect(path)) as clone:
            self.conn.backup(clone)
        with patch.object(self.service, 'data', other), patch.object(self.service, 'db_path', path):
            self.assertEqual(self.cli(*self.resume, expected=2), [])
            self.assertEqual(self.error, 'checkpoint_mismatch')
        self.assertEqual(len(self.cli(*self.resume)), 1)

    def test_time_away_counts_against_the_original_deadline(self):
        state = self.pause()
        with (patch.object(watch_jobs, 'time') as clock,
              patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError)):
            clock.time.return_value = state['deadline']
            self.assertEqual(self.cli(*self.resume, expected=3), [])
            self.assertEqual(self.error, 'time_limit')

    def test_revocation_and_older_sample_cannot_deliver(self):
        self.pause()
        self.done(1)
        self.now -= 1
        self.assertEqual(self.cli(*self.resume, expected=2), [])
        self.assertEqual(self.error, 'clock_rollback')
        del self.keys.principals[OWNER]
        self.assertEqual(self.cli(*self.resume, expected=2), [])
        self.assertEqual(self.error, 'access_denied')

    def test_missing_identity_rejected_and_budget_does_not_restart(self):
        self.pause()
        self.done(1)
        page = self.read('&matches=true&match_limit=1').json()
        del page['match_scope']
        with patch.object(api_job_reads, 'progress_matches', return_value=page):
            for _ in range(2):
                self.assertEqual(self.cli(*self.resume, expected=2), [])
                self.assertEqual(self.error, 'invalid_response')
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            self.assertEqual(self.cli(*self.resume, expected=3), [])
            self.assertEqual(self.error, 'request_limit')

    def test_cli_byte_limit_is_spent_even_before_first_valid_reply(self):
        first = (*self.options, '--max-bytes', '1', '--match-checkpoint', str(self.path))
        self.assertEqual(self.cli(*first, expected=3), [])
        self.assertEqual(self.error, 'byte_limit')
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            self.assertEqual(self.cli(*self.resume, '--max-bytes', '1', expected=3), [])
            self.assertEqual(self.error, 'byte_limit')

    def test_one_replacement_for_an_aged_terminal_result_even_across_restart(self):
        # The server's clock trails the client by about a minute. The item
        # meets the 30-second margin only at the server.
        self.complete(FIRST, lifetime=45)
        self.store.finish(self.job)
        self.done(1)
        send = httpx.AsyncClient.send
        requests = []

        async def interrupt(client, request, **kwargs):
            requests.append(request)
            if len(requests) == 2:
                raise asyncio.CancelledError
            return await send(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, 'send', interrupt), self.assertRaises(asyncio.CancelledError):
            self.watch(StringIO(), match_checkpoint=self.path)
        self.assertEqual(len(requests), 2)
        self.assertEqual(self.cli(*self.resume, expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')

    def test_failed_flush_allows_python_resume(self):
        self.done(0)
        self.done(1)
        output = StringIO()
        with patch.object(output, 'flush', side_effect=OSError), self.assertRaisesRegex(
                watch_jobs.WatchError, 'output_failed'):
            self.watch(output, match_checkpoint=self.path)
        self.assertFalse(json.loads(self.path.read_text())['closed'])
        output = StringIO()
        self.assertIsNone(self.watch(output, resume_matches=self.path))
        self.assertEqual(json.loads(output.getvalue())['type'], 'matches.snapshot')
        self.assertTrue(json.loads(self.path.read_text())['closed'])
