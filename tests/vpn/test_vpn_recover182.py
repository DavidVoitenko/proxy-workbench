"""One owner-approved automatic return, with a synthetic guest only."""
import os
from pathlib import Path
import shutil
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import desktop as desktop_updates
from proxy_workbench.vpn import lab_inputs as vpn_lab_inputs, lab_runtime as lab, wake as vpn_wake
from tests.vpn import test_vpn_lab178 as manual
from tests.support.web_support import ServerFixture, node_ok


@unittest.skipUnless(os.name == 'posix', 'private POSIX inputs and pipes')
class AutomaticGuest(unittest.TestCase):
    setUp = manual.RecoverGuest.setUp
    fixture = manual.RecoverGuest.fixture
    wait = manual.RecoverGuest.wait

    def begin(self):
        self.lab.action(dict(action='start', confirm=True))
        rev = self.wait('active')['automatic']['revision']
        self.lab.action(dict(action='arm', confirm=True, revision=rev))
        return rev

    def drop(self):
        child = self.children[-1]
        child.terminate()
        child.wait(timeout=3)

    def test_owner_route_one_grant_follows_verified_b_without_further_requests(self):
        with patch.object(lab, 'configured', return_value=self.lab), patch.object(desktop_updates.DesktopUpdates, 'start'):
            server = ServerFixture(self.home / 'db')
        self.addCleanup(server.close)

        def post(body, expected=200, **options):
            reply = server.client.post('/api/vpn-lab', json=body, **options)
            self.assertEqual(reply.status_code, expected, reply.text)
            for private in (str(self.home), self.lab.digest, manual.FIXTURE['nonce'].decode()):
                self.assertNotIn(private, reply.text)
            return reply.json()['automatic'] if expected == 200 else None

        post(dict(action='start', confirm=True))
        self.wait('active')
        available = post(dict(action='status'))
        self.assertEqual(available['state'], 'available')
        grant = dict(action='arm', confirm=True, revision=available['revision'])
        post(grant, 403, headers={'X-Workbench-Token': 'wrong'})
        post(grant, 403, headers={'X-Workbench-Fetch-Token': 'wrong'})
        post(grant, 403, headers={'Origin': 'http://example.invalid'})
        post(dict(grant, confirm=1), 400)
        post(dict(grant, profile='B'), 400)
        post(dict(grant, revision='bad'), 400)
        post(dict(grant, revision='f' * 32), 409)
        self.assertEqual(post(grant)['state'], 'armed')
        post(grant, 409)
        post(dict(action='apply', confirm=True))
        self.assertEqual(self.wait('active')['profile'], 'B')
        self.drop()
        with self.lab._changed:
            self.assertTrue(self.lab._changed.wait_for(
                lambda: (self.lab.status()['automatic'] or {}).get('state') == 'used', 5))
        info = self.lab.status()
        self.assertTrue(info['verified'])
        self.assertEqual(info['profile'], 'B')
        self.assertIsNone(info['code'])
        self.assertEqual(post(dict(action='status')), dict(state='used', revision=None))
        post(grant, 409)
        self.drop()
        self.assertIsNone(self.wait('error')['recovery'])
        self.assertEqual(len(self.children), 2)
        post(dict(action='start', confirm=True))
        self.assertEqual(self.wait('active')['automatic']['state'], 'available')
        post(grant, 409)

    def test_revoke_rotates_consent_and_leaves_only_manual_recovery(self):
        revision = self.begin()
        self.lab.action(dict(action='disarm', revision=revision))
        with self.assertRaises(lab.Busy):
            self.lab.action(dict(action='arm', confirm=True, revision=revision))
        self.drop()
        offer = self.wait('error')['recovery']
        self.assertEqual(len(self.children), 1)
        self.lab.action(dict(action='recover', confirm=True, revision=offer['revision']))
        self.assertIsNone(self.wait('active')['automatic'])

    def test_heartbeat_timeout_recovers_a_and_a_clean_stop_is_final(self):
        self.begin()
        with self.lab._changed:
            self.lab._last_verified -= 8
            self.assertTrue(self.lab._changed.wait_for(
                lambda: len(self.children) == 2 and self.lab.status()['verified'], 8))
        self.assertEqual(self.lab.status()['profile'], 'A')
        self.lab.stop()
        self.assertTrue(self.wait('off')['restored'])
        self.assertEqual(len(self.children), 2)

    def test_revocation_and_lifecycle_during_reverification_prevent_launch(self):
        verify = vpn_lab_inputs.verify
        for index, event in enumerate(('disarm', 'sleep', 'wake', 'network', 'close'), 1):
            with self.subTest(event=event):
                revision = self.begin()
                checking = threading.Event()
                resume = threading.Event()

                def pause(*args):
                    checking.set()
                    resume.wait(4)
                    return verify(*args)

                with patch.object(vpn_lab_inputs, 'verify', side_effect=pause):
                    self.drop()
                    self.assertTrue(checking.wait(3))
                    info = self.lab.status()
                    self.assertIsNone(info['profile'])
                    self.assertEqual(info['automatic']['state'], 'restarting')
                    if event == 'disarm':
                        self.lab.action(dict(action='disarm', revision=revision))
                    elif event == 'close':
                        closer = threading.Thread(target=self.lab.close)
                        closer.start()
                        with self.lab._changed:
                            self.assertTrue(self.lab._changed.wait_for(lambda: self.lab._closed, 2))
                    else:
                        vpn_wake.interrupt(SimpleNamespace(vpn_lab=self.lab), event)
                    resume.set()
                    self.assertEqual(self.wait('off')['automatic']['state'], 'cancelled')
                    if event == 'close':
                        closer.join(2)
                self.assertEqual(len(self.children), index)
                self.assertIsNone(self.lab.status()['recovery'])

    def test_original_pins_required_and_budget_consumed_before_verification(self):
        self.begin()
        (self.lab.directory / 'Image').write_bytes(b'changed')
        self.drop()
        result = self.wait('error')
        self.assertEqual(result['code'], 'inputs_unavailable')
        self.assertEqual(result['automatic']['state'], 'failed')
        self.assertIsNone(result['recovery'])
        self.assertEqual(len(self.children), 1)

    def test_no_return_for_incomplete_switch_or_expired_attempt(self):
        self.mode = 'lost'
        self.begin()
        self.lab.action(dict(action='apply', confirm=True))
        self.assertIsNone(self.wait('error')['recovery'])
        self.assertEqual(len(self.children), 1)
        self.mode = 'ok'
        self.begin()
        with patch.object(lab, '_RECOVERY_SECONDS', 0):
            self.drop()
            self.assertEqual(self.wait('error')['automatic']['state'], 'failed')
        self.assertEqual(len(self.children), 2)

    def test_standalone_route_change_stops_instead_of_restarting(self):
        with patch.object(lab.local_network, 'route_addresses', return_value=('first',)) as routes:
            self.begin()
            routes.return_value = ('different',)
            result = self.wait('off')
            self.assertIsNone(result['recovery'])
            self.assertIsNone(result['automatic'])
            self.assertEqual(len(self.children), 1)


