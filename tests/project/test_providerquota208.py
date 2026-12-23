"""Desktop stable readings with loopback only, disposable home and fake Webshare."""
import os
import threading
import unittest

import httpx

from tests.proxies.providers import test_allowlist_desktop185 as recovery
from tests.project import test_allowlist_poll193 as poll
from tests.proxies.providers import test_provider_bind178 as desktop, test_provider_ip175 as home


class StableDesktop(poll.LostRemoval, unittest.TestCase):
    setUp = desktop.BindingTests.setUp
    post = desktop.BindingTests.post
    complete = desktop.BindingTests.complete
    restart = recovery.Interrupted.restart

    def approve(self, count=3, verify=False, phrase=home.APPROVE):
        data = self.post(dict(self.preview, stable_polls=count, verify_on_poll=verify))
        self.assertEqual(data['required'], count)
        expected = phrase.rstrip() + f' STABLE {count}' + (' VERIFY' if verify else '')
        self.assertEqual(data['phrases'], expected.splitlines())
        return dict(action='apply', ticket=data['ticket'], ips=data['phrases'][0],
                    maintain=data['phrases'][1], confirm=True)

    def test_strict_preview_only_option_and_single_use_approval(self):
        for value in (None, True, 2, 11, 3.0, '3', [3]):
            self.post(dict(self.preview, stable_polls=value), 400)
        self.assertFalse(self.requests)
        first = self.approve(10)
        current = self.approve(3)
        self.assertEqual(self.post(first)['error'], 'review_expired')
        self.post(dict(current, stable_polls=3), 400)
        self.assertEqual(self.post(dict(current, maintain=first['maintain']))['error'], 'cancelled')
        self.assertEqual(self.post(current)['error'], 'review_expired')
        self.assertEqual(self.post(self.preview)['phrases'], home.APPROVE.splitlines())
        current = self.approve()
        self.now += 120
        self.assertEqual(self.post(current)['error'], 'review_expired')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertFalse(self.writes)

    def test_flap_recovery_and_return_need_separate_series(self):
        self.before = self.lose_reply
        original = self.path.read_bytes()
        statuses = []

        def observe():
            status = self.post()
            statuses.append((status['state'], status['matches'], status['required'], status['remaining']))
            if len(statuses) in (2, 7):
                self.current = home.OLD
            elif len(statuses) == 3:
                self.current = home.NEW

        self.after = observe
        result = self.complete(self.approve(verify=True))
        self.assertEqual(statuses, [
            ('pending', 1, 3, 2), ('pending', 2, 3, 2), ('monitoring', 0, 3, 2),
            ('pending', 1, 3, 2), ('pending', 2, 3, 2), ('removal_unconfirmed', 0, 3, 2),
            ('verified', 0, 3, 1), ('pending', 1, 3, 1), ('pending', 2, 3, 1)])
        self.assertEqual(self.writes, [home.ADD, home.REMOVE, home.ADD, ('DELETE', home.AUTH + '77/')])
        self.assertEqual(self.sleeps, [60] * 9)
        self.assertEqual((result['blocked'], result['remaining'], result['reconciled']), ('move_limit', 0, 1))
        self.assertEqual(self.post(dict(self.preview, stable_polls=10))['error'], 'move_limit')
        self.assertEqual(self.path.read_bytes(), original)

    def test_first_poll_must_match_preview_and_unlisted_ip_always_stops(self):
        start = self.approve()
        self.current = home.OLD
        self.assertEqual(self.complete(start)['error'], 'state_changed')
        self.current = home.OTHER
        self.assertEqual(self.post(dict(self.preview, stable_polls=3))['error'], 'ip_changed')
        self.current = home.NEW
        self.after = lambda: setattr(self, 'current', home.OTHER)
        self.assertEqual(self.complete(self.approve())['error'], 'ip_changed')
        self.current = home.NEW
        self.after = lambda: setattr(self, 'current', home.OLD)
        self.assertEqual(self.complete(desktop.BindingTests.approve(self))['error'], 'state_changed')
        self.assertFalse(self.writes)

    def test_restart_obeys_wait_and_expiry_and_never_resumes_a_count(self):
        def limit(request):
            if len(self.sleeps) == 2:
                return httpx.Response(429, headers={'Retry-After': '900'})

        self.before = limit
        self.assertEqual(self.complete(self.approve())['wait_seconds'], 900)
        self.restart()
        self.before = lambda request: None
        self.now += 100
        self.requests.clear()
        self.assertEqual(self.post(dict(self.preview, stable_polls=3))['wait_seconds'], 800)
        self.assertFalse(self.requests)
        self.now += 801
        counts = []

        def observe():
            counts.append(self.post()['matches'])
            if len(counts) == 2:
                self.now += 7 * 86400

        self.after = observe
        self.assertEqual(self.complete(self.approve())['blocked'], 'stale_snapshot')
        self.assertEqual(counts, [1, 2])
        self.assertFalse(self.writes)

    def test_manual_recovery_needs_new_approval_and_never_repeats_a_write(self):
        self.before = self.lose_reply
        start = self.approve()
        interrupted = self.complete(start)
        self.restart()
        self.requests.clear()
        self.before = lambda request: None
        body = dict(action='reconcile', confirm=True, removal=interrupted['removal'], scope=self.scope)
        self.assertEqual(self.post(body)['remaining'], 1)
        self.assertEqual(self.post(body)['error'], 'no_pending_removal')
        self.assertEqual(self.post(start)['error'], 'review_expired')
        self.assertEqual([method for method, _ in self.requests], ['GET'] * 7)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.current = home.OLD
        self.assertEqual(self.post(self.preview)['phrases'], home.RESUME.splitlines())
        self.sleeps.clear()
        self.assertEqual(self.complete(self.approve(phrase=home.RESUME))['remaining'], 0)
        self.assertEqual(self.sleeps, [60, 60])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class StableBrowser(poll.LostRemoval, unittest.TestCase):
    def test_select_confirm_see_progress_then_finish(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        desktop.configure(self)
        self.write(max_moves=1)
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Providers · Webshare').click()
        area.get_by_role('button', name='Webshare home IP authorization').click()
        area.get_by_label('Seconds between checks').fill('60')
        count = area.get_by_label('Consecutive matching checks before each move')
        expect(count).to_have_value('2')
        count.select_option('10')
        preview = area.get_by_role('button', name='Check with Webshare')
        preview.click()
        start = area.get_by_role('button', name='Start approved moves')
        expect(start).to_be_disabled()
        expect(area).to_contain_text('After 10 consecutive matches')
        count.select_option('3')
        expect(start).to_have_count(0)
        area.get_by_role('checkbox', name='Verify interrupted move').check()
        preview.click()
        phrase = home.APPROVE.replace('42 2', '42 1').rstrip() + ' STABLE 3 VERIFY'
        for line in phrase.splitlines():
            area.get_by_label(line, exact=True).fill(line)

        service = self.server.app.home_maintenance
        release = threading.Event()
        self.addCleanup(release.set)

        def step(seconds):
            self.wait(seconds)
            if len(self.sleeps) == 2:
                self.assertTrue(release.wait(15))

        service.preview[1].stop.wait = step
        start.click()
        expect(area).to_contain_text('Consecutive matches for a new IP · 2 of 3')
        self.assertFalse(self.writes)
        release.set()
        service.worker.join(timeout=5)
        area.get_by_role('button', name='Refresh', exact=True).click()
        expect(area).to_contain_text('Authorization 77 · moves left 0')
        expect(area).to_contain_text('Move verified.')
        self.assertEqual(self.sleeps, [60, 60])
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
