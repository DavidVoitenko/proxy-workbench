"""Reuse the annotated lines printed by ProxyBroker 0.3.2, never their claims."""
import asyncio
import io
from types import SimpleNamespace
import unittest

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker231 as release
from tests.proxies.checks import test_broker241 as levels
from tests.project import test_brokercli210 as commands
from tests.integrations.proxybroker import test_livebroker215 as examples, test_proxybroker183 as files


class AnnotatedReport(unittest.TestCase):
    setUp = files.AddressSelection.setUp
    cli = files.AddressSelection.cli
    line = '<Proxy CH 9.42s [HTTP: High, HTTPS, SOCKS4, SOCKS5, CONNECT:80, CONNECT:25] 192.0.2.1:8080>'

    def test_release_command_and_unchanged_basic_script(self):
        parser, load = release.release_reader()
        self.selection.write_text(self.line + '\n', encoding='ascii')
        args = ['find', '--types', 'HTTP', 'HTTPS', '--data', str(self.selection)]
        expected = set()

        async def record(pair, check):
            expected.add(pair)

        sink = SimpleNamespace(_handle=record, _on_check=asyncio.Queue(), _done=lambda: None)
        with parser.parse_args(args).data as data:
            asyncio.run(load(sink, data))
        self.assertEqual(expected, {('192.0.2.1', '8080')})
        result = self.cli(*args, '--file', self.file, '-f', 'txt')
        self.assertEqual(set(result.splitlines()), {f'{host}:{port}' for host, port in expected})

        script = self.home / 'basic.py'
        script.write_bytes(examples.example('basic.py'))
        out, err = commands.QueuePrefix.cli(self, 'run', '--file', self.file, '--confirm-owner',
                                            '--legacy-output', '-i', self.selection, script)
        self.assertEqual(err, '')
        self.assertEqual(out.splitlines(), ['Found proxy: <Proxy DE 0.12s [HTTP] 192.0.2.1:8080>',
                                            'Found proxy: <Proxy DE 0.07s [HTTPS] 192.0.2.1:8080>'])

    def test_fresh_file_and_queues_ignore_old_protocol_country_level_and_timing(self):
        report = self.line + '\r\n<Proxy DE 0.01s [HTTP: Transparent] 192.0.2.3:8080>\r\n'
        self.selection.write_text(report, encoding='ascii')
        args = ['--file', self.file, '--provider', self.selection]
        self.assertEqual(self.cli('grab', *args, '-c', 'DE', '--max-latency', '100'), self.rows[1]['proxy'] + '\n')
        self.assertEqual(self.cli('find', *args, '-p', 'SOCKS5'), '')

        async def run():
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=True) as module:
                for broker in (proxybroker.Broker(file=self.file), module.Broker()):
                    await broker.grab(data=io.StringIO(report))
                    for name in ('HTTP', 'HTTPS'):
                        row = broker.queue.get_nowait()
                        self.assertEqual((row.types, row.geo.code), ({name: None}, 'DE'))
                    self.assertIsNone(broker.queue.get_nowait())
                    self.assertTrue(broker.queue.empty())
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_invalid_tail_rejects_entire_file_even_with_limit(self):
        target = self.home / 'PRIVATE-output'
        for label in ('HTTP: Elite', 'HTTP: high', 'HTTP:High', 'HTTP: ', 'HTTP: High, HTTP',
                      'HTTP: High, HTTP: Anonymous', 'HTTPS: High', 'CONNECT: 80', 'CONNECT:443',
                      'SOCKS4, SOCKS4', 'CONNECT:25, CONNECT:25', 'HTTP: PRIVATE'):
            with self.subTest(label=label):
                self.selection.write_text(self.line + f'\n<Proxy DE 0.10s [{label}] 192.0.2.2:8080>\n')
                self.cli('find', '--file', self.file, '--data', self.selection, '-l', '1', '-o', target,
                         error='invalid_filter')
                self.assertFalse(target.exists())


class MeasuredLevels(unittest.TestCase):
    setUp = levels.SavedLevels.setUp
    add = levels.SavedLevels.add
    judge = levels.SavedLevels.judge
    cli = levels.SavedLevels.cli

    def test_saved_text_roundtrip_rechecks_current_judge_in_cli_and_python(self):
        before = list(self.conn.iterdump())
        saved = self.home / 'levels.txt'
        args = ['find', *self.flags, 'HTTPS', '-s', '--legacy-output']
        self.cli(*args, '--lvl', 'Anonymous', '-o', saved)
        line = '<Proxy NL 0.10s [HTTP: Anonymous, HTTPS] 192.0.2.2:8080>\n'
        self.assertEqual(saved.read_text(), line)
        self.assertEqual(self.cli(*args, '--lvl', 'Anonymous', '-i', saved), (line, ''))
        forged = line.replace('Anonymous', 'High')
        self.assertEqual(self.cli(*args, '--lvl', 'High', '-i', '-', data=forged), ('', ''))

        async def run():
            with proxybroker.local_proxybroker(**self.opts, data=forged) as module:
                for broker in (proxybroker.Broker(**self.opts), module.Broker()):
                    await broker.find(types=[('HTTP', 'High')], data=forged)
                    self.assertIsNone(broker.queue.get_nowait())
                    await broker.find(types=[('HTTP', 'Anonymous')], data=forged)
                    self.assertEqual(broker.queue.get_nowait().types, {'HTTP': 'Anonymous'})
                    self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(asyncio.wait_for(run(), 5))
        self.assertEqual(before, list(self.conn.iterdump()))
