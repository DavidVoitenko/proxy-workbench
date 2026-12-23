"""Desktop LAN consent with synthetic interfaces and no real gateway listener."""
import asyncio
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.gateway import server as gateway, recovery as gateway_recovery
from proxy_workbench.web import app as gui
from tests.support import web_support as ws
from tests.gateway.test_gateway_regressions import stream_pair


HOST = '192.168.11.7'
ROUTE = '/api/gateway/lan'


class GatewayLanTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addresses = self.enterContext(patch.object(gateway, 'local_interface_addresses', return_value={HOST}))
        self.opened = []

        async def listen(handler, address, port, **kwargs):
            self.opened.append(address)
            if address == getattr(self, 'fail_address', None):
                raise OSError('fixture')
            return SimpleNamespace(sockets=[SimpleNamespace(getsockname=lambda: (address, port or 18999))],
                                   close=lambda: None)

        # Real gateway lifecycle, pool and authentication. Replace the bind
        # itself and the interface lookup even when the offline guard is on.
        self.enterContext(patch.object(gateway.asyncio, 'start_server', listen))
        self.fixture = ws.ServerFixture(self.home)
        self.addCleanup(self.fixture.close)
        self.app, self.client = self.fixture.app, self.fixture.client
        self.app.gateway_bind = dict(host='127.0.0.1', port=0)
        self.app.start_gateway()

    def preview(self):
        response = self.client.post(ROUTE + '/preview', json={})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn('password', response.text)
        self.assertEqual((response.json()['address'], response.json()['port']), (HOST, 18999))
        return dict(enabled=True, confirmation=response.json()['confirmation'])

    def enable(self):
        result = self.client.post(ROUTE, json=self.preview())
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json(), {'enabled': True})
        return self.app.gateway

    def test_explicit_one_use_confirmation_then_disable_and_local_restart(self):
        local = self.app.gateway
        self.addresses.assert_not_called()
        for headers in ({'X-Workbench-Token':''}, {'Origin':'https://other.invalid'}):
            for path in (ROUTE, ROUTE + '/preview'):
                self.assertEqual(self.client.post(path, headers=headers, json={}).status_code, 403)
        for payload in ({'enabled':True}, {'enabled':1}, {'enabled':True, 'confirmation':'wrong'}):
            self.assertEqual(self.client.post(ROUTE, json=payload).status_code, 400)
        self.app.gateway_config.write(dict(pool_id='fixture'))
        body = self.preview()
        self.assertEqual(self.opened, ['127.0.0.1'])
        self.assertEqual(self.client.post(ROUTE, json=body).status_code, 200)
        lan = self.app.gateway
        self.assertTrue(local._closed)
        self.assertEqual(lan.listen_host, HOST)
        self.assertEqual(lan.gateway.binding.pool_id, 'fixture')
        self.assertTrue(lan.gateway.reachable_from_lan)
        self.assertGreaterEqual(len(lan.token), 32)
        self.assertNotIn(lan.token, (local.token, self.app.token))
        self.assertEqual(self.client.post(ROUTE, json=body).status_code, 400)
        self.assertEqual(self.client.post(ROUTE, json={'enabled':False}).status_code, 200)
        self.assertTrue(lan._closed)
        self.assertEqual(self.app.gateway.listen_host, '127.0.0.1')
        self.assertEqual(self.app.gateway.token, local.token)
        self.assertNotEqual(self.enable().token, lan.token)
        self.app.stop_gateway()
        self.app.start_gateway()
        self.assertFalse(self.app.gateway.lan)
        for path in self.home.rglob('*.json'):
            self.assertNotIn(lan.token, path.read_text(encoding='utf-8'))

    def test_remote_http_and_socks_clients_cannot_use_an_unauthenticated_connection(self):
        listener = self.enable()

        async def refused(request):
            (reader, writer), (client, sender) = stream_pair()
            writer.get_extra_info = lambda key: ('192.168.11.14', 12345)
            sender.write(request)
            await asyncio.wait_for(listener.gateway.handle(reader, writer), 2)
            return await client.read()

        http = asyncio.run(refused(b'CONNECT service.invalid:443 HTTP/1.1\r\nHost: service.invalid:443\r\n\r\n'))
        self.assertIn(b'407', http)
        self.assertEqual(asyncio.run(refused(b'\x05\x01\x00')), b'\x05\xff')

    def test_changed_route_or_expired_consent_never_opens_the_new_network(self):
        approval = self.preview()
        self.addresses.return_value = {'10.0.0.7'}
        self.assertEqual(self.client.post(ROUTE, json=approval).status_code, 400)
        self.addresses.return_value = {HOST}
        approval = self.preview()
        with patch.object(gui, 'time', wraps=gui.time) as clock:
            clock.monotonic.return_value = self.app._gateway_preview[1] + 1
            self.assertEqual(self.client.post(ROUTE, json=approval).status_code, 400)
        self.addresses.return_value = {'203.0.113.8'}
        self.assertEqual(self.client.post(ROUTE + '/preview', json={}).status_code, 400)
        self.assertEqual(self.opened, ['127.0.0.1'])

    def test_coarse_monotonic_tick_accepts_same_tick_and_rejects_past_or_expired(self):
        tick = 480.007
        with patch.object(gui, 'time', wraps=gui.time) as gui_clock, \
                patch.object(gateway_recovery, 'time', wraps=gateway_recovery.time) as rec_clock:
            gui_clock.monotonic.return_value = tick
            rec_clock.monotonic.return_value = tick
            approval = self.preview()
            preview = self.app._gateway_preview
            self.assertTrue(gateway_recovery.review_current(preview, tick))
            self.assertFalse(gateway_recovery.review_current(preview, tick - 1))
            self.assertFalse(gateway_recovery.review_current(preview, preview.deadline))
            self.assertFalse(gateway_recovery.review_current(preview, preview.deadline + 1))
            self.assertEqual(self.client.post(ROUTE, json=approval).status_code, 200)

    def test_failed_lan_bind_restores_local_gateway(self):
        self.fail_address = HOST
        self.assertEqual(self.client.post(ROUTE, json=self.preview()).status_code, 400)
        self.assertEqual(self.opened, ['127.0.0.1', HOST, '127.0.0.1'])
        self.assertFalse(self.app.gateway.lan)

    def test_network_change_revokes_lan_in_all_tabs_and_updates_menu(self):
        host = SimpleNamespace(app=self.app, _network_reports=1, platform_state={'network':[HOST]},
            url='', layout=SimpleNamespace(as_dict=lambda:{}), started_at=1, platform='darwin', language=None,
            tray=None, notice=None, describe_vault=lambda: {},
            describe_run=lambda: dict(export={},running=False,phase='idle',job={},progress={},
                                      gateway=self.app.gateway_state()))
        with patch.object(desktop, 'autostart_status', return_value=SimpleNamespace(as_dict=lambda:{})), \
                patch.object(desktop, 'journal'), self.client.stream('GET', '/api/state/stream') as stream:
            frames = (json.loads(line[6:])['gateway'] for line in stream.iter_lines() if line.startswith('data: '))
            self.assertFalse(next(frames)['lan'])
            lan = self.enable()
            self.assertTrue(next(frames)['lan'])
            status = desktop.DesktopHost.status(host)
            self.assertIn('LAN', status['badge'])
            self.assertNotIn(lan.token, json.dumps(status))
            self.addresses.return_value = {'10.0.0.9'}
            desktop.DesktopHost.on_network(host, previous=[HOST], current=['10.0.0.9'])
            current = next(frames)
            self.assertFalse(current['lan'])
            self.assertTrue(current['lan_reset'])
            self.assertTrue(lan._closed)
            self.assertNotIn('LAN', desktop.DesktopHost.status(host)['badge'])
            self.assertEqual(self.opened, ['127.0.0.1',HOST,'127.0.0.1'])

    def test_standalone_gui_revokes_access_when_the_private_route_disappears(self):
        lan = self.enable()
        watcher = self.app._gateway_watch
        self.addresses.return_value = set()
        self.assertTrue(watcher.wait(6), 'the standalone network observer did not close the listener')
        with self.app.mutex:
            self.assertTrue(lan._closed)
            self.assertFalse(self.app.gateway.lan)
            self.assertTrue(self.app.gateway_state()['lan_reset'])

    def test_saved_host_cannot_activate_sharing_on_launch(self):
        self.addCleanup(os.umask, os.umask(0o077))
        runner = SimpleNamespace(app=self.app, server_port=18888, serve_forever=lambda:None, server_close=lambda:None)
        self.app.stop_gateway()
        with patch.object(gui, 'make_server', return_value=runner), \
                patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_HOST='0.0.0.0'), redirect_stdout(io.StringIO()):
            gui.main(['--data',str(self.home),'--no-browser','--no-api'])
        self.assertEqual(self.opened, ['127.0.0.1','127.0.0.1'])
        self.addresses.assert_not_called()


