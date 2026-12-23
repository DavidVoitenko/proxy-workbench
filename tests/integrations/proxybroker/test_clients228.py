"""Custom ProxyBroker 0.3.2 writers on checked, local queue results."""
import argparse
import ast
import asyncio
from contextlib import contextmanager, redirect_stdout
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import sys
import unittest

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker178 as files, test_broker_match185 as collection
from tests.project import test_brokercli210 as commands


SCRIPT = """import asyncio, json
from proxybroker.api import Broker
from proxybroker.cli import create_parser, outformat

args = create_parser().parse_args()
async def main():
    queue = asyncio.Queue(maxsize=1)
    broker = Broker(queue, timeout=args.timeout, max_conn=args.max_conn, max_tries=args.max_tries,
                    verify_ssl=args.verify_ssl, providers=args.providers, judges=args.judges)
    async def write():
        first = True
        with outformat(args.outfile, args.format):
            while True:
                item = await queue.get()
                queue.task_done()
                if item is None:
                    break
                if not first:
                    args.outfile.write(',\\n')
                args.outfile.write(json.dumps([item.host, sorted(item.types)]))
                first = False
    await asyncio.gather(broker.find(types=args.types, countries=args.countries, limit=args.limit,
                                    post=args.post, dnsbl=args.dnsbl, strict=args.strict, data=args.data),
                         write())
    await queue.join()

asyncio.run(main())
"""


