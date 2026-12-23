"""Private migration to repeatable checks. All services are synthetic and local."""
import asyncio
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import check as personal_check
from tests.desktop.updates import test_scrapoxy_reimport as migration
from tests.proxies.own.test_provider_limits import PASSED
from tests.web.test_quick_start_browser import QuickStartFixture

TARGET = 'http://owner.example.org/ready'
PROFILE = dict(name='Health', target=TARGET, storage='session', expected_status=201)


class GroupCheck(unittest.TestCase):
    setUp = migration.LocalImport.setUp
    post = migration.LocalImport.post

    def compare(self, text):
        scope = dict(ticket=self.post('preview', text=text)['ticket'], storage='session')
        return dict(scope, comparison=self.post('compare', **scope)['comparison'])

    def prepare(self):
        plan = self.post('import', **self.compare(migration.FIRST), include_batch=True, confirm=True)
        return self.post('review-group', batch=plan['batch'])

    def test_refuse_arbitrary_scope_replay_stale_profiles_expiry_and_credential_changes(self):
        self.desk.handle('profile-save', PROFILE)
        plan = self.prepare()
        request = dict(batch=plan['batch'], approval=plan['approval'], confirm=True, profile=plan['profiles'][0]['token'])
        for extra in (dict(ids=[]), dict(lines=[2]), dict(retry_quarantined=True),
                      dict(target=TARGET), dict(interval_min=0), dict(reference={})):
            self.post('check-group', 400, **request, **extra)
        self.post('check-group', 409, **dict(request, confirm=1))
        self.desk.handle('profile-save', dict(PROFILE, interval_min=10))
        self.post('check-group', 409, **request)
        request.pop('profile')
        self.assertEqual(self.post('check-group', 409, **request, target='http://localhost/')['code'], 'invalid_target')
        with patch.object(self.desk.scrapoxy_batch, 'deadline', 0):
            self.post('check-group', 409, **request, target=TARGET)
        item = next(i for i in self.desk.listing()['items'] if i['auth'])
        self.desk.handle('rotate', dict(ids=[item['id']], password='changed-password'))
        self.post('check-group', 409, **request, target=TARGET)
        self.assertIsNone(self.desk.worker)

    def test_local_blocks_are_final_before_any_network_request(self):
        plan = self.prepare()
        (self.home / 'denylist.txt').write_text('https://edge.invalid:8443\nhttp://old.invalid:8080\n')
        with patch.object(personal_check, 'resolve_address', side_effect=AssertionError) as lookup:
            result = self.post('check-group', batch=plan['batch'], approval=plan['approval'],
                               confirm=True, target=TARGET)
            self.desk.worker.join(5)
            report = self.post('group-progress', batch=plan['batch'], run=result['run'])
            self.assertEqual([r['status'] for r in report['rows']], ['blocked'] * 3)
            lookup.assert_not_called()

    def test_expired_skipped_and_stopped_do_not_inherit_results(self):
        self.desk.handle('profile-save', dict(PROFILE, interval_min=10))
        plan = self.prepare()
        batch = plan['batch']
        first, second, _ = self.desk.listing()['items']
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.desk.handle('check', dict(PROFILE, ids=[first['id']]))
            self.desk.worker.join(5)
            self.desk._db['session'].execute("UPDATE personal SET expires='2001-01-01' WHERE id=?", (second['id'],))
            request = dict(batch=batch, approval=plan['approval'], confirm=True, profile=plan['profiles'][0]['token'])
            start = self.post('check-group', **request)
            self.desk.worker.join(5)
            report = self.post('group-progress', batch=batch, run=start['run'])
            self.assertEqual([r['status'] for r in report['rows']], ['skipped', 'expired', 'passed'])
            self.assertEqual((report['checked'], report['skipped']), (1, 2))
            self.post('check-group', 409, **request)
            self.assertEqual(self.post('check-group', 409, **dict(request, approval=start['approval']))['code'],
                             'interval_active')

        async def hold(*args, **kwargs):
            await asyncio.Event().wait()

        with patch.object(personal_check, 'check_one', hold):
            retry = self.post('check-group', batch=batch, approval=start['approval'], confirm=True, target=TARGET)
            self.post('stop-group', 409, batch=batch, run=start['run'])
            self.assertFalse(self.desk.stop.is_set())
            self.post('stop-group', batch=batch, run=retry['run'])
            self.desk.worker.join(5)
            report = self.post('group-progress', batch=batch, run=retry['run'])
            self.assertTrue(report['stopped'])
            self.assertEqual([r['status'] for r in report['rows']], ['pending', 'expired', 'pending'])

    def test_unchanged_review_excludes_foreign_labels_conflicts_and_missing_accounts(self):
        manual = self.desk.handle('preview', dict(text='http://manual.invalid:80'))
        self.desk.handle('import', dict(ticket=manual['ticket'], storage='session'))
        self.prepare()
        refresh = migration.NEXT + '\nhttp,manual.invalid,80,,'
        scope = self.compare(refresh)
        self.assertEqual(self.post('review-group', **scope)['lines'], [3])
        self.post('rotate', **scope, line=2, confirm=True)
        self.assertEqual(self.post('review-group', **self.compare(refresh))['lines'], [2, 3])
        self.assertIsNone(self.desk.worker)


