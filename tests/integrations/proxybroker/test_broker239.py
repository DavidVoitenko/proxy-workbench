"""Reuse a complete ProxyBroker 0.3.2 JSON report as an offline address filter."""
import ast
import asyncio
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
import warnings
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker_match185 as collection, test_proxybroker183 as files
from tests.project import test_brokercli210 as commands


class JsonReport(unittest.TestCase):
    setUp = files.AddressSelection.setUp
    cli = files.AddressSelection.cli

    def test_release_as_json_and_writer_feed_both_python_imports(self):
        root = os.getenv('PROXY_WORKBENCH_TEST_PROXYBROKER_032')
        if not root:
            self.skipTest('set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to the 0.3.2 source directory')
        base = Path(root) / 'proxybroker-0.3.2/proxybroker'
        if not (base / 'proxy.py').is_file():
            self.skipTest('no local 0.3.2 proxy.py')
        # Only run the two serialization functions and JSON framing, without importing the package.
        ns = dict(json=json, contextmanager=contextmanager)
        for name, digest in [('proxy.py', 'dd7da248248f33dec767fd5af3eb9776da7dc668df326938889a482e249d7f3f'),
                             ('cli.py', 'cc26af298a4301dd73d6a70523204db9367090b61ce9fbc4bdc5406685b7bb50')]:
            raw = (base / name).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            with warnings.catch_warnings():
                # An upstream docstring contains an invalid escape on newer Python.
                warnings.simplefilter('ignore', SyntaxWarning)
                tree = ast.parse(raw)
            tree.body = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                         and node.name in ('as_json', 'handle', 'outformat')]
            exec(compile(tree, name, 'exec'), ns)

        async def run():
            location = SimpleNamespace(code='CH', name='Switzerland', region_code='ZH',
                                       region_name='Zürich', city_name='Zürich')
            proxy = SimpleNamespace(host='192.0.2.1', port=8080, _geo=location, avg_resp_time=100,
                                    error_rate=1, types={'SOCKS4': None, 'HTTP': 'High', 'CONNECT:25': None})
            proxy.as_json = lambda: ns['as_json'](proxy)
            queue, output = asyncio.Queue(), io.StringIO()
            for item in (proxy, None):
                queue.put_nowait(item)
            await ns['handle'](queue, output, 'json')
            report = output.getvalue()
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (proxybroker.Broker(file=self.file), module.Broker()):
                    stream = io.BytesIO(report.encode('ascii'))
                    for data in (report, stream, json.loads(report)):
                        await broker.find(data=data, countries=['DE'], max_latency_ms=100)
                        item = broker.queue.get_nowait()
                        self.assertEqual((item.uri, item.geo.code, item.avg_resp_time, item.types),
                                         (self.rows[1]['proxy'], 'DE', .075, {'HTTPS': None}))
                        self.assertIsNone(broker.queue.get_nowait())
                    self.assertFalse(stream.closed)
                    await broker.grab(data=stream)
                    self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_cli_legacy_roundtrip_empty_and_ipv6_page_continuation(self):
        args = ['--file', self.file]
        report = self.home / 'saved.json'
        self.cli('grab', *args, '-c', 'DE', '--legacy-output', '-f', 'json', '-o', report)
        page = json.loads(self.cli('find', *args, '--data', report, '--page-size', '1'))
        self.assertEqual([p['scheme'] for p in page['items']], ['http'])
        self.selection.write_text('[2001:db8::1]:1080\n192.0.2.1:8080\n')
        tail = json.loads(self.cli('grab', *args, '-i', self.selection, '--page-size', '10',
                                   '--cursor', page['next_cursor']))
        self.assertEqual([p['scheme'] for p in tail['items']], ['https', 'socks5h'])
        empty = self.cli('find', *args, '-c', 'ZZ', '--legacy-output', '-f', 'json')
        self.selection.write_text(empty)
        self.assertEqual(self.cli('grab', *args, '--data', self.selection), '')

    def test_malformed_tail_is_atomic_for_cli_launcher_and_queues(self):
        args = ['--file', self.file]
        row = json.loads(self.cli('find', *args, '--legacy-output', '-f', 'json'))[0]
        valid = json.dumps([row])
        target = self.home / 'PRIVATE.json'
        script = self.home / 'never.py'
        script.write_text('raise AssertionError("started")')
        for bad in (valid[:-1], valid + valid, valid.replace('"city":', '"city": null, "city":'),
                    valid.replace('"host":', '"host": "PRIVATE", "host":'), '[' * 2000 + ']' * 2000,
                    json.dumps([row, dict(row, host='user:PRIVATE@192.0.2.1')]), json.dumps([row, 'PRIVATE:80'])):
            self.selection.write_text(bad)
            self.cli('grab', *args, '-i', self.selection, '-l', '1', '-o', target, error='invalid_filter')
            self.assertFalse(target.exists())
        self.cli('run', *args, '--confirm-owner', '-i', self.selection, script, error='invalid_filter')

        async def run():
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (proxybroker.Broker(file=self.file), module.Broker()):
                    for changes in (dict(host='https://192.0.2.1'), dict(port=True), dict(port='8080'),
                                    dict(port=65536), dict(geo=None), dict(geo=dict(row['geo'], city='u:PRIVATE@h')),
                                    dict(types=row['types'] * 2), dict(types=[dict(type='HTTPS', level='High')]),
                                    dict(password='PRIVATE'), dict(avg_resp_time=float('nan')), dict(error_rate=1.1)):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                            await broker.grab(data=[row, dict(row, **changes)], outfile=target, format='json')
                        self.assertIsNone(broker.queue.get_nowait())
                        self.assertTrue(broker.queue.empty())
                        self.assertFalse(target.exists())
                    with patch.object(personal, 'MAX_ROWS', 1), self.assertRaisesRegex(
                            proxybroker.BrokerError, '^invalid_filter$'):
                        await broker.find(data=json.dumps([row, row]))
                    self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(asyncio.wait_for(run(), 5))


