"""Desktop comparison of the last two site and echo starts. Disposable loopback TLS only."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_network
from proxy_workbench.proxies.own import (
    desk as personal, check as personal_check, check_ipv6 as ipv6, family_check as personal_family_check,
)
from tests.proxies.own import test_family241 as pairs


class SiteChanges(unittest.TestCase):
    setUp = pairs.Consecutive.setUp
    _serve = pairs.Consecutive._serve
    access = pairs.Consecutive.access
    preview = pairs.Consecutive.preview
    approved = pairs.Consecutive.approved
    history = pairs.Consecutive.history
    run_pair = pairs.Consecutive.run_pair
    request = pairs.Consecutive.request
    review = pairs.Consecutive.review
    repeat = pairs.Consecutive.repeat

    def changes(self, **fields):
        with patch.object(personal_check, 'resolve_address', side_effect=AssertionError('unexpected DNS')):
            result = self.desk.handle('family-history', dict(self.selection, **fields))['changes']
        for secret in ('hidden', 'example.test', '127.0.0.1', 'proxy.invalid', self.spec['ipv6'],
                       self.spec['echo_ipv6'], 'token', *self.selection['ids']):
            self.assertNotIn(secret, json.dumps(result))
        return result

    def test_independent_states_selection_order_and_unknown_echo(self):
        server = self._serve(pairs.SITE + pairs.EXIT + pairs.PASS + pairs.EXIT + pairs.PASS +
                             pairs.EXIT + [(200, b'?'), (200, b'page')] + [(404, b''), (404, b'')] +
                             pairs.EXIT + pairs.SITE)
        self.access(server.server_port, 5)
        first = self.run_pair()
        self.assertEqual(self.changes()['counts']['site'], dict(not_comparable=5))
        second = self.run_pair()
        changes = self.changes()
        self.assertEqual(changes['counts'], dict(
            site=dict(lost=2, restored=1, stable_failed=1, stable_passed=1),
            exit=dict(restored=1, lost=1, unknown=2, stable_ipv6=1)))
        a, b, c, d, e = changes['rows']
        self.assertEqual(a['exit'], dict(previous='ipv4', current='ipv6', change='restored', reason=None))
        self.assertEqual((b['exit']['current'], c['exit']['current']), ('family_unknown', 'echo_failed'))
        self.assertEqual((d['site']['change'], e['exit']['change']), ('stable_failed', 'lost'))
        self.assertEqual((a['started'], a['previous_started']), (second['started'], first['started']))
        selected = self.changes(**{k: [v[-1], v[0]] for k, v in self.selection.items()})
        self.assertEqual(selected['rows'], [dict(e, position=1), dict(a, position=2)])
        self.assertEqual(len(server.requests), 20)

    def test_latest_pair_per_row_recheck_and_skipped_queue(self):
        server = self._serve(pairs.PASS * 4 + pairs.EXIT + [(200, b'page')])
        self.access(server.server_port, 2)
        first = self.run_pair()
        second = self.run_pair()
        selection, spec = self.selection, self.spec
        self.selection = {k: v[:1] for k, v in selection.items()}
        self.spec = dict(spec, **self.selection)
        latest = self.run_pair()
        self.assertEqual(self.changes()['rows'][0]['site']['change'], 'lost')
        self.repeat(self.review(latest, (0, 'site')))
        a, b = self.changes(**selection)['rows']
        self.assertEqual((a['previous_started'], b['previous_started']), (second['started'], first['started']))
        self.assertEqual(a['site']['change'], 'stable_passed')
        with patch.object(personal_family_check, '_check', return_value=None):
            self.desk.handle('family-check', self.approved())
            self.desk.worker.join(5)
        a, b = self.changes(**selection)['rows']
        self.assertEqual(a['site']['reason'], 'missing')
        self.assertEqual(b['exit']['change'], 'stable_ipv6')
        self.assertFalse(any(self.history()[0]['repeated_positions'].values()))
        self.assertEqual(len(server.requests), 11)

    def test_partial_run_never_borrows_a_success_from_an_older_run(self):
        server = self._serve(pairs.PASS + [(403, b'')] + pairs.PASS)
        self.access(server.server_port)
        self.run_pair()
        partial = self.run_pair()
        self.run_pair()
        row, = self.changes()['rows']
        self.assertEqual(row['previous_started'], partial['started'])
        self.assertEqual(row['site'], dict(previous='missing', current='passed', change='unknown', reason=None))
        self.assertEqual(row['exit']['change'], 'unknown')
        self.assertEqual(len(server.requests), 5)

    def test_time_network_access_and_link_guards(self):
        server = self._serve(pairs.PASS * 3)
        self.access(server.server_port)
        first = self.run_pair()
        latest = self.run_pair()
        with patch.object(time, 'time', return_value=first['started'] + 3601):
            self.assertEqual(self.changes()['rows'][0]['exit']['reason'], 'times')
        with patch.object(local_network, 'route_addresses', return_value=('changed',)):
            self.assertEqual(self.changes()['counts']['exit'], dict(not_comparable=1))
        conn = self.desk._db['session']
        for sql, params, reason in [
                ('UPDATE private_family_resume SET retry_at=? WHERE run=?', (time.time()+30, first['run']), 'pause'),
                ('UPDATE private_family_checks SET stamp=? WHERE run=? AND version=6',
                 (latest['started'], first['run']), 'times'),
                ('UPDATE private_family_binding SET path=zeroblob(32)', (), 'unverified'),
                ('DELETE FROM private_family_links', (), 'unverified')]:
            with self.subTest(sql=sql):
                conn.execute('BEGIN')
                try:
                    conn.execute(sql, params)
                    row, = self.changes()['rows']
                    self.assertEqual((row['exit']['reason'], row['site']['reason']), (reason, reason))
                finally:
                    conn.rollback()
        self.spec['echo_ipv6'] = '2606:4700:ffff::1235'
        self.run_pair()
        self.assertEqual(self.changes()['rows'][0]['site']['reason'], 'unverified')
        self.desk.handle('rotate', dict(self.selection, password='updated-fixture'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.changes()
        revised = dict(self.selection, expected_accesses=[['session', 2]])
        self.assertNotIn('changes', self.desk.handle('family-history', revised))

    @unittest.skipUnless(personal.file_vault.supported(), 'Encrypted store unavailable')
    def test_file_change_local_deny_and_expiry(self):
        server = self._serve(pairs.PASS * 2)
        self.desk.handle('vault-create', dict(password='fixture-password', confirm=True))
        self.access(server.server_port, storage='file')
        self.run_pair()
        self.run_pair()
        with patch.object(self.desk._file, 'require_current', side_effect=personal.file_vault.VaultError('vault_changed')):
            with self.assertRaisesRegex(personal.PersonalError, 'vault_changed'):
                self.changes()
        self.assertEqual(self.changes()['counts']['site'], dict(stable_passed=1))
        deny = self.home / 'denylist.txt'
        deny.write_text(f'http://proxy.invalid:{server.server_port}')
        self.assertEqual(self.changes()['rows'][0]['exit']['reason'], 'local_denied')
        deny.write_text('')
        self.desk.handle('update', dict(self.selection, expires='2020-01-01'))
        self.assertEqual(self.changes()['rows'][0]['site']['reason'], 'unavailable')
        self.assertEqual(len(server.requests), 4)

    def test_each_connection_needs_its_own_evidence(self):
        server = self._serve(pairs.PASS + pairs.EXIT)
        self.access(server.server_port)
        connect = ipv6.PairNetwork.connected

        def partial(network, stream):
            if server.requests:
                connect(network, stream)

        with patch.object(ipv6.PairNetwork, 'connected', partial):
            self.run_pair()
        second = self.run_pair()
        self.assertFalse(any(second['repeated_positions'].values()))
        row, = self.changes()['rows']
        self.assertEqual(row['exit']['reason'], 'network')
        self.assertEqual(row['site']['change'], 'lost')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_form_to_changes_and_back(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        server = self._serve(pairs.SITE + pairs.EXIT + pairs.PASS + pairs.EXIT + pairs.PASS +
                             [(200, b'?'), (200, b'page')])
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port, 4)
        area = self.page.locator('#personal-proxies')

        def click(name):
            PersonalBrowser.button(area, name).click()

        click('My proxies')
        for n in ('1', '3', '4'):
            area.get_by_label(n, exact=True).check()
        for _ in range(2):
            click('Check site and IPv6 exit')
            for label, field in [('Site HTTPS URL', 'target'), ('Site IPv6 address', 'ipv6'),
                                 ('Echo HTTPS URL', 'echo'), ('Echo IPv6 address', 'echo_ipv6')]:
                area.get_by_label(label, exact=True).fill(self.spec[field])
            click('Preview both checks')
            area.get_by_label('I control both HTTPS services').check()
            click('Start both checks')
            expect(area.get_by_label('Filter results')).to_be_visible()
        with patch.object(personal_check, 'resolve_address', side_effect=AssertionError('unexpected DNS')):
            click('Check site and IPv6 exit')
            click('Paired check history')
            click('Compare last two runs')
            table = area.get_by_role('table').filter(has_text='Earlier → later start')
            expect(table.locator('tbody tr td:first-child')).to_have_text(['1', '3', '4'])
            expect(table).to_contain_text('IPv4 → IPv6')
            expect(table).to_contain_text('Passed → Check failed')
            expect(table).to_contain_text('Exit family unconfirmed')
            for marker in ('hidden', 'proxy.invalid', 'example.test', self.spec['ipv6']):
                expect(table).not_to_contain_text(marker)
            for key, row in [('site/lost', '1'), ('site/restored', '3'), ('exit/unknown', '4')]:
                area.get_by_label('Filter results').select_option(key)
                expect(table.locator('tbody tr td:first-child')).to_have_text([row])
            area.get_by_label('Paired check history').select_option(index=0)
            expect(area.get_by_label('Filter results')).to_have_value('')
            expect(table).to_have_count(0)
        self.assertEqual(len(server.requests), 12)
