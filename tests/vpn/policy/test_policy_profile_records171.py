"""Private file fingerprints through the owner Desktop. Synthetic loopback fixtures only."""
import hashlib
import json
import os
import sqlite3
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn.policy import profile_store as receipts
from tests.vpn import test_policy323 as fixture, test_vpn_preview
from tests.vpn.policy import test_policy_recheck169 as recheck
from tests.support import web_support

_PASSWORD = 'temporary encrypted file for synthetic test'
_FORGET = dict(action='forget-profiles', confirm=True)


def checked(desk, row):
    conn, stamp = desk._db['file'], time.time()
    if not personal_history.record(conn, row['id'], row['revision'], fixture.TARGET, 'passed', 10., stamp):
        raise AssertionError('missing synthetic check')
    conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?", (stamp, row['id']))
    desk._save_file()


def saved_access(desk):
    desk.handle('vault-create', dict(password=_PASSWORD, confirm=True))
    ticket = desk.handle('preview', dict(text=f'https://user:PRIVATE@{fixture.SERVER}:8443'))['ticket']
    item, = desk.handle('import', dict(ticket=ticket, storage='file', provider='LocalOnly'))['items']
    row = {k: item[k] for k in ('id', 'storage', 'revision')}
    checked(desk, row)
    return row


@unittest.skipUnless(file_vault.supported(), 'requires encrypted file vault')
class Records(unittest.TestCase):
    review = fixture.Policy.review
    submit = fixture.Policy.submit
    save = fixture.Policy.save
    verify = recheck.Recheck.verify

    def start(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            self.server = web_support.ServerFixture(self.home)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.desk.schedule.background = False
        self.client = self.server.client
        self.preview = self.server.app.vpn_preview

    def setUp(self):
        test_vpn_preview.DesktopPreview.setUp(self)
        self.start()
        self.addCleanup(lambda: self.server.close())
        self.row = saved_access(self.desk)
        self.path = receipts._path(self.preview)
        self.body = dict(action='policy-export', step='review', selection=[self.row], confirm=True,
                         batch=self.review(fixture.examples()), number=2, remember=True)

    def issue(self):
        request = self.save()
        self.content = self.submit(request)['content']
        self.request = dict(action='check-profile', batch=self.body['batch'], selection=[self.row],
                            profile=self.content, number=2, delivery_revision=None)
        return request['token']

    def restart(self):
        self.server.close()
        self.start()
        self.desk.handle('vault-unlock', dict(password=_PASSWORD))

    def refresh(self):
        checked(self.desk, self.row)
        batch = self.body['batch']
        data = json.loads(batch['measurements'])
        data['exits'][1]['attempts'][0].update(at=int(time.time()), probe_id='9' * 64)
        self.request['batch'] = self.review(dict(batch, review=None, measurements=json.dumps(data)))

    def test_restart_requires_new_evidence_and_current_owner_access_and_scope(self):
        token = self.issue()
        self.verify('keep')
        raw = self.path.read_bytes()
        for value in (fixture.APP, fixture.HOST, fixture.SERVER, 'LocalOnly', 'PRIVATE', self.row['id'],
                      self.body['batch']['reference_sha256'], str(self.home), token, 'exit-', 'sec_'):
            self.assertNotIn(value.encode(), raw)
        if os.name == 'posix':
            self.assertFalse(self.path.stat().st_mode & 0o077)
            self.assertFalse(self.path.parent.stat().st_mode & 0o077)
        self.restart()
        self.verify('reject', 'new_evidence_required')
        with patch.object(time, 'time', return_value=time.time() + 5):
            checked(self.desk, self.row)
            self.verify('reject', 'new_evidence_required', batch=self.review(dict(self.body['batch'], review=None)))
        with patch.object(time, 'time', return_value=time.time() + 10):
            self.refresh()
            with patch.object(self.desk._file, 'get', side_effect=AssertionError):
                self.verify('keep')
            with patch.object(self.preview.restore, '_owner_id', 'other'):
                self.verify('replace')
            batch = self.request['batch']
            self.verify('replace', batch=self.review(dict(batch, policy=batch['policy']+' ', review=None)))
            reference = batch['reference']+' '
            self.verify('replace', batch=self.review(dict(batch, review=None, reference=reference,
                reference_sha256=hashlib.sha256(reference.encode()).hexdigest())))
            self.verify('reject', profile=self.content.replace('8443','8444'))
            self.desk.handle('rotate', dict(ids=[self.row['id']], password='replacement'))
            self.verify('reject')
            self.row['revision'] += 1
            checked(self.desk, self.row)
            self.verify('replace')

    def test_only_the_latest_64_distinct_files_survive(self):
        def remember(number):
            receipts.record(self.preview, bytes([number]) * 32, 'f' * 64, True, lambda: None)

        for number in range(64):
            remember(number)
        remember(0)
        remember(64)
        for number in (0, 1, 2, 64):
            self.assertEqual(receipts.matches(self.preview, bytes([number]) * 32, 'f' * 64), number != 1)
        self.assertFalse(receipts.matches(self.preview, bytes(32), 'a' * 64))

    def test_slow_storage_cannot_replace_the_last_confirmed_binding(self):
        self.issue()
        self.body['remember'] = False
        request = self.save()
        read = receipts._read

        def delayed(*args):
            result = read(*args)
            clock.return_value += 181
            return result

        with patch.object(time, 'time', return_value=time.time()) as clock, patch.object(receipts, '_read', delayed):
            self.submit(request, denied=True)
        self.verify('keep')

    def test_explicit_option_bound_to_confirmation_and_memory_only_reissue(self):
        self.submit(dict(self.body, remember=1), denied=True)
        for remember in (True, False):
            self.body['remember'] = remember
            self.submit(dict(self.save(), remember=not remember), denied=True)
        self.assertFalse(self.path.parent.exists())
        self.issue()
        self.verify('keep')
        self.assertFalse(self.path.parent.exists())
        self.body['remember'] = True
        self.issue()
        self.assertTrue(self.path.exists())
        del self.body['remember']
        self.issue()
        self.verify('keep')
        self.restart()
        self.verify('replace')

    def test_corruption_loss_and_confirmed_removal_invalidate_immediately(self):
        self.issue()
        self.verify('keep')
        self.path.unlink()
        self.verify('replace')
        self.issue()
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE profiles_v1 SET seal=zeroblob(32)')
        db.close()
        self.verify('replace')
        self.submit(self.save(), denied=True)
        self.path.write_bytes(b'corrupted')
        self.verify('replace')
        for change in (dict(confirm=1), dict(path=str(self.path)), dict(confirm=False)):
            self.assertEqual(self.client.post(fixture.TRUST, json=dict(_FORGET, **change)).status_code, 400)
        self.assertEqual(self.client.post(fixture.TRUST, json=_FORGET,
                                         headers={'X-Workbench-Token':''}).status_code, 403)
        self.assertTrue(self.path.exists())
        self.forget()
        self.issue()
        pending = self.save()
        self.forget()
        self.submit(pending, denied=True)
        self.verify('replace')
        self.restart()
        self.verify('replace')

    def forget(self):
        self.assertEqual(self.client.post(fixture.TRUST, json=_FORGET).json(), dict(forgotten=True))
        self.assertFalse(self.path.exists())

    @unittest.skipUnless(os.name == 'posix', 'POSIX modes and links')
    def test_unsafe_index_cannot_match_or_redirect_removal(self):
        self.issue()
        self.path.chmod(0o644)
        self.verify('replace')
        self.path.chmod(0o600)
        target = self.path.rename(self.home / 'target')
        self.path.symlink_to(target)
        self.verify('replace')
        self.assertEqual(self.client.post(fixture.TRUST, json=_FORGET).status_code, 409)
        self.assertTrue(target.exists())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1' and file_vault.supported(),
                     'opt-in Chrome and encrypted file vault required')
