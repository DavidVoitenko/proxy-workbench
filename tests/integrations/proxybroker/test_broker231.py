"""Bounded owner-supplied pipes for ProxyBroker's original --data - queue path."""
import argparse
import ast
import asyncio
from contextlib import contextmanager
import hashlib
import io
import logging
import os
from pathlib import Path
import re
import sys
import tarfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker_match185 as collection
from tests.project import test_brokercli210 as commands


@contextmanager
def pipe(payload=b'', *, binary=False, open_writer=False):
    r, w = os.pipe()
    with os.fdopen(r, 'rb' if binary else 'r') as stream, os.fdopen(w, 'wb', buffering=0) as writer:
        writer.write(payload)
        if not open_writer:
            writer.close()
        yield stream, writer


def release_reader():
    root = os.getenv('PROXY_WORKBENCH_TEST_PROXYBROKER_032')
    if not root or not (archive := Path(root) / 'release.tar.gz').is_file():
        raise unittest.SkipTest('set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to the local 0.3.2 release directory')
    raw = archive.read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'a358533b8dc56c4500b54d8786c998e75687ff21843e6672e6b1409c867a9350':
        raise AssertionError('unexpected 0.3.2 release')
    # Execute only the original parser, address expression and queue loader.
    # No imports, network broker, updater, resolver, checker or providers.
    ns = dict(argparse=argparse, logging=logging, sys=sys, version='0.3.2', update_geoip_db=None,
              re=re, io=io, log=logging.getLogger(__name__))
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as source:
        for name in ('cli.py', 'utils.py', 'api.py'):
            with source.extractfile('proxybroker-0.3.2/proxybroker/' + name) as file:
                tree = ast.parse(file.read())
            if name == 'cli.py':
                tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                             and (node.name.startswith('add_') or node.name == 'create_parser')]
            elif name == 'utils.py':
                tree.body = [node for node in tree.body if isinstance(node, ast.Assign)
                             and getattr(node.targets[0], 'id', '') == 'IPPortPatternLine']
            else:
                tree.body = [node for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == 'Broker'
                             for node in cls.body if getattr(node, 'name', '') == '_load']
            exec(compile(tree, name, 'exec'), ns)
    return ns['create_parser'](), ns['_load']