class CustomReport(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = commands.QueuePrefix.cli

    def test_private_script_from_pipe_with_pinned_selection_and_custom_columns(self):
        script = self.home / 'report.py'
        script.write_text(SCRIPT)
        launch = self.home / 'allowed.txt'
        launch.write_text(''.join(f'192.0.2.{n}:8080\n' for n in (1, 3, 6, 7)))
        all_rows = ''.join(f'192.0.2.{n}:8080\n' for n in range(1, 9))
        provider = self.home / 'local.list'
        provider.write_text(all_rows)
        args = ['run', *self.options, '-i', launch, script, '--provider', provider, '-t8',
                'find', '--types', 'http', 'HTTPS', '-s', '--data', '-', '-f', 'JSON']
        before = list(self.conn.iterdump())
        target = self.home / 'report.json'
        self.assertEqual(self.cli(*args, '-o', target, data=all_rows), ('', ''))
        expected = b'[\n["192.0.2.1", ["HTTP", "HTTPS"]]\n]'
        self.assertEqual(target.read_bytes(), expected)
        if os.name == 'posix':
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.cli(*args, '-o', target, data=all_rows, error='output_exists')
        self.assertEqual(target.read_bytes(), expected)
        self.assertEqual(self.cli(*args, data=''), ('[\n\n]', ''))
        self.assertEqual(self.cli(*args, data=all_rows), (expected.decode(), ''))
        bad = self.home / 'bad.json'
        self.cli(*args, '-o', bad, data=all_rows + 'user:PRIVATE@192.0.2.1:8080\n', error='invalid_filter')
        self.assertFalse(bad.exists())
        self.assertEqual(before, list(self.conn.iterdump()))


class WriterCompatibility(unittest.TestCase):
    setUp = files.Migration.setUp
    scope = files.Migration.scope

    def test_no_publication_on_exception_cancellation_or_destination_race(self):
        with self.scope():
            from proxybroker.cli import create_parser, outformat
            parser = create_parser()
            target = self.directory / 'private.json'
            args = ['grab', '-o', str(target), '-f', 'json']
            for error in (RuntimeError, asyncio.CancelledError):
                ns = parser.parse_args(args)
                with self.assertRaises(error), outformat(ns.outfile, ns.format):
                    ns.outfile.write('123')
                    self.assertFalse(target.exists())
                    raise error()
                self.assertTrue(ns.outfile.closed)
                self.assertFalse(target.exists())
            ns = parser.parse_args(args)
            with self.assertRaisesRegex(proxybroker.BrokerError, '^output_exists$'), outformat(ns.outfile, ns.format):
                target.write_text('owner')
            self.assertEqual(target.read_text(), 'owner')
            out = io.StringIO()
            with self.assertRaises(RuntimeError), outformat(out, 'json'):
                out.write('123')
                raise RuntimeError
            self.assertEqual(out.getvalue(), '[\n123\n]')
            self.assertFalse(out.closed)
        with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
            parser.parse_args(['grab'])
        with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'), outformat(out, 'json'):
            self.fail()
        self.assertNotIn('proxybroker.cli', sys.modules)

    def test_handle_with_snapshot_data_and_private_parse_destination(self):
        path = self.directory / 'wanted.txt'
        path.write_text('one.invalid:8080\n')
        target = self.directory / 'report.json'
        with self.scope() as module:
            from proxybroker.cli import create_parser, handle, outformat
            parser = create_parser()
            args = ['find', '--types', 'http', '--data', str(path), '-o', str(target), '-f', 'json']
            for extra in (['--post'], ['--lvl', 'High'], ['--data', 'PRIVATE'], ['--types', 'HTTPS'],
                          ['-l', '2', '--limit', '1'], ['-o', 'PRIVATE']):
                with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_arguments$'):
                    parser.parse_args(args + extra)
            for bad in (['serve'], ['update-geo'], ['grab', '--file', 'PRIVATE']):
                with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_arguments$'):
                    parser.parse_args(bad)
            for stream, fmt, expected in [(io.BytesIO(), 'json', 'output_unavailable'),
                                          (io.StringIO(), 'PRIVATE', 'invalid_arguments')]:
                with self.assertRaisesRegex(proxybroker.BrokerError, f'^{expected}$'), outformat(stream, fmt):
                    self.fail()
            ns = parser.parse_args(args)
            path.write_text('four.invalid:8080\n')
            self.assertFalse(target.exists())

            async def select():
                broker = module.Broker()
                await broker.find(types=ns.types, data=ns.data)
                await handle(broker.queue, ns.outfile, ns.format)
                await broker.queue.join()
            asyncio.run(asyncio.wait_for(select(), 3))
            self.assertEqual([item['host'] for item in json.loads(target.read_text())], ['one.invalid'])

    def test_release_parser_namespace_and_unmodified_handle_with_adapter_outformat(self):
        root = os.getenv('PROXY_WORKBENCH_TEST_PROXYBROKER_032')
        if not root:
            self.skipTest('set PROXY_WORKBENCH_TEST_PROXYBROKER_032 for the 0.3.2 source test')
        path = Path(root) / 'proxybroker-0.3.2/proxybroker/cli.py'
        if not path.is_file():
            path = Path(root).parent / 'proxybroker/cli.py'
        if not path.is_file():
            self.skipTest('no local 0.3.2 cli.py')
        source = path.read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(),
                         'cc26af298a4301dd73d6a70523204db9367090b61ce9fbc4bdc5406685b7bb50')
        # Execute only the original argument definitions and queue writer.
        tree = ast.parse(source)
        tree.body = [node for node in tree.body if getattr(node, 'name', '').startswith('add_')
                     or getattr(node, 'name', '') in ('create_parser', 'handle', 'outformat')]
        upstream = dict(argparse=argparse, logging=logging, sys=sys, json=json, contextmanager=contextmanager,
                        version='0.3.2', update_geoip_db=None)
        exec(compile(tree, str(path), 'exec'), upstream)
        with proxybroker.local_proxybroker(file=self.file, confirm_owner=True, legacy_output=True) as module:
            from proxybroker.cli import create_parser, outformat
            parser = create_parser()
            with redirect_stdout(io.StringIO()):
                release = upstream['create_parser']()
                for args in (['grab'], ['find', '--types', 'http', 'HTTPS'],
                             ['--max-conn', '200', '--max-tries', '3', '-t8', '--log', 'INFO', 'find',
                              '--types', 'https', '-s', '-c', 'DE', 'NL', '-l', '10', '-f', 'JSON']):
                    self.assertEqual(vars(parser.parse_args(args)), vars(release.parse_args(args)))

            async def compare():
                original = upstream['outformat']
                for fmt in (None, 'default', 'json'):
                    for country in ('DE', 'ZZ'):
                        results = []
                        for framing in (original, outformat):
                            upstream['outformat'] = framing
                            output = io.StringIO()
                            broker = module.Broker(asyncio.Queue(maxsize=1))
                            await asyncio.gather(broker.grab([country]), upstream['handle'](broker.queue, output, fmt))
                            results.append(output.getvalue().encode())
                        self.assertEqual(*results)
            asyncio.run(asyncio.wait_for(compare(), 5))