@unittest.skipUnless(shutil.which('node'), 'node is required')
class LanControls(unittest.TestCase):
    def test_cancel_confirm_and_disable(self):
        script = ws.panel_script(gui.UI_ASSETS['/gateway-lan.js'][0])
        ws.node_ok("""
const assert = require('node:assert/strict');
const state = {gateway:{lan:false}}, lang='ru', t=k=>k, requests=[], events={}, nodes={};
const $=id=>nodes[id]??={classList:{toggle(){}},addEventListener(key,fn){this[key]=fn;},
  setAttribute(key,v){this[key]=v;}};
const document = {addEventListener(key,fn){events[key]=fn;}};
const poll = async()=>{}, toast=msg=>assert.fail(msg);
let accepted=false, prompts=0;
const confirm = text=>{assert.ok(text.includes('192.168.11.7:8899')); prompts++;return accepted;};
async function api(path,body) {
  requests.push(path);
  if(path.endsWith('/preview')) return {address:'192.168.11.7',port:8899,confirmation:'abc'};
  if(body.enabled) assert.equal(body.confirmation,'abc');
  state.gateway.lan=body.enabled;
}
""" + script + """
(async()=>{
  const toggle=$('gateway-lan-toggle');
  await toggle.click();
  assert.equal(requests.length,1);
  accepted=true;
  await toggle.click();
  assert.equal(toggle['aria-checked'],'true');
  assert.equal($('gateway-lan-badge').hidden,false);
  await toggle.click();
  assert.equal(prompts,2);
  assert.equal(toggle['aria-checked'],'false');
  assert.equal($('gateway-lan-badge').hidden,true);
  state.gateway.lan_reset=true;
  events['pwb:state']();
  assert.match(toggle.textContent,/снова/);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
