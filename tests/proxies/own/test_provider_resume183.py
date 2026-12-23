"""Manual resume controls with a temporary encrypted vault and synthetic Webshare pages."""
from pathlib import Path
import shutil
import tempfile
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from tests.proxies.own import test_provider_restart171 as encrypted, test_provider_sync as memory
from tests.support.offline_guard import offline_network
from tests.web.test_provider_comparison_ui import HARNESS, SCRIPT
from tests.proxies.providers.test_provider_sync_recovery import page, row
from tests.support.web_support import ServerFixture, node_ok, panel_script


class ResumeFileTests(unittest.TestCase):
    def setUp(self):
        self.file = encrypted.FileResumeTests()
        self.addCleanup(lambda: self.assertTrue(self.file.doCleanups()))
        self.file.setUp()

    def test_expired_pause_does_not_authorize_a_different_checkpoint_or_a_replay(self):
        f = self.file
        f.expect_failure(encrypted.first(), httpx.Response(503, headers={'Retry-After':'60'}), code='provider_rate')
        prior = f.call('status')['sync_progress']
        f.restart()
        current = f.call('status')['sync_progress']
        self.assertFalse(current['can_resume'])
        self.assertTrue(current['can_discard'])
        fields = dict(progress_id=current['progress_id'], confirm=True)
        f.desk.sync.busy = True
        try:
            self.assertFalse(f.call('status')['sync_progress']['can_discard'])
            with self.assertRaisesRegex(personal.PersonalError, '^busy$'):
                f.call('reset-pages', **fields)
        finally:
            f.desk.sync.busy = False
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as wait:
            f.call('refresh', **fields)
        self.assertEqual(wait.exception.retry_at, f.now + 60)
        f.now += 60
        self.assertEqual(f.call('status')['sync_progress'], dict(current, can_resume=True))
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            f.call('refresh', progress_id=prior['progress_id'], confirm=True)
        self.assertEqual(len(f.requests), 2)
        f.responses.append(httpx.Response(503))
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            f.call('refresh', **fields)
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            f.call('refresh', **fields)
        fields['progress_id'] = f.call('status')['sync_progress']['progress_id']
        f.responses.extend([page(row(3), count=2), encrypted.unchanged()])
        plan = f.call('refresh', **fields)
        self.assertTrue(plan['review'])
        self.assertEqual(f.requests, [(1, None), (2, None), (2, None), (2, None), (1, encrypted.ETAG)])
        self.assertEqual(f.desk.handle('list', {})['items'], f.original)
        f.call('discard', ticket=plan['ticket'])
        f.restart()
        # Even a complete replacement on one page needs review after a rejected removal.
        f.responses.append(page(row(1), row(3)))
        plan = f.call('refresh')
        self.assertTrue(plan['review'])
        self.assertEqual(f.desk.handle('list', {})['items'], f.original)
        self.assertEqual(f.call('apply', ticket=plan['ticket'], confirm=True)['removed'], 1)

    def test_forget_only_discards_the_interruption_and_never_opens_a_retry_window(self):
        f = self.file
        f.expect_failure(encrypted.first(), httpx.Response(429), code='provider_rate')
        status = f.call('status')
        fields = dict(progress_id=status['sync_progress']['progress_id'], confirm=True)
        f.call('reset-pages', **fields)
        f.restart()
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            f.call('refresh', **fields)
        f.expect_failure(code='provider_rate')
        after = f.call('status')
        self.assertNotIn('sync_progress', after)
        self.assertEqual({**after, 'sync_progress':status['sync_progress']}, status)
        self.assertEqual(len(f.requests), 2)


