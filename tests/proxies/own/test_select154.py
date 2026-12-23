"""Reusable private check selections. All accesses and measurements are synthetic."""
import asyncio
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, check as personal_check, history as personal_history
from tests.support.offline_guard import offline_network


SITE = 'https://service.invalid/ready'


def add(desk, count, storage='system', *, text=None, **meta):
    text = text or '\n'.join(f'http://test{i}.invalid:{8100+i}' for i in range(count))
    plan = desk.handle('preview', dict(text=text))
    result = desk.handle('import', dict(ticket=plan['ticket'], storage=storage, provider='Example', **meta))
    assert result['added'] == count
    return [row for row in result['items'] if row['storage'] == storage]


def record(desk, row, age, target=SITE, status='passed'):
    conn = desk._db[row['storage']]
    stamp = time.time() - age
    if not personal_history.record(conn, row['id'], row['revision'], target, status, 5, stamp):
        raise AssertionError('Failed to seed a private measurement')
    conn.execute('UPDATE personal SET checked_at=?,status=?,latency_ms=5 WHERE id=?', (stamp, status, row['id']))


def scope(rows):
    return dict(storage=rows[0]['storage'], ids=[row['id'] for row in rows],
                expected_accesses=[[row['storage'], row['revision']] for row in rows])


def review(rows, age=30, keep=False, **spec):
    return dict(scope(rows), action='preview', spec=dict(target=SITE, **spec), age_min=age, keep_remaining=keep)


