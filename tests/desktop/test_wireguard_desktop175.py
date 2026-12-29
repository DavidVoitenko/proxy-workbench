"""Owner HTTP and CLI over private pipes. Only the core and socket are synthetic."""
from io import BytesIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui
from proxy_workbench.vpn.wireguard import port_panel as panel
from tests.vpn.wireguard.test_wireguard_profile import Case, FULL, PRIVATE


# Run the actual CLI parser, profile checks, confirmation, signals and monitor.
# Never bind a port or start a real core, even on a developer's machine.
FAKE = """
from contextlib import nullcontext
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock
from proxy_workbench import __main__; from proxy_workbench.vpn.wireguard import port, port_runtime as runtime
port.os = SimpleNamespace(getuid=lambda:1000, geteuid=lambda:1000, getgid=lambda:1000, getegid=lambda:1000)
port.vpn_distribution.resolve_pinned = lambda data: (data/'core','1'*64,'v1.19.35')
runtime.verified_core = lambda *args: nullcontext('fake')
runtime.start = lambda *args: nullcontext(SimpleNamespace(poll=lambda:None))
sock = MagicMock()
sock.__enter__.return_value = sock
sock.getsockname.return_value = ('127.0.0.1', 35124)
port.socket = SimpleNamespace(socket=lambda *args: sock, AF_INET=2, SOCK_STREAM=1)
raise SystemExit(__main__.main(sys.argv[1:]))
"""


