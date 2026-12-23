"""Owner-only schedule restrictions, with synthetic network readings and private selections."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import trust_panel as panel
from proxy_workbench.proxies.own import schedule as personal_schedule
from proxy_workbench.network.trusted import networks as tn
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.support import web_support as web
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_personal_schedule import Clock, FakeDesk, PROFILE, SPEC
from tests.web.test_personal_ui import HARNESS


HOME, MAC = 'wifi-marker', '02:00:5e:10:01:02'


def snapshot(seq, now, **overrides):
    return dict(dict(type='snapshot', seq=seq, observed_at=now, medium='wifi',
                     name=HOME, anchors=[MAC], online=True, captive='no'), **overrides)


class ScheduleTrustTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = Clock()
        self.desk = FakeDesk()
        self.desk.worker = object()
        self.desk.add('one')
        self.desk.add('two')
        self.schedule = self.desk.schedule = personal_schedule.Schedule(self.desk, clock=self.clock, background=False)
        self.addCleanup(self.schedule.close)
        self.plan = self.create('one')
        self.guard = DeliveryGuard()
        self.guard.attach_tracker(tn.NetworkTracker(tn.TrustPolicy.new(), wall=self.clock, monotonic=self.clock))
        preview = SimpleNamespace(closed=False, delivery=self.guard, close=lambda **kw: None)
        preview.observe_network = lambda raw: self.guard.observe_network(raw, close=preview.close)
        self.app = SimpleNamespace(data=self.home, personal=self.desk, vpn_preview=preview)
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_NETWORK_WATCH='1'))
        self.enterContext(patch.object(panel._Panel, 'watch', return_value=None))
        panel.attach(self.app)
        self.addCleanup(panel.close, self.app)
        self.path = self.home / 'network-snapshot.json'
        self.seq = 0
        self.view = self.action('trust', confirm=True, revision=self.read()['revision'], vpn='optional')

    def create(self, key):
        return self.schedule.action(dict(action='create', confirm=True, ids=[key], storage='session',
                                         profile_id=PROFILE, interval_min=15))['created']

    def action(self, action, **args):
        result = panel.action(self.app, dict(action=action, **args))
        for marker in (PROFILE, HOME, MAC, self.plan, 'private-note', '.invalid'):
            self.assertNotIn(marker, json.dumps(result))
        return result

    def write(self, **args):
        self.path.write_text(json.dumps(snapshot(self.seq, self.clock(), **args)))
        self.path.chmod(0o600)

    def read(self, **args):
        self.seq += 1
        self.write(**args)
        return self.action('observe', confirm=True)

    def limit(self, review=None, index=0):
        return self.action('limit-plan', index=index, confirm=True, revision=(review or self.view)['revision'])

    def tick(self):
        return self.schedule.action({'action': 'run-due'})

    def test_owner_consent_only_and_fresh_plan_position(self):
        self.assertNotIn('network_limit', self.schedule.plans[self.plan])
        for extra in (dict(confirm=False), dict(index=False), dict(profile=PROFILE)):
            with self.assertRaisesRegex(VpnError, 'invalid_request'):
                self.action('limit-plan', **dict(dict(index=0, confirm=True, revision=self.view['revision']), **extra))
        self.create('two')
        with self.assertRaisesRegex(VpnError, 'stale_review'):
            self.limit()
        review = self.action('status')
        limited = self.limit(review)
        self.assertTrue(limited['plans'][0]['allowed'])
        with self.assertRaisesRegex(VpnError, 'stale_review'):
            self.limit(review)
        self.read(online=False)
        self.clock.now += 900
        self.assertIsNotNone(self.tick()['started'])
        self.assertEqual(self.desk.checks()[0]['ids'], ['two'])

    def test_expiry_retry_and_changed_profile(self):
        self.limit()
        self.clock.now += 31
        self.assertFalse(self.action('status')['plans'][0]['allowed'])
        self.clock.now += 3569
        fresh = self.read()
        self.assertEqual(fresh['plans'][0]['remaining'], 0)
        self.assertIsNone(self.tick()['started'])
        self.limit(fresh)
        self.desk.profiles[0]['spec']['target'] = 'https://other.invalid/'
        self.assertIsNone(self.tick()['started'])
        self.assertEqual(self.schedule.plans[self.plan]['reason'], 'profile_changed')
        self.assertEqual(self.action('status')['plans'], [])

    def test_lost_snapshot_replay_and_new_sequence(self):
        self.limit()
        self.write(captive='yes')
        self.assertFalse(self.action('status')['plans'][0]['allowed'])
        self.write()
        self.assertFalse(self.action('status')['plans'][0]['allowed'])
        self.assertTrue(self.read()['plans'][0]['allowed'])
        self.guard.interrupt('sleep', lambda **kw: None)
        self.guard.interrupt('wake', lambda **kw: None)
        self.assertFalse(self.action('status')['plans'][0]['allowed'])
        self.assertTrue(self.read()['plans'][0]['allowed'])

    def test_pause_resume_and_never_stop_replacement_worker(self):
        self.limit()
        self.clock.now += 900
        for changes in (dict(captive='yes'), dict(captive='unknown'), dict(online=False),
                        dict(anchors=['02:00:5e:10:01:03']), dict(anchors=[MAC, '02:00:5e:10:01:04'])):
            self.read(**changes)
            self.assertIsNone(self.tick()['started'])
        self.read()
        self.assertEqual(self.tick()['started'], self.plan)
        self.read(captive='yes')
        self.tick()
        self.assertFalse(self.desk.running)
        self.assertEqual(self.tick()['finished'], self.plan)
        self.clock.now += 900
        self.read()
        self.assertEqual(self.tick()['started'], self.plan)
        self.desk.worker = object()
        self.read(online=False)
        self.tick()
        self.assertTrue(self.desk.running)
        self.assertEqual(self.desk.calls.count(('stop', {})), 1)

    def test_forget_retrust_cannot_reactivate_and_changed_grant_is_rejected(self):
        view = self.limit()
        self.action('forget', index=0, confirm=True, revision=view['revision'])
        view = self.action('trust', confirm=True, revision=self.read()['revision'], vpn='optional')
        self.assertFalse(view['plans'][0]['allowed'])
        self.assertFalse(view['plans'][0]['can_limit'])
        other = self.create('two')
        self.desk.items['two']['revision'] += 1
        with self.assertRaisesRegex(VpnError, 'stale_review'):
            self.limit(self.action('status'), index=1)
        self.assertEqual(self.schedule.plans[other]['reason'], 'revision_changed')

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_panel_confirmation_sends_only_current_review_and_index(self):
        script = HARNESS + r"""
