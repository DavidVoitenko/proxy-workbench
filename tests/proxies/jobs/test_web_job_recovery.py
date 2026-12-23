"""Reopen the local desktop, inspect saved jobs and resume one deliberately."""
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support import web_support as ws
from tests.proxies.jobs.test_jobs_support import FakeClock


class RecoverySurfaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.server = ws.ServerFixture(self.data)
        self.addCleanup(lambda: self.server.close())
        self.client = self.server.client
        self.clock = FakeClock()

    def queue(self):
        wb = proxytool.Workbench(self.data)
        self.addCleanup(wb.close)
        return jobs.JobStore(wb.conn, clock=self.clock)

    def submit(self, store, count=2):
        self.clock.advance(1)
        return store.submit('check', jobs.Scope('public-base', 'saved-profile', 1),
                            [jobs.QueueItem(f'ep-{i}') for i in range(count)])

    def test_idle_summary_is_read_only_even_before_first_job(self):
        for params in ({'summary': 'paused'}, {'state': 'paused'}):
            reply = self.client.get('/api/jobs', params=params)
            self.assertEqual(reply.status_code, 200, reply.text)
            self.assertEqual(reply.json()['paused'], 0)
        self.assertFalse((self.data / 'proxies.sqlite3').exists())
        self.assertEqual(self.client.get('/api/jobs?summary=paused',
                                        headers={'X-Workbench-Token': ''}).status_code, 403)

    def test_restart_preview_is_private_and_resume_keeps_finished_items(self):
        store = self.queue()
        job = self.submit(store)
        store.start(job.id)
        store.claim(job.id, item_id='ep-0')
        store.record_observation(job.id, 'ep-0', 'obs-1')
        store.finish_item(job.id, 'ep-0', 'done', observation_id='obs-1')
        store.claim(job.id, item_id='ep-1')
        with exclusive_lock(self.data / 'workbench.lock'):
            busy = self.client.post('/api/jobs/action', json={'action': 'recover'})
            self.assertEqual(busy.status_code, 400, busy.text)
            self.assertEqual(store.job(job.id).state, 'running')
        found = self.client.post('/api/jobs/action', json={'action': 'recover'})
        self.assertEqual(found.status_code, 200, found.text)
        self.assertEqual(found.json()['recovery'], {'jobs': [job.id], 'observations_kept': 1, 'requeued_items': 1})
        marker = store.last_seq(job.id)
        self.server.close()
        self.server = ws.ServerFixture(self.data)
        reopened = self.server
        preview = reopened.client.get('/api/jobs?summary=paused')
        self.assertEqual(preview.json(), {'paused': 1, 'running': False})
        view = reopened.client.get('/api/jobs?state=paused').json()
        row = view['jobs'][0]
        self.assertEqual(row['id'], job.id)
        self.assertEqual(row['progress']['state_detail'], 'crashed')
        self.assertEqual(row['progress']['finished'], 1)
        self.assertEqual(row['progress']['unfinished'], 1)
        self.assertEqual(store.job(job.id).state, 'paused')
        self.assertEqual(store.last_seq(job.id), marker)
        result = reopened.client.post('/api/jobs/action',
                                      json={'id': job.id, 'action': 'resume', 'expected_seq': marker})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['state'], 'queued')
        self.assertEqual(store.item(job.id, 'ep-0').observation_id, 'obs-1')
        self.assertEqual(store.item(job.id, 'ep-1').state, 'pending')
        self.assertEqual(reopened.client.get('/api/jobs?summary=paused').json()['paused'], 0)

    def test_stale_resume_after_second_pause_is_rejected(self):
        store = self.queue()
        job = self.submit(store)
        store.pause(job.id)
        seq = store.last_seq(job.id)
        store.resume(job.id)
        store.pause(job.id)
        for stale in (seq, True, 'invalid'):
            response = self.client.post('/api/jobs/action',
                                        json={'id': job.id, 'action': 'resume', 'expected_seq': stale})
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(store.job(job.id).state, 'paused')

    def test_recent_first_paused_filter_paging_and_frozen_store_order(self):
        store = self.queue()
        paused = []
        for _ in range(52):
            job = self.submit(store)
            store.pause(job.id)
            paused.append(job.id)
        last = self.submit(store)
        store.cancel(last.id)
        view = self.client.get('/api/jobs').json()
        self.assertEqual(view['total'], 53)
        self.assertEqual(view['paused'], 52)
        self.assertEqual(view['jobs'][0]['id'], last.id)
        self.assertEqual(store.jobs(limit=1)[0].id, paused[0])
        first = self.client.get('/api/jobs?state=paused').json()
        more = self.client.get('/api/jobs?state=paused&offset=50').json()
        self.assertEqual([x['id'] for x in first['jobs'] + more['jobs']], paused[::-1])
        self.assertEqual(self.client.get('/api/jobs?state=paused&offset=100').json()['offset'], 50)
        self.assertEqual(self.client.get('/api/jobs?offset=-1').status_code, 400)
        self.assertEqual(self.client.get('/api/jobs?state=unexpected').status_code, 400)
        retried = self.client.post('/api/jobs/action', json={'id': last.id, 'action': 'retry'}).json()
        self.assertNotEqual(retried['id'], last.id)
        self.assertEqual(retried['id'], retried['job']['id'])

    def test_detail_returns_only_the_first_two_hundred_items(self):
        store = self.queue()
        job = self.submit(store, count=207)
        store.pause(job.id)
        body = self.client.get('/api/jobs', params={'id': job.id}).json()
        self.assertEqual(body['detail']['total'], 207)
        self.assertEqual(len(body['items']), 200)
        self.assertEqual(len(store.items(job.id)), 207)
        self.assertEqual(len(store.items(job.id, state='pending', limit=3)), 3)


