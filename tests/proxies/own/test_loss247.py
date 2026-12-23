"""Save a manual remainder after connection loss. No external network."""
import asyncio
import errno
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network


TARGET = 'https://owner.invalid/health?tag=private-marker'
PASSWORD = 'fixture-local-vault-password'


def add(desk, storage='system', ports=range(8100, 8105)):
    lines = '\n'.join(f'host{p}.invalid:{p}' for p in ports)
    ticket = desk.handle('preview', dict(text=lines))['ticket']
    rows = desk.handle('import', dict(ticket=ticket, storage=storage, provider='Example'))['items']
    return [row['id'] for row in rows if row['storage'] == storage]


class Replies:
    def install(self):
        self.sent = []
        self.answers = {}
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

        def client(endpoint, address, auth, settings):
            async def handle(request):
                self.sent.append(endpoint.port)
                reply = self.answers.get(endpoint.port, 200)
                if isinstance(reply, Exception):
                    raise reply
                return httpx.Response(reply) if isinstance(reply, int) else reply
            return httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False)

        self.enterContext(patch.object(personal_check, 'private_client', client))


class SaveAfterLoss(Replies, unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.open_desk()
        self.install()

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)

    def check(self, **body):
        self.desk.handle('check-resume' if 'token' in body else 'check', dict(body, target=TARGET),
                         launch_limits=dict(workers=1, rate=10))
        self.desk.worker.join(5)
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        self.assertNotIn('private-marker', repr(view))
        return view

    def save(self, token):
        return self.desk.handle('check-save', dict(token=token, confirm=True))

    def test_two_outages_then_restart_only_dispatches_the_exact_remainder(self):
        ids = add(self.desk)
        self.desk.handle('provider-limits', dict(limits={'Example': 1}))
        self.answers = {8101: OSError(errno.ENETDOWN, 'private-marker')}
        first = self.check(ids=ids, retry_quarantined=True)
        self.assertEqual(first['progress']['error'], 'network_down')
        self.assertEqual(first['saved_checks'], [])
        self.assertEqual(self.sent, [8100, 8101])
        self.desk.handle('provider-limits', dict(limits={'Example': 5}))
        self.answers = {8102: OSError(errno.ENETDOWN, 'private-marker')}
        second = self.check(token=first['remaining']['token'], confirm=True, retry_quarantined=True)
        self.assertEqual(second['progress']['error'], 'network_down')
        self.assertEqual(second['remaining']['save_storage'], 'system')
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.save(first['remaining']['token'])
        token = second['remaining']['token']
        for fields in ({}, dict(confirm=1), dict(confirm=True, ids=ids)):
            with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                self.desk.handle('check-save', dict(token=token, **fields))
        add(self.desk, ports=[8199])
        plan = self.save(token)
        self.assertEqual((plan['pending'], plan['total']), (3, 5))
        self.assertEqual(self.sent, [8100, 8101, 8101, 8102])
        self.assertIsNone(self.desk.handle('list', {})['remaining'])
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.save(token)
        self.desk.close()
        self.open_desk()
        saved, = self.desk.handle('list', {})['saved_checks']
        self.assertIsNone(self.desk.worker)
        self.assertNotEqual(saved['token'], plan['token'])
        resume = dict(token=saved['token'], confirm=True)
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
            self.check(**resume)
        resume['retry_quarantined'] = True
        with self.assertRaisesRegex(personal.PersonalError, 'check_profile_changed'):
            self.check(**resume, expected_status=201)
        self.sent.clear()
        active = peak = 0

        async def passed(store, access, endpoint, *args, **kwargs):
            nonlocal active, peak
            self.sent.append(endpoint.port)
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0)
            active -= 1
            return 'passed', 1, None, 'passed', 0, None

        with patch.object(personal_check, 'check_one', passed):
            self.desk.handle('check-resume', dict(resume, target=TARGET))
            self.desk.worker.join(5)
        self.assertEqual(self.sent, [8102, 8103, 8104])
        self.assertEqual(peak, 1)
        done = self.desk.handle('list', {})
        self.assertEqual(done['saved_checks'], [])
        self.assertEqual(done['items'][:2], second['items'][:2])
        self.assertEqual(done['items'][-1]['status'], 'unchecked')

    def test_site_delay_survives_saving_restart_and_deleting_the_plan(self):
        ids = add(self.desk)
        self.answers = {8101: httpx.Response(429, headers={'Retry-After': '120'})}
        paused = self.check(ids=ids)
        plan = self.save(paused['remaining']['token'])
        self.assertGreater(plan['retry_at'], time.time() + 60)
        self.desk.close()
        self.open_desk()
        saved, = self.desk.handle('list', {})['saved_checks']
        self.assertEqual(plan['retry_at'], saved['retry_at'])
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.check(token=saved['token'], confirm=True)
        self.desk.handle('check-forget', dict(token=saved['token'], confirm=True))
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.check(ids=ids)
        self.assertEqual(self.sent, [8100, 8101])

    def test_changed_access_mixed_stores_and_existing_plan_are_rejected(self):
        ids = add(self.desk)
        self.answers = {8100: OSError(errno.ENETDOWN, 'fixture')}
        mixed = self.check(ids=ids + add(self.desk, 'session', [8200]))['remaining']
        self.assertNotIn('save_storage', mixed)
        with self.assertRaisesRegex(personal.PersonalError, 'check_plan_storage'):
            self.save(mixed['token'])
        token = self.check(ids=ids)['remaining']['token']
        self.desk.handle('update', dict(ids=[ids[-1]], provider='Changed'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.save(token)
        self.assertEqual(self.desk.handle('list', {})['saved_checks'], [])
        original, = self.check(ids=ids, keep_remaining=True)['saved_checks']
        token = self.check(ids=ids)['remaining']['token']
        with self.assertRaisesRegex(personal.PersonalError, 'check_plan_exists'):
            self.save(token)
        view = self.desk.handle('list', {})
        self.assertEqual(view['remaining']['token'], token)
        self.assertEqual(view['saved_checks'], [original])

    def test_locked_or_rotated_credentials_cannot_be_substituted_at_save(self):
        ticket = self.desk.handle('preview', dict(text='host.invalid:8100:user:private-marker'))['ticket']
        row, = self.desk.handle('import', dict(ticket=ticket, storage='system'))['items']
        self.answers = {8100: OSError(errno.ENETDOWN, 'fixture')}
        ids = [row['id']]
        token = self.check(ids=ids)['remaining']['token']
        self.desk._system.lock()
        with self.assertRaisesRegex(personal.PersonalError, 'vault_unavailable'):
            self.save(token)
        self.desk._system.unlock()
        self.assertEqual(self.desk.handle('list', {})['saved_checks'], [])
        self.desk.handle('rotate', dict(ids=ids, password='new-private-marker'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.save(token)
        self.assertEqual(self.sent, [8100])

    @unittest.skipUnless(file_vault.supported(), 'requires encrypted SQLite')
    def test_unlock_renews_token_and_encrypted_checkpoint_omits_finished_rows(self):
        self.desk.handle('vault-create', dict(password=PASSWORD, confirm=True))
        ids = add(self.desk, 'file')
        self.answers = {8102: OSError(errno.ENETDOWN, 'fixture')}
        paused = self.check(ids=ids)['remaining']
        self.assertEqual(paused['save_storage'], 'file')
        plan = self.save(paused['token'])
        self.assertEqual(plan['pending'], 3)
        self.desk.handle('vault-lock', {})
        self.assertEqual(self.desk.handle('list', {})['saved_checks'], [])
        self.desk.handle('vault-unlock', dict(password=PASSWORD))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.check(token=plan['token'], confirm=True)
        saved, = self.desk.handle('list', {})['saved_checks']
        self.answers.clear()
        self.assertEqual(self.check(token=saved['token'], confirm=True)['saved_checks'], [])
        self.assertEqual(self.sent, [8100, 8101, 8102, 8102, 8103, 8104])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DesktopSave(Replies, unittest.TestCase):
    def setUp(self):
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.install()

    def test_save_after_network_loss_and_continue_in_my_proxies(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        desk._factory = secrets.MemoryVault
        add(desk)
        desk.handle('provider-limits', dict(limits={'Example': 1}))
        self.answers = {8101: OSError(errno.ENETDOWN, 'fixture')}
        panel = self.page.locator('#personal-proxies')

        def click(name):
            panel.get_by_role('button', name=name, exact=True).click()

        click('My proxies')
        panel.get_by_label('Site to check', exact=True).fill(TARGET)
        click('Check all now')
        label = 'Save unfinished checks before quitting'
        expect(panel).to_contain_text(label)
        self.page.once('dialog', lambda d: d.dismiss())
        click(label)
        self.assertEqual(desk.handle('list', {})['saved_checks'], [])
        self.page.on('dialog', lambda d: d.accept())
        click(label)
        expect(panel).to_contain_text('4 of 5 checks still pending')
        self.assertEqual(self.sent, [8100, 8101])
        self.answers.clear()
        click('Continue saved check')
        expect(panel).not_to_contain_text('Continue saved check')
        expect(panel).to_contain_text('4 / 4')
        self.assertEqual(self.sent, [8100, 8101, 8101, 8102, 8103, 8104])
        self.assertFalse(desk.handle('list', {})['saved_checks'])