class PrivateReport(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = commands.QueuePrefix.cli

    def test_streaming_validates_even_after_limit_and_rechecks_the_current_port(self):
        row = json.loads(collection.StrictTypes.cli(self, 'find', '--legacy-output', '-f', 'json'))[0]
        rows = [dict(row, host=f'192.0.2.{n}') for n in (1, 3, 6, 7)]
        opts = dict(source=self.source, confirm_owner=True)

        async def run():
            with proxybroker.local_proxybroker(**opts, data=rows, verified_types=True) as module:
                for broker in (module.Broker(), proxybroker.Broker(**opts)):
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                        await broker.find(data=[*rows, dict(row, port=0)], limit=1)
                    self.assertIsNone(broker.queue.get_nowait())
                    self.assertTrue(broker.queue.empty())
                    await broker.find(data=rows, types=['HTTP', 'HTTPS'], strict=True)
                    self.assertEqual(broker.queue.get_nowait().host, '192.0.2.1')
                    self.assertIsNone(broker.queue.get_nowait())
                    await broker.grab(data=[dict(row, port=8081)])
                    self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_script_stdin_and_launch_intersect_current_private_evidence(self):
        before = list(self.conn.iterdump())
        saved = self.home / 'saved.json'
        self.cli('grab', *self.options, '-c', 'DE', '-f', 'json', '--legacy-output', '-o', saved)
        script = self.home / 'wrapper.py'
        script.write_text('from proxybroker.cli import cli\ncli()\n')
        row = json.loads(saved.read_text())[0]
        rows = [dict(row, host=f'192.0.2.{i}', types=[], avg_resp_time=99, error_rate=1) for i in (1, 2, 3, 6, 7, 99)]
        args = ['run', *self.options, '-i', saved, script, 'find', '--types', 'HTTP', 'HTTPS', '-s',
                '--data', '-', '-f', 'json']
        out, err = self.cli(*args, data=json.dumps(rows, indent=2))
        self.assertEqual(err, '')
        item, = json.loads(out)
        self.assertEqual((item['host'], item['avg_resp_time'], item['error_rate']), ('192.0.2.1', .099, 0))
        self.assertEqual(item['types'], [dict(type='HTTP', level=''), dict(type='HTTPS', level='')])
        target = self.home / 'PRIVATE-output'
        self.cli(*args, '-o', target, data=json.dumps([row, dict(row, user='PRIVATE')]), error='invalid_filter')
        self.assertFalse(target.exists())
        self.assertEqual(before, list(self.conn.iterdump()))
