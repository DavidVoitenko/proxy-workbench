"""CLI and owner Desktop through the Linux LocalAPI wire format, entirely in memory."""
from contextlib import nullcontext, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import stat
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.web import app as gui
from proxy_workbench.vpn import host_vpn_panel
from proxy_workbench.network import tailnet_exit, tailnet_local, tailnet_panel
from tests.support.offline_guard import offline_network


HOME = 'node-home'
SELECT = {'ExitNodeIDSet': True, 'ExitNodeID': HOME}
CLEAR = {'ExitNodeIDSet': True, 'ExitNodeID': ''}


class LocalDaemon:
    """Replace only the Unix transport, with a mutable daemon shared across invocations."""

    def __init__(self):
        self.pid = 400
        self.prefs = dict(WantRunning=True, ExitNodeID='', ExitNodeIP='', ExitNodeAllowLANAccess=False)
        self.home = dict(ID=HOME, UserID=42, Online=True, ExitNodeOption=True, HostName='home')
        self.status = dict(
            BackendState='Running', CurrentTailnet=dict(Name='private-fixture'),
            Self=dict(ID='node-local', UserID=42, Online=True),
            Peer=dict(home=self.home, other=dict(self.home, ID='node-other', UserID=7),
                      tagged=dict(self.home, ID='node-tagged', Tags=['tag:work']),
                      shared=dict(self.home, ID='node-shared', ShareeNode=True)))
        self.online_report = True
        self.writes = []

    def socket(self, family, kind):
        if (family, kind) != (1, 1):
            raise AssertionError('Unexpected socket type')
        response = BytesIO()

        def send(request):
            headers, body = request.split(b'\r\n\r\n')
            line = headers.splitlines()[0]
            if line == b'PATCH /localapi/v0/prefs HTTP/1.1':
                change = json.loads(body)
                self.writes.append(change)
                self.prefs['ExitNodeID'] = change['ExitNodeID']
                value = self.prefs
            elif line == b'GET /localapi/v0/prefs HTTP/1.1':
                value = self.prefs
            elif line == b'GET /localapi/v0/status HTTP/1.1':
                selected = self.prefs['ExitNodeID']
                value = self.status.copy()
                self.home['ExitNode'] = selected == HOME
                if selected and self.online_report:
                    value['ExitNodeStatus'] = dict(ID=selected, Online=self.home['Online'])
            else:
                raise AssertionError(line)
            raw = json.dumps(value).encode()
            response.write(f'HTTP/1.1 200 OK\r\nContent-Length: {len(raw)}\r\n\r\n'.encode() + raw)
            response.seek(0)

        return nullcontext(SimpleNamespace(
            settimeout=lambda timeout: None, connect=lambda path: None, sendall=send,
            getsockopt=lambda *args: struct.pack('3i', self.pid, 0, 0), makefile=lambda mode: response))