class PipeSelection(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = commands.QueuePrefix.cli

    def test_release_parser_and_loader_pass_the_same_stdin_and_addresses(self):
        parser, load = release_reader()
        args = ['find', '--types', 'http', 'https', '--strict', '--data', '-']

        async def compare():
            with proxybroker.local_proxybroker(source=self.source, confirm_owner=True) as module:
                for data in (b'', b'192.0.2.2:8080\r\n192.0.2.1:8080\n192.0.2.2:8080'):
                    expected = set()

                    async def record(item, check):
                        expected.add(item)

                    sink = SimpleNamespace(_handle=record, _on_check=asyncio.Queue(), _done=lambda: None)
                    with pipe(data) as (stream, _), patch.object(sys, 'stdin', stream):
                        ns = parser.parse_args(args)
                        self.assertIs(ns.data, stream)
                        await load(sink, ns.data)
                    with pipe(data) as (stream, _), patch.object(sys, 'stdin', stream):
                        ns = parser.parse_args(args)
                        broker = module.Broker(asyncio.Queue(), loop=asyncio.get_running_loop())
                        await broker.find(ns.types, ns.data, ns.countries, ns.post, ns.strict, ns.dnsbl, ns.limit)
                        got = set()
                        while (proxy := broker.queue.get_nowait()) is not None:
                            got.add((proxy.host, str(proxy.port)))
                        self.assertEqual(got, expected)
                        self.assertFalse(stream.closed)
                        self.assertEqual(stream.read(), '')
        asyncio.run(asyncio.wait_for(compare(), 5))

    def test_script_direct_stdin_intersects_launch_provider_and_strict_results(self):
        script = self.home / 'stdin.py'
        script.write_text("""import asyncio, sys
from proxybroker.api import Broker

async def main():
    queue = asyncio.Queue(maxsize=1)
    b = Broker(queue, providers=[sys.argv[1]], loop=asyncio.get_running_loop())
    async def report():
        while (item := await queue.get()) is not None:
            print(item.host, *sorted(item.types))
    await asyncio.gather(b.find(['HTTP', 'HTTPS'], sys.stdin, strict=True), report())
    assert not sys.stdin.closed
asyncio.run(main())
""")
        self.add(9)
        self.add(10)
        launch, provider = self.home / 'launch.txt', self.home / 'provider.txt'
        launch.write_text(''.join(f'192.0.2.{i}:8080\n' for i in (1, 3, 6, 7, 9, 10)))
        provider.write_text(''.join(f'192.0.2.{i}:8080\n' for i in (1, 2, 3, 6, 7, 9)))
        before = list(self.conn.iterdump())
        args = ['run', *self.options, '-i', launch, script, provider]
        addresses = ''.join(f'192.0.2.{i}:8080\n' for i in (1, 2, 3, 6, 7, 10))
        self.assertEqual(self.cli(*args, data=addresses), ('192.0.2.1 HTTP HTTPS\n', ''))
        self.assertEqual(self.cli(*args, data=''), ('', ''))
        self.cli(*args, data=addresses + 'user:PRIVATE@192.0.2.1:8080\n', error='invalid_filter')
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_buffered_prefix_partial_write_and_exhaustion_on_both_imports(self):
        async def run():
            opts = dict(source=self.source, confirm_owner=True)
            with proxybroker.local_proxybroker(**opts) as module:
                for broker in (module.Broker(), proxybroker.Broker(**opts)):
                    for binary in (True, False):
                        with pipe(b'discarded\n192.0.', binary=binary, open_writer=True) as (stream, writer):
                            stream.readline()
                            task = asyncio.create_task(broker.grab(data=stream))
                            await asyncio.sleep(0.03)
                            self.assertFalse(task.done())
                            writer.write(b'2.1:8080\n')
                            writer.close()
                            await task
                            self.assertEqual(broker.queue.get_nowait().host, '192.0.2.1')
                            self.assertIsNone(broker.queue.get_nowait())
                            await broker.find(data=stream)
                            self.assertIsNone(broker.queue.get_nowait())
                            self.assertFalse(stream.closed)
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_no_eof_deadline_and_bad_input_leave_no_report_or_queued_rows(self):
        target = self.home / 'PRIVATE.json'
        row = b'192.0.2.1:8080\n'

        async def run():
            broker = proxybroker.Broker(source=self.source, confirm_owner=True, consumers=2)
            for data, live, cap in [(row, True, 100), (row + b'\xff', False, 100), (row + b'\n', False, 100),
                                    (row * 3, False, 100), (row * 2, False, len(row) * 2 - 1)]:
                with (pipe(data, open_writer=live) as (stream, _), patch.object(personal, 'MAX_ROWS', 2),
                      patch.object(personal, 'MAX_INPUT', cap)):
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                        await broker.find(data=stream, outfile=target, format='json')
                    self.assertIsNone(broker.queue.get_nowait())
                    self.assertIsNone(broker.queue.get_nowait())
                    self.assertTrue(broker.queue.empty())
                    self.assertFalse(target.exists())
                    if os.name == 'posix':
                        self.assertTrue(os.get_blocking(stream.fileno()))

        with patch.object(proxybroker, '_PIPE_SECONDS', 0.08):
            asyncio.run(asyncio.wait_for(run(), 3))
            with pipe(row, open_writer=True) as (stream, _), patch.object(sys, 'stdin', stream):
                collection.StrictTypes.cli(self, 'find', '-i', '-', '-o', str(target), error='invalid_filter')
            self.assertFalse(target.exists())

    def test_stop_releases_pipe_immediately_for_the_next_call(self):
        async def run():
            broker = proxybroker.Broker(source=self.source, confirm_owner=True)
            with pipe(open_writer=True) as (stream, writer):
                task = asyncio.create_task(broker.find(data=stream))
                await asyncio.sleep(0.03)
                broker.stop()
                await task
                self.assertIsNone(broker.queue.get_nowait())
                if os.name == 'posix':
                    self.assertTrue(os.get_blocking(stream.fileno()))
                writer.write(b'192.0.2.2:8080\n')
                writer.close()
                await broker.find(data=stream, page_size=1)
                self.assertEqual(broker.queue.get_nowait().host, '192.0.2.2')
                self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(asyncio.wait_for(run(), 2))