class Selection(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)

    def request(self, **body):
        return self.desk.handle('check-selection', body)

    def approval(self, body):
        result = self.request(**body)
        self.assertTrue(result['token'])
        return dict(body, action='start', token=result['token'], confirm=True)

    def test_age_is_profile_specific_and_only_admitted_rows_reach_the_worker(self):
        rows = add(self.desk, 4)
        record(self.desk, rows[1], 120)
        record(self.desk, rows[2], 3600)
        record(self.desk, rows[3], 90, SITE + '/other')
        new = self.request(**review(rows, age=None))
        self.assertEqual([r['skipped'] for r in new['rows']], [None, 'checked', 'checked', 'checked'])
        due = self.request(**review(rows, interval_min=90))
        self.assertEqual([r['skipped'] for r in due['rows']], [None, 'recent', 'interval', None])
        self.assertIsNone(due['rows'][3]['checked_at'])
        self.assertEqual(self.request(**review(rows, contains='different rule'))['count'], 4)
        allowed = self.approval(review(rows))
        self.assertIsNone(self.desk.worker)
        with patch.object(personal_check, 'check_one', return_value=('passed', 5, None, 'passed', 0, None)) as sent:
            self.assertTrue(self.request(**allowed)['started'])
            self.desk.worker.join(5)
        self.assertEqual([call.args[1].id for call in sent.await_args_list], [rows[i]['id'] for i in (0, 2, 3)])
        self.assertEqual(self.desk.progress, dict(checked=3, total=3, skipped=1))
        self.assertIsNone(self.request(**review(rows))['token'])

    def test_each_local_exclusion_is_visible_and_sends_nothing(self):
        rows = add(self.desk, 11, limit_mb=1)
        conn = self.desk._db['system']
        conn.execute("UPDATE personal SET expires='2000-01-01' WHERE id=?", (rows[0]['id'],))
        for i, status in enumerate(('auth_failed', 'auth_required', 'delete_pending'), 1):
            conn.execute('UPDATE personal SET status=? WHERE id=?', (status, rows[i]['id']))
        for age in (90, 60, 30):
            record(self.desk, rows[4], age, status='proxy_error')
        record(self.desk, rows[5], -3600)
        (self.home / 'denylist.txt').write_text(rows[6]['proxy'] + '\n', encoding='utf-8')
        conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY, bytes INTEGER)')
        conn.execute('CREATE TABLE private_holds(id TEXT PRIMARY KEY, ceiling INTEGER)')
        conn.execute('INSERT INTO private_traffic VALUES(?,1000000)', (rows[7]['id'],))
        conn.execute('INSERT INTO private_holds VALUES(?,1000000)', (rows[8]['id'],))
        record(self.desk, rows[9], 60, SITE + '/other')
        conn.execute('UPDATE personal_history SET trimmed_at=? WHERE id=?', (time.time() - 120, rows[9]['id']))
        with patch.object(self.desk, 'listener', SimpleNamespace(access_id=rows[10]['id'])):
            result = self.request(**review(rows))
        self.assertEqual([r['skipped'] for r in result['rows']],
                         ['expired', 'auth_failed', 'auth_required', 'delete_pending', 'quarantine',
                          'future', 'blocked', 'limit', 'limit', 'incomplete', 'active'])
        self.assertEqual(result['count'], 0)
        self.assertIsNone(result['token'])
        self.assertIsNone(self.desk.worker)

    def test_no_substitution_after_measurement_rotation_removal_or_replacement(self):
        text = 'http://first:private-marker@same.invalid:8111\nhttp://second:other@same.invalid:8111'
        rows = add(self.desk, 2, text=text)[::-1]
        save = dict(scope(rows), action='save', confirm=True, token='')
        entry, = self.request(**save)['check_lists']
        restore = dict(action='restore', storage='system', token=entry['token'])
        record(self.desk, rows[1], 120)
        self.assertEqual(self.request(**restore), dict(ids=save['ids'], expected_accesses=save['expected_accesses']))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**save)
        replacement, = self.request(**dict(save, token=entry['token']))['check_lists']
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**dict(restore, action='forget', confirm=True))
        restore['token'] = replacement['token']
        conn = self.desk._db['system']
        # A replaced vault handle must fail even if the cached revision did not move.
        original = self.desk._store('system').require(rows[0]['id']).secret_ref
        conn.execute('UPDATE accesses SET secret_ref=? WHERE id=?', ('sec_' + '0' * 32, rows[0]['id']))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**restore)
        conn.execute('UPDATE accesses SET secret_ref=? WHERE id=?', (original, rows[0]['id']))
        self.desk.handle('rotate', dict(ids=[rows[1]['id']], password='new-password'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**restore)
        self.request(**dict(restore, action='forget', confirm=True))
        only, = self.request(**dict(scope(rows[:1]), action='save', token='', confirm=True))['check_lists']
        self.desk.handle('delete', dict(ids=[rows[0]['id']]))
        add(self.desk, 1, text='http://third:new@same.invalid:8111')
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**dict(restore, token=only['token']))
        self.assertIsNone(self.desk.worker)

    def test_confirmation_is_one_use_and_bound_to_the_exact_preview(self):
        rows = add(self.desk, 2)
        body = review(rows)
        for change in (scope(rows[::-1]), scope(rows[:1]), dict(spec=dict(target=SITE + '/other')),
                       dict(age_min=None), dict(keep_remaining=True)):
            with self.subTest(change=change):
                start = self.approval(body)
                with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
                    self.request(**dict(start, **change))
                with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
                    self.request(**start)
        start = self.approval(body)
        with patch.object(time, 'monotonic', return_value=time.monotonic() + personal.PREVIEW_SECONDS + 1):
            with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
                self.request(**start)
        start = self.approval(body)
        self.request(**scope(rows[:1]), action='save', confirm=True, token='')
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**start)
        start = self.approval(body)
        record(self.desk, rows[1], 90)
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**start)
        start = self.approval(body)
        (self.home / 'denylist.txt').write_text(rows[0]['proxy'], encoding='utf-8')
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**start)
        self.assertIsNone(self.desk.worker)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file support required')
    def test_locked_file_hides_selection_and_revokes_both_tokens(self):
        password = 'local-test-password'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        rows = add(self.desk, 2, storage='file')
        saved, = self.request(**scope(rows), action='save', token='', confirm=True)['check_lists']
        start = self.approval(review(rows, keep=True))
        self.desk.handle('vault-lock', {})
        self.assertEqual(self.desk.handle('list', {})['check_lists'], [])
        self.assertNotIn(b'test0.invalid', (self.home / file_vault.FILENAME).read_bytes())
        self.desk.handle('vault-unlock', dict(password=password))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(action='restore', storage='file', token=saved['token'])
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.request(**start)
        current, = self.desk.handle('list', {})['check_lists']
        self.assertEqual(self.request(action='restore', storage='file', token=current['token'])['ids'],
                         scope(rows)['ids'])
        self.assertIsNone(self.desk.worker)

    def test_saved_tail_rejects_profile_change_exhaustion_and_new_measurements(self):
        rows = add(self.desk, 2, limit_mb=1)
        start = self.approval(review(rows, keep=True))
        with patch.object(personal_check, 'check_one', side_effect=asyncio.CancelledError):
            self.request(**start)
            self.desk.worker.join(5)
        plan, = self.desk.handle('list', {})['saved_checks']
        self.assertEqual(plan['pending'], 2)
        resume = dict(token=plan['token'], target=SITE, confirm=True)
        with self.assertRaisesRegex(personal.PersonalError, 'check_plan_exists'):
            self.request(**review(rows))
        with self.assertRaisesRegex(personal.PersonalError, 'check_profile_changed'):
            self.desk.handle('check-resume', dict(resume, target=SITE + '/other'))
        conn = self.desk._db['system']
        conn.execute('CREATE TABLE private_holds(id TEXT PRIMARY KEY, ceiling INTEGER)')
        conn.execute('INSERT INTO private_holds VALUES(?,1000000)', (rows[1]['id'],))
        with self.assertRaisesRegex(personal.PersonalError, 'budget_exhausted'):
            self.desk.handle('check-resume', resume)
        conn.execute('DELETE FROM private_holds')
        record(self.desk, rows[1], 60)
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.desk.handle('check-resume', resume)
        self.assertEqual(self.desk.handle('list', {})['saved_checks'], [plan])