class DesktopGroup(QuickStartFixture):
    def test_merge_confirm_repeat_and_reopen_unchanged_through_loopback(self):
        from playwright.sync_api import expect

        seen = []
        gate = threading.Event()

        class Proxy(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                token = self.headers['Proxy-Authorization'].split()[1]
                auth = base64.b64decode(token).decode()
                seen.append((self.path, auth))
                if auth.startswith('new:'):
                    gate.wait(10)
                self.send_response(201)
                self.send_header('Content-Length', '0')
                self.end_headers()

        server = ThreadingHTTPServer(('127.0.0.1', 0), Proxy)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 1)
        self.addCleanup(server.shutdown)
        self.addCleanup(gate.set)
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.app.personal.handle('profile-save', PROFILE)
        host = f'edge.invalid:{server.server_port}'
        first = f'http://changed:old@{host}\nhttp://same:kept@{host}'
        fresh = first.replace(':old@', ':replaced@') + f'\n\nhttp://new:fresh@{host}\nhttp://new:fresh@{host}'
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()

        def review(text):
            card.locator('input[type=file]').set_input_files(
                dict(name='list.txt', mimeType='text/plain', buffer=text.encode()))
            card.get_by_role('button', name='Review records').click()
            card.locator('select').first.select_option('session')

        def approve(name):
            self.page.once('dialog', lambda d: d.accept())
            card.get_by_role('button', name=name).click()

        review(first)
        card.get_by_role('checkbox').check()
        approve('Import to My proxies')
        expect(card.get_by_role('button', name='Review new accounts for checking')).to_be_visible()
        review(fresh)
        card.get_by_label('File record with a different password').select_option('1')
        card.get_by_role('checkbox').check()
        approve('Add new accounts and replace selected passwords')
        expect(card.get_by_role('button', name='Review new accounts for checking')).to_be_visible()
        start = 'Check all matching accounts'
        for i in range(3):
            if i == 2:
                review(fresh)
            if i != 1:
                card.get_by_role('button', name='Review all matching accounts').click()
                card.get_by_label('Saved check profile').select_option(index=1)
                expect(card).to_contain_text('Line 1, 2, 4')
            if i == 0:
                self.page.once('dialog', lambda d: d.dismiss())
                card.get_by_role('button', name=start).click()
                self.assertIsNone(self.app.personal.worker)
            approve(start)
            if i == 0:
                expect(card).to_contain_text('2 / 3')
                expect(card).to_contain_text('Line 4 · No result in this run')
                gate.set()
            expect(card.get_by_role('button', name=start)).to_be_enabled()
            expect(card).to_contain_text('3 / 3')
            expect(card.locator('li')).to_have_count(3)
            self.assertNotIn('edge.invalid', card.inner_text())
            self.assertEqual(len(seen), 3 * (i + 1))
        self.assertCountEqual(seen, [(TARGET, auth) for auth in ('changed:replaced', 'same:kept', 'new:fresh')] * 3)
        data = self.app.personal.listing()
        self.assertEqual(data['summary']['passed'], 3)
        self.assertTrue(all(r['history']['sites'][0]['profile_id'] == data['profiles'][0]['id'] for r in data['items']))
