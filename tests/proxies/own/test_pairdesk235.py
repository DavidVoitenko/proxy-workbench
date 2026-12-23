"""Selective Desktop rechecks of separate IPv6 site and echo. Loopback TLS fixtures only."""
import asyncio
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair
from proxy_workbench.base import local_network
from proxy_workbench.proxies.own import desk as personal, check as personal_check, check_ipv6 as ipv6
from tests.proxies.own import test_ipv6218 as site, test_ipv6desk219 as desktop


class DesktopRecheck(unittest.TestCase):
    setUp = desktop.DesktopSite.setUp
    _serve = desktop.DesktopSite._serve
    access = desktop.DesktopSite.access
    preview = desktop.DesktopSite.preview
    approved = desktop.DesktopSite.approved
    run_pair = desktop.DesktopSite.run_pair
    history = desktop.DesktopSite.history

    def request(self, report, *choices):
        tokens = [report['rows'][index]['recheck'][side]['token'] for index, side in choices]
        return dict(self.spec, run=report['run'], select=tokens, action='preview')

    def review(self, report, *choices):
        body = self.request(report, *choices)
        with patch.object(personal_check, 'resolve_address', side_effect=AssertionError('DNS')):
            plan = self.desk.handle('family-check', body)
        self.assertEqual(plan['requests'], len(choices))
        return dict(body, ticket=plan['ticket'], action='start', trust_proxies=True,
                    confirm_owned=[body[k] for k in ('target', 'ipv6', 'echo', 'echo_ipv6')])

    def repeat(self, body):
        self.assertEqual(self.desk.handle('family-check', body)['run'], body['run'])
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        self.assertNotEqual(self.desk.progress.get('error'), 'unavailable')
        return next(r for r in self.history() if r['run'] == body['run'])

    def test_only_selected_sides_and_export_in_same_run(self):
        server = self._serve([(200, site.ECHO), (404, b''), (200, b'?'), (200, b'page'),
                              (200, ipv6.PEER_FAMILY[4]), (200, b'page'),
                              (200, b'page'), (200, site.ECHO)])
        self.access(server.server_port, 3)
        before = self.run_pair()
        a, b, c = before['rows']
        self.assertEqual(set(a['recheck']), {'site'})
        self.assertEqual(b['recheck']['echo']['status'], 'exit_unknown')
        self.assertNotIn('recheck', c)
        request = self.review(before, (1, 'echo'), (0, 'site'))
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1') as lookup:
            after = self.repeat(request)
            self.assertEqual(lookup.await_count, 2)
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health'] * 3 + ['/health', '/ip'])
        self.assertEqual(before['started'], after['started'])
        self.assertEqual(after['rows'][0]['echo'], a['echo'])
        self.assertEqual(after['rows'][1]['ipv6'], b['ipv6'])
        for side in ('echo', 'ipv6'):
            self.assertEqual(after['rows'][2][side], c[side])
        self.assertNotEqual(after['rows'][2]['export_tokens'], c['export_tokens'])
        self.assertEqual(after['matching_positions']['both_ipv6'], [1, 2])
        self.assertFalse(any('recheck' in r for r in after['rows']))
        self.assertEqual(self.history(), [after])
        export = dict(self.selection, run=before['run'], require='site', confirm_credentials=True)
        with self.assertRaisesRegex(personal.PersonalError, 'family_export_changed'):
            self.desk.handle('family-export', dict(export, select=[b['export_tokens']['site']]))
        both = [r['export_tokens']['both'] for r in after['rows'][:2]]
        output = self.desk.handle('family-export', dict(export, require='both', select=both))
        self.assertEqual(len(output['content'].splitlines()), 2)
        for marker in ('hiddenpw', '127.0.0.1', 'example.test', site.IP, self.spec['echo_ipv6']):
            self.assertNotIn(marker, json.dumps(after))
            self.assertNotIn(marker, str(list(self.desk._db['session'].execute('SELECT * FROM private_family_binding'))))

    def test_expiration_route_resolution_policy_and_selection_before_dispatch(self):
        server = self._serve([(200, site.ECHO), (404, b'')])
        self.access(server.server_port)
        before = self.run_pair()
        body = self.review(before, (0, 'site'))
        with patch.object(personal_check, 'resolve_address') as lookup:
            for fields in (dict(trust_proxies=1), dict(confirm_owned=[]), dict(run='a' * 32),
                           dict(select=body['select'] * 2), dict(select=['bad']),
                           dict(select=[before['rows'][0]['export_tokens']['exit']]),
                           dict(expected_accesses=[['session', 2]]),
                           dict(target=site.SITE+'2', confirm_owned=[site.SITE+'2', *body['confirm_owned'][1:]])):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', dict(body, **fields))
            with patch.object(time, 'time', return_value=time.time() + 3601):
                self.assertNotIn('recheck', self.history()[0]['rows'][0])
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', body)
            with patch.object(local_network, 'route_addresses', return_value=('changed',)):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', body)
            deny = self.home / 'denylist.txt'
            for pin in (site.IP, f'http://proxy.invalid:{server.server_port}', '192.0.2.11'):
                deny.write_text(pin)
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', body)
            deny.write_text('')
            lookup.assert_not_called()
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.2'):
            self.assertEqual(self.repeat(self.review(before, (0, 'site'))), before)
        self.assertEqual(self.desk.progress['error'], 'network_uncertain')
        self.assertEqual(len(server.tunnels), 2)

    def interrupt(self, report):
        body = self.review(report, (0, 'site'))
        single = personal_check._single

        async def hold(*args, **kwargs):
            await single(*args, **kwargs)
            await asyncio.Event().wait()

        with patch.object(personal_check, '_single', hold), patch.object(ipv6_pair, 'DEADLINE', 1):
            paused = self.repeat(body)
        self.assertEqual(paused['rows'][0]['recheck']['site']['status'], 'unconfirmed')
        return paused

    def test_interrupted_retry_needs_duplicate_consent_even_after_denied_address(self):
        server = self._serve([(200, site.ECHO), (404, b''), (200, b'ok'), (200, b'ok')])
        self.access(server.server_port)
        before = self.run_pair()
        paused = self.interrupt(before)
        body = self.review(paused, (0, 'site'))
        with patch.object(personal_check, 'resolve_address') as lookup:
            with self.assertRaises(personal.PersonalError):
                self.review(before, (0, 'site'))
            for fields in ({}, dict(confirm_unconfirmed=1), dict(confirm_unconfirmed=False)):
                with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
                    self.desk.handle('family-check', dict(body, **fields))
            lookup.assert_not_called()
        deny = self.home / 'denylist.txt'
        deny.write_text('127.0.0.1')
        denied = self.repeat(dict(self.review(self.history()[0], (0, 'site')), confirm_unconfirmed=True))
        self.assertEqual(denied['rows'][0]['recheck']['site']['status'], 'unconfirmed')
        deny.write_text('')
        result = self.repeat(dict(self.review(self.history()[0], (0, 'site')), confirm_unconfirmed=True))
        self.assertEqual(result['matching_positions']['both_ipv6'], [1])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health', '/health', '/health'])

    def test_only_missing_socket_evidence_needs_recheck(self):
        server = self._serve([(200, site.ECHO), (200, b'ok'), (200, site.ECHO)])
        self.access(server.server_port)
        connect = ipv6.PairNetwork.connected

        def partial(network, stream):
            if server.requests:
                connect(network, stream)

        with patch.object(ipv6.PairNetwork, 'connected', partial):
            before = self.run_pair()
        row, = before['rows']
        self.assertEqual(set(row['recheck']), {'echo'})
        self.assertEqual(row['recheck']['echo']['status'], 'network_unverified')
        after = self.repeat(self.review(before, (0, 'echo')))
        self.assertEqual(after['matching_positions']['both_ipv6'], [1])
        self.assertEqual(after['rows'][0]['ipv6'], row['ipv6'])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health', '/ip'])

    def test_pause_stops_other_selected_sides_and_does_not_fill_missing_checks(self):
        server = self._serve([(404, b''), (404, b''), (403, b''), (429, b'')])
        self.access(server.server_port, 2)
        first = self.run_pair()
        self.assertEqual(set(first['rows'][1]['recheck']), {'echo'})
        stopped = self.repeat(self.review(first, (1, 'echo'), (0, 'site'), (0, 'echo')))
        self.assertEqual(self.desk.progress['target_pause'], 429)
        self.assertEqual(stopped['rows'][0]['ipv6'], first['rows'][0]['ipv6'])
        self.assertEqual(stopped['rows'][1]['echo'], first['rows'][1]['echo'])
        self.assertEqual(stopped['rows'][1]['ipv6']['result'], 'missing')
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health', '/ip', '/ip'])

    @unittest.skipUnless(personal.file_vault.supported(), 'Encrypted store unavailable')
    def test_vault_reopen_and_policy_change_during_resolution(self):
        password = 'fixture-only-passphrase'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        server = self._serve([(200, site.ECHO), (404, b''), (200, b'ok')])
        self.access(server.server_port, storage='file')
        original = self.run_pair()
        deny = self.home / 'denylist.txt'

        async def change(endpoint):
            deny.write_text(site.IP)
            return '127.0.0.1'

        with patch.object(personal_check, 'resolve_address', change):
            self.repeat(self.review(original, (0, 'site')))
        self.assertEqual(len(server.tunnels), 2)
        deny.write_text('')
        self.assertEqual(original, self.history()[0])
        after = self.repeat(self.review(original, (0, 'site')))
        self.assertEqual(after['matching_positions']['both_ipv6'], [1])
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual(self.history(), [after])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_selection_and_duplicate_consent(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        server = self._serve([(200, site.ECHO), (404, b''), (200, b'?'), (200, b'ok'),
                              (200, b'ok'), (200, b'ok'), (200, site.ECHO)])
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port, 2)
        self.interrupt(self.run_pair())
        area = self.page.locator('#personal-proxies')

        def button(name):
            return PersonalBrowser.button(area, name)

        button('My proxies').click()
        for n in ('1', '2'):
            area.get_by_label(n, exact=True).check()
        button('Check site and IPv6 exit').click()
        button('Paired check history').click()
        check = area.get_by_label('Recheck site for row 1')
        expect(area.get_by_label('Recheck echo for row 1')).to_have_count(0)
        expect(area.get_by_label('Recheck echo for row 2')).to_be_visible()
        check.check()
        area.get_by_label('Filter results').select_option('exit_ipv6')
        expect(check).not_to_be_checked()
        check.check()
        button('Review selected checks').click()
        for name, key in [('Site HTTPS URL', 'target'), ('Site IPv6 address', 'ipv6'),
                          ('Echo HTTPS URL', 'echo'), ('Echo IPv6 address', 'echo_ipv6')]:
            area.get_by_label(name, exact=True).fill(self.spec[key])
        button('Preview selected checks').click()
        start = button('Start selected checks')
        area.get_by_label('I control both HTTPS services').check()
        expect(start).to_be_disabled()
        area.get_by_label('An interrupted GET').check()
        expect(start).to_be_enabled()
        self.assertEqual(len(server.tunnels), 5)
        start.click()
        expect(area.get_by_label('Recheck echo for row 2')).to_be_visible()
        expect(check).to_have_count(0)
        expect(area.get_by_text('Rechecked', exact=True)).to_have_count(1)
        expect(area.get_by_text('Previous result retained', exact=True)).to_have_count(3)
        self.assertEqual(self.history()[0]['matching_positions']['both_ipv6'], [1])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health'] * 2 + ['/health', '/health'])

        # Repeat the other row from the live result. The approved addresses
        # are still in this panel, and any edit invalidates the preview.
        area.get_by_label('Recheck echo for row 2').check()
        button('Review selected checks').click()
        pin = area.get_by_label('Echo IPv6 address', exact=True)
        expect(pin).to_have_value(self.spec['echo_ipv6'])
        button('Preview selected checks').click()
        expect(start).to_be_disabled()
        pin.fill(site.IP)
        expect(start).to_have_count(0)
        pin.fill(self.spec['echo_ipv6'])
        button('Preview selected checks').click()
        expect(area.get_by_label('An interrupted GET')).to_have_count(0)
        area.get_by_label('I control both HTTPS services').check()
        start.click()
        expect(area.get_by_text('Rechecked', exact=True)).to_have_count(1)
        expect(area.get_by_text('Previous result retained', exact=True)).to_have_count(3)
        self.assertEqual(self.history()[0]['matching_positions']['both_ipv6'], [1, 2])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health'] * 2 + ['/health', '/health', '/ip'])
