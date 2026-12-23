"""Owner actions through Desktop, simulated associations and loopback clients only."""
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import trust_panel as panel
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.network.trusted import networks as tn
from proxy_workbench.vpn.sharing.grants import GrantStore
from tests.support import web_support as web
from tests.support.offline_guard import offline_network
from tests.proxies.own import test_listener_device_usage as fixture
from tests.network.test_network_trust_panel162 import HOME, MAC, snapshot
from tests.web.test_personal_ui import HARNESS


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class PortFixture(unittest.TestCase):
    use_file = False
    ethernet = False
    check = fixture.ListenerDeviceUsage.check
    issue = fixture.ListenerDeviceUsage.issue
    policy = fixture.ListenerDeviceUsage.policy
    transfer = fixture.ListenerDeviceUsage.transfer

    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1', PROXY_WORKBENCH_NETWORK_WATCH='1' if self.use_file else ''))
        self.enterContext(patch.object(panel, 'sys', SimpleNamespace(platform='linux')))
        self.link = dict(medium='ethernet', name=None) if self.ethernet else {}
        self.route = b'first-route' if self.ethernet else None

        def current_network(*, seq, with_path):
            self.assertTrue(with_path)
            return snapshot(seq, time.time(), **self.link), self.route

        self.enterContext(patch.object(tn, 'current_network', side_effect=current_network))
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        self.upstream.settimeout(3)
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.server = web.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        text = f'http://sample:private-pass@private.invalid:{self.upstream.getsockname()[1]}'
        ticket = self.post('personal/preview', text=text)['ticket']
        item, = self.post('personal/import', ticket=ticket, storage='session', provider='Synthetic')['items']
        self.ids = [item['id']]
        self.check(self.ids)
        self.grants = GrantStore(self.home)
        self.device = self.issue(self.ids)
        self.policy(8192)
        self.connect()
        if self.use_file:
            self.source = self.home / 'network-snapshot.json'
            self.raw = snapshot(1, time.time())
            self.source.write_text(json.dumps(self.raw))
            self.source.chmod(0o600)
            watching = self.action('observe', confirm=True)
        else:
            watching = self.action('watch-live', confirm=True)
        self.trusted = self.action('trust', confirm=True, revision=watching['revision'], vpn='optional')

    def connect(self):
        self.post('personal/connect', ids=self.ids, device_id=self.device, confirm=True)

    def post(self, path, status=200, **body):
        reply = self.server.client.post('/api/' + path, json=body)
        self.assertEqual(reply.status_code, status, reply.text)
        if path == 'network-trust':
            for marker in (HOME, MAC, self.device, self.ids[0], 'private.invalid', 'private-pass'):
                self.assertNotIn(marker, reply.text)
        return reply.json()

    def action(self, action, **args):
        return self.post('network-trust', action=action, **args)

    def limit(self, auto=True):
        view = self.action('limit-port', revision=self.trusted['revision'], confirm=True)
        self.assertTrue(view['port']['can_resume'])
        self.assertFalse(view['port']['auto'])
        return self.action('resume-port', revision=view['revision'], confirm=True) if auto else view

    def observe(self, **args):
        self.link = args
        return self.action('observe-live', confirm=True)['port']

    def wait_for(self, condition):
        end = time.monotonic() + 4
        while not condition():
            self.assertLess(time.monotonic(), end)
            time.sleep(.025)

    def assert_closed(self, client):
        client.settimeout(2)
        try:
            self.assertEqual(client.recv(1), b'')
        except ConnectionResetError:
            pass



class FilePort(PortFixture):
    use_file = True

    def test_changed_file_requires_new_sequence_without_status_polling(self):
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        self.source.write_text(json.dumps(dict(self.raw, captive='yes')))
        self.wait_for(lambda: limit.paused)
        self.source.write_text(json.dumps(self.raw))
        self.assertTrue(self.action('observe', confirm=True)['port']['paused'])
        self.source.write_text(json.dumps(snapshot(2, time.time())))
        self.action('observe', confirm=True)
        self.wait_for(lambda: not limit.paused)


class EthernetPort(PortFixture):
    ethernet = True

    def test_gateway_change_with_same_mac_invalidates_review_and_pauses(self):
        original = self.trusted['revision']
        self.route = b'second-route'
        self.action('limit-port', revision=original, confirm=True, status=409)
        self.assertIsNone(self.desk.listener.gateway.network_limit)
        self.trusted = self.action('status')
        self.limit()
        self.route = b'first-route'
        view = self.action('observe-live', confirm=True)
        self.assertEqual(view['state'], 'trusted')
        self.assertTrue(view['port']['paused'])
        self.route = b'second-route'
        self.action('observe-live', confirm=True)
        self.wait_for(lambda: not self.desk.listener.gateway.network_limit.paused)


