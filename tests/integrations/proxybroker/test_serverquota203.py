"""Private queue migration on stock asyncio, using synthetic measurements only."""
import asyncio
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


ROOT = Path(__file__).resolve().parents[3]


class CollectionQueues(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE')))
        self.conn = self.enterContext(proxytool.Workbench(self.home)).conn
        self.group = db.create_collection(self.conn, 'Local', collection_id='col-owner')
        store_profile(self.conn, 'owned@2', dict(targets=[dict(url='https://service.invalid/')]), revision=2)
        self.source = proxybroker.PrivateCollection(self.home, self.group, 1, 'owned', 2)
        self.kw = dict(source=self.source, confirm_owner=True)
        self.now = int(time.time())
        self.add(0, 150)

    def add(self, start, end):
        self.conn.execute('BEGIN')
        for n in range(start, end):
            uri = f'http://192.0.2.1:{10000+n}'
            endpoint = add_candidate(self.conn, uri, collection_id=self.group, origin='manual')
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (uri, 'DE'))
            row = dict(endpoint_id=endpoint, check_passed=True, min_target_reliability=1, latency_ms=20,
                       checked_at=self.now - 5, valid_until=self.now + 400)
            store_result(self.conn, ('owned', uri, row), profile_revision=2, collection_id=self.group)
        self.conn.commit()

    def test_large_legacy_script_and_bounded_admission_before_first_result(self):
        self.add(150, 4100)
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', 'run',
               '--data', self.home, '--collection', self.group, '--collection-revision', '1',
               '--profile', 'owned', '--profile-revision', '2', '--confirm-owner',
               ROOT / 'examples' / 'proxybroker' / 'queue_app.py']
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=20, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(result.stdout.splitlines(), [f'192.0.2.1 {p} DE' for p in range(10000, 10010)])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

        async def run():
            with patch.object(quick_find, '_cached_candidates', wraps=quick_find._cached_candidates) as read:
                with proxybroker.local_proxybroker(**self.kw) as module:
                    read.assert_not_called()
                    for broker in (module.Broker(asyncio.Queue(1)),
                                   proxybroker.Broker(asyncio.Queue(1), **self.kw)):
                        read.reset_mock()
                        task = asyncio.create_task(broker.grab(['DE'], 1000))
                        q = broker.queue
                        self.assertEqual((await q.get()).port, 10000)
                        q.task_done()
                        while not q.full():
                            await asyncio.sleep(0)
                        with self.assertRaisesRegex(proxybroker.BrokerError, 'queue_busy'):
                            await broker.find()
                        broker.stop()
                        await task
                        self.assertEqual([call.args[4] for call in read.call_args_list], [64, 64])
                        self.assertIsNone(q.get_nowait())
                        q.task_done()
                        await q.join()
                        self.assertTrue(q.empty())
            # Paging still uses the separate globally ranked snapshot at this scale.
            broker = proxybroker.Broker(**self.kw)
            self.assertTrue(await broker.find(page_size=1))
            self.assertEqual((await broker.queue.get()).port, 10000)
            self.assertIsNone(await broker.queue.get())
        asyncio.run(asyncio.wait_for(run(), 15))

    def test_workers_share_rows_recheck_next_range_and_do_not_expand_launch(self):
        async def run():
            with proxybroker.local_proxybroker(**self.kw) as module:
                self.add(150, 151)
                q = asyncio.Queue(2)
                broker = module.Broker(q, consumers=2)
                seen = []

                async def consume():
                    count = 0
                    while True:
                        row = await q.get()
                        q.task_done()
                        if row is None:
                            return count
                        count += 1
                        if not seen:
                            self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?",
                                              (db.endpoint_id('http://192.0.2.1:10100'),))
                        seen.append(row.port)
                        await asyncio.sleep(0)

                _, one, two = await asyncio.gather(broker.find(['HTTP'], None, ['DE']), consume(), consume())
                self.assertGreater(min(one, two), 0)
                self.assertEqual(sorted(seen), [p for p in range(10000, 10150) if p != 10100])
                await q.join()
                self.assertTrue(q.empty())
                with redirect_stdout(StringIO()) as out:
                    broker.show_stats()
                self.assertEqual(json.loads(out.getvalue()), {'selected': 149})
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_cancel_stop_validation_and_reuse_with_no_waiting_readers(self):
        async def run():
            with proxybroker.local_proxybroker(**self.kw) as module:
                for factory, options in ((module.Broker, {}), (proxybroker.Broker, self.kw)):
                    with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_consumers'):
                        factory(asyncio.Queue(1), consumers=2, **options)
                    q = asyncio.Queue(2)
                    broker = factory(q, consumers=2, **options)
                    for mode in ('cancel', 'stop', 'invalid', 'empty'):
                        if mode in ('stop', 'cancel'):
                            task = asyncio.create_task(broker.find())
                            while not q.full():
                                await asyncio.sleep(0)
                            if mode == 'cancel':
                                task.cancel()
                                with self.assertRaises(asyncio.CancelledError):
                                    await task
                            else:
                                broker.stop()
                                await task
                        elif mode == 'invalid':
                            with self.assertRaisesRegex(proxybroker.BrokerError, 'unsupported_mode'):
                                await broker.find(post=True)
                        else:
                            await broker.grab(['NL'], 1)
                        for _ in range(2):
                            self.assertIsNone(q.get_nowait())
                            q.task_done()
                        await q.join()
                        self.assertTrue(q.empty())
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_stop_after_one_marker_was_consumed_and_next_call_loses_scope(self):
        async def run():
            q = asyncio.Queue(2)
            broker = proxybroker.Broker(q, consumers=2, **self.kw)
            producer = asyncio.create_task(broker.grab(['DE'], 1))
            while not q.full():
                await asyncio.sleep(0)
            self.assertEqual(q.get_nowait().port, 10000)
            self.assertIsNone(q.get_nowait())
            q.task_done()
            q.task_done()
            broker.stop()
            await producer
            self.assertIsNone(q.get_nowait())
            q.task_done()
            self.assertTrue(q.empty())
            await q.join()

            producer = asyncio.create_task(broker.find())
            self.assertEqual((await q.get()).port, 10000)
            q.task_done()
            self.conn.execute('UPDATE collections SET revision=2 WHERE id=?', (self.group,))
            while (row := await q.get()) is not None:
                self.assertLess(row.port, 10064)
                q.task_done()
            q.task_done()
            self.assertIsNone(await q.get())
            q.task_done()
            with self.assertRaisesRegex(proxybroker.BrokerError, 'collection_revision_changed'):
                await producer
            await q.join()
            self.assertTrue(q.empty())
        asyncio.run(asyncio.wait_for(run(), 5))
