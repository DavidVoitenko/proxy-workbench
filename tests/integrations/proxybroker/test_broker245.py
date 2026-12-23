"""Local address index for scripts that inspect ProxyBroker 0.3.2 results."""
import ast
import asyncio
import hashlib
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker_match185 as collection
from tests.project import test_brokercli210 as commands
from tests.integrations.proxybroker import test_livebroker215 as examples, test_proxybroker183 as files


def drain(queue):
    rows = []
    while True:
        row = queue.get_nowait()
        queue.task_done()
        if row is None:
            return rows
        rows.append(row)


class SavedAddresses(unittest.TestCase):
    setUp = files.AddressSelection.setUp

    @unittest.skipUnless(examples.EXAMPLES, 'set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to v0.3.2 examples')
    def test_release_first_address_wins_without_changing_queue_or_basic_example(self):
        path = Path(examples.EXAMPLES) / 'proxybroker-0.3.2/proxybroker/api.py'
        if not path.is_file():
            self.skipTest('no local 0.3.2 api.py')
        raw = path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         'b5641840db9373684fa7896c6c2698a6dd95d2e2dbd9937aa64bf407797cdb33')
        tree = ast.parse(raw)
        tree.body = [node for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == 'Broker'
                     for node in cls.body if getattr(node, 'name', '') == '_is_unique']
        ns = {}
        exec(compile(tree, 'api.py', 'exec'), ns)

        async def compare():
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (module.Broker(), proxybroker.Broker(file=self.file)):
                    self.assertEqual(broker.unique_proxies, {})
                    await broker.grab()
                    rows = drain(broker.queue)
                    self.assertEqual([r.uri for r in rows], [r['proxy'] for r in self.rows if r != self.rows[3]])
                    original = SimpleNamespace(unique_proxies={})
                    for row in rows:
                        ns['_is_unique'](original, row)
                    self.assertEqual(broker.unique_proxies, original.unique_proxies)
                    self.assertIs(broker.unique_proxies['192.0.2.1', 8080], rows[0])
                    self.assertEqual(broker.unique_proxies['192.0.2.1', 8080].types, {'HTTP': None})
                    self.assertIs(broker.unique_proxies['2001:db8::1', 1080], rows[-1])
        asyncio.run(asyncio.wait_for(compare(), 5))

        script = self.home / 'check.py'
        script.write_bytes(examples.example('basic.py') + b'\nprint([p.uri for p in broker.unique_proxies.values()])\n')
        out, err = commands.QueuePrefix.cli(self, 'run', '--file', self.file, '--confirm-owner',
                                           '-i', self.selection, script)
        self.assertEqual(err, '')
        self.assertEqual(out.splitlines(), ['Found proxy: ' + r['proxy'] for r in self.rows[:3]]
                         + [str([self.rows[i]['proxy'] for i in (0, 2)])])

    def test_freshness_copy_reuse_page_and_scope(self):
        async def run():
            direct = proxybroker.Broker(file=self.file)
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                scoped = module.Broker()
                for broker in (direct, scoped):
                    await broker.find(types=['HTTPS'])
                    row, = drain(broker.queue)
                    broker.unique_proxies.clear()
                    self.assertEqual(broker.unique_proxies, {(row.host, row.port): row})
                    with patch.object(proxybroker.time, 'time', return_value=row.valid_until):
                        self.assertEqual(broker.unique_proxies, {})
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                        await broker.find(post=True)
                    self.assertEqual(drain(broker.queue), [])
                    self.assertEqual(broker.unique_proxies, {})
                    await broker.grab(limit=1)
                    first, = drain(broker.queue)
                    self.assertEqual(broker.unique_proxies, {(first.host, first.port): first})
            self.assertEqual(scoped.unique_proxies, {})
            cursor = await direct.find(page_size=1)
            drain(direct.queue)
            await direct.find(page_size=1, cursor=cursor)
            second, = drain(direct.queue)
            self.assertIs(direct.unique_proxies[second.host, second.port], second)
            self.assertEqual(second.scheme, 'https')
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_stop_never_exposes_partial_selection(self):
        async def run():
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (module.Broker(asyncio.Queue(1)), proxybroker.Broker(asyncio.Queue(1), file=self.file)):
                    task = asyncio.create_task(broker.find())
                    await broker.queue.get()
                    broker.queue.task_done()
                    self.assertEqual(broker.unique_proxies, {})
                    broker.stop()
                    await task
                    self.assertEqual(drain(broker.queue), [])
                    self.assertEqual(broker.unique_proxies, {})
                    await broker.queue.join()
        asyncio.run(asyncio.wait_for(run(), 5))


class CheckedAddresses(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add

    def test_same_measurement_and_approval_as_stream(self):
        before = list(self.conn.iterdump())
        opts = dict(source=self.source, confirm_owner=True)
        wanted = [('192.0.2.' + str(i), 8080) for i in (1, 3, 6, 7)]

        async def run():
            with proxybroker.local_proxybroker(**opts, data=wanted) as module:
                for broker in (module.Broker(), proxybroker.Broker(**opts)):
                    await broker.find(types=['HTTPS', 'HTTP'], strict=True, data=wanted)
                    row, = drain(broker.queue)
                    self.assertEqual(broker.unique_proxies, {wanted[0]: row})
                    self.assertIs(broker.unique_proxies[wanted[0]], row)
                    self.assertEqual(row.types, {'HTTP': None, 'HTTPS': None})
                    await broker.grab(countries=['NL'], data=wanted)
                    self.assertEqual(drain(broker.queue), [])
                    self.assertEqual(broker.unique_proxies, {})
        asyncio.run(asyncio.wait_for(run(), 5))
        self.assertEqual(before, list(self.conn.iterdump()))
