"""Memory admission on synthetic collections and direct inputs, without network I/O."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.base import memory_limits
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import database
from tests.support.workbench_support import add_candidates


MIB = 1024 * 1024


class HeadroomTests(unittest.TestCase):
    def linux(self, files, soft=-1):
        resource = Mock(RLIM_INFINITY=-1, getrlimit=Mock(return_value=(soft, -1)))
        with patch.dict(sys.modules, resource=resource), patch.object(sys, 'platform', 'linux'), \
                patch.object(memory_limits, '_read', lambda path: files.get(path.as_posix(), '')):
            return memory_limits.available_memory_bytes()

    def test_linux_tightest_of_host_process_and_cgroup_ancestors(self):
        files = {
            '/proc/meminfo': 'MemFree: 10 kB\nMemAvailable:  524288 kB\n',
            '/proc/self/status': 'VmSize:\t65536 kB\n',
            '/proc/self/cgroup': '0::/parent/child\n',
            '/sys/fs/cgroup/parent/child/memory.max': 'max\n',
            '/sys/fs/cgroup/parent/memory.max': str(512 * MIB),
            '/sys/fs/cgroup/parent/memory.current': str(256 * MIB),
        }
        self.assertEqual(self.linux(files), 256 * MIB)
        self.assertEqual(self.linux(files, soft=128 * MIB), 64 * MIB)
        files['/sys/fs/cgroup/parent/memory.current'] = str(513 * MIB)
        self.assertEqual(self.linux(files), 0)
        files['/sys/fs/cgroup/parent/memory.current'] = 'unreadable'
        self.assertEqual(self.linux(files), 512 * MIB)
        self.assertIsNone(self.linux({}))

    def test_macos_uses_reported_page_size_and_handles_missing_stats(self):
        memory_limits._mac_snapshot.cache_clear()
        self.addCleanup(memory_limits._mac_snapshot.cache_clear)
        output = ('Mach Virtual Memory Statistics: (page size of 16384 bytes)\n'
                  'Pages free:  100.\nPages active: 500.\nPages inactive:  200.\n')
        with patch.object(sys, 'platform', 'darwin'), \
                patch.object(memory_limits.time, 'monotonic', side_effect=[1.1, 1.8, 2, 3]), \
                patch.object(memory_limits.subprocess, 'check_output', side_effect=[output, '', OSError()]) as read:
            self.assertEqual(memory_limits.available_memory_bytes(), 300 * 16384)
            self.assertEqual(memory_limits.available_memory_bytes(), 300 * 16384)
            self.assertIsNone(memory_limits.available_memory_bytes())
            self.assertIsNone(memory_limits.available_memory_bytes())
            self.assertEqual(read.call_count, 3)


class MemoryBudgetTests(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.enterContext(patch.object(p, 'snapshot_network', return_value='test'))
        self.fds = self.enterContext(patch.object(p, 'open_fd_budget', return_value=100_000))
        self.available = self.enterContext(patch.object(memory_limits, 'available_memory_bytes', return_value=64 * MIB))

    def test_workers_fd_and_ram_caps_are_all_upper_bounds(self):
        def limits(workers, body):
            return p._check_budgets(dict(max_bytes=body), workers, source_bytes=50, max_bytes=70,
                                    max_requests=9, deadline_s=8)

        budgets = limits(512, 8 * MIB)
        self.assertEqual((budgets.worker_ceiling(), budgets.max_queue_items), (2, 64))
        self.assertEqual((budgets.max_source_bytes, budgets.max_bytes, budgets.max_requests, budgets.deadline_s),
                         (50, 70, 9, 8))
        self.assertEqual(limits(12, MIB).worker_ceiling(), 12)
        self.available.return_value = 0
        self.assertEqual(limits(512, 8 * MIB).worker_ceiling(), 1)
        for free in (None, 8 * 1024 * MIB):
            self.available.return_value = free
            self.assertEqual(limits(512, MIB).worker_ceiling(), 512)
            self.assertEqual(limits(512, 8 * MIB).worker_ceiling(), 128)
        self.fds.return_value = 3 * p.FDS_PER_REQUEST
        self.assertEqual(limits(512, MIB).worker_ceiling(), 3)

    @staticmethod
    async def probe(proxy, config, limiter):
        await asyncio.sleep(0)
        sample = dict(target=0, attempt=1, ok=True, status=200, ms=5, bytes=2)
        return p.summarize(proxy, [sample], config)

    def test_collection_drains_multiple_pages_at_reduced_concurrency(self):
        with database(0) as (conn, _):
            add_candidates(conn, [f'http://item-{i}.invalid:8080' for i in range(160)])
            conn.commit()
            config = dict(targets=[dict(url='https://service.invalid/')], attempts=1, max_bytes=8 * MIB)
            state = {}
            asyncio.run(p.scan(conn, config, workers=128, rate=0, progress=False, probe=self.probe, run_state=state))
            self.assertEqual((state['checked'], state['passed'], state['pending']), (160, 160, 0))
            self.assertEqual((state['workers'], state['peak_inflight']), (2, 2))
            self.available.assert_called_once()

    def test_direct_command_uses_the_same_limit(self):
        out = io.StringIO()
        items = [f'http://192.0.2.{i}:8080' for i in range(1, 21)]
        with tempfile.TemporaryDirectory() as root, patch.object(p, 'check_proxy', self.probe), \
                redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = __main__.main(['test', *items, '--url', 'https://service.invalid/', '--max-bytes', str(8 * MIB),
                                  '--workers', '16', '--attempts', '1', '--rate', '0', '--allow-private-endpoints',
                                  '--json', '--data', str(Path(root) / 'data')])
        self.assertEqual(code, 0, out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual((report['checked'], report['passed'], report['peak_inflight']), (20, 20, 2))
        self.available.assert_called_once()
