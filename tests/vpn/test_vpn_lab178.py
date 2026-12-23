"""Desktop recovery from a lost guest using private synthetic inputs and pipes."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import desktop as desktop_updates
from proxy_workbench.vpn import lab_inputs as vpn_lab_inputs, lab_runtime as lab, wake as vpn_wake
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_lab_inputs139 import FIXTURE, digest
from tests.vpn.test_vpn_lab_runtime139 import SCRIPT
from tests.support.web_support import ServerFixture, node_ok


@unittest.skipUnless(os.name == 'posix', 'private POSIX inputs and pipes')
class RecoverGuest(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        guest = self.home / 'guest'
        guest.mkdir(mode=0o700)
        for name, body in FIXTURE.items():
            dest = guest / name
            dest.write_bytes(body)
            dest.chmod(0o700 if name == 'IsolatedLinux' else 0o600)
        self.enterContext(patch.object(vpn_lab_inputs, 'IMAGE_SHA256', digest(FIXTURE['Image'])))
        self.lab = lab.Manager(guest, vpn_lab_inputs.create(guest))
        self.children = []
        self.mode = 'ok'
        self.enterContext(patch.object(lab, '_launch', self.fixture))
        self.enterContext(patch.object(lab, '_HEARTBEAT_SECONDS', 0.1))
        self.addCleanup(self.lab.close)

    def fixture(self, directory):
        self.assertEqual(directory, self.lab.directory)
        if self.children:
            self.assertIsNotNone(self.children[-1].returncode)
        child = subprocess.Popen(
            [sys.executable, '-I', '-c', SCRIPT, self.mode, FIXTURE['nonce'].decode()],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        )
        self.children.append(child)
        return child

    def wait(self, state):
        with self.lab._changed:
            self.assertTrue(self.lab._changed.wait_for(
                lambda: self.lab.status()['state'] == state, timeout=5
            ), self.lab.status())
            return self.lab.status()

    def lose(self):
        self.children[-1].terminate()
        self.children[-1].wait(timeout=3)
        info = self.lab.status()
        self.assertFalse(info['verified'] or info['fresh_ms'] or info['profile'])
        info = self.wait('error')
        self.assertFalse(info['restored'])
        self.assertEqual(info['code'], 'session_lost')
        return info['recovery']

    def start_and_lose(self):
        self.lab.action(dict(action='start', confirm=True))
        self.assertEqual(self.wait('active')['profile'], 'A')
        offer = self.lose()
        self.assertEqual(offer['profile'], 'A')
        return dict(action='recover', confirm=True, revision=offer['revision'])

    def test_owner_route_recovers_b_only_once_without_exposing_a_or_accepting_overrides(self):
        with patch.object(lab, 'configured', return_value=self.lab), patch.object(desktop_updates.DesktopUpdates, 'start'):
            server = ServerFixture(self.home / 'db')
        self.addCleanup(server.close)

        def post(body, expected=200, **options):
            reply = server.client.post('/api/vpn-lab', json=body, **options)
            self.assertEqual(reply.status_code, expected, reply.text)
            self.assertNotIn(FIXTURE['nonce'].decode(), reply.text)
            self.assertNotIn(str(self.home), reply.text)
            return reply.json()

        post(dict(action='start', confirm=True))
        self.wait('active')
        post(dict(action='apply', confirm=True))
        self.assertEqual(self.wait('active')['profile'], 'B')
        offer = self.lose()
        self.assertEqual(offer['profile'], 'B')
        self.assertEqual(post(dict(action='status'))['recovery'], offer)
        body = dict(action='recover', confirm=True, revision=offer['revision'])
        post(body, 403, headers={'X-Workbench-Token': 'wrong'})
        post(body, 403, headers={'X-Workbench-Fetch-Token': 'wrong'})
        post(dict(body, confirm=1), 400)
        post(dict(body, profile='A'), 400)
        post(dict(body, revision='bad'), 400)
        post(dict(body, revision='0' * 32), 409)
        self.assertEqual(len(self.children), 1)
        self.assertEqual(post(body)['state'], 'starting')
        self.assertEqual(self.wait('active')['profile'], 'B')
        self.assertIsNone(self.lose())
        post(body, 409)
        self.assertEqual(len(self.children), 2)

    def test_pins_rechecked_and_offer_consumed_even_on_failure(self):
        body = self.start_and_lose()
        (self.lab.directory / 'tests.cpio.gz').write_bytes(b'changed')
        self.lab.action(body)
        self.assertEqual(self.wait('error')['code'], 'inputs_unavailable')
        with self.assertRaises(lab.Busy):
            self.lab.action(body)
        self.assertEqual(len(self.children), 1)

    def test_sleep_expiry_and_stale_dialog_revoke_recovery(self):
        body = self.start_and_lose()
        vpn_wake.interrupt(SimpleNamespace(vpn_lab=self.lab), 'sleep')
        with self.assertRaises(lab.Busy):
            self.lab.action(body)
        fresh = self.start_and_lose()
        with self.assertRaises(lab.Busy):
            self.lab.action(body)
        with patch.object(lab.time, 'monotonic', return_value=lab.time.monotonic() + 61):
            with self.assertRaises(lab.Busy):
                self.lab.action(fresh)
        self.assertIsNone(self.lab.status()['recovery'])

    def test_missing_ack_during_switch_never_offers_replay(self):
        self.mode = 'lost'
        self.lab.action(dict(action='start', confirm=True))
        self.wait('active')
        self.lab.action(dict(action='apply', confirm=True))
        self.assertIsNone(self.wait('error')['recovery'])

    def test_expired_heartbeat_closes_guest_and_rechecks_a(self):
        self.lab.action(dict(action='start', confirm=True))
        self.wait('active')
        with self.lab._changed:
            self.lab._last_verified -= 8
            self.assertFalse(self.lab.status()['verified'])
            with self.assertRaises(lab.Busy):
                self.lab.action(dict(action='apply', confirm=True))
        offer = self.wait('error')['recovery']
        self.lab.action(dict(action='recover', confirm=True, revision=offer['revision']))
        self.assertEqual(self.wait('active')['profile'], 'A')
        self.lab.stop()
        self.assertTrue(self.wait('off')['restored'])


@unittest.skipUnless(shutil.which('node'), 'requires Node')
class GuestPanel(unittest.TestCase):
    def test_poll_after_disconnect_and_confirm_once(self):
        source = (Path(lab.__file__).parents[1] / 'ui/vpn-lab.js').read_text(encoding='utf-8')
        node_ok("""
