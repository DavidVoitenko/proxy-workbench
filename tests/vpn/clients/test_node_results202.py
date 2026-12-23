"""Approved node checks in the existing result table. All transports are synthetic."""
from __future__ import annotations

import json
import os
import sys
import threading
import unittest

from proxy_workbench.vpn.clients import node_port_panel
from tests.vpn.clients import test_nodes201 as nodes


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Results(unittest.TestCase):
    setUp = nodes.Commands.setUp
    attach = nodes.Commands.attach
    checked = dict(result='passed', http_status=204, elapsed_ms=8)

    def launch(self):
        from types import SimpleNamespace
        self.app = SimpleNamespace(data=self.home)
        self.panel = self.attach(self.app, None)
        self.spec = dict(path=str(self.conf),target='owner.invalid',serve=0,seconds=60)

    def request(self, action, **data):
        reply = node_port_panel.handler(self.app, dict(data, action=action))
        for marker in (str(self.conf),nodes._KEY,nodes._USER,nodes._SERVER,'owner.invalid','exit.invalid','np1.'):
            self.assertNotIn(marker, json.dumps(reply))
        return reply

    def begin(self, review):
        return self.request('apply', confirm=True, confirmation=review['confirmation'])

    def pause(self, result=None):
        inside, release = threading.Event(), threading.Event()

        def wait(*args):
            inside.set()
            if not release.wait(10):
                raise AssertionError('missing release')
            return self.checked if result is None else result

        self.probe.side_effect = wait
        start = self.begin(self.request('preview', **self.spec))
        worker = self.panel.job
        try:
            self.assertTrue(inside.wait(4))
            self.assertEqual(self.request('stop', session=start['session'])['state'],'stopping')
        finally:
            release.set()
        worker.join(4)
        self.assertFalse(worker.is_alive())
        self.probe.side_effect = None
        return self.request('results')['results']

    def test_interruption_retains_first_measurement_and_skips_it(self):
        self.launch()
        snapshot = self.pause()
        self.assertTrue(snapshot['interrupted'] and snapshot['resume'])
        self.assertEqual([r['row'] for r in snapshot['rows']], [1])
        consent = self.request('resume',batch=snapshot['batch'],**self.spec)
        self.assertEqual([r['row'] for r in consent['rows']], [2,3])
        self.assertEqual(self.probe.call_count,1)
        self.begin(consent)
        if (worker := self.panel.job):
            worker.join(4)
        self.assertEqual(self.probe.call_count,3)
        latest = self.request('results')['results']
        self.assertEqual([r['row'] for r in latest['rows']], [1,2,3])
        self.assertFalse(latest['resume'])
        self.assertFalse(self.request('resume',batch=snapshot['batch'],**self.spec)['ok'])
        self.assertEqual(self.request('clear',batch=latest['batch'])['state'],'closed')
        self.assertIsNone(self.request('results')['results'])

    def test_no_retry_after_refusal_even_when_cancelled(self):
        self.launch()
        snapshot = self.pause(dict(result='target_refused',http_status=429))
        self.assertFalse(snapshot['resume'])
        for action, row in (('resume',0),('from_row',1)):
            self.assertFalse(self.request(action,batch=snapshot['batch'],**dict(self.spec,serve=row))['ok'])
        self.assertEqual(self.probe.call_count,1)

    def test_reject_stale_file_network_and_wrong_scope(self):
        self.launch()
        batch=self.pause()['batch']
        for fields in (dict(serve=3),dict(serve=1,target='wrong.invalid'),dict(serve=True)):
            self.assertFalse(self.request('from_row',batch=batch,**dict(self.spec,**fields))['ok'])
        self.assertFalse(self.request('clear',batch='other')['ok'])
        self.assertFalse(self.request('from_row',batch='other',**dict(self.spec,serve=1))['ok'])
        self.app._host_vpn_generation=7
        self.assertTrue(self.request('results')['results']['stale'])
        self.assertFalse(self.request('resume',batch=batch,**self.spec)['ok'])
        self.assertFalse(self.request('from_row',batch=batch,**dict(self.spec,serve=1))['ok'])
        next_batch=self.pause()['batch']
        self.conf.write_text(nodes._TROJAN)
        self.assertFalse(self.request('resume',batch=next_batch,**self.spec)['ok'])
        self.assertTrue(self.request('results')['results']['stale'])
        self.assertEqual(self.probe.call_count,2)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_browser_resume_results_review_and_clear(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0]+'#gateway')
        page.reload()
        panel = page.locator('#node-port')

        def click(name):
            panel.get_by_role('button',name=name,exact=True).click()

        def approve():
            panel.get_by_label('I manage these').check()
            click('Check all nodes')

        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        inside, release = threading.Event(), threading.Event()

        def response(*args):
            inside.set()
            if not release.wait(15):
                raise AssertionError('no cancellation')
            return self.checked

        self.probe.side_effect = response
        click('Review nodes')
        approve()
        try:
            expect(panel).to_contain_text('Checking nodes')
            self.assertTrue(inside.wait(3))
            click('Cancel')
        finally:
            release.set()
        expect(panel).to_contain_text('Check interrupted')
        self.probe.side_effect = None
        click('Review unfinished rows')
        expect(panel.locator('tbody tr')).to_have_count(2)
        approve()
        expect(panel.locator('tbody tr')).to_have_count(3)
        page.locator('.nav[data-tab="results"]').click()
        rows = page.locator('#result-table #personal-node-rows')
        expect(rows).to_be_hidden()
        page.locator('#show-personal-nodes').check()
        expect(rows.locator('tr')).to_have_count(3)
        expect(rows).to_contain_text('HTTP 204')
        self.assertEqual(rows.locator('[data-proxy],input').count(),0)
        self.assertEqual(self.probe.call_count,3)
        for marker in (nodes._SERVER,nodes._KEY,nodes._USER,'owner.invalid',str(self.conf)):
            self.assertNotIn(marker,rows.inner_text())
        rows.get_by_role('button',name='Review this node in Gateway').nth(1).click()
        expect(panel).to_be_visible()
        expect(panel.get_by_role('button',name='Check and open a port for row 2')).to_be_disabled()
        self.assertEqual(self.probe.call_count,3)
        click('Cancel')
        click('Clear node results')
        expect(rows.locator('tr')).to_have_count(0)
        self.assertEqual(self.probe.call_count,3)
