"""Manual import of synthetic IPRoyal Datacenter lines, without a provider API."""
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.proxies.own import desk as personal
from tests.support.offline_guard import offline_network


class IPRoyalManualImportTest(unittest.TestCase):
    def test_formatted_list_keeps_http_and_socks5_separate_after_confirmation(self):
        attempts = self.enterContext(offline_network())
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(desk.close)
        login, password = 'synthetic-dc-login', 'synthetic-dc-password'
        text = (f'192.0.2.45:12323:{login}:{password}\r\n'
                f'socks5://{login}:{password}@192.0.2.45:12324\r\n')

        plan = desk.handle('preview', {'text': text})
        self.assertEqual((plan['valid'], plan['authenticated'], plan['rejected']), (2, 2, 0))
        self.assertEqual(desk.handle('list', {})['items'], [])
        request = dict(ticket=plan['ticket'], storage='session', provider='IPRoyal Datacenter')
        result = desk.handle('import', request)
        self.assertEqual(result['added'], 2)
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            desk.handle('import', request)

        rows = desk.handle('list', {})['items']
        self.assertEqual({row['proxy'] for row in rows},
                         {'http://192.0.2.45:12323', 'socks5://192.0.2.45:12324'})
        for row in rows:
            self.assertEqual(row['provider'], 'IPRoyal Datacenter')
            self.assertFalse(row.get('managed'))
            with desk._store('session').resolve(row['id']) as access:
                self.assertEqual(access.auth, (login, password))
        for marker in (login, password):
            self.assertNotIn(marker, repr((plan, result, rows)))
        self.assertEqual(list(home.iterdir()), [])
        self.assertEqual(attempts, [])
