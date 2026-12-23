"""Owner HTTP route, shipped Desktop controls and simulated Windows RAS only."""
import ctypes
from io import BytesIO
import json
import os
import shutil
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.vpn import host_vpn_panel as panel
from proxy_workbench.vpn.windows import host_vpn as ras
from tests.vpn.test_host_vpn_windows185 import BOOK, FakeWin32, GUID, NAME


LIST = dict(action='list')


class DesktopRAS(unittest.TestCase):
    def setUp(self):
        self.win = win = FakeWin32()
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='1'))
        for module in (gui, panel):
            self.enterContext(patch.object(module, 'sys', SimpleNamespace(platform='win32')))
        self.dll = self.enterContext(patch.object(ctypes, 'WinDLL', return_value=win.api, create=True))
        self.enterContext(patch.object(ctypes, 'set_last_error', lambda n: setattr(win.error, 'code', n), create=True))
        self.enterContext(patch.object(ctypes, 'get_last_error', lambda: win.error.code, create=True))
        self.gateway = SimpleNamespace(listen_host='127.0.0.1', lan=False)
        self.app = SimpleNamespace(token='owner', mutex=threading.Lock(), _gui_port=12345,
                                   gateway=self.gateway, vpn_preview=None)
        self.addCleanup(panel.close, self.app)
        self.transcript = []

    def request(self, data=None, *, status=200, token='owner', url='/', host='127.0.0.1'):
        line = 'POST /api/host-vpn' if data else 'GET ' + url
        body = json.dumps(data).encode() if data else b''
        request = (f'{line} HTTP/1.0\r\nHost: 127.0.0.1:12345\r\nX-Workbench-Token: {token}\r\n'
                   f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode()
        response = BytesIO()
        stream = SimpleNamespace(makefile=lambda *args: BytesIO(request + body), sendall=response.write)
        server = SimpleNamespace(app=self.app, server_port=12345, server_address=(host, 12345))
        gui.Handler(stream, ('127.0.0.1', 56789), server)
        headers, raw = response.getvalue().split(b'\r\n\r\n', 1)
        self.assertIn(f' {status} '.encode(), headers.splitlines()[0])
        if not data:
            return raw.decode()
        text = raw.decode()
        for private in (NAME, 'Private', '.pbk', 'correlation', 'luid', 'revision', 'secret'):
            self.assertNotIn(private, text)
        # Match the field name, not incidental text in opaque confirmation values.
        self.assertNotRegex(text, r'"pbk"\s*:')
        result = json.loads(raw)
        self.transcript.append((data, result))
        return result

    def review(self, operation='connect'):
        request = dict(action='preview', operation=operation, uuid=GUID)
        row = self.request(request)
        self.assertTrue(row['ok'], row)
        self.assertEqual(row['expires_in'], 60)
        self.assertEqual(row['uuid'], GUID)
        return dict(request, action='apply', confirm=True, confirmation=row['confirmation'])

    def test_owner_route_and_controls(self):
        html = self.request()
        self.assertIn('src="/host-vpn.js" data-host-vpn-platform="win32"', html)
        self.assertNotIn('src="/wireguard-panel.js"', html)
        self.dll.assert_not_called()
        self.assertEqual(self.request(LIST)['profiles'], [
            dict(uuid=GUID, state='inactive', type='vpn', managed_by_workbench=False)])
        apply = self.review()
        self.win.api.RasDialDlgW.assert_not_called()
        self.assertEqual(self.request(apply)['state'], 'activated')
        self.assertEqual(self.win.api.RasDialDlgW.call_args.args[:3], (BOOK, NAME, None))
        self.assertTrue(self.request(LIST)['profiles'][0]['managed_by_workbench'])
        self.assertFalse(ras.desktop_snapshot(None)['profiles'][0]['managed_by_workbench'])
        self.win.api.OpenEventW.assert_not_called()
        self.assertFalse(ras.execute('status', GUID, 1, None)['profiles'][0]['managed_by_workbench'])
        stop = self.review('disconnect')
        self.win.api.RasHangUpW.assert_not_called()
        self.assertEqual(self.request(stop)['state'], 'deactivated')
        self.assertEqual(self.request(LIST)['active_profiles'], 0)
        self.win.api.RasHangUpW.assert_called_once_with(self.win.handle)
        if shutil.which('node'):
            self.replay_controls()

    def replay_controls(self):
        from tests.web.test_vpn_observe_ui import DOM
        from tests.support.web_support import node_ok
        setup = DOM.split('const api =', 1)[0] + 'const transcript = ' + json.dumps(self.transcript) + ';'
        node_ok(setup + """
document.currentScript = {dataset:{hostVpnPlatform:'win32'}};
const api = async (endpoint, body) => {
  assert.equal(endpoint, '/api/host-vpn');
  const [expected, result] = transcript.shift();
  assert.deepEqual(body, expected);
  return result;
};
""" + self.request(url='/host-vpn.js') + """
(async () => {
  const panel = $('host-vpn'), select = panel.querySelector('select'), dialog = panel.querySelector('dialog');
  async function click(key) {
    const button = panel.tree.find(el => el.tag === 'button' && el.textContent === 'hostVpn.' + key);
    assert.ok(button && !button.hidden && !button.disabled, key);
    button.dispatchEvent({type:'click'});
    await new Promise(resolve => setImmediate(resolve));
  }
  assert.equal(transcript.length, 7);
  assert.equal(panel.querySelector('h2').textContent, 'winHost.title');
  await click('load');
  for (const change of ['Connect', 'Disconnect']) {
    select.value = '0';
    select.dispatchEvent({type:'change'});
    await click('preview' + change);
    assert.ok(dialog.open);
    assert.ok(dialog.textContent.includes(transcript[0][0].uuid));
    assert.ok(dialog.textContent.includes('winHost.' + change.toLowerCase() + 'Warning'));
    await click('confirm' + change);
    assert.ok(!dialog.open);
    await click('refresh');
  }
  assert.equal(transcript.length, 0);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")

    def test_local_opt_in_no_elevation_or_extra_fields(self):
        self.request(LIST, token='bad', status=403)
        self.request(LIST, host='0.0.0.0', status=404)
        with patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='0'):
            self.assertNotIn('/host-vpn.js', self.request())
            self.request(LIST, status=404)
        self.gateway.lan = True
        self.assertEqual(self.request(LIST)['code'], 'lan_enabled')
        self.gateway.lan = False
        self.assertEqual(self.request(dict(LIST, password='secret'))['code'], 'invalid_request')
        self.dll.assert_not_called()
        self.win.elevated = True
        self.assertEqual(self.request(LIST)['code'], 'ordinary_user_required')
        self.win.api.RasEnumEntriesW.assert_not_called()
        self.win.elevated, self.win.flags = False, 1
        self.assertEqual(self.request(LIST)['profiles'], [])

    def test_scope_and_expiry(self):
        for change in (dict(confirm=1), dict(confirmation='wrong'), dict(operation='disconnect'),
                       dict(uuid=GUID[:-1] + '0'), dict(uuid='bad'), dict(extra=1)):
            apply = self.review()
            self.assertFalse(self.request(dict(apply, **change))['ok'])
            self.assertFalse(self.request(apply)['ok'])
        apply = self.review()
        self.request(LIST)
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        first, second = self.review(), self.review()
        self.assertEqual(self.request(first)['code'], 'stale_review')
        self.assertEqual(self.request(second)['code'], 'stale_review')
        apply = self.review()
        with patch.object(panel, '_TTL', 0):
            self.assertEqual(self.request(apply)['code'], 'stale_review')
        apply = self.review()
        panel.power(self.app, 'sleep')
        panel.power(self.app, 'wake')
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        apply = self.review()
        self.app.gateway = None
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        self.win.api.RasDialDlgW.assert_not_called()

    def test_changed_profile_before_dial(self):
        apply = self.review()

        def edited(*args):
            result = self.win.RasGetEntryPropertiesW(*args)
            args[2][8] = bytes([1])
            return result
        self.win.api.RasGetEntryPropertiesW.side_effect = edited
        self.assertEqual(self.request(apply)['code'], 'state_changed')
        self.win.api.RasDialDlgW.assert_not_called()

    def test_native_cancel_and_parallel_tab(self):
        apply = self.review()

        def dialog(*args):
            self.assertEqual(self.request(LIST)['code'], 'busy')
            self.assertEqual(self.request(apply)['code'], 'busy')
            return False
        self.win.api.RasDialDlgW.side_effect = dialog
        self.assertEqual(self.request(apply)['code'], 'win_activation')
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        self.win.api.RasDialDlgW.assert_called_once()
        self.win.api.RasHangUpW.assert_not_called()

    def test_external_and_replaced_sessions(self):
        self.win.active = True
        self.assertFalse(self.request(LIST)['profiles'][0]['managed_by_workbench'])
        for operation in ('disconnect', 'connect'):
            self.assertFalse(self.request(dict(action='preview', operation=operation, uuid=GUID))['ok'])
        self.win.active = False
        self.assertTrue(self.request(self.review())['ok'])
        stop = self.review('disconnect')
        self.win.correlation += 1
        self.assertFalse(self.request(stop)['ok'])
        self.assertFalse(self.request(LIST)['profiles'][0]['managed_by_workbench'])
        self.win.api.RasHangUpW.assert_not_called()

    def test_replacement_during_final_stop_check(self):
        self.assertTrue(self.request(self.review())['ok'])
        stop = self.review('disconnect')
        reads = 0

        def changed(*args):
            nonlocal reads
            reads += 1
            if reads == 2:
                self.win.correlation += 1
            return self.win.RasEnumConnectionsW(*args)

        self.win.api.RasEnumConnectionsW.side_effect = changed
        self.assertEqual(self.request(stop)['code'], 'win_identity')
        self.win.api.RasHangUpW.assert_not_called()

    def test_sleep_during_modal_dialog_never_claims_late_connection(self):
        def dialog(*args):
            panel.power(self.app, 'sleep')
            panel.power(self.app, 'wake')
            return self.win.RasDialDlgW(*args)

        self.win.api.RasDialDlgW.side_effect = dialog
        self.assertFalse(self.request(self.review())['ok'])
        self.assertTrue(self.app._host_vpn_holder.ended.wait(2))
        self.assertFalse(self.request(LIST)['profiles'][0]['managed_by_workbench'])
        self.win.api.RasHangUpW.assert_not_called()

    def test_loss_event_after_review_with_same_handle(self):
        self.assertTrue(self.request(self.review())['ok'])
        stop = self.review('disconnect')
        self.win.watch[self.win.handle, 2].set()
        self.assertFalse(self.request(stop)['ok'])
        self.assertTrue(self.app._host_vpn_holder.ended.wait(2))
        self.win.api.RasHangUpW.assert_not_called()

    def test_quit_releases_control_without_disconnect(self):
        self.assertTrue(self.request(self.review())['ok'])
        stop = self.review('disconnect')
        holder = self.app._host_vpn_holder
        panel.close(self.app)
        self.assertTrue(holder.ended.is_set())
        self.assertEqual(self.request(stop)['code'], 'disabled')
        self.assertTrue(self.win.active)
        self.win.api.RasHangUpW.assert_not_called()
