"""Owner Desktop via in-memory HTTP and synthetic Linux D-Bus only."""
from io import BytesIO
import json
import os
import shutil
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.vpn import host_vpn_panel
from proxy_workbench.vpn.wireguard import panel as wireguard_panel
from tests.vpn.wireguard import test_wireguard_service149 as fixture
from tests.vpn.wireguard.test_wireguard_profile import Case, PRIVATE


@unittest.skipUnless(os.name == 'posix', 'private POSIX runtime')
class Desktop(Case):
    # Reuse the CLI's adapter fixtures without inheriting its test cases.
    rows = fixture.WireGuardService.rows
    bus = fixture.WireGuardService.bus
    register_bus = fixture.WireGuardService.register_bus

    def setUp(self):
        fixture.WireGuardService.setUp(self)
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='1'))
        for module in (gui, host_vpn_panel, wireguard_panel):
            self.enterContext(patch.object(module, 'sys', SimpleNamespace(platform='linux')))
        self.clock = self.enterContext(patch.object(host_vpn_panel, '_now', return_value=100))
        self.gateway = SimpleNamespace(listen_host='127.0.0.1', lan=False)
        self.app = SimpleNamespace(token='owner', mutex=threading.Lock(), _gui_port=12345,
                                   gateway=self.gateway, vpn_preview=None)
        self.transcript = []

    def request(self, data=None, *, status=200, token='owner', url='/'):
        line = 'POST /api/wireguard-panel' if data else 'GET ' + url
        body = json.dumps(data).encode() if data else b''
        request = (f'{line} HTTP/1.0\r\nHost: 127.0.0.1:12345\r\nX-Workbench-Token: {token}\r\n'
                   f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode()
        response = BytesIO()
        stream = SimpleNamespace(makefile=lambda *args: BytesIO(request + body), sendall=response.write)
        server = SimpleNamespace(app=self.app, server_port=12345, server_address=('127.0.0.1', 12345))
        gui.Handler(stream, ('127.0.0.1', 54321), server)
        headers, raw = response.getvalue().split(b'\r\n\r\n', 1)
        self.assertIn(f' {status} '.encode(), headers.splitlines()[0])
        if not data:
            return raw.decode()
        self.assertClean(raw.decode())
        for private in (str(self.source), 'register_preview', 'service_preview', 'm1.', 's1.'):
            self.assertNotIn(private, raw.decode())
        result = json.loads(raw)
        self.transcript.append((data, result))
        return result

    def preview(self, operation='register'):
        target = dict(path=str(self.source)) if operation == 'register' else dict(uuid=self.uuid)
        row = self.request(dict(action='preview', operation=operation, **target))
        self.assertTrue(row['ok'], row)
        self.uuid = row['uuid']
        return dict(action='apply', operation=operation, uuid=self.uuid,
                    confirm=True, confirmation=row['confirmation'])

    def status(self):
        return self.request(dict(action='status', uuid=self.uuid))

    def test_owner_lifecycle(self):
        self.assertIn('src="/wireguard-panel.js"', self.request())
        self.failure = 'revision'
        register = self.preview()
        self.assertFalse(self.runtime.exists())
        self.assertTrue(self.request(register)['service_available'])
        connect = self.preview('connect')
        self.assertFalse(self.changes)
        self.assertEqual(self.request(connect)['code'], 'connected')
        self.assertTrue(self.status()['managed_by_workbench'])
        stop = self.preview('disconnect')
        self.assertEqual(self.request(stop)['code'], 'disconnected')
        self.assertEqual(self.changes, [('ActivateConnection', fixture.SETTINGS),
                                        ('DeactivateConnection', fixture.ACTIVE)])
        self.assertEqual(self.status()['state'], 'inactive')
        if shutil.which('node'):
            self.check_controls()

    def check_controls(self):
        # Replay the exact HTTP transcript through the shipped script and
        # verify that each click emits the expected request, in order.
        from tests.web.test_vpn_observe_ui import DOM
        from tests.support.web_support import node_ok
        setup = DOM.split('const api =', 1)[0] + 'const transcript = ' + json.dumps(self.transcript) + ';'
        node_ok(setup + """
const api = async (endpoint, body) => {
  assert.equal(endpoint, '/api/wireguard-panel');
  const [expected, result] = transcript.shift();
  assert.deepEqual(body, expected);
  return result;
};
""" + self.request(url='/wireguard-panel.js') + """
(async () => {
  const panel = $('wireguard-panel'), input = $('wireguard-path');
  async function click(label) {
    const btn = panel.tree.find(el => el.tag === 'button' && el.textContent === label);
    assert.ok(btn && !btn.disabled && !btn.hidden, label);
    btn.dispatchEvent({type:'click'});
    await new Promise(resolve => setImmediate(resolve));
  }
  assert.equal(transcript.length, 8);
  input.value = transcript[0][0].path;
  input.dispatchEvent({type:'input'});
  await click('wireguard.review');
  assert.ok(panel.querySelector('dialog').open);
  await click('wireguard.register');
  assert.equal(input.value, '');
  await click('hostVpn.previewConnect');
  await click('hostVpn.confirmConnect');
  await click('hostVpn.refresh');
  await click('hostVpn.previewDisconnect');
  await click('hostVpn.confirmDisconnect');
  await click('hostVpn.refresh');
  assert.equal(transcript.length, 0);
  assert.ok(!panel.querySelector('dialog').open);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")

    def test_owner_gate_and_review_binding(self):
        payload = dict(action='preview', operation='register', path=str(self.source))
        self.request(payload, status=403, token='wrong')
        with patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='0'):
            self.request(payload, status=404)
            self.assertNotIn('src="/wireguard-panel.js"', self.request())
        self.assertEqual(self.request(dict(payload, private_key=PRIVATE))['code'], 'invalid_request')
        self.assertEqual(self.request(dict(payload, path='client.conf'))['code'], 'invalid_request')
        fixture.register._serialize.assert_not_called()
        for change in (dict(confirm=1), dict(operation='connect'), dict(confirmation='wrong'),
                       dict(uuid='wrong'), dict(path=str(self.source))):
            apply = self.preview()
            self.assertFalse(self.request(dict(apply, **change))['ok'])
            self.assertFalse(self.request(apply)['ok'])
        apply = self.preview()
        self.clock.return_value += 60
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        apply = self.preview()
        self.source.write_bytes(self.source.read_bytes() + b'# changed\n')
        self.assertEqual(self.request(apply)['code'], 'preview_changed')
        self.assertFalse(self.runtime.exists())

    def test_wake_requires_fresh_confirmation_even_within_one_minute(self):
        apply = self.preview()
        host_vpn_panel.power(self.app, 'sleep')
        self.assertIsNone(self.app._wireguard_review)
        host_vpn_panel.power(self.app, 'wake')
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        self.assertFalse(self.runtime.exists())
        self.assertTrue(self.request(self.preview())['ok'])
        connect = self.preview('connect')
        def wake_before_activation(*args):
            host_vpn_panel.power(self.app, 'wake')
            return b"reviewed", 0
        with patch.object(fixture.register, 'registration_settings', side_effect=wake_before_activation):
            self.assertEqual(self.request(connect)['code'], 'stale_review')
        self.assertFalse(self.changes)
        self.preview('connect')
        host_vpn_panel.close(self.app)
        self.assertIsNone(self.app._wireguard_review)

    def test_lan_rechecked_before_system_change(self):
        apply = self.preview()
        def enable_lan(*args):
            self.gateway.lan = True
            return fixture.Mock()
        with patch.object(fixture.register, '_serialize', side_effect=enable_lan):
            self.assertEqual(self.request(apply)['code'], 'lan_enabled')
        self.assertFalse(self.runtime.exists() and list(self.runtime.iterdir()))
        self.gateway.lan = False
        self.assertTrue(self.request(self.preview())['ok'])
        connect = self.preview('connect')
        with patch.object(fixture.register, 'registration_settings', side_effect=lambda *args: (enable_lan(), 0)):
            self.assertEqual(self.request(connect)['code'], 'lan_enabled')
        self.assertEqual(self.status()['code'], 'lan_enabled')
        self.assertFalse(self.changes)

    def test_stop_does_not_follow_another_activation(self):
        self.assertTrue(self.request(self.preview())['ok'])
        self.assertTrue(self.request(self.preview('connect'))['ok'])
        stop = self.preview('disconnect')
        self.sessions[fixture.ACTIVE + '1'] = self.sessions.pop(fixture.ACTIVE)
        self.assertEqual(self.request(stop)['code'], 'state_changed')
        self.assertFalse(self.status()['managed_by_workbench'])
        self.assertEqual(self.changes, [('ActivateConnection', fixture.SETTINGS)])
        self.revision += 1
        self.assertEqual(self.status()['code'], 'state_changed')
