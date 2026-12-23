"""Dual-target history and downloads over disposable loopback TLS only."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair
from proxy_workbench.base import local_network
from proxy_workbench.proxies.own import desk as personal, check as personal_check, check_ipv6 as ipv6
from tests.proxies.own import test_pairdesk198 as desktop, test_geo231 as download


PASS = [(200, b'ok')] * 2
FAIL = [(200, b'ok'), (404, b'')]
ECHO = [(200, ipv6.PEER_FAMILY[4]), (200, ipv6.PEER_FAMILY[6])]


class DualHistory(unittest.TestCase):
    _serve = desktop.DesktopPair._serve
    access = desktop.DesktopPair.access
    preview = desktop.DesktopPair.preview
    history = desktop.DesktopPair.history
    run_pair = desktop.DesktopPair.run_pair
    request = download.DesktopExport.request
    export = download.DesktopExport.export

    def setUp(self):
        desktop.DesktopPair.setUp(self)
        self.enterContext(patch.object(ipv6_pair, 'RATE', 100))

    def approved(self):
        values = [self.spec[k] for k in ('target', 'ipv4', 'ipv6')]
        return dict(self.spec, action='start', ticket=self.preview()['ticket'], trust_proxies=True,
                    confirm_owned=values)

    def test_each_access_needs_four_passes_and_both_starts(self):
        server = self._serve(PASS + FAIL + PASS * 4 + [(403, b'')])
        self.access(server.server_port, 3)
        first = self.run_pair()
        self.assertEqual(first['repeated_positions']['dual'], [])
        latest = self.run_pair()
        self.assertEqual(latest['repeated_positions']['dual'], [1, 3])
        self.assertEqual(latest['rows'][2]['previous_started'], first['started'])
        starts = list(map(tuple, self.desk._db['session'].execute('SELECT * FROM private_dual_starts')))
        for marker in ('proxy.invalid', 'hidden', 'echo.example.test', desktop.V4, desktop.V6):
            self.assertNotIn(marker, json.dumps(latest))
            self.assertNotIn(marker, str(starts))
        body = self.request(latest, 'two_dual', 3, 1)
        with patch.object(personal_check, 'resolve_address', side_effect=AssertionError('unexpected DNS')):
            with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                self.export(body, confirm_credentials=False)
            for change in [dict(require='two_both'), dict(run=first['run']), dict(ids=self.selection['ids'][::-1])]:
                with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                    self.export(body, **change)
            result = self.export(body)
            self.assertEqual([line.split(':')[1] for line in result['content'].splitlines()], ['//hidden2', '//hidden0'])
        # A refusal stops the queue before even the first request on rows 2 and 3.
        self.run_pair()
        self.assertFalse(any(r['repeated_positions']['dual'] for r in self.history()))
        with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
            self.export(self.request(latest, 'two_dual', 3))
        self.assertEqual(len(server.requests), 13)

    def test_latest_per_access_and_no_fallback_to_older_passes(self):
        server = self._serve(PASS * 4 + FAIL + PASS * 2)
        self.access(server.server_port, 2)
        self.run_pair()
        latest = self.run_pair()
        selected = self.selection
        self.selection = {k: v[:1] for k, v in selected.items()}
        self.spec.update(self.selection)
        self.run_pair()
        self.assertEqual(self.run_pair()['repeated_positions']['dual'], [])
        self.assertEqual(self.run_pair()['repeated_positions']['dual'], [1])
        self.selection = selected
        self.spec.update(selected)
        runs = self.history()
        self.assertEqual(runs[0]['repeated_positions']['dual'], [1])
        previous = next(r for r in runs if r['run'] == latest['run'])
        self.assertEqual(previous['repeated_positions']['dual'], [2])
        self.assertIn('hidden1', self.export(self.request(previous, 'two_dual', 2))['content'])
        with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
            self.export(self.request(latest, 'two_dual', 1))
        self.assertEqual(len(server.requests), 14)

    def test_profile_modes_and_unverified_echo_cannot_supply_a_confirmation(self):
        server = self._serve(PASS * 2 + ECHO * 2 + ECHO[::-1])
        self.access(server.server_port)
        first = self.run_pair()
        self.spec['target'] += '/other'
        latest = self.run_pair()
        conn = self.desk._db['session']
        with conn:
            conn.execute('UPDATE private_family_checks SET code=? WHERE run=?', (latest['code'], first['run']))
        self.assertFalse(self.history()[0]['repeated_positions']['dual'])
        self.spec['target_echo'] = True
        self.assertFalse(self.run_pair()['repeated_positions']['dual'])
        last = self.run_pair()
        self.assertEqual(last['repeated_positions']['dual'], [1])
        with patch.object(local_network, 'route_addresses', return_value=('changed',)):
            with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                self.export(self.request(last, 'two_dual', 1))
        self.assertFalse(self.run_pair()['repeated_positions']['dual'])

    @unittest.skipUnless(personal.file_vault.supported(), 'Encrypted file unavailable')
    def test_reopen_target_only_history_and_expire_at_older_start(self):
        server = self._serve(PASS * 2)
        password = 'synthetic-file-phrase'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        self.access(server.server_port, storage='file')
        first, second = self.run_pair(), self.run_pair()
        self.desk.close()
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.handle('vault-unlock', dict(password=password))
        latest = self.history()[0]
        self.assertEqual(latest, second)
        body = self.request(latest, 'two_dual', 1)
        with patch.object(time, 'time', return_value=first['started'] + 3600):
            self.assertEqual(self.export(body)['filename'], 'my-proxies-ipv4-ipv6.txt')
        with patch.object(time, 'time', return_value=(first['started'] + second['started']) / 2 + 3600):
            self.assertFalse(self.history()[0]['repeated_positions']['dual'])
            with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                self.export(body)

    def test_revalidate_policy_and_missing_or_overlapping_evidence(self):
        server = self._serve(PASS * 2)
        self.access(server.server_port)
        first, latest = self.run_pair(), self.run_pair()
        body = self.request(latest, 'two_dual', 1)
        conn = self.desk._db['session']
        for sql, params in [
            ('DELETE FROM private_dual_starts WHERE run=?', (first['run'],)),
            ('UPDATE private_family_checks SET stamp=? WHERE run=? AND version=6', (latest['started'], first['run'])),
            ('DELETE FROM private_family_checks WHERE run=? AND version=6', (latest['run'],)),
        ]:
            conn.execute('BEGIN')
            try:
                conn.execute(sql, params)
                self.assertFalse(self.history()[0]['repeated_positions']['dual'])
                with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                    self.export(body)
            finally:
                conn.rollback()
        original = self.desk.export

        def deny(*args):
            result = original(*args)
            (self.home / 'denylist.txt').write_text(f'http://proxy.invalid:{server.server_port}')
            return result

        with patch.object(self.desk, 'export', deny):
            with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
                self.export(body)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_filter_and_download(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        server = self._serve(PASS + FAIL + PASS * 2)
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port, 2)
        self.run_pair()
        self.run_pair()
        area = self.page.locator('#personal-proxies')
        PersonalBrowser.button(area, 'My proxies').click()
        for i in (1, 2):
            area.get_by_label(str(i), exact=True).check()
        PersonalBrowser.button(area, 'Check both families').click()
        PersonalBrowser.button(area, 'Paired check history').click()
        picker = area.get_by_label('Compare IPv4 and IPv6')
        picker.select_option('two_dual')
        table = area.get_by_role('table').filter(has_text='Previous run started')
        expect(table.locator('tbody tr:visible td:first-child')).to_have_text(['1'])
        button = PersonalBrowser.button(area, 'Download selected IPv4 and IPv6 matches (.txt)')
        area.get_by_label('Select all eligible rows').check()
        picker.select_option('')
        picker.select_option('two_dual')
        expect(button).to_be_disabled()
        area.get_by_label('Export list row 1').check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.page.expect_download() as event:
            button.click()
        self.assertEqual(event.value.suggested_filename, 'my-proxies-ipv4-ipv6.txt')
        self.assertEqual(event.value.path().read_text(), f'http://hidden0:hiddenpw@proxy.invalid:{server.server_port}\n')
        self.assertEqual(len(server.requests), 8)
