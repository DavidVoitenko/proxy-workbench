"""Owner-only Desktop recovery against a temporary home plan and a synthetic Webshare."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import allowlist_desktop as panel
from tests.project import test_allow321 as switch
from tests.proxies.providers import test_allowlist_desktop185 as recovery
from tests.project import test_ipwatch202 as creation
from tests.proxies.providers import test_provider_bind178 as desktop, test_provider_ip175 as home
from tests.project.test_allowlist211 import READ, VERIFY


class Recovery(recovery.Interrupted):
    respond = creation.CreationRecovery.respond

    def third_network(self):
        self.enterContext(patch.object(home.allow, '_ip',
                                      side_effect=lambda ip: ip in (home.OLD, home.NEW, home.OTHER, switch.THIRD)))
        self.snapshot['exclusive_ips'][switch.THIRD] = True
        self.write()
        self.scope = self.post()['scope']
        self.preview['scope'] = self.scope
        with patch.object(home, 'APPROVE', switch.APPROVE):
            self.interrupt()
        self.current = switch.THIRD
        self.sleeps.clear()
        self.body['after_switch'] = switch.VERIFY.strip()

    def lost_add(self, receipt=True):
        def lose(request):
            if request.method == 'POST' and not receipt:
                raise httpx.ReadTimeout('vendor-secret')
            if self.writes and request.method == 'GET':
                raise httpx.ReadError('vendor-secret')

        self.before = lose
        result = self.complete(self.approve())
        self.before = lambda request: None
        self.assertEqual(self.writes, [home.ADD])
        self.addCleanup(self.assertEqual, self.writes, [home.ADD])
        self.requests.clear()
        self.restart()
        self.assertEqual(self.post()['addition'], result['addition'])
        self.assertFalse(self.requests)
        return dict(action='inspect_add', scope=self.scope, addition=result['addition'], confirm=True)


class NetworkTests(Recovery, unittest.TestCase):
    setUp = desktop.BindingTests.setUp

    def test_confirm_only_for_the_saved_move_then_exactly_one_local_debit(self):
        self.third_network()
        self.restart()
        with patch.object(self.vault, 'get', side_effect=AssertionError):
            self.assertEqual(self.post()['removal'], self.body['removal'])
            for bad in (None, True, 1, [], {}):
                self.post(dict(self.body, after_switch=bad), 400)
            for bad in ('', switch.THIRD, 'VERIFY 71 42 79 ' + self.current, switch.VERIFY,
                        'VERIFY 71 42 77 ' + home.OTHER):
                self.assertEqual(self.post(dict(self.body, after_switch=bad))['error'], 'cancelled')
            self.post(dict(self.preview, after_switch=self.body['after_switch']), 400)
            for key in ('apply', 'verify_on_poll', 'resume_polls', 'addition'):
                self.post(dict(self.body, **{key: True}), 400)
            self.assertFalse(self.requests)
        normal = {k: v for k, v in self.body.items() if k != 'after_switch'}
        self.assertEqual(self.post(normal)['error'], 'authorization_changed')
        self.assertEqual(self.requests, READ)
        self.requests.clear()
        result = self.post(self.body)
        self.assertEqual((result['state'], result['record'], result['remaining']), ('verified', '77', 1))
        self.assertEqual((result['owner'], result['observed']), (home.NEW, switch.THIRD))
        self.assertIs(result['authorized_here'], False)
        self.assertFalse(result['running'])
        self.assertIsNone(self.service.worker)
        self.assertIsNone(self.service.preview)
        self.assertEqual(json.loads(self.state.read_bytes())['ids'], [42, 77])
        self.assertNotIn(switch.THIRD, self.state.read_text())
        self.assertEqual(self.post(self.body)['error'], 'no_pending_removal')
        self.assertEqual(self.requests, VERIFY)
        self.restart()
        self.assertNotIn('authorized_here', self.post())
        self.assertNotIn('saved_polls', self.post())
        self.assertEqual(self.post(self.preview)['phrases'], switch.APPROVE.replace('42 2', '77 1').splitlines())

    def test_reject_destination_wrong_network_or_drift_on_last_read(self):
        self.third_network()
        self.assertEqual(self.post(dict(self.body, after_switch='VERIFY 71 42 77 ' + home.NEW))['error'],
                         'ip_changed')
        self.requests.clear()

        def change(request):
            if len(self.requests) == 4:
                self.current = home.OLD

        self.before = change
        self.assertEqual(self.post(self.body)['error'], 'state_changed')
        self.assertEqual(self.state.read_bytes(), self.pending)
        self.assertEqual(self.requests, VERIFY)
        self.assertEqual(self.post(self.body)['error'], 'authorization_changed')
        self.assertEqual(self.post(dict(self.body, after_switch='VERIFY 71 42 77 ' + home.OLD))['state'],
                         'verified')

    def test_retry_pins_choice_and_does_not_restart_monitoring(self):
        self.third_network()
        self.restart()
        self.body.update(retry_reads=2, interval=60)

        def drop(request):
            if len(self.requests) == 4:
                raise httpx.ReadTimeout('vendor-secret')

        self.before = drop
        self.after = lambda: setattr(self, 'current', home.OLD)
        with patch.object(panel._DesktopPlan, 'wait_retry', side_effect=self.wait):
            for expected, sequence in [('authorization_changed', READ), ('verified', VERIFY)]:
                self.current = switch.THIRD
                self.requests.clear()
                self.assertTrue(self.post(self.body)['started'])
                self.service.worker.join(5)
                self.assertFalse(self.service.worker.is_alive())
                result = self.post()
                self.assertEqual(result.get('error', result['state']), expected)
                self.assertEqual(self.requests, VERIFY[:4] + sequence)
                self.assertFalse(result['running'])
                if expected != 'verified':
                    self.assertEqual(self.state.read_bytes(), self.pending)
                self.after = lambda: None
        self.assertIs(result['authorized_here'], False)
        self.assertEqual(self.sleeps, [60, 60])

    def test_wait_survives_restart_but_chosen_ip_does_not(self):
        self.third_network()
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '900'})
        self.assertEqual(self.post(self.body)['wait_seconds'], 900)
        self.restart()
        self.now += 60
        self.assertNotIn('removal', self.post())
        self.assertEqual(self.post(self.body)['wait_seconds'], 840)
        self.assertEqual(self.requests, READ[:1])
        self.assertNotIn(switch.THIRD, self.state.read_text())
        self.now += 841
        self.before = lambda request: None
        self.assertEqual(self.post()['removal'], self.body['removal'])
        self.assertEqual(self.post({k: v for k, v in self.body.items() if k != 'after_switch'})['error'],
                         'authorization_changed')
        self.assertEqual(self.post(self.body)['state'], 'verified')

    def test_lost_add_is_diagnostic_only_even_when_the_target_appears(self):
        body = self.lost_add(receipt=False)
        self.post(dict(body, after_switch=switch.VERIFY), 400)
        self.post(dict(body, apply=True), 400)
        self.assertEqual(self.post(dict(body, addition='0' * 64))['error'], 'state_changed')
        self.assertFalse(self.requests)
        self.assertEqual(self.post(body)['error'], 'add_not_observed')
        self.rows.append(dict(home.row(77, home.NEW), created_at=home.NOW))
        self.assertEqual(self.post(body)['error'], 'add_unproven')
        self.assertTrue(all(method == 'GET' for method, _ in self.requests))
        self.assertNotIn('removal', self.post())
        self.assertEqual(self.post(self.preview)['error'], 'sync_already_claimed')

    def test_add_receipt_requires_same_ip_claim_and_exact_list_after_backoff(self):
        body = self.lost_add()
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '900'})
        self.assertEqual(self.post(body)['wait_seconds'], 900)
        self.restart()
        self.assertNotIn('addition', self.post())
        self.now += 901
        self.before = lambda request: None
        self.current = home.OLD
        self.assertEqual(self.post(body)['error'], 'ip_changed')
        self.current = home.NEW
        with patch.dict(self.rows[0], last_used_at=home.NOW):
            self.assertEqual(self.post(body)['error'], 'state_changed')
        self.assertEqual(self.post(body), dict(previous='42', replacement='77', observed=home.NEW))
        marker, = self.path.parent.glob('*.sync.json')
        marker.write_text('{}')
        self.requests.clear()
        self.assertNotIn('addition', self.post())
        self.assertEqual(self.post(body)['error'], 'invalid_home_state')
        self.assertFalse(self.requests)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class NetworkBrowser(Recovery, unittest.TestCase):
    def setUp(self):
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        desktop.configure(self)
        self.service = self.server.app.home_maintenance
        self.scope = self.post()['scope']
        self.preview = dict(action='preview', interval=60, scope=self.scope, confirm=True)

    def open_panel(self):
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Providers · Webshare').click()
        area.get_by_role('button', name='Webshare home IP authorization').click()
        return area

    def test_switch_after_desktop_restart_confirm_and_read_only(self):
        from playwright.sync_api import expect
        from proxy_workbench.web.app import App

        self.third_network()
        url = self.page.url
        self.page.goto('about:blank')
        self.server.app.close()
        self.server.server.app = App(self.home, execute_jobs=False)
        self.server.app._gui_port = self.server.server.server_port
        self.server.app.personal._factory = lambda: self.vault
        self.server.app.personal.schedule.background = False
        self.server.app.personal.sync.start()
        self.page.goto(url)
        area = self.open_panel()
        select = area.get_by_label('Current network after a switch')
        verify = area.get_by_role('button', name='Verify interrupted move')
        expect(select).to_have_value('')
        select.select_option(switch.THIRD)
        expect(verify).to_be_disabled()
        phrase = switch.VERIFY.strip()
        area.get_by_label(phrase).fill(phrase)
        select.select_option(home.OLD)
        expect(verify).to_be_disabled()
        select.select_option(switch.THIRD)
        expect(area.get_by_label(phrase)).to_have_value('')
        area.get_by_label(phrase).fill(phrase)
        dialogs = []
        self.page.once('dialog', lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
        verify.click()
        self.assertIn(switch.THIRD, dialogs[0])
        self.assertFalse(self.requests)
        self.page.once('dialog', lambda dialog: dialog.accept())
        verify.click()
        expect(area).to_contain_text('Access stays at the destination.')
        expect(area).to_contain_text('Authorization 77 · moves left 1')
        expect(area).to_contain_text('Authorized IP ' + home.NEW + ' · public IP ' + switch.THIRD)
        expect(verify).to_have_count(0)
        expect(area.get_by_role('button', name='Check with Webshare')).to_be_visible()
        self.assertEqual(self.requests, VERIFY)
        self.assertIsNone(self.server.app.home_maintenance.worker)

    def test_saved_addition_has_separate_get_check(self):
        from playwright.sync_api import expect

        self.lost_add()
        area = self.open_panel()
        check = area.get_by_role('button', name='Check interrupted addition')
        expect(check).to_be_visible()
        expect(area.get_by_role('button', name='Verify interrupted move')).to_have_count(0)
        self.assertFalse(self.requests)
        self.page.once('dialog', lambda dialog: dialog.accept())
        check.click()
        expect(area).to_contain_text('Both IDs are present, 42 and 77 (' + home.NEW + ')')
        self.assertEqual(self.requests, READ + [('GET', home.AUTH + id_ + '/') for id_ in ('77', '42')] + READ)
        expect(area.get_by_role('button', name='Check with Webshare')).to_have_count(0)
