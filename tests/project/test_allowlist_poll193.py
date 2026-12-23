"""Approved home moves with a lost DELETE or final GET, entirely offline."""
import json
import os
import unittest

import httpx

from tests.proxies.providers import test_provider_bind178 as desktop, test_provider_ip175 as home


VERIFY = '--verify-on-poll'
APPROVE = home.APPROVE.rstrip() + ' VERIFY\n'
RESUME = home.RESUME.rstrip() + ' VERIFY\n'


class LostRemoval:
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait

    def lose_reply(self, request):
        if (request.method, request.url.path) == home.REMOVE:
            self.rows.pop(1)
            raise httpx.ReadTimeout('vendor-secret')

    def state(self):
        path, = self.path.parent.glob('*.home.json')
        return json.loads(path.read_bytes())


class ScheduledTests(LostRemoval, unittest.TestCase):
    setUp = home.HomeTests.setUp
    invoke = home.HomeTests.invoke

    def test_explicit_run_and_phrase_required(self):
        for args in (dict(apply=False), dict(mode='--sync-ip'), dict(mode='--reconcile-ip', apply=False)):
            self.assertEqual(self.invoke(VERIFY, **args)[1]['error'], 'invalid_arguments')
        self.assertEqual(self.invoke(VERIFY, VERIFY)[1]['error'], 'invalid_arguments')
        self.assertFalse(self.requests)
        self.assertEqual(self.invoke(VERIFY)[1]['error'], 'cancelled')
        self.assertEqual(self.invoke(phrase=APPROVE)[1]['error'], 'cancelled')
        self.assertFalse(self.writes)

    def test_verify_next_poll_and_return_only_after_two_fresh_matches(self):
        self.before = self.lose_reply

        def switch():
            if len(self.sleeps) == 2:
                self.assertEqual(self.state()['pending']['id'], 77)
            if len(self.sleeps) == 3:
                self.assertEqual(self.state()['ids'], [42, 77])
                self.assertEqual(len(self.requests[self.requests.index(home.REMOVE) + 1:]), 7)
                self.current = home.OLD
            if len(self.sleeps) == 4:
                self.assertEqual(self.writes, [home.ADD, home.REMOVE])

        self.after = switch
        self.assertEqual(self.invoke(VERIFY, checks=8, phrase=APPROVE),
                         (0, dict(state='verified', remaining=0, reconciled=1)))
        self.assertEqual(self.sleeps, [60] * 4)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE, home.ADD, ('DELETE', home.AUTH + '77/')])
        self.assertEqual(self.state()['ids'], [42, 77, 78])

    def test_last_poll_lost_final_get_then_restart_requires_updated_approval(self):
        def lose(request):
            if self.writes == [home.ADD, home.REMOVE] and request.method == 'GET':
                raise httpx.ReadError(home.KEY)

        self.before = lose
        code, result = self.invoke(VERIFY, phrase=APPROVE)
        self.assertEqual((code, result['state']), (3, 'removal_unconfirmed'))
        self.assertEqual(self.sleeps, [60])
        self.requests.clear()
        self.before = lambda request: None
        self.after = lambda: setattr(self, 'current', home.OLD)
        code, result = self.invoke(VERIFY, checks=4, phrase=APPROVE)
        self.assertEqual((code, result['error'], result['reconciled']), (2, 'cancelled', 1))
        self.assertEqual(self.state()['ids'], [42, 77])
        self.assertTrue(all(method == 'GET' for method, _ in self.requests))
        self.assertEqual(self.invoke(VERIFY, phrase=RESUME), (0, dict(state='verified', remaining=0)))

    def test_restart_final_move_has_no_write_no_confirmation_and_no_second_count(self):
        self.write(max_moves=1)
        self.before = self.lose_reply
        self.assertEqual(self.invoke(phrase=home.APPROVE.replace('42 2', '42 1'))[0], 3)
        self.requests.clear()
        self.assertEqual(self.invoke(VERIFY, phrase='', checks=1),
                         (0, dict(state='verified', remaining=0, reconciled=1)))
        self.assertEqual(self.invoke(VERIFY)[1]['error'], 'move_limit')
        self.assertEqual([method for method, _ in self.requests], ['GET'] * 7)

    def test_old_record_still_there_stops_even_with_extra_polls(self):
        def lose(request):
            if request.method == 'DELETE':
                raise httpx.ReadTimeout('vendor-secret')

        self.before = lose
        code, result = self.invoke(VERIFY, phrase=APPROVE, checks=10)
        self.assertEqual((code, result['state'], result['error']), (3, 'removal_unconfirmed', 'state_changed'))
        self.assertEqual(self.state()['ids'], [42])
        self.assertEqual(self.sleeps, [60, 60])
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_lost_add_never_arms_recovery(self):
        def lose(request):
            if request.method == 'POST':
                raise httpx.ReadError(home.KEY)

        self.before = lose
        self.assertEqual(self.invoke(VERIFY, phrase=APPROVE, checks=5)[1]['state'], 'add_unconfirmed')
        self.assertEqual(self.invoke(VERIFY, phrase=APPROVE)[1]['error'], 'sync_already_claimed')
        self.assertEqual(self.writes, [home.ADD])
        self.assertEqual(self.sleeps, [60])

    def test_changed_marker_before_next_poll_blocks_all_reads(self):
        self.before = self.lose_reply

        def edit():
            if len(self.sleeps) == 2:
                marker, = self.path.parent.glob('*.sync.json')
                marker.write_bytes(b'{}')

        self.after = edit
        code, result = self.invoke(VERIFY, phrase=APPROVE, checks=4)
        self.assertEqual((code, result['error']), (3, 'draft_changed'))
        self.assertEqual(self.requests[-1], home.REMOVE)
        self.assertEqual(self.state()['ids'], [42])

    def test_revocation_on_last_read_prevents_resume(self):
        def revoke(request):
            if home.REMOVE in self.requests and len(self.requests) == self.requests.index(home.REMOVE) + 8:
                self.invoke(mode='--revoke-ip', apply=False)
            return self.lose_reply(request)

        self.before = revoke
        code, result = self.invoke(VERIFY, phrase=APPROVE, checks=5)
        self.assertEqual((code, result['error']), (3, 'revoked'))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.assertEqual(self.state()['ids'], [42])

    def test_verification_backoff_survives_restart(self):
        def limited(request):
            if len(self.sleeps) == 2:
                return httpx.Response(429, headers={'Retry-After': '900'})
            return self.lose_reply(request)

        self.before = limited
        self.assertEqual(self.invoke(VERIFY, phrase=APPROVE, checks=5)[1]['wait_seconds'], 900)
        self.now += 60
        self.requests.clear()
        self.assertEqual(self.invoke(VERIFY, phrase='')[1]['wait_seconds'], 840)
        self.assertFalse(self.requests)
        self.now += 841
        self.before = lambda request: None
        self.assertEqual(self.invoke(VERIFY, checks=1, phrase='')[1]['reconciled'], 1)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])


