"""Two latest Desktop IPv6 confirmations. Only disposable loopback TLS fixtures."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair
from proxy_workbench.base import local_network
from proxy_workbench.proxies.own import desk as personal, check as personal_check, check_ipv6 as ipv6
from tests.proxies.own import test_ipv6desk219 as desktop, test_geo231 as export, test_pairdesk235 as retry


PASS = [(200, ipv6.PEER_FAMILY[6]), (200, b'page')]
EXIT = [(200, ipv6.PEER_FAMILY[6]), (404, b'')]
SITE = [(200, ipv6.PEER_FAMILY[4]), (200, b'page')]


class Consecutive(unittest.TestCase):
    _serve = desktop.DesktopSite._serve
    access = desktop.DesktopSite.access
    preview = desktop.DesktopSite.preview
    approved = desktop.DesktopSite.approved
    run_pair = desktop.DesktopSite.run_pair
    history = desktop.DesktopSite.history
    request = retry.DesktopRecheck.request
    review = retry.DesktopRecheck.review
    repeat = retry.DesktopRecheck.repeat
    download = export.DesktopExport.request
    export = export.DesktopExport.export

    def setUp(self):
        desktop.DesktopSite.setUp(self)
        self.enterContext(patch.object(ipv6_pair, 'RATE', 100))

    def test_per_mode_and_access_no_mixing_or_replay(self):
        server = self._serve(PASS + EXIT + SITE + EXIT + PASS * 3 + SITE)
        self.access(server.server_port, 4)
        before = self.run_pair()
        self.assertFalse(any(before['repeated_positions'].values()))
        latest = self.run_pair()
        self.assertEqual(latest['repeated_positions'], dict(exit_ipv6=[1, 2], target_ipv6=[1, 3], both_ipv6=[1]))
        self.assertEqual(latest['rows'][0]['previous_started'], before['started'])
        self.assertTrue(all(marker not in json.dumps(latest)
                            for marker in ('hidden', 'proxy.invalid', 'example.test', '127.0.0.1')))
        with patch.object(personal_check, 'resolve_address', side_effect=AssertionError('DNS')):
            with patch.object(self.desk, 'export') as render:
                body = self.download(latest, 'two_exit', 1, 2)
                with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                    self.export(body, confirm_credentials=False)
                for changes in [dict(require='exit'), dict(require='two_site'), dict(run=before['run']),
                                dict(select=[latest['rows'][0]['export_tokens']['exit']])]:
                    with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                        self.export(body, **changes)
                render.assert_not_called()
            for mode, choices in [('two_exit', [2, 1]), ('two_site', [1, 3]), ('two_both', [1])]:
                result = self.export(self.download(latest, mode, *choices))
                self.assertEqual(result['filename'], 'my-proxies-ipv6-' + mode + '.txt')
                self.assertEqual([line.split(':')[1] for line in result['content'].splitlines()],
                                 [f'//hidden{i-1}' for i in choices])
        self.assertEqual(len(server.requests), 16)

    def test_last_run_is_per_access_not_per_selection(self):
        server = self._serve(PASS * 4 + SITE)
        self.access(server.server_port, 2)
        self.run_pair()
        prior = self.run_pair()
        full, original = self.selection, self.spec
        self.selection = {key: values[:1] for key, values in full.items()}
        self.spec = dict(original, **self.selection)
        self.run_pair()
        self.selection, self.spec = full, original
        newest, second, first = self.history()
        self.assertEqual(newest['repeated_positions']['target_ipv6'], [1])
        self.assertFalse(newest['repeated_positions']['both_ipv6'])
        self.assertEqual(second['run'], prior['run'])
        self.assertEqual(second['repeated_positions']['both_ipv6'], [2])
        self.assertFalse(any(first['repeated_positions'].values()))
        with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
            self.export(self.download(prior, 'two_both', 1, 2))
        self.assertIn('hidden1', self.export(self.download(second, 'two_both', 2))['content'])

    def test_recheck_cannot_count_twice_or_skip_a_newer_failure(self):
        server = self._serve(EXIT + [(200, b'page')] + PASS + [(403, b'')])
        self.access(server.server_port)
        first = self.run_pair()
        fixed = self.repeat(self.review(first, (0, 'site')))
        self.assertFalse(any(fixed['repeated_positions'].values()))
        second = self.run_pair()
        body = self.download(second, 'two_both', 1)
        self.run_pair()
        self.assertFalse(any(any(run['repeated_positions'].values()) for run in self.history()))
        with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
            self.export(body)
        self.assertEqual(len(server.requests), 6)

    def test_same_short_code_never_substitutes_for_original_target_or_socket(self):
        server = self._serve(PASS * 3)
        self.access(server.server_port)
        first = self.run_pair()
        self.spec['target'] += '2'
        changed = self.run_pair()
        conn = self.desk._db['session']
        with conn:
            conn.execute('UPDATE private_family_checks SET code=? WHERE run=?', (changed['code'], first['run']))
        self.assertFalse(any(self.history()[0]['repeated_positions'].values()))
        connected = ipv6.PairNetwork.connected

        def alternate(network, stream):
            original = stream.get_extra_info

            def extra(name):
                return ('other', 1234) if name == 'client_addr' else original(name)

            with patch.object(stream, 'get_extra_info', extra):
                connected(network, stream)
        with patch.object(ipv6.PairNetwork, 'connected', alternate):
            latest = self.run_pair()
        self.assertEqual(latest['matching_positions']['both_ipv6'], [1])
        self.assertFalse(any(latest['repeated_positions'].values()))

    def test_missing_link_and_edited_or_overlapping_records_are_never_confirmations(self):
        server = self._serve(PASS * 2)
        self.access(server.server_port)
        first = self.run_pair()
        latest = self.run_pair()
        body = self.download(latest, 'two_both', 1)
        conn = self.desk._db['session']
        for sql, params in [
            ('UPDATE private_family_checks SET started=? WHERE run=?', (latest['started'], first['run'])),
            ('UPDATE private_family_binding SET path=zeroblob(32) WHERE run=?', (first['run'],)),
            ("UPDATE private_family_checks SET status='blocked' WHERE run=? AND version=6", (first['run'],)),
            ('DELETE FROM private_family_links', ()),
        ]:
            with self.subTest(sql=sql):
                conn.execute('BEGIN')
                try:
                    conn.execute(sql, params)
                    self.assertFalse(any(self.history()[0]['repeated_positions'].values()))
                    with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                        self.export(body)
                finally:
                    conn.rollback()
        self.assertEqual(self.export(body)['filename'], 'my-proxies-ipv6-two_both.txt')

    @unittest.skipUnless(personal.file_vault.supported(), 'Encrypted store unavailable')
    def test_vault_history_rechecked_for_prior_age_network_policy_and_revision(self):
        server = self._serve(PASS * 2)
        password = 'fixture-password'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        self.access(server.server_port, storage='file')
        before = self.run_pair()
        latest = self.run_pair()
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual(self.history()[0], latest)
        body = self.download(latest, 'two_both', 1)
        with patch.object(time, 'time', return_value=(before['started'] + latest['started']) / 2 + 3600):
            with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                self.export(body)
        with patch.object(local_network, 'route_addresses', return_value=('changed',)):
            with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                self.export(body)
        original = self.desk.export

        def deny(*args):
            result = original(*args)
            (self.home / 'denylist.txt').write_text(f'http://proxy.invalid:{server.server_port}')
            return result

        with patch.object(self.desk, 'export', deny):
            with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                self.export(body)
        (self.home / 'denylist.txt').write_text('')
        self.desk.handle('rotate', dict(self.selection, password='new-fixture'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.export(body)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_filters_reset_and_download(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        server = self._serve(PASS + EXIT + SITE + PASS * 3)
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port, 3)
        self.run_pair()
        self.run_pair()
        area = self.page.locator('#personal-proxies')
        PersonalBrowser.button(area, 'My proxies').click()
        for i in range(1, 4):
            area.get_by_label(str(i), exact=True).check()
        PersonalBrowser.button(area, 'Check site and IPv6 exit').click()
        PersonalBrowser.button(area, 'Paired check history').click()
        picker = area.get_by_label('Filter results')
        table = area.get_by_role('table').filter(has_text='Exit seen by echo')
        download = PersonalBrowser.button(area, 'Download selected IPv6 matches (.txt)')
        for key, rows in [('two_exit_ipv6', ['1', '2']), ('two_target_ipv6', ['1', '3']), ('two_both_ipv6', ['1'])]:
            picker.select_option(key)
            expect(table.locator('tbody tr:visible td:first-child')).to_have_text(rows)
            expect(table).to_contain_text('Previous run started')
            expect(download).to_be_disabled()
            area.get_by_label('Select all eligible rows').check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.page.expect_download() as event:
            download.click()
        self.assertEqual(event.value.suggested_filename, 'my-proxies-ipv6-two_both.txt')
        self.assertEqual(event.value.path().read_text(), f'http://hidden0:hiddenpw@proxy.invalid:{server.server_port}\n')
        self.assertEqual(len(server.requests), 12)
