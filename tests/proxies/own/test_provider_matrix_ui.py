"""Opt-in sample report against the desk's actual JSON, with synthetic history only."""
import json
import shutil
import time
import unittest

from proxy_workbench.proxies.own import desk as personal, history as personal_history
from tests.support.offline_guard import offline_network
from tests.web.test_provider_comparison_ui import HARNESS, SCRIPT
from tests.support.web_support import node_ok, panel_script


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ProviderMatrixTests(unittest.TestCase):
    def run_js(self, checks):
        node_ok(HARNESS + panel_script(SCRIPT) + '\n(async()=>{\n' + checks +
                '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_sample_report_and_download_match_private_desk(self):
        with offline_network() as attempts:
            desk = personal.PersonalDesk(':memory:', system_vault_factory=lambda: self.fail('unexpected vault'))
            self.addCleanup(desk.close)
            conn = desk._db['system'] = personal._connect(':memory:')
            conn.execute("INSERT INTO endpoints VALUES('e1','http://198.51.100.1:8123')")
            now = time.time() - 60
            providers = ['<img onerror=alert(1)>', 'Cloud:DE:01']
            for key, name in zip(('a', 'b'), providers):
                conn.execute("INSERT INTO accesses VALUES(?,'e1','none',NULL,1,?,NULL)", (key, now))
                conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                             "VALUES(?,1,?,'private-marker','',0)", (key, name))
            site = 'https://203.0.113.77:8443/'
            for i, status in enumerate(['passed', 'blocked', 'proxy_error', 'dns_error', 'rate_limit', 'passed']):
                self.assertTrue(personal_history.record(conn, 'a', 1, site + 'one', status, 10 * (i + 1),
                                                        now + i, traffic_bytes=50000))
            self.assertTrue(personal_history.record(conn, 'b', 1, site + 'two', 'passed', 90, now, traffic_bytes=1))
            conn.execute('PRAGMA query_only=ON')
            options = desk.handle('compare', {})['providers']
            request = dict(providers=providers, profiles=[r['profile_id'] for r in options], sample=6,
                           rates={providers[0]: 3, providers[1]: 0})
            data = desk.handle('provider-report', request)
            with self.assertRaises(personal.PersonalError) as caught:
                desk.handle('provider-report', {**request, 'sample': 0})
            self.assertEqual(caught.exception.code, 'invalid_sample')
            fixture = json.dumps(dict(options=options, request=request, data=data))
            self.run_js('const {options, request, data} = ' + fixture + ';\n' + r"""
assert.equal(calls.length, 0);
answer([...options, row('NotSelected'), row('user@private-marker'), row('203.0.113.11')]);
await button('Compare by sample size').click();
assert.deepEqual(calls, [['/api/personal/compare', {}]]);
assert.equal(byType('checkbox').length, 6);
assert.doesNotMatch(root.textContent, /private-marker|203\.0\.113\.11/);
toggle(0); toggle(1);
assert.ok(button('Build report').disabled);
toggle(3); toggle(4);
tariff(0,'6'); tariff(1,'3'); tariff(2,'0');
responses.push(async () => data);
await button('Build report').click();
assert.deepEqual(JSON.parse(JSON.stringify(calls[1])), ['/api/personal/provider-report', request]);
assert.equal(byTag('table').length, 3);
assert.match(root.textContent, /Pairs below N · 3 \/ 4/);
assert.deepEqual(cells('Saved checks / target'), ['6 / 12','1 / 12']);
assert.deepEqual(cells('Missing checks'), ['6','11']);
assert.deepEqual(cells('Success rate'), ['50%','100%']);
assert.deepEqual(cells('Median latency, ms'), ['35','90']);
assert.deepEqual(cells('P95 latency, ms'), ['60','90']);
for (const label of ['Proxy errors', 'Site errors', 'Network errors', 'Other failures']) {
  assert.deepEqual(cells(label), ['1','0']);
}
assert.deepEqual(cells('Est. cost, USD'), ['0.0009','0']);
assert.deepEqual(cells('Est. USD per success'), ['0.00045','0']);
await button('Save HTML').click();
assert.equal(downloads.length, 0);
assert.match(warnings[0], /provider names/);
await button('Save report as JSON').click();
assert.equal(downloads.length, 0);
accepted = true;
await button('Save HTML').click();
const {blob,name} = downloads[0], html = await blob.text();
assert.equal(name, 'provider-report.html');
assert.equal(blob.type, 'text/html;charset=utf-8');
assert.match(html, /default-src 'none'/);
assert.match(html, /&lt;img onerror=alert\(1\)&gt;/);
assert.match(html, /203\.0\.x\.x:8443/);
assert.match(html, /0\.00045/);
assert.match(html, /0 \/ 6/);
for (const id of request.profiles) assert.ok(html.includes(id));
await button('Save report as JSON').click();
assert.equal(downloads[1].name, 'provider-report.json');
assert.equal(downloads[1].blob.type, 'application/json');
assert.deepEqual(JSON.parse(await downloads[1].blob.text()), JSON.parse(JSON.stringify(data)));
assert.doesNotMatch(html, /private-marker|203\.0\.113|198\.51\.100|NotSelected|example\.invalid|<script|<input|<button|<iframe|<img|href=|src=/);
assert.equal(calls.length, 2);
tariff(1, '4');
assert.equal(byTag('table').length, 0);
assert.equal(button('Save HTML'), undefined);
""")
        self.assertEqual(attempts, [])

    def test_limits_and_stale_results(self):
        self.run_js("""
answer([row('A')]);
await button('Compare by sample size').click();
assert.match(root.textContent, /at least two named providers/);
answer(Array.from({length:11}, (_, i) => row('ABCDEF'[i%6], {profile_id:i.toString(16).repeat(24)})));
await button('Refresh').click();
for (let i=0; i<5; i++) toggle(i);
assert.ok(byType('checkbox')[5].disabled);
for (let i=6; i<16; i++) toggle(i);
assert.ok(byType('checkbox')[16].disabled);
for (const value of ['0','501','2.1','']) {
  tariff(0,value); await button('Build report').click();
}
tariff(0,'500');
for (const value of ['-2','0.0000001','100001']) {
  tariff(1,value); await button('Build report').click();
  assert.match(root.textContent, /Enter a rate/);
}
assert.equal(calls.length, 2);
tariff(1,'');
let finish;
responses.push(() => new Promise(resolve => {finish = resolve;}));
const loading = button('Build report').click();
assert.ok(button('Build report').disabled);
assert.equal(calls[2][1].sample, 500);
assert.equal(calls[2][1].providers.length, 5);
assert.equal(calls[2][1].profiles.length, 10);
assert.equal(Object.keys(calls[2][1].rates).length, 0);
tariff(0, '1');
responses.push(async () => { throw new Error('hidden-marker'); });
await button('Build report').click();
assert.match(root.textContent, /Could not load comparison data/);
assert.ok(!root.textContent.includes('hidden-marker'));
finish({schema:'provider-report/1', profiles:[], totals:[], rows:[], comparable:true});
await loading;
assert.equal(button('Save HTML'), undefined);
responses.push(() => new Promise(resolve => {finish = resolve;}));
const again = button('Build report').click();
document.events['pwb:vault-change']();
finish({schema:'provider-report/1', profiles:[], totals:[], rows:[], comparable:true});
await again;
assert.equal(byType('number').length, 0);
assert.equal(button('Save HTML'), undefined);
lang = 'ru';
document.events['pwb:language']();
assert.ok(button('Сравнить по выборке'));
""")
