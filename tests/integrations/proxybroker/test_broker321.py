"""Use two-column IPv4 lists to narrow saved ProxyBroker results offline."""
import asyncio
import io
import json
from types import SimpleNamespace
import unittest

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import (
    test_broker231 as release, test_broker245 as index, test_broker_match185 as collection,
)
from tests.project import test_brokercli210 as commands
from tests.integrations.proxybroker import test_livebroker215 as examples, test_proxybroker183 as files


class AddressColumns(unittest.TestCase):
    setUp = files.AddressSelection.setUp
    cli = files.AddressSelection.cli
    columns = '192.0.2.2,8080\r\n192.0.2.1\t8080\r\n192.0.2.2; 8080\r\n192.0.2.1  8080'

    def test_release_parser_loader_and_unchanged_basic_script(self):
        parser, load = release.release_reader()
        self.selection.write_bytes(self.columns.encode('ascii'))
        args = ['find', '--types', 'HTTP', 'HTTPS', '--data', str(self.selection)]
        pairs = set()

        async def record(pair, check):
            pairs.add(pair)

        sink = SimpleNamespace(_handle=record, _on_check=asyncio.Queue(), _done=lambda: None)
        with parser.parse_args(args).data as data:
            asyncio.run(load(sink, data))
        self.assertEqual(pairs, {('192.0.2.1', '8080'), ('192.0.2.2', '8080')})
        got = self.cli(*args, '--file', self.file, '-f', 'txt')
        self.assertEqual(set(got.splitlines()), {f'{ip}:{port}' for ip, port in pairs})

        script = self.home / 'basic.py'
        script.write_bytes(examples.example('basic.py'))
        out, err = commands.QueuePrefix.cli(self, 'run', '--file', self.file, '--confirm-owner',
                                            '-i', self.selection, script)
        self.assertEqual(err, '')
        self.assertEqual(out.splitlines(), ['Found proxy: ' + row['proxy'] for row in self.rows[:3]])

    def test_both_queues_and_same_address_cursor(self):
        async def run():
            direct = proxybroker.Broker(file=self.file)
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (direct, module.Broker()):
                    for separator in (',', '; ', '\t', '  '):
                        await broker.find(types=['HTTP'], data='192.0.2.1' + separator + '8080')
                        self.assertEqual([r.uri for r in index.drain(broker.queue)], [self.rows[0]['proxy']])
                    await broker.grab(data=io.StringIO(self.columns), sort='latency', limit=1)
                    self.assertEqual([r.uri for r in index.drain(broker.queue)], [self.rows[2]['proxy']])
                    await broker.queue.join()
            cursor = await direct.find(data=self.columns, page_size=1)
            index.drain(direct.queue)
            return cursor

        cursor = asyncio.run(asyncio.wait_for(run(), 5))
        args = ['grab', '--file', self.file, '--cursor', cursor, '--page-size', '10', '-i', self.selection]
        self.cli(*args, error='invalid_cursor')
        self.selection.write_text('192.0.2.1:8080\n192.0.2.2:8080')
        page = json.loads(self.cli(*args))
        self.assertEqual([row['scheme'] for row in page['items']], ['https', 'http'])

    def test_malformed_tail_never_publishes_or_leaves_queue_busy(self):
        target = self.home / 'PRIVATE-target'
        for bad in ('192.0.2.1,8080,user,PRIVATE', '192.0.2.1,8080 # extra', '192.0.2.1,8080,',
                    'https://192.0.2.1,8080', '192.0.2.1 8080 192.0.2.2 8080', '192.0.2.1,65536',
                    '192.0.2.1 080', '192.0.2.1 1', '192.0.2.01,80', '999.0.2.1 80', 'host.invalid 80',
                    '192.0.2.1\v8080', '192.0.2.1,,8080', '192.0.2.1\t8080\tPRIVATE'):
            with self.subTest(bad=bad):
                self.selection.write_text(self.columns + '\n' + bad)
                self.cli('find', '--file', self.file, '-l', '1', '-i', self.selection, '-o', target,
                         error='invalid_filter')
                self.assertFalse(target.exists())

        async def run():
            broker = proxybroker.Broker(asyncio.Queue(1), file=self.file)
            with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                await broker.find(data=['192.0.2.1,8080'] * 1001)
            self.assertEqual(index.drain(broker.queue), [])
            await broker.queue.join()
        asyncio.run(asyncio.wait_for(run(), 5))


class PrivateColumns(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add

    def test_legacy_cli_intersects_launch_provider_stdin_and_current_evidence(self):
        self.add(9)
        before = list(self.conn.iterdump())
        launch = self.home / 'launch.txt'
        launch.write_text(''.join(f'192.0.2.{n},8080\n' for n in (1, 3, 6, 7, 9)))
        provider = self.home / 'local.list'
        provider.write_text(''.join(f'192.0.2.{n}\t8080\n' for n in (1, 2, 3, 6, 7)))
        script = self.home / 'wrapper.py'
        script.write_text('from proxybroker.cli import cli\ncli()\n')
        args = ['run', *self.options, '-i', launch, script, '--provider', provider, 'find',
                '--types', 'HTTP', 'HTTPS', '-s', '--data', '-', '-f', 'json']
        data = ''.join(f'192.0.2.{n};8080\n' for n in (2, 3, 6, 7, 9))
        for stdin, wanted in ((data, []), (data + '192.0.2.1 8080\n', ['192.0.2.1'])):
            out, err = commands.QueuePrefix.cli(self, *args, data=stdin)
            self.assertEqual(err, '')
            self.assertEqual([r['host'] for r in json.loads(out)], wanted)
        self.assertEqual(before, list(self.conn.iterdump()))
