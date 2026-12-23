"""Public-list suggestions without real fetches, settings writes or proxy checks."""
from contextlib import closing
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base.storage import db
from proxy_workbench.reports import issue_report
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


PATH = '/api/source-proposal'
LIST = 'https://lists.invalid/synthetic-path-marker'
REQUEST = dict(url=LIST, kind='http', action='preview')
PRIVATE = 'private-fixture-marker'


class SourceProposalTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.app = Mock()
        self.app.proposal_samples = None
        self.app.source_document.return_value = {'sources': [
            dict(id='test-123', endpoints=[dict(url='https://known.invalid/list'),
                                          dict(url='https://fallback.invalid/list')],
                 legacy_specs=['socks5 https://legacy.invalid/list'])]}

    def test_lookup_and_catalog_duplicates_do_not_fetch_or_activate_anything(self):
        self.assertEqual(issue_report.source_proposal(self.app, dict(REQUEST, action='lookup')),
                         dict(duplicate_id=None, preview=None))
        for url in ('https://KNOWN.invalid.:443/list', 'https://fallback.invalid/list', 'https://legacy.invalid/list'):
            reply = issue_report.source_proposal(self.app, dict(REQUEST, url=url))
            self.assertEqual(reply, dict(duplicate_id='test-123', preview=None))
        self.app.preview_source.assert_not_called()
        self.app.settings.assert_not_called()
        self.app.save.assert_not_called()

    def test_reject_invalid_addresses_before_catalog_or_fetch(self):
        for url in ('http://user:pass@lists.invalid', 'https://lists.invalid/list?auth=' + PRIVATE,
                    'https://lists.invalid/list#fragment', 'https://lists.invalid/list?',
                    'https://localhost./list', 'http://router.lan', 'http://local.home.arpa',
                    'http://[::1]:8000', 'http://[::ffff:127.0.0.1]', 'http://[fe80::1%25en0]',
                    'http://10.1.1.1', 'https://0x7f000001', 'https://127.1', 'http://0177.0.0.1',
                    'http://169.254.169.254/', 'https://host', 'file:///local', 'https://bad\\name.invalid',
                    'https://a.invalid/a\nb', {}, None):
            with self.assertRaises(ValueError):
                issue_report.source_proposal(self.app, dict(REQUEST, url=url))
        for payload in (dict(REQUEST, kind=PRIVATE), dict(REQUEST, action='add'), dict(REQUEST, allow_private=True),
                        dict(REQUEST, name=PRIVATE), {}, []):
            with self.assertRaises(ValueError):
                issue_report.source_proposal(self.app, payload)
        self.app.source_document.assert_not_called()
        self.app.preview_source.assert_not_called()

    def test_projection_is_a_closed_set_of_codes_and_bounded_numbers(self):
        self.app.preview_source.return_value = dict(outcome=PRIVATE, format=PRIVATE, sample=[LIST],
            reject_reasons={PRIVATE: 1}, recognized=21, accepted=True, rejected=10**30, unique=-1,
            duplicate=PRIVATE, error=PRIVATE, source_id=PRIVATE, proxies_checked=50, truncated='yes')
        reply = issue_report.source_proposal(self.app, REQUEST)
        self.app.preview_source.assert_called_once_with(dict(url=LIST, kind='http', allow_private=False))
        self.assertEqual(reply, dict(duplicate_id=None, preview=dict(kind='http', outcome='unavailable',
                         recognized=21, truncated=False, proxies_checked=0)))
        self.app.preview_source.return_value = dict(error='SOURCE_PRIVATE_DESTINATION', outcome='unavailable')
        with self.assertRaises(ValueError):
            issue_report.source_proposal(self.app, REQUEST)
        self.app.preview_source.return_value = dict(outcome='empty', accepted=0)
        self.assertEqual(issue_report.source_proposal(self.app, REQUEST)['preview']['outcome'], 'empty')
        self.app.proposal_samples = Mock()
        self.app.preview_source.return_value = dict(outcome='available', review=dict(ticket=PRIVATE, sample=[LIST]))
        self.assertNotIn('review', issue_report.source_proposal(self.app, REQUEST))
        self.app.preview_source.assert_called_with(dict(url=LIST, kind='http', allow_private=False), proposal=True)

    def test_strict_gui_route_calls_existing_limited_preview_only(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        server = ws.ServerFixture(home)
        self.addCleanup(server.close)
        client = server.client
        page = client.get('/').text
        self.assertIn('id="source-proposal"', page.split('id="catalog-add-form"', 1)[1].split('<!-- GeoIP Card', 1)[0])
        self.enterContext(patch.object(server.app, 'source_document', return_value={'sources': []}))
        save = self.enterContext(patch.object(server.app, 'save', side_effect=AssertionError('unexpected save')))
        run = self.enterContext(patch.object(proxytool, 'run_preview'))
        self.assertEqual(client.post(PATH, json=REQUEST, headers={'X-Workbench-Token': ''}).status_code, 403)
        self.assertEqual(client.post(PATH + '?q=ignored', json=REQUEST).status_code, 400)
        self.assertEqual(client.post(PATH, json=dict(REQUEST, allow_private=True)).status_code, 400)
        self.assertEqual(client.post(PATH, content=b'{"url":"x","url":"y"}').status_code, 400)
        self.assertEqual(client.post(PATH, json=dict(REQUEST, action='lookup')).status_code, 200)
        run.assert_not_called()
        run.return_value = dict(sources=[dict(outcome='partial', partial=True, recognized=10, accepted=8,
            rejected=1, duplicate=1, error='SOURCE_TRUNCATED', format=PRIVATE)], unique=8, sample=[PRIVATE])
        response = client.post(PATH, json=REQUEST)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), dict(duplicate_id=None, preview=dict(kind='http', outcome='partial',
            recognized=10, accepted=8, rejected=1, duplicate=1, unique=8, truncated=True, proxies_checked=0)))
        run.assert_called_once()
        self.assertIsNone(run.call_args.args[0])
        self.assertEqual(len(run.call_args.args[1]), 1)
        self.assertEqual(run.call_args.kwargs, dict(timeout=server.app.PREVIEW_TIMEOUT,
            max_source_candidates=proxytool.PREVIEW_CHECK_CANDIDATES,
            sample_limit=proxytool.PREVIEW_CHECK_CANDIDATES,
            allow_private_sources=False, allow_private_endpoints=False))
        run.side_effect = RuntimeError(PRIVATE)
        failed = client.post(PATH, json=REQUEST)
        self.assertEqual(failed.status_code, 503)
        self.assertNotIn(PRIVATE, failed.text)
        self.assertNotIn(LIST, failed.text)
        save.assert_not_called()

    def test_sample_needs_current_approval_and_only_returns_counts_from_one_job(self):
        from tests.proxies.sources import test_source_assessment as fixture, test_source_sample139 as samples
        worker = samples.SampleWorker()
        self.addCleanup(worker.doCleanups)
        worker.setUp()
        server = ws.ServerFixture(worker.data)
        self.addCleanup(server.close)
        self.enterContext(patch.object(server.app, '_job_runner', Mock()))
        self.enterContext(patch.object(server.app, 'source_document', return_value={'sources': []}))
        notify = self.enterContext(patch.object(jobrunner, 'notify_queued'))
        report = dict(sources=[dict(outcome='available', complete=True, accepted=3)], unique=3,
                      sample=[fixture.A, fixture.A, fixture.B, fixture.C])
        with patch.object(proxytool, 'run_preview', return_value=report):
            preview = server.client.post(PATH, json=REQUEST)
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertNotIn(fixture.HOST, preview.text)
        self.assertNotIn(LIST, preview.text)
        review = preview.json()['review']
        self.assertEqual(review['sampled'], 3)
        self.assertEqual(set(review), {'sampled', 'ticket', 'collections', 'profiles'})

        def action(operation, expected=200, **extra):
            payload = dict(action=operation, ticket=review['ticket'], **extra)
            response = server.client.post('/api/proposal-sample', json=payload)
            self.assertEqual(response.status_code, expected, response.text)
            for value in (fixture.HOST, 'selected', 'fixture', review['ticket'], LIST):
                self.assertNotIn(value, response.text)
            return response.json()

        scope = dict(collection='selected', profile='fixture', revision=1)
        action('review', 409, **dict(scope, collection=db.PUBLIC_COLLECTION_ID))
        plan = action('review', **scope)
        self.assertEqual((plan['count'], plan['eligible']), (3, 2))
        action('start', 409, approval=plan['approval'], confirm=1)
        action('start', 409, approval=PRIVATE, confirm=True)
        action('review', 409, **dict(scope, revision=2))
        action('start', 409, approval=plan['approval'], confirm=True)
        again = action('review', **scope)
        action('start', 409, approval=plan['approval'], confirm=True)
        notify.assert_not_called()
        for _ in range(2):
            self.assertEqual(action('start', approval=again['approval'], confirm=True),
                             dict(state='queued', done=0, total=2))
        notify.assert_called_once()
        with closing(db.connect(worker.data)) as conn:
            job, = jobs.JobStore(conn).jobs()
            self.assertEqual(dict(job.scope.budgets), dict(max_items=2, workers=2, rate=2,
                             max_requests=100, max_seconds=60, max_bytes=2 * 1024 * 1024))
            self.assertEqual(job.scope.filters['max_per_host'], 1)
        self.assertFalse(worker.calls)
        jobrunner.JobRunner(worker.data).run_pending()
        self.assertCountEqual(worker.calls, [fixture.A, fixture.B])
        result = action('progress')
        self.assertEqual(result['state'], 'succeeded')
        self.assertEqual([result['sample'][k] for k in ('sampled', 'known', 'passed', 'unchecked')], [3, 2, 2, 1])

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_manual_edit_copy_blank_navigation_and_late_reply(self):
        from tests.reports.test_issue_report import HARNESS
        script = ws.panel_script(ws.APP_JS.parent / 'issue-report.js')
        ws.node_ok(HARNESS + r"""
const SOURCE_FORMATS = ['http'];
const original = document.getElementById;
const url = element('input'), format = element('select'), local = element('input');
const extra = {'source-proposal':element('section'), 'catalog-add-url':url, 'catalog-add-kind':format,
  'catalog-add-private':local};
document.getElementById = id => extra[id] || original(id);
""" + script + r"""
(async () => {
  const marker = 'private-fixture-marker', feedback = elements.filter(el=>el.tag==='p').at(-1);
  url.value = 'https://lists.invalid/' + marker;
  format.value = 'http';
  url.events.input();
  assert.equal(requests.length, 0);
  pending.push(async()=>({duplicate_id:'test-123',preview:null}));
  pending.push(async()=>{throw new Error(marker);});
  await click('Check catalog');
  assert.match(feedback.textContent,/test-123/);
  assert.ok(!feedback.textContent.includes(marker));
  assert.ok(elements.some(el => el.textContent === 'View catalog entry'));
  assert.ok(!elements.some(el => el.textContent === 'Enable this source'));
  const draft = node('textarea'), dialog = node('dialog');
  assert.ok(!dialog.open);
  assert.deepEqual(requests[0],['/api/source-proposal',{url:url.value,kind:'http',action:'lookup'}]);
  const open = () => click('Preview and draft a suggestion');
  local.checked = true;
  await open();
  local.checked = false;
  assert.deepEqual(requests[1], ['/api/source-catalog/test-123', undefined]);
  assert.equal(requests.length, 2);
  let resolve;
  pending.push(()=>new Promise(done=>{resolve=done;}));
  const pendingRequest = open();
  url.events.input();
  const reply={duplicate_id:null,preview:{kind:'http',outcome:'partial',recognized:12,accepted:9,
      unique:marker,sample:[marker],error:marker,truncated:true}};
  resolve(reply);
  await pendingRequest;
  assert.ok(!dialog.open);
  pending.push(async()=>reply);
  await open();
  assert.ok(dialog.open);
  assert.equal(requests.at(-1)[1].action,'preview');
  assert.match(draft.value,/12/);
  assert.match(draft.value,/only part of the list/);
  assert.match(draft.value,/proxies were not tested/);
  assert.ok(!draft.value.includes(marker) && !draft.value.includes('https://'));
  assert.deepEqual([copied,opened],[[],[]]);
  draft.value += ' edited';
  draft.events.input();
  await click('Copy report');
  assert.deepEqual(copied,[draft.value]);
  assert.equal(opened.length,0);
  await click('Open blank GitHub issue ↗');
  assert.deepEqual(opened,[['https://github.com/DavidVoitenko/proxy-workbench/issues/new','_blank','noopener,noreferrer']]);
  dialog.close();
  assert.equal(draft.value,'');
  pending.push(async()=>{throw new Error(marker);});
  await open();
  assert.ok(!dialog.open && !feedback.textContent.includes(marker));
  pending.push(async()=>({summary:'diagnostic fixture'}));
  await click('Report a problem');
  assert.match(draft.value,/Steps to reproduce/);
  dialog.close();
  const duplicate = async () => ({duplicate_id:'test-123', preview:null});
  const entry = async () => ({id:'test-123', collectable:true, selected:false});
  const selected = [];
  globalThis.catalogSelect = async (...args) => selected.push(args);
  pending.push(duplicate, entry);
  await click('Check catalog');
  const enable = elements.find(el => el.textContent === 'Enable this source');
  window.confirm = () => false;
  await enable.onclick();
  assert.deepEqual(selected, []);
  window.confirm = () => true;
  pending.push(async () => ({duplicate_id:null, preview:null}));
  await enable.onclick();
  assert.deepEqual(selected, []);
  pending.push(duplicate, entry);
  await click('Check catalog');
  pending.push(duplicate, async () => ({id:'test-123', selected:true}));
  await elements.filter(el => el.textContent === 'Enable this source').at(-1).onclick();
  assert.deepEqual(selected, [['test-123', true]]);
  assert.equal(pending.length, 0);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