@unittest.skipUnless(shutil.which('node'), 'requires Node')
class AutomaticPanel(unittest.TestCase):
    def test_confirmation_revoke_and_visible_receipt(self):
        source = (Path(lab.__file__).parents[1] / 'ui/vpn-lab.js').read_text(encoding='utf-8')
        node_ok("""
const assert = require('node:assert/strict');
const nodes = {}, calls = [];
const currentTab = 'gateway', uiLabel = key => key, setTimeout = () => {}, clearTimeout = () => {};
let consent = false;
const window = {confirm(question){assert.equal(question, 'vpnLab.confirmArm');return consent;}, addEventListener(){}};
const document = {
  addEventListener(){}, getElementById(id){return nodes[id];},
  createElement(){return {dataset:{}, setAttribute(){}, append(){},
    set id(id){nodes[id] = this;}, addEventListener(type, cb){this[type] = cb;}};}
};
nodes['page-gateway'] = {querySelector(){return {after(){}};}};
const revision = 'a'.repeat(32);
const states = ['available','armed','available','used'];
async function api(url, body){
  assert.equal(url, '/api/vpn-lab');
  calls.push(body);
  return {state:'active', verified:true, profile:'B', fresh_ms:6000, restored:false,
          automatic:{state:states.shift(), revision}};
}
""" + source + """
(async () => {
  await new Promise(resolve => setImmediate(resolve));
  const arm = nodes['vpn-lab-arm'], revoke = nodes['vpn-lab-disarm'], status = nodes['vpn-lab-status'];
  await arm.click();
  assert.equal(calls.length, 1);
  consent = true;
  await arm.click();
  assert.equal(arm.hidden, true);
  assert.match(status.textContent, /vpnLab.armed/);
  await revoke.click();
  assert.equal(revoke.hidden, true);
  await nodes['vpn-lab-refresh'].click();
  assert.match(status.textContent, /vpnLab.used/);
  assert.equal(arm.hidden, true);
  assert.deepEqual(calls, [{action:'status'}, {action:'arm', revision, confirm:true},
                           {action:'disarm', revision}, {action:'status'}]);
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
