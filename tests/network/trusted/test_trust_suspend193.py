"""Owner actions, Desktop events and real loopback listeners with synthetic networks."""
import json
import shutil
import socket
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network import trust_panel as network_trust_panel
from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn import wake as vpn_wake
from tests.project import test_trust_routes175 as routes
from tests.support import web_support as web
from tests.network.test_network_trust_panel162 import snapshot
from tests.web.test_personal_ui import HARNESS
from tests.desktop.test_trust_resume185 import DesktopSignals


class SuspendPort(DesktopSignals):
    def hold(self):
        return self.action('suspend-port', confirm=True, revocation=self.limit()['port']['revocation'])

    def test_owner_pause_survives_sleep_portal_and_return_until_new_confirmation(self):
        listener = self.desk.listener
        used = sum(self.transfer())
        held = self.hold()
        limit = listener.gateway.network_limit
        self.assertTrue(held['port']['suspended'])
        self.assertFalse(held['port']['auto'])
        self.assertTrue(limit.paused)
        self.signal('sleep')
        self.signal('wake')
        self.signal('network', dict(status='captive_portal'))
        seq = self.panel.seen
        self.signal('network', dict(status='satisfied'))
        self.wait_for(lambda: self.panel.seen > seq and limit.tracker.status()['state'] == 'trusted')
        self.assertFalse(limit.allowed())
        self.assertFalse(limit.permits(resume=self.panel.observation))
        with socket.create_connection(('127.0.0.1', listener.port), timeout=2) as client:
            self.assert_closed(client)
        self.action('continue-port', confirm=True, revision=held['revision'], status=409)
        view = self.action('status')
        self.link = dict(name='unknown')
        self.action('continue-port', confirm=True, revision=view['revision'], status=409)
        self.assertFalse(self.action('status')['port']['can_continue'])
        self.link = {}
        view = self.action('observe-live', confirm=True)
        self.action('continue-port', confirm=True, revision=view['revision'], rules=[0], status=400)
        self.action('continue-port', confirm=False, revision=view['revision'], status=400)
        self.assertTrue(limit.paused)
        resumed = self.action('continue-port', confirm=True, revision=view['revision'])
        self.assertTrue(resumed['port']['auto'])
        self.assertLessEqual(resumed['port']['remaining'], held['port']['remaining'])
        self.wait_for(lambda: not limit.paused)
        self.assertIs(listener, self.desk.listener)
        self.assertGreaterEqual(listener.info()['device_budget']['used_bytes'], used)
        self.transfer()
        for _ in range(2):
            self.signal('network', dict(status='captive_portal'))
            self.assertTrue(limit.paused)
            self.signal('network', dict(status='satisfied'))
            self.wait_for(lambda: not limit.paused)
            self.transfer()

    def test_cannot_create_return_consent_or_override_phone_or_deadline(self):
        limited = self.limit(auto=False)
        token = limited['port']['revocation']
        self.action('suspend-port', confirm=True, revocation=token, status=409)
        self.action('continue-port', confirm=True, revision=limited['revision'], status=409)
        self.action('resume-port', confirm=True, revision=limited['revision'])
        self.action('suspend-port', confirm=True, revocation='unknown', status=409)
        self.action('suspend-port', confirm=1, revocation=token, status=400)
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        self.assertFalse(limit.paused)
        held = self.action('suspend-port', confirm=True, revocation=token)
        self.assertTrue(listener.set_phone_pause(True, lambda: True))
        self.action('continue-port', confirm=True, revision=held['revision'], status=409)
        self.assertTrue(listener.set_phone_pause(False, lambda: True))
        view = self.action('status')
        self.assertTrue(view['port']['can_continue'])
        limit.mono -= 3601
        self.action('continue-port', confirm=True, revision=view['revision'], status=409)
        self.assertTrue(limit.paused)
        self.assertFalse(limit.returns)

    def test_background_route_round_trip_invalidates_open_review(self):
        held = self.hold()
        for path in (b'different-route', None):
            with self.panel.lock:
                seq = self.panel.seen
                self.route = path
                self.panel.refresh.set()
            self.wait_for(lambda: self.panel.seen > seq)
        self.action('continue-port', confirm=True, revision=held['revision'], status=409)
        view = self.action('status')
        self.assertTrue(view['port']['can_continue'])
        self.action('stop-live', confirm=True)
        self.action('continue-port', confirm=True, revision=view['revision'], status=409)
        self.action('watch-live', confirm=True)
        self.assertTrue(self.desk.listener.gateway.network_limit.paused)
        forgotten = self.action('forget', index=0, confirm=True, revision=self.action('status')['revision'])
        self.assertFalse(forgotten['port']['suspended'])
        self.assertEqual(forgotten['port']['remaining'], 0)
        self.action('continue-port', confirm=True, revision=view['revision'], status=409)

    def test_changed_policy_during_live_read_cannot_restore_old_consent(self):
        held = self.hold()
        policy = self.panel.path.read_bytes()

        def change_policy(seq, with_path):
            self.panel.path.write_bytes(trusted_networks.TrustPolicy.new().dumps())
            return snapshot(seq, time.time()), None

        with patch.object(trusted_networks, 'current_network', side_effect=change_policy):
            self.action('continue-port', confirm=True, revision=held['revision'], status=409)
        self.panel.path.write_bytes(policy)
        port = self.observe()
        self.assertTrue(port['paused'])
        self.assertEqual(port['remaining'], 0)
        self.assertFalse(port['auto'])

    def test_shutdown_blocks_return_before_waiting_for_slow_watcher(self):
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        reading, release = threading.Event(), threading.Event()

        def slow(seq, with_path):
            reading.set()
            release.wait(5)
            return snapshot(seq, time.time()), None

        with patch.object(trusted_networks, 'current_network', side_effect=slow):
            self.panel.refresh.set()
            self.assertTrue(reading.wait(3))
            closing = threading.Thread(target=network_trust_panel.close, args=(self.server.app,))
            closing.start()
            try:
                self.wait_for(lambda: limit.paused and not limit.auto)
                self.assertTrue(closing.is_alive())
            finally:
                release.set()
                closing.join(4)
            self.assertFalse(closing.is_alive())
            self.assertFalse(limit.allowed())

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_panel_confirms_both_actions_and_disables_return_off_network(self):
        original = self.limit()
        held = self.action('suspend-port', confirm=True, revocation=original['port']['revocation'])
        self.link = dict(captive='yes')
        portal = self.action('observe-live', confirm=True)
        script = HARNESS + r"""
const t = key => key, prompts = [];
window.confirm = text => { prompts.push(text); return accepted; };
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => { element.isConnected = true; root.append(element); };
""" + web.panel_script(web.APP_JS.with_name('network-trust.js'))
        script += '\nconst [initial, held, portal] = ' + json.dumps([original, held, portal]) + ';\n' + r"""
(async () => {
  const panel = byTag('details')[0];
  answer(initial); panel.open = true; panel.events.toggle(); await tick();
  await click('sched.pause');
  assert.equal(calls.length, 1);
  assert.ok(prompts.at(-1).includes('127.0.0.1:' + initial.port.number));
  accepted = true; answer(portal); await click('sched.pause');
  assert.deepEqual(calls[1][1], {action:'suspend-port', confirm:true, revocation:initial.port.revocation});
  assert.ok(button('sched.resume').disabled);
  answer(held); await click('Refresh');
  accepted = false; await click('sched.resume');
  assert.equal(calls.length, 3);
  assert.ok(prompts.at(-1).includes('Automatic return on #1'));
  accepted = true; answer(initial); await click('sched.resume');
  assert.deepEqual(calls[3][1], {action:'continue-port', confirm:true, revision:held.revision});
})().catch(err=>{console.error(err); process.exitCode=1;});
"""
        web.node_ok(script)


