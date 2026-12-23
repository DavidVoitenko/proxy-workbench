"""A normal terminate request on POSIX must close the same private Desktop profile."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web import app as gui
from tests.support.offline_guard import offline_network


@unittest.skipUnless(os.name == 'posix', 'POSIX termination signal')
class Stop(unittest.TestCase):
    def test_handler_only_sets_a_flag_and_restores_the_original_disposition(self):
        with patch.object(signal, 'getsignal', return_value=signal.SIG_DFL) as read, \
                patch.object(signal, 'signal', return_value=signal.SIG_DFL) as install:
            with gui._termination_request() as stopping:
                notify = install.call_args.args[1]
                read.return_value = notify
                self.assertFalse(stopping())
                notify(signal.SIGTERM, None)
                notify(signal.SIGTERM, None)
                self.assertTrue(stopping())
            install.assert_called_with(signal.SIGTERM, signal.SIG_DFL)
            self.assertEqual(install.call_count, 2)

    def test_embedded_hosts_keep_signal_ownership(self):
        with patch.object(signal, 'getsignal', return_value=signal.SIG_IGN), patch.object(signal, 'signal') as install:
            with gui._termination_request() as stopping:
                self.assertIsNone(stopping)
            install.assert_not_called()
        result = []

        def embedded():
            with gui._termination_request() as stopping:
                result.append(stopping)

        worker = threading.Thread(target=embedded)
        worker.start()
        worker.join(timeout=3)
        self.assertEqual(result, [None])

    def test_terminate_running_desktop_releases_lock_and_same_profile_can_restart(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = home / 'test-only'
        env = {k:v for k, v in os.environ.items() if not k.startswith('PROXY_WORKBENCH_')}
        env.update(HOME=str(home), CFFIXED_USER_HOME=str(home), TMPDIR=str(home),
                   PROXY_WORKBENCH_DATA=str(data), PROXY_WORKBENCH_CACHE=str(home / 'cache'),
                   PROXY_WORKBENCH_LOGS=str(home / 'logs'), PROXY_WORKBENCH_SYSTEM_PROXY='0',
                   PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring', BROWSER='true',
                   PYTHONPATH=os.pathsep.join([str(Path(__file__).resolve().parents[2]),
                                               env.get('PYTHONPATH', '')]))
        # Match the parent fixture's disconnected route table. The child
        # inherits the loopback-only socket guard through sitecustomize.
        launch = ("from proxy_workbench.base import local_network; local_network.route_addresses=lambda: (); "
                  "from proxy_workbench.__main__ import main; raise SystemExit(main())")
        args = [sys.executable, '-B', '-c', launch, '--no-browser', '--no-tray',
                '--no-gateway', '--no-api', '--port', '0', '--data', str(data)]
        marker = data / 'gui-address.json'
        previous = None
        for _ in range(2):
            with subprocess.Popen(args, cwd=home, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
                try:
                    deadline = time.monotonic() + 40
                    while proc.poll() is None and time.monotonic() < deadline:
                        if marker.exists():
                            current = json.loads(marker.read_text())
                            if current['instance'] != previous:
                                break
                        time.sleep(.04)
                    else:
                        self.fail('no fresh GUI in the isolated data directory')
                    previous = current['instance']
                    url = f"http://127.0.0.1:{current['port']}/"
                    page = httpx.get(url, timeout=15, trust_env=False)
                    self.assertEqual(page.status_code, 200)
                    self.assertIn('service-catalog', page.text)
                    proc.terminate()
                    self.assertEqual(proc.wait(timeout=20), 0)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
            self.assertEqual((data / 'desktop-instance.lock').stat().st_size, 0)
            self.assertFalse((data / 'desktop-control.sock').exists())
            events = (data / 'desktop-journal.jsonl').read_text(encoding='utf-8').splitlines()
            self.assertEqual(json.loads(events[-1])['event'], 'instance.released')
            with self.assertRaises(OSError):
                socket.create_connection(('127.0.0.1', current['port']), timeout=.5).close()
