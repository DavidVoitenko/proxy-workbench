"""Run ProxyBroker 0.3.2 command wrappers inside a pinned local import."""
import ast
import asyncio
from contextlib import contextmanager, redirect_stdout
import hashlib
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker178 as files, test_broker_match185 as collection
from tests.project import test_brokercli210 as commands


class ScriptCommands(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = commands.QueuePrefix.cli

    def test_original_flags_and_legacy_output_through_run(self):
        before = list(self.conn.iterdump())
        script = self.home / 'wrapper.py'
        script.write_text('from proxybroker.cli import cli\ncli()\n')
        launch = self.home / 'allowed.txt'
        launch.write_text('192.0.2.1:8080\n192.0.2.3:8080\n192.0.2.6:8080\n')
        provider = self.home / 'wanted.txt'
        provider.write_text(''.join(f'192.0.2.{i}:8080\n' for i in range(1, 8)))
        output = self.home / 'legacy.json'
        args = ['run', *self.options, '-i', launch, script, '--provider', provider, '-t8',
                '--max-conn', '200', '--max-tries', '3', 'find', '--types', 'http', 'https', '-s',
                '--data', '-', '-c', 'DE', 'NL', '--limit', '10', '-f', 'JSON', '--show-stats', '-o', output]
        out, stats = self.cli(*args, data=provider.read_text())
        self.assertEqual(out, '')
        self.assertEqual(json.loads(stats), dict(selected=1, by_scheme={'http': 1}, by_country={'DE': 1},
                                                with_latency=1))
        expected, _ = self.cli('find', *self.options, '--types', 'HTTP', 'HTTPS', '-s', '-i', launch,
                               '--legacy-output', '-f', 'json')
        self.assertEqual(output.read_bytes(), expected.encode())
        row, = json.loads(expected)
        self.assertEqual((row['host'], row['types']), ('192.0.2.1', [{'type': 'HTTP', 'level': ''},
                                                                    {'type': 'HTTPS', 'level': ''}]))
        self.cli(*args, data='', error='output_exists')
        self.assertEqual(output.read_bytes(), expected.encode())
        self.assertEqual(self.cli('run', *self.options, script, 'find', '--types', 'HTTP', '--data', '-', '-f',
                                  'json', data=''), ('[\n\n]', ''))
        self.assertEqual(list(self.conn.iterdump()), before)

    def test_repeat_calls_recheck_private_membership_and_preserve_loop(self):
        args = ['find', '--types', 'HTTPS', '-s', '-c', 'DE', '-f', 'json']
        with asyncio.Runner() as host, proxybroker.local_proxybroker(source=self.source, confirm_owner=True):
            from proxybroker.cli import cli
            loop = host.get_loop()
            with redirect_stdout(StringIO()) as out:
                self.assertIsNone(cli(args))
            self.assertEqual([p['host'] for p in json.loads(out.getvalue())], ['192.0.2.1'])
            self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.samples[1].headers_sent') "
                              "WHERE proxy='http://192.0.2.1:8080'")
            self.add(9)
            with redirect_stdout(StringIO()) as out:
                cli(args)
            self.assertEqual(out.getvalue(), '[\n\n]')
            self.assertIs(asyncio.get_event_loop(), loop)
            self.assertFalse(loop.is_closed())
            async def nested():
                with self.assertRaisesRegex(proxybroker.BrokerError, '^wrong_loop$'):
                    cli(args)
            host.run(nested())
        self.assertNotIn('proxybroker.cli', sys.modules)
        with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
            cli(args)