const assert = require('node:assert/strict');
const nodes = {}, timers = new Map(), calls = [];
const currentTab = 'gateway', uiLabel = key => key;
let consent = false;
const window = {confirm(){return consent;}, addEventListener(){}};
const document = {
  addEventListener(){},
  getElementById(id){return nodes[id];},
  createElement(){return {dataset:{}, setAttribute(){}, append(){},
    set id(id){nodes[id] = this;}, addEventListener(type, cb){this[type] = cb;}};}
};
nodes['page-gateway'] = {querySelector(){return {after(){}};}};
const setTimeout = (cb,delay) => {timers.set(cb,delay);return cb;};
const clearTimeout = cb => timers.delete(cb);
const revision = 'a'.repeat(32);
const base = {profile:null, verified:false, restored:false};
const replies = [
  {...base, state:'active', verified:true, profile:'B', fresh_ms:6000},
  null,
  {...base, state:'error', code:'session_lost', recovery:{profile:'B', revision}},
  {...base, state:'starting'}
];
async function api(url, body){
  calls.push(body);
  const next = replies.shift();
  if (!next) throw Error();
  return next;
}
""" + source + """
(async () => {
  await new Promise(resolve => setImmediate(resolve));
  const status = nodes['vpn-lab-status'], recover = nodes['vpn-lab-recover'];
  assert.equal(status.dataset.profile, 'B');
  function fire(predicate){
    const cb = [...timers.keys()].find(cb => predicate(timers.get(cb)));
    timers.delete(cb);
    return cb();
  }
  await fire(ms => ms > 3000);
  assert.equal(status.dataset.profile, '');
  assert.equal(status.dataset.state, 'unverified');
  await fire(() => true);
  assert.equal(status.dataset.state, 'unavailable');
  await fire(() => true);
  assert.equal(status.dataset.profile, '');
  assert.equal(recover.disabled, false);
  await recover.click();
  assert.equal(calls.length, 3);
  consent = true;
  await recover.click();
  await recover.click();
  assert.deepEqual(calls.slice(3), [{action:'recover', confirm:true, revision}]);
  assert.equal(status.dataset.state, 'starting');
  assert.equal(recover.hidden, true);
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
