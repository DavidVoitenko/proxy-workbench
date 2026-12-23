"""Desktop owner-confirmed HTTPS pair, using loopback TLS and disposable stores only."""
import asyncio
import json
import os
import shutil
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair
from proxy_workbench.proxies.own import desk as personal, check as personal_check, history as personal_history
from tests.proxies.own import test_ipv6_host188 as fixture
from tests.sites.test_ipv6_pair197 import V4


URL, V6 = fixture.URL, fixture.IP


class DesktopPair(unittest.TestCase):
    _serve = fixture.NamedIPv6._serve

    def setUp(self):
        fixture.NamedIPv6.setUp(self)

    def access(self, port, count=1, storage='session'):
        text = '\n'.join(f'http://hidden{i}:hiddenpw@proxy.invalid:{port}' for i in range(count))
        plan = self.desk.handle('preview', dict(text=text))
        rows = self.desk.handle('import', dict(ticket=plan['ticket'], storage=storage))['items']
        self.selection = dict(ids=[r['id'] for r in rows], expected_accesses=[[storage, 1]] * count)
        self.spec = dict(self.selection, target=URL, ipv4=V4, ipv6=V6)

    def preview(self, **fields):
        return self.desk.handle('family-check', dict(self.spec, action='preview', **fields))

    def approved(self):
        return dict(self.spec, action='start', ticket=self.preview()['ticket'], trust_proxies=True,
                    confirm_owned=[URL, V4, V6])

    def history(self, **fields):
        return self.desk.handle('family-history', dict(self.selection, **fields))['runs']

    def run_pair(self):
        started = self.desk.handle('family-check', self.approved())
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        self.assertNotEqual(self.desk.progress.get('error'), 'unavailable')
        report = self.history()[0]
        self.assertEqual(report['run'], started['run'])
        return report

    def test_exact_consent_selection_and_one_time_preview(self):
        self.access(8080, 2)
        with patch.object(personal_check, 'resolve_address') as resolve:
            for fields in (dict(target=URL+'?x'), dict(target='https://127.0.0.1/'),
                           dict(ipv4='127.0.0.1'), dict(ipv6='::1'), dict(target='http://a.test/'),
                           dict(ipv6=['::1']), dict(ipv4=V6), dict(exit_lookup=True)):
                with self.assertRaises(personal.PersonalError):
                    self.preview(**fields)
            for fields in (dict(ticket=None), dict(confirm_owned=True), dict(trust_proxies=1),
                           dict(ipv4='5.9.1.11', confirm_owned=[URL, '5.9.1.11', V6]),
                           dict(ids=self.selection['ids'][::-1]), dict(confirm_owned=[URL, V4, V6+'1']),
                           dict(expected_accesses=[['session', 2]]*2)):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('family-check', dict(self.approved(), **fields))
            body = self.approved()
            with patch.object(time, 'monotonic', return_value=time.monotonic()+121):
                with self.assertRaisesRegex(personal.PersonalError, 'family_stale'):
                    self.desk.handle('family-check', body)
            with self.assertRaisesRegex(personal.PersonalError, 'family_stale'):
                self.desk.handle('family-check', body)
            self.assertFalse(self.history())
            resolve.assert_not_called()

    def test_https_same_credentials_distinct_sides_revision_and_redaction(self):
        server = self._serve([(200, b'private-body'), (302, b''), (200, b'ok'), (200, b'ok')])
        self.access(server.server_port, 2)
        plan = self.preview()
        self.assertFalse(server.tunnels)
        report = self.run_pair()
        self.assertEqual(report['code'], plan['code'])
        self.assertEqual(report['counts'], dict(ipv6_failed=1, both_passed=1))
        self.assertEqual(self.sni, ['echo.example.test']*4)
        self.assertEqual([path for path, _ in server.tunnels], [f'{V4}:8443', f'[{V6}]:8443']*2)
        auth = [headers['Proxy-Authorization'] for _, headers in server.tunnels]
        self.assertEqual(auth[0], auth[1])
        self.assertNotEqual(auth[1], auth[2])
        for path, headers in server.requests:
            self.assertEqual((path, headers['Host']), ('/ip', 'echo.example.test:8443'))
            self.assertNotIn('Proxy-Authorization', headers)
        first = self.selection['ids'][0]
        subset = self.history(ids=[first], expected_accesses=[['session', 1]])
        self.assertEqual(subset[0]['counts'], dict(ipv6_failed=1))
        self.assertEqual(subset[0]['rows'][0]['ipv4']['body_bytes'], len(b'private-body'))
        raw = json.dumps(report) + ''.join(str(tuple(row)) for row in
            self.desk._db['session'].execute('SELECT * FROM private_family_checks'))
        for marker in ('hidden', V6, V4, 'echo.example.test', 'private-body', 'proxy.invalid'):
            self.assertNotIn(marker, raw)
        self.desk.handle('rotate', dict(ids=[first], password='replaced-password'))
        self.assertEqual(self.history(ids=[first], expected_accesses=[['session', 2]]), [])
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.history()

    def test_refusal_prevents_fallback_and_preserves_prior_run(self):
        server = self._serve([(200, b'ok'), (200, b'ok'), (429, b'')])
        self.access(server.server_port)
        previous = self.run_pair()
        latest = self.run_pair()
        self.assertEqual(latest['rows'][0]['ipv6']['result'], 'missing')
        self.assertEqual(self.desk.progress['target_pause'], 429)
        self.assertEqual(len(server.tunnels), 3)
        self.assertEqual(self.history(), [latest, previous])
        with patch.object(time, 'time', return_value=time.time()+personal_history.WEEK+1):
            self.assertEqual(self.history(), [])

    def test_local_denial_and_site_refusal(self):
        server = self._serve([(403, b'')])
        self.access(server.server_port, 2)
        deny = self.home / 'denylist.txt'
        deny.write_text(f'http://proxy.invalid:{server.server_port}\n')
        with patch.object(personal_check, 'resolve_address') as resolve:
            for row in self.run_pair()['rows']:
                self.assertEqual(row['ipv4']['status'], 'local_denied')
            resolve.assert_not_called()
        deny.write_text('')
        self.assertEqual(self.run_pair()['counts'], dict(only_ipv4_checked=1, no_checks=1))
        self.assertEqual(len(server.tunnels), 1)
        self.assertEqual(self.desk.progress['target_pause'], 403)

    def test_retry_after_holds_origin_and_normal_check(self):
        self.access(8080, 2)

        async def hold(store, access, endpoint, config, limiter, rules, **options):
            limiter.dispatched()
            try:
                limiter.defer(config['targets'][0], 503, {'Retry-After':'60'})
            except personal_check.engine.MeasurementDeferred:
                return 'target_unavailable', None, None, 'target_unavailable', 0, None

        with patch.object(personal_check, '_single', hold):
            self.assertEqual(self.run_pair()['counts'], dict(only_ipv4_checked=1, no_checks=1))
        self.assertGreater(self.desk.progress['retry_at'], time.time())
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.preview()
        with self.assertRaisesRegex(personal.PersonalError, 'check_cooldown'):
            self.desk.handle('check', dict(self.selection, target=URL))

    def test_stop_and_deadline_keep_only_current_dispatched_attempts(self):
        self.access(8080, 2)
        waiting = threading.Event()

        async def hold(store, access, endpoint, config, limiter, rules, **options):
            limiter.dispatched()
            if 'ipv6_pin' in config['targets'][0]:
                waiting.set()
                await asyncio.Event().wait()
            return 'passed', 1, None, 'passed', 17, None

        with patch.object(personal_check, '_single', hold):
            self.desk.handle('family-check', self.approved())
            self.assertTrue(waiting.wait(3))
            with self.assertRaisesRegex(personal.PersonalError, 'busy'):
                self.preview()
            self.desk.handle('stop', {})
            self.desk.worker.join(3)
            self.assertTrue(self.desk.progress['family_stopped'])
            with patch.object(ipv6_pair, 'DEADLINE', .2):
                self.run_pair()
            self.assertTrue(self.desk.progress['family_deadline'])
        self.assertEqual(len(self.history()), 2)
        for report in self.history():
            row, other = report['rows']
            self.assertEqual(row['ipv4']['result'], 'passed')
            self.assertEqual(row['ipv6']['status'], 'interrupted')
            self.assertEqual(other['verdict'], 'no_checks')

    def test_encrypted_reopen_and_timeout(self):
        if not personal.file_vault.supported():
            self.skipTest('cryptography required')
        password = 'private-test-passphrase'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        self.access(8080, storage='file')

        async def timeout(*args, **kwargs):
            return 'timeout', 8, None, 'proxy_timeout', 0, None

        with patch.object(personal_check, '_single', timeout):
            report = self.run_pair()
        self.assertEqual(report['counts'], dict(uncertain=1))
        self.assertEqual(report['rows'][0]['ipv4']['status'], 'timeout')
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual(self.history(), [report])

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_port_change_replaces_only_the_open_list(self):
        from tests.web.test_personal_ui import PersonalBrowserTest
        PersonalBrowserTest.run_js(self, r"""
const changed = () => document.events['pwb:private-port-changed']();
changed();
await click('Add my proxies');
changed();
assert.equal(calls.length, 0);
const url = 'http://127.0.0.1:12345';
answer({...data,listener:{id:'b',url}});
await click('My proxies');
assert.ok(root.textContent.includes(url));
answer({...data,listener:{id:'b',url:'http://127.0.0.1:12346'}});
changed();
assert.ok(!root.textContent.includes(url));
await tick();
assert.match(root.textContent,/127\.0\.0\.1:12346/);
assert.deepEqual(calls.at(-1),['/api/personal/list',{}]);
""")

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_preview_edit_confirmation_and_saved_history(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        server = self._serve([(200, b'ok'), (200, b'ok')])
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port)
        area = self.page.locator('#personal-proxies')

        def click(text):
            PersonalBrowser.button(area, text).click()

        click('My proxies')
        area.get_by_label('1', exact=True).check()
        click('Check both families')
        area.get_by_label('HTTPS URL', exact=True).fill(URL)
        area.get_by_label('IPv4', exact=True).fill(V4)
        ip = area.get_by_label('IPv6', exact=True)
        ip.fill(V6)
        click('Preview both checks')
        start = PersonalBrowser.button(area, 'Start both checks')
        expect(start).to_be_disabled()
        ip.fill(V6 + '1')
        expect(start).to_have_count(0)
        ip.fill(V6)
        click('Preview both checks')
        area.get_by_label('I control this domain').check()
        self.assertFalse(server.tunnels)
        start.click()
        expect(area).to_contain_text('Both targets passed')
        click('Check both families')
        click('Paired check history')
        expect(area).to_contain_text('Both targets passed')
        self.assertEqual(len(server.tunnels), 2)