class Browser(unittest.TestCase):
    setUp = fixture.browser.PersonalBrowser.setUp

    def test_explicit_download_then_forget_without_removing_file(self):
        from playwright.sync_api import expect

        saved_access(self.server.app.personal)
        area = self.page.locator('#vpn-trust')
        area.locator('summary').click()
        area.get_by_label('Application ID').fill(fixture.APP)
        area.get_by_label('Host, IP or URL').fill(fixture.TARGET)
        data = fixture.examples()
        for label, key in [('Destination policy', 'policy'), ('Independent reference', 'reference'),
                           ('Current measurements', 'measurements')]:
            area.get_by_label(label).set_input_files(
                dict(name='local.json', mimeType='application/json', buffer=data[key].encode()))
        area.get_by_label('Approved reference SHA-256').fill(data['reference_sha256'])

        def click(label):
            area.get_by_role('button', name=label, exact=True).click()

        def choose():
            click('Check saved measurements')
            area.get_by_label('Exit number in current file').select_option('2')
            click('Choose a personal exit for this result')
            area.get_by_label('Personal exit', exact=True).select_option(index=1)

        choose()
        option = area.get_by_role('checkbox', name='Remember this fingerprint')
        expect(option).not_to_be_checked()
        option.check()
        area.get_by_role('checkbox', name='I trust these personal proxies').check()
        messages = []

        def accept(dialog):
            messages.append(dialog.message)
            dialog.accept()

        self.page.once('dialog', accept)
        with self.page.expect_download() as downloaded:
            click('Save device profile')
        self.assertIn('Remember this fingerprint', messages[0])
        path = downloaded.value.path()
        content = path.read_bytes()
        area.get_by_label('Existing personal-destination.yaml').set_input_files(
            dict(name='personal-destination.yaml', mimeType='application/json', buffer=content))
        choose()
        click('Check existing profile')
        expect(area).to_contain_text('Keep the file')
        self.page.once('dialog', lambda d: d.dismiss())
        click('Forget profile fingerprints')
        expect(area).to_contain_text('Keep the file')
        self.page.once('dialog', accept)
        click('Forget profile fingerprints')
        expect(area).to_contain_text('Profile fingerprints cleared.')
        expect(area).not_to_contain_text('Keep the file')
        choose()
        click('Check existing profile')
        expect(area).to_contain_text('Replace the file')
        self.assertEqual(path.read_bytes(), content)
