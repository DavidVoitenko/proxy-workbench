"""Desktop and CLI share partial observations, never consent or a pending write."""
import os
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.providers import test_allowlist_desktop185 as recovery
from tests.project import test_allowlist_poll193 as poll
from tests.proxies.providers import test_provider_bind178 as desktop, test_provider_ip175 as home
from tests.project import test_provider223 as cli


class PanelTests(poll.LostRemoval, unittest.TestCase):
    setUp = desktop.BindingTests.setUp
    post = desktop.BindingTests.post
    complete = desktop.BindingTests.complete
    restart = recovery.Interrupted.restart
    invoke = home.HomeTests.invoke
    run_polls = cli.ResumePollTests.run_polls

    def options(self, **changes):
        return dict(self.preview, stable_polls=3, resume_polls=True, **changes)

    def approve(self, count=0, verify=False):
        data = self.post(self.options(verify_on_poll=verify))
        self.assertEqual(data.get('resume_count'), count, data)
        phrase = home.APPROVE.rstrip() + f' STABLE 3 RESUME {count}' + (' VERIFY' if verify else '')
        self.assertEqual(data['phrases'], phrase.splitlines())
        return dict(action='apply', ticket=data['ticket'], ips=data['phrases'][0],
                    maintain=data['phrases'][1], confirm=True)

    def pause(self):
        self.post(dict(action='pause', confirm=True, scope=self.scope))

    def test_strict_opt_in_and_no_reuse_of_consent(self):
        for bad in (1, 'yes', None, {}, []):
            self.post(dict(self.preview, stable_polls=3, resume_polls=bad), 400)
        self.post(dict(self.preview, resume_polls=True), 400)
        self.assertFalse(self.requests)
        body = self.approve()
        self.post(dict(body, resume_polls=True), 400)
        self.assertEqual(self.post(dict(body, maintain=body['maintain'][:-9]))['error'], 'cancelled')
        self.assertEqual(self.post(body)['error'], 'review_expired')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.after = self.pause
        saved = self.complete(self.approve())['saved_polls']
        self.assertEqual(saved, dict(matches=1, required=3, interval=60, verify=False))
        self.restart()
        with patch.object(self.vault, 'get', side_effect=AssertionError):
            self.assertEqual(self.post()['saved_polls'], saved)
            self.assertEqual(self.post(body)['error'], 'review_expired')
            for change in (dict(interval=80), dict(stable_polls=4), dict(verify_on_poll=True)):
                self.assertEqual(self.post(dict(self.options(), **change))['error'], 'poll_settings_changed')
            self.now -= 32
            self.assertEqual(self.post(self.options()), dict(error='poll_wait', wait_seconds=32))
            self.now -= 29
            self.assertEqual(self.post(self.options())['error'], 'clock_changed')
        self.assertFalse(self.writes)

    def test_cli_to_desktop_rechecks_before_write_and_consumes_once(self):
        self.assertEqual(self.run_polls(checks=2)[1]['matches'], 2)
        before = self.state()
        self.now += 60
        wrong = self.approve(2)
        self.assertEqual(self.post(dict(wrong, maintain=wrong['maintain'][:-1] + '1'))['error'], 'cancelled')
        self.assertEqual(self.state(), before)
        self.assertFalse(self.writes)
        body = self.approve(2)
        self.requests.clear()
        self.after = self.pause
        result = self.complete(body)
        self.assertNotIn('saved_polls', result)
        self.assertEqual(result['remaining'], 1)
        reads = [('GET', p) for p in (home.fixture.PLAN, home.AUTH, home.AUTH + 'whatsmyip/')]
        self.assertEqual(self.requests[:8], reads + [('GET', home.AUTH + '42/')] + reads + [home.ADD])
        self.assertEqual(self.post(body)['error'], 'review_expired')
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_desktop_to_cli_and_lost_removal_cannot_repeat(self):
        self.after = lambda: self.pause() if len(self.sleeps) == 2 else None
        saved = self.complete(self.approve(verify=True))['saved_polls']
        self.assertEqual(saved, dict(matches=2, required=3, interval=60, verify=True))
        self.before = self.lose_reply
        self.assertEqual(self.run_polls(2, verify=True)[1]['state'], 'removal_unconfirmed')
        self.restart()
        self.assertIn('removal', self.post())
        self.assertNotIn('polls', self.state())
        self.assertEqual(self.post(self.options(verify_on_poll=True))['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_rate_limit_and_failed_observation_clear_saved_matches(self):
        self.run_polls(checks=2)
        self.now += 60
        self.before = lambda req: httpx.Response(429, headers={'Retry-After': '600'})
        self.assertEqual(self.post(self.options())['wait_seconds'], 600)
        self.restart()
        self.now += 100
        self.assertEqual(self.post(self.options())['wait_seconds'], 500)
        self.assertNotIn('polls', self.state())
        self.before = lambda req: None
        self.now += 501
        self.run_polls(checks=2)
        self.now += 60
        with patch.dict(self.rows[0], last_used_at=home.NOW):
            self.assertEqual(self.post(self.options())['error'], 'state_changed')
        self.assertNotIn('polls', self.state())
        self.assertFalse(self.writes)

    def test_expired_gap_after_review_and_drift_at_final_check(self):
        self.run_polls(checks=2)
        self.now += 60
        body = self.approve(2)
        self.now += 61
        self.assertEqual(self.complete(body)['error'], 'review_expired')
        self.assertNotIn('polls', self.state())
        self.run_polls(checks=2)
        self.now += 60
        body = self.approve(2)

        def drift(request):
            if request.url.path == home.AUTH + '42/':
                self.current = home.OLD

        self.before = drift
        self.assertEqual(self.complete(body)['error'], 'ip_changed')
        self.assertFalse(self.writes)

    def test_plain_start_forgets_and_changed_saved_state_blocks_approval(self):
        self.run_polls()
        self.now += 60
        body = self.approve(1)
        self.assertEqual(self.run_polls(1)[1]['matches'], 2)
        self.assertEqual(self.post(body)['error'], 'draft_changed')
        self.after = self.pause
        self.assertNotIn('saved_polls', self.complete(desktop.BindingTests.approve(self)))
        self.assertNotIn('polls', self.state())
        self.assertFalse(self.writes)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class ResumeBrowser(poll.LostRemoval, unittest.TestCase):
    def test_pause_restart_reconfirm_and_complete(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        desktop.configure(self)
        self.write(max_moves=1)
        self.service = self.server.app.home_maintenance
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Providers · Webshare').click()
        area.get_by_role('button', name='Webshare home IP authorization').click()
        interval = area.get_by_label('Seconds between checks')
        count = area.get_by_label('Consecutive matching checks before each move')
        resume = area.get_by_role('checkbox', name='Keep matching checks')
        preview = area.get_by_role('button', name='Check with Webshare')
        start = area.get_by_role('button', name='Start approved moves')
        interval.fill('60')
        expect(resume).to_be_disabled()
        count.select_option('3')
        expect(resume).not_to_be_checked()
        resume.check()
        preview.click()
        expect(start).to_be_disabled()
        resume.uncheck()
        expect(start).to_have_count(0)

        def confirm(matches):
            resume.check()
            preview.click()
            expect(area).to_contain_text(f'Earlier matches to reuse · {matches}')
            expect(start).to_be_disabled()
            phrase = home.APPROVE.replace('42 2', '42 1').rstrip() + f' STABLE 3 RESUME {matches}'
            for line in phrase.splitlines():
                area.get_by_label(line, exact=True).fill(line)

        confirm(0)
        stop = self.service.preview[1].stop
        wait = stop.wait

        def step(seconds):
            if self.sleeps:
                return wait(15)
            self.wait(seconds)

        stop.wait = step
        start.click()
        expect(area).to_contain_text('Consecutive matches for a new IP · 2 of 3')
        area.get_by_role('button', name='Pause moves').click()
        expect(area).to_contain_text('Saved matches · 2 of 3', timeout=8000)
        # Keep the loopback port and fake system vault, restart the whole app.
        from proxy_workbench.web.app import App

        url = self.page.url
        self.page.goto('about:blank')
        self.server.app.close()
        self.server.server.app = App(self.home, execute_jobs=False)
        self.server.app._gui_port = self.server.server.server_port
        self.server.app.personal._factory = lambda: self.vault
        self.server.app.personal.schedule.background = False
        self.server.app.personal.sync.start()
        self.page.goto(url)
        area.get_by_role('button', name='Providers · Webshare').click()
        area.get_by_role('button', name='Webshare home IP authorization').click()
        expect(area).to_contain_text('Saved matches · 2 of 3')
        expect(interval).to_have_value('60')
        expect(count).to_have_value('3')
        expect(resume).not_to_be_checked()
        before = list(self.requests)
        resume.check()
        preview.click()
        expect(area).to_contain_text('Wait 60 s')
        self.assertEqual(self.requests, before)
        self.now += 60
        confirm(2)
        self.assertFalse(self.writes)
        start.click()
        expect(area).to_contain_text('Authorization 77 · moves left 0')
        expect(area).to_contain_text('Move verified.')
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
