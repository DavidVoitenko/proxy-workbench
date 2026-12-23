"""Public CLI test command, explicit synthetic addresses and no live sockets."""
import asyncio
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks import engine as p


ADDRESSES = [f'http://192.0.2.{i}:8080' for i in range(1, 7)]
TARGETS = ['https://one.invalid/check', 'https://two.invalid/check']


class CountedBody(httpx.AsyncByteStream):
    """Expose the bytes actually consumed, including reads stopped mid-body."""

    def __init__(self, received):
        self.received = received

    async def __aiter__(self):
        for chunk in (b'o', b'k'):
            self.received.extend(chunk)
            yield chunk


class DirectCheckLimits(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(os.umask, os.umask(0o077))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.calls = []
        self.finished = []
        self.cancelled = []
        self.received = bytearray()
        self.active = self.peak = 0

    def client(self, proxy, config):
        async def handler(request):
            self.calls.append((proxy, str(request.url)))
            self.active += 1
            self.peak = max(self.peak, self.active)
            try:
                status = await self.reply(proxy)
                self.finished.append(proxy)
                return httpx.Response(status, headers={'Content-Length': '2'}, stream=CountedBody(self.received))
            except asyncio.CancelledError:
                self.cancelled.append(proxy)
                raise
            finally:
                self.active -= 1
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

    async def reply(self, proxy):
        await asyncio.sleep(.01)  # let the other admitted requests enter the transport
        return 200

    def check_cli(self, proxies, *options, workers=4, attempts=1, targets=None):
        data = self.home / 'data'
        args = ['test', *proxies, '--data', str(data), '--rate', '0',
                '--workers', str(workers), '--attempts', str(attempts), *options]
        if targets:
            path = self.home / 'targets.json'
            path.write_text(json.dumps({'targets': [{'url': url} for url in targets]}), encoding='utf-8')
            args.extend(['--config', str(path)])
        else:
            args.extend(['--url', TARGETS[0]])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = p.main(args)
        self.assertEqual(self.active, 0)
        self.assertFalse((data / 'proxies.sqlite3').exists())
        self.stdout = out.getvalue()
        self.output = self.stdout + err.getvalue()
        self.verdicts = [line.split()[:2] for line in out.getvalue().splitlines()
                         if line.startswith(('OK ', 'FAIL '))]
        return code

    def test_worker_limit_bounds_actual_overlap_between_addresses(self):
        code = self.check_cli(ADDRESSES, workers=2)
        self.assertEqual(self.peak, 2)
        self.assertCountEqual([proxy for proxy, url in self.calls], ADDRESSES)
        self.assertEqual(code, 0, self.output)

    def test_twenty_targets_at_default_timeouts_run_every_requested_round(self):
        async def immediate(proxy):
            return 200

        self.reply = immediate
        targets = [f'https://service{i}.invalid/check' for i in range(20)]
        code = self.check_cli(ADDRESSES[:2], '--json', '--max-per-host', '2', attempts=3, targets=targets)
        report = json.loads(self.output)
        self.assertEqual((code, report['checked'], report['passed']), (0, 2, 2))
        self.assertEqual((len(self.calls), report['requests'], report['bytes']), (120, 120, 240))
        for item in report['items']:
            self.assertEqual([t['successes'] for t in item['targets']], [3] * 20)
            self.assertFalse(item['errors'])

    def test_large_plan_still_honors_the_smaller_run_budget(self):
        targets = [f'https://service{i}.invalid/check' for i in range(20)]
        code = self.check_cli(ADDRESSES, '--json', '--max-requests', '5', attempts=3, targets=targets)
        report = json.loads(self.output)
        self.assertEqual((code, report['requests'], len(self.calls)), (1, 5, 5))
        self.assertEqual((report['checked'], report['failed'], report['pending']), (0, 0, len(ADDRESSES)))
        self.assertEqual(report['stop_reason'], 'budget_exhausted')

    def test_user_timeout_outside_the_probe_limits_remains_invalid(self):
        code = self.check_cli(ADDRESSES, '--json', '--timeout', '121')
        self.assertEqual((code, json.loads(self.stdout)['error']), (2, 'INVALID_CHECK'))
        self.assertEqual(self.calls, [])

    def test_multiple_ports_share_one_host_limit(self):
        ports = [f'http://198.51.100.1:{port}' for port in range(8080, 8085)]
        code = self.check_cli(ports, '--max-per-host', '2', workers=5)
        self.assertEqual(self.peak, 2)
        self.assertCountEqual([proxy for proxy, url in self.calls], ports)
        self.assertEqual(code, 0, self.output)

    def test_single_address_can_use_two_slots_for_independent_targets(self):
        code = self.check_cli(ADDRESSES[:1], '--max-per-host', '2', '--no-fail-fast', targets=TARGETS)
        self.assertEqual(self.peak, 2)
        self.assertCountEqual(self.calls, [(ADDRESSES[0], url) for url in TARGETS])
        self.assertEqual(code, 0, self.output)

    def test_request_limit_is_shared_between_concurrent_addresses(self):
        code = self.check_cli(ADDRESSES, '--max-requests', '2')
        self.assertEqual(len(self.calls), 2)
        self.assertCountEqual([proxy for status, proxy in self.verdicts if status == 'OK'], self.finished)
        self.assertEqual(code, 1, self.output)

    def test_slow_check_keeps_its_remaining_attempts_when_a_peer_finishes(self):
        slow_started = asyncio.Event()
        fast_finished = asyncio.Event()

        async def skewed(proxy):
            if proxy == ADDRESSES[1]:
                slow_started.set()
                await asyncio.wait_for(fast_finished.wait(), 1)
                await asyncio.sleep(.01)
            else:
                await asyncio.wait_for(slow_started.wait(), 1)
                if self.finished.count(ADDRESSES[0]) == 2:
                    fast_finished.set()
            return 200

        self.reply = skewed
        code = self.check_cli(ADDRESSES, '--json', '--max-requests', '6', '--deadline', '2',
                              workers=2, attempts=3)
        report = json.loads(self.stdout)
        self.assertEqual((code, self.peak, report['requests'], report['passed']), (1, 2, 6, 2))
        self.assertEqual(Counter(self.finished), {ADDRESSES[0]: 3, ADDRESSES[1]: 3})
        self.assertEqual((report['failed'], report['pending'], report['bytes']), (0, 4, 12))

    def test_small_budget_can_fund_parallel_targets_on_two_complete_endpoints(self):
        code = self.check_cli(ADDRESSES, '--json', '--max-requests', '12', '--max-per-host', '2',
                              '--no-fail-fast', workers=6, attempts=3, targets=TARGETS)
        report = json.loads(self.stdout)
        self.assertEqual((code, self.peak, report['requests'], report['passed']), (1, 4, 12, 2))
        self.assertEqual(sorted(Counter(self.finished).values()), [6, 6])
        self.assertEqual(Counter(self.calls), {(addr, target): 3 for addr in ADDRESSES[:2] for target in TARGETS})

    def test_fast_rejection_releases_attempts_without_charging_unused_requests(self):
        async def respond(proxy):
            await asyncio.sleep(0)
            return 503 if proxy == ADDRESSES[0] else 200

        self.reply = respond
        code = self.check_cli(ADDRESSES, '--json', '--max-requests', '7', '--min-success', '1',
                              workers=6, attempts=3)
        report = json.loads(self.stdout)
        self.assertEqual((code, report['requests'], report['bytes']), (1, 7, 12))
        self.assertEqual((report['failed'], report['passed'], report['pending']), (1, 2, 3))
        self.assertEqual(sorted(Counter(self.finished).values()), [1, 3, 3])

    def test_deadline_cancels_the_active_check_without_charging_waiters(self):
        async def delayed(proxy):
            await asyncio.sleep(2)
            return 200

        self.reply = delayed
        code = self.check_cli(ADDRESSES, '--json', '--max-requests', '3', '--deadline', '.15',
                              workers=6, attempts=3)
        report = json.loads(self.stdout)
        self.assertEqual((code, report['stop_reason']), (1, 'deadline_exceeded'))
        self.assertEqual((report['requests'], len(self.calls), len(self.cancelled)), (1, 1, 1))
        self.assertEqual((report['failed'], report['pending']), (0, 6))

    def test_enough_budget_for_the_full_queue_preserves_worker_parallelism(self):
        code = self.check_cli(ADDRESSES, '--json', '--max-requests', '18', workers=6, attempts=3)
        report = json.loads(self.stdout)
        self.assertEqual((code, self.peak, report['requests'], report['passed']), (0, 6, 18, 6))

    def test_one_success_before_request_limit_is_not_a_completed_check(self):
        code = self.check_cli(ADDRESSES[:1], '--max-requests', '1', '--no-fail-fast', attempts=2)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.finished, ADDRESSES[:1])
        self.assertNotIn(['OK', ADDRESSES[0]], self.verdicts, self.output)
        self.assertEqual(code, 1, self.output)

    def test_run_byte_limit_stops_inside_the_second_body(self):
        code = self.check_cli(ADDRESSES[:1], '--run-max-bytes', '3', '--no-fail-fast', attempts=3)
        self.assertEqual(self.received, b'oko')
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn(['OK', ADDRESSES[0]], self.verdicts, self.output)
        self.assertEqual(code, 1, self.output)

    def test_concurrent_addresses_share_one_byte_budget(self):
        code = self.check_cli(ADDRESSES, '--max-bytes', '2', '--run-max-bytes', '5')
        self.assertGreater(self.peak, 1)
        self.assertEqual(len(self.received), 5)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(sum(status == 'OK' for status, proxy in self.verdicts), 2, self.output)
        self.assertEqual(code, 1, self.output)

    def test_waiting_for_a_byte_reservation_does_not_consume_request_timeout(self):
        async def reply(proxy):
            await asyncio.sleep(.055)
            return 200

        self.reply = reply
        code = self.check_cli(ADDRESSES, '--json', '--run-max-bytes', '32', '--max-bytes', '1024',
                              '--timeout', '0.2', '--deadline', '4', workers=len(ADDRESSES))
        report = json.loads(self.stdout)
        self.assertEqual((code, self.peak, report['failed']), (0, 1, 0), report)
        self.assertCountEqual(self.finished, ADDRESSES)
        self.assertEqual((report['requests'], report['bytes']), (6, 12))

    def test_whole_job_deadline_still_bounds_queue_waits(self):
        async def delayed(proxy):
            await asyncio.sleep(2)
            return 200

        self.reply = delayed
        code = self.check_cli(ADDRESSES, '--json', '--run-max-bytes', '32',
                              '--deadline', '0.15', '--timeout', '1', workers=len(ADDRESSES))
        report = json.loads(self.stdout)
        self.assertEqual((code, report['stop_reason']), (1, 'deadline_exceeded'))
        self.assertEqual((len(self.calls), report['requests'], report['pending'], report['failed']), (1, 1, 6, 0))

    def test_find_stops_waiting_for_new_requests_but_counts_the_selected_unit(self):
        addresses = [ADDRESSES[0], ADDRESSES[0].replace(':8080', ':8181'), *ADDRESSES[1:]]
        code = self.check_cli(addresses, '--json', '--count-what', 'ip', '--want', '2',
                              '--max-per-host', '2', '--rate', '10', '--deadline', '2')
        report = json.loads(self.output)
        self.assertEqual((code, report['stop_reason'], report['found']), (0, 'want_reached', 2))
        self.assertEqual(self.finished, addresses[:3])
        self.assertEqual((len(self.calls), report['requests'], report['bytes']), (3, 3, 6))
        self.assertEqual((report['passed'], report['failed'], report['pending']), (3, 0, 4))
        for item in report['items'][3:]:
            self.assertEqual((item['state'], item['ok'], item['errors']), ('pending', None, ['want_reached']))

    def test_find_keeps_other_complete_measurements_already_in_flight(self):
        code = self.check_cli(ADDRESSES, '--want', '1', '--json', workers=3)
        report = json.loads(self.output)
        self.assertEqual((code, self.peak, len(self.calls)), (0, 3, 3))
        self.assertCountEqual(self.finished, ADDRESSES[:3])
        self.assertEqual(self.cancelled, [])
        self.assertEqual((report['passed'], report['found'], report['pending']), (3, 3, 3))

    def test_goal_cancels_stalled_response_but_counts_its_received_prefix(self):
        started = asyncio.Event()
        closed = []

        class IncompleteBody(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'abc'
                started.set()
                await asyncio.Future()

            async def aclose(self):
                closed.append(True)

        def client(proxy, config):
            async def answer(request):
                if proxy == ADDRESSES[0]:
                    return httpx.Response(200, stream=IncompleteBody())
                await started.wait()
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(p, 'proxy_client', client):
            code = self.check_cli(ADDRESSES, '--want', '1', '--cancel-on-goal', '--json',
                                  '--deadline', '2', workers=2)
        report = json.loads(self.output)
        self.assertEqual((code, report['stop_reason'], report['found']), (0, 'want_reached', 1))
        self.assertEqual((report['requests'], report['bytes'], report['failed']), (2, 5, 0))
        self.assertEqual([row['state'] for row in report['items']], ['pending', 'passed'] + ['pending'] * 4)
        self.assertEqual(closed, [True])

    def test_goal_cancellation_requires_check_command_and_positive_want(self):
        for options in (['test'], ['scan', '--want', '0'], ['collect', '--want', '2']):
            with self.subTest(options=options), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                p.main([*options, '--cancel-on-goal', '--data', str(self.home)])
            self.assertEqual(exc.exception.code, 2)

    def test_deadline_cancels_running_requests_without_any_success(self):
        async def delayed(proxy):
            await asyncio.sleep(.5)
            return 200

        self.reply = delayed
        code = self.check_cli(ADDRESSES[:2], '--deadline', '0.1', workers=2)
        self.assertCountEqual(self.cancelled, ADDRESSES[:2])
        self.assertFalse(self.finished)
        self.assertFalse(any(status == 'OK' for status, proxy in self.verdicts), self.output)
        self.assertEqual(code, 1, self.output)

    def test_output_retains_input_order_when_second_address_finishes_first(self):
        second = asyncio.Event()

        async def reverse(proxy):
            if proxy == ADDRESSES[0]:
                await asyncio.wait_for(second.wait(), timeout=1)
                return 200
            second.set()
            return 503

        self.reply = reverse
        code = self.check_cli(ADDRESSES[:2], workers=2)
        self.assertEqual(self.finished, ADDRESSES[:2][::-1])
        self.assertEqual(self.verdicts, [['OK', ADDRESSES[0]], ['FAIL', ADDRESSES[1]]], self.output)
        self.assertEqual(code, 1, self.output)

    def test_passed_only_preserves_the_order_of_overlapping_successful_replies(self):
        later = asyncio.Event()

        async def reverse(proxy):
            if proxy == ADDRESSES[0]:
                await asyncio.wait_for(later.wait(), timeout=1)
            else:
                later.set()
            return 200

        self.reply = reverse
        code = self.check_cli(ADDRESSES[:2], '--passed-only', '--want', '1', workers=2)
        self.assertEqual(self.finished, ADDRESSES[:2][::-1])
        self.assertEqual((code, self.stdout.splitlines()), (0, ADDRESSES[:2]))
