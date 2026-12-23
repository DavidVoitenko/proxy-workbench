"""Desktop subscription approvals. Disposable credentials and loopback traffic only."""
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.base import local_network
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.vpn.clients import test_node223 as ordered, test_node_results202 as results, test_nodes201 as nodes
from tests.vpn import test_personalclient215 as native
from tests.network.corporate import test_subscriptionhost214 as fixture


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'unprivileged POSIX')
class Subscriptions(unittest.TestCase):
    def setUp(self):
        fixture.PrivateSubscription.setUp(self)
        self.app = SimpleNamespace(data=self.home)
        self.panel = nodes.Commands.attach(self, self.app, None)
        self.fields = dict(path=str(self.conf), subscription_host=fixture._HOST, target='owner.invalid',
                           fetch_sha256=fixture._PIN, serve='2,1', seconds=60)
        self.fetch = self.enterContext(patch.object(corporate_pac_fetch, 'download', return_value=fixture._BODY))

    def request(self, action, **data):
        reply = results.Results.request(self, action, **data)
        for marker in (fixture._PATH, fixture._HOST, fixture._PIN, fixture._BODY.decode(), 'ng1.'):
            self.assertNotIn(marker, json.dumps(reply))
        return reply

    def plan(self, **changes):
        return self.request('subscription_preview', **(self.fields | changes))

    def approve(self, review, action='subscription_fetch', **changes):
        args = dict(confirmation=review['confirmation'], confirm=True, confirm_credentials=True)
        return self.request(action, **(args | changes))

    def finish(self):
        if worker := self.panel.job:
            worker.join(4)
            self.assertFalse(worker.is_alive())

    def review(self, **changes):
        plan = self.plan(**changes)
        self.assertTrue(plan['fetch_only'])
        self.assertEqual(plan['rows'], [])
        start = self.approve(plan)
        self.assertEqual(start['state'], 'fetching')
        self.finish()
        self.assertFalse(self.approve(plan)['ok'])
        for status in (self.request('status'), self.request('status', claim='other')):
            self.assertNotIn('confirmation', status)
        review = self.request('status', claim=start['claim'])
        self.assertNotIn('confirmation', self.request('status', claim=start['claim']))
        self.assertFalse(review['fetch_only'])
        self.assertNotEqual(plan['confirmation'], review['confirmation'])
        return review

    def test_only_the_reviewed_step_accepts_an_explicit_approval(self):
        for fields in (dict(serve=''), dict(serve=1), dict(serve='3,3'), dict(target='a.invalid,b.invalid'),
                       dict(seconds=True), dict(seconds=86401), dict(fetch_sha256='A'*64), dict(fetch_sha256=None),
                       dict(subscription_host=None), dict(subscription_host='other.invalid'), dict(output='file'),
                       dict(path='relative.conf'), dict(port=12345)):
            self.assertFalse(self.plan(**fields)['ok'])
        for changes in (dict(confirm=1), dict(confirm_credentials=False), dict(serve='1,2'),
                        dict(action='subscription_open'), dict(action='apply')):
            plan = self.plan()
            self.assertFalse(self.approve(plan, **changes)['ok'])
            self.assertFalse(self.approve(plan)['ok'])
        plan = self.plan()
        self.request('discard', confirmation=plan['confirmation'])
        self.assertFalse(self.approve(plan)['ok'])
        self.fetch.assert_not_called()
        review = self.review()
        self.assertEqual([item['row'] for item in review['rows']], [2, 1])
        self.assertEqual((review['max_tcp_checks'], review['requests']), (2, 1))
        self.assertFalse(self.approve(review)['ok'])
        self.assertFalse(self.approve(review, 'subscription_open')['ok'])
        review = self.review()
        self.assertFalse(self.approve(review, 'subscription_open', confirm_credentials=False)['ok'])
        self.assertEqual(self.fetch.call_count, 2)
        self.start.assert_not_called()

    def test_both_expirations_and_scope_changes_block_the_get(self):
        plan = self.plan()
        with patch.object(time, 'monotonic', return_value=time.monotonic() + 61):
            self.assertEqual(self.approve(plan)['code'], 'stale_review')
        self.fetch.assert_not_called()
        review = self.review()
        with patch.object(time, 'monotonic', return_value=time.monotonic() + 61):
            self.assertEqual(self.approve(review, 'subscription_open')['code'], 'stale_review')
        review = self.review()
        self.app._host_vpn_generation = 1
        self.assertEqual(self.approve(review, 'subscription_open')['code'], 'stale_review')
        review = self.review()
        self.routes.return_value = ('192.0.2.77',)
        self.approve(review, 'subscription_open')
        self.finish()
        self.assertEqual(self.request('status')['code'], 'review_changed')
        review = self.review()
        self.conf.write_text('https://' + fixture._HOST + '/changed')
        self.approve(review, 'subscription_open')
        self.finish()
        self.assertEqual(self.request('status')['code'], 'review_changed')
        review = self.review()
        with patch.object(time, 'time', return_value=time.time() + 301):
            self.approve(review, 'subscription_open')
            self.finish()
        self.assertEqual(self.request('status')['code'], 'review_expired')
        self.assertEqual(self.fetch.call_count, 5)
        self.start.assert_not_called()

    def test_failed_fetch_changed_bytes_and_double_click_do_not_retry(self):
        self.fetch.side_effect = corporate_pac_fetch.DownloadError(fixture._PATH)
        plan = self.plan()
        self.approve(plan)
        self.finish()
        self.assertEqual(self.request('status')['code'], 'subscription_failed')
        self.assertFalse(self.approve(plan)['ok'])
        self.fetch.side_effect = None
        review = self.review()
        self.fetch.return_value += b'\n'
        self.approve(review, 'subscription_open')
        self.assertFalse(self.approve(review, 'subscription_open')['ok'])
        self.finish()
        self.assertEqual(self.request('status')['code'], 'subscription_changed')
        self.assertEqual(self.fetch.call_count, 3)
        self.start.assert_not_called()
        self.probe.assert_not_called()

    def test_cancel_after_fetch_and_changed_settings_restart_offline(self):
        review = self.review()
        self.request('discard', confirmation=review['confirmation'])
        self.assertFalse(self.approve(review, 'subscription_open')['ok'])
        review = self.review()
        for field in (dict(serve='1,2'), dict(seconds=30), dict(fetch_sha256='a'*64),
                      dict(target='other.invalid')):
            updated = self.plan(**field)
            self.assertTrue(updated['fetch_only'])
            self.assertFalse(self.approve(review, 'subscription_open')['ok'])
        self.assertEqual(self.fetch.call_count, 2)
        self.start.assert_not_called()

    def test_cancel_during_either_get(self):
        for action in ('subscription_fetch', 'subscription_open'):
            step = self.plan() if action == 'subscription_fetch' else self.review()
            entered, release = threading.Event(), threading.Event()

            def wait(*args):
                entered.set()
                release.wait(5)
                return fixture._BODY

            self.fetch.side_effect = wait
            started = self.approve(step, action)
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(self.approve(step, action)['code'], 'busy')
                self.assertEqual(self.request('stop', session=started['session'])['state'], 'stopping')
            finally:
                release.set()
            self.finish()
            self.fetch.side_effect = None
            self.assertEqual(self.request('status', claim=started['claim']), dict(ok=True, state='closed'))
            self.assertIsNone(self.panel.review)
        self.assertEqual(self.fetch.call_count, 3)
        self.start.assert_not_called()

    def test_single_row_one_time_password_restricted_results_and_route_change(self):
        before = set(self.home.iterdir())
        started = self.approve(self.review(serve='3'), 'subscription_open')
        for _ in range(100):
            if self.request('status')['state'] != 'checking':
                break
            time.sleep(.02)
        status = self.request('status', claim=started['claim'])
        self.assertEqual(status['active_row'], 3)
        self.assertTrue(status['password'])
        self.assertNotIn('password', self.request('status', claim=started['claim']))
        self.routes.return_value = ('192.0.2.77',)
        self.finish()
        self.assertEqual(self.request('status')['code'], 'network_changed')
        batch = self.request('results')['results']
        self.assertTrue(batch['subscription'])
        self.assertFalse(batch['resume'])
        common = dict(path=str(self.conf), target='owner.invalid', batch=batch['batch'])
        for action, fields in (('android_preview', dict(rows='3')), ('from_row', dict(serve=3, seconds=60)),
                               ('tun_preview', dict(row=3, route_ip='93.184.216.35', platform='macos'))):
            self.assertEqual(self.request(action, **common, **fields)['code'], 'stale_review')
        self.assertEqual(self.fetch.call_count, 2)
        added = set(self.home.iterdir()) - before
        self.assertEqual(len(added), 2)
        self.assertTrue(all(p.name.startswith('.pwb-node-used-') and not p.read_bytes() for p in added))


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING) and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'requires Chrome and pinned Mac cores')
class Desktop(unittest.TestCase):
    setUp = native.NativeClients.setUp
    launch = native.NativeClients.launch

    def test_chrome_two_gets_one_checked_port_and_close(self):
        import httpx
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        ordered.NativePort.peer_fixture(self)
        publisher = fixture.PrivateSubscription.publisher(self)
        body = self.conf.read_bytes()
        pin = hashlib.sha256(body).hexdigest()
        publisher.answers = [(200, body)] * 2
        self.conf.write_text('https://' + fixture._HOST + fixture._PATH)
        PersonalBrowser.setUp(self)
        self.enterContext(patch.object(local_network, 'route_addresses', return_value=('192.0.2.44',)))
        vpn_distribution.install(self.server.app.data, archive=Path(os.environ[native._ARCHIVE]))
        nodes.Commands.attach(self, self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        panel = page.locator('#node-port')

        def button(name):
            return panel.get_by_role('button', name=name, exact=True)

        panel.locator('select').select_option('subscription')
        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill('site.test')
        panel.get_by_label('Subscription hostname').fill(fixture._HOST)
        panel.get_by_label('Expected SHA-256').fill(pin)
        order = panel.get_by_label('Row numbers in priority order')
        order.fill('2,1')
        panel.get_by_label('Lifetime in seconds').fill('60')
        review = button('Review subscription')
        fetch = button('Fetch list for review')
        start = button('Fetch again and open checked port')
        review.click()
        expect(fetch).to_be_disabled()
        consent = panel.get_by_label('I manage the subscription')
        consent.check()
        order.fill('1,3,2')
        expect(fetch).to_be_hidden()
        review.click()
        expect(fetch).to_be_disabled()
        expect(panel).to_contain_text(pin)
        expect(panel).to_contain_text('Order 1 → 3 → 2')
        self.assertEqual(publisher.requests, [])
        consent.check()
        fetch.dblclick()
        expect(start).to_be_disabled(timeout=10000)
        expect(panel).to_contain_text('Up to 3 TCP checks')
        expect(panel.locator('tbody tr').nth(1)).to_contain_text('trojan')
        self.assertEqual(len(publisher.requests), 1)
        self.assertEqual(self.origin.requests, [])
        consent.check()
        start.dblclick()
        status = panel.get_by_role('status')
        expect(status).to_contain_text('Active row 3', timeout=15000)
        self.assertEqual(self.origin.requests, [('site.test', None)])
        port = int(re.search(r'127\.0\.0\.1:(\d+)', status.inner_text())[1])
        button('Show temporary password').click()
        password = panel.locator('code').inner_text()
        proxy = httpx.Proxy(f'http://127.0.0.1:{port}', auth=('workbench', password))
        with httpx.Client(proxy=proxy, trust_env=False, timeout=5,
                          verify=ssl.create_default_context(cafile=self.roots)) as client:
            self.assertEqual(client.head('https://site.test/').status_code, 204)
        page.reload()
        expect(status).to_contain_text('Active row 3')
        expect(order).to_have_value('1,3,2')
        expect(button('Show temporary password')).to_be_hidden()
        for field in ('Full path to your private', 'Subscription hostname', 'Expected SHA-256'):
            expect(panel.get_by_label(field)).to_have_value('')
        stored = page.evaluate('JSON.stringify([localStorage,sessionStorage])')
        for value in (password, nodes._KEY, nodes._USER, fixture._PATH, pin, str(self.conf)):
            self.assertNotIn(value, page.content() + stored)
        button('Close port').click()
        expect(status).to_contain_text('The port is closed.')
        self.assertEqual([(url, h['Host']) for url, h in publisher.requests], [(fixture._PATH, fixture._HOST)] * 2)
        with self.assertRaises(OSError):
            socket.create_connection((native._HOST, port), timeout=1).close()