@unittest.skipUnless(sys.platform in ('linux', 'darwin'), 'private POSIX pipes')
class Desktop(Case):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = home / 'client.conf'
        self.source.write_text(FULL)
        self.source.chmod(0o600)
        self.app = SimpleNamespace(mutex=threading.RLock(), data=home, _gui_port=12345,
                                   token='owner', vpn_preview=None, gateway=None)
        self.server = SimpleNamespace(server_port=12345, server_address=('127.0.0.1', 12345), app=self.app)
        self.host = SimpleNamespace(platform=sys.platform, _quitting=False, _quit_lock=threading.Lock(), _open_on_ready=False, _defer_gateway=False,
                                    observer=None, updater=None, instance=None, tray=None, layout=None)
        with patch.object(desktop, 'journal'):
            desktop.DesktopHost.adopt(self.host, self.server)
        self.panel = self.app._wireguard_port
        self.addCleanup(self.panel.close)
        self.command = self.enterContext(patch.object(panel.paths, 'worker_command',
                side_effect=lambda *args: [sys.executable, '-c', FAKE, *args]))
        self.preview = dict(action='preview', path=str(self.source), target='files.example.test=192.0.2.3:443',
                            seconds=60)
        self.transcript = []

    def request(self, data=None, *, status=200, token='owner', url='/', origin='http://127.0.0.1:12345'):
        line = 'POST /api/wireguard-port' if data else 'GET ' + url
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
        self.assertClean(raw.decode())
        for secret in (str(self.source), 'files.example.test', 'wp1.'):
            self.assertNotIn(secret, raw.decode())
        row = json.loads(raw)
        self.transcript.append((data, row))
        return row

    def review(self):
        row = self.request(self.preview)
        self.assertTrue(row['ok'], row)
        self.assertIsNone(self.panel.child)
        return dict(action='apply', confirm=True, confirmation=row['confirmation'])

    def test_owner_gate(self):
        self.request(self.preview, status=403, token='wrong')
        self.request(self.preview, status=403, origin='https://other.example')
        self.server.server_address = ('0.0.0.0', 12345)
        self.request(self.preview, status=404)
        self.server.server_address = ('127.0.0.1', 12345)
        del self.app._wireguard_port
        self.assertNotIn('src="/wireguard-port.js"', self.request())
        self.request(self.preview, status=404)
        self.app._wireguard_port = self.panel
        self.app.gateway = SimpleNamespace(lan=True)
        self.assertEqual(self.request(self.preview)['code'], 'lan_enabled')
        self.app.gateway = None
        for change in (dict(path='relative.conf'), dict(seconds=True), dict(seconds=86401), dict(key=PRIVATE)):
            self.assertEqual(self.request(dict(self.preview, **change))['code'], 'invalid_request')
        self.command.assert_not_called()

    def test_bound_and_single_use(self):
        self.assertFalse(self.request(dict(self.preview, target='*.example.test:443'))['ok'])
        for change in (dict(confirm=1), dict(confirmation='wrong'), dict(target='192.0.2.4:80')):
            apply = self.review()
            self.assertFalse(self.request(dict(apply, **change))['ok'])
            self.assertFalse(self.request(apply)['ok'])
        apply = self.review()
        self.app._host_vpn_generation = 1
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        apply = self.review()
        self.source.write_text(FULL + '# change\n')
        self.assertEqual(self.request(apply)['code'], 'review_changed')
        self.source.chmod(0o644)
        self.assertEqual(self.request(self.preview)['code'], 'private_conf_required')
        self.assertIsNone(self.panel.child)

    def test_status_and_close(self):
        self.assertIn('src="/wireguard-port.js"', self.request())
        self.assertEqual(self.request(dict(action='status'))['state'], 'closed')
        apply = self.review()
        self.assertTrue(self.panel.review)
        row = self.request(apply)
        self.assertEqual(row['state'], 'listening')
        self.assertEqual(row['port'], 35124)
        self.assertRegex(row['password'], r'^[A-Za-z0-9_-]{32}$')
        child = self.panel.child.process
        for value in (str(self.source), self.preview['target'], 'wp1.', apply['confirmation'], row['password']):
            self.assertNotIn(value, repr(child.args))
        self.assertNotIn('password', self.request(dict(action='status')))
        self.assertTrue(self.request(dict(action='stop', session=row['session']))['ok'])
        self.assertEqual(child.poll(), 0)
        if shutil.which('node'):
            self.controls()

    def test_shutdown_and_lost_parent(self):
        for close in (False, True):
            row = self.request(self.review())
            self.assertTrue(row['ok'], row)
            child = self.panel.child
            self.assertFalse(self.request(dict(action='stop', session='wrong'))['ok'])
            self.assertFalse(self.request(self.preview)['ok'])
            if close:
                self.panel.close()
                self.request(self.preview, status=404)
            else:
                child.owner.close()
                self.assertEqual(child.process.wait(5), 0)
                self.assertEqual(self.request(dict(action='status'))['state'], 'closed')
            self.assertEqual(child.process.poll(), 0)

    def controls(self):
        from tests.web.test_vpn_observe_ui import DOM
        from tests.support.web_support import node_ok
        setup = DOM.split('const api =', 1)[0] + 'const transcript = ' + json.dumps(self.transcript) + ';'
        node_ok(setup + """
const password = transcript[2][1].password;
const api = async (path, body) => {
  assert.equal(path, '/api/wireguard-port');
  const [expected, result] = transcript.shift();
  assert.deepEqual(body, expected);
  return result;
};
""" + self.request(url='/wireguard-port.js') + """
(async () => {
  const panel = $('wireguard-port');
  const flush = () => new Promise(resolve => setImmediate(resolve));
  async function click(key) {
    const btn = panel.tree.find(el => el.tag === 'button' && el.textContent === 'wireguardPort.' + key);
    assert.ok(btn && !btn.disabled && !btn.hidden, key);
    btn.dispatchEvent({type:'click'});
    await flush();
  }
  await flush();
  for (const key of ['path','target','seconds']) {
    const el = $('wireguard-port-' + key);
    el.value = transcript[0][0][key];
    el.dispatchEvent({type:'input'});
  }
  await click('preview');
  assert.ok(panel.querySelector('dialog').open);
  await click('start');
  assert.ok(!panel.textContent.includes(password));
  await click('show');
  assert.ok(panel.textContent.includes(password));
  await click('refresh');
  await click('stop');
  assert.ok(!panel.textContent.includes(password));
  assert.equal(transcript.length, 0);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
