"""One synthetic in-memory account and an existing loopback listener."""
import asyncio
import select
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.proxies.own import test_personal_gateway_limits as private


class ScopedServe(unittest.IsolatedAsyncioTestCase):
    add = private.ListenerLimits.add
    check = private.ListenerLimits.check
    connect = private.ListenerLimits.connect

    def setUp(self):
        private.ListenerLimits.setUp(self)
        self.connect()
        self.app = SimpleNamespace(personal=self.desk)
        self.port = self.listener.port
        self.queue = asyncio.Queue(maxsize=1)

    def tearDown(self):
        self.resolve.assert_not_awaited()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.assertNotIn('proxybroker', sys.modules)

    def scope(self, **overrides):
        args = dict(app=self.app, port=self.port, confirm_owner=True)
        return proxybroker.local_proxybroker(**(args | overrides))

    async def marker(self):
        self.assertIsNone(self.queue.get_nowait())
        self.queue.task_done()
        self.assertTrue(self.queue.empty())
        await asyncio.wait_for(self.queue.join(), 1)

    async def test_old_import_stop_cancel_and_reuse(self):
        with self.scope():
            from proxybroker import Broker, BrokerError, PersonalLease
            broker = Broker(self.queue, loop=asyncio.get_running_loop())
            for cancel in (False, True):
                task = asyncio.create_task(broker.serve('127.0.0.1', self.port, seconds=10))
                lease = await asyncio.wait_for(self.queue.get(), 3)
                self.queue.task_done()
                self.assertIsInstance(lease, PersonalLease)
                self.assertEqual(str(lease), f'http://127.0.0.1:{self.port}')
                for method in (broker.find, broker.serve):
                    with self.assertRaisesRegex(BrokerError, '^queue_busy$'):
                        await method()
                if cancel:
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await asyncio.wait_for(task, 2)
                    self.assertEqual(await lease.wait_closed(), 'cancelled')
                else:
                    broker.stop()
                    self.assertEqual(await asyncio.wait_for(task, 2), 'stopped')
                await self.marker()
                self.assertFalse(lease.active)
                self.assertTrue(self.listener.server.is_serving())

    async def test_close_aborts_stream_and_rejects_cached_calls(self):
        with self.scope() as module:
            from proxybroker import Broker
            serve = Broker(self.queue).serve
            task = asyncio.create_task(serve(port=self.port))
            lease = await asyncio.wait_for(self.queue.get(), 3)
            self.queue.task_done()
            async with lease.connection() as (_, writer):
                self.assertEqual(writer.get_extra_info('peername'), ('127.0.0.1', self.port))
                lease.close()
                self.assertTrue(writer.is_closing())
            self.assertEqual(await asyncio.wait_for(task, 2), 'stopped')
            await self.marker()
            task = asyncio.create_task(serve())
            lease = await asyncio.wait_for(self.queue.get(), 3)
            self.queue.task_done()
        self.assertFalse(lease.active)
        self.assertEqual(await asyncio.wait_for(task, 2), 'stopped')
        await self.marker()
        with self.assertRaisesRegex(proxybroker.BrokerError, '^stopped$'):
            str(lease)
        with self.scope():
            with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
                await serve()
            await self.marker()
        # Even reinstalling the cached module cannot reactivate it.
        with patch.dict(sys.modules, {'proxybroker': module}):
            with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
                await Broker(self.queue).serve()
            await self.marker()
        self.assertTrue(self.listener.server.is_serving())

    async def test_exit_with_full_queue_withdraws_lease(self):
        with self.scope() as module:
            task = asyncio.create_task(module.Broker(self.queue).serve())
            async with asyncio.timeout(3):
                while not self.queue.full():
                    await asyncio.sleep(.005)
        self.assertEqual(await asyncio.wait_for(task, 2), 'stopped')
        await self.marker()
        self.assertTrue(self.listener.server.is_serving())

    async def test_no_other_mode_or_address(self):
        for args, code in [
            (dict(confirm_owner=1), 'owner_confirmation_required'),
            (dict(app=None), 'invalid_source'), (dict(file='private'), 'invalid_source'),
            (dict(source=object()), 'invalid_source'), (dict(data=[]), 'unsupported_mode'),
            (dict(sort='speed'), 'unsupported_mode'), (dict(max_latency_ms=1), 'unsupported_mode'),
            (dict(port=True), 'invalid_listener'), (dict(port=None), 'invalid_listener'),
            (dict(port=self.upstream.getsockname()[1]), 'gateway_unavailable'),
            (dict(app=object()), 'gateway_unavailable'),
        ]:
            with self.assertRaisesRegex(proxybroker.BrokerError, f'^{code}$'), self.scope(**args):
                self.fail('unexpected import')
        with self.scope() as module:
            broker = module.Broker(self.queue)
            for call, code in [
                (broker.find(), 'unsupported_mode'), (broker.grab(), 'unsupported_mode'),
                (broker.serve(host='0.0.0.0'), 'invalid_listener'),
                (broker.serve(port=str(self.port)), 'invalid_listener'),
                (broker.serve(port=self.upstream.getsockname()[1]), 'invalid_listener'),
                (broker.serve(seconds=True), 'invalid_lifetime'),
                (broker.serve(providers=['private']), 'unsupported_mode'),
                (module.Broker(self.queue, loop=object()).serve(), 'wrong_loop'),
            ]:
                with self.assertRaisesRegex(module.BrokerError, f'^{code}$'):
                    await call
                await self.marker()

    async def test_replacement_on_exact_same_port_before_serve_is_refused(self):
        def replace():
            # The owner creates its own event loop when starting a listener.
            self.desk.handle('disconnect', {})
            with self.desk.lock:
                self.desk._open_listener(list(self.desk._items()), dict(confirm=True), port=self.port)

        with self.scope() as module:
            await asyncio.to_thread(replace)
            self.assertIsNot(self.listener, self.desk.listener)
            self.assertEqual(self.desk.listener.port, self.port)
            with self.assertRaisesRegex(module.BrokerError, '^gateway_changed$'):
                await module.Broker(self.queue).serve(port=self.port)
            await self.marker()
            self.assertTrue(self.desk.listener.server.is_serving())

    async def test_vault_rechecked_at_admission_and_before_publication(self):
        with self.scope() as module:
            self.desk._session.lock()
            with self.assertRaisesRegex(module.BrokerError, '^gateway_unavailable$'):
                await module.Broker(self.queue).serve()
            await self.marker()
        with self.assertRaisesRegex(proxybroker.BrokerError, '^gateway_unavailable$'), self.scope():
            self.fail('locked vault')

    async def test_close_while_initial_probe_is_pending(self):
        started = asyncio.Event()
        resume = asyncio.Event()
        refresh = proxybroker.PersonalLease._refresh

        async def hold(lease):
            started.set()
            await resume.wait()
            await refresh(lease)

        with patch.object(proxybroker.PersonalLease, '_refresh', hold):
            with self.scope() as module:
                task = asyncio.create_task(module.Broker(self.queue).serve())
                await asyncio.wait_for(started.wait(), 2)
            resume.set()
            self.assertEqual(await asyncio.wait_for(task, 2), 'stopped')
            await self.marker()

    async def test_expiry_and_direct_reuse_of_owner_listener(self):
        with self.scope() as module:
            task = asyncio.create_task(module.Broker(self.queue).serve(seconds=1))
            lease = await asyncio.wait_for(self.queue.get(), 3)
            self.queue.task_done()
            self.assertEqual(await asyncio.wait_for(task, 3), 'expired')
            self.assertFalse(lease.active)
            await self.marker()
        broker = proxybroker.Broker(self.queue, app=self.app)
        task = asyncio.create_task(broker.serve(port=self.port))
        lease = await asyncio.wait_for(self.queue.get(), 3)
        self.queue.task_done()
        self.assertTrue(lease.active)
        broker.stop()
        self.assertEqual(await asyncio.wait_for(task, 2), 'stopped')
        await self.marker()