class SuspendFile(DesktopSignals):
    use_file = True

    def test_post_pause_sequence_and_time_required(self):
        view = self.limit()
        queued = snapshot(2, time.time())
        held = self.action('suspend-port', confirm=True, revocation=view['port']['revocation'])
        self.assertFalse(held['port']['can_continue'])
        self.source.write_text(json.dumps(queued))
        denied = self.action('observe', confirm=True)
        self.assertFalse(denied['port']['can_continue'])
        self.action('continue-port', confirm=True, revision=denied['revision'], status=409)
        self.source.write_text(json.dumps(snapshot(3, time.time())))
        fresh = self.action('observe', confirm=True)
        self.assertTrue(fresh['port']['can_continue'])
        self.action('continue-port', confirm=True, revision=fresh['revision'])
        self.wait_for(lambda: not self.desk.listener.gateway.network_limit.paused)
        self.transfer()


@unittest.skipIf(getattr(DesktopSignals, '__unittest_skip__', False), 'requires private grant storage')
class SuspendedExits(unittest.TestCase):
    def test_hold_defers_switch_and_host_event_during_rebind_forces_new_read(self):
        case = routes.NetworkExits()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        view = case.action('route-port', **case.body)
        case.action('suspend-port', confirm=True, revocation=view['port']['revocation'])
        case.link = {}
        held = case.action('observe-live', confirm=True)
        self.assertIs(case.listener, case.desk.listener)
        panel = case.server.app._network_trust
        limit = case.listener.gateway.network_limit
        original = case.desk._open_listener
        interrupted = []

        def switch(*args, **kwargs):
            vpn_wake.interrupt(case.server.app, 'network', network_state='captive_portal')
            interrupted.append((case.desk.listener, panel.observation, panel.refresh.is_set()))
            return original(*args, **kwargs)

        with patch.object(case.desk, '_open_listener', side_effect=switch):
            case.action('continue-port', confirm=True, revision=held['revision'])
        self.assertEqual(interrupted, [(None, None, True)])
        self.assertTrue(limit.paused)
        self.assertFalse(limit.allowed())
        self.assertEqual(case.desk.listener.port, case.port)
        self.assertEqual(case.desk.listener.access_id, case.ids[0])
        vpn_wake.interrupt(case.server.app, 'network', network_state='satisfied')
        case.wait_for(lambda: not limit.paused)
        case.transfer()
