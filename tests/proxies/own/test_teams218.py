"""Owner Desktop, two authenticated loopback endpoints and verified TLS echoes."""
import base64
import gzip
import os
import ssl
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import exit_country, check as personal_check
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.providers import test_exit_sample_tls as echo
from tests.proxies.providers import test_groupproxy214 as clients
from tests.proxies.own import test_vaultqueue213 as saved
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.web.test_quick_start_browser import QuickStartFixture


PROFILE = dict(name='Local echo', storage='file', target=echo.ECHO_URL, exit_lookup=True)


def prepare(case, interval=0):
    # Only the proxy resolver and local trust roots are scoped to this lab.
    # The fixture's socket guard forbids external connections.
    root = issue('Session check test')
    pair = echo._leaf_cert(root)
    cert = case.home / 'echo.pem'
    cert.write_bytes(pem(pair) + private_key(pair))
    case.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    case.tls.load_cert_chain(cert)
    context = ssl.create_default_context(cadata=pem(root).decode())
    case.enterContext(patch.object(proxytool, 'TLS', context))
    case.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
    first = geoip.default_path(case.home)
    first.parent.mkdir(exist_ok=True)
    first.write_bytes(gzip.compress(echo.DBIP_CSV.encode()))
    case.other = case.home / 'second.csv'
    case.other.write_text(echo.DBIP_CSV + '10.0.0.0,10.0.0.2,FR\n')
    case.enterContext(patch.dict(os.environ, {exit_country.ENV_NAME: str(case.other)}))
    case.a, case.b = [echo.ExitSampleTLSTests._serve(case, [(200, ip.encode())])
                      for ip in (echo.IP_A, echo.IP_B)]
    case.desk.handle('profile-save', dict(PROFILE, interval_min=interval))
    text = '\n'.join(f'http://user{n}:test-only@edge.invalid:{s.server_port}'
                     for n, s in enumerate((case.a, case.b), 1))
    scope = saved.SavedGroup.review(case, text)
    case.post('save-group', **saved.save_request(scope))
    plan = case.post('open-group')
    case.token = plan['profiles'][0]['token']
    case.post('check-group', batch=plan['batch'], approval=plan['approval'], confirm=True, profile=case.token)
    case.desk.worker.join(6)
    plan = case.post('review-group', batch=plan['batch'])
    case.assertEqual([entry['country'] for entry in plan['exits']], ['DE', 'NL'])
    case.port = clients.spare_port()
    return plan


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class LiveCheck(unittest.TestCase):
    setUp = saved.SavedGroup.setUp
    post = saved.SavedGroup.post
    observe = saved.SavedGroup.observe

    def launch(self, interval=0):
        plan = prepare(self, interval)
        self.info = self.post('start-group-port', batch=plan['batch'], port=self.port,
                              profiles=plan['exits'], confirm=True)
        self.request = dict(binding=self.info['binding'], line=1, country='DE', profile=self.token, confirm=True)

    def report(self):
        return self.post('group-port-status', binding=self.info['binding'])['rows']

    def check(self, ip):
        self.a.answers.append((200, ip.encode()))
        result = self.post('recheck-group-port', **self.request)
        self.assertEqual(result['rows'][0]['state'], 'pending')
        self.desk.worker.join(6)
        self.assertFalse(self.desk.running)
        first, second = self.report()
        self.assertEqual(second['state'], 'fresh')
        self.assertEqual(len(self.b.requests), 1)
        return first

    def test_expired_review_changed_country_conflict_and_recovery(self):
        self.launch()
        self.desk.scrapoxy_batch.deadline = 0
        member = next(iter(self.desk.listener.scrapoxy_members.values()))
        member.evidence = ('fresh', member.row, 0)
        self.assertEqual(self.report()[0]['state'], 'stale')
        def refused():
            conn = clients.http(self, self.port, self.info['profiles'][0])
            self.assertIn(b' 407 ', conn.recv(4096))
        refused()
        self.assertEqual(self.check(echo.IP_B), dict(line=1, state='changed', country='NL'))
        refused()
        self.assertEqual(self.check('not an IP'), dict(line=1, state='failed'))
        refused()
        self.other.write_text(echo.DBIP_CSV.replace('DE', 'FR'))
        self.assertEqual(self.check(echo.IP_A)['state'], 'failed')
        self.other.write_text(echo.DBIP_CSV + '10.0.0.0,10.0.0.2,FR\n')
        self.assertEqual(self.check(echo.IP_A)['state'], 'fresh')
        self.assertEqual(len(self.a.tunnels), 5)
        for peer, n in ((self.a, 1), (self.b, 2)):
            for target, headers in peer.tunnels:
                self.assertEqual(target, 'echo.example.test:443')
                self.assertEqual(headers['Proxy-Authorization'],
                                 'Basic ' + base64.b64encode(f'user{n}:test-only'.encode()).decode())
        self.post('stop-group-port', binding=self.info['binding'], confirm=True)
        self.post('recheck-group-port', 409, **self.request)

    def test_pending_check_denies_even_a_late_connect_reply(self):
        self.desk.handle('profile-save', PROFILE)
        plan = clients.fixture(self)
        port = clients.spare_port()
        info = self.post('start-group-port', batch=plan['batch'], port=port,
                         profiles=plan['exits'][:2], confirm=True)
        client = clients.http(self, port, info['profiles'][0])
        with self.upstream.accept()[0] as delayed:
            delayed.settimeout(4)
            self.assertIn(b'CONNECT site.invalid:443', delayed.recv(4096))
            scope = dict(binding=info['binding'], confirm=True, country='DE', line=1,
                         profile=plan['profiles'][0]['token'])
            self.post('recheck-group-port', **scope)
            with self.upstream.accept()[0] as check:
                check.settimeout(4)
                self.assertIn(b'CONNECT echo.example.test:443', check.recv(4096))
                self.assertEqual(self.post('recheck-group-port', 409, **scope)['code'], 'busy')
                delayed.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                self.assertIn(b' 502 ', client.recv(4096))
                self.assertIn(b' 407 ', clients.http(self, port, info['profiles'][0]).recv(4096))
                other = clients.http(self, port, info['profiles'][1])
                clients.upstream(self, 2)
                self.assertIn(b' 200 ', other.recv(4096))
                check.sendall(b'HTTP/1.1 403 Forbidden\r\n\r\n')
        self.desk.worker.join(6)
        result = self.post('group-port-status', binding=info['binding'])
        self.assertEqual([r['state'] for r in result['rows']], ['failed', 'fresh'])

    def test_binding_profile_interval_and_confirmation(self):
        self.launch(interval=60)
        self.assertEqual(self.post('recheck-group-port', 409, **self.request)['code'], 'interval_active')
        for change in (dict(confirm=1), dict(country='NL'), dict(line=8), dict(binding='old'), dict(profile='old')):
            self.post('recheck-group-port', 409, **dict(self.request, **change))
        for change in (dict(target=echo.ECHO_URL), dict(line=True), dict(hard_limit=False)):
            self.post('recheck-group-port', 400, **dict(self.request, **change))
        self.desk.handle('profile-save', PROFILE)
        self.post('recheck-group-port', 409, **self.request)
        self.assertEqual([len(s.requests) for s in (self.a, self.b)], [1, 1])
        self.assertEqual([r['state'] for r in self.report()], ['fresh', 'fresh'])


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class Desktop(QuickStartFixture):
    post = saved.SavedGroup.post

    def test_cancel_then_recheck_keeps_client_logins(self):
        from playwright.sync_api import expect

        self.desk = self.app.personal
        self.desk.handle('vault-create', dict(password=saved.PHRASE, confirm=True))
        prepare(self)
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        card.get_by_role('button', name='Open saved Scrapoxy group').click()
        card.get_by_label('Assign clients to different accounts').check()
        for title in ('Line 1 · DE', 'Line 2 · NL'):
            card.get_by_role('checkbox', name=title).check()
        card.get_by_label('Fixed local port').fill(str(self.port))
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Start protected group gateway').click()
        first = card.get_by_role('group', name='Line 1 · DE')
        expect(first).to_contain_text('Country confirmed until')
        recheck = first.get_by_role('button', name='Recheck this exit')
        expect(recheck).to_be_disabled()
        card.get_by_label('Saved check profile').select_option(index=1)
        self.page.once('dialog', lambda d: d.dismiss())
        recheck.click()
        self.assertEqual(len(self.a.requests), 1)
        self.a.answers.append((200, echo.IP_B.encode()))
        self.page.once('dialog', lambda d: d.accept())
        recheck.click()
        expect(first).to_contain_text('Country changed. New connections paused. NL')
        expect(first).to_contain_text('workbench-1')
        expect(card.get_by_role('group', name='Line 2 · NL')).to_contain_text('Country confirmed until')
        self.assertEqual([len(s.requests) for s in (self.a, self.b)], [2, 1])
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Stop private gateway').click()
        expect(card.get_by_label('Fixed local port')).to_be_visible()
