"""Use saved 0.3.2 text reports as local address filters only."""
import asyncio
import json
from types import SimpleNamespace
import unittest

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker231 as release, test_broker_match185 as collection
from tests.project import test_brokercli210 as commands
from tests.integrations.proxybroker import test_proxybroker183 as files


class SavedReport(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = commands.QueuePrefix.cli

    def test_release_loader_and_both_imports_take_only_the_address(self):
        parser, load = release.release_reader()
        report = self.home / 'saved.txt'
        report.write_text('<Proxy -- 0.00s [] 192.0.2.2:8080>\r\n'
                          '<Proxy NL 9.00s [SOCKS5] 192.0.2.1:8080>\r\n'
                          '<Proxy DE 0.08s [HTTP, HTTPS] 192.0.2.1:8080>', encoding='ascii')

        async def run():
            addresses = set()

            async def record(item, check):
                addresses.add(item)

            sink = SimpleNamespace(_handle=record, _on_check=asyncio.Queue(), _done=lambda: None)
            args = parser.parse_args(['find', '--types', 'HTTP', '--data', str(report)])
            with args.data:
                await load(sink, args.data)
            self.assertEqual(addresses, {('192.0.2.1', '8080'), ('192.0.2.2', '8080')})
            opts = dict(source=self.source, confirm_owner=True)
            with proxybroker.local_proxybroker(**opts) as module:
                for broker in (module.Broker(), proxybroker.Broker(**opts)):
                    with report.open('rb') as reader:
                        await broker.find(data=reader, types=['HTTP'])
                        self.assertFalse(reader.closed)
                    got = set()
                    while (item := broker.queue.get_nowait()) is not None:
                        got.add((item.host, str(item.port)))
                    self.assertEqual(got, addresses)
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_legacy_output_back_into_cli_and_script_requires_current_evidence(self):
        before = list(self.conn.iterdump())
        report = self.home / 'saved.txt'
        self.cli('find', *self.options, '--types', 'HTTP', 'HTTPS', '-s', '--legacy-output', '-o', report)
        self.assertEqual(self.cli('grab', *self.options, '-i', report, '-c', 'NL', '-f', 'txt'),
                         ('192.0.2.2:8080\n', ''))
        script = self.home / 'report.py'
        script.write_text('from proxybroker.cli import cli\ncli()\n')
        rows = ''.join(f'<Proxy NL 0.01s [HTTP, HTTPS] 192.0.2.{i}:8080>\n' for i in (1, 2, 3, 6, 7, 99))
        out, err = self.cli('run', *self.options, script, 'find', '--types', 'HTTP', 'HTTPS', '-s',
                            '--data', '-', '-c', 'DE', '-f', 'json', data=rows)
        self.assertEqual(err, '')
        item, = json.loads(out)
        self.assertEqual((item['host'], item['geo']['country']['code']), ('192.0.2.1', 'DE'))
        self.assertNotEqual(item['avg_resp_time'], 0.01)
        self.assertEqual(before, list(self.conn.iterdump()))


class FileReport(unittest.TestCase):
    setUp = files.AddressSelection.setUp
    cli = files.AddressSelection.cli

    def test_fresh_ipv6_expiry_and_page_equivalence_to_plain_pairs(self):
        self.selection.write_text('<Proxy ? ? [SOCKS5H] [2001:db8::1]:1080>\n'
                                  '<Proxy DE 0.01s [HTTP] 192.0.2.3:8080>\n'
                                  '<Proxy DE 0.11s [HTTP] 192.0.2.1:8080>\n')
        args = ['find', '--file', self.file, '--data', self.selection, '--page-size', '1']
        page = json.loads(self.cli(*args))
        self.assertEqual([p['scheme'] for p in page['items']], ['http'])
        self.selection.write_text('192.0.2.1:8080\n[2001:db8::1]:1080\n192.0.2.3:8080\n')
        tail = json.loads(self.cli('grab', '--file', self.file, '-i', self.selection,
                                   '--page-size', '10', '--cursor', page['next_cursor']))
        self.assertEqual([p['scheme'] for p in tail['items']], ['https', 'socks5h'])
        self.assertIsNone(tail['next_cursor'])

    def test_invalid_tail_aborts_whole_report_before_saving(self):
        target = self.home / 'PRIVATE-output'
        valid = '<Proxy DE 0.01s [HTTP] 192.0.2.1:8080>'
        for bad in ('prefix ' + valid, valid + ' other:80', valid[:-1], valid.replace('HTTP', 'HTTP: Elite'),
                    valid.replace('HTTP', 'HTTP, HTTP'), valid.replace('HTTP', 'PRIVATE'),
                    valid.replace('192', 'https://192'), valid.replace('192', 'user:PRIVATE@192'),
                    valid.replace('8080', '99999'), valid.replace('0.01s', 'NaN')):
            with self.subTest(bad=bad):
                self.selection.write_text(valid + '\n' + bad + '\n')
                self.cli('grab', '--file', self.file, '-i', self.selection, '-o', target, error='invalid_filter')
                self.assertFalse(target.exists())