@unittest.skipUnless(os.name == 'posix', 'Private runtime directory requires POSIX')
class TailnetAcceptance(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        runtime = self.enterContext(tempfile.TemporaryDirectory())
        self.record = Path(runtime) / 'proxy-workbench-host-vpn' / 'tailnet-exit.json'
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=runtime, PROXY_WORKBENCH_HOST_VPN='1'))
        self.daemon = LocalDaemon()
        for module in (gui, host_vpn_panel, tailnet_local, tailnet_panel):
            self.enterContext(patch.object(module, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(tailnet_local, 'os', SimpleNamespace(
            getuid=lambda: 1000, geteuid=lambda: 1000, getgid=lambda: 1000, getegid=lambda: 1000,
            lstat=lambda path: SimpleNamespace(st_uid=0, st_mode=stat.S_IFSOCK, st_dev=1, st_ino=2))))
        self.enterContext(patch.object(tailnet_local, 'socket', SimpleNamespace(
            socket=self.daemon.socket, AF_UNIX=1, SOCK_STREAM=1, SOL_SOCKET=1, SO_PEERCRED=17)))
        self.clock = self.enterContext(patch.object(tailnet_exit, '_now', return_value=10**9))
        self.gateway = SimpleNamespace(listen_host='127.0.0.1', lan=False)
        self.app = SimpleNamespace(token='fixture', mutex=threading.Lock(), _gui_port=12345,
                                   gateway=self.gateway, vpn_preview=None)

    def cli(self, operation, *args, error=None):
        output = StringIO()
        with redirect_stdout(output):
            code = __main__.main(['tailnet-exit', operation, *args, '--json'])
        self.assertEqual(code, 1 if error else 0, output.getvalue())
        self.assertNotIn('private-fixture', output.getvalue())
        result = json.loads(output.getvalue())
        self.assertEqual(result['ok'], error is None)
        self.assertEqual(result.get('code'), error)
        return result

    def desktop(self, **payload):
        # Exercise the actual owner routes and JSON handling without opening a listener.
        line = 'POST /api/tailnet-panel' if payload else 'GET /'
        body = json.dumps(payload).encode() if payload else b''
        request = (f'{line} HTTP/1.0\r\nHost: 127.0.0.1:12345\r\nX-Workbench-Token: fixture\r\n'
                   f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode()
        response = BytesIO()
        stream = SimpleNamespace(makefile=lambda *args: BytesIO(request + body), sendall=response.write)
        server = SimpleNamespace(app=self.app, server_port=12345, server_address=('127.0.0.1', 12345))
        gui.Handler(stream, ('127.0.0.1', 54321), server)
        headers, data = response.getvalue().split(b'\r\n\r\n', 1)
        self.assertIn(b' 200 ', headers.splitlines()[0], data[:200])
        if not payload:
            return data
        self.assertNotIn(b'private-fixture', data)
        return json.loads(data)

    def preview(self):
        result = self.cli('preview', '--node', HOME)
        self.assertEqual(result['node']['id'], HOME)
        self.assertEqual(result['expires_in'], 120)
        return result['review']

    def apply(self, review, error=None):
        return self.cli('apply', '--node', HOME, '--review', review, '--confirm', error=error)

    def test_cli_round_trip_and_one_use_review(self):
        self.assertEqual(self.cli('list')['nodes'], [dict(id=HOME, name='home', online=True)])
        self.assertEqual(self.cli('status')['state'], 'none')
        self.assertFalse(self.record.exists())
        self.cli('preview', '--node', 'node-other', error='not_eligible')
        old, review = self.preview(), self.preview()
        self.assertEqual(self.cli('status')['state'], 'none')
        self.cli('apply', '--node', HOME, '--review', review, error='confirmation_required')
        self.apply(old, error='review_required')
        self.assertEqual(self.daemon.writes, [])
        self.assertEqual(self.apply(review)['state'], 'online')
        self.assertTrue(self.cli('status')['managed_by_workbench'])
        self.assertEqual(self.record.stat().st_mode & 0o777, 0o600)
        for private in (HOME, 'private-fixture', review):
            self.assertNotIn(private, self.record.read_text())
        self.cli('clear', '--node', HOME, error='confirmation_required')
        self.cli('clear', '--node', 'node-other', '--confirm', error='not_owned')
        self.cli('clear', '--node', HOME, '--confirm')
        self.assertEqual(self.cli('status')['state'], 'none')
        self.assertFalse(self.record.exists())
        self.apply(review, error='review_required')
        self.assertEqual(self.daemon.writes, [SELECT, CLEAR])

    def test_expiry_restart_and_changed_tailnet(self):
        review = self.preview()
        self.clock.return_value += 120 * 10**9
        self.apply(review, error='review_required')
        review = self.preview()
        self.daemon.pid += 1
        self.apply(review, error='review_required')
        review = self.preview()
        self.daemon.status['CurrentTailnet']['Name'] = 'another-fixture'
        self.apply(review, error='review_required')
        self.daemon.status['CurrentTailnet']['Name'] = 'private-fixture'
        self.apply(review, error='review_required')
        self.assertEqual(self.daemon.writes, [])
        self.apply(self.preview())
        self.daemon.pid += 1
        self.assertFalse(self.cli('status')['managed_by_workbench'])
        self.cli('clear', '--node', HOME, '--confirm', error='not_owned')
        self.assertEqual(self.daemon.writes, [SELECT])

    def test_pending_online_confirmation_then_offline_removal_from_desktop(self):
        self.daemon.online_report = False
        self.apply(self.preview(), error='pending')
        self.daemon.home['Online'] = False
        result = self.desktop(action='list')
        self.assertEqual(result['state'], 'unconfirmed')
        self.assertTrue(result['managed_by_workbench'])
        self.assertFalse(result['node']['online'])
        review = self.desktop(action='preview', operation='clear', node=HOME)
        self.assertEqual(self.daemon.writes, [SELECT])
        result = self.desktop(action='apply', operation='clear', node=HOME, confirm=True,
                              confirmation=review['confirmation'])
        self.assertEqual(result['state'], 'none')
        self.assertEqual(self.cli('status')['state'], 'none')
        self.assertEqual(self.daemon.writes, [SELECT, CLEAR])

    def test_desktop_selection_refresh_lan_and_cli_clear(self):
        self.assertIn(b'src="/tailnet-panel.js"', self.desktop())
        self.assertEqual(self.desktop(action='list')['state'], 'none')
        target = dict(operation='select', node=HOME)
        review = self.desktop(action='preview', **target)
        self.desktop(action='list')
        result = self.desktop(action='apply', **target, confirm=True, confirmation=review['confirmation'])
        self.assertEqual(result['code'], 'review_required')
        review = self.desktop(action='preview', **target)
        self.gateway.lan = True
        result = self.desktop(action='apply', **target, confirm=True, confirmation=review['confirmation'])
        self.assertEqual(result['code'], 'lan_enabled')
        self.gateway.lan = False
        result = self.desktop(action='apply', **target, confirm=True, confirmation=review['confirmation'])
        self.assertEqual(result.get('code'), 'review_required', result)
        review = self.desktop(action='preview', **target)
        self.assertEqual(self.daemon.writes, [])
        result = self.desktop(action='apply', **target, confirm=True, confirmation=review['confirmation'])
        self.assertEqual(result['state'], 'online')
        self.assertTrue(self.cli('status')['managed_by_workbench'])
        self.cli('clear', '--node', HOME, '--confirm')
        self.assertEqual(self.desktop(action='list')['state'], 'none')
        self.assertEqual(self.daemon.writes, [SELECT, CLEAR])

    def test_seen_external_selection_invalidates_review_even_after_restore(self):
        review = self.preview()
        self.daemon.prefs['ExitNodeID'] = 'node-other'
        self.assertEqual(self.cli('status')['state'], 'external')
        self.daemon.prefs['ExitNodeID'] = ''
        self.apply(review, error='review_required')
        self.assertEqual(self.daemon.writes, [])

    def test_cli_preview_replaces_desktop_review_and_changed_gateway_cancels_removal(self):
        target = dict(operation='select', node=HOME)
        review = self.desktop(action='preview', **target)
        code = self.preview()
        result = self.desktop(action='apply', **target, confirm=True, confirmation=review['confirmation'])
        self.assertEqual(result['code'], 'review_required')
        self.assertEqual(self.daemon.writes, [])
        self.apply(code)
        review = self.desktop(action='preview', operation='clear', node=HOME)
        self.app.gateway = SimpleNamespace(listen_host='127.0.0.1', lan=False)
        result = self.desktop(action='apply', operation='clear', node=HOME, confirm=True,
                              confirmation=review['confirmation'])
        self.assertEqual(result['code'], 'review_required')
        self.assertTrue(self.cli('status')['managed_by_workbench'])
        self.assertEqual(self.daemon.writes, [SELECT])

    def test_conflict_and_offline_between_review_and_confirmation(self):
        review = self.preview()
        self.daemon.prefs['ExitNodeAllowLANAccess'] = True
        self.apply(review, error='selection_conflict')
        self.daemon.prefs['ExitNodeAllowLANAccess'] = False
        self.apply(review, error='review_required')
        review = self.preview()
        self.daemon.home['Online'] = False
        self.assertFalse(self.desktop(action='list')['nodes'][0]['online'])
        self.daemon.home['Online'] = True
        self.apply(review, error='review_required')
        self.assertEqual(self.daemon.writes, [])

    def test_tailscale_pause_and_resume_without_an_intermediate_read(self):
        self.daemon.prefs['InternalExitNodePrior'] = ''
        self.apply(self.preview())
        # A Tailscale pause followed by resume can restore the ID between
        # Workbench reads. The daemon still reports the prior selection.
        self.daemon.prefs['InternalExitNodePrior'] = HOME
        result = self.desktop(action='list')
        self.assertEqual(result['state'], 'conflict')
        self.assertFalse(result['managed_by_workbench'])
        self.assertFalse(self.record.exists())
        self.cli('clear', '--node', HOME, '--confirm', error='selection_conflict')
        self.daemon.prefs['ExitNodeID'] = ''
        self.assertEqual(self.cli('status')['state'], 'conflict')
        self.cli('preview', '--node', HOME, error='selection_conflict')
        self.assertEqual(self.daemon.writes, [SELECT])

    def test_manual_reselection_does_not_restore_ownership(self):
        self.apply(self.preview())
        self.daemon.prefs['ExitNodeID'] = 'node-other'
        self.assertEqual(self.desktop(action='list')['ownership'], 'stale')
        self.daemon.prefs['ExitNodeID'] = HOME
        self.assertFalse(self.cli('status')['managed_by_workbench'])
        self.cli('clear', '--node', HOME, '--confirm', error='not_owned')
        self.assertEqual(self.daemon.writes, [SELECT])
