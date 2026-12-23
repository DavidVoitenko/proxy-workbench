"""A signed result row never expands to the checkbox selection or another job."""
from contextlib import closing
import json
import shutil
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as core
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support import web_support as ws, workbench_support as fixture


A, B = 'http://11.0.0.17:8080', 'socks5://11.0.0.18:8081'
V6 = 'socks5://[2001:db8::17]:1080'
ROUTE = '/api/results/bulk'


class RowActions(unittest.TestCase):
    def setUp(self):
        self.config = dict(ws.PROFILE_CONFIG, attempts=1, max_bytes=1024)
        self.profile = ws.profile_id(self.config)
        rows = [dict(ws.measurement(proxy), profile_id=self.profile) for proxy in (A, B, V6)]
        self.home = ws.build_data(rows, config=self.config, case=self)
        self.conn = self.enterContext(closing(core.open_db(self.home / db.DB_FILENAME)))
        fixture.add_candidates(self.conn, [A, B, V6])
        self.conn.commit()
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.client = self.server.client
        self.calls = []
        self.enterContext(patch.object(core, 'proxy_client', self.fake_client))

    def fake_client(self, proxy, config):
        def answer(request):
            self.calls.append((proxy, str(request.url)))
            return httpx.Response(200, content=b'Example')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def body(self, op, address=A):
        query = dict(view='all', sort='quality', offset=0)
        data = self.client.get('/api/results', params=dict(query, detail_tokens=1)).json()
        row = next(item for item in data['rows'] if item['proxy'] == address)
        return dict(op=op, scope='selected', proxies=[address], query=query,
                    scope_digest=data['scope_digest'], detail_token=row['detail_token'])

    def post(self, payload, expected=200):
        response = self.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, expected, response.text)
        self.assertNotIn('private-marker', response.text)
        return response.json()

    def test_copy_formats_keep_ipv6_brackets_and_refuse_credentials_or_a_changed_scope(self):
        for proxy in (A, V6):
            body = self.body('copy', proxy)
            self.assertEqual(self.post(dict(body, format='uri'))['text'], proxy)
            self.assertEqual(self.post(dict(body, format='hostport'))['text'], proxy.partition('://')[2])
        for bad in (dict(format='curl'), dict(proxies=['http://name:private-marker@11.0.0.17:8080']),
                    dict(scope_digest='outdated'), dict(query={'view':'failed'}), dict(proxies=[A, B]),
                    dict(detail_token='0' * 64), dict(scope='all_matching')):
            self.post({**body, 'format':'uri', **bad}, 400)
        self.assertEqual(self.calls, [])

    def test_single_recheck_updates_only_the_pinned_address_and_does_not_publish(self):
        body = self.body('recheck')
        pointer = self.home / 'exports' / 'current.json'
        before = pointer.read_bytes()
        rows = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        answer = self.post(body)
        self.assertTrue(answer['stored'], answer)
        self.assertEqual(answer['job']['state'], 'succeeded')
        self.assertEqual(self.calls, [(A, item['url']) for item in self.config['targets']])
        fresh = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        self.assertEqual((fresh[B], fresh[V6]), (rows[B], rows[V6]))
        self.assertEqual(json.loads(fresh[A])['history']['checks'], 3)
        self.assertEqual(pointer.read_bytes(), before)
        self.assertEqual(self.conn.execute('SELECT endpoint_id FROM job_item').fetchall()[0][0], db.endpoint_id(A))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job_item').fetchone()[0], 1)
        self.post(body, 400)
        self.assertEqual(len(self.calls), len(self.config['targets']))

    def test_busy_or_changed_profile_and_removed_membership_never_queue_work(self):
        body = self.body('recheck')
        with exclusive_lock(self.home / 'workbench.lock'):
            self.post(body, 400)
        with patch.object(self.server.app, 'running', return_value=True):
            self.post(body, 400)
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.timeout',3)")
        self.conn.commit()
        self.post(body, 400)
        current = self.body('recheck')
        db.remove_member(self.conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(A))
        self.conn.commit()
        self.post(current, 400)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_profile_changed_during_io_preserves_the_original_row(self):
        body = self.body('recheck')
        before = dict(self.conn.execute('SELECT proxy,payload FROM results'))

        def client(proxy, config):
            def answer(request):
                with closing(core.open_db(self.home / db.DB_FILENAME)) as writer, writer:
                    writer.execute("UPDATE profiles SET config=json_set(config,'$.timeout',3)")
                return httpx.Response(200, content=b'Example')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(core, 'proxy_client', client):
            answer = self.post(body)
        self.assertFalse(answer['stored'])
        self.assertEqual(answer['job']['state'], 'partial')
        self.assertEqual(dict(self.conn.execute('SELECT proxy,payload FROM results')), before)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 0)

    def test_superseded_access_revision_and_profiles_requiring_direct_io_are_refused(self):
        stale = self.body('recheck')
        fixture.store_result(self.conn, (self.profile, A, ws.measurement(A)), access_revision=2)
        self.conn.commit()
        self.post(stale, 400)
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.reputation.dnsbl_enabled',1)")
        self.conn.commit()
        self.post(self.body('recheck', B), 400)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_rate_limit_and_http_failure_have_distinct_storage_outcomes(self):
        body = self.body('recheck')
        before = self.conn.execute('SELECT payload FROM results WHERE proxy=?', (A,)).fetchone()[0]
        for status in (429, 403):
            def client(*args):
                return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(status)),
                                         trust_env=False)
            with patch.object(core, 'proxy_client', client):
                answer = self.post(body)
            self.assertFalse(answer['passed'])
            self.assertEqual(answer['stored'], status == 403)
            latest = self.conn.execute('SELECT payload FROM results WHERE proxy=?', (A,)).fetchone()[0]
            if status == 429:
                self.assertEqual(latest, before)
            else:
                self.assertEqual(json.loads(latest)['samples'][0]['error'], 'HTTP_403')

    def test_denylist_can_be_undone_and_missing_rules_cannot_be_reintroduced(self):
        body = self.body('denylist')
        answer = self.post(body)
        self.assertEqual(answer['added'], [A])
        self.assertNotIn('undo', answer['history'])
        self.assertEqual((self.home / 'denylist.txt').read_text(), A)
        self.assertEqual(self.post(body)['count'], 0)
        self.post(self.body('recheck'), 400)
        self.assertEqual(self.calls, [])
        job = dict(id=answer['history']['id'])
        preview = self.client.post('/api/history/undo-preview', json=job).json()
        self.assertTrue(preview['allowed'])
        undone = self.client.post('/api/history/undo', json=dict(job, preview_token=preview['preview_token']))
        self.assertEqual(undone.json()['undone'], job['id'])
        self.assertEqual((self.home / 'denylist.txt').read_text(), '')


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class RowActionControls(unittest.TestCase):
    def test_signed_clicks_do_not_change_selection_or_leak_a_secret(self):
        script = """
const assert = require('node:assert/strict');
const selectedProxies = new Set(['http://11.0.0.18:8081']);
const state = {running:false, export:{}}, resultState = {digest:'scope',scope:'page'};
const row = {proxy:'socks5://[2001:db8::17]:1080', detail_token:'signed', freshness:'fresh'};
const resultData = {scope_digest:'scope', rows:[row]};
const log=[], writes=[], history=[], notifications=[];
const navigator={clipboard:{writeText:async text=>writes.push(text)}};
const toast = (text,error) => notifications.push(text), t = key => key, fmt=String;
const resultQuery = () => ({view:'all',offset:0});
const loadResults = () => {}, markCopied = () => {}, pushHistory = h => history.push(h);
const field = {value:'LOCAL'}, savedSettingsForm={denylist:''};
const $=id=>id==='denylist'?field:null;
const updateLineCounts=()=>{}, currentSettingsPayload=async()=>({denylist:row.proxy});
let confirm=()=>false, release;
function button(op,copyProxy){return {dataset:{rowAction:op,copyProxy},setAttribute(){},removeAttribute(){}};}
async function api(url,body){
  assert.equal(url,'/api/results/bulk');
  log.push(body);
  if(body.op==='copy') return {text:body.format==='uri'?row.proxy:'[2001:db8::17]:1080'};
  if(body.op==='denylist') return {history:{id:'undo'},count:1};
  return new Promise(resolve=>{release=resolve;});
}
"""
        script += ws.js_slice('let rowCheckRunning = false;', 'function renderResults(')
        ws.node_ok(script + """
(async()=>{
  for(const name of ['uri','hostport']) await runRowAction(resultData,row,button('copy',name));
  assert.deepEqual(writes,[row.proxy,'[2001:db8::17]:1080']);
  await runRowAction(resultData,row,button('denylist'));
  assert.equal(log.length,2);
  confirm = () => true;
  await runRowAction(resultData,row,button('denylist'));
  assert.deepEqual(history,[{id:'undo'}]);
  assert.equal(field.value,'LOCAL\\n'+row.proxy);
  const pending=runRowAction(resultData,row,button('recheck'));
  await runRowAction(resultData,row,button('recheck'));
  release({stored:true});
  await pending;
  state.running=true;
  await runRowAction(resultData,row,button('recheck'));
  state.running=false;
  await runRowAction({...resultData},row,button('recheck'));
  assert.equal(log.length,4);
  for (const body of log) {
    assert.equal(body.scope,'selected');
    assert.equal(body.scope_digest,'scope');
    assert.equal(body.detail_token,'signed');
    assert.deepEqual(body.proxies,[row.proxy]);
  }
  row.proxy='http://foo:private-marker@11.0.0.17:8080';
  await runRowAction(resultData,row,button('copy','uri'));
  assert.equal(log.length,4);
  assert.deepEqual([...selectedProxies],['http://11.0.0.18:8081']);
  assert.equal(resultState.scope,'page');
  assert.ok(!JSON.stringify([log,writes,notifications]).includes('private-marker'));
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
