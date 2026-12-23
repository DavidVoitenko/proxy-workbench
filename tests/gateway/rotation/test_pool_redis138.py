"""Private, temporary Redis only. No TCP, persistent store or real proxy."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.gateway.rotation import pool_redis as redis
from tests.support.offline_guard import offline_network


BIN = next((Path(p) for p in ('/opt/homebrew/bin', '/usr/bin', '/usr/local/bin')
            if all((Path(p) / name).is_file() for name in ('redis-server', 'redis-cli'))), None)
KEY = 'pwb:fixture'


def row(port=8080):
    return dict(proxy=f'192.0.2.1:{port}', https=True, region='DE', source='workbench',
                check_count=1, fail_count=0, last_status=1, last_time='2026-12-16 12:00:00', anonymous='')


class Validation(unittest.TestCase):
    def test_bad_rows_names_and_times_fail_before_connect(self):
        with patch.object(redis.socket, 'socket', side_effect=AssertionError('unexpected connection')):
            for change in (dict(proxy='private:secret@192.0.2.1:8080'), dict(proxy='127.1:8080'),
                           dict(proxy='192.0.2.1:65536'), dict(proxy='192.0.2.1:01'),
                           dict(https=1), dict(region='hidden'), dict(source='secret'), dict(anonymous='secret'),
                           dict(check_count=True), dict(last_status=False), dict(fail_count=-1),
                           dict(last_time='2026-02-31 01:01:01'), dict(password='secret')):
                with self.assertRaisesRegex(redis.RedisError, '^invalid_row$'):
                    redis.push('/unused', KEY, [dict(row(), **change)], ttl=10)
            for name in ('pwb:', 'proxy_pool', 'pwb:key other', 'pwb:bad\r\n', 'pwb:too:many', 'pwb:' + 'x'*65):
                with self.assertRaisesRegex(redis.RedisError, '^invalid_name$'):
                    redis.push('/unused', name, [row()], ttl=10)
            for ttl in (True, 0, -1, 901, float('nan'), float('inf'), 'secret'):
                with self.assertRaisesRegex(redis.RedisError, '^invalid_ttl$'):
                    redis.push('/unused', KEY, [row()], ttl=ttl)
            for rows in ([row(), row()], [row()] * 1001, None):
                with self.assertRaises(redis.RedisError):
                    redis.push('/unused', KEY, rows, ttl=10)


@unittest.skipUnless(os.name == 'posix' and BIN, 'Redis 7+ server and CLI required')
class RedisSnapshot(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp', prefix='pwb-redis-')))
        self.path = self.home / 'r.sock'
        self.env = {'HOME': str(self.home), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}
        server = subprocess.Popen([str(BIN / 'redis-server'), '--port', '0', '--save', '', '--appendonly', 'no',
                                   '--unixsocket', str(self.path), '--unixsocketperm', '700',
                                   '--dir', str(self.home), '--databases', '1', '--daemonize', 'no'],
                                  cwd=self.home, env=self.env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        self.addCleanup(server.wait, timeout=5)
        self.addCleanup(server.terminate)
        end = time.monotonic() + 5
        while not self.path.is_socket():
            self.assertIsNone(server.poll())
            self.assertLess(time.monotonic(), end)
            time.sleep(.02)
        self.assertEqual(self.cli('PING'), 'PONG')
        if int(self.cli('INFO', 'server').split('redis_version:')[1].split('.')[0]) < 7:
            self.skipTest('Redis 7 or later required')

    def cli(self, *args):
        return subprocess.run([str(BIN / 'redis-cli'), '-s', str(self.path), '--raw', *args], env=self.env,
                              cwd=self.home, timeout=3, stdin=subprocess.DEVNULL, capture_output=True,
                              check=True, text=True).stdout.rstrip('\n')

    def push(self, rows, ttl=30):
        return redis.push(self.path, KEY, rows, ttl=ttl)

    def test_proxy_pool_layout_replacement_ttl_and_empty_cleanup(self):
        a, b = row(), dict(row(8081), https=False, region='')
        self.assertEqual(self.push([b, a]), 2)
        self.assertEqual(self.cli('HLEN', KEY), '2')
        self.assertEqual(json.loads(self.cli('HGET', KEY, a['proxy'])), a)
        self.assertEqual(json.loads(self.cli('HGET', KEY, b['proxy'])), b)
        self.assertTrue(0 < int(self.cli('PTTL', KEY)) <= 30000)
        self.assertEqual(self.push([b]), 1)
        self.assertEqual(self.cli('HKEYS', KEY), b['proxy'])
        self.assertEqual(self.push([], ttl=0), 0)
        self.assertEqual(self.cli('EXISTS', KEY), '0')
        self.assertEqual(self.push([], ttl=0), 0)

    def test_existing_foreign_key_and_another_process_are_never_claimed(self):
        self.cli('SET', KEY, 'foreign')
        for payload in ([row()], []):
            with self.assertRaisesRegex(redis.RedisError, '^key_conflict$'):
                self.push(payload)
        self.assertEqual(self.cli('GET', KEY), 'foreign')
        self.cli('DEL', KEY)
        self.push([row()])
        with patch.object(redis, '_owned', {}):
            with self.assertRaisesRegex(redis.RedisError, '^key_conflict$'):
                self.push([row(9000)])
        self.assertEqual(self.cli('HKEYS', KEY), row()['proxy'])

    def test_changed_hash_or_expiry_stops_publish_and_clear(self):
        for i, command in enumerate((('HSET', row()['proxy'], 'foreign'),
                                     ('HSET', 'other', 'foreign'), ('PERSIST',), ('PEXPIRE', '60000'), ('DEL',))):
            with self.subTest(command=command):
                name = KEY + str(i)
                redis.push(self.path, name, [row()], ttl=30)
                self.cli(command[0], name, *command[1:])
                before = self.cli('HGETALL', name)
                for payload in ([], [row(8123)]):
                    with self.assertRaisesRegex(redis.RedisError, '^key_conflict$'):
                        redis.push(self.path, name, payload, ttl=30)
                self.assertEqual(self.cli('HGETALL', name), before)

    def test_server_refuses_an_expired_request_before_replacing_owned_hash(self):
        self.push([row()])
        send = redis._eval

        def delayed(*args):
            time.sleep(.10)
            return send(*args)

        with patch.object(redis, '_eval', side_effect=delayed):
            with self.assertRaisesRegex(redis.RedisError, '^expired$'):
                self.push([row(8123)], ttl=.05)
        self.assertEqual(self.cli('HKEYS', KEY), row()['proxy'])
        self.assertEqual(self.push([]), 0)

    def test_expired_input_never_replaces_snapshot_and_owner_expires(self):
        self.push([row()])
        with self.assertRaisesRegex(redis.RedisError, '^expired$'):
            self.push([row(8123)], ttl=.0001)
        self.assertEqual(self.cli('HKEYS', KEY), row()['proxy'])
        self.push([row()], ttl=.15)
        end = time.monotonic() + 3
        while self.cli('EXISTS', KEY) != '0':
            self.assertLess(time.monotonic(), end)
            time.sleep(.02)
        self.cli('HSET', KEY, 'unrelated', 'foreign')
        with self.assertRaisesRegex(redis.RedisError, '^key_conflict$'):
            self.push([])
        self.assertEqual(self.cli('HGET', KEY, 'unrelated'), 'foreign')

    def test_socket_and_symlink_refusals_do_not_disclose_path(self):
        link = self.home / 'secret-link'
        link.symlink_to(self.path)
        for path in (link, self.home, self.home / 'absent', 'relative', 'redis://secret'):
            with self.assertRaises(redis.RedisError) as error:
                redis.push(path, KEY, [row()], ttl=10)
            self.assertNotIn(str(path), str(error.exception))
        self.assertEqual(self.cli('EXISTS', KEY), '0')

    def test_concurrent_replacement_cannot_merge_hashes(self):
        groups = [[row(i) for i in range(base, base + 1000)] for base in (12000, 21000)]
        with ThreadPoolExecutor(max_workers=2) as threads:
            self.assertEqual(list(threads.map(self.push, groups)), [1000, 1000])
        observed = set(self.cli('HKEYS', KEY).splitlines())
        self.assertIn(observed, [{item['proxy'] for item in group} for group in groups])
        self.assertEqual(self.push([]), 0)
