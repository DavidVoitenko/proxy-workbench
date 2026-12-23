"""Acknowledged Python deliveries against the offline loopback API."""
import asyncio
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs.watch import WatchError, consume_match_union
from tests.proxies.jobs import test_sdk247 as prior
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class AcknowledgedUnion(unittest.TestCase):
    setUp = prior.RestartUnion.setUp
    another = prior.RestartUnion.another
    complete = prior.RestartUnion.complete
    done = prior.RestartUnion.done
    record = prior.RestartUnion.record
    state = prior.RestartUnion.state
    inspect = prior.RestartUnion.inspect
    stream = prior.RestartUnion.stream
    first = prior.RestartUnion.first

    def consume(self, handler, *, new=False, **options):
        arguments = dict(match_checkpoint=self.path) if new else dict(resume_matches=self.path)
        arguments.update(until_unique=2, api_port=self.port, max_requests=5)
        return consume_match_union(self.ids, handler, **{**arguments, **options})

    def test_process_exit_then_replay_before_new_final_in_one_authorized_read(self):
        code = """
import asyncio, os, sys
from proxy_workbench.proxies.jobs.watch import consume_match_union
async def stopped(update):
    os._exit(0 if update.found == 0 and not update.final else 1)
asyncio.run(consume_match_union(sys.argv[3:], stopped, until_unique=2, api_port=int(sys.argv[1]),
                               match_checkpoint=sys.argv[2], max_requests=5))
"""
        child = subprocess.run([sys.executable, '-B', '-c', code, str(self.port), str(self.path), *self.ids],
                               capture_output=True, timeout=15)
        self.assertEqual((child.returncode, child.stdout, child.stderr), (0, b'', b''))
        saved = self.state()
        self.assertIsNone(saved['found'])
        self.assertEqual(saved['pending'], [0, self.now])
        report = self.inspect(now=saved['updated'])
        self.assertEqual((report['mode'], report['pending'], report['remaining_requests']),
                         ('consume-match-union', True, 4))
        self.assertNotIn('found', report)
        self.now += 1
        self.complete(FIRST)
        self.complete(SECOND)
        calls = []

        async def receive(result):
            state = self.state()
            calls.append((result.found, result.as_of, state['found'], state['pending']))
            self.assertFalse(state['closed'])
            if result.final:
                self.assertEqual([item.proxy for item in result.items], [FIRST, SECOND])
            else:
                self.assertIsNone(result.etag)
            return True

        with self.record() as reads:
            asyncio.run(self.consume(receive))
        (request, _), = reads
        self.assertNotIn('if-none-match', request.headers)
        self.assertEqual(calls, [(0, self.now - 1, None, saved['pending']), (2, self.now, 0, 'final')])
        end = self.state()
        self.assertEqual((end['pending'], end['closed'], end['requests'], end['deadline']),
                         (None, True, 3, saved['deadline']))
        self.assertFalse(self.inspect(now=end['updated'])['pending'])
        with self.assertRaisesRegex(WatchError, '^checkpoint_closed$'):
            asyncio.run(self.consume(receive))

    def test_ack_only_on_true_and_replay_after_failure_even_if_count_falls_back(self):
        seen = []

        async def refuse(result):
            seen.append(result.found)
            if result.found == 0:
                self.complete(FIRST)
                return True
            return 1  # truthy but not True

        with self.assertRaisesRegex(WatchError, '^ack_required$'):
            asyncio.run(self.consume(refuse, new=True))
        self.assertEqual(seen, [0, 1])
        self.assertEqual(self.state()['found'], 0)
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (db.endpoint_id(FIRST),))
        self.conn.commit()

        async def restart(result):
            seen.append(result.found)
            if result.found == 0:
                raise OSError('sink offline')
            return True

        with self.assertRaisesRegex(OSError, '^sink offline$'):
            asyncio.run(self.consume(restart))
        self.assertEqual(seen, [0, 1, 1, 0])
        self.assertEqual((self.state()['found'], self.state()['pending']), (1, [0, self.now]))
        self.store.finish(self.job)
        self.store.start(self.ids[1])
        self.store.finish(self.ids[1])

        async def finish(result):
            seen.append((result.found, result.final, result.ready))
            return True

        asyncio.run(self.consume(finish))
        self.assertEqual(seen[-2:], [(0, False, False), (0, True, False)])
        self.assertTrue(self.state()['closed'])

    def test_cancelled_final_rechecks_access_and_never_reuses_old_addresses(self):
        self.complete(FIRST)
        self.complete(SECOND)
        seen = []

        async def interrupt():
            entered = asyncio.Event()

            async def block(result):
                seen.append(result.ready)
                entered.set()
                await asyncio.Future()

            task = asyncio.create_task(self.consume(block, new=True))
            await asyncio.wait_for(entered.wait(), 3)
            try:
                with self.assertRaisesRegex(WatchError, '^resume_unavailable$'):
                    await self.consume(block)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

        asyncio.run(interrupt())
        self.assertEqual(self.state()['pending'], 'final')
        self.assertFalse(self.state()['closed'])

        async def later(result):
            seen.append(result.ready)
            self.assertEqual((result.found, result.items), (1, ()))
            return False

        owner = self.keys.principals.pop(OWNER)
        with self.assertRaisesRegex(WatchError, '^access_denied$'):
            asyncio.run(self.consume(later))
        self.keys.principals[OWNER] = owner
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (db.endpoint_id(FIRST),))
        self.conn.commit()
        with self.assertRaisesRegex(WatchError, '^ack_required$'):
            asyncio.run(self.consume(later))
        self.assertEqual(seen, [True, False])
        self.assertEqual(self.state()['pending'], [1, self.now])

    def test_failed_ack_write_repeats_current_selection(self):
        self.complete(FIRST)
        self.complete(SECOND)
        seen = []
        replace = os.replace

        def fail_commit(source, target):
            if seen and target == self.path:
                raise OSError('cannot publish')
            return replace(source, target)

        async def handle(result):
            seen.append(result.ready)
            return True

        with patch.object(os, 'replace', fail_commit), self.assertRaisesRegex(WatchError, '^resume_unavailable$'):
            asyncio.run(self.consume(handle, new=True))
        self.assertFalse(self.state()['closed'])
        asyncio.run(self.consume(handle))
        self.assertEqual(seen, [True, True])
        self.assertTrue(self.state()['closed'])

    def test_disconnect_after_ack_skips_unchanged_count_on_resume(self):
        seen = []
        send = httpx.AsyncClient.send

        async def receive(result):
            seen.append(result.found)
            return True

        async def disconnect(client, request, **kwargs):
            if 'if-none-match' in request.headers:
                raise httpx.ReadError('offline')
            return await send(client, request, **kwargs)

        async def interrupt():
            with patch.object(httpx.AsyncClient, 'send', disconnect):
                task = asyncio.create_task(self.consume(receive, new=True))
                async with asyncio.timeout(3):
                    while not self.path.exists() or not self.state()['retry_at']:
                        await asyncio.sleep(.01)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

        asyncio.run(interrupt())
        saved = self.state()
        self.assertEqual((saved['found'], saved['pending'], saved['requests']), (0, None, 3))

        async def advance(client, request, **kwargs):
            response = await send(client, request, **kwargs)
            if 'if-none-match' not in request.headers:
                self.complete(FIRST)
                self.complete(SECOND)
            return response

        with patch.object(httpx.AsyncClient, 'send', advance):
            asyncio.run(self.consume(receive))
        self.assertEqual(seen, [0, 2])
        self.assertEqual(self.state()['requests'], 1)

    def test_pending_requires_fresh_read_with_original_budget_and_signed_mode(self):
        async def refuse(result):
            return False

        with self.assertRaisesRegex(WatchError, '^ack_required$'):
            asyncio.run(self.consume(refuse, new=True, max_requests=1))
        saved = self.state()
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for error, options in (('invalid_arguments', dict(resume_matches=None)),
                                   ('request_limit', dict(max_requests=1)), ('checkpoint_mismatch', {})):
                with self.assertRaisesRegex(WatchError, f'^{error}$'):
                    asyncio.run(self.consume(refuse, **options))
            with self.assertRaisesRegex(WatchError, '^invalid_checkpoint$'):
                self.first(max_requests=1)
            self.path.write_text(json.dumps(dict(saved, pending=None)))
            with self.assertRaisesRegex(WatchError, '^checkpoint_mismatch$'):
                asyncio.run(self.consume(refuse, max_requests=1))
            self.path.write_text(json.dumps(dict(saved, pending=[True, self.now])))
            self.inspect(error='invalid_checkpoint')
