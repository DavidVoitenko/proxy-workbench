"""Owner-only, automatic renewal notice from saved local events."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import tempfile
import time
import unittest

from proxy_workbench.proxies.own import desk as personal, history as personal_history
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support
from tests.support.offline_guard import offline_network


def add_batch(desk):
    today = datetime.now(timezone.utc).date()
    def group(offset, count, days):
        lines = [f'http://sample:PRIVATE@owner{i}.invalid:8080' for i in range(offset,offset+count)]
        ticket = desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
        desk.handle('import', dict(ticket=ticket, provider='PrivateExample',storage='session',
                                   expires=(today+timedelta(days=days)).isoformat()))
    group(0,20,3)
    group(20,1,14)
    items = desk.handle('list', {})['items']
    conn = desk._db['session']
    with desk.lock, conn:
        base = time.time() - 10
        conn.execute('UPDATE accesses SET created_at=?', (base,))
        for index,row in enumerate(items):
            events = ('proxy_error','proxy_error') if index<6 else ('passed',)
            for step,status in enumerate(events,1):
                now = base + step
                if not personal_history.record(conn,row['id'],1,'https://owner.invalid',status,4,now):
                    raise AssertionError('history was not recorded')
                conn.execute('UPDATE personal SET checked_at=?,status=? WHERE id=?',(now,status,row['id']))
    return items


class RenewalHTTP(unittest.TestCase):
    def test_passive_read_does_not_initialize_an_empty_file_or_open_a_vault(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual,guard,[])
        home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        desk=personal.PersonalDesk(home,system_vault_factory=lambda:self.fail('unexpected vault access'))
        self.addCleanup(desk.close)
        self.assertEqual(desk.handle('renewal-alerts', {})['due'],0)
        self.assertFalse(desk.path.exists())
        desk.path.touch(mode=0o600)
        with self.assertRaises(personal.PersonalError):
            desk.handle('renewal-alerts', {})
        self.assertEqual(desk.path.stat().st_size,0)
        conn=personal._connect(desk.path)
        conn.close()
        self.assertEqual(desk.handle('renewal-alerts', {})['due'],0)
        self.assertNotIn('system',desk._db)

    def test_operator_only_compact_and_recovers_after_a_later_success(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual,guard,[])
        home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        server=web_support.ServerFixture(home)
        self.addCleanup(server.close)
        desk=server.app.personal
        desk._factory=lambda:None
        items=add_batch(desk)
        path='/api/personal/renewal-alerts'
        post=server.client.post
        self.assertNotEqual(post(path,json={},headers={'X-Workbench-Token':''}).status_code,200)
        for options in [dict(days=True),dict(days=0),dict(days=367),dict(path='PRIVATE')]:
            self.assertEqual(post(path,json=options).status_code,400)
        reply=post(path,json={})
        self.assertEqual(reply.status_code,200)
        self.assertEqual(reply.headers['cache-control'],'no-store')
        for s in ('PRIVATE','owner','acc_','PrivateExample','.invalid'):
            self.assertNotIn(s,reply.text)
        data=reply.json()
        self.assertEqual((data['due'],data['fault_confirmed'],data['working']),(20,6,14))
        self.assertEqual(post(path,json={'days':15}).json()['due'],21)
        conn=desk._db['session']
        with desk.lock,conn:
            self.assertTrue(personal_history.record(conn,items[0]['id'],1,'https://owner.invalid',
                                                    'passed',5,time.time()))
        update=post(path,json={}).json()
        self.assertEqual((update['fault_confirmed'],update['working']),(5,15))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME')=='1', 'Chrome tests are opt-in')
class RenewalBrowser(unittest.TestCase):
    setUp=browser.PersonalBrowser.setUp

    def test_show_automatically_recalculate_and_forget(self):
        from playwright.sync_api import expect
        add_batch(self.server.app.personal)
        page=self.page
        box=page.locator('#renewal-alerts')
        results=page.locator('button.nav[data-tab=results]')
        sources=page.locator('button.nav[data-tab=sources]')
        results.click()
        with page.expect_response('**/api/personal/renewal-alerts') as request:
            sources.click()
        self.assertEqual(request.value.request.post_data_json,{'days':7})
        expect(box).to_be_visible()
        counters=box.get_by_role('status').locator('b')
        expect(counters).to_have_text(['20','6'])
        self.assertNotIn('PrivateExample',box.inner_html())
        box.locator('summary').click()
        period=box.locator('input')
        period.fill('15')
        period.press('Enter')
        expect(counters).to_have_text(['21','6'])
        results.click()
        expect(box).to_be_hidden()
        self.assertEqual(box.inner_text(),'')
        delayed=[]
        page.route('**/api/personal/renewal-alerts', lambda route: delayed.append(route))
        with page.expect_request('**/api/personal/renewal-alerts'):
            sources.click()
        results.click()
        delayed[0].fulfill(json={'due':99,'working':90,'fault_confirmed':9})
        expect(box).to_be_hidden()
        self.assertNotIn('99',box.inner_html())
