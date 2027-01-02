"""Exercise the status example through its real CLI and a loopback HTTP server."""
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / 'examples/api/status.py'
TOKEN = 'synthetic-read-only-key'
RESPONSES = {
    '/v1/readiness': {'ready': True, 'available': 2},
    '/v1/queue': {'depth': 4, 'capacity': 10, 'queued': 2, 'running': 1, 'paused': 1},
    '/v1/collections': {'items': [{'id': 'a', 'name': 'Daily'}, {'id': 'b', 'name': 'Empty'}]},
    '/v1/collections/a/members?limit=1': {'items': [{'canonical': 'http://192.0.2.1:80'}], 'total': 3},
    '/v1/collections/b/members?limit=1': {'items': [], 'total': 0},
}


@contextmanager
def server(responses):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append((self.path, self.headers.get('Authorization')))
            response = responses.get(self.path, 404)
            self.send_response(response if isinstance(response, int) else 200)
            if response == 302:
                self.send_header('Location', '/unexpected')
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            data = {'error': TOKEN} if isinstance(response, int) else response
            self.wfile.write(json.dumps(data).encode())

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as httpd:
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            yield httpd.server_port, calls
        finally:
            httpd.shutdown()
            thread.join(5)


class StatusExampleTests(unittest.TestCase):
    def cli(self, port, token=TOKEN):
        env = dict(os.environ, PROXY_WORKBENCH_KEY=token)
        result = subprocess.run([sys.executable, str(SCRIPT), '--once', '--port', str(port)],
                                capture_output=True, text=True, env=env, timeout=20)
        self.assertNotIn(TOKEN, result.stdout + result.stderr)
        return result

    def test_once_prints_ready_queue_and_total_members_per_collection(self):
        with server(RESPONSES) as (port, calls):
            run = self.cli(port)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('Ready: yes', run.stdout)
        self.assertIn('Queue: 4/10', run.stdout)
        self.assertIn('queued 2, running 1, paused 1', run.stdout)
        self.assertIn('Daily: 3 proxies', run.stdout)
        self.assertIn('Empty: 0 proxies', run.stdout)
        self.assertNotIn('192.0.2.1', run.stdout)
        self.assertEqual(calls, [(path, 'Bearer ' + TOKEN) for path in RESPONSES])

    def test_not_ready_empty_collections_and_no_queue_breakdown(self):
        with server({'/v1/readiness': {'ready': False},
                     '/v1/queue': {'depth': 0, 'capacity': 20},
                     '/v1/collections': {'items': []}}) as (port, _):
            run = self.cli(port)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('Ready: no', run.stdout)
        self.assertIn('Queue: 0/20', run.stdout)
        self.assertIn('No collections visible', run.stdout)

    def test_unauthorized_and_forbidden_are_explained_without_raw_body(self):
        for status, message in ((401, 'missing or invalid'), (403, 'permission')):
            with self.subTest(status=status), server({'/v1/readiness': status}) as (port, calls):
                run = self.cli(port)
                self.assertEqual(run.returncode, 1)
                self.assertIn(str(status), run.stderr)
                self.assertIn(message, run.stderr)
                self.assertFalse(run.stdout)
                self.assertEqual(len(calls), 1)

    def test_closed_port_is_explained(self):
        # Reserve an unlistened port for the duration of the client run.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            run = self.cli(sock.getsockname()[1])
        self.assertEqual(run.returncode, 1)
        self.assertIn('not running or unreachable', run.stderr)

    def test_missing_key_no_request(self):
        with server(RESPONSES) as (port, calls):
            run = self.cli(port, token='')
        self.assertEqual(run.returncode, 1)
        self.assertIn('PROXY_WORKBENCH_KEY', run.stderr)
        self.assertEqual(calls, [])

    def test_redirect_not_followed_and_missing_members_total_not_guessed(self):
        with server({'/v1/readiness': 302}) as (port, calls):
            run = self.cli(port)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(calls, [('/v1/readiness', 'Bearer ' + TOKEN)])
        responses = dict(RESPONSES, **{'/v1/collections/a/members?limit=1': {'items': []}})
        with server(responses) as (port, _):
            run = self.cli(port)
        self.assertEqual(run.returncode, 1)
        self.assertIn('unexpected response', run.stderr)
        self.assertFalse(run.stdout)

    def test_control_characters_and_token_in_collection_label_not_printed(self):
        responses = dict(RESPONSES)
        responses['/v1/collections'] = {'items': [{'id': 'a', 'name': 'daily\x1b\n' + TOKEN}]}
        with server(responses) as (port, _):
            run = self.cli(port)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn('\x1b', run.stdout)
        self.assertIn('[redacted]', run.stdout)

    def test_pagination_and_escaped_id(self):
        responses = dict(RESPONSES)
        responses['/v1/collections'] = {
            'items': [{'id': 'a', 'name': 'Daily'}], 'next_cursor': 'next+/?'
        }
        responses['/v1/collections?cursor=next%2B%2F%3F'] = {
            'items': [{'id': 'b/c', 'name': 'Other'}]
        }
        responses['/v1/collections/b%2Fc/members?limit=1'] = {'items': [], 'total': 5}
        with server(responses) as (port, calls):
            run = self.cli(port)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('Daily: 3 proxies', run.stdout)
        self.assertIn('Other: 5 proxies', run.stdout)
        self.assertIn(('/v1/collections/b%2Fc/members?limit=1', 'Bearer ' + TOKEN), calls)

    def test_interrupt_during_refresh_stops_cleanly(self):
        module = runpy.run_path(str(SCRIPT))
        namespace = module['main'].__globals__
        with patch.dict(namespace, {'report': lambda *_: 'Ready: yes'}), \
                patch.dict(os.environ, {'PROXY_WORKBENCH_KEY': TOKEN}), \
                patch.object(namespace['time'], 'sleep', side_effect=KeyboardInterrupt) as sleep, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(module['main']([]), 0)
            sleep.assert_called_once_with(5)


if __name__ == '__main__':
    unittest.main()
