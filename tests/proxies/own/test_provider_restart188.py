"""Encrypted Webshare checkpoints across timed attempts. All responses are synthetic."""
from types import SimpleNamespace
import shutil
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import adapters as providers
from tests.proxies.own import test_provider_restart171 as fixture
from tests.web.test_provider_comparison_ui import HARNESS, SCRIPT
from tests.proxies.own.test_provider_restart171 import ETAG, first, unchanged
from tests.proxies.providers.test_provider_sync_recovery import page, row
from tests.support.web_support import node_ok, panel_script


class ScheduledResumeTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.FileResumeTests()
        self.addCleanup(lambda: self.assertTrue(self.f.doCleanups()))
        self.f.setUp()
        self.clock = 0
        self.enterContext(patch.object(providers, 'time', SimpleNamespace(monotonic=lambda: self.clock)))

    def slow(self, response):
        def reply():
            self.clock += 30
            return response
        return reply

    def test_timer_after_unlock_reuses_sealed_page_and_respects_both_deadlines(self):
        f = self.f
        f.call('configure', automatic=True, interval_minutes=15, confirm=True)
        f.now += 900
        f.responses.extend([first(), self.slow(page(row(9), count=2))])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            f.desk.sync._fetch('file', None, scheduled=True)
        state = f.call('status')
        self.assertEqual(state['next_sync'], f.now + 900)
        progress = state['sync_progress']
        self.assertEqual((progress['page'], progress['pages'], progress['records']), (2, 1, 1))
        f.restart()
        self.assertEqual(f.desk.sync.timer.interval, 900)
        f.now += 900
        second = page(row(2), count=2)
        second.headers['ETag'] = '"second"'
        f.responses.extend([second, httpx.Response(503, headers={'Retry-After': '1000'})])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            f.desk.sync._fetch('file', None, scheduled=True)
        f.restart()
        reading = f.desk.handle('provider-calendar', {})['items'][0]
        self.assertEqual(reading['next_sync'], f.now + 1000)
        self.assertEqual(reading['sync_progress']['page'], 1)
        self.assertFalse(reading['sync_progress']['can_resume'])
        f.now += 999
        self.assertIsNone(f.desk.sync._fetch('file', None, scheduled=True))
        self.assertEqual(f.requests, [(1, None), (2, None), (2, None), (1, ETAG)])
        f.desk.close()
        f.open_desk()
        f.now += 1
        self.assertIsNone(f.desk.sync.timer)
        f.responses.extend([unchanged(), unchanged('"second"')])
        f.desk.handle('vault-unlock', dict(password=fixture.PHRASE))
        timer = f.desk.sync.timer
        timer.join(timeout=8)
        self.assertFalse(timer.is_alive())
        self.assertEqual(f.requests[4:], [(1, ETAG), (2, '"second"')])
        state = f.call('status')
        self.assertEqual((state['last_sync'], state['next_sync'], state['error']), (f.now, f.now + 900, ''))
        self.assertNotIn('sync_progress', state)
        self.assertEqual(f.desk.handle('list', {})['items'], f.original)

    def test_seal_exhausting_budget_preserves_progress_without_granting_automatic_refresh(self):
        f = self.f
        save = f.desk._file.save

        def slow_seal(conn):
            save(conn)
            self.clock += 30

        with patch.object(f.desk._file, 'save', slow_seal):
            f.expect_failure(first())
        f.now += 86400
        f.restart()
        self.assertIsNone(f.desk.sync.timer)
        self.assertEqual(f.requests, [(1, None)])
        self.assertEqual(f.call('status')['sync_progress']['page'], 2)
        f.call('configure', automatic=True, confirm=True)
        f.responses.extend([page(row(3), count=2), self.slow(unchanged())])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            f.desk.sync._fetch('file', None, scheduled=True)
        f.restart()
        self.assertEqual(f.call('status')['sync_progress']['page'], 1)
        f.now += 3600
        f.responses.extend([unchanged(), page(row(3), count=2)])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_reduced$'):
            f.desk.sync._fetch('file', None, scheduled=True)
        self.assertEqual(f.desk.handle('list', {})['items'], f.original)
        f.restart()
        f.responses.append(page(row(1), row(3)))
        self.assertTrue(f.call('refresh')['review'])

    def test_changed_revision_blocks_scheduled_resume_and_size_limit_is_terminal(self):
        f = self.f
        f.call('configure', automatic=True, confirm=True)
        f.expect_failure(first(), self.slow(page(row(2), count=2)))
        f.desk._db['file'].execute('UPDATE personal SET revision=revision+1')
        f.restart()
        f.now += 3600
        with self.assertRaisesRegex(personal.PersonalError, '^provider_conflict$'):
            f.desk.sync._fetch('file', None, scheduled=True)
        self.assertEqual(f.requests, [(1, None), (2, None)])
        self.assertNotIn('sync_progress', f.call('status'))
        f.original = f.desk.handle('list', {})['items']
        f.expect_failure(first(), httpx.Response(200, headers={'Content-Length':'4194305'}), code='provider_limit')
        f.restart()
        self.assertNotIn('sync_progress', f.call('status'))


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ScheduledPanelTests(unittest.TestCase):
    def test_panel_follows_automatic_attempt_without_sending_refresh(self):
        node_ok(HARNESS + r"""
document.getElementById = id => id === 'personal-providers' ? root : null;
root.before = () => {};
const timers = [];
const setTimeout = (fn, delay) => timers.push({fn, delay});
const flush = () => new Promise(resolve => setImmediate(resolve));
""" + panel_script(SCRIPT.with_name('providers.js')) + r"""
(async () => {
  const now = 1800000000;
  Date.now = () => now * 1000;
  const account = {connected:true, source:'webshare', storage:'file', file_unlocked:true, automatic:true,
    count:2, last_sync:now-3600, next_sync:now+900};
  const progress = {page:2, pages:1, records:8, expected:10, progress_id:'1'.repeat(32),
    state:'paused', can_resume:false};
  const paused = {...account, error:'provider_rate', rate_limited_until:now+60, sync_progress:progress};
  responses.push(async () => ({connected:false}), async () => paused);
  byTag('button').find(b => b.textContent.startsWith('Providers · Webshare')).click();
  await flush();
  const select = byTag('select').find(s => s.value === 'session');
  select.value = 'file';
  select.events.change();
  await flush();
  assert.ok(root.textContent.includes('Scheduled to resume on ' + new Date((now+900)*1000).toLocaleString(lang)));
  assert.equal(timers.at(-1).delay, 60000);
  responses.push(async () => ({as_of:now+60, items:[{...account,sync_progress:{...progress,can_resume:true}}]}));
  await timers.at(-1).fn();
  assert.ok(!button('Resume from page 2').disabled);
  assert.equal(timers.at(-1).delay, 840000);
  responses.push(async () => ({as_of:now+900, busy:true, items:[{...account,
    sync_progress:{...progress,state:'checking',page:1}}]}));
  await timers.at(-1).fn();
  assert.match(root.textContent, /Rechecking page 1/);
  tariff(0, '27');
  const updated = {...account,count:3,last_sync:now+901,next_sync:now+1801};
  responses.push(async () => ({as_of:now+901,items:[updated]}), async () => updated);
  await timers.at(-1).fn();
  assert.match(root.textContent, /Managed entries 3/);
  assert.equal(byType('number')[0].value, '27');
  assert.doesNotMatch(root.textContent, /Scheduled to resume|Rechecking page/);
  assert.deepEqual(calls.map(c => c[0].split('provider-')[1]), ['status','status','calendar','calendar','calendar','status']);
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