class ScriptQueues(unittest.TestCase):
    setUp = files.Migration.setUp
    scope = files.Migration.scope
    launch = files.Migration.launch

    def test_grab_and_reject_unsupported_or_ambiguous_arguments_without_output(self):
        script = self.directory / 'grab.py'
        script.write_text('from proxybroker.cli import cli\nimport sys\ncli(args=sys.argv[1:])\n')
        args = ['--file', self.file, '--confirm-owner', script]
        self.assertEqual(self.launch(*args, 'grab', '--countries', 'NL', '-l', '1', '-o', '-'),
                         '<Proxy NL 0.05s [HTTPS] two.invalid:8443>\n')
        target = self.directory / 'PRIVATE-output.json'
        for bad in (['serve'], ['update-geo'], ['find'], ['find', '--types', 'HTTP', '--post'],
                    ['find', '--types', 'HTTP', '--lvl', 'High'], ['grab', '--file', 'PRIVATE'],
                    ['grab', '--data', 'PRIVATE'], ['grab', '-l', '0', '--limit', '1'],
                    ['grab', '-f', 'PRIVATE'], ['--max-tries', '1', 'grab']):
            with self.subTest(bad=bad):
                self.launch(*args, *bad, '-o', target, error='invalid_arguments')
        self.launch(*args, 'find', '--types', 'HTTP', '-s', '-o', target, error='unsupported_mode')
        self.launch(*args, '--provider', 'https://PRIVATE.invalid/p.txt', 'grab', '-o', target, error='invalid_file')
        self.assertFalse(target.exists())

    def test_handle_on_bounded_queue_reuse_expiry_and_failed_writer(self):
        async def run():
            with self.scope() as module:
                from proxybroker.cli import handle
                broker = module.Broker(asyncio.Queue(maxsize=1))
                for country, expected in [('DE', ['one.invalid', 'three.invalid']), ('ZZ', [])]:
                    out = StringIO()
                    await asyncio.gather(broker.grab(countries=[country]), handle(broker.queue, out, 'json'))
                    await broker.queue.join()
                    self.assertEqual([row['host'] for row in json.loads(out.getvalue())], expected)
                    self.assertTrue(broker.queue.empty())
                for stream in (BytesIO(), StringIO()):
                    if type(stream) is StringIO:
                        stream.close()
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^output_unavailable$'):
                        await asyncio.gather(broker.grab(limit=1), handle(broker.queue, stream, None))
                    await broker.queue.join()
                b = module.Broker()
                await b.grab()
                with patch.object(proxybroker, 'time') as clock:
                    clock.time.return_value = self.now + 301
                    out = StringIO()
                    await handle(b.queue, out, 'json')
                    self.assertEqual(out.getvalue(), '[\n\n]')
            with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
                await handle(b.queue, out, 'json')
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_bytes_against_unmodified_release_queue_writer(self):
        root = os.getenv('PROXY_WORKBENCH_TEST_PROXYBROKER_032')
        if not root:
            self.skipTest('set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to v0.3.2 local sources')
        path = Path(root) / 'proxybroker-0.3.2/proxybroker/cli.py'
        if not path.is_file():
            path = Path(root).parent / 'proxybroker/cli.py'
        if not path.is_file():
            self.skipTest('local examples have no accompanying v0.3.2 cli.py')
        source = path.read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(),
                         'cc26af298a4301dd73d6a70523204db9367090b61ce9fbc4bdc5406685b7bb50')
        # Import only the release writer and its framing helper. The release
        # module imports the network broker and an updater at module scope.
        tree = ast.parse(source)
        tree.body = [node for node in tree.body if getattr(node, 'name', '') in ('outformat', 'handle')]
        namespace = dict(contextmanager=contextmanager, json=json)
        exec(compile(tree, str(path), 'exec'), namespace)

        async def compare():
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True, legacy_output=True) as module:
                from proxybroker.cli import handle
                for fmt in (None, 'default', 'json'):
                    for country in ('DE', 'ZZ'):
                        results = []
                        for writer in (namespace['handle'], handle):
                            broker = module.Broker()
                            out = StringIO()
                            await asyncio.gather(broker.grab(countries=[country]), writer(broker.queue, out, fmt))
                            results.append(out.getvalue().encode())
                        self.assertEqual(*results)
        asyncio.run(asyncio.wait_for(compare(), 5))
