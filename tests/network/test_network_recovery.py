"""Loopback HTTP recovery checks through the local TCP lab and standard HTTP client."""
import asyncio
from contextlib import asynccontextmanager, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network import lab, recovery
from proxy_workbench.proxies.checks import engine
from tests.support.offline_guard import offline_network

REPO_ROOT = Path(__file__).resolve().parents[2]


class NetworkRecoveryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def _run_cli(self, *module_args):
        process = subprocess.run(
            [sys.executable, '-B', '-m', *module_args, '--recovery-check'],
            cwd=REPO_ROOT, timeout=20, capture_output=True,
        )
        self.assertEqual((process.returncode, process.stderr), (0, b''), process.stderr)
        self.assertNotIn(b'127.0.0.1', process.stdout)
        self.assertNotIn(b'proxy-workbench-recovery-fixture', process.stdout)
        return json.loads(process.stdout)

    def test_cli_recovery_check_via_main_and_module(self):
        for entry in (('proxy_workbench', 'network-lab'), ('proxy_workbench.network.lab',)):
            with self.subTest(entry=entry):
                report = self._run_cli(*entry)
                self.assertEqual(report['version'], 1)
                self.assertEqual(report['mode'], 'recovery_check')
                self.assertEqual(report['transport'], 'http_over_tcp_lab')
                self.assertEqual(report['scope'], 'loopback_only')
                self.assertEqual(report['verdict'], 'pass')
                self.assertEqual(report['diagnosis'], 'ok')
                self.assertTrue(report['listeners_closed'])

                phases = {phase['phase']: phase for phase in report['phases']}
                self.assertEqual(
                    [phase['phase'] for phase in report['phases']],
                    [
                        'available', 'mid_stream_drop', 'stream_reset', 'recovered',
                        'timeout', 'delayed_recovered', 'overloaded_503', 'overload_recovered',
                    ],
                )
                for phase in report['phases']:
                    self.assertEqual(phase['observed'], phase['planned'], phase)

                self.assertEqual(report['summary'], {
                    'complete_responses': 4,
                    'interrupted_responses': 2,
                    'partial_responses': 1,
                    'timed_out_responses': 1,
                    'overloaded_responses': 1,
                    'deferred_retries_suppressed': 1,
                    'false_success_on_partial': False,
                    'unexpected_failures': 0,
                })

                mid = phases['mid_stream_drop']
                self.assertEqual(mid['http_status'], 200)
                self.assertFalse(mid['ok'])
                self.assertTrue(mid['partial'])
                self.assertGreater(mid['bytes_received'], 0)
                self.assertLess(mid['bytes_received'], recovery.STREAM_BODY_BYTES)

                overload = phases['overloaded_503']
                self.assertEqual(overload['http_status'], 503)
                self.assertEqual(overload['stop_reason'], 'TARGET_UNAVAILABLE')
                self.assertTrue(overload['retry_suppressed'])
                self.assertGreaterEqual(overload['retry_after_s'], 1)

                self.assertGreaterEqual(phases['delayed_recovered']['elapsed_ms'], 675)
                for key in ('stream_recovery', 'delay_recovery', 'overload_recovery', 'total'):
                    self.assertIsInstance(report['recovery_ms'][key], (int, float))
                    self.assertGreater(report['recovery_ms'][key], 0)

    def test_cli_repeatability(self):
        first = self._run_cli('proxy_workbench', 'network-lab')
        second = self._run_cli('proxy_workbench', 'network-lab')
        for key in ('verdict', 'diagnosis', 'summary', 'limits'):
            self.assertEqual(first[key], second[key])
        fields = ('scenario', 'phase', 'planned', 'observed', 'ok', 'http_status', 'partial', 'expected_bytes')
        self.assertEqual(
            [{k: p[k] for k in fields} for p in first['phases']],
            [{k: p[k] for k in fields} for p in second['phases']],
        )

    def test_reject_invalid_and_arbitrary_destination_options_before_binding(self):
        invalid = [
            ['network-lab', '--recovery-check', '--gateway-port', '8899'],
            ['network-lab', '--recovery-check', '--listen-port', '8900'],
            ['network-lab', '--recovery-check', '--self-check'],
            ['network-lab', '--recovery-check', '--udp'],
            ['network-lab', '--recovery-check', '--datagrams', '5'],
            ['network-lab', '--recovery-check', '--profile', '3g'],
            ['network-lab', '--recovery-check', '--delay-ms', '10'],
            ['network-lab', '--recovery-check', '--jitter-ms', '5'],
            ['network-lab', '--recovery-check', '--outage-cycle', '3:1'],
            ['network-lab', '--recovery-check', '--rate-kib-s', '64'],
            ['network-lab', '--recovery-check', '--disconnect-after-bytes', '1024'],
            ['network-lab', '--recovery-check', '--disconnect-connections', '1'],
            ['network-lab', '--recovery-check', '--fail-first-connections', '1'],
            ['network-lab', '--recovery-check', '--host', '127.0.0.1'],
            ['network-lab', '--recovery-check', '--url', 'http://example.invalid'],
        ]
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected bind')), \
                patch.object(asyncio, 'start_server', side_effect=AssertionError('unexpected bind')):
            for argv in invalid:
                with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    __main__.main(argv)
                self.assertEqual(exc.exception.code, 2)

    def test_partial_delivery_cannot_be_reported_as_success(self):
        calls = 0

        async def buggy_request(proxy, target, config, rate):
            nonlocal calls
            calls += 1
            if calls == 2:
                return {'ok': True, 'status': 200, 'bytes': 4000, 'error': None}
            return await engine.request_once(proxy, target, config, rate)

        report = asyncio.run(recovery.run_recovery_check(request_fn=buggy_request))
        self.assertEqual(report['verdict'], 'fail')
        self.assertEqual(report['diagnosis'], 'false_success_on_partial')
        self.assertTrue(report['summary']['false_success_on_partial'])
        self.assertEqual(report['phases'][1]['observed'], 'false_success_partial')

        output = io.StringIO()
        with patch.object(recovery, 'run_recovery_check', return_value=report), redirect_stdout(output):
            code = __main__.main(['network-lab', '--recovery-check'])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue())['diagnosis'], 'false_success_on_partial')

    def test_overloaded_stand_and_budget_exhaustion_report_explicit_failure(self):
        exhausted = asyncio.run(recovery.run_recovery_check(budget_seconds=0.05))
        self.assertEqual(exhausted['verdict'], 'fail')
        self.assertEqual(exhausted['diagnosis'], 'stand_overloaded')
        self.assertTrue(exhausted['listeners_closed'])

        calls = 0

        async def timeout_on_recovery(proxy, target, config, rate):
            nonlocal calls
            calls += 1
            if calls == 4:
                return {'ok': False, 'status': None, 'bytes': 0, 'error': 'ReadTimeout', 'error_code': 'TIMEOUT'}
            return await engine.request_once(proxy, target, config, rate)

        stalled = asyncio.run(recovery.run_recovery_check(request_fn=timeout_on_recovery))
        self.assertEqual(stalled['verdict'], 'fail')
        self.assertEqual(stalled['diagnosis'], 'stand_overloaded')
        self.assertTrue(stalled['listeners_closed'])

    def test_persistent_503_reports_target_still_overloaded(self):
        report = asyncio.run(recovery.run_recovery_check(
            stub_factory=lambda: recovery._StubHttpGateway(stay_overloaded=True, retry_after_s=1, cooldown_s=0.1),
        ))
        self.assertEqual(report['verdict'], 'fail')
        self.assertEqual(report['diagnosis'], 'target_still_overloaded')
        self.assertIsNone(report['recovery_ms']['overload_recovery'])
        self.assertTrue(report['listeners_closed'])

    def test_listeners_close_after_errors_and_refuse_new_connections(self):
        captured_stubs = []
        captured_lab_ports = []
        original_listen = lab.listen

        def make_stub():
            stub = recovery._StubHttpGateway()
            captured_stubs.append(stub)
            return stub

        @asynccontextmanager
        async def track_listen(settings):
            async with original_listen(settings) as port:
                captured_lab_ports.append(port)
                yield port

        def assert_all_closed():
            self.assertTrue(captured_stubs)
            self.assertTrue(captured_lab_ports)
            for stub in captured_stubs:
                self.assertTrue(stub.closed)
                for sock in stub._sockets:
                    self.assertEqual(sock.fileno(), -1)
                with self.assertRaises(ConnectionRefusedError):
                    socket.create_connection((lab.HOST, stub.port), timeout=5).close()
            for port in captured_lab_ports:
                with self.assertRaises(ConnectionRefusedError):
                    socket.create_connection((lab.HOST, port), timeout=5).close()

        # The budget-only test above includes time spent opening sockets.
        # Here both listeners must be open before the clock expires, even
        # on a loaded runner. Expire an actual deadline at the first probe.
        async def expire_during_probe(proxy, target, config, rate):
            async with asyncio.timeout(0):
                await asyncio.Event().wait()

        with patch.object(lab, 'listen', track_listen):
            budget_fail = asyncio.run(recovery.run_recovery_check(
                request_fn=expire_during_probe, stub_factory=make_stub))
        self.assertEqual((budget_fail['verdict'], budget_fail['diagnosis']), ('fail', 'stand_overloaded'))
        assert_all_closed()

        captured_stubs.clear()
        captured_lab_ports.clear()
        os_calls = 0

        async def fail_with_oserror(proxy, target, config, rate):
            nonlocal os_calls
            os_calls += 1
            if os_calls == 2:
                raise OSError('simulated-socket-error')
            return await engine.request_once(proxy, target, config, rate)

        with patch.object(lab, 'listen', track_listen):
            os_fail = asyncio.run(recovery.run_recovery_check(stub_factory=make_stub, request_fn=fail_with_oserror))
        self.assertEqual((os_fail['verdict'], os_fail['diagnosis']), ('fail', 'listener_error'))
        self.assertNotIn('simulated-socket-error', json.dumps(os_fail))
        assert_all_closed()

        captured_stubs.clear()
        captured_lab_ports.clear()
        boom_calls = 0

        async def fail_with_runtime(proxy, target, config, rate):
            nonlocal boom_calls
            boom_calls += 1
            if boom_calls == 2:
                raise RuntimeError('unexpected-boom')
            return await engine.request_once(proxy, target, config, rate)

        with patch.object(lab, 'listen', track_listen), self.assertRaises(ExceptionGroup) as exc:
            asyncio.run(recovery.run_recovery_check(stub_factory=make_stub, request_fn=fail_with_runtime))
        self.assertIsNotNone(exc.exception.subgroup(RuntimeError))
        assert_all_closed()


if __name__ == '__main__':
    unittest.main()
