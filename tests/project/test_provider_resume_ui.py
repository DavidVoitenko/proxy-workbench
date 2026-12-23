"""Exercise the actual Webshare panel against synthetic desktop replies."""
import shutil
import unittest

from tests.web.test_provider_comparison_ui import HARNESS, SCRIPT
from tests.support.web_support import node_ok, panel_script


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ProviderResumeUI(unittest.TestCase):
    def test_partial_refresh_late_stop_and_discard_during_a_provider_pause(self):
        node_ok(HARNESS + r"""
document.getElementById = id => id === 'personal-providers' ? root : null;
root.before = () => {};
const timers = [];
const setTimeout = fn => timers.push(fn);
const flush = () => new Promise(resolve => setImmediate(resolve));
const changed = [];
document.dispatchEvent = event => changed.push(event.type);
class CustomEvent { constructor(type) { this.type = type; } }
""" + panel_script(SCRIPT.with_name('providers.js')) + r"""
(async () => {
  accepted = true;
  const account = {connected:true, source:'webshare', storage:'session', count:2, last_sync:1700000000};
  const progress = {page:2, pages:1, records:1, expected:2, progress_id:'first', state:'downloading'};
  const paused = {...account, error:'provider_rate', rate_limited_until:1900000000,
    sync_progress:{...progress, state:'paused'}};
  responses.push(async () => account);
  byTag('button').find(b => b.textContent.startsWith('Providers · Webshare')).click();
  await flush();
  let failed, stopped;
  responses.push(() => new Promise((resolve, reject) => { failed = reject; }),
    async () => ({busy:true, items:[{...account, sync_progress:progress}]}),
    () => new Promise(resolve => { stopped = resolve; }),
    async () => ({items:[paused]}));
  button('Refresh Webshare').click();
  await timers.at(-1)();
  assert.match(root.textContent, /Downloading page 2/);
  const stopping = button('Stop this download').click();
  failed({code:'provider_rate', retryAt:paused.rate_limited_until});
  await flush();
  stopped({reset:true});
  await stopping;
  assert.match(root.textContent, /Request limit reached · Earliest retry/);
  assert.match(root.textContent, /Managed entries 2/);
  assert.match(root.textContent, /next refresh will start at page 2/);
  responses.push(async () => ({reset:true}), async () => ({items:[{...paused, sync_progress:null}]}));
  await button('Discard page progress').click();
  await flush();
  assert.match(root.textContent, /Request limit reached · Earliest retry/);
  assert.equal(button('Discard page progress'), undefined);
  responses.push(async () => ({...account, cancelled:true}));
  button('Refresh Webshare').click();
  await flush();
  assert.match(root.textContent, /Managed entries 2/);
  assert.match(root.textContent, /Progress discarded/);
  assert.deepEqual(changed, []);
  assert.deepEqual(calls.map(c => c[0].split('provider-')[1]),
    ['status','refresh','calendar','reset-pages','calendar','reset-pages','calendar','refresh']);
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
