"""Desktop state machine and loopback owner API with a local synthetic pipe."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import lab_runtime as lab, wake as vpn_wake
from tests.support.web_support import ServerFixture


NONCE = '0123456789abcdef' * 2
SCRIPT = r"""
import sys,time
mode = sys.argv[1]
def answer(state):
    print('PWBCTRL/1 ' + ('0'*32 if mode == 'wrong' else sys.argv[2]) + ' ' + state, flush=True)
print('private-guest-diagnostic', flush=True)
answer('READY')
active = 'READY'
for command in sys.stdin:
    if command == 'START\n':
        active = 'ACTIVE_A'
    elif command == 'APPLY\n':
        if mode == 'lost':
            sys.exit(1)
        active = 'ACTIVE_B'
    elif command == 'STOP\n':
        answer('STOPPED')
        sys.exit(2 if mode == 'bad-exit' else 0)
    elif command != 'STATUS\n':
        sys.exit(3)
    elif mode == 'denied':
        answer('ERROR')
        sys.exit(1)
    answer(active)
"""


@unittest.skipUnless(os.name == 'posix', 'anonymous pipe integration requires POSIX')
class GuestManager(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.lab = lab.Manager(self.home, '0' * 64)
        self.addCleanup(self.lab.close)
        self.mode = 'ok'
        self.child = None
        self.verify = self.enterContext(patch.object(lab.vpn_lab_inputs, 'verify', return_value=NONCE))
        self.launch = self.enterContext(patch.object(lab, '_launch', self._fixture))

    def _fixture(self, directory):
        self.assertEqual(directory, self.home)
        self.child = subprocess.Popen(
            [sys.executable, '-I', '-c', SCRIPT, self.mode, NONCE],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )
        return self.child

    def wait(self, state):
        with self.lab._changed:
            self.assertTrue(
                self.lab._changed.wait_for(lambda: self.lab.status()['state'] == state, 5), self.lab.status()
            )
        info = self.lab.status()
        self.assertNotIn(NONCE, json.dumps(info))
        self.assertNotIn('private-guest-diagnostic', json.dumps(info))
        return info

    def begin(self):
        return self.lab.action(dict(action='start', confirm=True))

    def test_owner_session_pins_approvals_and_recovers_on_sleep(self):
        self.assertEqual(self.begin()['state'], 'starting')
        with self.assertRaises(lab.Busy):
            self.begin()
        self.assertEqual(self.wait('active')['profile'], 'A')
        with self.assertRaises(ValueError):
            self.lab.action(dict(action='apply', confirm=1))
        self.lab.action(dict(action='apply', confirm=True))
        self.assertEqual(self.wait('active')['profile'], 'B')
        with self.assertRaises(lab.Busy):
            self.lab.action(dict(action='apply', confirm=True))
        from types import SimpleNamespace

        vpn_wake.interrupt(SimpleNamespace(vpn_lab=self.lab), 'sleep')
        self.assertTrue(self.wait('off')['restored'])
        self.assertEqual(self.child.returncode, 0)
        self.begin()
        self.wait('active')
        self.lab.close()
        self.assertEqual(self.child.returncode, 0)
        self.assertEqual(self.verify.call_count, 2)
        with self.assertRaises(lab.Busy):
            self.begin()

    def test_stop_during_boot_never_runs_a_start(self):
        entered, release = threading.Event(), threading.Event()

        def verify(*_):
            entered.set()
            release.wait(3)
            return NONCE

        self.verify.side_effect = verify
        self.begin()
        self.assertTrue(entered.wait(2))
        self.lab.stop()
        release.set()
        self.assertFalse(self.wait('off')['verified'])
        self.assertIsNone(self.child)

    def test_wrong_nonce_or_unverified_heartbeat_blocks_active(self):
        for mode in ('wrong', 'denied'):
            self.mode = mode
            self.begin()
            result = self.wait('error')
            self.assertFalse(result['verified'] or result['restored'])
            self.assertIsNotNone(self.child.returncode)

    def test_missing_ack_does_not_repeat_apply_and_nonzero_exit_does_not_claim_restore(self):
        self.mode = 'lost'
        self.begin()
        self.wait('active')
        self.lab.action(dict(action='apply', confirm=True))
        self.assertFalse(self.wait('error')['verified'])
        self.assertEqual(self.child.returncode, 1)
        self.mode = 'bad-exit'
        self.begin()
        self.wait('active')
        self.lab.stop()
        self.assertFalse(self.wait('error')['restored'])

    def test_reject_unverified_input_before_launch(self):
        self.verify.side_effect = ValueError('private-path')
        self.begin()
        self.assertEqual(self.wait('error')['code'], 'inputs_unavailable')
        self.assertIsNone(self.child)

    def test_desktop_contract_denies_request_parameters_and_scoped_tokens(self):
        with patch.object(lab, 'configured', return_value=self.lab):
            server = ServerFixture(self.home / 'db')
        self.addCleanup(server.close)
        client = server.client
        url = '/api/vpn-lab'
        self.assertIn('/vpn-lab.js', client.get('/').text)
        for args in (
            dict(action='start', command='START', confirm=True),
            dict(action='start', confirm=1),
            dict(action='apply'),
            dict(action='stop', port=1),
            dict(action='status', path='/etc'),
        ):
            self.assertEqual(client.post(url, json=args).status_code, 400)
        headers = {'Content-Type': 'application/json'}
        self.assertEqual(
            client.post(url, headers=headers, content=b'{"action":"stop","action":"start"}').status_code, 400
        )
        self.assertEqual(client.post(url + '?extra=1', json={'action': 'status'}).status_code, 400)
        self.assertEqual(
            client.post(url, headers={'X-Workbench-Token': 'wrong'}, json={'action': 'status'}).status_code,
            403,
        )
        self.assertEqual(
            client.post(
                url, headers={'X-Workbench-Fetch-Token': 'wrong'}, json={'action': 'start', 'confirm': True}
            ).status_code,
            403,
        )
        self.assertEqual(client.post(url, json={'action': 'apply', 'confirm': True}).status_code, 409)
        self.assertIsNone(self.child)
        self.assertEqual(client.post(url, json={'action': 'start', 'confirm': True}).status_code, 200)
        self.wait('active')
        self.assertTrue(client.post(url, json={'action': 'status'}).json()['verified'])
        server.app.close()
        self.assertTrue(self.wait('off')['restored'])

    def test_incomplete_configuration_disables_endpoint_and_script(self):
        with patch.dict(
            os.environ, PROXY_WORKBENCH_VPN_LAB_DIR=str(self.home), PROXY_WORKBENCH_VPN_LAB_SHA256=''
        ):
            server = ServerFixture(self.home / 'db')
        self.addCleanup(server.close)
        self.assertNotIn('/vpn-lab.js', server.client.get('/').text)
        self.assertEqual(
            server.client.post('/api/vpn-lab', json={'action': 'start', 'confirm': True}).status_code, 404
        )
