"""Saved file schedule selections, using the loopback fixtures and simulated clock."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.network import trust_panel as network_trust_panel
from proxy_workbench.proxies.own import schedule as personal_schedule
from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.network import test_network_trust_panel162 as trust
from tests.proxies.own import test_schedule177 as fixture


@unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
class SavedSchedules(unittest.TestCase):
    setUp = fixture.ScheduleRecovery.setUp
    open = fixture.ScheduleRecovery.open
    restart = fixture.ScheduleRecovery.restart
    prepare = fixture.ScheduleRecovery.prepare
    create = fixture.ScheduleRecovery.create
    api = fixture.ScheduleRecovery.api
    tick = fixture.ScheduleRecovery.tick
    client = fixture.ScheduleRecovery.client

    def saved(self):
        return self.api('schedule', action='list', saved=True)['saved']

    def resume(self, row):
        result = self.api('schedule', action='create', saved=row['token'], confirm=True)
        self.plan = result['created']
        return next(p for p in result['plans'] if p['id'] == self.plan)

    def test_idle_plans_start_only_by_consent_and_do_not_mix(self):
        self.prepare('file')
        self.api('schedule', action='create', storage='file', ids=self.ids[1:3], profile_id=self.profile,
                 interval_min=37, confirm=True)
        self.assertFalse(self.saved())
        self.restart()
        first, second = self.saved()
        self.assertEqual(second['ids'], self.ids[1:3])
        self.assertEqual(first['ids'], self.ids)
        self.assertNotIn('saved', self.api('schedule', action='list'))
        self.assertNotIn('host-', json.dumps(first))
        self.assertNotIn('fixture', json.dumps(first))
        self.now += 4000
        self.assertFalse(self.schedule.action(dict(action='run-due'))['started'])
        self.assertFalse(self.calls)
        for action in ('create', 'delete'):
            for extra in ({}, {'confirm':1}, {'confirm':True, 'ids':self.ids}):
                self.api('schedule', 400, action=action, saved=second['token'], **extra)
        self.assertFalse(self.schedule.plans)
        row = self.resume(second)
        self.assertEqual(row['ids'], self.ids[1:3])
        self.assertEqual(row['next_at'], self.now + 37 * 60)
        self.assertEqual(self.saved(), [first])
        self.api('schedule', 400, action='delete', saved=second['token'], confirm=True)
        self.api('provider-limits', limits={'Mine':1})
        self.tick(37 * 60 - 1)
        self.tick(1, [200] * 2)
        self.assertEqual(self.calls, [(1, 1), (2, 1)])
        self.restart()
        self.assertEqual(len(self.saved()), 2)
        self.assertEqual(self.saved()[1]['pending'], 0)

    def test_tail_order_counts_wait_and_ceiling_survive_repeated_restart(self):
        self.prepare('file')
        self.tick(900, [200, (503, 7200)])
        self.restart()
        first, = self.saved()
        self.assertEqual((first['pending'], first['last']['passed'], first['backoff_until']), (4, 1, self.now + 7200))
        self.api('provider-limits', limits={'Mine':4})
        self.resume(first)
        self.tick(100)
        self.restart()
        self.api('provider-limits', limits={'Mine':4})
        self.resume(self.saved()[0])
        self.now += 86400
        self.tick(7099)
        self.assertEqual(self.tick(1, [200] * 4)['last']['passed'], 5)
        self.assertEqual(self.calls, [(i, 1) for i in (0, 1, 1, 2, 3, 4)])

    def test_relock_stale_token_and_new_measurement_block_consent(self):
        self.prepare('file')
        self.tick(900, [200, 503])
        self.restart()
        old, = self.saved()
        self.api('vault-lock')
        self.assertEqual(self.saved(), [])
        self.api('vault-unlock', password=fixture.PHRASE)
        for action in ('create', 'delete'):
            self.api('schedule', 400, action=action, saved=old['token'], confirm=True)
        row, = self.saved()
        self.assertNotEqual(old['token'], row['token'])
        self.now += 90
        self.replies = [200]
        self.api('check', ids=self.ids[1:2], target=fixture.SITE)
        self.desk.worker.join(5)
        self.api('schedule', 400, action='create', saved=row['token'], confirm=True)
        paused, = self.saved()
        self.assertEqual(paused['reason'], 'selection_changed')
        self.assertNotIn('ids', paused)
        self.assertFalse(self.schedule.plans)
        self.api('schedule', action='delete', saved=paused['token'], confirm=True)
        self.restart()
        self.assertFalse(self.saved())

    def test_rotation_and_changed_profile_cannot_widen_or_rebind(self):
        self.prepare('file')
        self.restart()
        row, = self.saved()
        self.api('profile-save', storage='file', name='different', target=fixture.SITE, interval_min=10)
        self.assertEqual(self.saved()[0]['reason'], 'profile_changed')
        self.api('schedule', 400, action='create', saved=row['token'], confirm=True)
        self.api('profile-save', storage='file', name='fixture', target=fixture.SITE)
        self.api('rotate', ids=self.ids[:1], password='fixture-replacement')
        self.assertEqual(self.saved()[0]['reason'], 'revision_changed')
        self.api('schedule', 400, action='create', saved=row['token'], confirm=True)
        self.api('delete', ids=self.ids[1:2])
        self.assertEqual(self.saved()[0]['reason'], 'selection_changed')
        self.assertFalse(self.schedule.plans)

    def test_restriction_persisted_before_first_due_no_grant_after_restart(self):
        self.prepare('file')
        guard = DeliveryGuard()
        guard.attach_tracker(trusted_networks.NetworkTracker(trusted_networks.TrustPolicy.new(),
                                                             wall=self.schedule.clock, monotonic=self.schedule.monotonic))
        preview = SimpleNamespace(closed=False, delivery=guard, close=lambda **kw: None)
        preview.observe_network = lambda raw: guard.observe_network(raw, close=preview.close)
        app = SimpleNamespace(data=self.home, personal=self.desk, vpn_preview=preview)
        with patch.dict(os.environ, PROXY_WORKBENCH_NETWORK_WATCH='1'), patch.object(network_trust_panel._Panel, 'watch'):
            network_trust_panel.attach(app)
            try:
                path = self.home / 'network-snapshot.json'
                path.write_text(json.dumps(trust.snapshot(1, self.now)))
                path.chmod(0o600)
                observed = network_trust_panel.action(app, dict(action='observe', confirm=True))
                view = network_trust_panel.action(app, dict(action='trust', confirm=True, vpn='optional',
                                                             revision=observed['revision']))
                limited = network_trust_panel.action(app, dict(action='limit-plan', index=0, confirm=True,
                                                                revision=view['revision']))
                self.assertTrue(limited['plans'][0]['allowed'])
                raw = self.desk._db['file'].execute('SELECT payload FROM private_schedule_plans').fetchone()[0]
                self.assertNotIn(trust.HOME, raw)
                self.assertNotIn(trust.MAC, raw)
                self.assertNotIn('fixture', raw)
                snapshot = self.desk._file.path.read_bytes()
            finally:
                network_trust_panel.close(app)
        self.restart(snapshot)
        row, = self.saved()
        self.assertTrue(row['restricted'])
        self.assertTrue(self.resume(row)['network_paused'])
        self.assertNotIn('network_limit', self.schedule.plans[self.plan])
        self.tick(3600)
        self.assertFalse(self.calls)

    def test_reopened_file_replaces_only_the_old_paused_timer(self):
        self.prepare('file')
        previous = self.plan
        self.api('vault-lock')
        self.api('vault-unlock', password=fixture.PHRASE)
        row, = self.saved()
        self.assertEqual(self.schedule.plans[previous]['reason'], 'vault_locked')
        self.resume(row)
        self.assertNotEqual(previous, self.plan)
        self.assertEqual(list(self.schedule.plans), [self.plan])
        self.assertEqual(self.saved(), [])
        self.restart()
        self.assertEqual(len(self.saved()), 1)

    def test_idle_plan_uses_later_service_hold_and_elapsed_interval(self):
        self.prepare('file')
        self.replies = [(429, 3600)]
        self.api('check', ids=self.ids[:1], target=fixture.SITE, keep_remaining=True)
        self.desk.worker.join(5)
        self.restart()
        row, = self.saved()
        self.assertEqual(row['backoff_until'], self.now + 3600)
        self.resume(row)
        self.now += 86400
        self.tick(3599)
        self.assertEqual(len(self.calls), 1)
        self.tick(1, [200] * 5)

    def test_changed_checkpoint_or_invalid_record_never_reuses_old_review(self):
        self.prepare('file')
        self.tick(900, [200, 503])
        self.restart()
        row, = self.saved()
        with self.desk.lock:
            conn = self.desk._db['file']
            conn.execute("UPDATE private_schedule_tail SET payload='{}'")
            self.desk._save_file()
        self.api('schedule', 400, action='create', saved=row['token'], confirm=True)
        changed, = self.saved()
        self.assertEqual(changed['reason'], 'invalid_record')
        self.assertNotIn('ids', changed)
        self.api('schedule', 400, action='create', saved=changed['token'], confirm=True)
        self.api('schedule', action='delete', saved=changed['token'], confirm=True)
        self.assertFalse(self.saved())

    def test_saved_quota_and_failed_save_cannot_arm_a_plan(self):
        self.prepare('file')
        self.restart()
        with patch.object(personal_schedule, 'MAX_PLANS', 1):
            self.api('schedule', 400, action='create', storage='file', ids=self.ids[1:2], profile_id=self.profile,
                     interval_min=15, confirm=True)
        self.assertEqual(len(self.saved()), 1)
        with patch.object(self.desk._file, 'save', side_effect=OSError):
            self.api('schedule', 400, action='create', storage='file', ids=self.ids[1:2], profile_id=self.profile,
                     interval_min=15, confirm=True)
        self.assertFalse(self.schedule.plans)
        self.restart()
        self.assertEqual(len(self.saved()), 1)

    def test_delete_while_inactive_preserves_retry_after(self):
        self.prepare('file')
        self.tick(900, [200, (503, 3600)])
        self.restart()
        row, = self.saved()
        self.api('schedule', action='delete', saved=row['token'], confirm=True)
        self.api('schedule', 400, action='create', saved=row['token'], confirm=True)
        self.restart()
        self.assertEqual(self.saved(), [])
        self.assertNotIn('pending', self.create())
        self.assertEqual(self.tick(900)['backoff_until'], self.now + 2700)

    def test_legacy_queue_requires_exact_manual_match(self):
        self.prepare('file')
        self.tick(900, [200, 503])
        with self.desk.lock:
            self.desk._db['file'].execute('DELETE FROM private_schedule_plans')
            self.desk._save_file()
        self.restart()
        self.assertFalse(self.saved())
        self.assertEqual(self.create()['pending'], 4)
        self.restart()
        self.assertEqual(self.saved()[0]['ids'], self.ids)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_restore_cancel_resume_and_remove(self):
        from playwright.sync_api import expect, sync_playwright
        self.prepare('file')
        self.tick(900, [200, (503, 3600)])
        self.restart()
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        url = f'http://127.0.0.1:{self.server.server.server_port}/'
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        failures = []
        page.on('pageerror', lambda error: failures.append(type(error).__name__))
        page.on('response', lambda response: failures.append(response.status) if response.status >= 400 else None)
        page.goto(url + '#sources')
        area = page.locator('#personal-proxies')
        area.get_by_role('button', name='My proxies', exact=True).click()
        box = area.locator('details').filter(has=page.get_by_text('Schedules', exact=True)).first
        box.locator('summary').first.click()
        expect(box).to_contain_text('Saved schedules')
        expect(box).to_contain_text('No earlier than')
        self.assertNotIn('fixture-login', box.inner_html())
        resume = box.get_by_role('button', name='Resume', exact=True)
        page.once('dialog', lambda d: d.dismiss())
        resume.click()
        self.assertFalse(self.schedule.plans)
        page.once('dialog', lambda d: d.accept())
        box.get_by_role('button', name='Restore selection', exact=True).click()
        expect(area.locator('tbody input:checked')).to_have_count(5)
        expect(box.locator('input[type=number]')).to_have_value('15')
        self.assertFalse(self.schedule.plans)
        prompts = []
        page.on('dialog', lambda d: (prompts.append(d.message), d.accept()))
        resume.click()
        remove = box.get_by_role('button', name='Remove', exact=True)
        expect(remove).to_be_visible()
        self.assertIn(fixture.SITE, prompts[0])
        self.assertEqual(len(self.schedule.plans), 1)
        remove.click()
        expect(remove).to_have_count(0)
        self.assertFalse(self.schedule.plans)
        self.assertFalse(self.saved())
        self.assertEqual(self.calls, [(0, 1), (1, 1)])
        self.assertEqual(failures, [])
