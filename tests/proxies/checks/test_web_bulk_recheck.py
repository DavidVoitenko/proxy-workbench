"""A result-table refresh uses only the signed rows confirmed in the browser."""
import asyncio
from contextlib import closing
import json
import shutil
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as core
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support import web_support as ws, workbench_support as fixture


ROUTE = '/api/results/bulk'
PROXIES = tuple(f'http://11.0.0.{i}:8080' for i in range(1, 8))
A, B, C = PROXIES[:3]


class BulkRecheckTests(unittest.TestCase):
    def setUp(self):
        target = dict(ws.PROFILE_CONFIG['targets'][0], url='https://test.invalid/check')
        config = dict(ws.PROFILE_CONFIG, targets=[target], attempts=1, max_bytes=1024)
        self.profile = ws.profile_id(config)
        rows = [dict(ws.measurement(proxy), profile_id=self.profile, published=proxy != PROXIES[-1],
                     country='DE' if proxy in (A, C) else 'FR') for proxy in PROXIES]
        self.home = ws.build_data(rows, config=config, case=self)
        self.conn = self.enterContext(closing(core.open_db(self.home / db.DB_FILENAME)))
        fixture.add_candidates(self.conn, PROXIES)
        self.conn.commit()
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.client = self.server.client
        self.calls = []
        self.held = None
        self.active = self.peak = 0

        def client(proxy, config):
            async def answer(request):
                self.calls.append(proxy)
                self.active += 1
                self.peak = max(self.peak, self.active)
                try:
                    if proxy == self.held:
                        await asyncio.Event().wait()
                    await asyncio.sleep(.06)
                    return httpx.Response(200, content=b'Example')
                finally:
                    self.active -= 1
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        self.enterContext(patch.object(core, 'proxy_client', client))
        for name in ('detect_own_ips', 'export', 'collect'):
            guard = self.enterContext(patch.object(core, name, side_effect=AssertionError(name)))
            self.addCleanup(guard.assert_not_called)

    def body(self, scope='selected', desired=(A, C), **filters):
        query = dict(view='all', sort='quality', **filters)
        data = self.client.get('/api/results', params=dict(query, detail_tokens=1)).json()
        rows = [row for row in data['rows'] if scope != 'selected' or row['proxy'] in desired]
        return dict(op='recheck', scope=scope, query=query, scope_digest=data['scope_digest'],
                    proxies=[r['proxy'] for r in rows], detail_tokens=[r['detail_token'] for r in rows])

    def post(self, payload, expected=200):
        response = self.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, expected, response.text)
        self.assertNotIn('private-marker', response.text)
        return response.json()

    def records(self):
        return dict(self.conn.execute('SELECT proxy,payload FROM results'))

    def test_explicit_selection_spans_pages_without_touching_other_rows_or_publication(self):
        body = self.body()
        body['query'].update(offset=1, limit=1)
        before = self.records()
        pointer = self.home / 'exports' / 'current.json'
        old = pointer.read_bytes()
        reply = self.post(body)
        self.assertEqual((reply['count'], reply['checked'], reply['passed_count'], reply['stored']), (2, 2, 2, True))
        self.assertCountEqual(self.calls, (A, C))
        self.assertEqual(pointer.read_bytes(), old)
        after = self.records()
        self.assertEqual({key for key in after if after[key] != before[key]}, {A, C})
        for proxy in (A, C):
            self.assertEqual(json.loads(after[proxy])['history']['checks'], 3)
        items = self.conn.execute('SELECT endpoint_id,state FROM job_item WHERE job_id=?',
                                  (reply['job']['id'],)).fetchall()
        self.assertCountEqual([tuple(item) for item in items], [(db.endpoint_id(p), 'done') for p in (A, C)])
        self.post(body, 400)
        self.assertEqual(len(self.calls), 2)

    def test_stable_recheck_loads_only_confirmed_published_members(self):
        from tests.proxies.checks.test_web_stability_filter import observation
        records = self.records()
        with self.conn:
            for proxy in (A, C, PROXIES[-1]):
                row = json.loads(records[proxy])
                for i in range(5):
                    observation(self.conn, row, row['checked_at'] - i, 'ok')
        body = self.body('all_matching', stable_only='1')
        self.assertCountEqual(body['proxies'], (A, C))
        self.post(dict(body, proxies=[A,B]), 400)
        self.assertEqual(self.calls, [])
        answer = self.post(body)
        self.assertEqual(answer['checked'], 2)
        self.assertCountEqual(self.calls, (A, C))
        self.post(body, 400)
        self.assertEqual(len(self.calls), 2)

    def test_page_and_all_matching_reject_missing_or_extra_members_and_keep_bounds(self):
        for scope, filters in [('page', dict(offset=1, limit=2)), ('all_matching', dict(country='DE')),
                               ('all_matching', {})]:
            with self.subTest(scope=scope):
                self.calls.clear()
                body = self.body(scope, **filters)
                omitted = {key: values[1:] for key, values in body.items() if key in ('proxies','detail_tokens')}
                self.post({**body, **omitted}, 400)
                self.assertEqual(self.calls, [])
                result = self.post(body)
                self.assertTrue(result['stored'])
                self.assertCountEqual(self.calls, body['proxies'])
                self.assertNotIn(PROXIES[-1], self.calls)
                self.assertLessEqual(self.peak, 4)
                self.assertEqual(self.active, 0)

    def test_busy_or_invalid_group_never_submits_even_a_valid_prefix(self):
        body = self.body()
        with exclusive_lock(self.home / 'workbench.lock'):
            self.post(body, 400)
        with patch.object(self.server.app, 'running', return_value=True):
            self.post(body, 400)
        for changes in (dict(scope_digest='stale'), dict(detail_tokens=body['detail_tokens'][::-1]),
                        dict(proxies=[A, A], detail_tokens=[body['detail_tokens'][0]] * 2),
                        dict(proxies=[A] * 51, detail_tokens=[body['detail_tokens'][0]] * 51),
                        dict(proxies=[A, PROXIES[-1]]), dict(proxies=[A, 'http://user:private-marker@11.0.0.3:8080'])):
            self.post({**body, **changes}, 400)
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.timeout',3)")
        self.conn.commit()
        self.post(body, 400)
        body = self.body()
        (self.home / 'denylist.txt').write_text(C, encoding='utf-8')
        self.post(body, 400)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_timeout_reports_partial_work_preserves_old_measurement_and_never_automatically_retries(self):
        before = self.records()
        self.held = C
        with patch.object(gui, 'QUICK_TEST_DEADLINE_S', .5):
            result = self.post(self.body())
        self.assertEqual((result['checked'], result['count'], result['stored']), (1, 2, False))
        self.assertEqual(result['job']['state'], 'partial')
        self.assertEqual(self.records()[C], before[C])
        self.assertNotEqual(self.records()[A], before[A])
        self.assertEqual(self.active, 0)
        runner = jobrunner.JobRunner(self.home)
        self.assertEqual(runner.run_pending(), [])
        retry = self.client.post('/api/jobs/action', json=dict(action='retry', id=result['job']['id']))
        self.assertEqual(retry.status_code, 400)
        # A retry requested through a different surface cannot turn into a
        # background scan with stale evidence or publish a full export.
        with core.Workbench(self.home) as wb:
            wb.jobs().retry(result['job']['id'])
        report, = runner.run_pending()
        self.assertEqual(report['state'], 'cancelled')
        self.assertCountEqual(self.calls, (A, C))


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class BulkControls(unittest.TestCase):
    def test_confirmation_limit_exact_tokens_and_request_timeout(self):
        source = ws.js_slice('async function recheckResults(', 'async function currentSettingsPayload(')
        ws.node_ok("""
const assert=require('node:assert/strict');
const state={running:false}, resultState={loading:false,digest:'scope',selectionScope:'scope',scope:'selected'};
const resultPageSize=50, resultData={scope_digest:'scope',total:3,
  rows:['a','b','c'].map(proxy=>({proxy,detail_token:proxy+'-ticket'}))};
const selectedProxies=new Set(['a','c']), selectedMeasurement=proxy=>resultData.rows.find(row=>row.proxy===proxy);
const resultQuery=()=>({offset:0,view:'all'}), fmt=String, messages=[];
const t=(key,value={})=>key+' '+(value.count||''), toast=msg=>messages.push(msg);
let rowCheckRunning=false, allow=false, requests=0, reloads=0;
const confirm=msg=>{assert.ok(msg.includes('50')&&msg.includes('45'));return allow;};
const loadResults=()=>reloads++;
async function api(url,body,options) {
  requests++;
  assert.equal(url,'/api/results/bulk');
  assert.ok(options.timeoutMs>45000);
  assert.deepEqual(body.proxies,['a','c']);
  assert.deepEqual(body.detail_tokens,['a-ticket','c-ticket']);
  assert.equal(body.scope_digest,'scope');
  return {stored:false,count:2,checked:1};
}
""" + source + """
(async()=>{
  await bulkAction('recheck');
  assert.equal(requests,0);
  allow=true;
  await bulkAction('recheck');
  const message=messages.pop();
  assert.ok(message.includes('1 / 2') && message.includes('cat.partial'));
  assert.equal(reloads,1);
  resultData.total=51;
  await bulkAction('recheck',{scope:'all_matching'});
  state.running=true;
  await bulkAction('recheck');
  assert.equal(requests,1);
  assert.equal(rowCheckRunning,false);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