class RecoveryWorkflowTests(unittest.TestCase):
    def run_js(self, body):
        script = ws.js_slice('const JOB_ACTIONS =', 'async function loadGatewayOptions()')
        ws.node_ok(r"""
const assert = require('node:assert/strict');
const nodes = {};
const $ = id => nodes[id] ??= {hidden: true, checked: false, textContent: '', innerHTML: '',
  addEventListener() {}, focus() {}, scrollIntoView() {}, replaceChildren() { this.innerHTML = ''; },
  querySelectorAll: () => []};
const document = {hidden: false, addEventListener() {}};
const fmt = String, t = (id,args={}) => id + JSON.stringify(args), humanWhen = String;
const esc = v => String(v).replaceAll('<','&lt;').replaceAll('>','&gt;');
const calls = [];
const paused = {id:'a',kind:'check',state:'paused',collection_id:'<test>',profile_id:'profile',
  profile_revision:2,progress:{state_detail:'crashed',finished:3,unfinished:2,total:5,last_seq:42}};
const view = {jobs:[paused],paused:1,total:51,page_size:50,offset:0};
let allow = false, prompt, lastTab, lastFetch;
const confirm = message => {prompt=message; return allow;};
const toast = () => {};
let api = async (url,body) => {
 calls.push([url,body]);
 if (url.endsWith('summary=paused')) return {paused:1,running:false};
 if (body) return {state:'queued',id:'a'};
 return view;
};
const showTab = name => {lastTab=name;lastFetch=loadJobs();};
const duration = String, lang = 'ru';
""" + script + """
(async () => {
""" + body + """
})().catch(err => {console.error(err); process.exitCode = 1;});
""")

    def test_notice_navigation_and_confirmation(self):
        self.run_js("""
setupJobsListeners();
await Promise.resolve();
assert.equal($('jobs-review-paused').hidden, false);
$('jobs-review-paused').onclick();
await lastFetch;
assert.equal(lastTab,'pools');
assert.equal(calls[1][0],'/api/jobs?timeline=recent&state=paused');
assert.equal($('jobs-paused-only').checked,true);
assert.match($('jobs-list').innerHTML,/jobs.crashed/);
assert.match($('jobs-list').innerHTML,/&lt;test&gt;/);
assert.equal($('jobs-next').disabled,false);
assert.equal($('jobs-previous').disabled,true);
assert.doesNotMatch(jobActionButtons(paused),/data-job-action="resume"[^>]+disabled/);
for (const state of ['partial','failed','timed_out','cancelled','running']) {
  assert.match(jobActionButtons({...paused,state}),/data-job-action="resume"[^>]+disabled/);
}
await runJobAction('a','resume',$('resume'));
assert.match(prompt,/jobs.resumeProgress/);
assert.match(prompt,/finished/);
assert.ok(calls.every(([,body]) => body === undefined));
allow = true;
await runJobAction('a','resume',$('resume'));
assert.deepEqual(calls.filter(([,body]) => body), [
  ['/api/jobs/action',{id:'a',action:'resume',expected_seq:42}]
]);
assert.equal(jobsState.onlyPaused,false);
assert.equal(jobsState.selected,'a');
""")

    def test_stale_pages_are_discarded(self):
        self.run_js("""
let pending = [];
api = (url,body) => {calls.push([url,body]);return new Promise(resolve=>pending.push(resolve));};
const page = {jobs:[],total:0,page_size:50,offset:0,paused:0};
const p1=loadJobs();
changeJobPage(true);
const p2=loadJobs();
pending[1](page);
await p2;
pending[0](view);
await p1;
assert.equal(jobsState.view,page);
assert.equal($('jobs-review-paused').hidden,true);
assert.equal(calls.length,2);
assert.equal(calls[1][0],'/api/jobs?timeline=recent&state=paused');
assert.equal($('jobs-paused-only').checked,true);
assert.equal(jobsState.summaryRequest,1);
assert.ok(calls.every(([,body])=>!body));
""")

    def test_event_history_pages_filter_stale_response_and_error_recovery(self):
        self.run_js("""
setupJobsListeners();
await Promise.resolve();
const event = seq => ({seq, type:'job.progress', code:'OK', at:1700000000});
const latest = {filter:'all', events:[event(91), event(90)], newer:false, older:true};
const recent = {...view, selected:'a', detail:paused.progress, timeline:latest};
const requests = [];
api = (url,body) => {
  assert.equal(body, undefined);
  return new Promise((resolve,reject) => requests.push({url,resolve,reject}));
};
const opening = selectJob('a');
assert.match(requests[0].url, /timeline=recent&id=a/);
requests[0].resolve(recent);
await opening;
assert.match($('jobs-events').innerHTML, /#91/);
assert.equal($('job-events-newer').disabled, true);
const older = $('job-events-older').onclick();
assert.match(requests[1].url, /before=90/);
const filter = $('job-events-filter');
filter.value = 'issues';
const changing = filter.onchange();
assert.match(requests[2].url, /event_filter=issues/);
requests[2].resolve({filter:'issues',events:[{...event(36),code:'E_STATE_JOB_INTERRUPTED'}],newer:false,older:true});
await changing;
requests[1].resolve({filter:'all',events:[event(89)],newer:true,older:false});
await older;
assert.match($('jobs-events').innerHTML, /#36/);
assert.match($('jobs-events').innerHTML, /jobs.crashed/);
assert.doesNotMatch($('jobs-events').innerHTML, /#89/);
const first = $('job-events-first').onclick();
assert.match(requests[3].url, /event_filter=issues&after=0/);
requests[3].resolve({filter:'issues',events:[event(4)],newer:true,older:false});
await first;
assert.equal($('job-events-older').disabled, true);
const next = $('job-events-newer').onclick();
assert.match(requests[4].url, /after=4/);
requests[4].reject(new Error('PRIVATE'));
await next;
assert.match($('jobs-events').innerHTML, /#4/);
assert.equal($('job-events-newer').disabled, false);
assert.match($('job-events-range').textContent, /jobs.readFailed/);
const late = $('job-events-newer').onclick();
changeJobPage(false);
requests[5].resolve({filter:'issues',events:[event(28)],newer:false,older:true});
await late;
assert.equal($('job-events-controls').hidden,true);
assert.equal($('jobs-events').innerHTML,'');
""")
