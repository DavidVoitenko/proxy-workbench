"""Regression tests for the CI runner. All nonlocal calls use inert stand-ins."""
from contextlib import redirect_stderr
import io
import socket
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_test_runner import runner


class OfflineGuardTests(unittest.TestCase):
    def test_empty_discovery_cannot_report_success(self):
        with patch.object(unittest.defaultTestLoader, 'discover', return_value=unittest.TestSuite()), \
                redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            runner.main([])
        self.assertEqual(stopped.exception.code, 2)

    def test_external_names_and_addresses_are_stopped_before_the_socket_api(self):
        def forbidden(*args, **kwargs):
            self.fail('Reached the underlying socket API')

        operations = ('connect', 'connect_ex', 'sendto', 'bind', 'sendmsg')
        for method in operations:
            if hasattr(socket.socket, method):
                self.enterContext(patch.object(socket.socket, method, forbidden))
        for method in ('getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr', 'getnameinfo'):
            self.enterContext(patch.object(socket, method, forbidden))
        with offline_network() as attempts, socket.socket() as client:
            calls = [
                lambda: client.connect(('example.invalid', 80)),
                lambda: client.connect_ex(('192.0.2.1', 80)),
                lambda: client.bind(('192.168.10.3', 80)),
                lambda: client.sendto(b'data', ('192.0.2.1', 9)),
                lambda: socket.getaddrinfo('localhost.invalid', 80),
                lambda: socket.gethostbyname('example.invalid'),
                lambda: socket.gethostbyname_ex('example.invalid'),
                lambda: socket.gethostbyaddr('192.0.2.1'),
                lambda: socket.getnameinfo(('2001:db8::1', 80), 0),
            ]
            if hasattr(client, 'sendmsg'):
                calls.append(lambda: client.sendmsg([b'data'], [], 0, ('192.0.2.1', 9)))
            for call in calls:
                with self.assertRaisesRegex(AssertionError, 'Offline test attempted'):
                    call()
            self.assertEqual(len(attempts), len(calls))

    def test_cached_router_is_also_offline_for_a_running_watcher(self):
        from proxy_workbench.network import pace
        with patch.object(pace, 'answer_time', side_effect=AssertionError('router queried')) as probe:
            with offline_network() as attempts:
                self.assertIsNone(pace.answer_time('192.0.2.1'))
            self.assertIs(pace.answer_time, probe)
            self.assertEqual(attempts, [])

    def test_localhost_and_wildcard_listeners_are_confined_to_loopback(self):
        original = socket.socket.connect
        with offline_network() as attempts, socket.socket() as server:
            server.bind(('0.0.0.0', 0))
            server.listen()
            server.settimeout(2)
            host, port = server.getsockname()
            self.assertEqual(host, '127.0.0.1')
            self.assertEqual(socket.getaddrinfo('localhost', port, socket.AF_INET6)[0][4][0], '::1')
            with socket.create_connection(('localhost', port), timeout=2) as client:
                accepted, _ = server.accept()
                with accepted:
                    accepted.settimeout(2)
                    client.sendall(b'ok')
                    self.assertEqual(accepted.recv(2), b'ok')
            self.assertEqual(attempts, [])
        self.assertIs(socket.socket.connect, original)

    def test_caught_violations_in_discovery_and_in_threads_still_fail_the_runner(self):
        def caught():
            try:
                # Trigger the CPython audit event directly, with no network I/O.
                sys.audit('socket.getaddrinfo', 'example.invalid', 80, 0, 0, 0)
            except AssertionError:
                pass

        def in_thread():
            thread = threading.Thread(target=caught)
            thread.start()
            thread.join()

        def discover(*args, **kwargs):
            caught()
            return unittest.TestSuite([unittest.FunctionTestCase(in_thread)])

        output = io.StringIO()
        with patch.object(unittest.defaultTestLoader, 'discover', discover), redirect_stderr(output):
            self.assertEqual(runner.main([]), 1)
        self.assertIn('discovery (socket.getaddrinfo)', output.getvalue())
        self.assertIn('in_thread (socket.getaddrinfo)', output.getvalue())
        self.assertIn('FAILED', output.getvalue())

    def test_child_cannot_hide_a_violation_by_catching_the_exception(self):
        script = """
import sys
try:
    sys.audit('socket.getaddrinfo', 'example.invalid', 80, 0, 0, 0)
except AssertionError:
    print('blocked')
"""
        with offline_network() as attempts:
            result = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), 'blocked')
            attempts.collect_children()
            self.assertEqual(attempts, ['Python subprocess (discovery socket.getaddrinfo)'])
