"""Private quoted fields through the normal, offline personal desk."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network

LOGIN = ' login-marker A;B|C,D@E%40 "desk" '
PASSWORD = ' secret-marker, blue;green|red:user @%40 "double" '


def quoted(value):
    return '"' + value.replace('"', '""') + '"'


USER = quoted(LOGIN)
SECRET = quoted(PASSWORD)
BLOCK = f'Host: edge.invalid\nPort: 8123\nLogin: {USER}\nPassword: {SECRET}'


class QuotedFields(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        for name in ('check_one', 'private_client', 'resolve_address'):
            denied = self.enterContext(patch.object(personal_check, name, side_effect=AssertionError))
            self.addCleanup(denied.assert_not_called)

    def private(self, data):
        for marker in ('login-marker', 'secret-marker', 'token-marker', 'vault-marker'):
            self.assertFalse(marker in str(data), 'unexpected credential in public output')

    def request(self, operation, **body):
        response = self.desk.handle(operation, body)
        self.private(json.dumps(response, ensure_ascii=False))
        return response

    def parse(self, text, **options):
        entries, plan = personal.parse_list(text, **options)
        self.private((entries, plan))
        return entries, plan

    def check_auth(self, item, expected=(LOGIN, PASSWORD)):
        with self.desk._store(item['storage']).resolve(item['id']) as resolved:
            self.private(repr(resolved))
            self.assertTrue(resolved.auth == expected, 'credentials changed')

    def test_examples_from_the_import_guide(self):
        guide = Path(__file__).resolve().parents[3] / 'docs' / 'proxies/personal-import.md'
        section = guide.read_text(encoding='utf-8').split('### Quoted logins and passwords', 1)[1]
        batch, ambiguous = [part.partition('\n```')[0] for part in section.split('```text\n')[1:3]]
        preview = self.request('preview', text=batch)
        self.assertEqual((preview['valid'], preview['authenticated'], preview['issues']), (3, 3, []))
        items = self.request('import', storage='session', ticket=preview['ticket'])['items']
        expected = {
            'http://first.invalid:8123': ('demo user', 'blue, green | red; %40'),
            'http://second.invalid:8124': ('desk 2', 'two "quoted" words'),
            'http://third.invalid:8125': ('desk 3', ' padded: password '),
        }
        for item in items:
            self.check_auth(item, expected[item['proxy']])
        self.assertTrue(self.request('preview', text=ambiguous)['ambiguous'])
        chosen = self.request('preview', text=ambiguous, order='host,port,password,user')
        self.assertEqual((chosen['valid'], chosen['issues']), (1, []))

    def test_adjacent_localized_blocks_preserve_exact_fields_through_import(self):
        raw = '\r\n'.join(
            (
                BLOCK,
                'Прокси: https://second.invalid:8443',
                f'Логин={USER}',
                f'Пароль={SECRET}',
                'Host | third.invalid',
                'Port | 8000',
                f'User | {USER}',
                f'Pass | {SECRET}',
                'Host\t[2001:db8::1]',
                'Port\t1080',
                'Protocol\tsocks5h',
                f'Login\t{USER}',
                f'Password\t{SECRET}',
                'Проксі:next.invalid:8000',
                f'Ім’я користувача:{USER}',
                f'Пароль:{SECRET}',
            )
        )
        preview = self.request('preview', text=raw)
        self.assertEqual((preview['valid'], preview['authenticated'], preview['issues']), (5, 5, []))
        self.assertNotIn('.invalid', str(preview))
        result = self.request('import', storage='session', ticket=preview['ticket'])
        self.assertEqual(result['added'], 5)
        for item in result['items']:
            self.check_auth(item)
        self.request('export', ids=[item['id'] for item in result['items']], format='txt')
        self.assertFalse(list(self.home.iterdir()))
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.request('import', storage='session', ticket=preview['ticket'])

    def test_inline_pairs_and_colon_fields_keep_quoted_separators(self):
        for sep in (',', ' | ', ';', '\t'):
            with self.subTest(separator=sep):
                text = sep.join(
                    ('Host=desk.invalid', 'Port=8443', 'Protocol=https', 'Username=' + USER, 'Password=' + SECRET)
                )
                entries, plan = self.parse(text)
                self.assertEqual(plan['issues'], [])
                self.assertEqual(entries[0].endpoint.canonical, 'https://desk.invalid:8443')
                self.assertTrue((entries[0].username, entries[0].password) == (LOGIN, PASSWORD))
        for host in ('desk.invalid', '[2001:db8::a]'):
            entries, plan = self.parse(f'{host}:9000:{USER}:{SECRET}')
            self.assertEqual(plan['issues'], [])
            self.assertTrue((entries[0].username, entries[0].password) == (LOGIN, PASSWORD))

    def test_ambiguous_order_repreview_and_ticket_invalidation(self):
        for sep in (',', ';', '|', '\t'):
            text = sep.join(('desk.invalid', '8123', SECRET, USER))
            original = self.request('preview', text=BLOCK)
            preview = self.request('preview', text=text)
            self.assertTrue(preview['ambiguous'])
            self.assertIsNone(preview['ticket'])
            self.assertEqual(preview['issues'], [{'line': 1, 'code': 'ambiguous_columns'}])
            with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
                self.request('import', storage='session', ticket=original['ticket'])
            chosen = self.request('preview', text=text, order='host,port,password,user')
            self.assertEqual((chosen['authenticated'], chosen['issues']), (1, []))
            result = self.request('import', storage='session', ticket=chosen['ticket'])
            self.check_auth(result['items'][0])
            self.assertTrue(self.request('preview', text=text)['ambiguous'])

    def test_quotes_in_tables_and_labeled_doubled_quotes(self):
        raw = '\n'.join(
            (
                '| Host | Port | Login | Password |',
                '| --- | --- | --- | --- |',
                f'| first.invalid | 8000 | {USER} | {SECRET} |',
                '',
                'host,port,password,login',
                f'second.invalid,8001, {SECRET} , {USER} ',
                '',
                f'Host: third.invalid;Port: 8002;Login: {USER};Password: {SECRET}',
            )
        )
        entries, plan = self.parse(raw)
        self.assertEqual((len(entries), plan['issues']), (3, []))
        self.assertTrue(all((e.username, e.password) == (LOGIN, PASSWORD) for e in entries))

    def test_unclosed_value_never_promotes_a_continuation_to_an_endpoint(self):
        for start in (
            'Password: "secret-marker',
            'Login: "login-marker',
            'Host: first.invalid\nPort: 8123\nLogin: demo\nPassword: "secret-marker',
            'Host=first.invalid;Port=8123;User=demo;Password="secret-marker',
            'first.invalid:8123:login-marker:"secret-marker',
            'host,port,user,password\nfirst.invalid,8123,demo,"secret-marker',
        ):
            entries, plan = self.parse(start + '\nnot-an-endpoint.invalid:9000\ncontinued"\n\nsafe.invalid:9001')
            self.assertEqual([e.endpoint.port for e in entries], [9001])
            self.assertEqual(len(plan['issues']), 1)
            self.assertIn(plan['issues'][0]['code'], ('invalid_credentials', 'invalid_table'))

    def test_ambiguous_prose_link_or_malformed_quote_cannot_downgrade_to_open_access(self):
        prefix = 'Host: first.invalid\nPort: 8123\nLogin: login-marker\nPassword: '
        for value in (
            'secret-marker goes here',
            '"secret-marker" extra',
            '"secret-marker",extra.invalid:9000',
            '"secret-marker" | Login: second',
            '""',
            '"   "',
            '"secret-marker\tuser"',
            '"https://service.invalid/rotate?token=token-marker"',
            '"API_KEY:token-marker"',
            '"secret-marker;Token:token-marker"',
            '"secret-marker" "tail"',
        ):
            entries, plan = self.parse(prefix + value)
            self.assertFalse(entries)
            self.assertEqual(plan['issues'], [{'line': 1, 'code': 'invalid_credentials'}])
        entries, plan = self.parse(BLOCK + '\n' + BLOCK + '\n' + BLOCK.replace(SECRET, '"changed"'))
        self.assertEqual((len(entries), plan['duplicates']), (1, 1))
        self.assertEqual(plan['issues'], [{'line': 9, 'code': 'conflicting_password'}])

    def test_bad_field_boundaries_do_not_hide_the_next_complete_record(self):
        for bad in (
            'edge.invalid:8000:"bad:login":"secret-marker"',
            'edge.invalid:8000:"login-marker":""',
            'edge.invalid:8000:"login-marker":"secret-marker" junk',
            'edge.invalid:8000:"login-marker":"secret-marker";extra.invalid:1234',
            'edge.invalid:8000:"login-marker":"secret-marker;Token:token-marker"',
        ):
            entries, plan = self.parse(bad + '\nsafe.invalid:9000')
            self.assertEqual([x.endpoint.port for x in entries], [9000])
            self.assertEqual(plan['issues'], [{'line': 1, 'code': 'invalid_credentials'}])

    def test_unlabeled_quoted_fields_support_all_six_orders(self):
        for order in (
            'host,port,user,password',
            'host,port,password,user',
            'user,password,host,port',
            'password,user,host,port',
            'host,user,password',
            'host,password,user',
        ):
            fields = {
                'host': 'edge.invalid' if 'port' in order else 'edge.invalid:8123',
                'port': '8123',
                'user': USER,
                'password': SECRET,
            }
            text = ','.join(fields[field] for field in order.split(','))
            with self.subTest(order=order):
                self.assertTrue(self.request('preview', text=text)['ambiguous'])
                entries, plan = self.parse(text, order=order)
                self.assertEqual(plan['issues'], [])
                self.assertTrue((entries[0].username, entries[0].password) == (LOGIN, PASSWORD))

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable')
    def test_encrypted_reopen_preserves_values_without_echo(self):
        phrase = 'vault-marker-example-phrase'
        self.request('vault-create', password=phrase, confirm=True)
        preview = self.request('preview', text=BLOCK)
        self.request('import', ticket=preview['ticket'], storage='file')
        self.request('vault-lock')
        self.private((self.home / file_vault.FILENAME).read_bytes())
        self.assertEqual(self.request('list')['items'], [])
        self.request('vault-unlock', password=phrase)
        self.check_auth(self.request('list')['items'][0])
