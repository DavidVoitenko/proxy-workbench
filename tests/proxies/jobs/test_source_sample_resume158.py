"""Reopen local samples after a pause. Only synthetic measurements are allowed."""
from contextlib import closing
import json
import shutil
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.sources import proposal_sample
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.sources import test_source_assessment as fixture, test_source_sample139 as samples
from tests.support import web_support as ws


class SampleResume(samples.Command):
    setUp = samples.SampleWorker.setUp
    client = samples.SampleWorker.client

    def interrupt(self):
        async def first_member(conn, config, **kwargs):
            await proxytool.scan(conn, config, **dict(kwargs, max_requests=1, workers=1))
            kwargs['job_store'].pause(kwargs['job_id'])

        stopped, = jobrunner.JobRunner(self.data, scan=first_member).run_pending()
        self.assertEqual(stopped['state'], 'paused', stopped)
        self.assertEqual(len(self.calls), 1)
        with closing(db.connect(self.data)) as conn:
            store = jobs.JobStore(conn)
            job, = store.jobs()
            self.assertEqual(store.unfinished(job.id), 1)
            return job.id

    def test_cli_resume_preserves_job_and_rejects_changed_input(self):
        self.invoke('--queue-check', '--confirm')
        key = self.interrupt()
        # A second worker crashes with one item claimed. Normal heartbeat
        # recovery must preserve the first worker's completed observation.
        with closing(db.connect(self.data)) as conn:
            store = jobs.JobStore(conn)
            store.resume(key)
            store.start(key)
            self.assertIsNotNone(store.claim(key))
            recovered = store.recover(now=time.time() + jobs.DEFAULT_HEARTBEAT_TIMEOUT_S + 1)
            self.assertEqual((recovered.jobs, recovered.observations_kept), ((key,), 1))
        self.invoke('--resume', key, failed=True)
        for option in (('--seed', '18'), ('--size', '49'), ('--queue-check',)):
            self.invoke('--resume', key, '--confirm', *option, failed=True)
        # Even a new non-member must invalidate the list identity.
        self.source.write_text('\n'.join((fixture.A, fixture.B, fixture.F)))
        self.invoke('--resume', key, '--confirm', failed=True)
        self.source.write_text('\n'.join((fixture.C, fixture.B, fixture.A)))
        receipt = json.loads(self.invoke('--resume', key, '--confirm', '--json'))
        self.assertEqual(receipt['queued_members'], 1)
        self.assertNotIn(key, json.dumps(receipt))
        self.invoke('--resume', key, '--confirm', failed=True)
        result, = jobrunner.JobRunner(self.data).run_pending()
        self.assertEqual((result['job_id'], result['state']), (key, 'succeeded'))
        self.assertCountEqual(self.calls, [fixture.A, fixture.B])
        self.assertEqual(json.loads(self.invoke('--json'))['passed'], 2)

    def form(self):
        server = ws.ServerFixture(self.data)
        self.addCleanup(server.close)
        self.enterContext(patch.object(server.app, '_job_runner', Mock()))
        self.enterContext(patch.object(jobrunner, 'notify_queued'))

        def reopen(addresses=(fixture.C, fixture.A, fixture.B)):
            server.app.proposal_samples = proposal_sample.Proposals()
            offer = server.app.proposal_samples.offer(server.app, 'line', addresses)

            def action(operation, status=200, **fields):
                payload = dict(action=operation, ticket=offer['ticket'], **fields)
                reply = server.client.post('/api/proposal-sample', json=payload)
                self.assertEqual(reply.status_code, status, reply.text)
                for marker in (fixture.HOST, 'fixture', 'selected', 'job-', offer['ticket']):
                    self.assertNotIn(marker, reply.text)
                return reply.json()
            return action, action('review', collection='selected', profile='fixture', revision=1)
        return reopen

    def test_form_resume_after_restart_and_reuse_only_commit_from_same_job(self):
        reopen = self.form()
        action, plan = reopen()
        action('start', approval=plan['approval'], confirm=True)
        key = self.interrupt()
        action, plan = reopen()
        self.assertEqual(plan['saved']['done'], 1)
        fields = dict(approval=plan['approval'], pause_seq=plan['saved']['pause_seq'])
        action('resume', 409, **fields, confirm=False)
        action('start', 409, approval=plan['approval'], confirm=True)
        action('resume', 409, **dict(fields, pause_seq=0), confirm=True)
        self.assertEqual(action('resume', **fields, confirm=True)['state'], 'queued')
        action('resume', 409, **fields, confirm=True)
        result, = jobrunner.JobRunner(self.data).run_pending()
        self.assertEqual((result['job_id'], result['state']), (key, 'succeeded'))
        self.assertEqual(action('progress')['sample']['passed'], 2)
        self.assertNotIn('saved', reopen([fixture.A, fixture.B, fixture.D])[1])
        action, plan = reopen()
        self.assertEqual(plan['saved']['state'], 'succeeded')
        counts = action('restore', approval=plan['approval'])['sample']
        self.assertEqual((counts['passed'], counts['no_result']), (2, 1))
        with patch.object(proposal_sample.time, 'time', return_value=time.time() + 365 * 86400):
            counts = action('progress')['sample']
            self.assertEqual((counts['expired'], counts['passed']), (2, 0))
        with closing(db.connect(self.data)) as conn:
            self.assertEqual(len(jobs.JobStore(conn).jobs()), 1)
            conn.execute("UPDATE membership SET added_at=added_at+1 WHERE collection_id='selected'")
        action('progress', 409)
        self.assertNotIn('saved', reopen()[1])
        self.assertCountEqual(self.calls, [fixture.A, fixture.B])
        self.collect.assert_not_called()

    def test_form_cannot_continue_changed_profile_even_at_same_revision(self):
        self.invoke('--queue-check', '--confirm')
        key = self.interrupt()
        reopen = self.form()
        action, plan = reopen()
        with closing(db.connect(self.data)) as conn:
            raw, = conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()
            conn.execute("UPDATE profiles SET config=? WHERE id='fixture'", (json.dumps(dict(json.loads(raw), timeout=3)),))
        action('resume', 409, approval=plan['approval'], pause_seq=plan['saved']['pause_seq'], confirm=True)
        self.assertNotIn('saved', reopen()[1])
        self.invoke('--resume', key, '--confirm', failed=True)
        self.assertEqual(len(self.calls), 1)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class SampleEditor(unittest.TestCase):
    def test_confirm_resume_or_apply_saved_counts_without_another_start(self):
        from tests.reports.test_issue_report import HARNESS
        script = ws.panel_script(ws.APP_JS.parent / 'issue-report.js')
        ws.node_ok(HARNESS + r"""
const SOURCE_FORMATS = ['line'], original = document.getElementById;
const url = element('input'), format = element('select');
const extra = {'source-proposal':element('section'), 'catalog-add-url':url, 'catalog-add-kind':format,
  'catalog-add-private':element('input')};
document.getElementById = id => extra[id] || original(id);
const create = document.createElement;
document.createElement = tag => Object.assign(create(tag), {
  replaceChildren() {}, append(first) {if (tag==='select') this.value=first.value;}
});
function Option(name, value) {this.value=value;}
""" + script + r"""
(async () => {
  const button = label => elements.findLast(item => item.tag==='button' && item.textContent===label);
  url.value='https://lists.invalid/synthetic';
  format.value='line';
  async function review(saved) {
    pending.push(async()=>({duplicate_id:null,preview:{kind:'line',outcome:'available',unique:3},
      review:{ticket:'PRIVATE-ticket',collections:[{id:'one',name:'One'}],profiles:[{id:'two',revision:1}]}}));
    await click('Preview and draft a suggestion');
    pending.push(async()=>({approval:'PRIVATE-approval',count:3,eligible:2,saved}));
    await button('Review sample').onclick();
  }
  const done = {state:'succeeded',done:2,total:2};
  const result = {...done,sample:{schema_version:1,mode:'saved_sample',source_format:'line',
    method:'sha256-bottom-k-v1',requested:50,sampled:3,unique:3,known:2,new:1,passed:2,failed:0,
    expired:0,no_result:1,inconclusive:0,unchecked:1,unknown:1}};
  await review({state:'paused',done:1,total:2,pause_seq:8});
  const resume = button('Continue saved check');
  assert.equal(resume.hidden,false);
  assert.equal(button('Check up to 50 saved members').hidden,true);
  window.confirm = text => {assert.match(text,/up to 1 existing/); return false;};
  await resume.onclick();
  assert.equal(requests.length,2);
  window.confirm = () => true;
  pending.push(async()=>result);
  await resume.onclick();
  assert.deepEqual(requests.at(-1)[1],{action:'resume',ticket:'PRIVATE-ticket',
    approval:'PRIVATE-approval',pause_seq:8,confirm:true});
  assert.match(node('textarea').value,/Local sample · 3 of 3 · Passed 2/);
  node('dialog').close();
  await review(done);
  window.confirm = () => assert.fail('restore must not start a check');
  pending.push(async()=>result);
  await button('Apply to form').onclick();
  assert.deepEqual(requests.at(-1)[1],{action:'restore',ticket:'PRIVATE-ticket',approval:'PRIVATE-approval'});
  assert.match(node('textarea').value,/Local sample · 3 of 3 · Passed 2/);
  assert.doesNotMatch(node('textarea').value,/PRIVATE|lists.invalid/);
  assert.deepEqual(opened,[]);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