class SelectionHTTP(unittest.TestCase):
    def test_owner_route_limits_confirmation_scope_and_redaction(self):
        from tests.support.web_support import ServerFixture
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        server = ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = secrets.MemoryVault
        rows = add(desk, 1000)
        session = add(desk, 1, storage='session', text='http://owner:private-marker@same.invalid:8111')
        route = '/api/personal/check-selection'
        post = server.client.post
        plan = review(rows)
        response = post(route, json=plan)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['count'], 1000)
        self.assertNotIn(rows[0]['proxy'], response.text)
        self.assertNotIn(rows[0]['id'], response.text)
        self.assertNotIn(SITE, response.text)
        save = dict(scope(session), action='save', confirm=True, token='')
        entry, = post(route, json=save).json()['check_lists']
        self.assertEqual(set(entry), {'storage', 'count', 'token'})
        salt, tags = desk._db['session'].execute('SELECT salt,members FROM private_check_list').fetchone()
        self.assertEqual((len(salt), len(tags)), (16, 32))
        preview = review(session)
        for data, code in (
                ({}, 'invalid_request'),
                (dict(preview, action='start', token='absent'), 'confirmation_required'),
                (dict(preview, action='start', token='absent', confirm=True), 'check_selection_changed'),
                (dict(save, confirm=1), 'confirmation_required'),
                (save, 'check_selection_changed'),
                (dict(preview, extra='private-marker'), 'invalid_request'),
                (dict(preview, spec=dict(target=SITE, retry_quarantined=True)), 'invalid_request'),
                (dict(preview, spec=dict(target='https://owner:private-marker@service.invalid')), 'invalid_target'),
                (dict(preview, spec=dict(target='https://127.0.0.1/')), 'invalid_target'),
                (dict(preview, age_min=False), 'invalid_request'),
                (dict(preview, age_min=14), 'invalid_request'),
                (dict(preview, age_min=10081), 'invalid_request'),
                (dict(preview, keep_remaining=True), 'check_plan_storage'),
                (dict(preview, ids=[]), 'invalid_selection'),
                (review(session * 2), 'invalid_selection'),
                (review(session + rows), 'invalid_selection'),
                (review(session + rows[:1]), 'mixed_storage'),
                (dict(preview, expected_accesses=[['session', True]]), 'check_selection_changed')):
            with self.subTest(code=code):
                reply = post(route, json=data)
                self.assertEqual(reply.status_code, 400, reply.text)
                self.assertEqual(reply.json()['code'], code)
                self.assertNotIn('private-marker', reply.text)
        for raw, status in ((b'{"action":"save","action":"preview"}', 400), (b' ' * (256 * 1024 + 1), 413)):
            reply = post(route, content=raw, headers={'Content-Type': 'application/json'})
            self.assertEqual(reply.status_code, status)
            self.assertEqual(reply.json()['code'], 'invalid_request')
        self.assertIsNone(desk.worker)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SelectionDesktop(unittest.TestCase):
    def setUp(self):
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)

    def test_select_preview_stop_and_resume_the_saved_tail(self):
        from playwright.sync_api import expect
        from proxy_workbench.web.app import App
        desk = self.server.app.personal
        desk._factory = secrets.MemoryVault
        rows = add(desk, 4)
        record(desk, rows[1], 120)
        record(desk, rows[2], 3600)
        desk.handle('provider-limits', dict(limits={'Example': 1}))
        sent = []
        waiting = threading.Event()

        async def service(store, access, endpoint, config, *args):
            sent.append((access.id, config['targets'][0]['url']))
            if len(sent) == 2:
                waiting.set()
                await asyncio.sleep(15)
            return 'passed', 5, None, 'passed', 0, None

        self.enterContext(patch.object(personal_check, 'check_one', service))
        panel = self.page.locator('#personal-proxies')
        controls = panel.locator('#personal-check-selection')
        boxes = panel.locator('tbody input[type=checkbox]')

        def button(name):
            return panel.get_by_role('button', name=name, exact=True)

        button('My proxies').click()
        expect(boxes).to_have_count(4)
        # Deliberately leave one unchecked account outside the saved list.
        for i in (0, 1, 2):
            boxes.nth(i).check()
        controls.locator('summary').click()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        button('Save selection').click()
        expect(button('Restore selection')).to_have_count(0)
        self.page.on('dialog', lambda dialog: dialog.accept())
        button('Save selection').click()
        expect(button('Restore selection')).to_be_visible()
        panel.get_by_label('Current status').select_option('unchecked')
        expect(boxes).to_have_count(2)
        button('Restore selection').click()
        expect(boxes).to_have_count(4)
        expect(panel.locator('tbody input:checked')).to_have_count(3)
        expect(boxes.nth(3)).not_to_be_checked()
        panel.get_by_label('Site to check', exact=True).fill(SITE)
        controls.locator('summary').click()
        mode = controls.get_by_role('combobox')
        mode.select_option('new')
        button('Preview selected checks').click()
        expect(controls).to_contain_text('To check 1 · Skipped 2')
        expect(controls.locator('li').nth(1)).to_contain_text('Already checked')
        mode.select_option('due')
        expect(button('Check eligible entries')).to_have_count(0)
        age = controls.get_by_role('spinbutton')
        age.fill('30')
        button('Preview selected checks').click()
        expect(controls).to_contain_text('To check 2 · Skipped 1')
        expect(controls.locator('li').nth(1)).to_contain_text('Recent result for this profile')
        panel.get_by_label('Keep unfinished checks after restarting Desktop').check()
        expect(button('Check eligible entries')).to_have_count(0)
        button('Preview selected checks').click()
        expect(button('Check eligible entries')).to_be_enabled()
        self.assertEqual(sent, [])
        button('Check eligible entries').click()
        self.assertTrue(waiting.wait(5))
        button('Stop check').click()
        expect(panel).to_contain_text('1 of 2 checks still pending')
        self.assertEqual(sent, [(rows[i]['id'], SITE) for i in (0, 2)])
        self.assertEqual(desk.handle('list', {})['items'][0]['status'], 'passed')

        # Restart Desktop on the same loopback port with a new owner token.
        url = self.page.url
        self.page.goto('about:blank')
        self.server.app.close()
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            self.server.server.app = App(self.home, execute_jobs=False)
        self.server.app._gui_port = self.server.server.server_port
        desk = self.server.app.personal
        desk._factory = secrets.MemoryVault
        desk.schedule.background = False
        self.page.goto(url)
        button('My proxies').click()
        expect(panel).to_contain_text('1 of 2 checks still pending')
        self.assertIsNone(desk.worker)
        panel.get_by_label('Site to check', exact=True).fill(SITE)
        button('Continue saved check').click()
        expect(panel).to_contain_text('1 / 1')
        expect(button('Continue saved check')).to_have_count(0)
        self.assertEqual(sent, [(rows[i]['id'], SITE) for i in (0, 2, 2)])
        button('Restore selection').click()
        expect(panel.locator('tbody input:checked')).to_have_count(3)
        controls.locator('summary').click()
        button('Preview selected checks').click()
        expect(controls).to_contain_text('To check 0 · Skipped 3')
        expect(button('Check eligible entries')).to_be_disabled()
        button('Forget saved selection').click()
        expect(button('Restore selection')).to_have_count(0)
        view = desk.handle('list', {})
        self.assertEqual(view['check_lists'], [])
        self.assertEqual(view['saved_checks'], [])
        self.assertEqual([row['status'] for row in view['items']], ['passed'] * 3 + ['unchecked'])
