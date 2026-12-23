"""Desktop IPv6 site plus separate peer echo using disposable TLS tunnels only."""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, check as personal_check, check_ipv6 as ipv6
from tests.proxies.own import test_ipv6218 as site, test_pairdesk198 as desktop


class DesktopSite(unittest.TestCase):
    setUp = desktop.DesktopPair.setUp
    _serve = desktop.DesktopPair._serve
    history = desktop.DesktopPair.history
    preview = desktop.DesktopPair.preview
    run_pair = desktop.DesktopPair.run_pair

    def access(self, port, count=1, storage='session'):
        desktop.DesktopPair.access(self, port, count, storage)
        self.spec = dict(self.selection, target=site.SITE, ipv6=site.IP, echo=desktop.URL, echo_ipv6=desktop.V6)

    def approved(self):
        return dict(self.spec, action='start', ticket=self.preview()['ticket'], trust_proxies=True,
                    confirm_owned=[self.spec[k] for k in ('target', 'ipv6', 'echo', 'echo_ipv6')])

    def test_exact_consent_both_destinations_and_selection_before_dns(self):
        self.access(8080, 2)
        with patch.object(personal_check, 'resolve_address') as lookup:
            for field in (dict(echo=site.SITE), dict(echo_ipv6='::1'), dict(ipv6=desktop.V4),
                          dict(target='https://proxy.invalid/site'), dict(echo='http://echo.invalid/'),
                          dict(echo=desktop.URL + '?query'), dict(ipv4=desktop.V4), dict(target_echo=False)):
                with self.assertRaises(personal.PersonalError):
                    self.preview(**field)
            for field in (dict(trust_proxies=1), dict(ids=self.selection['ids'][::-1]),
                          dict(echo_ipv6=site.IP, confirm_owned=[site.SITE, site.IP, desktop.URL, site.IP]),
                          dict(confirm_owned=[site.SITE, site.IP, desktop.URL, site.IP])):
                with self.assertRaisesRegex(personal.PersonalError, 'family_stale'):
                    self.desk.handle('family-check', dict(self.approved(), **field))
            for pin in (site.IP, desktop.V6, 'https://echo.example.test:8443'):
                deny = self.home / 'denylist.txt'
                start = self.approved()
                deny.write_text(pin)
                with self.assertRaisesRegex(personal.PersonalError, 'family_denied'):
                    self.desk.handle('family-check', start)
                deny.write_text('')
            lookup.assert_not_called()
        self.assertFalse(self.history())

    def test_reopen_vault_and_unknown_network_keep_evidence_without_rechecking(self):
        if not personal.file_vault.supported():
            self.skipTest('cryptography required')
        server = self._serve([(200, site.ECHO), (200, b'private-body'), (200, b'?'), (200, site.ECHO)])
        password = 'private-test-passphrase'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        self.access(server.server_port, 2, storage='file')
        saved = self.run_pair()
        self.assertEqual(saved['matching_positions'], dict(exit_ipv4=[], exit_ipv6=[1], target_ipv6=[1, 2],
                                                            both_ipv6=[1]))
        self.assertNotIn('ipv4', saved['rows'][0])
        self.assertIsNone(saved['rows'][1]['echo']['exit_family'])
        self.assertIsNone(saved['rows'][1]['ipv6']['exit_family'])
        for marker in ('private-body', site.IP, desktop.V6, 'hidden', 'proxy.invalid', 'example.test', '127.0.0.1'):
            self.assertNotIn(marker, json.dumps(saved))
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual(self.history(), [saved])
        with patch.object(time, 'time', return_value=time.time() + 3601):
            self.assertFalse(any(self.history()[0]['matching_positions'].values()))
        self.desk.close()
        # A new interpreter has no way to verify the previous process's route tag.
        reader = """
import json, sys
from pathlib import Path
from proxy_workbench.proxies.own.desk import PersonalDesk
from tests.support.offline_guard import offline_network
password, selection = json.load(sys.stdin)
with offline_network() as guard:
    desk = PersonalDesk(Path(sys.argv[1]), system_vault_factory=lambda: None)
    try:
        desk.handle('vault-unlock', dict(password=password))
        print(json.dumps(desk.handle('family-history', selection)['runs']))
    finally:
        desk.close()
    assert not guard
"""
        result = subprocess.run([sys.executable, '-B', '-c', reader, str(self.home)], check=True,
                                input=json.dumps([password, self.selection]), capture_output=True,
                                text=True, timeout=20)
        reopened, = json.loads(result.stdout)
        self.assertFalse(any(reopened['matching_positions'].values()))
        self.assertEqual(reopened['rows'][0]['network'], 'unverified')
        self.assertEqual(reopened['rows'][0]['echo']['exit_family'], 6)
        self.assertEqual(len(server.requests), 4)

    def test_separate_tls_failure_and_refusal_do_not_borrow_results(self):
        server = self._serve([(200, site.ECHO), (200, site.ECHO), (403, b'')])
        self.access(server.server_port)
        self.spec['target'] = 'https://wrong.example.test/site'
        previous = self.run_pair()
        self.assertEqual(previous['matching_positions']['exit_ipv6'], [1])
        self.assertFalse(previous['matching_positions']['target_ipv6'])
        self.assertEqual(self.sni, ['echo.example.test', 'wrong.example.test'])
        self.spec['target'] = site.SITE
        latest = self.run_pair()
        self.assertEqual(self.desk.progress['target_pause'], 403)
        self.assertEqual(latest['rows'][0]['ipv6']['result'], 'site_failure')
        self.assertEqual(self.history(), [latest, previous])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_select_confirm_filter_stop_and_read_history(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        server = self._serve([(200, site.ECHO), (200, b'ok'), (200, ipv6.PEER_FAMILY[4]),
                              (200, site.ECHO), (200, site.ECHO), (404, b'')])
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port, 4)
        area = self.page.locator('#personal-proxies')

        def click(name):
            PersonalBrowser.button(area, name).click()

        def form():
            click('Check site and IPv6 exit')
            for name, value in [('Site HTTPS URL', site.SITE), ('Site IPv6 address', site.IP),
                                ('Echo HTTPS URL', desktop.URL), ('Echo IPv6 address', desktop.V6)]:
                area.get_by_label(name, exact=True).fill(value)
            click('Preview both checks')

        click('My proxies')
        for n in ('1', '3', '4'):
            area.get_by_label(n, exact=True).check()
        form()
        start = PersonalBrowser.button(area, 'Start both checks')
        expect(start).to_be_disabled()
        area.get_by_label('Echo IPv6 address', exact=True).fill(site.IP)
        expect(start).to_have_count(0)
        area.get_by_label('Echo IPv6 address', exact=True).fill(desktop.V6)
        click('Preview both checks')
        area.get_by_label('I control both HTTPS services').check()
        self.assertFalse(server.tunnels)
        start.click()
        picker = area.get_by_label('Filter results')
        table = area.get_by_role('table').filter(has_text='Exit seen by echo')
        for key, positions in [('exit_ipv6', ['1', '4']), ('target_ipv6', ['1', '3']),
                               ('both_ipv6', ['1']), ('exit_ipv4', ['3'])]:
            picker.select_option(key)
            expect(table.locator('tbody tr:visible td:first-child')).to_have_text(positions)
        self.assertEqual([path for path, _ in server.tunnels], [f'[{desktop.V6}]:8443', f'[{site.IP}]:8443'] * 3)
        self.assertEqual([path for path, _ in server.requests], ['/ip', '/health'] * 3)
        # Hold the next TLS handshake until Stop is acknowledged.
        entered, release = threading.Event(), threading.Event()

        def wait_for_stop(*_):
            entered.set()
            release.wait(10)

        self.tls.set_servername_callback(wait_for_stop)
        try:
            form()
            area.get_by_label('I control both HTTPS services').check()
            start.click()
            self.assertTrue(entered.wait(4))
            expect(area).to_contain_text('Checked 0 of 3. Skipped 0.')
            click('Stop check')
            expect(area).to_contain_text('Stopped. Completed checks are saved separately.')
            expect(table).to_contain_text('Interrupted')
        finally:
            release.set()
        click('Check site and IPv6 exit')
        click('Paired check history')
        area.get_by_label('Paired check history').select_option(index=1)
        picker.select_option('both_ipv6')
        expect(table.locator('tbody tr:visible td:first-child')).to_have_text(['1'])
        self.assertEqual(len(server.tunnels), 7)