class DesktopTests(LostRemoval, unittest.TestCase):
    setUp = desktop.BindingTests.setUp
    post = desktop.BindingTests.post
    complete = desktop.BindingTests.complete

    def approve(self):
        data = self.post(dict(self.preview, verify_on_poll=True))
        self.assertEqual(data['phrases'], APPROVE.splitlines())
        return dict(action='apply', ticket=data['ticket'], ips=data['phrases'][0],
                    maintain=data['phrases'][1], confirm=True)

    def test_wait_visible_then_verified_and_return(self):
        self.post(dict(self.preview, verify_on_poll=1), 400)
        self.assertEqual(self.post(dict(self.approve(), maintain=home.APPROVE.splitlines()[1]))['error'],
                         'cancelled')
        self.before = self.lose_reply
        statuses = []

        def observe():
            statuses.append(self.post())
            if len(statuses) == 3:
                self.current = home.OLD

        self.after = observe
        result = self.complete(self.approve())
        self.assertEqual([s['state'] for s in statuses], ['pending', 'removal_unconfirmed', 'verified', 'pending'])
        self.assertNotIn('record', statuses[1])
        self.assertEqual(statuses[2]['record'], '77')
        self.assertEqual((result['blocked'], result['reconciled']), ('move_limit', 1))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE, home.ADD, ('DELETE', home.AUTH + '77/')])

    def test_pause_between_verification_reads_prevents_commit(self):
        def pause(request):
            if len(self.sleeps) == 2:
                self.post(dict(action='pause', scope=self.scope, confirm=True))
            return self.lose_reply(request)

        self.before = pause
        result = self.complete(self.approve())
        self.assertEqual(result['error'], 'paused')
        self.assertIn('removal', result)
        self.assertEqual(len(self.requests[self.requests.index(home.REMOVE) + 1:]), 1)
        self.assertEqual(self.state()['ids'], [42])
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class DesktopBrowser(LostRemoval, unittest.TestCase):
    def test_select_verify_then_complete_only_by_get(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        desktop.configure(self)
        self.write(max_moves=1)
        self.before = self.lose_reply
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Providers · Webshare').click()
        area.get_by_role('button', name='Webshare home IP authorization').click()
        area.get_by_label('Seconds between checks').fill('60')
        verify = area.get_by_role('checkbox', name='Verify interrupted move')
        expect(verify).not_to_be_checked()
        verify.check()
        preview = area.get_by_role('button', name='Check with Webshare')
        preview.click()
        start = area.get_by_role('button', name='Start approved moves')
        expect(start).to_be_disabled()
        verify.uncheck()
        expect(start).to_have_count(0)
        verify.check()
        preview.click()
        for phrase in APPROVE.replace('42 2', '42 1').splitlines():
            area.get_by_label(phrase, exact=True).fill(phrase)
        self.server.app.home_maintenance.preview[1].stop.wait = self.wait
        start.click()
        expect(area).to_contain_text('Move verified.')
        expect(area).to_contain_text('Authorization 77 · moves left 0')
        self.assertEqual(self.sleeps, [60, 60])
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.assertEqual([method for method, _ in self.requests[-7:]], ['GET'] * 7)
