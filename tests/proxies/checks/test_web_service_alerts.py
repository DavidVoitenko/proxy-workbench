"""Opt-in pool and schedule alerts on the local GUI with synthetic data."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.web.test_web_local_alerts import HARNESS


class ServiceAlertReader(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wb = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.wb.conn
        server = self.enterContext(closing(ws.ServerFixture(self.home)))
        self.client = server.client

    def snapshot(self):
        with patch.object(proxytool, 'Workbench', side_effect=AssertionError('unexpected write-capable reader')):
            result = self.client.get('/api/pools?alerts=1')
        self.assertEqual(result.status_code, 200, result.text[:150])
        self.assertNotIn('private-', result.text)
        return result.json()

    def test_only_active_members_count_and_configuration_changes_reset_identity(self):
        store = self.wb.pools()
        for name, minimum in [('north', 2), ('west', 1), ('off', 0)]:
            store.create(name, collection_id=db.PUBLIC_COLLECTION_ID, profile_id='private-profile',
                         desired=5, minimum=minimum)
        for phase in ('active', 'probation', 'reserve', 'cooldown'):
            store.add_member('north', 'private-' + phase, phase, now=100)
        version = self.conn.execute('PRAGMA data_version').fetchone()[0]
        self.assertEqual(self.client.get('/api/pools?alerts=1', headers={'X-Workbench-Token': ''}).status_code, 403)
        first, second = self.snapshot()['pools']
        self.assertEqual(self.conn.execute('PRAGMA data_version').fetchone()[0], version)
        self.assertEqual((first['id'], first['served'], second['served']), ('north', 1, 0))
        self.assertEqual(first['served'], store.status('north').served)
        self.assertNotEqual(first['ref'], second['ref'])
        store.add_member('north', 'private-active2', 'active', now=120)
        self.assertEqual(self.snapshot()['pools'][0], dict(first, served=2))
        store.set_target('north', minimum=1)
        self.assertNotEqual(self.snapshot()['pools'][0]['ref'], first['ref'])

    def test_consecutive_failed_runs_and_merged_wakeups_exclude_disabled_schedules(self):
        self.conn.executemany('INSERT INTO schedules(id,enabled,paused) VALUES(?,?,?)',
                              [('morning', 1, 0), ('night', 0, 0), ('resting', 1, 1)])

        def append(index, state, missed=0):
            self.conn.execute('INSERT INTO schedule_run(id,schedule_id,started_at,state,missed,counters_json) '
                              'VALUES(?,?,?,?,?,?)', ('private-run-' + str(index), 'morning', index, state, missed,
                                                     json.dumps({'note': 'private-note'})))
            self.conn.commit()
            row, = self.snapshot()['schedules']
            self.assertEqual(row['id'], 'morning')
            return row['missed']

        self.assertLess(append(1, 'failed'), 2)
        self.assertEqual(append(2, 'skipped'), 2)
        self.assertEqual(append(3, 'running'), 2)
        self.assertEqual(append(4, 'succeeded'), 0)
        self.assertEqual(append(5, 'queued', 12), 12)


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class ServiceAlertUI(unittest.TestCase):
    def run_js(self, checks):
        script = ws.panel_script(ws.APP_JS.with_name('alerts.js'))
        ws.node_ok(HARNESS + r"""
let now = 10000000;
Date.now = () => now;
const timers = new Map();
let serial = 0, calls = 0, offline = false;
function setTimeout(fn, delay) {
  const id = ++serial;
  timers.set(id, {fn, delay});
  return id;
}
function clearTimeout(id) { timers.delete(id); }
const a = {ref:'a'.repeat(24), id:'north-private', served:2, minimum:2};
const b = {ref:'b'.repeat(24), id:'west-private', served:3, minimum:1};
const schedule = {ref:'c'.repeat(24), id:'night-private', missed:0};
const view = {pools:[a,b], schedules:[schedule]};
const update = () => handlers['pwb:pools-updated']();
async function api(path) {
  assert.equal(path, '/api/pools?alerts=1');
  calls++;
  if (offline) throw Error('temporary failure');
  return view;
}
window.Notification = class {
  static permission = 'granted';
  static async requestPermission() { return this.permission; }
  constructor(name, options) { popups.push(options); }
};
""" + script + '\n(async () => {\n' + checks +
                   '\n})().catch(err => {console.error(err); process.exitCode = 1;});')

    def test_one_notice_per_crossing_with_independent_minimums_and_hourly_cooldown(self):
        self.run_js(r"""
enable();
await update();
assert.equal(calls, 0);
assert.equal(timers.size, 0);
change('services', true);
await $('alerts-system').onclick();
assert.equal(calls, 1);
assert.equal(timers.size, 1);
assert.equal([...timers.values()][0].delay, 60000);
a.served = 1;
await update();
a.served = 0;
await update();
assert.equal(toasts.length, 1);
assert(toasts[0].includes(a.id));
assert(toasts[0].includes('minimum 2'));
b.served = 0;
await update();
assert(toasts[1].includes(b.id));
offline = true;
a.served = 2;
await update();
assert.equal(toasts.length, 2);
offline = false;
await update();
assert(toasts[2].includes('recovered'));
a.served = 1;
await update();
a.served = 2;
await update();
assert.equal(toasts.length, 3);
now += 3600000;
a.served = 1;
await update();
assert.equal(toasts.length, 4);
assert.equal(popups.length, 4);
assert(!JSON.stringify(popups).includes('private'));
assert(!JSON.stringify(saved()).includes('private'));
change('services', false);
assert.equal(timers.size, 0);
const before = calls;
await update();
assert.equal(calls, before);
""")

    def test_no_replay_after_enable_no_false_recovery_and_one_wakeup_notice(self):
        self.run_js(r"""
a.served = 0;
schedule.missed = 9;
enable();
change('services', true);
await Promise.resolve();
assert.deepEqual(toasts, []);
a.ref = 'e'.repeat(24);
a.minimum = 1;
a.served = 2;
schedule.missed = 1;
await update();
assert.deepEqual(toasts, []);
schedule.missed = 18;
await update();
assert.equal(toasts.length, 1);
assert(toasts[0].includes('18'));
assert(toasts[0].includes(schedule.id));
now += 7200000;
await update();
assert.equal(toasts.length, 1);
schedule.missed = 0;
await update();
schedule.missed = 2;
await update();
assert.equal(toasts.length, 2);
assert.equal(saved().entries[0].kind, 'scheduleMissed');
change('enabled', false);
assert.equal(timers.size, 0);
""")
