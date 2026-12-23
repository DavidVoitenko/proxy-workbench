"""Compatibility with local consumers, without a collector or network requests."""
import asyncio
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


ROOT = Path(__file__).resolve().parents[3]


class LocalConsumer(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE')))
        self.conn = self.enterContext(proxytool.Workbench(self.home)).conn
        group = db.create_collection(self.conn, 'Local', collection_id='col-owner')
        store_profile(self.conn, 'owned@2', dict(targets=[dict(url='https://service.invalid/')]), revision=2)
        now = int(time.time())
        self.addresses = self.home / 'addresses.txt'
        self.addresses.write_text(''.join(f'192.0.2.{n}:8080\n' for n in range(1, 7)), encoding='ascii')
        for n in range(1, 6):
            uri = ('https' if n == 2 else 'http') + f'://192.0.2.{n}:8080'
            endpoint = add_candidate(self.conn, uri, collection_id=group, origin='public' if n == 3 else 'manual')
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (uri, 'NL' if n == 2 else 'DE'))
            row = dict(endpoint_id=endpoint, check_passed=n != 4, min_target_reliability=1,
                       checked_at=now - 15, valid_until=now - 1 if n == 5 else now + 300 + n)
            if n == 1:
                row['latency_ms'] = 100
            store_result(self.conn, ('owned', uri, row), profile_revision=2, collection_id=group)
        self.conn.commit()
        self.source = proxybroker.PrivateCollection(self.home, group, 1, 'owned', 2)
        self.args = ['--data', self.home, '--collection', group, '--collection-revision', '1',
                     '--profile', 'owned', '--profile-revision', '2', '--confirm-owner']

    def cli(self, command, *args, error=None):
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', command, *self.args, *args]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=20, text=True)
        self.assertNotIn('PRIVATE', result.stdout + result.stderr)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertEqual(result.stdout, '')
            self.assertEqual(json.loads(result.stderr), {'error': error})
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)
        return result.stdout, result.stderr

    def test_existing_script_with_open_file_and_legacy_imports_matches_cli(self):
        script = self.home / 'reader.py'
        script.write_text("""import asyncio, sys
from proxybroker.api import Broker
from proxybroker.proxy import Proxy

async def main():
    q = asyncio.Queue()
    b = Broker(q)
    with open(sys.argv[1]) as addresses:
        await b.find(types=[('HTTP', None), 'HTTPS'], data=addresses)
    while True:
        item = await q.get()
        if item is None:
            break
        assert isinstance(item, Proxy)
        print(item)
    b.show_stats(verbose=True)

asyncio.run(main())
""", encoding='ascii')
        out, err = self.cli('run', script, self.addresses)
        self.assertFalse(err)
        lines = out.splitlines()
        self.assertEqual(lines[:-1], ['https://192.0.2.2:8080', 'http://192.0.2.1:8080'])
        self.assertEqual(json.loads(lines[-1]), dict(selected=2, by_scheme={'http': 1, 'https': 1},
                                                     by_country={'NL': 1, 'DE': 1}, with_latency=1))
        out, err = self.cli('find', '-i', self.addresses, '-p', 'HTTP', 'HTTPS', '--show-stats')
        self.assertEqual(out.splitlines(), lines[:-1])
        self.assertEqual(err.splitlines(), lines[-1:])

    def test_cli_summary_is_separate_and_counts_only_the_final_selection(self):
        out, err = self.cli('grab', '--page-size', '1', '--show-stats')
        self.assertTrue(json.loads(out)['next_cursor'])
        self.assertEqual(json.loads(err), dict(selected=1, by_scheme={'https': 1},
                                               by_country={'NL': 1}, with_latency=0))
        target = self.home / 'saved.json'
        out, err = self.cli('find', '-o', target, '--json', '-c', 'GB', '--show-stats')
        self.assertFalse(out)
        self.assertEqual(json.loads(target.read_text()), [])
        self.assertEqual(json.loads(err), dict(selected=0, by_scheme={}, by_country={}, with_latency=0))
        self.cli('grab', '--show-stats', '-o', target, error='output_exists')
        self.cli('find', '--show-stats', '--lvl', 'High', error='invalid_arguments')

    def test_stats_reuse_filters_and_errors_on_both_imports(self):
        async def run():
            opts = dict(source=self.source, confirm_owner=True)
            with proxybroker.local_proxybroker(**opts) as module, redirect_stdout(StringIO()) as out:
                for b in (module.Broker(), proxybroker.Broker(**opts)):
                    await b.grab(types={'HTTP': None}, data=BytesIO(self.addresses.read_bytes()))
                    self.assertEqual(b.queue.get_nowait().host, '192.0.2.1')
                    self.assertIsNone(b.queue.get_nowait())
                    b.show_stats(full=True)
                    await b.find(data=StringIO(''), post=False, dnsbl=None)
                    self.assertIsNone(b.queue.get_nowait())
                    b.show_stats()
                    for bad in (dict(full=1), dict(extra=True), dict(verbose=True, full=False)):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                            b.show_stats(**bad)
                    closed = StringIO()
                    closed.close()
                    for bad in (dict(types={'HTTP': 'High'}), dict(types=[['HTTP', []]]),
                                dict(types=[('HTTP', None, 'High')]), dict(post=True), dict(dnsbl=[]),
                                dict(data=closed), dict(data=BytesIO(b'192.0.2.1:8080\n\xff')),
                                dict(data=StringIO('a' * (personal.MAX_INPUT + 1)))):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^(unsupported_mode|invalid_filter)$'):
                            await b.find(**bad)
                        self.assertIsNone(b.queue.get_nowait())
                        self.assertTrue(b.queue.empty())
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^stats_unavailable$'):
                            b.show_stats()
                self.assertEqual(list(map(json.loads, out.getvalue().splitlines())), [
                    dict(selected=1, by_scheme={'http': 1}, by_country={'DE': 1}, with_latency=1),
                    dict(selected=0)] * 2)
        asyncio.run(run())

    def test_temporary_imports_clean_up_on_failure_and_refuse_collision(self):
        def scope():
            return proxybroker.local_proxybroker(source=self.source, confirm_owner=True)

        with patch.dict(sys.modules, {'proxybroker.proxy': object()}):
            with self.assertRaisesRegex(proxybroker.BrokerError, '^module_in_use$'), scope():
                self.fail('unexpected import')
        with self.assertRaisesRegex(RuntimeError, 'exit'), scope() as module:
            from proxybroker.api import Broker
            from proxybroker.proxy import Proxy
            self.assertIs(Broker, module.Broker)
            self.assertIs(Proxy, module.Proxy)
            raise RuntimeError('exit')
        for name in ('proxybroker', 'proxybroker.api', 'proxybroker.proxy'):
            self.assertNotIn(name, sys.modules)
