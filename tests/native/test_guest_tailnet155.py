"""Opt-in acceptance in a NIC-less Linux guest with two native tailscaled processes.

The VM fixture supplies a local Headscale, two network namespaces and synthetic
devices 101 (home) and 102 (local). It handles service events signalled by files.
Workbench and this test run as an ordinary Linux user throughout.
"""
from contextlib import closing, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest


GUEST = sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_TAILNET') == '1'
HOME = dict(id='101', name='hometester', online=True)
NODE = ('--node', HOME['id'])


@unittest.skipUnless(GUEST, 'requires the isolated tailnet guest')
class GuestTailnet(unittest.TestCase):
    def cli(self, operation, *args, error=None):
        from proxy_workbench import __main__
        output = StringIO()
        with redirect_stdout(output):
            code = __main__.main(['tailnet-exit', operation, *args, '--json'])
        data = json.loads(output.getvalue())
        self.assertEqual(data.get('code'), error)
        self.assertEqual(data['ok'], error is None)
        self.assertEqual(code, int(error is not None))
        return data

    def panel(self, **payload):
        response = self.web.post('/api/tailnet-panel', json=payload or dict(action='list'))
        self.assertEqual(response.status_code, 200)
        return response.json()

    def wait(self, **expected):
        deadline = time.monotonic() + 20
        while True:
            result = self.panel()
            if all(result.get(k) == v for k, v in expected.items()):
                print('Desktop', expected, flush=True)
                return result
            if time.monotonic() >= deadline:
                self.fail(f'Expected {expected}, got {result}')
            time.sleep(0.15)

    def event(self, name):
        (Path('/run/user/1000') / name).touch(exist_ok=False)

    def route(self, selected):
        for family in ('-4', '-6'):
            output = subprocess.check_output(['ip', family, 'route', 'show', 'table', '52'], text=True)
            self.assertEqual('default dev tailscale0' in output, selected, output)
        print('Kernel IPv4 and IPv6 default via tailscale0', selected, flush=True)

    def select(self):
        self.wait(state='none', local_online=True, nodes=[HOME])
        review = self.cli('preview', *NODE)
        self.assertEqual(review['node'], HOME)
        self.route(False)
        chosen = self.cli('apply', *NODE, '--confirm', '--review', review['review'])
        self.assertEqual(chosen['state'], 'online')
        self.wait(state='online', node=HOME, managed_by_workbench=True)
        self.route(True)

    def test_exit(self):
        self.assertEqual(os.getuid(), 1000)
        self.assertEqual(Path('/run/pwb/nonce').read_bytes(), b'tailnet155-local')
        self.assertEqual({name for _, name in socket.if_nameindex()}, {'lo', 'pwblan', 'tailscale0'})
        self.assertEqual(Path('/proc/sys/net/ipv4/ip_forward').read_text().strip(), '0')
        from tests.support.web_support import ServerFixture
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.web = self.enterContext(closing(ServerFixture(Path(home)))).client
        self.assertEqual(self.cli('list')['nodes'], [HOME])
        self.select()
        self.event('stop-home')
        self.wait(state='unconfirmed', node=dict(HOME, online=False), managed_by_workbench=True)
        self.event('start-home')
        self.wait(state='online', node=HOME, managed_by_workbench=True)
        self.assertEqual(self.cli('clear', *NODE, '--confirm')['state'], 'none')
        self.route(False)
        self.select()
        self.event('stop-local')
        self.wait(code='daemon_unavailable')
        self.cli('status', error='daemon_unavailable')
        self.event('start-local')
        self.wait(state='online', node=HOME, managed_by_workbench=False)
        self.cli('clear', *NODE, '--confirm', error='not_owned')
        self.route(True)
        self.event('clear-external')
        self.select()
        self.event('pause-external')
        self.wait(state='conflict', node=None, managed_by_workbench=False)
        self.cli('preview', *NODE, error='selection_conflict')
        self.route(False)
        self.event('resume-external')
        self.wait(state='conflict', node=HOME, managed_by_workbench=False)
        self.cli('clear', *NODE, '--confirm', error='selection_conflict')
        self.route(True)
