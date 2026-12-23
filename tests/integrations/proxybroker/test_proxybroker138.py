"""One local, synthetic Fresh download. No provider, DNS or listener."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.support.offline_guard import offline_network


class BrokerTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.root / 'PRIVATE-fresh.json'
        self.now = int(time.time())
        row = dict(proxy='http://192.0.2.1:8000', country='DE', checked_at=self.now - 10,
                   valid_until=self.now + 300, latency_ms=125, min_target_reliability=1)
        self.rows = [
            dict(row, proxy='http://expired.invalid:8080', valid_until=self.now),
            dict(row, proxy='https://future.invalid:8000', checked_at=self.now + 100),
            dict(row, proxy='http://old.invalid:8080', checked_at=self.now - 900),
            dict(row, proxy='http://unknown.invalid:8080', min_target_reliability=None),
            dict(row, proxy='http://failed.invalid:8080', min_target_reliability=0),
            row, row.copy(),
            dict(row, proxy='socks5h://[2001:db8::1]:1080', country='NL'),
            dict(row, proxy='https://owner.invalid:8443', country='DE'),
        ]
        self.file.write_text(exportsvc.render_current_results(self.rows, 'json'), encoding='utf-8')

    def cli(self, *args, error=None):
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.proxybroker', *args],
                              capture_output=True, timeout=15, cwd=Path(__file__).resolve().parents[3])
        self.assertEqual(proc.returncode, 2 if error else 0)
        if error:
            self.assertEqual(proc.stdout, b'')
            self.assertEqual(json.loads(proc.stderr), {'error': error})
        else:
            self.assertEqual(proc.stderr, b'')
        self.assertNotIn(b'PRIVATE', proc.stdout + proc.stderr)
        return proc.stdout.decode().replace('\r\n', '\n')

    def test_find_and_grab_use_the_same_verified_subset_and_queue_marker(self):
        async def collect():
            queue = asyncio.Queue(maxsize=1)
            broker = proxybroker.Broker(queue, file=self.file)
            for method in (broker.find, broker.grab):
                producer = asyncio.create_task(method(types=['HTTP', 'HTTPS'], countries=['de'], limit=2))
                first = await queue.get()
                second = await queue.get()
                self.assertIsNone(await queue.get())
                await producer
                self.assertEqual((first.host, first.port, first.geo.code), ('192.0.2.1', 8000, 'DE'))
                self.assertEqual(first.types, {'HTTP': None})
                self.assertEqual(first.avg_resp_time, 0.125)
                self.assertEqual(str(second), 'https://owner.invalid:8443')
                self.assertTrue(queue.empty())
            await broker.grab(types='SOCKS5')
            self.assertIsNone(await queue.get())

        asyncio.run(asyncio.wait_for(collect(), 5))

    def test_legacy_filter_spelling_limit_and_json(self):
        self.assertEqual(self.cli('find', '--file', self.file, '--types', 'HTTP', 'HTTPS',
                                  '--countries', 'de', '--limit', '1'), 'http://192.0.2.1:8000\n')
        rows = json.loads(self.cli('grab', '--file', self.file, '-p', 'SOCKS5H', '-c', 'NL', '-l', '1', '--json'))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['host'], rows[0]['port'], rows[0]['country']), ('2001:db8::1', 1080, 'NL'))
        self.assertEqual(self.cli('find', '--file', self.file, '-p', 'SOCKS5H'), 'socks5h://[2001:db8::1]:1080\n')
        self.assertEqual(json.loads(self.cli('grab', '--file', self.file, '--format', 'json', '-c', 'GB')), [])
        self.cli('serve', '--file', self.file, error='invalid_arguments')
        self.cli('find', '--providers', 'PRIVATE', error='invalid_arguments')

    def test_resume_saved_queue_across_processes(self):
        opts = ('--file', self.file, '--page-size', '1', '-p', 'HTTP', 'HTTPS', '-c', 'DE')
        first = json.loads(self.cli('find', *opts))
        self.assertEqual([row['host'] for row in first['items']], ['192.0.2.1'])
        token = first['next_cursor']
        self.assertRegex(token, r'^q1[0-9a-f]{84}$')
        last = json.loads(self.cli('grab', '--file', self.file, '--page-size', '10', '--cursor', token,
                                   '-p', 'https', 'http', '-c', 'de', '--json'))
        self.assertEqual([row['host'] for row in last['items']], ['owner.invalid'])
        self.assertIsNone(last['next_cursor'])
        changed = token[:-1] + ('1' if token[-1] == '0' else '0')
        self.cli('find', *opts, '--cursor', changed, error='invalid_cursor')
        self.cli('grab', *opts[:-1], 'NL', '--cursor', token, error='invalid_cursor')
        # A byte change outside the selected records still invalidates the cursor.
        self.file.write_bytes(self.file.read_bytes() + b' ')
        self.cli('find', *opts, '--cursor', token, error='invalid_cursor')

    def test_resume_skips_expiry_without_shifting_or_promoting_duplicates(self):
        first = self.rows[5]
        rows = [dict(first, valid_until=self.now + 1), dict(first, proxy='http://stale.invalid:80',
                                                           checked_at=self.now - 899),
                self.rows[1], first, self.rows[-1]]
        self.file.write_text(json.dumps(rows), encoding='utf-8')

        async def collect():
            queue = asyncio.Queue()
            broker = proxybroker.Broker(queue, file=self.file)
            with patch.object(proxybroker, 'time') as clock:
                clock.time.return_value = self.now
                token = await broker.find(page_size=1)
                self.assertIsInstance(token, str)
                self.assertEqual(queue.get_nowait().host, '192.0.2.1')
                self.assertIsNone(queue.get_nowait())
                clock.time.return_value += 110
                self.assertIsNone(await broker.grab(page_size=2, cursor=token))
                self.assertEqual(queue.get_nowait().host, 'owner.invalid')
                self.assertIsNone(queue.get_nowait())
                clock.time.return_value = self.now + 300
                self.assertIsNone(await broker.find(page_size=1, cursor=token))
                self.assertIsNone(queue.get_nowait())
                for kwargs, error in ((dict(page_size=101), 'invalid_page_size'),
                                      (dict(page_size=True), 'invalid_page_size'),
                                      (dict(page_size=1, limit=1), 'invalid_page_size'),
                                      (dict(cursor=token), 'invalid_cursor'),
                                      (dict(cursor='PRIVATE', page_size=1), 'invalid_cursor')):
                    with self.assertRaisesRegex(proxybroker.BrokerError, f'^{error}$'):
                        await broker.grab(**kwargs)
                    self.assertIsNone(queue.get_nowait())
                self.assertTrue(queue.empty())

        asyncio.run(collect())

    def test_malformed_or_secret_rows_are_refused_before_any_output(self):
        first = self.rows[5]
        for edit in (dict(proxy='http://user:PRIVATE@owner.invalid:8080'), dict(password='PRIVATE'),
                     dict(proxy='https://owner.invalid:8080/?token=PRIVATE'), dict(checked_at=True),
                     dict(valid_until=None), dict(latency_ms=float('inf')), dict(min_target_reliability=2)):
            self.file.write_text(json.dumps([first, dict(first, **edit)]), encoding='utf-8')
            with self.subTest(field=next(iter(edit))):
                self.cli('grab', '--file', self.file, '-l', '1', error='invalid_results')

        async def invalid():
            queue = asyncio.Queue()
            self.file.write_text('[{"proxy":"PRIVATE","proxy":"PRIVATE"}]', encoding='utf-8')
            with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_results$'):
                await proxybroker.Broker(queue, file=self.file).find()
            self.assertIsNone(queue.get_nowait())
            self.assertTrue(queue.empty())

        asyncio.run(invalid())

    def test_no_default_source_and_no_untrusted_path_or_partial_filters(self):
        self.cli('find', error='invalid_arguments')
        self.cli('grab', '--file', 'https://PRIVATE.invalid/list', error='invalid_file')
        self.cli('find', '--file', self.file, '--types', 'HTTP', 'PRIVATE', error='invalid_filter')
        self.cli('find', '--file', self.file, '--limit', '-1', error='invalid_limit')
        link = self.root / 'PRIVATE-link'
        try:
            link.symlink_to(self.file)
        except OSError:
            return
        self.cli('find', '--file', link, error='invalid_file')

    def test_queue_rechecks_freshness_after_a_slow_consumer(self):
        async def collect():
            queue = asyncio.Queue()
            broker = proxybroker.Broker(queue, file=self.file)
            current = self.now
            put = queue.put

            async def delay(value):
                nonlocal current
                await put(value)
                current += 400

            with patch.object(queue, 'put', delay), patch.object(proxybroker, 'time') as clock:
                clock.time.side_effect = lambda: current
                await broker.find()
            self.assertEqual(str(queue.get_nowait()), 'http://192.0.2.1:8000')
            self.assertIsNone(queue.get_nowait())
            self.assertTrue(queue.empty())

        asyncio.run(collect())
