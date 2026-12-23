"""Recovery on a synthetic gateway loop. Only the GUI uses loopback HTTP."""
import errno
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.gateway import server as gateway, recovery as gateway_recovery
from tests.support import web_support as ws


PORT = 18898
FREE = 18899
LOCAL = '127.0.0.1'
LAN = '192.168.11.8'
ROUTE = '/api/gateway/recover'


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.opened = []
        self.occupied = set()
        self.addresses = self.enterContext(patch.object(gateway, 'local_interface_addresses', return_value={LAN}))

        async def listen(handler, address, port, **kwargs):
            self.opened.append((address, port))
            if port in self.occupied:
                raise OSError(errno.EADDRINUSE, 'private fixture detail')
            listener = SimpleNamespace(sockets=[SimpleNamespace(getsockname=lambda: (address, port or FREE))])
            listener.serving = True
            listener.close = lambda: setattr(listener, 'serving', False)
            listener.is_serving = lambda: listener.serving
            return listener

        self.enterContext(patch.object(gateway.asyncio, 'start_server', listen))
        self.fixture = ws.ServerFixture(self.home)
        self.addCleanup(self.fixture.close)
        self.app, self.client = self.fixture.app, self.fixture.client
        self.app.gateway_bind = dict(host=LOCAL, port=PORT)

    def await_notice(self, code):
        end = time.monotonic() + 4
        while time.monotonic() < end:
            with self.app.mutex:
                if (self.app._gateway_recovery or {}).get('code') == code:
                    return
            time.sleep(.01)
        self.fail(f'missing notice {code}')

    def test_desktop_wake_coalesces_route_change_and_does_not_restart_a_manual_stop(self):
        self.app.start_gateway()
        first = self.app.gateway
        host = SimpleNamespace(app=self.app, _wake_lock=threading.Lock(), layout=object(), platform_state={},
                               tick_after_wake=Mock(return_value={'submitted':[]}))
        with patch.object(desktop, 'close_job_sleeps', return_value={}), patch.object(desktop, 'journal'):
            desktop.DesktopHost.on_wake(host, slept_s=420)
        host.tick_after_wake.assert_called_once_with()
        self.app.gateway_network_changed()
        self.assertTrue(first._closed)
        self.assertEqual(self.opened, [(LOCAL, PORT)] * 2)
        self.assertEqual(self.app.gateway.token, first.token)
        self.assertEqual(self.app.state()['gateway_recovery']['code'], 'wake')
        # A long sleep may barely advance the monotonic clock on macOS.
        self.app._gateway_restarted -= 120
        self.app.gateway_woke()
        self.assertEqual(self.opened, [(LOCAL, PORT)] * 3)
        old_watch = self.app._gateway_watch
        self.app.stop_gateway()
        self.app.gateway_woke()
        self.app.gateway_network_changed()
        self.app._restart_gateway('failure', old_watch)
        self.assertIsNone(self.app.gateway)
        self.assertEqual(len(self.opened), 3)
        self.addresses.assert_not_called()

    def test_lan_is_revoked_on_wake_and_never_automatically_reopened(self):
        self.app.start_gateway()
        confirmation = self.app.preview_gateway_lan()['confirmation']
        self.app.toggle_gateway_lan(dict(enabled=True, confirmation=confirmation))
        lan = self.app.gateway
        self.app.gateway_woke()
        self.assertTrue(lan._closed)
        self.assertEqual(self.opened, [(LOCAL, PORT), (LAN, PORT), (LOCAL, PORT)])
        self.assertNotEqual(self.app.gateway.token, lan.token)
        self.assertTrue(self.app.gateway_state()['lan_reset'])

    def test_dead_event_loop_is_closed_before_same_port_restart(self):
        self.enterContext(patch.object(gateway_recovery, 'CHECK_INTERVAL', .03))
        self.app.start_gateway()
        first = self.app.gateway
        first.loop.call_soon_threadsafe(first.loop.stop)
        self.await_notice('failure')
        self.assertTrue(first.loop.is_closed())
        self.assertFalse(first.server.is_serving())
        self.assertEqual(self.opened, [(LOCAL, PORT)] * 2)
        # Repeated failure is bounded, not an infinite restart cycle.
        self.app.gateway.server.close()
        self.await_notice('failed')
        self.assertIsNone(self.app.gateway)
        self.assertEqual(len(self.opened), 2)

    def test_stalled_listener_restarts_only_once_shutdown_can_run(self):
        self.enterContext(patch.object(gateway_recovery, 'CHECK_INTERVAL', .03))
        self.app.start_gateway()
        release = threading.Event()
        self.addCleanup(release.set)
        first = self.app.gateway
        first.loop.call_soon_threadsafe(release.wait, 6)
        self.await_notice('stalled')
        self.assertEqual(self.opened, [(LOCAL, PORT)])
        release.set()
        self.await_notice('failure')
        self.assertTrue(first._closed)
        self.assertEqual(self.opened, [(LOCAL, PORT)] * 2)

    def test_busy_port_retries_and_explicit_selection_are_authorized_and_cannot_replay(self):
        self.occupied.add(PORT)
        start = self.client.post('/api/gateway/start', json={})
        self.assertEqual(start.status_code, 400)
        self.assertIn(str(PORT), start.text)
        self.assertNotIn('private fixture', start.text)
        state = self.client.get('/api/state').json()
        self.assertIsNone(state['gateway'])
        notice = state['gateway_recovery']
        self.assertEqual((notice['code'],notice['port']), ('occupied',PORT))
        self.assertNotIn(self.app.gateway_token, json.dumps(notice))
        body = dict(port=PORT, free_port=True)
        for headers in ({'X-Workbench-Token':''}, {'Origin':'https://other.invalid'}):
            self.assertEqual(self.client.post(ROUTE, json=body, headers=headers).status_code, 403)
        for bad in (dict(body, port=1), dict(body, free_port=1), dict(body, lan=True), {}):
            self.assertEqual(self.client.post(ROUTE, json=bad).status_code, 400)
        self.assertEqual(self.client.post(ROUTE, json=dict(body, free_port=False)).status_code, 400)
        self.assertEqual(self.opened, [(LOCAL,PORT)] * 2)
        selected = self.client.post(ROUTE, json=body)
        self.assertEqual(selected.json(), dict(port=FREE, address=f'{LOCAL}:{FREE}'))
        self.assertEqual(self.opened[-1], (LOCAL,0))
        self.assertEqual(self.client.post(ROUTE, json=body).status_code, 400)
        self.assertIsNone(self.app.state()['gateway_recovery'])
        self.app.gateway_woke()
        self.assertEqual(self.opened[-1], (LOCAL,FREE))

    def test_port_that_is_released_late_is_taken_again_without_the_owner(self):
        self.app.start_gateway()
        self.occupied.add(PORT)
        release = threading.Timer(.4, self.occupied.clear)
        release.start()
        self.addCleanup(release.join)
        self.app.gateway_network_changed()
        self.assertEqual(self.app.gateway.port, PORT)
        self.assertEqual(self.app._gateway_recovery['code'], 'network')

    def test_interrupted_rebind_stays_off_until_same_port_retry(self):
        self.enterContext(patch.object(gateway_recovery, 'REBIND_SECONDS', .1))
        self.app.start_gateway()
        self.occupied.add(PORT)
        self.app.gateway_network_changed()
        self.assertIsNone(self.app.gateway)
        self.assertEqual(self.app._gateway_recovery['code'], 'occupied')
        self.occupied.clear()
        self.app.gateway_woke()
        self.assertIsNone(self.app.gateway)
        self.app.recover_gateway(dict(port=PORT, free_port=False))
        self.assertEqual(self.app.gateway.port, PORT)
        self.assertTrue(gateway_recovery.port_busy(OSError(10048, 'Windows')))


