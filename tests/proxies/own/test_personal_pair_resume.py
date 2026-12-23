"""Recovery of one owner-approved site + echo run. Loopback TLS only."""
import json
import os
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_network
from proxy_workbench.proxies.own import (
    desk as personal, check as personal_check, check_ipv6 as ipv6, family_check as personal_family_check,
)
from tests.proxies.own import test_ipv6218 as site, test_ipv6desk219 as desktop


class DesktopResume(unittest.TestCase):
    setUp = desktop.DesktopSite.setUp
    _serve = desktop.DesktopSite._serve
    access = desktop.DesktopSite.access
    preview = desktop.DesktopSite.preview
    approved = desktop.DesktopSite.approved
    run_pair = desktop.DesktopSite.run_pair
    history = desktop.DesktopSite.history

    def pending(self):
        plan, = self.desk.handle('list', {})['family_pending']
        self.assertEqual(plan['selection'], self.selection)
        return plan

    def request(self):
        plan = self.pending()
        return dict(self.spec, action='preview', run=plan['run'], resume=plan['token'])

    def approve(self):
        body = self.request()
        with patch.object(personal_check, 'resolve_address', side_effect=AssertionError('unexpected DNS')):
            plan = self.desk.handle('family-check', body)
        self.assertEqual(plan['missing'], self.pending()['missing'])
        self.assertEqual(plan['requests'], len(plan['missing']))
        return dict(body, action='start', ticket=plan['ticket'], trust_proxies=True,
                    confirm_owned=[body[k] for k in ('target', 'ipv6', 'echo', 'echo_ipv6')])

    def finish(self, body):
        self.assertEqual(self.desk.handle('family-check', body)['run'], body['run'])
        self.desk.worker.join(8)
        self.assertFalse(self.desk.running)
        self.assertNotEqual(self.desk.progress.get('error'), 'unavailable')
        return self.history()[0]

    @unittest.skipUnless(personal.file_vault.supported(), 'Encrypted file unavailable')
    def test_process_exit_after_echo_or_before_reply(self):
        # Terminate with no cleanup. The first run saved its echo. The second
        # lost the reply after sending it. Neither may spend another echo GET.
        server = self._serve([(200, site.ECHO), (200, b'page')] * 2)
        password = 'private-test-passphrase'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        self.access(server.server_port, storage='file')
        self.enterContext(patch.object(local_network, 'route_addresses', return_value=('192.0.2.7',)))
        child = """
import json, os, ssl, sys
from pathlib import Path
from unittest.mock import patch
from proxy_workbench.proxies.own import desk as personal, check as personal_check; from proxy_workbench.base import local_network
from tests.support.offline_guard import offline_network
home = Path(sys.argv[1])
password, spec, lose_reply = json.load(sys.stdin)
single = personal_check._single
async def crash(*args, **kwargs):
    if not args[3]['exit_lookup']:
        os._exit(51)
    value = await single(*args, **kwargs)
    if lose_reply:
        os._exit(52)
    return value
with offline_network(), patch.object(local_network, 'route_addresses', return_value=('192.0.2.7',)), \\
     patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'), \\
     patch.object(personal_check.engine, 'TLS', ssl.create_default_context(cafile=home/'ca.pem')), \\
     patch.object(personal_check, '_single', crash):
    desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
    desk.handle('vault-unlock', dict(password=password))
    plan = desk.handle('family-check', dict(spec, action='preview'))
    desk.handle('family-check', dict(spec, action='start', ticket=plan['ticket'], trust_proxies=True,
                confirm_owned=[spec[k] for k in ('target','ipv6','echo','echo_ipv6')]))
    desk.worker.join(5)
"""
        for lost in (False, True):
            self.desk.handle('vault-lock', {})
            result = subprocess.run([sys.executable, '-B', '-c', child, str(self.home)], capture_output=True,
                                    input=json.dumps([password, self.spec, lost]), text=True, timeout=15)
            self.assertEqual(result.returncode, 52 if lost else 51, result.stderr)
            self.assertFalse(self.desk.handle('list', {})['family_pending'])
            self.desk.handle('vault-unlock', dict(password=password))
            before = self.history()[0]
            self.assertEqual(self.pending()['missing'], [dict(position=1, side='site')])
            after = self.finish(self.approve())
            self.assertEqual(after['run'], before['run'])
            self.assertEqual(after['started'], before['started'])
            self.assertEqual(after['rows'][0]['echo'], before['rows'][0]['echo'])
            self.assertEqual(after['rows'][0]['echo']['status'], 'interrupted' if lost else 'passed')
            self.assertEqual(after['matching_positions']['both_ipv6'], [] if lost else [1])
            self.assertFalse(self.desk.handle('list', {})['family_pending'])
        self.assertEqual([path for path, _ in server.requests], ['/ip', '/health'] * 2)

    def test_refusal_retained_missing_rows_and_stale_input_rejected_without_dispatch(self):
        server = self._serve([(403, b''), (200, b'ok'), (200, ipv6.PEER_FAMILY[4]), (200, b'ok')])
        self.access(server.server_port, 2)
        before = self.run_pair()
        plan = self.pending()
        self.assertEqual(plan['missing'], [dict(position=1, side='site'), dict(position=2, side='echo'),
                                           dict(position=2, side='site')])
        raw = json.dumps(plan) + str([tuple(r) for r in self.desk._db['session'].execute(
            'SELECT * FROM private_family_resume')])
        for marker in ('hiddenpw', '127.0.0.1', 'example.test', site.IP, self.spec['echo_ipv6']):
            self.assertNotIn(marker, raw)
        body = self.request()
        with patch.object(personal_check, 'resolve_address') as lookup:
            for field in (dict(ids=body['ids'][::-1]), dict(resume='bad'), dict(run='0'*32),
                          dict(target=site.SITE+'x'), dict(echo_ipv6=site.IP), dict(ipv6='192.0.2.1'),
                          dict(select=['x']), dict(expected_accesses=[['session', 2]]*2)):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', dict(body, **field))
            start = self.approve()
            with patch.object(time, 'time', return_value=time.time()+3601):
                self.assertFalse(self.desk.handle('list', {})['family_pending'])
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', start)
            with patch.object(local_network, 'route_addresses', return_value=('changed',)):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', start)
            for field in (dict(confirm_owned=[]), dict(trust_proxies=1), dict(ticket='bad')):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', dict(start, **field))
            lookup.assert_not_called()
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.2'):
            self.assertEqual(self.finish(self.approve()), before)
        self.assertEqual(self.desk.progress['error'], 'network_uncertain')
        start = self.approve()
        report = self.finish(start)
        self.assertEqual(report['rows'][0]['echo'], before['rows'][0]['echo'])
        self.assertEqual(report['matching_positions']['exit_ipv4'], [2])
        self.assertEqual([path for path, _ in server.requests], ['/ip', '/health']*2)
        with self.assertRaises(personal.PersonalError):
            self.desk.handle('family-check', start)

    def test_resume_rechecks_current_policy_revision_and_socket_before_connect(self):
        server = self._serve([(403, b'')])
        self.access(server.server_port)
        self.run_pair()
        deny = self.home / 'denylist.txt'

        async def change(endpoint):
            deny.write_text(self.spec['ipv6'])
            return '127.0.0.1'

        with patch.object(personal_check, 'resolve_address', change):
            self.finish(self.approve())
        self.assertEqual(self.desk.progress['error'], 'blocklist_changed')
        self.assertEqual(len(self.pending()['missing']), 1)
        deny.write_text('')
        connect = ipv6.PairNetwork.connected

        def changed_path(network, stream):
            connect(network, stream)
            network.path = ('127.0.0.2', network.path[1])

        with patch.object(ipv6.PairNetwork, 'connected', changed_path):
            self.finish(self.approve())
        self.assertEqual(self.desk.progress['error'], 'network_uncertain')
        self.assertEqual(len(server.tunnels), 1)
        self.assertEqual(len(server.requests), 1)

    def test_rotation_and_damaged_progress_cannot_expand_selection(self):
        server = self._serve([(403, b'')])
        self.access(server.server_port, 2)
        self.run_pair()
        body = self.approve()
        conn = self.desk._db['session']
        conn.execute('DELETE FROM private_family_checks WHERE run=?', (body['run'],))
        with self.assertRaises(personal.PersonalError):
            self.desk.handle('family-check', body)
        self.desk.handle('rotate', dict(ids=self.selection['ids'][1:], password='synthetic-replacement'))
        self.assertFalse(self.desk.handle('list', {})['family_pending'])
        with self.assertRaises(personal.PersonalError):
            self.desk.handle('family-check', body)
        self.assertEqual(len(server.requests), 1)

    def test_paused_before_dns_and_shared_retry_after(self):
        server = self._serve([(429, b'')])
        self.access(server.server_port, 2)
        # The worker can stop before it even reaches the first DNS lookup.
        with patch.object(personal_family_check, '_pair', return_value=True):
            request = self.desk.handle('family-check', self.approved())
            self.desk.worker.join(4)
        self.assertEqual(self.pending()['run'], request['run'])
        self.assertEqual(len(self.pending()['missing']), 4)
        self.assertFalse(self.history())
        defer = personal._PrivateCheckRun.defer

        def pause(run, target, status, headers, **options):
            return defer(run, target, status, {'Retry-After': '60'}, **options)

        with patch.object(personal._PrivateCheckRun, 'defer', pause):
            self.finish(self.approve())
        self.assertEqual(self.desk.progress['target_pause'], 429)
        self.assertGreater(self.pending()['retry_at'], time.time())
        self.assertEqual(len(self.pending()['missing']), 3)
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.desk.handle('family-check', self.request())
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.preview()
        self.assertEqual(len(server.requests), 1)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_restore_after_reload_preview_and_start_only_missing(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        server = self._serve([(403, b''), (200, b'ok'), (200, site.ECHO), (200, b'ok')])
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port, 2)
        first = self.run_pair()
        self.page.reload()
        area = self.page.locator('#personal-proxies')

        def click(name):
            PersonalBrowser.button(area, name).click()

        click('My proxies')
        click('Restore site and echo rows')
        for n in ('1', '2'):
            expect(area.get_by_label(n, exact=True)).to_be_checked()
        click('Review missing requests (3)')
        for name, key in [('Site HTTPS URL', 'target'), ('Site IPv6 address', 'ipv6'),
                          ('Echo HTTPS URL', 'echo'), ('Echo IPv6 address', 'echo_ipv6')]:
            area.get_by_label(name, exact=True).fill(self.spec[key])
        click('Preview selected checks')
        start = PersonalBrowser.button(area, 'Start missing checks')
        expect(start).to_be_disabled()
        expect(area).to_contain_text('Up to 3 GET requests')
        area.get_by_label('I control both HTTPS services').check()
        self.assertEqual(len(server.requests), 1)
        start.click()
        expect(area.get_by_text('Previous result retained', exact=True)).to_have_count(1)
        expect(PersonalBrowser.button(area, 'Restore site and echo rows')).to_have_count(0)
        self.assertEqual(self.history()[0]['run'], first['run'])
        self.assertEqual([path for path, _ in server.requests], ['/ip', '/health'] * 2)
