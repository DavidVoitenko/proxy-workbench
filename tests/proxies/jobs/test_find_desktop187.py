"""Desktop can approve one further private queue, with one cumulative allowance."""
from contextlib import closing, nullcontext
import os
import re
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.checks import test_search_advance185 as fixture
from tests.support.web_support import ServerFixture
from tests.support.workbench_support import add_candidate


class DesktopAdvance(unittest.TestCase):
    read_connection = gui.App.read_connection
    client = fixture.AdvanceSearch.client

    def setUp(self):
        fixture.AdvanceSearch.setUp(self)
        self.data = self.work.data
        self._job_runner = jobrunner.JobRunner(self.data)
        self.payload = dict(action='start', collection_id=self.group, profile_id='personal',
                            profile_revision=1, want=2, workers=1, rate=100, max_items=2, confirm=True)

    def collection_write(self):
        return nullcontext(self.conn)

    def send(self, **payload):
        return collection_find.handler(self, payload)

    def run_queue(self, reply):
        self.assertTrue(reply['ok'], reply)
        key = reply['job_id']
        outcome = self._job_runner._execute(self.work, self.work.jobs().job(key))
        self.assertNotEqual(outcome['state'], 'failed', outcome)
        result = self.send(action='result', job_id=key)
        self.assertTrue(result['ok'], result)
        return result

    @staticmethod
    def approval(report):
        return dict(action='advance', job_id=report['job_id'], last_seq=report['last_seq'], confirm=True)

    def test_explicit_approval_only_once_and_only_shortfall(self):
        for size in (1, 5001, True, 2.5):
            self.assertFalse(self.send(**dict(self.payload, max_items=size))['ok'])
        first = self.run_queue(self.send(**self.payload))
        self.assertTrue(first['can_advance'], first)
        approval = self.approval(first)
        for override in (dict(confirm=1), dict(confirm=False), dict(last_seq=0), dict(max_items=4)):
            self.assertFalse(self.send(**dict(approval, **override))['ok'])
        self.assertEqual(len(self.checked), 2)
        self._collection_find_job = None
        result = self.run_queue(self.send(**approval))
        self.assertFalse(result['can_advance'])
        self.assertEqual((result['requests'], result['checked'], result['eligible']), (3, 3, 4))
        self.assertEqual(result['found'], 2)
        self.assertIn(self.addresses[0], [item['proxy'] for item in result['items']])
        self.assertFalse(self.send(**approval)['ok'])
        self.assertFalse(self.send(action='result', job_id=first['job_id'])['can_advance'])
        self.assertEqual(self.send(action='clash', job_id=result['job_id'])['items'], result['items'])
        self.assertEqual(len(self.checked), 3)

    def test_cost_survives_pause_and_multiple_approvals(self):
        self.good.clear()
        first = self.run_queue(self.send(**self.payload, max_requests=5))
        second = self.run_queue(self.send(**self.approval(first)))
        third = self.send(**self.approval(second))
        self.work.jobs().pause(third['job_id'])
        paused = self.send(action='result', job_id=third['job_id'])
        self.assertFalse(paused['can_advance'])
        result = self.run_queue(self.send(**dict(self.approval(paused), action='resume')))
        self.assertEqual((result['requests'], result['checked'], result['can_advance']), (5, 5, False))
        self.assertFalse(self.send(**self.approval(result))['ok'])
        self.assertEqual(len(set(self.checked)), 5)

    def test_do_not_extend_selection_or_keep_expired_measurements(self):
        first = self.run_queue(self.send(**self.payload))
        add_candidate(self.conn, 'http://127.0.0.1:10009', collection_id=self.group, origin='manual')
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(self.addresses[4]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.addresses[5]),))
        queued = self.send(**self.approval(first))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',1) WHERE proxy=?",
                          (self.addresses[0],))
        result = self.run_queue(queued)
        self.assertEqual([item['proxy'] for item in result['items']], self.addresses[2:4])
        self.assertCountEqual(self.checked, self.addresses[:4])
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(self.addresses[2]),))
        remaining = self.send(action='result', job_id=result['job_id'])
        self.assertFalse(remaining['can_advance'])
        self.assertEqual([item['proxy'] for item in remaining['items']], self.addresses[3:4])

    def test_lost_cost_checkpoint_does_not_restore_the_allowance(self):
        first = self.run_queue(self.send(**self.payload))
        child = self.send(**self.approval(first))
        store = self.work.jobs()
        self.conn.execute("DELETE FROM checkpoint WHERE job_id=? AND name='execution'", (child['job_id'],))
        outcome = self._job_runner._execute(self.work, store.job(child['job_id']))
        self.assertEqual(outcome['state'], 'failed')
        self.assertCountEqual(self.checked, self.addresses[:2])

    def test_changed_access_before_dispatch_blocks_all_requests(self):
        first = self.run_queue(self.send(**self.payload))
        store = self.work.jobs()
        key = first['job_id']
        state = store.checkpoint(key, 'execution')['state']
        store.save_checkpoint(key, 'execution', dict(state, next_attempt_at=time.time() + 300), emit=False)
        self.assertEqual(self.send(**self.approval(first))['code'], 'cooldown')
        store.save_checkpoint(key, 'execution', state, emit=False)
        child = self.send(**self.approval(first))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.addresses[2]),))
        outcome = self._job_runner._execute(self.work, store.job(child['job_id']))
        self.assertEqual(outcome['state'], 'failed')
        self.assertCountEqual(self.checked, self.addresses[:2])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_desktop_click_and_confirm_one_queue(self):
        from playwright.sync_api import expect, sync_playwright
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        server = self.enterContext(closing(ServerFixture(self.data)))
        server.app._job_runner = jobrunner.runner_for(self.data).start()
        base = f'http://127.0.0.1:{server.server.server_port}/'
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(base)
        page.locator('#collection-find summary').first.click()
        page.locator('#find-desk-profile').select_option('0')
        page.locator('#find-desk-want').fill('2')
        page.locator('#find-desk-maxItems').fill('2')
        page.locator('#find-desk-permission').check()
        page.locator('#find-desk-start').click()
        advance = page.locator('#find-desk-advance')
        expect(advance).to_be_visible(timeout=15000)
        page.once('dialog', lambda dialog: dialog.dismiss())
        advance.click()
        self.assertEqual(len(self.checked), 2)
        page.once('dialog', lambda dialog: dialog.accept())
        advance.click()
        # Either passing address in the second queue may be scheduled first.
        alternatives = '|'.join(map(re.escape, self.addresses[2:4]))
        expect(page.locator('#collection-find textarea')).to_have_value(
            re.compile(r'^' + re.escape(self.addresses[0]) + r'\n(' + alternatives + r')$'), timeout=15000)
        self.assertEqual(len(self.checked), 3)