class DesktopPort(PortFixture):
    def test_portal_interrupts_connection_and_same_meter_survives_return(self):
        listener = self.desk.listener
        used = sum(self.transfer())
        self.assertTrue(self.limit()['port']['auto'])
        with socket.create_connection(('127.0.0.1', listener.port), timeout=3) as client:
            client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
            with self.upstream.accept()[0] as upstream:
                upstream.settimeout(2)
                with upstream.makefile('rb') as request:
                    # accept() alone does not mean the gateway has relayed a byte.
                    # Trigger the pause only once this request is in flight.
                    self.assertIn(b'/marker ', request.readline())
                    while (header := request.readline()) != b'\r\n':
                        self.assertTrue(header, 'incomplete request before the pause')
                    self.assertTrue(self.observe(captive='yes')['paused'])
                    self.assert_closed(client)
                    self.assertEqual(request.read(), b'')
        with socket.create_connection(('127.0.0.1', listener.port), timeout=3) as client:
            self.assert_closed(client)
        self.assertTrue(self.observe(anchors=[MAC, '02:00:5e:10:01:04'])['paused'])
        self.observe()
        self.wait_for(lambda: not listener.gateway.network_limit.paused)
        self.assertIs(listener, self.desk.listener)
        self.assertGreaterEqual(listener.info()['device_budget']['used_bytes'], used)
        self.transfer()
        self.post('personal/disconnect')
        self.observe()
        self.assertIsNone(self.desk.listener)
        self.assertEqual(len(self.store.sessions(state='settled')), 1)

    def test_explicit_consent_only_and_no_review_transfer(self):
        revision = self.trusted['revision']
        for payload in (dict(confirm=False), dict(confirm=1), dict(confirm=True, auto=True)):
            self.action('limit-port', revision=revision, status=400, **payload)
        self.action('resume-port', revision=revision, status=409, confirm=True)
        self.assertIsNone(self.desk.listener.gateway.network_limit)
        self.post('personal/disconnect')
        self.connect()
        self.action('limit-port', revision=revision, status=409, confirm=True)
        self.trusted = self.action('status')
        limited = self.limit(auto=False)
        self.assertTrue(self.observe(online=False)['paused'])
        self.assertEqual(self.observe()['remaining'], 0)
        self.action('resume-port', revision=limited['revision'], status=409, confirm=True)
        self.assertTrue(self.desk.listener.gateway.network_limit.paused)
        self.post('personal/disconnect')
        self.post('personal/connect', ids=self.ids, confirm=True)
        self.assertIsNone(self.action('status')['port'])

    def test_stale_reading_and_phone_pause_survive_a_return_then_withdraw(self):
        view = self.limit()
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        with limit.tracker._lock:
            limit.tracker._last_observed -= 31
        self.wait_for(lambda: limit.paused)
        self.assertTrue(listener.set_phone_pause(True, lambda: True))
        self.assertTrue(self.observe()['phone'])
        time.sleep(.7)
        self.assertTrue(listener.phone_paused)
        self.assertTrue(limit.paused)
        self.assertTrue(listener.set_phone_pause(False, lambda: True))
        self.wait_for(lambda: not limit.paused)
        self.observe(captive='yes')
        revoked = self.action('revoke-port', confirm=True, revocation=view['port']['revocation'])
        self.assertIsNone(revoked['port']['revocation'])
        self.assertFalse(self.observe()['auto'])
        self.assertTrue(limit.paused)

    def test_forget_cannot_be_undone_by_recreating_rule(self):
        view = self.limit()
        self.action('forget', index=0, confirm=True, revision=view['revision'])
        view = self.action('observe-live', confirm=True)
        view = self.action('trust', revision=view['revision'], confirm=True, vpn='optional')
        self.assertEqual(view['port']['remaining'], 0)
        self.assertFalse(view['port']['can_limit'])

    def test_expired_consent_and_revoked_grant(self):
        self.limit()
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        limit.mono -= 3601
        self.wait_for(lambda: limit.paused)
        port = self.observe()
        self.assertFalse(port['auto'])
        self.assertEqual(port['remaining'], 0)
        self.grants.revoke(self.device)
        self.wait_for(lambda: listener.revoked)
        self.assertIsNone(self.observe())

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_panel_requires_two_distinct_confirmations(self):
        script = HARNESS + r"""
const t = key => key;
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => { element.isConnected = true; root.append(element); };
""" + web.panel_script(web.APP_JS.with_name('network-trust.js'))
        limited = self.limit(auto=False)
        automatic = self.action('resume-port', revision=limited['revision'], confirm=True)
        script += '\nconst [initial, limited, automatic] = ' + json.dumps([self.trusted, limited, automatic]) + ';\n' + r"""
(async () => {
  const panel = byTag('details')[0];
  answer(initial);
  panel.open = true;
  panel.events.toggle();
  await tick();
  await click('Pause this port when I leave');
  assert.equal(calls.length, 1);
  accepted = true;
  answer(limited);
  await click('Pause this port when I leave');
  assert.deepEqual(calls[1][1], {action:'limit-port', confirm:true, revision:initial.revision});
  accepted = false;
  await click('Allow automatic return');
  assert.equal(calls.length, 2);
  accepted = true;
  answer(automatic);
  await click('Allow automatic return');
  assert.deepEqual(calls[2][1], {action:'resume-port', confirm:true, revision:limited.revision});
  answer(automatic);
  await click('Withdraw consent and pause');
  assert.deepEqual(calls[3][1], {action:'revoke-port', confirm:true, revocation:automatic.port.revocation});
})().catch(err=>{console.error(err); process.exitCode=1;});
"""
        web.node_ok(script)
