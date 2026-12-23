"""First-time Desktop Webshare setup, entirely on the synthetic loopback fixture."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import allowlist as allow
from tests.proxies.providers import test_provider_bind178 as bind, test_provider_ip175 as home
from tests.support import web_support
from tests.support.offline_guard import offline_network


PREPARE = dict(action='prepare', plan='71', record='42', ips=[home.OLD, home.NEW],
               hours=72, moves=2, confirm=True)


class FirstPlan:
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait

    def setup_home(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))

    def configure(self):
        default = bind.panel._path
        bind.configure(self)
        self.service = self.server.app.home_maintenance
        self.enterContext(patch.object(bind.panel, '_path', default))
        self.path = Path.home() / '.proxy-workbench-webshare' / 'home.json'
        self.addCleanup(self.assertEqual, self.writes, [])


class CreateTests(FirstPlan, unittest.TestCase):
    post = bind.BindingTests.post

    def setUp(self):
        self.setup_home()
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.configure()

    def prepare(self):
        data = self.post(PREPARE)
        self.assertEqual(data['ips'], PREPARE['ips'])
        self.assertEqual(data['owner'], home.OLD)
        self.assertEqual(data['observed'], home.NEW)
        self.assertEqual(data['price'], '9.99')
        self.assertEqual(data['remaining'], 2)
        self.assertEqual(data['updated'], home.CREATED)
        self.assertEqual(data['phrases'], [f'IPS {home.OLD} {home.NEW}', f"SAVE 71 42 2 {data['until']} USD 0"])
        return dict(action='save', confirm=True, ticket=data['ticket'], sha256=data['sha256'],
                    ips=data['phrases'][0], save=data['phrases'][1])

    def test_create_once_without_enrollment_or_automatic_start(self):
        self.assertEqual(self.post(), {'empty': True})
        self.assertFalse(self.requests)
        save = self.prepare()
        self.assertFalse(self.path.parent.exists())
        self.assertEqual(self.post(save), {'saved': True})
        self.assertEqual(self.requests, [('GET', path) for path in
                                       (home.fixture.PLAN, home.AUTH, home.AUTH+'whatsmyip/', home.AUTH+'42/')] * 2)
        self.assertEqual(self.post(save)['error'], 'review_expired')
        self.assertEqual(self.post(PREPARE)['error'], 'protected')
        raw = self.path.read_bytes()
        doc = allow._home_snapshot(raw)
        self.assertEqual(allow._time(doc['expires_at']) - allow._time(doc['approved_at']), 72 * 3600)
        self.assertEqual(doc['exclusive_ips'], {home.OLD: True, home.NEW: True})
        self.assertEqual(doc['owned_authorization'], self.rows[1])
        self.assertEqual(doc['max_moves'], 2)
        self.assertEqual(doc['additional_cost_usd'], 0)
        self.assertNotIn(bind.account.TOKEN, raw.decode())
        self.assertNotIn(home.OTHER, raw.decode())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), save['sha256'])
        if os.name == 'posix':
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        state = self.post()
        self.assertFalse(state['running'])
        self.assertEqual(state['scope'], save['sha256'])
        self.assertIsNone(self.service.worker)
        self.assertEqual(self.post(dict(action='apply', ticket=save['ticket'], ips=save['ips'],
                                        maintain=save['save'], confirm=True))['error'], 'review_expired')
        preview = self.post(dict(action='preview', interval=60, scope=state['scope'], confirm=True))
        self.assertTrue(preview['phrases'][1].startswith('MAINTAIN 71 42 2 '))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.post(dict(action='revoke', scope=state['scope'], confirm=True))
        self.assertEqual(self.post(PREPARE)['error'], 'protected')
        self.assertEqual(self.post()['blocked'], 'revoked')
        self.assertEqual(self.path.read_bytes(), raw)
        self.path.rename(self.home / 'retained')
        self.assertEqual(self.post(PREPARE)['error'], 'protected')

    def test_strict_request_before_provider_or_disk(self):
        for changes in (dict(path='test'), dict(key='fake'), dict(confirm=1), dict(cost=0), dict(source='webshare')):
            self.post(dict(PREPARE, **changes), 400)
        for changes in (dict(ips=[home.OLD]), dict(ips=[home.OLD, home.OLD]), dict(ips=[home.OLD, '0/0']),
                        dict(ips=PREPARE['ips'] * 5), dict(hours=True), dict(hours=169), dict(hours=0),
                        dict(moves=0), dict(moves=17), dict(moves=True), dict(plan='../'), dict(record=42),
                        dict(plan=str(2**63)), dict(record='0')):
            self.assertEqual(self.post(dict(PREPARE, **changes))['error'], 'inputs')
        self.assertFalse(self.requests)
        self.assertFalse(self.path.parent.exists())

    def test_single_use_sha_and_both_phrases(self):
        for changes in (dict(ips='yes'), dict(save='yes'), dict(sha256='0'*64)):
            save = self.prepare()
            self.post(dict(save, path='other'), 400)
            self.post(dict(save, confirm=False), 400)
            self.assertIn('error', self.post(dict(save, **changes)))
            self.assertEqual(self.post(save)['error'], 'review_expired')
        save = self.prepare()
        self.now += 120
        self.assertEqual(self.post(save)['error'], 'review_expired')
        self.assertFalse(self.path.parent.exists())

    def test_plan_record_or_list_changes_cancel_before_publication(self):
        for target, change in ((self.plan, dict(status='inactive')), (self.plan, dict(monthly_price=11)),
                               (self.plan, dict(updated_at=home.NOW)),
                               (self.plan, dict(is_unlimited_ip_authorizations=False)),
                               (self.rows[1], dict(last_used_at=home.NOW)), (self.rows[0], dict(id=19))):
            save = self.prepare()
            with patch.dict(target, **change):
                self.assertIn('error', self.post(save))
        save = self.prepare()
        self.current = home.OLD
        self.assertEqual(self.post(save)['error'], 'state_changed')
        self.current = home.OTHER
        self.assertEqual(self.post(PREPARE)['error'], 'ip_changed')
        self.current = home.NEW
        self.assertEqual(self.post(dict(PREPARE, ips=[home.OLD, home.NEW, home.OTHER]))['error'], 'already_authorized')
        self.assertEqual(self.post(dict(PREPARE, record='3'))['error'], 'authorization_changed')
        self.before = lambda request: (httpx.Response(200, json=dict(self.rows[1], id=99))
                                       if request.url.path.endswith('42/') else None)
        self.assertEqual(self.post(PREPARE)['error'], 'authorization_changed')
        self.assertFalse(self.path.parent.exists())

    def test_backoff_then_disconnected_vault(self):
        self.before = lambda request: httpx.Response(429, headers={'Retry-After':'600'})
        self.assertEqual(self.post(PREPARE)['wait_seconds'], 600)
        self.assertEqual(self.post(PREPARE)['wait_seconds'], 600)
        self.assertEqual(len(self.requests), 1)
        self.now += 601
        self.before = lambda request: None
        save = self.prepare()
        self.server.app.personal.handle('provider-disconnect', dict(storage='system', confirm=True))
        self.assertEqual(self.post(save)['error'], 'account_unavailable')
        self.assertFalse(self.path.parent.exists())

    def test_directory_replacement_markers_and_racing_file(self):
        folder = self.path.parent
        folder.mkdir(mode=0o700)
        save = self.prepare()
        folder.rename(self.home / 'kept')
        folder.mkdir(mode=0o700)
        self.assertEqual(self.post(save)['error'], 'snapshot_changed')
        save = self.prepare()
        (folder / 'webshare-test.sync.json').touch()
        self.assertEqual(self.post(save)['error'], 'protected')
        folder.rename(self.home / 'claimed')
        folder.mkdir(mode=0o700)
        save = self.prepare()
        publish = allow.publish_private_file

        def race(path, raw, **kwargs):
            path.write_bytes(b'protected')
            publish(path, raw, **kwargs)

        with patch.object(allow, 'publish_private_file', race):
            self.assertIn('error', self.post(save))
        self.assertEqual(self.path.read_bytes(), b'protected')

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
    def test_public_directory_and_links_block_before_network(self):
        folder = self.path.parent
        folder.mkdir()
        folder.chmod(0o755)
        self.assertIn('error', self.post(PREPARE))
        folder.chmod(0o700)
        self.path.symlink_to(self.home / 'absent')
        self.assertIn('error', self.post(PREPARE))
        folder.rename(self.home / 'renamed')
        folder.symlink_to(self.home / 'renamed')
        self.assertIn('error', self.post(PREPARE))
        self.assertFalse(self.requests)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class CreateBrowser(FirstPlan, unittest.TestCase):
    def test_create_edit_recheck_save_and_review(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        self.setup_home()
        browser.PersonalBrowser.setUp(self)
        self.configure()
        area = self.page.locator('#personal-providers')
        area.get_by_role('button', name='Providers · Webshare').click()
        area.get_by_role('button', name='Webshare home IP authorization').click()
        area.get_by_label('Webshare plan ID').fill('71')
        area.get_by_label('Your IP authorization ID').fill('42')
        area.get_by_label('2–8 distinct public IPv4').fill(f'{home.OLD}\n{home.NEW}')
        area.get_by_label('Hours from review').fill('72')
        moves = area.get_by_label('Maximum moves')
        moves.fill('2')
        self.assertFalse(self.requests)
        read = area.get_by_role('button', name='Read Webshare details')
        save = area.get_by_role('button', name='Confirm and save local plan')
        read.click()
        expect(save).to_be_disabled()
        expect(area).to_contain_text('USD 9.99/month')
        moves.fill('1')
        expect(save).to_have_count(0)
        read.click()
        expect(save).to_be_disabled()
        expect(area).to_contain_text('moves left 1')
        self.assertFalse(self.path.exists())
        for phrase in area.locator('code').all_text_contents():
            area.get_by_label(phrase, exact=True).fill(phrase)
        save.click()
        expect(area).to_contain_text('Local plan saved')
        self.assertFalse(self.service.worker)
        area.get_by_role('button', name='Check with Webshare').click()
        expect(area.get_by_role('button', name='Start approved moves')).to_be_disabled()
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
