"""Restart the typed union iterator against a real offline Workbench service."""
import asyncio
from contextlib import aclosing
import json
import os
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import watch as watch_jobs
from proxy_workbench.proxies.jobs.watch import MatchUnion, WatchError, watch_match_union
from tests.proxies.jobs import test_inspect233 as inspection, test_sdk243 as prior
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class RestartUnion(unittest.TestCase):
    another = prior.WatchUnion.another
    complete = prior.WatchUnion.complete
    done = prior.WatchUnion.done
    record = prior.WatchUnion.record
    inspect = inspection.InspectCLI.inspect

    def setUp(self):
        prior.WatchUnion.setUp(self)
        self.path = self.home / 'typed.wait'

    def stream(self, *, new=False, **options):
        arguments = dict(match_checkpoint=self.path) if new else dict(resume_matches=self.path)
        arguments.update(until_unique=2, api_port=self.port)
        return watch_match_union(self.ids, **{**arguments, **options})

    def first(self, **options):
        async def run():
            async with aclosing(self.stream(**options)) as stream:
                return await anext(stream)
        return asyncio.run(run())

    def state(self):
        raw = self.path.read_text()
        for marker in (*self.ids, OWNER, FIRST, SECOND, 'service.invalid', 'private-note', 'W/', str(self.home)):
            self.assertNotIn(marker, raw)
        return json.loads(raw)

    def test_process_exit_then_fresh_read_suppresses_duplicate_until_change(self):
        # Exit while suspended at yield. No finalizer or in-memory state survives.
        code = """
import asyncio, os, sys
from proxy_workbench.proxies.jobs.watch import watch_match_union
async def start():
    stream = watch_match_union(sys.argv[3:], until_unique=2, api_port=int(sys.argv[1]),
                               match_checkpoint=sys.argv[2], max_requests=4)
    first = await anext(stream)
    os._exit(0 if first.found == 0 and not first.final else 1)
asyncio.run(start())
"""
        child = subprocess.run([sys.executable, '-B', '-c', code, str(self.port), str(self.path), *self.ids],
                               capture_output=True, timeout=15)
        self.assertEqual((child.returncode, child.stdout, child.stderr), (0, b'', b''))
        saved = self.state()
        report = self.inspect(now=saved['updated'])
        self.assertEqual((report['mode'], report['job_count'], report['remaining_requests']),
                         ('watch-match-union', 2, 3))
        self.assertNotIn('found', report)
        send = httpx.AsyncClient.send

        async def advance(client, request, **kwargs):
            response = await send(client, request, **kwargs)
            if 'if-none-match' not in request.headers:
                self.complete(FIRST)
            return response

        with patch.object(httpx.AsyncClient, 'send', advance), self.record() as calls:
            next_result = self.first(max_requests=4)
        self.assertEqual((next_result.found, next_result.final), (1, False))
        (fresh, first), (conditional, second) = calls
        self.assertNotIn('if-none-match', fresh.headers)
        self.assertNotIn('wait_s', fresh.url.params)
        self.assertEqual(conditional.headers['if-none-match'], first.headers['etag'])
        self.complete(SECOND)
        with self.record() as calls:
            final = self.first(max_requests=4)
        (fresh, last), = calls
        self.assertNotIn('if-none-match', fresh.headers)
        self.assertIsInstance(final, MatchUnion)
        self.assertTrue(final.ready and final.final)
        self.assertEqual([item.proxy for item in final.items], [FIRST, SECOND])
        end = self.state()
        self.assertEqual((end['deadline'], end['requests'], end['closed']), (saved['deadline'], 0, True))
        self.assertEqual(end['budget'], saved['budget'] - sum(r.num_bytes_downloaded for r in (first, second, last)))
        with self.assertRaisesRegex(WatchError, '^checkpoint_closed$'):
            self.first(max_requests=4)

    def test_connection_lost_then_cancel_backoff_and_resume_to_same_count_final(self):
        def disconnect(connection, seconds):
            connection.shutdown(socket.SHUT_RDWR)
            return True

        async def interrupt():
            stream = self.stream(new=True, max_requests=3, retries=1)
            self.assertEqual((await anext(stream)).found, 0)
            with patch.object(self.server, 'wait_cancelled', disconnect):
                task = asyncio.create_task(anext(stream))
                async with asyncio.timeout(3):
                    while not self.state()['retry_at']:
                        await asyncio.sleep(.01)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

        asyncio.run(interrupt())
        state = self.state()
        self.assertEqual((state['requests'], state['retries'], state['closed']), (1, 0, False))
        self.store.finish(self.job)
        self.store.start(self.ids[1])
        self.store.finish(self.ids[1])
        with self.record() as calls:
            final = self.first(max_requests=3, retries=1)
        self.assertGreaterEqual(time.time(), state['retry_at'])
        (fresh, _), = calls
        self.assertNotIn('if-none-match', fresh.headers)
        self.assertTrue(final.final and final.all_terminal)
        self.assertEqual((final.found, final.missing, final.ready, final.items), (0, 2, False, ()))
        self.assertTrue(self.state()['closed'])

    def test_cancel_active_read_then_progress_while_client_is_gone(self):
        async def interrupt():
            stream = self.stream(new=True, max_requests=3)
            self.assertFalse((await anext(stream)).final)
            loop, waiting = asyncio.get_running_loop(), asyncio.Event()
            wait = self.server.wait_cancelled

            def observe(connection, seconds):
                loop.call_soon_threadsafe(waiting.set)
                return wait(connection, seconds)

            with patch.object(self.server, 'wait_cancelled', observe):
                task = asyncio.create_task(anext(stream))
                await asyncio.wait_for(waiting.wait(), 2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

        asyncio.run(interrupt())
        self.assertEqual(self.state()['requests'], 1)
        self.complete(FIRST)
        update = self.first(max_requests=3)
        self.assertEqual((update.found, update.final), (1, False))
        with self.record() as calls, self.assertRaisesRegex(WatchError, '^request_limit$'):
            self.first(max_requests=3)
        self.assertEqual(calls, [])

    def test_wrong_owner_order_options_or_tampering_rejected_before_io(self):
        self.first(new=True)
        state = self.state()
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for options in (dict(api_port=1), dict(sort='latency'), dict(max_bytes=50), dict(retries=4),
                            dict(wait_s=.5), dict(max_seconds=100), dict(max_requests=5), dict(until_unique=1),
                            dict(min_per_job=1), dict(match_limit=3), dict(min_valid_seconds=5), dict(max_latency_ms=5)):
                with self.subTest(options=options), self.assertRaisesRegex(WatchError, '^checkpoint_mismatch$'):
                    self.first(**options)
            with patch.dict(os.environ, PROXY_WORKBENCH_KEY='foreign'), self.assertRaisesRegex(
                    WatchError, '^checkpoint_mismatch$'):
                self.first()
            with patch.object(self, 'ids', self.ids[::-1]), self.assertRaisesRegex(WatchError, '^checkpoint_mismatch$'):
                self.first()
            self.assertEqual(self.state(), state)
            self.path.write_text(json.dumps(dict(state, found=1)))
            with self.assertRaisesRegex(WatchError, '^checkpoint_mismatch$'):
                self.first()

    def test_binding_and_journal_checked_before_final_delivery(self):
        self.first(new=True)
        saved = self.state()
        self.complete(FIRST)
        self.complete(SECOND)
        self.conn.execute('UPDATE job SET created_at=created_at+1 WHERE id=?', (self.ids[1],))
        self.conn.commit()
        with self.assertRaisesRegex(WatchError, '^checkpoint_mismatch$'):
            self.first()
        self.conn.execute('UPDATE job SET created_at=created_at-1 WHERE id=?', (self.ids[1],))
        self.conn.execute('DELETE FROM job_event WHERE job_id=? AND seq>=?', (self.job, saved['seq'][0]))
        self.conn.commit()
        with self.assertRaisesRegex(WatchError, '^cursor_ahead$'):
            self.first()
        self.assertEqual(self.state()['seq'], saved['seq'])
        self.assertFalse(self.state()['closed'])

    def test_rollback_revocation_and_lost_membership_cannot_reuse_old_answers(self):
        self.complete(FIRST)
        self.assertEqual(self.first(new=True).found, 1)
        self.now -= 1
        with self.assertRaisesRegex(WatchError, '^clock_rollback$'):
            self.first()
        self.now += 2
        owner = self.keys.principals.pop(OWNER)
        with self.assertRaisesRegex(WatchError, '^access_denied$'):
            self.first()
        self.keys.principals[OWNER] = owner
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (db.endpoint_id(FIRST),))
        self.conn.commit()
        self.store.finish(self.job)
        self.done(1)
        final = self.first()
        self.assertTrue(final.final and not final.ready)
        self.assertEqual((final.found, final.items), (1, ()))

    def test_deadline_and_byte_exhaustion_survive_restart(self):
        self.first(new=True, max_seconds=2.5)
        deadline = self.state()['deadline']
        with patch.object(watch_jobs, 'time') as clock, self.record() as calls:
            clock.time.return_value = deadline
            with self.assertRaisesRegex(WatchError, '^time_limit$'):
                self.first(max_seconds=2.5)
        self.assertEqual(calls, [])
        self.path = self.home / 'bytes.wait'
        with self.record() as calls:
            for new in (True, False):
                with self.assertRaisesRegex(WatchError, '^byte_limit$'):
                    self.first(new=new, max_bytes=1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.state()['budget'], 0)

    def test_file_lock_unsafe_arguments_and_retry_exhaustion(self):
        async def locked():
            async with aclosing(self.stream(new=True)) as stream:
                await anext(stream)
                with self.assertRaisesRegex(WatchError, '^resume_unavailable$'):
                    await anext(self.stream())

        asyncio.run(locked())
        with self.record() as calls:
            for options in (dict(retries=True), dict(max_bytes=0), dict(max_bytes=64*1024**2+1), dict(retries=11)):
                with self.assertRaisesRegex(WatchError, '^invalid_limit$'):
                    self.first(**options)
            with self.assertRaisesRegex(WatchError, '^invalid_arguments$'):
                self.first(match_checkpoint=self.path)
            with self.assertRaisesRegex(WatchError, '^checkpoint_exists$'):
                self.first(new=True)
            self.path = self.home / 'absent'
            with self.assertRaisesRegex(WatchError, '^checkpoint_missing$'):
                self.first()
        self.assertEqual(calls, [])
        with patch.object(httpx.AsyncClient, 'send', side_effect=httpx.ReadError('offline')):
            with self.assertRaisesRegex(WatchError, '^retry_limit$'):
                self.first(new=True, retries=0)
        self.assertTrue(self.state()['closed'])