class ResumeRouteTests(unittest.TestCase):
    def test_system_store_rejects_malformed_and_changed_bindings_before_contact(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        f = memory.ProviderTests()
        self.addCleanup(lambda: self.assertTrue(f.doCleanups()))
        f.setUp()
        f.connect(memory.row(1), memory.row(2))
        f.pages.extend([memory.page(memory.row(1), count=2, more='next'), httpx.Response(503)])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            f.call('refresh')
        current = f.call('status')['sync_progress']
        fields = dict(source='webshare', progress_id=current['progress_id'], confirm=True)
        for changes in (dict(confirm=1), dict(progress_id=None), dict(source='proxycheap'), dict(page=2)):
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                f.call('refresh', **dict(fields, **changes))
        f.desk._db['system'].execute('UPDATE personal SET revision=revision+1')
        with self.assertRaisesRegex(personal.PersonalError, '^provider_conflict$'):
            f.call('refresh', **fields)
        self.assertEqual(len(f.requests), 3)
        self.assertNotIn('sync_progress', f.call('status'))

    def test_session_resume_via_desktop_requires_approval_to_remove_an_id(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        server = ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(server.close)
        f = memory.ProviderTests()
        f.desk = server.app.personal
        f.desk._factory = lambda: None
        f.requests, f.pages = [], [memory.page(memory.row(1), memory.row(2))]
        f.desk.sync.transport = httpx.MockTransport(f.response)

        def post(operation, code=None, **fields):
            response = server.client.post('/api/personal/provider-' + operation,
                                          json=dict(source='webshare', storage='session', **fields))
            self.assertEqual(response.status_code, 409 if code == 'preview_expired' else 400 if code else 200)
            f.redacted(response.text)
            self.assertEqual(response.json().get('code'), code)
            return response.json()

        post('connect', ticket=post('preview', key=memory.TOKEN)['ticket'], confirm=True)
        before = f.listing()
        first = memory.page(memory.row(1), count=2, more='next')
        f.pages.extend([first, httpx.Response(503)])
        post('refresh', 'provider_unavailable')
        progress = post('status')['sync_progress']
        self.assertTrue(progress['can_resume'])
        fields = dict(progress_id=progress['progress_id'], confirm=True)
        f.pages.extend([memory.page(memory.row(3), count=2), first])
        plan = post('refresh', **fields)
        self.assertTrue(plan['review'])
        post('refresh', 'preview_expired', **fields)
        self.assertEqual(f.listing(), before)
        self.assertEqual([r[3]['page'] for r in f.requests], ['1', '1', '2', '2', '1'])
        self.assertEqual(post('apply', ticket=plan['ticket'], confirm=True)['removed'], 1)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ResumePanelTests(unittest.TestCase):
    def test_only_a_click_resumes_the_checked_page_after_a_local_deadline_probe(self):
        node_ok(HARNESS + r"""
document.getElementById = id => id === 'personal-providers' ? root : null;
root.before = () => {};
const timers = [];
const setTimeout = (fn, delay) => timers.push({fn, delay});
const flush = () => new Promise(resolve => setImmediate(resolve));
""" + panel_script(SCRIPT.with_name('providers.js')) + r"""
(async () => {
  const account = {connected:true, source:'webshare', storage:'session', count:2, last_sync:1700000000};
  const progress = {page:3, pages:2, records:8, expected:10, progress_id:'1'.repeat(32), state:'paused'};
  Date.now = () => 1800000000000;
  const until = Date.now() / 1000 + 60;
  const paused = {...account, error:'provider_rate', rate_limited_until:until,
    sync_progress:{...progress, can_resume:false}};
  responses.push(async () => paused);
  byTag('button').find(b => b.textContent.startsWith('Providers · Webshare')).click();
  await flush();
  const resume = button('Resume from page 3');
  assert.match(root.textContent, /Pages recorded 2 · entries 8 of 10/);
  assert.match(root.textContent, /Earliest retry/);
  assert.ok(resume.disabled);
  resume.click();
  const probe = timers.at(-1);
  assert.equal(probe.delay, 60000);
  responses.push(async () => ({as_of:until, items:[{...account,
    sync_progress:{...progress, can_resume:true, progress_id:'2'.repeat(32)}}]}));
  await probe.fn();
  assert.ok(!resume.disabled);
  assert.doesNotMatch(root.textContent, /Earliest retry/);
  assert.deepEqual(calls.map(c => c[0].split('provider-')[1]), ['status','calendar']);
  responses.push(async () => ({...account, cancelled:true}));
  resume.click();
  await flush();
  assert.deepEqual(calls.at(-1).slice(0,2), ['/api/personal/provider-refresh',
    {source:'webshare', storage:'session', progress_id:'2'.repeat(32), confirm:true}]);
  assert.ok(button('Refresh Webshare'));

  accepted = true;
  responses.push(async () => { throw {code:'provider_rate', retryAt:until}; },
    async () => ({as_of:until-60, items:[paused]}));
  button('Refresh Webshare').click();
  await flush();
  assert.ok(button('Resume from page 3').disabled);
  responses.push(async () => ({reset:true}), async () => ({as_of:until-50, items:[{...paused, sync_progress:null}]}));
  await button('Discard page progress').click();
  await flush();
  assert.ok(button('Refresh Webshare').disabled);
  assert.match(root.textContent, /Earliest retry/);
  responses.push(async () => ({as_of:until, items:[account]}));
  await timers.at(-1).fn();
  assert.ok(!button('Refresh Webshare').disabled);
  assert.equal(calls.filter(c => c[0].endsWith('provider-refresh')).length, 2);
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