@unittest.skipUnless(shutil.which('node'), 'node is required')
class RecoveryControls(unittest.TestCase):
    def test_choice_is_explicit_and_busy_status_is_rendered_once(self):
        script = ws.panel_script(ws.APP_JS.with_name('gateway-lan.js'))
        ws.node_ok("""
const assert = require('node:assert/strict');
const state = {gateway:null, gateway_recovery:{code:'occupied',port:18898,at:1}};
const lang='en', t=k=>k;
const calls=[], messages=[], events={}, nodes={};
let panel;
const element=()=>({classList:{toggle(){}},addEventListener(key,fn){this[key]=fn;},
  parentElement:{after(n){panel=n;}},setAttribute(key,v){this[key]=v;},
  append(n){this.children.push(n);},replaceChildren(...args){this.children=args;},remove(){panel=null;}});
const $=id=>nodes[id]??=element();
const document={documentElement:{dataset:{}},createElement:element,addEventListener(key,fn){events[key]=fn;}};
const poll=async()=>{}, toast=s=>messages.push(s), api=async(path,body)=>calls.push([path,body]);
""" + script + """
(async()=>{
  events['pwb:state']();
  assert.equal(messages.length,1);
  assert.match(panel.children[0].textContent,/18898/);
  assert.match(panel.children[2].textContent,/available port/);
  assert.equal(calls.length,0);
  await panel.children[1].onclick();
  await panel.children[2].onclick();
  assert.deepEqual(calls, [
    ['/api/gateway/recover',{port:18898,free_port:false}],
    ['/api/gateway/recover',{port:18898,free_port:true}]]);
  state.gateway_recovery = null;
  events['pwb:state']();
  assert.equal(panel,null);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