const t = key => key;
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => { element.isConnected = true; root.append(element); };
""" + web.panel_script(web.APP_JS.with_name('network-trust.js'))
        script += '\nconst view = ' + json.dumps(self.view) + ';\n' + r"""
(async () => {
  const panel = byTag('details')[0];
  answer(view);
  panel.open = true;
  panel.events.toggle();
  await tick();
  await click('Only on this network');
  assert.equal(calls.length, 1);
  accepted = true;
  answer(view);
  await click('Only on this network');
  assert.deepEqual(calls[1], ['/api/network-trust',
    {action:'limit-plan', index:0, confirm:true, revision:view.revision}]);
})().catch(err=>{console.error(err); process.exitCode=1;});
"""
        web.node_ok(script)


class DesktopLimitTests(unittest.TestCase):
    def test_real_owner_route_watcher_and_worker_stop(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1', PROXY_WORKBENCH_NETWORK_WATCH=''))
        self.enterContext(patch.object(panel, 'sys', SimpleNamespace(platform='linux')))
        link = {}
        self.enterContext(patch.object(tn, 'current_network',
                                       side_effect=lambda seq, with_path: (snapshot(seq, time.time(), **link), None)))
        server = web.ServerFixture(home)
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = lambda: None
        clock = Clock(time.time())
        desk.schedule.clock = clock
        started = threading.Event()

        def worker(*args):
            started.set()
            desk.stop.wait(10)

        self.enterContext(patch.object(desk, '_worker', side_effect=worker))

        def post(path, **body):
            reply = server.client.post('/api/' + path, json=body)
            self.assertEqual(reply.status_code, 200, reply.text)
            return reply.json()

        ticket = post('personal/preview', text='http://owned.invalid:8412')['ticket']
        key = post('personal/import', ticket=ticket, storage='session')['items'][0]['id']
        profile = post('personal/profile-save', storage='session', name='local', **SPEC)['profiles'][0]
        post('personal/schedule', action='create', storage='session', confirm=True,
             profile_id=profile['id'], ids=[key], interval_min=15)
        view = post('network-trust', action='watch-live', confirm=True)
        view = post('network-trust', action='trust', confirm=True, revision=view['revision'], vpn='optional')
        view = post('network-trust', action='limit-plan', confirm=True, revision=view['revision'], index=0)
        self.assertTrue(view['plans'][0]['allowed'])
        clock.now += 900
        desk.schedule.wake.set()
        self.assertTrue(started.wait(3))
        link.update(captive='yes')
        view = post('network-trust', action='observe-live', confirm=True)
        self.assertFalse(view['plans'][0]['allowed'])
        self.assertTrue(desk.stop.wait(3))
        desk.worker.join(3)
        self.assertFalse(desk.running)
        self.assertTrue(post('personal/schedule', action='list')['plans'][0]['network_paused'])
