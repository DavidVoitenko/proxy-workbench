"""Owner HTTP and private worker pipes with a synthetic SSH channel on loopback."""

import base64
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui
from proxy_workbench.base import paths
from proxy_workbench.vpn.ssh import port as ssh_port
from tests.support.offline_guard import offline_network


# Exercise the real worker, policy, PID check and SOCKS listener. The SSH
# supervisor is replaced by a private Unix echo socket in the test's temp home.
FAKE = """
import asyncio, json, os, pwd, subprocess, sys
# The installed worker starts outside the checkout with no PYTHONPATH.
sys.path.insert(0, sys.argv.pop(1))
from types import SimpleNamespace
from proxy_workbench import __main__; from proxy_workbench.vpn.ssh import port as ssh_port; from proxy_workbench.vpn.wireguard import port as wireguard_port
from tests.support.offline_guard import offline_network
home = sys.argv.pop(1)
pwd.getpwuid = lambda uid: SimpleNamespace(pw_dir=home)
os.access = lambda *a: True
def forbidden(*args, **kwargs):
    raise AssertionError
subprocess.Popen = forbidden
# Inspect the actual TLS parameters. Simulate only the encrypted stream
# on this private channel, never load a certificate or make an external dial.
import ssl
from httpcore._backends.anyio import AnyIOStream
async def tls(self, ssl_context, server_hostname, timeout):
    assert ssl_context.verify_mode == ssl.CERT_REQUIRED and ssl_context.check_hostname
    assert server_hostname == 'files.example.test'
    return self
AnyIOStream.start_tls = tls
async def echo(reader, writer):
    data = await reader.readexactly(4)
    if data == b'GET ':
        request = data + await reader.readuntil(b'\\r\\n\\r\\n')
        assert request.startswith(b'GET / HTTP/1.1\\r\\nHost: files.example.test\\r\\n')
        assert b'authorization' not in request.lower()
        writer.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: 7\\r\\n\\r\\nprivate')
    else:
        writer.write(data + await reader.readexactly(2))
    await writer.drain()
    writer.close()
async def run(args, plan, password, stop):
    channel = dict(path=home+'/channel', pid=os.getpid())
    async with await asyncio.start_unix_server(echo, channel['path']):
        await ssh_port._listen(args, plan, password, SimpleNamespace(poll=lambda: None), channel, stop, lambda: True)
def start(args, plan):
    password = wireguard_port._password(args.password_stdin).encode()
    with wireguard_port._signals() as stop:
        asyncio.run(run(args, plan, password, stop))
    print(json.dumps({'state':'closed'}), flush=True)
ssh_port._start = start
with offline_network():
    raise SystemExit(__main__.main(sys.argv[1:]))
"""


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class Desktop(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory(
            dir='/private/tmp' if sys.platform == 'darwin' else '/tmp'))).resolve()
        self.home = home
        self.enterContext(patch('pwd.getpwuid', return_value=SimpleNamespace(pw_dir=str(home))))
        self.enterContext(patch.object(os, 'access', return_value=True))
        self.root = home / '.proxy-workbench-ssh'
        self.root.mkdir(mode=0o700)
        self.folder = self.root / 'files'
        self.folder.mkdir(mode=0o700)
        self.spec = dict(server='93.184.216.34', ssh_port=22, user='test', seconds=60,
                         allow='files.example.test=93.184.216.35:443')
        self.profile = self.folder / 'profile.json'
        self.key = self.folder / 'host.pub'
        self.identity = self.folder / 'identity'
        self.profile.write_text(json.dumps(self.spec))
        self.key.write_bytes(b'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes(32)))
        self.identity.write_bytes(b'-----BEGIN OPENSSH PRIVATE KEY-----\nfixture\n-----END OPENSSH PRIVATE KEY-----')
        for path in self.folder.iterdir():
            path.chmod(0o600)
        self.app = SimpleNamespace(mutex=threading.RLock(), data=home, _gui_port=12345,
                                   token='owner', vpn_preview=None, gateway=None)
        self.server = SimpleNamespace(server_port=12345, server_address=('127.0.0.1', 12345), app=self.app)
        self.host = SimpleNamespace(platform=sys.platform, _quitting=False, _quit_lock=threading.Lock(), _open_on_ready=False, _defer_gateway=False,
                                    observer=None, updater=None, instance=None, tray=None, layout=None)
        with patch.object(desktop, 'journal'):
            desktop.DesktopHost.adopt(self.host, self.server)
        self.panel = self.app._ssh_port
        self.addCleanup(self.panel.close)
        self.command = self.enterContext(patch.object(paths, 'worker_command',
                side_effect=lambda *args: [sys.executable, '-B', '-c', FAKE,
                                           str(Path(__file__).resolve().parents[2]), str(home), *args]))
        self.preview = dict(action='preview', profile='files')
        self.transcript = []

    def request(self, data=None, *, status=200, token='owner', url='/', origin='http://127.0.0.1:12345'):
        line = 'POST /api/ssh-port' if data else 'GET ' + url
        body = json.dumps(data).encode() if data else b''
        request = (f'{line} HTTP/1.0\r\nHost: 127.0.0.1:12345\r\nX-Workbench-Token: {token}\r\n'
                   f'Origin: {origin}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode()
        response = BytesIO()
        stream = SimpleNamespace(makefile=lambda *args: BytesIO(request + body), sendall=response.write)
        gui.Handler(stream, ('127.0.0.1', 54321), self.server)
        headers, raw = response.getvalue().split(b'\r\n\r\n', 1)
        self.assertIn(f' {status} '.encode(), headers.splitlines()[0])
        if not data:
            return raw.decode()
        self.assertIn(b'Cache-Control: no-store', headers)
        for secret in (str(self.home), 'PRIVATE KEY', 'fixture', 'sp1.', 'ssh-ed25519 '):
            self.assertNotIn(secret, raw.decode())
        row = json.loads(raw)
        self.transcript.append((data, row))
        return row

    def review(self):
        row = self.request(self.preview)
        self.assertTrue(row['ok'], row)
        self.assertEqual({key: row[key] for key in self.spec}, self.spec)
        self.assertRegex(row['fingerprint'], r'^SHA256:[a-zA-Z0-9+/]{43}$')
        return dict(action='apply', confirm=True, confirmation=row['confirmation'])

    def test_owner_gate_and_private_folders(self):
        self.request(self.preview, status=403, token='wrong')
        self.request(self.preview, status=403, origin='https://other.example')
        self.server.server_address = ('0.0.0.0', 12345)
        self.request(self.preview, status=404)
        self.server.server_address = ('127.0.0.1', 12345)
        del self.app._ssh_port
        self.assertNotIn('src="/ssh-port.js"', self.request())
        self.request(self.preview, status=404)
        self.app._ssh_port = self.panel
        self.app.gateway = SimpleNamespace(lan=True)
        self.assertEqual(self.request(self.preview)['code'], 'lan_enabled')
        self.app.gateway = None
        (self.root / 'link').symlink_to(self.folder, target_is_directory=True)
        self.assertEqual(self.request(dict(action='list'))['profiles'], ['files'])
        for name in ('link', '../files', '.', str(self.folder), 'FILES', [], None):
            self.assertFalse(self.request(dict(self.preview, profile=name))['ok'])
        for path in (self.folder, self.root, self.identity, self.profile):
            mode = path.stat().st_mode & 0o777
            path.chmod(mode | 0o040)
            self.assertFalse(self.request(self.preview)['ok'])
            path.chmod(mode)
        self.root.rename(self.home / 'elsewhere')
        self.root.symlink_to(self.home / 'elsewhere', target_is_directory=True)
        self.assertFalse(self.request(self.preview)['ok'])
        self.command.assert_not_called()

    def test_fixed_scope_and_confirmation(self):
        for change in (dict(path='/tmp/foo'), dict(allow=self.spec['allow']), dict(identity='key')):
            self.assertFalse(self.request(dict(self.preview, **change))['ok'])
        for change in (dict(confirm=1), dict(confirmation='wrong'), dict(profile='other')):
            apply = self.review()
            self.assertFalse(self.request(dict(apply, **change))['ok'])
            self.assertFalse(self.request(apply)['ok'])
        apply = self.review()
        self.app._host_vpn_generation = 1
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        apply = self.review()
        with patch('time.monotonic', return_value=self.panel.review.expires):
            self.assertEqual(self.request(apply)['code'], 'stale_review')
        for path in (self.profile, self.identity, self.key):
            apply = self.review()
            path.write_bytes(path.read_bytes() + b'\n')
            self.assertFalse(self.request(apply)['ok'])
        for change in (dict(allow='127.0.0.1:443'), dict(server='localhost'), dict(seconds=True),
                       dict(allow=['93.184.216.34:443']), dict(identity='other'), dict(ssh_port=0)):
            self.profile.write_text(json.dumps(dict(self.spec, **change)))
            self.assertFalse(self.request(self.preview)['ok'])
        self.profile.write_text('{"ssh_port":2222,' + json.dumps(self.spec)[1:])
        self.assertFalse(self.request(self.preview)['ok'])
        self.command.assert_not_called()

    def test_unverified_worker(self):
        for text, code in (('', 'ssh_unavailable'), ('{"state":"listening","port":9999}', 'listener_unverified')):
            self.command.side_effect = lambda *args: [sys.executable, '-c',
                f'import sys; sys.stdin.read(); print({text!r}, flush=True)' if text else 'import sys; sys.stdin.read()']
            row = self.request(self.review())
            self.assertEqual(row, {'ok': False, 'code': code})
            self.assertIsNone(self.panel.child)
            self.assertIsNone(self.panel.session)

    def test_shutdown_and_lost_owner(self):
        for cause in ('pipe', 'gateway', 'profile', 'close'):
            row = self.request(self.review())
            self.assertTrue(row['ok'], row)
            child = self.panel.child
            self.assertFalse(self.request(dict(action='stop', session='wrong'))['ok'])
            self.assertFalse(self.request(self.preview)['ok'])
            if cause == 'pipe':
                child.owner.close()
            elif cause == 'gateway':
                self.app.gateway = SimpleNamespace(lan=True)
            elif cause == 'profile':
                self.profile.write_text(json.dumps(self.spec) + '\n')
            else:
                self.panel.close()
                self.request(self.preview, status=404)
            child.process.wait(5)
            if cause != 'close':
                self.request(dict(action='status'))
                self.assertIsNone(self.panel.child)
                self.app.gateway = None

    def test_https_requires_the_live_reviewed_session(self):
        check = {'action': 'check', 'session': 'wrong'}
        self.assertFalse(self.request(check)['ok'])
        row = self.request(self.review())
        self.assertFalse(self.request(check)['ok'])
        check['session'] = row['session']
        for field in ('url', 'allow', 'password', 'port', 'profile', 'method', 'expected_status'):
            self.assertFalse(self.request(dict(check, **{field: 'override'}))['ok'])
        self.assertNotIn('https', self.request({'action': 'status'}))
        self.assertEqual(self.request(check)['https'], {'result': 'checking'})
        self.app._host_vpn_generation = 1
        self.assertNotIn('https', self.request({'action': 'status'}))
        self.assertIsNone(self.panel.child)
        self.assertFalse(self.request(check)['ok'])

    def test_gateway_to_loopback(self):
        self.assertIn('src="/ssh-port.js"', self.request())
        self.assertEqual(self.request(dict(action='status'))['state'], 'closed')
        self.assertEqual(self.request(dict(action='list'))['profiles'], ['files'])
        apply = self.review()
        self.command.assert_not_called()
        row = self.request(apply)
        self.assertEqual(row.get('state'), 'listening', row)
        self.assertRegex(row['password'], r'^[A-Za-z0-9_-]{32}$')
        for value in (str(self.identity), self.spec['allow'], 'sp1.', apply['confirmation'], row['password']):
            self.assertNotIn(value, repr(self.command.call_args))
        with socket.create_connection(('127.0.0.1', row['port']), timeout=3) as sock:
            sock.sendall(b'\x05\x01\x02\x01\x09workbench\x03bad')
            with sock.makefile('rb') as stream:
                self.assertEqual(stream.read(4), b'\x05\x02\x01\x01')
        for name, succeeds in ((b'other.example.test', False), (b'files.example.test', True)):
            with socket.create_connection(('127.0.0.1', row['port']), timeout=3) as sock:
                password = row['password'].encode()
                sock.sendall(b'\x05\x01\x02\x01\x09workbench' + bytes([len(password)]) + password
                             + b'\x05\x01\x00\x03' + bytes([len(name)]) + name + (443).to_bytes(2, 'big'))
                with sock.makefile('rb') as stream:
                    self.assertEqual(stream.read(4), b'\x05\x02\x01\x00')
                    self.assertEqual(stream.read(10)[1], 0 if succeeds else 2)
                    if succeeds:
                        sock.sendall(b'marker')
                        self.assertEqual(stream.read(6), b'marker')
        checked = self.request({'action': 'check', 'session': row['session']})
        self.assertEqual(checked['https'], {'result': 'checking'})
        deadline = time.monotonic() + 6
        while checked['https']['result'] == 'checking' and time.monotonic() < deadline:
            time.sleep(.1)
            checked = self.request({'action': 'status'})
        self.assertEqual(checked['https']['result'], 'passed', checked)
        self.assertEqual((checked['https']['status'], checked['https']['bytes']), (200, 7))
        for _, reply in self.transcript[4:]:
            for forbidden in ('password', row['password'], 'private', 'files.example.test'):
                self.assertNotIn(forbidden, json.dumps(reply))
        self.assertNotIn('password', self.request({'action': 'status'}))
        self.assertTrue(self.request(dict(action='stop', session=row['session']))['ok'])
        self.assertIsNone(self.panel.child)
        if shutil.which('node'):
            self.controls()

    def controls(self):
        from tests.web.test_vpn_observe_ui import DOM
        from tests.support.web_support import node_ok
        setup = DOM.split('const api =', 1)[0] + 'const transcript = ' + json.dumps(self.transcript) + ';'
        node_ok(setup + """
const secret = transcript[3][1].password;
const api = async (path, body) => {
  assert.equal(path, '/api/ssh-port');
  const [expected, result] = transcript.shift();
  assert.deepEqual(body, expected);
  return result;
};
""" + self.request(url='/ssh-port.js') + """
(async () => {
  const panel = $('ssh-port');
  const flush = () => new Promise(resolve => setImmediate(resolve));
  const button = key => panel.tree.find(el => el.tag === 'button' && el.textContent === key);
  async function click(key) {
    const btn = button(key);
    assert.ok(btn && !btn.disabled && !btn.hidden, key);
    btn.dispatchEvent({type:'click'});
    await flush();
  }
  await flush();
  await click('sshPort.load');
  await click('sshPort.preview');
  const dialog = panel.querySelector('dialog'), check = dialog.querySelector('input');
  assert.ok(dialog.open && button('sshPort.start').disabled);
  assert.match(dialog.textContent, /SHA256:/);
  assert.match(dialog.textContent, /files.example.test/);
  check.checked = true; check.dispatchEvent({type:'change'});
  await click('sshPort.start');
  assert.ok(!panel.textContent.includes(secret));
  await click('notice.checkNow · HTTPS GET / → 200');
  assert.match(panel.textContent, /notice.checking/);
  while (panel.textContent.includes('notice.checking')) await click('wireguardPort.refresh');
  assert.match(panel.textContent, /attempt.state.passed.*HTTP 200.*7 traffic.bytes/);
  assert.ok(!panel.textContent.includes(secret));
  await click('wireguardPort.show');
  assert.ok(panel.textContent.includes(secret));
  await click('wireguardPort.refresh');
  await click('wireguardPort.stop');
  assert.ok(!panel.textContent.includes(secret));
  assert.ok(!panel.textContent.includes('HTTP 200'));
  assert.equal(transcript.length, 0);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
