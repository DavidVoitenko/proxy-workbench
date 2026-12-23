"""Parallel, checkpointed site checks through loopback-only HTTPS CONNECT tunnels."""
import asyncio
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair, ipv6_pair_checkpoint as progress
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.vpn.ssh import port_saved as ssh_port_saved
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.own import test_ipv6218 as site, test_ipv6225 as resume
from tests.sites import test_ipv6_pair197 as paired


class ParallelSite(unittest.TestCase):
    setUp = resume.ResumeSite.setUp
    _serve = resume.ResumeSite._serve
    args = resume.ResumeSite.args
    cli = resume.ResumeSite.cli
    private = resume.ResumeSite.private

    def select(self, *servers):
        self.input.write_text(''.join(f'http://hidden-{i}:hidden-password@proxy.invalid:{s.server_port}\n'
                                      for i, s in enumerate(servers)))

    def start(self, expected, workers=2):
        return self.cli(expected, argv=self.args('--checkpoint') + ['--workers', str(workers)])

    def test_overlapping_lines_keep_separate_tls_evidence_and_one_dispatch_clock(self):
        slow = self._serve([(200, site.ECHO), (404, b'')])
        fast = self._serve([(200, b'proxy-workbench/peer-family/1 ipv4\n'), (200, b'ok')])
        last = self._serve([(200, site.ECHO), (200, b'ok')])
        self.select(slow, fast, last)
        release = threading.Event()
        overlap, starts, arrivals = [], [], []
        get, dispatch = tls._EchoHandler.do_GET, progress._CheckpointRun.dispatched

        def hold(handler):
            arrivals.append((handler.server, handler.path))
            if handler.server is slow and handler.path == '/ip':
                overlap.append(release.wait(4))
            if handler.server is last and handler.path == '/ip':
                release.set()
            get(handler)

        def record(limiter):
            if asyncio.current_task() not in limiter.started:
                starts.append(time.perf_counter())
            dispatch(limiter)

        with patch.object(tls._EchoHandler, 'do_GET', hold), patch.object(progress._CheckpointRun, 'dispatched', record):
            report = self.start(1)
        self.assertEqual(overlap, [True])
        self.assertEqual(arrivals[:4], [(slow, '/ip'), (fast, '/ip'), (fast, '/health'), (last, '/ip')])
        self.assertEqual(len(starts), 6)
        self.assertTrue(all(b - a >= 0.245 for a, b in zip(starts, starts[1:])))
        self.assertEqual(report['matching_lines'], dict(exit_ipv4=[2], exit_ipv6=[1, 3],
                                                        target_ipv6=[2, 3], both_ipv6=[3]))
        self.assertEqual(report['limits']['workers'], 2)
        self.assertEqual(report['progress']['remaining'], 0)
        self.assertEqual(self.sni, ['echo.example.test'] * 6)
        for server in slow, fast, last:
            self.assertEqual([d for d, _ in server.tunnels], [f'[{paired.IP}]:8443', f'[{site.IP}]:8443'])
            self.assertEqual([path for path, _ in server.requests], ['/ip', '/health'])
        self.lookup.reset_mock()
        self.assertEqual(self.cli(1)['rows'], report['rows'])
        self.lookup.assert_not_called()
        self.private(self.path.read_text())

    def test_overlapping_429s_preserve_longest_pause_and_stop_paced_waiters(self):
        first, second = [self._serve([(429, b''), (200, b'ok')]) for _ in range(2)]
        later = self._serve([(200, site.ECHO), (200, b'ok')])
        self.select(first, second, later)
        release = threading.Event()
        waiting = threading.Event()
        both_dispatched = asyncio.Event()
        outgoing, paused_waiter = set(), []
        get = tls._EchoHandler.end_headers
        dispatch = progress._CheckpointRun.dispatched
        wait = progress._CheckpointRun._wait_until_ready
        single = personal_check._single

        def retry(handler):
            if handler.server is first:
                release.wait(4)
                handler.send_header('Retry-After', '180')
            elif handler.server is second:
                paused_waiter.append(waiting.wait(4))
                handler.send_header('Retry-After', '120')
                release.set()
            get(handler)

        def record(limiter):
            dispatch(limiter)
            outgoing.add(limiter.slots[asyncio.current_task()][0]['line'])
            if outgoing == {1, 2}:
                # The third worker must still be paced when a response arrives.
                # Give that synthetic wait a deadline beyond the fixture's reply
                # window rather than racing the actual 250 ms spacing.
                limiter.next = max(limiter.next, time.perf_counter() + 10)
                both_dispatched.set()

        async def hold_third(store, access, endpoint, config, limiter, *args, **kwargs):
            if endpoint.port == later.server_port:
                await both_dispatched.wait()
            return await single(store, access, endpoint, config, limiter, *args, **kwargs)

        async def observe(limiter, budget):
            if limiter.slots[asyncio.current_task()][0]['line'] == 3:
                waiting.set()
            await wait(limiter, budget)

        start = time.time()
        with patch.object(tls._EchoHandler, 'end_headers', retry), \
                patch.object(progress._CheckpointRun, 'dispatched', record), \
                patch.object(progress._CheckpointRun, '_wait_until_ready', observe), \
                patch.object(personal_check, '_single', hold_third):
            report = self.start(3, workers=3)
        self.assertEqual(paused_waiter, [True])
        self.assertEqual(report['stop_reason'], 'RATE_LIMITED')
        self.assertGreaterEqual(report['progress']['retry_at'], start + 180)
        self.assertEqual(report['progress']['remaining'], 4)
        self.assertEqual([r['echo'].get('http_status') for r in report['rows']], [429, 429, None])
        self.assertFalse(later.tunnels)
        self.lookup.reset_mock()
        self.assertEqual(self.cli(3)['stop_reason'], 'retry_after')
        self.assertEqual(self.cli(2, argv=self.args() + ['--workers', '1'])['error'], 'checkpoint_workers_changed')
        self.lookup.assert_not_called()
        with patch.object(time, 'time', return_value=time.time() + 185):
            resumed = self.cli(3)
        self.assertEqual(resumed['limits']['requests'], 4)
        self.assertEqual(resumed['progress']['reused'], 2)
        self.assertEqual(resumed['matching_lines']['both_ipv6'], [3])
        for server in first, second, later:
            self.assertEqual([path for path, _ in server.requests], ['/ip', '/health'])

    def test_deadline_does_not_replay_a_dispatched_get_without_a_saved_reply(self):
        slow, fast = [self._serve([(200, site.ECHO), (200, b'ok')]) for _ in range(2)]
        self.select(slow, fast)
        single = personal_check._single

        async def interrupt(store, access, endpoint, config, *args, **kwargs):
            result = await single(store, access, endpoint, config, *args, **kwargs)
            if endpoint.port == slow.server_port and config['exit_lookup']:
                await asyncio.Event().wait()
            return result

        with patch.object(ipv6_pair, 'DEADLINE', 1.5), patch.object(personal_check, '_single', interrupt):
            first = self.start(3)
        self.assertEqual(first['stop_reason'], 'deadline')
        self.assertEqual(first['progress']['remaining'], 1)
        self.assertEqual(first['progress']['unconfirmed'], 1)
        self.assertEqual(first['matching_lines']['both_ipv6'], [2])
        resumed = self.cli(3)
        self.assertEqual(resumed['limits']['requests'], 1)
        self.assertEqual(resumed['rows'][0]['echo']['status'], 'unconfirmed')
        self.assertEqual(resumed['matching_lines']['both_ipv6'], [2])
        self.assertEqual(resumed['matching_lines']['target_ipv6'], [1, 2])
        self.assertEqual(resumed['progress']['remaining'], 0)
        self.assertEqual([p for p, _ in slow.requests], ['/ip', '/health'])
        self.assertEqual([p for p, _ in fast.requests], ['/ip', '/health'])

    def test_bad_limits_and_storage_error_prevent_dispatch(self):
        server = self._serve([(200, site.ECHO), (200, b'ok')])
        self.select(server)
        for workers in (0, 5, 'two'):
            self.assertEqual(self.start(2, workers)['error'], 'invalid_arguments')
        argv = self.args('--checkpoint')
        del argv[argv.index('--checkpoint'):argv.index('--checkpoint') + 2]
        self.assertEqual(self.cli(2, argv=argv + ['--workers', '2'])['error'], 'checkpoint_required')
        self.lookup.assert_not_called()
        write = ssh_port_saved.write_private

        def fail(path, rows):
            if path.exists():
                raise progress.VpnError('ssh_storage')
            write(path, rows)

        with patch.object(ssh_port_saved, 'write_private', fail):
            self.assertEqual(self.start(2)['error'], 'checkpoint_storage')
        self.assertFalse(server.tunnels)
        self.assertEqual(self.cli(0)['matching_lines']['both_ipv6'], [1])
