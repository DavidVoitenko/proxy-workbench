"""One reviewed site, explicit ports and a bounded foreground schedule."""
from copy import deepcopy
import io
import json
import os
import unittest

from proxy_workbench.sites import browser_check
from proxy_workbench.sites.regions import report as region_report, run as region_run
from tests.sites.regions import test_region_run as run_cases
from tests.sites import test_browser_check as chrome


class RegionalSchedule(run_cases.BaseCase):
    def setUp(self):
        super().setUp()
        ports = [('de', 8901, 'DE'), ('fr', 8902, 'FR')]
        self.doc = run_cases._make_plan_doc(ports, limits={'delay_ms':0})
        self.plan = self.write_json('plan.json', self.doc)
        self.db = self.write_country_db('countries.csv', [('DE','5.9.10.1'),('FR','5.9.10.2')], compressed=False)
        self.output = self.tmp/'site.json'
        self.args = ['--plan', str(self.plan), '--country-db', str(self.db), '--interval-minutes', '15',
                     '--runs', '2', '--trace-redirects', '--viewport', 'phone']
        self.live = [*self.args, '--confirm-owner', run_cases.TARGET_DOMAIN, '--output', str(self.output)]
        self.waits, self.connections, self.visits = [], [], []

    def invoke(self, args, expected=0, **kwargs):
        out, err = io.StringIO(), io.StringIO()

        def run(port, slot, cfg, timeout):
            self.visits.append((port,cfg.viewport))
            return run_cases._ok_slot()

        options = dict(stdout=out, stderr=err, now=run_cases.NOW, sleep=self.waits.append,
                       connect=lambda p,t: self.connections.append(p) or True, runner=run,
                       fetch=lambda port,url,t:(200, b'5.9.10.1' if port==8901 else b'5.9.10.2'))
        status = region_run.main(args, **{**options,**kwargs})
        self.assertEqual(status,expected,err.getvalue())
        return out.getvalue(),err.getvalue()

    def test_preview_then_independently_bound_files(self):
        view = json.loads(self.invoke(self.args)[0])
        self.assertEqual(view['schedule']['runs'], 2)
        self.assertEqual(view['schedule']['max_total_requests'], 2*view['estimated_cost']['max_total_requests'])
        self.assertEqual(view['readiness']['viewport'], 'phone')
        self.assertEqual((self.visits,self.waits,self.connections), ([],[],[]))
        self.invoke(self.live)
        self.assertEqual(self.visits,[(8901,'phone'),(8902,'phone')]*2)
        self.assertEqual(self.waits,[900])
        docs = [json.loads(p.read_bytes()) for p in (self.output, self.tmp/'site-02.json')]
        self.assertNotEqual(docs[0]['run_id'],docs[1]['run_id'])
        for doc in docs:
            self.assertEqual(doc['totals']['open'],2)
            self.assertEqual(doc['sources']['viewport'],'phone')
            self.assertTrue(doc['sources']['linked'])
            self.assertEqual(doc['ports'][0]['browser']['redirects'],[])
            self.assertNotIn(run_cases.TARGET_DOMAIN, json.dumps(doc))

    def test_no_retry_after_refusal_or_unverified_country(self):
        self.invoke(self.live,1,fetch=lambda *a:(429,b''))
        self.assertFalse(self.visits or self.waits)
        self.assertFalse((self.tmp/'site-02.json').exists())
        self.assertEqual(json.loads(self.output.read_text())['totals']['country_unverified'],2)

    def test_stop_on_changed_plan_and_output_collision(self):
        other = self.tmp/'site-02.json'
        other.write_text('preserve')
        self.invoke(self.live, 2)
        self.assertFalse(self.visits or self.output.exists())
        self.assertEqual(other.read_text(),'preserve')
        other.rename(self.tmp/'prior')
        def change(_):
            self.write_json('plan.json',dict(self.doc,ready_text='new requirement'))
        self.invoke(self.live, 2, sleep=change)
        self.assertEqual(len(self.visits),2)
        self.assertTrue(self.output.is_file())
        self.assertFalse(other.exists())

    def test_invalid_priorities_and_cancellation(self):
        for extra in (['--runs','0'], ['--interval-minutes','0'], ['--runs','25'],
                      ['--viewport','custom'], ['--format','text']):
            self.invoke(self.live + extra, 2)
        self.assertFalse(self.connections)
        def cancel(_):
            raise KeyboardInterrupt
        self.invoke(self.live,130,sleep=cancel)
        self.assertEqual(len(self.visits),2)
        self.assertFalse((self.tmp/'site-02.json').exists())

    def test_redaction_and_tamper_checks(self):
        for path in ('/secret', '/login/token/abc', '/account/123456789', '/a%2fb', '/a?key=y', '//host.invalid'):
            self.assertEqual(browser_check._safe_path(path),'/[redacted]')
        for candidate in ([dict(path='/a',status=200,location='/b')],
                          [dict(path='/a',status=302,location='https://other.invalid')],
                          [dict(path='/a',status=302,location=None),dict(path='/b',status=301,location='/c')]):
            self.assertFalse(browser_check.valid_redirect_trace(candidate))
        args = dict(url=run_cases.TARGET_URL,domain=run_cases.TARGET_DOMAIN,ready_selector='#ready')
        adapter = region_report.RunAdapter(now=run_cases.NOW)
        adapter.page_id_for(**args)
        with self.assertRaises(region_report.RegionReportError):
            adapter.page_id_for(**args,viewport='phone')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME')=='1', 'Chrome tests are opt-in')
class PhoneTrace(unittest.TestCase):
    setUp = chrome.ChromeLoopbackTests.setUp
    _fixture = chrome.ChromeLoopbackTests._fixture

    def test_phone_viewport_and_redacted_redirects_are_bound_to_the_run(self):
        html = (b'<div id="ready"></div><script>document.getElementById("ready").textContent='
                b'innerWidth+"x"+innerHeight</script>')
        port,seen = self._fixture({
            'http://shop.invalid/start':(302,{'Location':'/final?key=PRIVATE'},b''),
            'http://shop.invalid/final?key=PRIVATE':(200,{'Content-Type':'text/html'},html),
        })
        opts=dict(url='http://shop.invalid/start',domain='shop.invalid',confirm_owner='shop.invalid',
                  ready_selector='#ready',ready_text='390x844',viewport='phone',ports=[port],
                  _allow_test_http_invalid=True)
        measured = browser_check.run(**opts, trace_redirects=True)
        self.assertEqual(len(seen),2)
        slot = measured['results'][0]
        self.assertEqual(slot['code'],'ok')
        self.assertEqual(slot['redirects'],[dict(path='/start',status=302,location='/final')])
        self.assertNotIn('PRIVATE',json.dumps(measured))
        self.assertNotIn('shop.invalid',json.dumps(measured))
        self.assertEqual(region_report.validate_browser_check(measured)['config']['viewport'],'phone')
        tampered=deepcopy(dict(measured))
        tampered['results'][0]['redirects'][0]['location']='/secret?key=PRIVATE'
        with self.assertRaises(region_report.RegionReportError):
            region_report.validate_browser_check(tampered)
