"""Desktop recovery for an old failed row, including later completed jobs."""
import os
import unittest

from tests.native import test_health_recovery172 as saved
from tests.support import web_support

PATH = '/api/results/local-failures'


class HistoryPanel(unittest.TestCase):
    insert = saved.Recovery.insert
    add = saved.Recovery.add
    seed = saved.Recovery.seed

    def setUp(self):
        saved.Recovery.setUp(self)
        self.anchor = self.add(0, 'cut')
        self.add(120, 'cut')
        self.add(260, 200)
        self.latest = self.add(330, 'cut')
        self.conn.commit()
        self.web = web_support.ServerFixture(self.home)
        self.addCleanup(self.web.close)
        self.payload = dict(job_id=self.anchor, item=1, recovery=True)

    def test_owner_only_recovery_for_one_row_across_eligible_jobs(self):
        client = self.web.client
        self.assertEqual(client.post(PATH, json=self.payload,
                                     headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        for override in ({'item':True}, {'recovery':1}, {'url':'PRIVATE'}, {'attempt':1}):
            self.assertEqual(client.post(PATH, json=dict(self.payload, **override)).status_code, 400)
        for override in ({'item':2}, {'job_id':self.keys[2]}, {'job_id':'job-ffffffffffffffff'}):
            self.assertEqual(client.post(PATH, json=dict(self.payload, **override)).status_code, 409)
        before = list(self.conn.iterdump())
        response = client.post(PATH, json=self.payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('PRIVATE', '.invalid', '://', '192.0.2.', 'job-', str(saved.START),
                       self.templates['cut']['network_id']):
            self.assertNotIn(marker, response.text)
        report = response.json()
        self.assertEqual((report['total'],report['used']), (4,4))
        target, = report['targets']
        self.assertEqual([w['selected'] for w in target['windows']], [True,False,False,False])
        self.assertEqual([w['event'] for w in target['windows']], ['incident','repeated','recovery','recurrence'])
        self.assertEqual(target['episodes'][0]['time_to_recovery_s'], 260)
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_foreign_network_cannot_confirm_recovery(self):
        self.add(555, 200, change=lambda row: row.update(network_id='another-network'))
        self.conn.commit()
        data = self.web.client.post(PATH, json=self.payload).json()
        self.assertEqual(data['used'], 4)
        self.assertEqual(data['targets'][0]['recoveries'], 1)
        self.assertEqual(data['targets'][0]['windows'][-1]['finding'], 'unknown')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_browser_select_a_failure_and_read_the_later_recovery(self):
        from playwright.sync_api import sync_playwright
        pw = self.enterContext(sync_playwright())
        chrome = pw.chromium.launch(channel='chrome',headless=True,args=[
            '--disable-background-networking','--disable-sync','--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--no-proxy-server'])
        self.addCleanup(chrome.close)
        base = str(self.web.client.base_url).rstrip('/') + '/'
        ctx = chrome.new_context(locale='en-US',service_workers='block',viewport={'width':1380,'height':860})
        ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(base) else r.abort())
        page = ctx.new_page()
        page.set_default_timeout(6000)
        page.goto(base)
        page.locator('[data-tab=results]').first.click()
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        dialog.locator('select').first.select_option(self.anchor)
        dialog.locator('[data-recovery="1"]').click()
        detail = page.locator('#local-attempt-detail')
        detail.get_by_text('260 s after the first failure',exact=False).wait_for()
        self.assertIn('Failure after recovery',detail.inner_text())
        self.assertEqual(detail.locator('li').count(),4)
