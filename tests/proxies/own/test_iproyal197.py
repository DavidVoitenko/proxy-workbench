"""Private export sync through Desktop with synthetic local inputs only."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import iproyal as provider_iproyal
from proxy_workbench.base import secrets
from tests.proxies.checks import test_personal_browser as browser
from tests.support.offline_guard import offline_network


LOGIN = 'synthetic-dc-login'
PASSWORD = 'synthetic-dc-password'
A = f'one.invalid:12323:{LOGIN}:{PASSWORD}\n'
B = f'http://{LOGIN}:{PASSWORD}@two.invalid:12323\n'


def export(home, text, protocol='http'):
    directory = home / 'private-imports'
    file = directory / f'iproyal-{protocol}.txt'
    content = text.encode() if isinstance(text, str) else text
    if os.name == 'nt':
        from proxy_workbench.network.dns import lab_windows as dns_lab_windows
        from proxy_workbench.base.storage import private_windows as private_storage_windows
        private_storage_windows._Windows(directory)._mkdir(directory)
        if not file.exists():
            dns_lab_windows.publish_file(file, directory.lstat(), content, lambda: None)
        else:
            file.write_bytes(content)
    else:
        directory.mkdir(mode=0o700, exist_ok=True)
        file.write_bytes(content)
    file.chmod(0o600)
    return file


class IPRoyal(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        self.start()

    def start(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)
        self.addCleanup(self.desk.close)
        self.desk.sync.start()

    def call(self, operation, storage='system', **params):
        reply = self.desk.handle('provider-' + operation, dict(source='iproyal', storage=storage, **params))
        self.private(reply)
        return reply

    def private(self, value):
        for marker in (LOGIN, PASSWORD, str(self.home)):
            self.assertNotIn(marker, str(value))

    def connect(self, storage='system', protocol='http', **settings):
        preview = self.call('preview', storage, protocol=protocol)
        return self.call('connect', storage, ticket=preview['ticket'], confirm=True, **settings)

    def items(self):
        rows = self.desk.handle('list', {})['items']
        self.private(rows)
        return rows

    def due(self):
        self.desk._db['system'].execute("UPDATE provider_account SET next_sync=1 WHERE source='iproyal'")
        return self.desk.sync._fetch('system', None, scheduled=True, source='iproyal')

    def test_preview_and_removal_review_pin_even_same_length_password_edits(self):
        path = export(self.home, A + B)
        plan = self.call('preview', protocol='http')
        changed = A.replace(PASSWORD, 'x' * len(PASSWORD))
        path.write_text(changed + B)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('connect', ticket=plan['ticket'], confirm=True)
        self.assertEqual(self.items(), [])
        self.connect()
        before = self.items()
        path.write_text(changed)
        review = self.call('refresh')
        self.assertEqual(review['removed'], 1)
        path.write_text(A)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('apply', ticket=review['ticket'], confirm=True)
        self.assertEqual(self.items(), before)

    def test_file_replaced_while_staging_rolls_back_all_changes(self):
        path = export(self.home, A + B)
        plan = self.call('preview', protocol='http')
        original = self.vault.stage

        def change(ref, payload):
            original(ref, payload)
            path.write_text(A)

        with patch.object(self.vault, 'stage', side_effect=change):
            with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
                self.call('connect', ticket=plan['ticket'], confirm=True)
        self.assertFalse(self.items())
        self.assertFalse(self.vault.refs())
        self.assertFalse(self.call('status')['connected'])

    def test_windows_acl_allows_only_private_grants(self):
        sid = 'S-1-5-21-555-777-888-1000'
        good = f'O:{sid}D:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FA;;;{sid})'
        self.assertTrue(provider_iproyal._windows_owner_only(good, sid))
        for acl in (good + '(A;ID;FR;;;WD)', good.replace(';;;BA', ';;;AU'), 'O:' + sid,
                    good.replace('O:' + sid, 'O:WD'), good.replace(';;;SY', ';;;S-1-5-21-1234')):
            self.assertFalse(provider_iproyal._windows_owner_only(acl, sid))

    def test_schedule_requires_consent_and_handles_password_rotation_after_restart(self):
        export(self.home, '\ufeff' + A + B.replace('\n', '\r\n'))
        status = self.connect()
        self.assertFalse(status['automatic'])
        self.assertEqual(status['protocol'], 'http')
        self.assertIsNone(self.desk.sync.timer)
        before = self.items()
        export(self.home, B + A.replace(PASSWORD, PASSWORD + '-rotated').replace('one', 'ONE'))
        self.assertIsNone(self.due())
        self.assertEqual(before, self.items())
        self.call('configure', automatic=True, interval_minutes=15, confirm=True)
        self.desk.close()
        self.start()
        self.assertEqual(self.call('status')['interval_minutes'], 15)
        result = self.due()
        self.assertEqual((result['changed'], result['unchanged'], result['removed']), (1, 1, 0))
        one, two = sorted(self.items(), key=lambda item: item['proxy'])
        self.assertIn(two, before)
        self.assertEqual(one['managed_by'], 'IPRoyal Datacenter')
        with self.desk._store('system').resolve(one['id']) as access:
            self.assertEqual(access.auth, (LOGIN, PASSWORD + '-rotated'))
        self.private((self.home / personal.PRIVATE_DB).read_bytes())
        self.private(self.desk.handle('provider-calendar', {}))
        self.assertTrue(backup_guard.contains_credential({'source':'iproyal', 'key':PASSWORD}))
        self.assertTrue(backup_guard.contains_credential(A))
        self.assertFalse(self.call('disconnect', confirm=True)['connected'])
        self.assertTrue(all(not row.get('managed') for row in self.items()))
        self.assertEqual(len(self.vault.refs()), 2)

    def test_empty_truncated_duplicate_or_bad_rows_preserve_every_last_good_login(self):
        export(self.home, A + B)
        last = self.connect()['last_sync']
        snapshot = self.items()
        for text, failure in (
                ('', 'provider_empty'), (B + A[:-3], 'provider_format'), (A + A, 'provider_format'),
                (A * 1001, 'provider_limit'), (b'-' * (personal.MAX_INPUT + 1), 'provider_limit'),
                (b'\xff\n', 'provider_format'), (A + 'broken\n', 'provider_format'),
                ('http://one.invalid:12323\n', 'provider_format'),
                (B.replace('http:', 'socks5:'), 'provider_format'),
                (A.replace('one.invalid', '127.0.0.1'), 'provider_format'),
                (A.replace('one.invalid', 'proxy.local'), 'provider_format')):
            export(self.home, text)
            with self.assertRaisesRegex(personal.PersonalError, '^' + failure + '$'):
                self.call('refresh')
            self.assertEqual(self.items(), snapshot)
            self.assertEqual(self.call('status')['last_sync'], last)

    def test_missing_login_needs_manual_approval_even_for_equal_count(self):
        export(self.home, A + B)
        self.connect(automatic=True)
        before = self.items()
        export(self.home, A + A.replace(LOGIN, LOGIN + '-other'))
        with self.assertRaisesRegex(personal.PersonalError, 'provider_reduced'):
            self.due()
        self.assertEqual(self.items(), before)
        plan = self.call('refresh')
        self.assertEqual((plan['review'], plan['removed'], plan['added']), (True, 1, 1))
        self.assertEqual(self.items(), before)
        self.call('apply', ticket=plan['ticket'], confirm=True)
        self.assertEqual({row['proxy'] for row in self.items()}, {'http://one.invalid:12323'})
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('apply', ticket=plan['ticket'], confirm=True)

    def test_file_storage_ip_and_domain_manual_collision_and_ticket_binding(self):
        blocked = personal.engine._is_blocked_source_ip
        self.enterContext(patch.object(personal.engine, '_is_blocked_source_ip',
                                       lambda ip: str(ip) != '192.0.2.45' and blocked(ip)))
        password = 'synthetic encrypted test vault'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        ticket = self.desk.handle('preview', dict(text=A))['ticket']
        self.desk.handle('import', dict(ticket=ticket, storage='file', provider='Manual'))
        export(self.home, A + A.replace('one.invalid', '192.0.2.45'))
        plan = self.call('preview', 'file', protocol='http')
        self.assertEqual(plan['skipped'], 1)
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
            self.call('connect', 'file', ticket=plan['ticket'], confirm=True, protocol='socks5')
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.call('connect', 'file', ticket=plan['ticket'], confirm=True)
        self.connect('file')
        self.desk.handle('vault-lock', {})
        self.private((self.home / 'personal.pwv').read_bytes())
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual(self.call('refresh', 'file')['unchanged'], 1)
        self.assertEqual({row['provider'] for row in self.items()}, {'Manual', 'IPRoyal Datacenter'})

    def test_no_client_path_or_credentials(self):
        for fields in (dict(protocol='../http'), dict(protocol=['http']), dict(key=PASSWORD),
                       dict(protocol='http', path='other.txt'), dict(protocol='http', key=LOGIN)):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
                self.call('preview', **fields)
        with self.assertRaisesRegex(personal.PersonalError, 'provider_unavailable'):
            self.call('preview', protocol='http')

    @unittest.skipUnless(os.name == 'posix', 'POSIX file modes and links')
    def test_reject_insecure_files_without_disclosing_a_path(self):
        def rejected():
            with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
                self.call('preview', protocol='http')

        file = export(self.home, A)
        file.chmod(0o644)
        rejected()
        file.chmod(0o600)
        file.parent.chmod(0o755)
        rejected()
        file.parent.chmod(0o700)
        target = file.rename(self.home / 'private.txt')
        file.symlink_to(target)
        rejected()
        file.unlink()
        file.hardlink_to(target)
        rejected()
        file.unlink()
        os.mkfifo(file)
        rejected()
        other = file.parent.rename(self.home / 'other')
        file.parent.symlink_to(other, target_is_directory=True)
        rejected()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_sources_socks5_and_manual_approval(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        text = A.replace('12323', '12324')
        export(self.home, text + text.replace('one', 'two'), 'socks5')
        panel = self.page.locator('#personal-providers')
        panel.get_by_role('button', name='Providers · Webshare').click()
        panel.locator('select:has(option[value=iproyal])').select_option('iproyal')
        panel.get_by_label('Protocol in the IPRoyal export').select_option('socks5')
        expect(panel.locator('input[type=password]')).to_have_count(0)
        panel.get_by_role('button', name='Preview list').click()
        connect = panel.get_by_role('button', name='Connect and import')
        expect(connect).to_be_visible()
        self.assertFalse(desk.handle('list', {})['items'])
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        panel.get_by_role('checkbox').check()
        connect.click()
        expect(connect).to_be_visible()
        self.assertFalse(desk.handle('list', {})['items'])
        self.page.on('dialog', lambda dialog: dialog.accept())
        connect.click()
        expect(panel).to_contain_text('Managed entries 2')
        expect(panel).to_contain_text('private-imports/iproyal-socks5.txt')
        export(self.home, text.replace(PASSWORD, PASSWORD + '-new') + text.replace('one', 'two'), 'socks5')
        with desk.lock:
            desk._db['session'].execute("UPDATE provider_account SET next_sync=1 WHERE source='iproyal'")
            desk.sync._schedule()
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if desk.handle('provider-calendar', {})['items'][0]['next_sync'] > time.time():
                break
            time.sleep(.1)
        row = min(desk.handle('list', {})['items'], key=lambda item: item['proxy'])
        self.assertEqual(row['proxy'], 'socks5://one.invalid:12324')
        with desk._store('session').resolve(row['id']) as access:
            self.assertEqual(access.auth, (LOGIN, PASSWORD + '-new'))
        export(self.home, text, 'socks5')
        panel.get_by_role('button', name='Refresh IPRoyal Datacenter').click()
        apply = panel.get_by_role('button', name='Apply changes')
        expect(apply).to_be_visible()
        expect(panel).to_contain_text('Some saved logins are missing from the file.')
        self.assertEqual(len(desk.handle('list', {})['items']), 2)
        apply.click()
        expect(panel).to_contain_text('Managed entries 1')
        for marker in (LOGIN, PASSWORD, str(self.home)):
            self.assertNotIn(marker, self.page.content())
