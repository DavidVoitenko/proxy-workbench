"""Exercise the launcher with a fresh headless Chrome and a non-forwarding local listener."""
from contextlib import redirect_stderr
from http.server import BaseHTTPRequestHandler
import io
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.gateway import launch_browser
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.support.offline_guard import offline_network


class _Stand(BaseHTTPRequestHandler):
    def do_CONNECT(self):
        self.send_error(403)

    def do_GET(self):
        if self.path == '/status':
            self.server.events.append('checked')
            payload = b'{"available":1}'
        elif self.path == 'http://launch-route.invalid/check':
            self.server.events.append('gateway')
            payload = b'<html><body>loopback-fixture-delivery</body></html>'
        else:
            self.send_error(403)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class BrowserRoute(unittest.TestCase):
    def test_application_route_reaches_only_the_test_listener_and_removes_profile(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN=''))
        server = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), _Stand))
        server.events = []
        worker = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        run = subprocess.run
        profiles = []

        def headless(command, **kwargs):
            # Keep the actual executable, profile, proxy flag and environment.
            # Replace only the blank page and supply isolation and test output flags.
            self.assertEqual(command[0], launch_browser.installed()['chrome'])
            self.assertEqual(command[-1], 'about:blank')
            profiles.append(Path(next(s.split('=', 1)[1] for s in command if s.startswith('--user-data-dir='))))
            self.assertEqual(list(profiles[-1].iterdir()), [])
            kwargs.update(stdout=subprocess.PIPE, timeout=20)
            flags = ['--headless', '--disable-component-update', '--disable-extensions',
                     '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
            if sys.platform == 'darwin':
                # Headless Chrome can wait for Keychain access before the first request.
                flags.append('--use-mock-keychain')
            child = run([*command[:-1], *flags, '--dump-dom', 'http://launch-route.invalid/check'], **kwargs)
            self.assertIn(b'loopback-fixture-delivery', child.stdout)
            return child

        with patch.object(subprocess, 'run', headless), redirect_stderr(io.StringIO()):
            code = entry.main(['launch-local', '--port', str(server.server_port), '--browser', 'chrome'])
        self.assertEqual(code, 0)
        self.assertEqual(server.events, ['checked', 'gateway'])
        self.assertFalse(profiles[0].exists())
