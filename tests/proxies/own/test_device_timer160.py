"""A short owner-confirmed recheck window must never outlive its device."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.vpn.sharing import grants as vpn_grants
from tests.proxies.own import test_schedule177 as recovery
from tests.base import test_vpn_schedule159 as devices
from tests.vpn import test_vpn_wake_restore as fixture


class DeviceTimer(unittest.TestCase):
    setUp = devices.DeviceSchedule.setUp
    post = devices.DeviceSchedule.post
    report = devices.DeviceSchedule.report

    def begin(self):
        plan = dict(self.plan, interval_min=10, device_only=True)
        return self.post(dict(self.start, plan=plan)).json()['created']

    def test_owner_consent_and_no_change_to_ordinary_schedule_limit(self):
        for body in (dict(self.plan, interval_min=10), dict(self.plan, interval_min=15, device_only=True),
                     dict(self.plan, interval_min=10, device_only=1)):
            self.post(dict(self.start, plan=body), 400)
        with self.assertRaises(personal.PersonalError):
            self.schedule.action(dict(self.plan, action='create', confirm=True, interval_min=10,
                                      ids=[self.originals[0]['id']]))
        self.assertFalse(self.schedule.plans)
        identifier = self.begin()
        plan = self.schedule.plans[identifier]
        self.assertEqual(plan['interval_min'], 10)
        self.assertEqual(set(plan['ids']), {i['id'] for i in self.originals})
        self.assertAlmostEqual(plan['next_at'] - self.now, 480, delta=1)
        self.assertEqual([row['plans'][0]['result'] for row in self.report()['exits']], ['before', 'before'])
        self.assertIsNone(self.desk.worker)
        self.post(dict(action='revoke', id=self.grant['id'], confirm=True))
        self.now += 600
        self.assertIsNone(self.schedule.action({'action': 'run-due'})['started'])
        self.assertNotIn(identifier, self.schedule.plans)

    def test_revocation_from_another_process_blocks_dispatch(self):
        identifier = self.begin()
        vpn_grants.GrantStore(self.desk.path.parent, clock=self.schedule.clock).revoke(self.grant['id'])
        self.now += 482
        self.assertIsNone(self.schedule.action({'action': 'run-due'})['started'])
        self.assertIsNone(self.desk.worker)
        self.assertEqual(self.schedule.plans[identifier]['state'], 'paused')

    def test_clock_change_cannot_extend_access(self):
        self.elapsed = 100
        self.schedule.monotonic = lambda: self.elapsed
        identifier = self.begin()
        self.now += 601
        self.assertIsNone(self.schedule.action({'action': 'run-due'})['started'])
        self.elapsed += 3600
        self.now -= 600
        self.assertIsNone(self.schedule.action({'action': 'run-due'})['started'])
        self.assertNotIn(identifier, self.schedule.plans)
        self.assertIsNone(self.desk.worker)

    def test_profile_requirement_and_stale_review_refuse_an_early_timer(self):
        new = self.desk.handle('profile-save', dict(storage='session', name='long', target=recovery.SITE,
                                                   interval_min=11))['profiles']
        profile = next(p for p in new if p['id'] == self.profile['id'])
        plan = dict(self.plan, interval_min=10, device_only=True)
        self.post(dict(self.start, plan=plan, spec=profile['spec']), 400)
        self.assertFalse(self.schedule.plans)


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class DeviceFile(unittest.TestCase):
    open = recovery.ScheduleRecovery.open
    api = recovery.ScheduleRecovery.api
    restart = recovery.ScheduleRecovery.restart
    tick = recovery.ScheduleRecovery.tick
    client = recovery.ScheduleRecovery.client
    prepare = recovery.ScheduleRecovery.prepare
    create = recovery.ScheduleRecovery.create

    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'))
        recovery.ScheduleRecovery.setUp(self)
        self.prepare('file')
        self.tick(900, [200] * 5)
        self.api('schedule', action='delete', id=self.plan)
        data = self.api('list')
        self.grant = self.api('vpn-preview', action='issue', confirm=True, format='links', minutes=60,
                              selection=fixture._selection(data['items']),
                              include_credentials=False, confirm_credentials=False)['grant']
        envelope = dict(devices.scope(self.grant), action='exit-schedule-start', confirm=True,
                        spec=data['profiles'][0]['spec'],
                        plan=dict(storage='file', interval_min=10, profile_id=self.profile, device_only=True))
        self.plan = self.api('vpn-preview', **envelope)['created']
        self.calls.clear()

    def test_due_twice_and_no_detached_file_plan_on_restart(self):
        self.tick(599)
        self.assertEqual(self.calls, [])
        self.tick(1, [200] * 5)
        self.tick(599)
        self.assertEqual(len(self.calls), 5)
        self.tick(1, [200] * 5)
        self.assertEqual(len(self.calls), 10)
        self.assertFalse(self.api('schedule', action='list', saved=True)['saved'])
        self.restart()
        self.assertFalse(self.api('schedule', action='list', saved=True)['saved'])
        self.assertFalse(self.schedule.plans)
        self.assertTrue(all(item['status'] == 'passed' for item in self.api('list')['items']))

    def test_new_link_does_not_inherit_the_old_timer_after_cooldown(self):
        self.tick(600, [(429, 1800)])
        self.assertEqual(len(self.calls), 1)
        self.assertGreaterEqual(self.schedule.plans[self.plan]['backoff_until'], self.now + 1800)
        self.api('vpn-preview', action='revoke', id=self.grant['id'], confirm=True)
        self.schedule.action({'action': 'run-due'})
        self.assertFalse(self.schedule.plans)
        self.restart()
        self.assertFalse(self.api('schedule', action='list', saved=True)['saved'])
        self.api('check', 400, ids=self.ids, target=recovery.SITE)
        self.assertEqual(len(self.calls), 1)

    def test_an_unreadable_record_of_another_plan_does_not_stop_a_new_timer(self):
        self.api('vpn-preview', action='revoke', id=self.grant['id'], confirm=True)
        self.schedule.action({'action': 'run-due'})
        with self.desk._db['file'] as conn:
            conn.execute('INSERT INTO private_schedule_plans VALUES(?, ?)', (b'\x01' * 32, 'from a newer version'))
        data = self.api('list')
        grant = self.api('vpn-preview', action='issue', confirm=True, format='links', minutes=60,
                         selection=fixture._selection(data['items']),
                         include_credentials=False, confirm_credentials=False)['grant']
        envelope = dict(devices.scope(grant), action='exit-schedule-start', confirm=True,
                        spec=data['profiles'][0]['spec'],
                        plan=dict(storage='file', interval_min=10, profile_id=self.profile, device_only=True))
        self.assertIn(self.api('vpn-preview', **envelope)['created'], self.schedule.plans)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class TimerBrowser(unittest.TestCase):
    setUp = devices.DeviceScheduleChrome.setUp
    button = staticmethod(devices.DeviceScheduleChrome.button)

    def test_device_only_confirmation_cancel_start_and_remove(self):
        from playwright.sync_api import expect
        self.setup.click()
        self.button(self.box, 'Save check profile').click()
        self.personal.locator('input[placeholder="https://example.org/"]').fill(recovery.SITE)
        self.personal.get_by_label('Profile name', exact=True).fill('Local service')
        self.button(self.personal, 'Save check profile').last.click()
        fast = self.button(self.box, 'Check every 10 minutes for this link')
        expect(fast).to_be_visible()
        self.page.once('dialog', lambda d: d.dismiss())
        fast.click()
        self.assertFalse(self.desk.schedule.plans)
        confirmations = []

        def accept(dialog):
            confirmations.append(dialog.message)
            dialog.accept()

        self.page.once('dialog', accept)
        fast.click()
        remove = self.button(self.box, 'Remove')
        expect(remove).to_be_visible()
        expect(self.box).to_contain_text('This temporary timer ends')
        self.assertIn(recovery.SITE, confirmations[0])
        self.assertIn(self.grant['id'][-8:], confirmations[0])
        self.assertIn('paid traffic', confirmations[0])
        self.assertNotIn('Remove it separately', confirmations[0])
        plan, = self.desk.schedule.plans.values()
        self.assertEqual(plan['device_timer'].until, self.grant['expires_at'])
        self.assertEqual(plan['interval_min'], 10)
        expect(self.monitor).to_contain_text('for 2 of 2 exits', timeout=10000)
        remove.click()
        expect(remove).to_have_count(0)
        self.assertIsNone(self.desk.worker)
