"""Restoring private client assignments with a real sealed file and loopback clients."""
from contextlib import closing
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.vpn import personal as vpn_personal
from tests.proxies.providers import test_groupproxy214 as clients
from tests.proxies.own import test_vaultqueue213 as saved
from tests.web.test_quick_start_browser import QuickStartFixture
from tests.support.web_support import ServerFixture


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class ResumeClients(unittest.TestCase):
    setUp = saved.SavedGroup.setUp
    post = saved.SavedGroup.post
    observe = saved.SavedGroup.observe

    def keep(self):
        plan = clients.fixture(self)
        self.port = clients.spare_port()
        self.info = self.post('start-group-port', confirm=True, port=self.port, batch=plan['batch'],
                              remember=plan['slot'], profiles=plan['exits'][::2])
        self.post('stop-group-port', confirm=True, binding=self.info['binding'])
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))
        self.plan = self.post('open-group')
        self.options = dict(confirm=True, port=self.port, batch=self.plan['batch'], resume=self.plan['slot'],
                            profiles=self.plan['exits'][::2])

    def test_exact_clients_new_consent_and_proofs(self):
        self.keep()
        self.assertIsNone(self.desk.listener)
        self.assertEqual(self.plan['clients'], dict(port=self.port, profiles=[
            dict(line=1, country='DE'), dict(line=3, country='GB')]))
        db = self.desk._db['file']
        self.assertEqual([r[1] for r in db.execute('PRAGMA table_info(scrapoxy_clients)')],
                         ['line', 'country', 'port'])
        for p in self.info['profiles']:
            self.assertNotIn(p['password'], str(self.plan))
            self.assertNotIn(p['password'].encode(), db.serialize())
        for change in (dict(port=1024 if self.port != 1024 else 1025), dict(resume='old'), dict(confirm=1),
                       dict(profiles=self.plan['exits'][:2]), dict(profiles=self.plan['exits'])):
            self.post('start-group-port', 409, **dict(self.options, **change))
        self.post('start-group-port', 400, remember=self.plan['slot'], **self.options)
        with patch.object(vpn_personal, 'MAX_AGE', 1):
            self.post('start-group-port', 409, **self.options)
        with socket.socket() as blocker:
            blocker.bind(('127.0.0.1', self.port))
            blocker.listen()
            self.assertEqual(self.post('start-group-port', 409, **self.options)['code'], 'scrapoxy_port_busy')
        self.assertIsNone(self.desk.listener)
        info = self.post('start-group-port', **self.options)
        for old, new in zip(self.info['profiles'], info['profiles'], strict=True):
            self.assertEqual(old['username'], new['username'])
            self.assertNotEqual(old['password'], new['password'])
            self.assertIn(b' 407 ', clients.http(self, self.port, old).recv(4096))
            client = clients.http(self, self.port, new)
            clients.upstream(self, new['line'])
            self.assertIn(b' 200 ', client.recv(4096))
        self.post('stop-group-port', confirm=True, binding=info['binding'])
        self.post('start-group-port', 409, **self.options)

    def test_country_change_and_replacement(self):
        self.keep()
        self.observe(self.rows[2], code='NL', age=1)
        self.post('start-group-port', 409, **self.options)
        plan = self.post('open-group')
        self.post('start-group-port', 409, confirm=True, port=self.port, batch=plan['batch'],
                  resume=plan['slot'], profiles=plan['exits'][::2])
        self.assertIsNone(self.desk.listener)
        info = self.post('start-group-port', confirm=True, port=self.port, batch=plan['batch'],
                         profiles=plan['exits'][:2])
        self.post('stop-group-port', confirm=True, binding=info['binding'])
        self.assertEqual(self.post('open-group')['clients'], self.plan['clients'])
        self.post('save-group', **saved.save_request(saved.SavedGroup.review(self, 'http://new.invalid:8080')))
        self.assertNotIn('clients', self.post('open-group'))

    def test_write_failure_closes_listener_and_preserves_previous_assignments(self):
        self.keep()
        original = self.desk._file.save

        def fail_preferences(conn):
            if conn.execute('SELECT 1 FROM scrapoxy_clients WHERE line=2').fetchone():
                raise OSError
            original(conn)

        with patch.object(self.desk._file, 'save', side_effect=fail_preferences):
            result = self.post('start-group-port', 409, confirm=True, port=self.port, batch=self.plan['batch'],
                               profiles=self.plan['exits'][:2], remember=self.plan['slot'])
        self.assertEqual(result['code'], 'vault_write')
        self.assertIsNone(self.desk.listener)
        self.assertIsNone(self.desk._file)
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))
        current = self.post('open-group')
        self.assertEqual(current['clients'], self.plan['clients'])
        self.post('forget-group', slot=current['slot'], confirm=True)
        rows = self.desk._db['file'].execute('SELECT * FROM scrapoxy_clients').fetchall()
        self.assertEqual(rows, [])

    def test_provider_limit_survives_stop_and_unlock(self):
        self.keep()
        self.desk.handle('provider-budget', dict(provider='Scrapoxy', storage='file',
                                                 limit_bytes=4, period='day', confirm=True))
        info = self.post('start-group-port', **self.options)
        client = clients.http(self, self.port, info['profiles'][0])
        proxy = clients.upstream(self, 1)
        self.assertIn(b' 200 ', client.recv(4096))
        proxy.sendall(b'test')
        self.assertEqual(client.recv(4), b'test')
        self.post('stop-group-port', confirm=True, binding=info['binding'])
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))
        plan = self.post('open-group')
        result = self.post('start-group-port', 409, confirm=True, port=self.port, batch=plan['batch'],
                           resume=plan['slot'], profiles=plan['exits'][::2])
        self.assertEqual(result['code'], 'budget_exhausted')
        self.assertIsNone(self.desk.listener)


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class Desktop(QuickStartFixture):
    post = saved.SavedGroup.post
    observe = saved.SavedGroup.observe

    def test_restart_and_confirm_saved_port(self):
        from playwright.sync_api import expect

        self.desk = self.app.personal
        self.desk.handle('vault-create', dict(password=saved.PHRASE, confirm=True))
        clients.fixture(self)
        port = clients.spare_port()
        card = self.page.locator('#scrapoxy-import')

        def panel():
            self.open()
            self.page.locator('button[data-tab="sources"]').click()
            card.get_by_role('button', name='Import my exported list').click()
            card.get_by_role('button', name='Open saved Scrapoxy group').click()

        def password():
            line = card.get_by_role('group', name='Line 3 · GB')
            expect(line).to_contain_text('workbench-3')
            show = line.get_by_role('button', name='Show temporary password')
            show.click()
            expect(show).to_have_count(0)
            return line.locator('code').inner_text()

        panel()
        card.get_by_label('Assign clients to different accounts').check()
        for label in ('Line 1 · DE', 'Line 3 · GB', 'Save port and client assignments'):
            card.get_by_role('checkbox', name=label).check()
        card.get_by_label('Fixed local port').fill(str(port))
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Start protected group gateway').click()
        expect(card).to_contain_text('Port and client assignments saved.')
        old = password()
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Stop private gateway').click()
        resume = card.get_by_role('button', name='Resume saved clients')
        expect(resume).to_be_enabled()
        self.page.goto('about:blank')
        self.server.close()
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.app = self.server.app
        self.base = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.desk = self.app.personal
        self.desk._factory = lambda: None
        self.desk.schedule.background = False
        self.desk.handle('vault-unlock', dict(password=saved.PHRASE))
        with patch.object(vpn_personal, 'MAX_AGE', 1):
            panel()
            expect(resume).to_be_disabled()
        card.get_by_role('button', name='Open saved Scrapoxy group').click()
        expect(resume).to_be_enabled()
        self.assertNotIn(old, card.inner_text())
        messages = []
        self.page.once('dialog', lambda d: (messages.append(d.message), d.dismiss()))
        resume.click()
        self.assertIsNone(self.desk.listener)
        self.assertIn('127.0.0.1:' + str(port), messages[0])
        self.assertIn('workbench-3', messages[0])
        self.assertNotIn('workbench-2', messages[0])
        self.page.once('dialog', lambda d: d.accept())
        resume.click()
        fresh = password()
        self.assertNotEqual(fresh, old)
        client = clients.http(self, port, dict(username='workbench-3', password=fresh))
        clients.upstream(self, 3)
        self.assertIn(b' 200 ', client.recv(4096))
