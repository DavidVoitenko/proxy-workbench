"""Private provider messages through the ordinary parser and desktop endpoints."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import secrets
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


FIRST = 'Host: first.invalid\nPort: 8123\nUsername: demo-user\nPassword: a,b;|%40#@!'
SECOND = 'IP-адрес: second.invalid\nПорт: 8124\nИмя пользователя: пример\nПароль: букв@:%25|;,'
BOTH = FIRST + '\n' + SECOND
CREDENTIALS = [('demo-user', 'a,b;|%40#@!'), ('пример', 'букв@:%25|;,')]


class PersonalBlocks(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def parse(self, text, **kwargs):
        entries, plan = personal.parse_list(text, **kwargs)
        displayed = json.dumps(plan, ensure_ascii=False) + repr(entries)
        for marker in ('secret-marker', 'login-marker', *[c for pair in CREDENTIALS for c in pair]):
            self.assertNotIn(marker, displayed)
        return entries, plan

    def test_adjacent_multilingual_blocks_and_unrelated_table_retain_original_order(self):
        text = '\n'.join(['Dear customer,', BOTH, '', 'Host;Port;Login;Password',
                          'table.invalid;8125;table-user;"quoted;password"', '', 'last.invalid:8126'])
        entries, plan = self.parse(text.replace('\n', '\r\n'))
        self.assertEqual((plan['valid'], plan['authenticated'], plan['issues']), (4, 3, []))
        self.assertEqual([entry.endpoint.port for entry in entries], [8123, 8124, 8125, 8126])
        self.assertEqual([(entry.username, entry.password) for entry in entries[:2]], CREDENTIALS)
        self.assertEqual(entries[2].password, 'quoted;password')
        self.assertIsNone(entries[3].password)

    def test_literal_values_including_leading_separator_percent_colons_and_quotes(self):
        password = '|secret-marker;foo,a@b%40:#/?"=+&'
        user = 'login-marker+@x,z;|%25'
        for separator in (': ', ':', '=', ':\t'):
            with self.subTest(separator=separator):
                text = '\n'.join(['Host: [2001:db8::1]', 'Port: 1080', 'Protocol: socks5h',
                                  'Password' + separator + password, 'Username' + separator + user])
                entries, plan = self.parse(text)
                self.assertEqual(plan['issues'], [])
                self.assertEqual(entries[0].endpoint.canonical, 'socks5h://[2001:db8::1]:1080')
                self.assertEqual((entries[0].username, entries[0].password), (user, password))

    def test_adjacent_partial_groups_cannot_borrow_a_port_login_or_password(self):
        for left, right in [
            ('Port: 8001', 'Host: right.invalid\nUsername: u\nPassword: p'),
            ('Host: left.invalid\nPort: 8001\nUsername: u', 'Host: right.invalid\nPort: 8002\nPassword: p'),
            ('Host: left.invalid\nPort: 8001\nPassword: p', 'Host: right.invalid\nPort: 8002\nUsername: u'),
            ('Host: left.invalid\nPort: 8001\nUsername: u', 'Token: 1234\nPassword: p'),
            ('Host: left.invalid\nPort: 8001\nPassword: p', '# new record\nUsername: u'),
        ]:
            with self.subTest(left=left):
                entries, plan = self.parse('\n'.join((left, right, SECOND)))
                self.assertEqual(len(entries), 1)
                self.assertEqual((entries[0].username, entries[0].password), CREDENTIALS[1])
                self.assertGreaterEqual(plan['rejected'], 1)
                self.assertEqual(plan['issues'][0]['line'], 1)

    def test_adjacent_complete_standalone_record_and_vertical_table_still_work(self):
        text = '\n'.join([FIRST, 'user:secret-marker@next.invalid:8080',
                          'Host: | last.invalid', 'Port: | 8888',
                          'Login: | login-marker', 'Password: | secret-marker'])
        entries, plan = self.parse(text)
        self.assertEqual(plan['issues'], [])
        self.assertEqual([entry.endpoint.port for entry in entries], [8123, 8080, 8888])
        self.assertEqual([entry.username for entry in entries], ['demo-user', 'user', 'login-marker'])
        self.assertEqual(entries[-1].password, 'secret-marker')

    def test_malformed_credentials_never_become_a_second_address_or_open_proxy(self):
        for fields in ('Username:\nPassword: secret-marker', 'Password:\nUsername: login-marker',
                       'Username: login-marker\nLogin: other\nPassword: secret-marker',
                       'Login:secret-marker@second.invalid:8124\nPassword: unused',
                       'Login: login-marker\nPassword: secret-marker;Host:other.invalid',
                       'Login: login-marker\nPassword: secret-marker,other.invalid:9999',
                       'Login: login-marker\nPassword: secret-marker|API_key:abc',
                       'Password: ' + 'x'*4097, 'Username |\nPassword | secret-marker',
                       'Password: secret-marker with prose\nUsername: login-marker'):
            with self.subTest(fields=fields[:28]):
                entries, plan = self.parse('Host: one.invalid\nPort: 8000\n' + fields)
                self.assertEqual(entries, [])
                self.assertGreater(plan['rejected'], 0)

    def test_duplicate_conflict_and_unlabelled_rows_keep_their_own_numbers(self):
        text = '\n'.join((FIRST, FIRST, FIRST.replace('a,b;|%40#@!', 'secret-marker'),
                          'third.invalid|9000|login-marker|secret-marker'))
        entries, plan = self.parse(text)
        self.assertEqual((len(entries), plan['duplicates'], plan['ambiguous']), (1, 1, True))
        self.assertEqual(plan['issues'], [dict(line=9, code='conflicting_password'),
                                          dict(line=13, code='ambiguous_columns')])
        entries, chosen = self.parse(text, order='host,port,user,password')
        self.assertEqual(len(entries), 2)
        self.assertFalse(chosen['ambiguous'])
        self.assertEqual((entries[0].username, entries[0].password), CREDENTIALS[0])
        self.assertEqual((entries[1].username, entries[1].password), ('login-marker', 'secret-marker'))

    def test_desktop_preview_replacement_transaction_failure_and_single_use_ticket(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(home)))
        desk = server.app.personal
        desk._factory = lambda: None

        def post(operation, status=200, **body):
            response = server.client.post('/api/personal/' + operation, json=body)
            self.assertEqual(response.status_code, status)
            self.assertEqual(response.headers['cache-control'], 'no-store')
            data = response.json()
            for marker in ('secret-marker', *[c for pair in CREDENTIALS for c in pair]):
                self.assertNotIn(marker, json.dumps(data, ensure_ascii=False))
            return data

        old = post('preview', text=FIRST)
        plan = post('preview', text=BOTH)
        self.assertEqual((plan['valid'], plan['authenticated'], plan['rejected']), (2, 2, 0))
        self.assertNotIn('first.invalid', json.dumps(plan))
        self.assertNotIn('second.invalid', json.dumps(plan))
        self.assertEqual(post('import', 409, storage='session', ticket=old['ticket'])['code'], 'preview_expired')
        self.assertFalse(post('list')['items'])
        vault = desk._vault('session')
        ready = vault.mark_ready

        def fail_second(ref):
            if any(vault.state(key) == 'ready' for key in vault.refs()):
                raise secrets.SecretVaultLocked('secret-marker')
            ready(ref)

        with patch.object(vault, 'mark_ready', side_effect=fail_second):
            self.assertEqual(post('import', 409, storage='session', ticket=plan['ticket'])['code'], 'unavailable')
        self.assertFalse(post('list')['items'])
        self.assertFalse(vault.refs())
        self.assertEqual(post('import', 409, storage='session', ticket=plan['ticket'])['code'], 'preview_expired')
        plan = post('preview', text=BOTH)
        result = post('import', storage='session', ticket=plan['ticket'])
        self.assertEqual((result['added'], result['skipped']), (2, 0))
        for index, row in enumerate(result['items']):
            with desk._store('session').resolve(row['id']) as access:
                self.assertEqual(access.auth, CREDENTIALS[index])
        self.assertEqual(post('import', 409, storage='session', ticket=plan['ticket'])['code'], 'preview_expired')
        retry = post('preview', text=BOTH)
        result = post('import', storage='session', ticket=retry['ticket'])
        self.assertEqual((result['added'], result['skipped']), (0, 2))
        self.assertFalse(desk.path.exists())
