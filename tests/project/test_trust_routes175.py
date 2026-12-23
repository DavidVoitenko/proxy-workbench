"""Desktop with synthetic associations, two local sinks and no live network calls."""
import json
import shutil
import socket
import unittest

from tests.support import web_support as web
from tests.vpn.sharing.test_network_trust_port164 import PortFixture
from tests.web.test_personal_ui import HARNESS
from tests.project.test_trust_selection169 import OFFICE


class NetworkExits(PortFixture):
    def remember(self, view):
        return self.action('save-exit', confirm=True, revision=view['revision'], port=view['port']['number'])

    def setUp(self):
        super().setUp()
        self.first = self.desk.listener
        view = self.remember(self.trusted)
        self.assertEqual(view['port']['exit'], 1)
        self.post('personal/disconnect')
        self.link = OFFICE
        view = self.action('observe-live', confirm=True)
        self.action('trust', confirm=True, revision=view['revision'], vpn='optional')
        self.second = self.enterContext(socket.socket())
        self.second.bind(('127.0.0.1', 0))
        self.second.listen()
        self.second.settimeout(3)
        text = f'http://other:private-pass@private.invalid:{self.second.getsockname()[1]}'
        ticket = self.post('personal/preview', text=text)['ticket']
        items = self.post('personal/import', ticket=ticket, storage='session', provider='Second')['items']
        self.other, = [item['id'] for item in items if item['id'] not in self.ids]
        self.check([self.other])
        self.grant = self.issue([self.other])
        self.store.set_policy(self.grant, limit_bytes=4096, confirm=True)
        self.post('personal/connect', ids=[self.other], device_id=self.grant, confirm=True, save_traffic=True)
        self.listener = self.desk.listener
        self.port = self.listener.port
        self.before = self.action('status')
        saved = self.remember(self.before)
        self.assertEqual(saved['port']['exit'], 2)
        self.view = self.action('limit-port', confirm=True, port=self.port, rules=[0, 1], revision=saved['revision'])
        self.assertTrue(self.view['port']['can_route'])
        self.body = dict(confirm=True, revision=self.view['revision'], port=self.port, rules=[0, 1], exits=[1, 2])

    def test_select_disconnect_rebind_and_meter(self):
        self.action('route-port', **self.body)
        limit = self.listener.gateway.network_limit
        with socket.create_connection(('127.0.0.1', self.port), timeout=3) as client:
            client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
            with self.second.accept()[0] as upstream:
                upstream.settimeout(3)
                with upstream.makefile('rb') as raw:
                    self.assertIn(b'/marker ', raw.readline())
                    while (header := raw.readline()) != b'\r\n':
                        self.assertTrue(header)
                    new = self.observe()
                    self.assert_closed(client)
                    self.assertEqual(raw.read(), b'')
        self.assertEqual(new['routes'], [1, 2])
        self.assertEqual(new['exit'], 1)
        self.assertEqual(new['number'], self.port)
        self.wait_for(lambda: not limit.paused)
        self.assertTrue(self.desk.listener.info()['save_traffic'])
        self.assertEqual(self.desk.listener.access_id, self.ids[0])
        self.assertIsNot(self.desk.listener, self.first)
        left = self.desk.listener.info()['device_budget']['remaining_bytes']
        self.assertTrue(0 < left < 4096)
        used = sum(self.transfer())
        self.assertEqual(self.observe(**OFFICE)['exit'], 2)
        self.wait_for(lambda: not limit.paused)
        self.assertEqual(self.desk.listener.info()['device_budget']['remaining_bytes'], left - used)
        self.assertTrue(self.observe(captive='yes')['paused'])
        self.post('personal/disconnect')
        self.assertIsNone(self.observe())
        self.assertEqual(len(self.store.sessions(state='settled')), 4)

    def test_explicit_and_current_only(self):
        for bad in ([True, 2], [1], [1, 1], ['1', 2], [0, 2]):
            self.action('route-port', status=400, **dict(self.body, exits=bad))
        for bad in ([2, 1], [3, 2]):
            self.action('route-port', status=409, **dict(self.body, exits=bad))
        self.action('route-port', status=400, **dict(self.body, confirm=1))
        self.action('route-port', status=409, **dict(self.body, revision=self.before['revision']))
        self.assertFalse(self.listener.gateway.network_limit.auto)
        self.assertFalse(self.observe()['paused'])
        self.assertIs(self.desk.listener, self.listener)

    def test_revocation_and_phone_pause_precede_switch(self):
        self.action('route-port', **self.body)
        self.assertTrue(self.listener.set_phone_pause(True, lambda: True))
        self.assertTrue(self.observe()['paused'])
        self.assertIs(self.desk.listener, self.listener)
        self.grants.revoke(self.device)
        self.assertTrue(self.listener.set_phone_pause(False, lambda: True))
        self.assertTrue(self.observe()['paused'])
        self.assertTrue(self.action('status')['route_failed'])
        self.assertTrue(self.observe(**OFFICE)['paused'])
        self.assertIs(self.desk.listener, self.listener)
        self.assertFalse(self.listener.gateway.network_limit.auto)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_confirmation_names_each_pair(self):
        routed = self.action('route-port', **self.body)
        for marker in (self.other, self.grant, OFFICE['name'], *OFFICE['anchors']):
            self.assertNotIn(marker, json.dumps(routed))
        script = HARNESS + r"""
const t = key => key, prompts = [];
window.confirm = text => { prompts.push(text); return accepted; };
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => { element.isConnected = true; root.append(element); };
""" + web.panel_script(web.APP_JS.with_name('network-trust.js'))
        script += '\nconst [initial, routed, body] = ' + json.dumps([self.view, routed, self.body]) + ';\n' + r"""
(async () => {
  const panel = byTag('details')[0], label = 'Confirm exits and automatic return';
  answer(initial); panel.open = true; panel.events.toggle(); await tick();
  const [first, second] = byTag('select');
  assert.equal(first.value, '');
  assert.equal(second.value, '2');
  assert.ok(second.disabled && button(label).disabled);
  first.value = '1'; first.events.change();
  await click(label);
  assert.equal(calls.length, 1);
  assert.ok(prompts[0].includes('#1 → Exit #1') && prompts[0].includes('#2 → Exit #2'));
  answer(routed); accepted = true; await click(label);
  assert.deepEqual(calls[1][1], {action:'route-port', ...body});
  assert.equal(byTag('select').length, 0);
})().catch(err=>{console.error(err); process.exitCode=1;});
"""
        web.node_ok(script)
