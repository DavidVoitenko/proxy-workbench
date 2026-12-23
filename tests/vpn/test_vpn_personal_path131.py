"""Private imports to core and device bytes, using only synthetic session accounts."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.exits import Source, VpnError
from proxy_workbench.vpn.personal import PersonalPool
from proxy_workbench.vpn.preview import Preview
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_personal import selection


class PersonalPathTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: None)))
        self.preview = self.enterContext(closing(Preview(self.desk, owner_id='fixture', uid_getter=lambda: 123)))
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.reports = []

    def add(self, text, count):
        plan = self.desk.handle('preview', {'text': text})
        self.assertEqual((plan['valid'], plan['authenticated'], plan['rejected']), (count, count, 0))
        result = self.desk.handle('import', dict(ticket=plan['ticket'], storage='session'))
        self.assertEqual((result['added'], result['skipped']), (count, 0))
        # My proxies shows the addresses to the owner, but not the credentials.
        self.assertNotRegex(json.dumps(result), 'fixture-user|fixture-pass')
        self.reports.append(plan)

    def test_ip_urls_pasted_message_and_provider_json_to_core_and_clash(self):
        self.add('192.0.2.41:8111:fixture-user-ip:fixture-pass-ip\n'
                 'http://fixture-user-a:fixture-pass-a@shared.invalid:8112\n'
                 'fixture-user-b:fixture-pass-b@shared.invalid:8112\n'
                 'socks5://fixture-user-s:fixture-pass%40s%3A1@relay.invalid:1080\n'
                 'socks5h://fixture-user-h:fixture-pass%2540@named.invalid:1081', 5)
        self.add('Хост: pasted.invalid\nПорт: 1082\nПротокол: socks5h\n'
                 'Логин: fixture-user-paste\nПароль: fixture-pass-paste%40,!', 1)
        self.add(json.dumps([dict(id=81, status='ACTIVE', proxyType='SOCKS5',
                                  connection=dict(connectIp='cheap.invalid', socks5Port=1083, httpPort=8133),
                                  authentication=dict(username='fixture-user-json', password='fixture-pass-json'))]), 1)
        self.add(json.dumps(dict(status='success', errors=[], data=dict(items=[
            dict(status='Active', ip='seller.invalid', port_http=8114,
                 login='fixture-user-sale', password='fixture-pass-sale')]))), 1)
        self.verify_profiles([
            ('http', '192.0.2.41', 8111, 'fixture-user-ip', 'fixture-pass-ip'),
            ('http', 'shared.invalid', 8112, 'fixture-user-a', 'fixture-pass-a'),
            ('http', 'shared.invalid', 8112, 'fixture-user-b', 'fixture-pass-b'),
            ('socks5', 'relay.invalid', 1080, 'fixture-user-s', 'fixture-pass@s:1'),
            ('socks5h', 'named.invalid', 1081, 'fixture-user-h', 'fixture-pass%40'),
            ('socks5h', 'pasted.invalid', 1082, 'fixture-user-paste', 'fixture-pass-paste%40,!'),
            ('socks5', 'cheap.invalid', 1083, 'fixture-user-json', 'fixture-pass-json'),
            ('http', 'seller.invalid', 8114, 'fixture-user-sale', 'fixture-pass-sale'),
        ])

    def test_plain_json_to_core_and_clash(self):
        self.add(json.dumps([
            dict(protocol='http', host='plain.invalid', port=8031,
                 username='fixture-user-plain', password='fixture-pass-plain'),
            dict(protocol='socks5', host='json.invalid', port=1084,
                 username='fixture-user-socks', password='fixture-pass-socks@1'),
            dict(protocol='socks5h', host='domain.invalid', port=1085,
                 username='fixture-user-remote', password='fixture-pass-remote%40'),
        ]), 3)
        self.verify_profiles([
            ('http', 'plain.invalid', 8031, 'fixture-user-plain', 'fixture-pass-plain'),
            ('socks5', 'json.invalid', 1084, 'fixture-user-socks', 'fixture-pass-socks@1'),
            ('socks5h', 'domain.invalid', 1085, 'fixture-user-remote', 'fixture-pass-remote%40'),
        ])

    def test_wrapped_json_distinguishes_accounts_and_retains_tls(self):
        self.add(json.dumps({'proxies': [
            dict(protocol='HTTPS', host='shared.invalid', port='8443',
                 username='fixture-user-tls', password='fixture-pass-tls%40'),
            dict(protocol='https', host='shared.invalid', port=8443,
                 username='fixture-user-second', password='fixture-pass-second@2'),
        ]}), 2)
        self.verify_profiles([
            ('https', 'shared.invalid', 8443, 'fixture-user-tls', 'fixture-pass-tls%40'),
            ('https', 'shared.invalid', 8443, 'fixture-user-second', 'fixture-pass-second@2'),
        ])

    def verify_profiles(self, expected):
        pool = PersonalPool(self.desk)
        self.assertEqual(pool.candidates(), [])
        ids = [row['id'] for row in self.desk.handle('list', {})['items']]
        # Exercise the normal worker and history path, substituting only the measurement.
        with patch.object(personal_check, 'check_one', return_value=('passed', 4, None, 'passed', 12, None)) as check:
            self.desk.handle('check', dict(ids=ids, target='https://service.invalid/ready'))
            self.desk.worker.join(5)
            self.assertFalse(self.desk.running)
            self.assertEqual(check.await_count, len(expected))
        status = self.preview.action(dict(action='status'))
        selected = selection(status['candidates'][::-1])
        self.assertCountEqual([row['id'] for row in selected], ids)
        with self.assertRaisesRegex(VpnError, '^approval_required$'):
            pool.resolve()
        receipt = pool.approve(selected, confirm=True)
        self.addCleanup(pool.revoke)
        exits = pool.resolve()
        self.assertTrue(all(item.source is Source.OWNER_APPROVED for item in exits))
        self.assertCountEqual([(e.entry.endpoint.scheme, e.entry.endpoint.host, e.entry.endpoint.port,
                                e.entry.username, e.entry.password) for e in exits], expected)

        private = dict(selection=selected, confirm=True, include_credentials=True, confirm_credentials=True)
        report = self.preview.action(dict(private, action='formats'))
        self.assertEqual(report['formats']['clash']['export'], 'ready')
        self.assertEqual(report['transport']['socks5h'],
                         [i for i, e in enumerate(exits) if e.entry.endpoint.scheme == 'socks5h'])
        self.assertEqual(report['transport']['proxy_hostnames'],
                         [i for i, e in enumerate(exits) if e.entry.endpoint.host.endswith('.invalid')])
        with self.assertRaisesRegex(personal.PersonalError, '^confirmation_required$'):
            self.preview.action(dict(private, action='export', format='clash', confirm_credentials=False))
        exported = self.preview.action(dict(private, action='export', format='clash'))
        bindings = vpn_core.Bindings(17123, 17124)
        config = vpn_core.render_config(exits, bindings)
        provider = vpn_core.render_provider(exits)
        rows = json.loads(config.to_bytes())['proxies']
        self.assertEqual(rows, json.loads(provider.to_bytes())['proxies'])
        self.assertEqual(rows, json.loads(exported['content'])['proxies'])
        # Match complete rows. Matching separate sets of usernames and passwords
        # would miss credentials swapped between accounts at the same endpoint.
        types = {'http': 'http', 'https': 'http', 'socks5': 'socks5', 'socks5h': 'socks5'}
        self.assertCountEqual([
            (p['type'], p.get('tls'), p.get('skip-cert-verify'), p.get('udp'),
             p['server'], p['port'], p['username'], p['password']) for p in rows
        ], [
            (types[scheme], scheme == 'https' if types[scheme] == 'http' else None,
             False if scheme == 'https' else None, False if types[scheme] == 'socks5' else None, *fields)
            for scheme, *fields in expected
        ])
        self.assertEqual(len({p['name'] for p in rows}), len(expected))

        self.reports.extend([status, receipt, report, [e.public() for e in exits]])
        public = json.dumps(self.reports) + repr((config, provider, bindings, exits))
        for marker in ('fixture-user', 'fixture-pass', '192.0.2.41', '.invalid', 'sec_', bindings.password,
                       bindings.secret):
            self.assertNotIn(marker, public)
        self.assertFalse(list(self.home.iterdir()))
