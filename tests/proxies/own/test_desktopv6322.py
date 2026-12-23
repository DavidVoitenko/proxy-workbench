"""Saved site and exit evidence through the offline Desktop selection path."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history, profiles as personal_profiles
from tests.proxies.own import test_ipv6_target169 as literal, test_ipv6gateway208 as pinned
from tests.proxies.checks import test_personal_browser as browser
from tests.support.offline_guard import offline_network


def populate(desk):
    lines = [f'http://user{i}:private-pass@proxy.invalid:8080' for i in range(6)]
    ticket = desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
    rows = desk.handle('import', dict(ticket=ticket, storage='session'))['items']
    for name, spec in [('Site', dict(target=literal.TARGET)), ('Echo', pinned.SPEC),
                       ('Unpinned', dict(target=pinned.URL)), ('IPv4', dict(target='https://11.22.33.44/'))]:
        desk.handle('profile-save', dict(spec, storage='session', name=name))
    ids = [row['id'] for row in rows]
    echo, config, _ = personal_profiles.validate(pinned.SPEC)
    now = time.time()
    with desk.lock:
        conn = desk._db['session']

        def observe(index, age, service=False, family=6, status='passed'):
            rule = literal.TARGET if service else config['targets'][0]
            if not history.record(conn, ids[index], 1, rule, status, 1, now - age, family=family):
                raise AssertionError('Cannot save synthetic history')

        observe(0, 60, service=True, family=None)
        observe(0, 30)
        observe(1, 50, service=True)
        observe(1, 40)
        observe(1, 30, family=4)
        observe(2, 60, service=True)
        observe(2, 50, service=True, status='blocked')
        observe(2, 30)
        observe(3, 3631, service=True)
        observe(3, 30)
        observe(4, history.DAY + 30, service=True)
        observe(4, history.DAY + 40)
        observe(5, 60, service=True, status='timeout')
    return dict(ids=ids, expected_accesses=[['session', 1]] * len(ids),
                site_profile=history.profile_id(literal.TARGET), echo_profile=echo, window='24h', require='all')


class DesktopHistory(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.body = populate(self.desk)

    def report(self, **fields):
        return self.desk.handle('ipv6-history', dict(self.body, **fields))

    def test_exact_profiles_selection_positions_and_latest_attempts(self):
        profiles = self.desk.handle('list', {})['profiles']
        self.assertEqual({p['name'] for p in profiles if p.get('ipv6_history')}, {'Site', 'Echo'})
        self.desk._db['session'].execute('PRAGMA query_only=ON')
        report = self.report()
        for marker in ('proxy.invalid', 'private-', 'acc_', 'token', literal.HOST, pinned.URL,
                       self.body['site_profile'], self.body['echo_profile']):
            self.assertNotIn(marker, json.dumps(report))
        self.assertFalse(report['same_profile'])
        self.assertEqual(report['rows'][2]['site']['result'], 'site_failure')
        self.assertEqual(report['rows'][4]['site']['result'], 'stale')
        self.assertEqual(report['rows'][5]['echo']['result'], 'missing')
        self.assertEqual(report['rows'][5]['site']['result'], 'inconclusive')
        filters = {'all': [1, 2, 3, 4, 5, 6], 'site': [1, 2, 4], 'exit': [1, 3, 4],
                   'both': [1], 'ipv4': [2], 'missing': [6], 'apart': [4],
                   'exit-unknown': [5, 6], 'site-unknown': [5, 6]}
        self.assertEqual(report['counts'], {key: len(rows) for key, rows in filters.items()})
        for key, positions in filters.items():
            selected = self.report(require=key)
            self.assertEqual(selected['counts'], report['counts'])
            self.assertEqual([r['position'] for r in selected['rows']], positions)
        self.assertEqual(self.report(window='7d')['counts']['both'], 2)
        same = self.report(echo_profile=self.body['site_profile'], require='both')
        self.assertTrue(same['same_profile'])
        self.assertEqual([r['position'] for r in same['rows']], [2, 4])
        subset = self.report(ids=self.body['ids'][1::-1], expected_accesses=self.body['expected_accesses'][:2])
        self.assertEqual([r['echo']['exit_family'] for r in subset['rows']], [4, 6])

    def test_reject_partial_ids_changed_profiles_and_changed_logins(self):
        for fields in [dict(site_profile=self.body['site_profile'][:8]), dict(require=[]), dict(window=None),
                       dict(include_credentials=True), dict(echo_profile=history.profile_id(pinned.URL)),
                       dict(ids=self.body['ids'][:1] * 6), dict(expected_accesses=[['file', 1]] * 6)]:
            with self.assertRaises(personal.PersonalError):
                self.report(**fields)
        with self.assertRaises(personal.PersonalError):
            self.desk.handle('ipv6-history', {k: v for k, v in self.body.items() if k != 'expected_accesses'})
        self.desk.handle('rotate', dict(ids=self.body['ids'][:1], password='other-private-password'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.report()
        self.body['expected_accesses'][0] = ['session', 2]
        self.assertEqual(self.report()['counts']['both'], 0)
        self.desk.handle('profile-delete', dict(storage='session', id=self.body['echo_profile'], confirm=True))
        with self.assertRaisesRegex(personal.PersonalError, 'ipv6_history_changed'):
            self.report()

    def test_omissions_do_not_renumber_the_remaining_rows(self):
        conn = self.desk._db['session']
        first, second = self.body['ids'][:2]
        conn.execute("UPDATE personal SET status='delete_pending' WHERE id=?", (first,))
        conn.execute("UPDATE personal SET expires='2001-01-01' WHERE id=?", (second,))
        report = self.report()
        self.assertEqual(report['counts']['all'], 5)
        self.assertEqual(report['rows'][0]['position'], 2)

    @unittest.skipUnless(file_vault.supported(), 'Encrypted file support required')
    def test_same_profile_in_two_stores_then_one_locked_copy(self):
        self.desk.handle('vault-create', dict(password=pinned.PASSWORD, confirm=True))
        self.desk.handle('profile-save', dict(pinned.SPEC, storage='file', name='Second echo'))
        ticket = self.desk.handle('preview', dict(text='http://other.invalid:8080'))['ticket']
        added = self.desk.handle('import', dict(ticket=ticket, storage='file'))
        item, = (row for row in added['items'] if row['storage'] == 'file')
        self.body['ids'].append(item['id'])
        self.body['expected_accesses'].append(['file', 1])
        self.assertEqual(self.report()['counts']['all'], 7)
        self.desk.handle('profile-delete', dict(storage='session', id=self.body['echo_profile'], confirm=True))
        with patch.object(file_vault.FileVault, 'require_current', side_effect=file_vault.VaultError('vault_changed')):
            with self.assertRaisesRegex(personal.PersonalError, 'vault_changed'):
                self.report()
        self.desk.handle('vault-lock', {})
        with self.assertRaisesRegex(personal.PersonalError, 'ipv6_history_changed'):
            self.report()
        self.desk.handle('vault-unlock', dict(password=pinned.PASSWORD))
        self.assertEqual(self.report()['counts']['both'], 1)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DesktopHistoryChrome(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.body = populate(self.desk)
        self.panel = self.page.locator('#personal-proxies')
        self.form = self.panel.locator('#personal-ipv6-history')
        self.open = self.button(self.panel, 'IPv6 site and exit history')
        self.compare = self.button(self.form, 'Compare saved checks')
        self.picker = self.form.get_by_label('Filter results')
        self.mark = self.button(self.form, 'Keep only matching rows selected')
        self.rows = self.form.locator('tbody tr')

    def review(self):
        from playwright.sync_api import expect
        self.button(self.panel, 'My proxies').click()
        expect(self.open).to_be_disabled()
        self.panel.get_by_role('checkbox', name='All', exact=True).check()
        self.open.click()
        site = self.form.get_by_label('Site profile')
        expect(site).to_contain_text('Site · ')
        expect(site).not_to_contain_text('Unpinned')
        expect(self.compare).to_be_disabled()
        site.select_option(self.body['site_profile'])
        self.form.get_by_label('Echo profile').select_option(self.body['echo_profile'])
        with self.page.expect_response(lambda r: r.url.endswith('/api/personal/ipv6-history')) as pending:
            self.compare.click()
        reply = pending.value
        self.assertEqual(reply.request.post_data_json, self.body)
        for marker in (literal.HOST, 'private-', '.invalid', 'acc_', self.body['echo_profile']):
            self.assertNotIn(marker, reply.text())
            self.assertNotIn(marker, self.form.inner_text())
        expect(self.rows).to_have_count(6)
        expect(self.rows.nth(1)).to_contain_text('Echo saw IPv4')
        expect(self.rows.nth(2)).to_contain_text('Site refused')
        expect(self.rows.nth(3)).to_contain_text('More than an hour apart')
        expect(self.rows.nth(4)).to_contain_text('Outside the time window')
        expect(self.rows.nth(5)).to_contain_text('No retained attempt')

    def test_ordinary_entry_point_filter_window_selection_and_page_refresh(self):
        from playwright.sync_api import expect
        self.review()
        self.picker.select_option('both')
        expect(self.rows).to_have_count(1)
        self.form.get_by_role('combobox', name='Checked', exact=True).select_option('7d')
        expect(self.rows).to_have_count(0)
        self.compare.click()
        self.picker.select_option('both')
        expect(self.rows).to_have_count(2)
        with self.page.expect_download() as downloaded:
            self.button(self.form, 'Refresh and download JSON').click()
        content = downloaded.value.path().read_text()
        for marker in ('private-', 'acc_', '.invalid', 'token', literal.HOST, pinned.URL,
                       self.body['site_profile'], self.body['echo_profile']):
            self.assertNotIn(marker, content)
        report = json.loads(content)
        self.assertEqual((report['require'], report['window'], report['counts']['all']), ('both', '7d', 6))
        self.assertEqual([row['list_row'] for row in report['rows']], [1, 5])
        expect(self.rows).to_have_count(2)
        self.mark.click()
        expect(self.form).to_have_count(0)
        expect(self.panel.locator('tbody input:checked')).to_have_count(2)
        for position in (1, 5):
            expect(self.panel.get_by_role('checkbox', name=str(position), exact=True)).to_be_checked()
        self.page.reload()
        self.review()
        self.form.get_by_label('Echo profile').select_option('')
        self.compare.click()
        self.picker.select_option('ipv4')
        expect(self.mark).to_be_disabled()
        expect(self.rows).to_have_count(0)
        self.picker.select_option('both')
        expect(self.rows).to_have_count(2)
        self.panel.get_by_role('checkbox', name='2', exact=True).uncheck()
        expect(self.form).to_have_count(0)

    def test_selection_rechecks_newer_failure_before_narrowing(self):
        from playwright.sync_api import expect
        self.review()
        self.picker.select_option('both')
        with self.desk.lock:
            self.assertTrue(history.record(self.desk._db['session'], self.body['ids'][0], 1,
                                           literal.TARGET, 'blocked', 1, time.time() - 1))
        self.mark.click()
        expect(self.form).to_contain_text('Selection unchanged')
        expect(self.rows).to_have_count(0)
        expect(self.panel.locator('tbody input:checked')).to_have_count(6)
        self.compare.click()
        self.picker.select_option('both')
        expect(self.mark).to_be_disabled()
        self.button(self.form, 'Refresh table').click()
        expect(self.form).to_have_count(0)
        expect(self.open).to_be_disabled()

    def test_missing_profiles_and_different_list_positions(self):
        from playwright.sync_api import expect
        self.button(self.panel, 'My proxies').click()
        for position in (2, 4):
            self.panel.get_by_role('checkbox', name=str(position), exact=True).check()
        self.open.click()
        self.form.get_by_label('Site profile').select_option(self.body['site_profile'])
        self.form.get_by_label('Echo profile').select_option(self.body['echo_profile'])
        self.compare.click()
        self.picker.select_option('apart')
        expect(self.rows.locator('td').first).to_have_text('4')
        self.mark.click()
        expect(self.panel.locator('tbody input:checked')).to_have_count(1)
        expect(self.panel.get_by_role('checkbox', name='4', exact=True)).to_be_checked()
        for key in ('site_profile', 'echo_profile'):
            self.desk.handle('profile-delete', dict(storage='session', id=self.body[key], confirm=True))
        self.button(self.panel, 'My proxies').click()
        self.panel.get_by_role('checkbox', name='All', exact=True).check()
        self.open.click()
        expect(self.form).to_contain_text('Save an HTTPS profile')
        expect(self.compare).to_have_count(0)
