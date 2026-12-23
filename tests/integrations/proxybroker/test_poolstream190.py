"""First checked result before a legacy producer has completed its own queue."""
import asyncio
from dataclasses import replace
import time
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.proxybroker import queue as broker
from tests.integrations.proxybroker import test_broker178 as files

APP = files.APP.with_name('stream_app.py')


class Stream(unittest.TestCase):
    setUp = files.Migration.setUp
    launch = files.Migration.launch
    scope = files.Migration.scope

    def test_normal_cli_script_from_a_checked_file(self):
        actual = self.launch('--file', self.file, '--confirm-owner', APP)
        self.assertEqual(actual.splitlines(), ['http ready', 'https ready', 'both complete'])

    def test_first_result_does_not_wait_for_an_unrelated_scheme_or_tail(self):
        async def run(module, kwargs):
            queue = asyncio.Queue(1)
            source = module.Broker(queue, **kwargs)
            events = []
            allow_tail = asyncio.Event()
            blocked = asyncio.Event()
            put = broker._put_fresh
            calls = 0

            async def delay(q, row):
                nonlocal calls
                calls += 1
                if calls == 2:
                    blocked.set()
                    await allow_tail.wait()
                return await put(q, row)

            before = set(asyncio.all_tasks())
            with patch.object(broker, '_put_fresh', delay):
                async with module.ProxyPool(queue) as pool:
                    async with asyncio.TaskGroup() as group:
                        https = group.create_task(pool.get('HTTPS'))
                        writer = group.create_task(source.find(types=['HTTP', 'HTTPS']))
                        await blocked.wait()
                        first = await pool.get('http')
                        events.append(first.host)
                        self.assertFalse(https.done())
                        self.assertFalse(writer.done())
                        self.assertFalse(source.unique_proxies)
                        next_http = group.create_task(pool.get('http'))
                        await asyncio.sleep(0)
                        self.assertFalse(next_http.done())
                        with self.assertRaisesRegex(broker.BrokerError, 'invalid_proxy'):
                            pool.put(replace(first))
                        pool.put(first)
                        self.assertIs(await next_http, first)
                        self.assertFalse(writer.done())
                        allow_tail.set()
                        events.append((await https).host)
                    await queue.join()
                    events.append((await pool.get('HTTP')).host)
                    with self.assertRaises(module.NoProxyError):
                        await pool.get('HTTP')
                    self.assertTrue(source.unique_proxies)
                self.assertEqual(events, ['one.invalid', 'two.invalid', 'four.invalid'])
                self.assertEqual(before, set(asyncio.all_tasks()))
                with self.assertRaisesRegex(broker.BrokerError, 'scope_closed'):
                    await pool.get('http')
                with self.assertRaisesRegex(broker.BrokerError, 'scope_closed'):
                    pool.put(first)

        async def both():
            await run(broker, {'file': self.file})
            with self.scope() as local:
                await run(local, {})
        asyncio.run(asyncio.wait_for(both(), 5))

    def test_still_await_late_producer_errors_after_early_handoff(self):
        async def run():
            queue = asyncio.Queue(1)
            source = broker.Broker(queue, file=self.file)
            release = asyncio.Event()
            put = broker._put_fresh

            async def reject(q, row):
                if row.host == 'one.invalid':
                    return await put(q, row)
                await release.wait()
                raise broker.BrokerError('scope_unavailable')

            with patch.object(broker, '_put_fresh', reject):
                async with broker.ProxyPool(queue) as pool:
                    writer = asyncio.create_task(source.grab())
                    first = await pool.get('http')
                    self.assertEqual(first.host, 'one.invalid')
                    release.set()
                    with self.assertRaisesRegex(broker.BrokerError, 'scope_unavailable'):
                        await writer
                    await queue.join()
                    self.assertFalse(source.unique_proxies)
            self.assertTrue(queue.empty())
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_cancel_one_waiter_close_a_second_and_read_freshness_at_handoff(self):
        async def run():
            source = broker.Broker(file=self.file)
            await source.grab()
            item = source.queue.get_nowait()
            queue = asyncio.Queue(1)
            async with broker.ProxyPool(queue) as pool:
                cancelled = asyncio.create_task(pool.get('HTTP'))
                waiting = asyncio.create_task(pool.get('HTTPS'))
                await asyncio.sleep(0)
                cancelled.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await cancelled
                with self.assertRaisesRegex(broker.BrokerError, 'queue_busy'):
                    async with pool:
                        self.fail('nested reader')
                await queue.put(replace(item, valid_until=time.time() - 1))
                await queue.put(item)
                self.assertIs(await pool.get('HTTP'), item)
                self.assertFalse(waiting.done())
            with self.assertRaisesRegex(broker.BrokerError, 'scope_closed'):
                await waiting
            self.assertTrue(queue.empty())
            await queue.join()
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_early_exit_with_buffered_sentinel_never_steals_the_next_selection(self):
        async def run():
            queue = asyncio.Queue()
            source = broker.Broker(queue, file=self.file)
            await source.grab()
            queue.put_nowait('next')
            async with broker.ProxyPool(queue):
                pass
            self.assertEqual(queue.get_nowait(), 'next')
            queue.task_done()
            await queue.join()
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_bound_applies_to_the_whole_selection_and_bad_queues_are_rejected(self):
        async def run():
            source = broker.Broker(file=self.file)
            await source.grab()
            row = source.queue.get_nowait()
            for items in (['injected', row], [row] * (broker.personal.MAX_ROWS + 1)):
                queue = asyncio.Queue(1)
                with self.assertRaisesRegex(broker.BrokerError, 'invalid_results'):
                    async with broker.ProxyPool(queue) as pool:
                        for index, value in enumerate(items):
                            await queue.put(value)
                            if type(value) is broker.Proxy and index < len(items) - 1:
                                self.assertIs(await pool.get('HTTP'), value)
                        await queue.put(None)
                        await queue.join()
                self.assertTrue(queue.empty())
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_cancellation_of_parent_leaves_no_reader_or_bounded_writer(self):
        async def run():
            before = set(asyncio.all_tasks())
            queue = asyncio.Queue(1)
            started = asyncio.Event()
            source = broker.Broker(queue, file=self.file)
            put = broker._put_fresh
            paused = asyncio.Event()

            async def block(q, row):
                if row.host != 'one.invalid':
                    await paused.wait()
                return await put(q, row)

            async def operation():
                async with broker.ProxyPool(queue) as pool:
                    async with asyncio.TaskGroup() as group:
                        group.create_task(source.grab())
                        await pool.get('HTTP')
                        started.set()
                        await pool.get('HTTPS')

            with patch.object(broker, '_put_fresh', block):
                parent = asyncio.create_task(operation())
                await started.wait()
                parent.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await parent
            await queue.join()
            self.assertTrue(queue.empty())
            self.assertEqual(set(asyncio.all_tasks()), before)
            self.assertFalse(source.unique_proxies)
        asyncio.run(asyncio.wait_for(run(), 5))
