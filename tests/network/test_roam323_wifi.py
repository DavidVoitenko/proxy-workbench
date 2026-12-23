"""NetworkManager reconnect without a desktop signal, real loopback gateway."""
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import socket
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import trusted_networks as tn, trusted_networks_linux as reader
from tests.desktop import test_wake200 as wake
from tests.support import web_support as web
from tests.web.test_personal_ui import HARNESS
from tests.network.test_network_trust_panel162 import HOME, MAC
from tests.desktop.test_trust_resume185 import DesktopSignals


class WifiReader(DesktopSignals):
    busctl = wake.LinuxPortalReturn.busctl

    def setUp(self):
        super().setUp()
        root = reader.nm._ROOT
        self.fields = dict(Connectivity=4, ConnectivityCheckEnabled=True,
                           Type='802-11-wireless', Devices=[root + '/Devices/3'],
                           Default=True, Default6=True, Ip4Connectivity=4, Ip6Connectivity=4,
                           Mode=2, ActiveAccessPoint=root + '/AccessPoint/7',
                           Ssid=list(HOME.encode()), HwAddress=MAC)
        self.reconnect(1)
        self.enterContext(patch.object(reader, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(reader, 'os', SimpleNamespace(
            getuid=lambda: 1000, geteuid=lambda: 1000, getgid=lambda: 1000, getegid=lambda: 1000)))
        self.enterContext(patch.object(reader.nm, '_run', side_effect=self.busctl))
        tn.current_network.side_effect = reader.snapshot
        self.trusted = self.action('observe-live', confirm=True)
        self.listener = self.desk.listener

    def reconnect(self, number):
        activation = reader.nm._ROOT + '/ActiveConnection/' + str(number)
        self.fields.update(PrimaryConnection=activation, ActiveConnection=activation)


class WifiReactivation(WifiReader):
    def test_same_wifi_new_activation_invalidates_review_and_delivery(self):
        revision = self.panel.guard.state()['revision']
        self.assertEqual(self.action('observe-live', confirm=True)['revision'], self.trusted['revision'])
        self.reconnect(2)
        self.action('limit-port', confirm=True, revision=self.trusted['revision'], status=409)
        self.assertIsNone(self.listener.gateway.network_limit)
        self.assertNotEqual(self.panel.guard.state()['revision'], revision)
        self.trusted = self.action('status')
        self.assertEqual(self.trusted['reason'], 'trusted_match')
        self.assertNotIn('/ActiveConnection/', json.dumps(self.trusted))
        self.assertNotIn('/AccessPoint/', self.panel.path.read_text())
        self.limit()

    def test_interrupt_precedes_delivery_shutdown_and_old_read_cannot_reopen(self):
        self.limit()
        limit = self.listener.gateway.network_limit
        used = sum(self.transfer())
        waiting, release = threading.Event(), threading.Event()
        close = self.panel.preview.close

        def delayed(**args):
            waiting.set()
            release.wait(5)
            close(**args)

        self.reconnect(2)
        with patch.object(self.panel.preview, 'close', side_effect=delayed), ThreadPoolExecutor(1) as pool:
            try:
                result = pool.submit(self.action, 'observe-live', confirm=True)
                self.assertTrue(waiting.wait(3))
                self.assertTrue(limit.paused)
                self.assertFalse(limit.allowed())
                with socket.create_connection(('127.0.0.1', self.listener.port), timeout=2) as client:
                    self.assert_closed(client)
            finally:
                release.set()
            self.assertTrue(result.result(timeout=3)['port']['paused'])
        old = limit.resume_observation()
        self.reconnect(3)
        self.assertTrue(self.observe()['paused'])
        self.assertFalse(limit.permits(resume=old))
        self.assertTrue(limit.extra_wifi_check)
        self.wait_for(lambda: not limit.paused)
        self.assertIs(self.desk.listener, self.listener)
        self.assertEqual(self.listener.info()['device_budget']['remaining_bytes'], 8192 - used)
        self.transfer()

    def test_return_without_separate_consent_stays_closed(self):
        self.limit(auto=False)
        self.reconnect(2)
        paused = self.observe()
        self.assertTrue(paused['paused'])
        self.assertEqual(paused['remaining'], 0)
        self.assertFalse(self.observe()['can_resume'])

    def test_new_association_object_during_wake_restarts_verification(self):
        self.limit()
        limit = self.listener.gateway.network_limit
        self.signal('sleep')
        self.signal('wake')
        self.wait_for(lambda: limit.route_sample is not None)
        first = limit.resume_observation()
        self.fields['ActiveAccessPoint'] = reader.nm._ROOT + '/AccessPoint/8'
        self.assertTrue(self.observe()['paused'])
        self.assertFalse(limit.permits(resume=first))
        self.assertTrue(limit.extra_wifi_check)
        self.fields['Ip6Connectivity'] = 2
        self.assertTrue(self.observe()['paused'])
        self.assertIsNone(limit.route_sample)
        self.fields['Ip6Connectivity'] = 4
        self.assertTrue(self.observe()['paused'])
        self.wait_for(lambda: not limit.paused)
        self.transfer()


class GuestWifi(WifiReader):
    def setUp(self):
        super().setUp()
        self.original = self.panel.path.read_bytes()
        self.initial = self.visit(2)
        self.assertTrue(self.initial['port']['can_limit_guest'])
        self.assertFalse(self.initial['port']['can_save_exit'])
        self.assertFalse(self.initial['port']['can_limit_mobile'])
        self.assertEqual(self.initial['state'], 'protect')

    def visit(self, n, *, name=None, level=4):
        self.reconnect(n)
        self.fields.update(Ssid=list((name or (HOME if n == 1 else f'guest-{n}')).encode()),
                           HwAddress=MAC if n == 1 else f'02:00:5e:10:02:{n:02x}',
                           ActiveAccessPoint=reader.nm._ROOT + f'/AccessPoint/{n}', Ip6Connectivity=level)
        result = self.action('observe-live', confirm=True)
        for marker in ('guest-', '02:00:5e:', '/ActiveConnection/', '/AccessPoint/'):
            self.assertNotIn(marker, json.dumps(result))
        return result

    def approve(self, action, view, status=200, **extra):
        return self.action(action, confirm=True, revision=view['revision'],
                           port=self.listener.port, status=status, **extra)

    def enable(self, scope):
        limited = self.approve('limit-guest', self.initial)
        self.assertFalse(limited['port']['auto'])
        automatic = self.approve('resume-guest', limited, scope=scope)
        self.assertEqual(automatic['port']['all_guests'], scope == 'all')
        self.assertTrue(automatic['port']['auto'])
        return limited, automatic

    def rejected(self):
        limit = self.listener.gateway.network_limit
        self.assertTrue(limit.paused)
        self.assertFalse(limit.allowed())
        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=2) as client:
            self.assert_closed(client)

    def test_guest_requires_exact_consent_and_cannot_use_mobile_actions(self):
        self.approve('resume-guest', self.initial, 409, scope='all')
        self.approve('limit-mobile', self.initial, 409)
        self.approve('limit-guest', self.initial, 400, scope='all')
        self.reconnect(3)
        self.approve('limit-guest', self.initial, 409)
        self.assertIsNone(self.listener.gateway.network_limit)
        limited = self.approve('limit-guest', self.action('status'))
        self.approve('resume-mobile', limited, 409)
        self.approve('resume-guest', limited, 400)
        for invalid in (False, None, 'any', 1, [], {}):
            self.approve('resume-guest', limited, 400, scope=invalid)
        self.assertEqual(self.visit(1)['port']['remaining'], 0)
        self.visit(2)
        self.rejected()

    def test_original_only_requires_exact_untrusted_access_point(self):
        self.enable('this')
        self.transfer()
        for n in (1, 3):
            self.visit(n)
            self.rejected()
        self.visit(3, name='guest-2')
        self.rejected()
        self.visit(2)
        self.wait_for(lambda: not self.listener.gateway.network_limit.paused)
        self.transfer()
        self.assertEqual(self.panel.path.read_bytes(), self.original)

    def test_automatic_return_between_unknowns_preserves_meter_and_restarts_verification(self):
        self.enable('all')
        limit = self.listener.gateway.network_limit
        used = sum(self.transfer())
        self.visit(3)
        self.rejected()
        candidate = limit.resume_observation()
        self.visit(4)
        self.rejected()
        self.assertFalse(limit.permits(resume=candidate))
        self.assertTrue(limit.extra_wifi_check)
        self.wait_for(lambda: not limit.paused)
        self.assertEqual(self.listener.info()['device_budget']['remaining_bytes'], 8192 - used)
        self.transfer()
        for view in (self.visit(1), self.visit(3, name=HOME), self.visit(4, level=2)):
            self.assertTrue(view['port']['paused'])
        self.rejected()
        self.assertIsNone(limit.route_sample)
        self.visit(5)
        self.wait_for(lambda: not limit.paused)
        self.assertIs(self.listener, self.desk.listener)
        self.transfer()
        self.assertEqual(self.panel.path.read_bytes(), self.original)
        self.assertEqual(self.action('status')['state'], 'protect')

    def test_policy_edit_cannot_turn_home_into_an_allowed_guest(self):
        self.enable('all')
        view = self.visit(1)
        self.rejected()
        self.action('forget', index=0, confirm=True, revision=view['revision'])
        self.assertEqual(self.visit(1)['port']['remaining'], 0)
        self.visit(3)
        self.rejected()

    def test_pause_resume_and_revocation_across_hotspots(self):
        _, automatic = self.enable('all')
        revoke = automatic['port']['revocation']
        self.action('suspend-port', confirm=True, revocation=revoke)
        self.assertFalse(self.visit(1)['port']['can_continue'])
        view = self.visit(3)
        self.assertTrue(view['port']['can_continue'])
        self.rejected()
        self.action('continue-port', confirm=True, revision=view['revision'])
        self.wait_for(lambda: not self.listener.gateway.network_limit.paused)
        self.transfer()
        self.action('revoke-port', confirm=True, revocation=revoke)
        self.assertEqual(self.visit(2)['port']['remaining'], 0)
        self.rejected()

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_browser_defaults_to_one_point_and_confirms_wider_scope(self):
        limited, automatic = self.enable('all')
        script = HARNESS + """
const t = key => key, prompts = [];
window.confirm = text => { prompts.push(text); return accepted; };
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => { element.isConnected = true; root.append(element); };
""" + web.panel_script(web.APP_JS.with_name('network-trust.js'))
        script += '\nconst [initial, limited, automatic] = ' + json.dumps(
            [self.initial, limited, automatic]) + ';\n' + """
(async () => {
  const panel = byTag('details')[0], port = initial.port.number;
  answer(initial); panel.open = true; panel.events.toggle(); await tick();
  const limit = uiLabel('trustPort.guestLimit'), resume = uiLabel('trustPort.resume');
  await click(limit);
  assert.equal(calls.length, 1);
  accepted = true; answer(limited); await click(limit);
  assert.deepEqual(calls[1][1], {action:'limit-guest', confirm:true, revision:initial.revision, port});
  const scope = byTag('select').find(e => e.value === 'this');
  assert.ok(scope);
  accepted = false; await click(resume);
  assert.ok(prompts.at(-1).includes(uiLabel('trustPort.guestHere')));
  assert.equal(calls.length, 2);
  scope.value = 'all';
  accepted = true; answer(automatic); await click(resume);
  assert.ok(prompts.at(-1).includes(uiLabel('trustPort.guestAll')));
  assert.ok(prompts.at(-1).includes('127.0.0.1:' + port));
  assert.deepEqual(calls[2][1], {action:'resume-guest', confirm:true, revision:limited.revision, port, scope:'all'});
  assert.ok(root.textContent.includes(uiLabel('trustPort.guestAll')));
})().catch(err=>{console.error(err); process.exitCode=1;});
"""
        web.node_ok(script)
