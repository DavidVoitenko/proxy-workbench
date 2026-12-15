"""Private imports use explicit syntax, never a search for addresses in prose."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from proxy_workbench import personal
from tests.offline_guard import offline_network


LOGIN = 'synthetic-user-marker'
PASSWORD = 'synthetic-password-marker'


class PersonalImportTest(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)

    def test_mixed_formats_and_line_numbers(self):
        text = '\n'.join([
            '\ufeff# test batch', 'A message containing 192.0.2.12:1000 is not a record.',
            f'• proxy.invalid:8000:{LOGIN}:{PASSWORD}', f'{LOGIN}:{PASSWORD}@proxy.invalid:8000',
            'protocol,host,port,password,login', f'socks5h,[2001:db8::1],9000,"a,b;@%","{LOGIN}"',
            'user\tpassword\tip\tport', f'{LOGIN}\t{PASSWORD}\t192.0.2.1\t7000',
            'Адрес;Порт;Логин;Пароль', f'proxy.invalid;8000;{LOGIN}2;{PASSWORD}',
            'Proxy: https://edge.invalid:8001', f'Username: {LOGIN}', f'Password: {PASSWORD}',
            'Host=edge.invalid | Port=8002 | user=example | password=literal%40',
            '1. socks5://proxy.invalid:1234', 'proxy.invalid,8080',
        ])
        entries, plan = personal.parse_list(text)
        self.assertEqual((plan['valid'], plan['duplicates'], plan['authenticated']), (8, 1, 6))
        self.assertEqual(plan['issues'], [dict(line=2, code='invalid_address')])
        self.assertEqual(entries[1].endpoint.canonical, 'socks5h://[2001:db8::1]:9000')
        self.assertEqual(entries[1].password, 'a,b;@%')
        self.assertEqual(entries[4].endpoint.canonical, 'https://edge.invalid:8001')
        self.assertEqual(entries[5].password, 'literal%40')
        for marker in (LOGIN, PASSWORD):
            self.assertNotIn(marker, repr(entries))
            self.assertNotIn(marker, json.dumps(plan))

    def test_ambiguous_values_need_explicit_order_and_never_appear_in_preview(self):
        text = f'edge.invalid|8000|{PASSWORD}|{LOGIN}'
        first = self.desk.handle('preview', {'text': text})
        self.assertTrue(first['ambiguous'])
        self.assertIsNone(first['ticket'])
        self.assertEqual(first['issues'], [dict(line=1, code='ambiguous_columns')])
        chosen = self.desk.handle('preview', {'text': text, 'order': 'host,port,password,user'})
        self.assertEqual(chosen['authenticated'], 1)
        result = self.desk.handle('import', {'ticket': chosen['ticket'], 'storage': 'session'})
        self.assertEqual(result['added'], 1)
        with self.desk._store('session').resolve(result['items'][0]['id']) as access:
            self.assertEqual(access.auth, (LOGIN, PASSWORD))
        for marker in (LOGIN, PASSWORD):
            self.assertNotIn(marker, str((first, chosen, result)))
        self.assertFalse(list(self.home.iterdir()))
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_table$'):
            self.desk.handle('preview', {'text': text, 'order': [LOGIN, PASSWORD]})

    def test_all_order_options_and_explicit_headers(self):
        values = {'user':LOGIN, 'password':PASSWORD, 'host':'edge.invalid', 'port':'8111'}
        for order in ('host,port,user,password', 'host,port,password,user',
                      'user,password,host,port', 'password,user,host,port',
                      'host,user,password', 'host,password,user'):
            parts = order.split(',')
            mapping = values if 'port' in parts else dict(values, host='edge.invalid:8111')
            raw = '\t'.join(mapping[name] for name in parts)
            self.assertTrue(personal.parse_list(raw)[1]['ambiguous'])
            rows, summary = personal.parse_list(raw, order=order)
            self.assertEqual(summary['valid'], 1)
            self.assertEqual((rows[0].username, rows[0].password), (LOGIN, PASSWORD))
        rows, summary = personal.parse_list('host,port,user,password\na.invalid,8000,u,p\n\nb.invalid,9000,u,p')
        self.assertEqual(len(rows), 1)
        self.assertTrue(summary['ambiguous'])
        self.assertEqual(summary['issues'][0]['line'], 4)

    def test_reject_partial_rows_headers_conflicts_and_prose(self):
        for raw in ('Price,1234', 'password:1234', 'Login:1234', 'http://example.invalid:8000/path',
                    'Here is an address 192.0.2.1:80', 'https://example.invalid:8000/ # text',
                    'host,port,user,login,password', 'host,port,user', 'host,port,user,unknown',
                    'host,port,user,password\na.invalid,8000,u,',
                    'host,port,user,password\na.invalid,8000,u,"unfinished',
                    'host,port,user,password\na.invalid,8000,u,"unfinished\nhidden.invalid:80\nend"',
                    'ip,port,user,password\na.invalid,8000,u,p,extra',
                    'host,port\nu:p@host.invalid,80', 'host,user,password\nu:p@host.invalid:80,x,y',
                    'host,port,scheme\nproxy.invalid,80,ftp',
                    'Host: proxy.invalid\nPort: 80\nLogin: missing',
                    'edge.invalid:80:user:pass@other.invalid:1234',
                    'a.invalid:80:u:p,b.invalid:80:q:p', 'broken\x0bedge.invalid:80'):
            with self.subTest(case=raw.splitlines()[0]):
                entries, plan = personal.parse_list(raw)
                self.assertFalse(entries)
                self.assertTrue(plan['rejected'])
        entries, plan = personal.parse_list('host,port,user,password\np.invalid,80,u,one\np.invalid,80,u,two')
        self.assertEqual(entries[0].password, 'one')
        self.assertEqual(plan['issues'], [dict(line=3, code='conflicting_password')])

    def test_strict_original_authority_preserves_percent_encoding_only_in_userinfo(self):
        for authority in ('[fe80::1%25en0]:8080', '[fe80::1%25zone|x]:8080', '[::1]|ignored:80',
                          '[::1]\u202e:80', '[fe80::1%25\u202e]:80', 'edge\u202e.invalid:80', 'edge|other:80'):
            for entry in (f'http://{LOGIN}:{PASSWORD}@{authority}', f'{authority}:{LOGIN}:{PASSWORD}'):
                with self.assertRaises(personal.PersonalError) as error:
                    personal.parse_entry(entry)
                self.assertEqual(error.exception.code, 'invalid_address')
                self.assertNotIn(LOGIN, repr(error.exception))
                self.assertNotIn(PASSWORD, repr(error.exception))
        value = personal.parse_entry('socks5h://user%25name:p%40ss%7C%25@[2001:db8::1]:8000/')
        self.assertEqual((value.username, value.password), ('user%name', 'p@ss|%'))

    def test_limits_and_non_table_credentials(self):
        text = 'p.invalid:80:u:pass;word\nhttps://user:pass%2Cword@a.invalid:81'
        entries, plan = personal.parse_list(text)
        self.assertEqual([entry.password for entry in entries], ['pass;word', 'pass,word'])
        self.assertEqual(plan['rejected'], 0)
        self.assertEqual(personal.parse_list('invalid\n' * 1000)[1]['rejected'], 1000)
        self.assertEqual(len(personal.parse_list('invalid\n' * 1000)[1]['issues']), 50)
        self.assertEqual(personal.parse_list('x' * 4097)[1]['issues'][0]['code'], 'too_long')
        for text, reason in [('x\n' * 1001, 'too_many_rows'), ('a' * (personal.MAX_INPUT + 1), 'invalid_size'),
                             ('\ud800', 'invalid_size')]:
            with self.assertRaisesRegex(personal.PersonalError, '^' + reason + '$'):
                personal.parse_list(text)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_ui_order_is_applied_only_to_the_next_paste(self):
        from tests.test_personal_ui import HARNESS, SCRIPT
        from tests.web_support import node_ok, panel_script
        node_ok(HARNESS + panel_script(SCRIPT) + r"""
(async () => {
  await click('Add my proxies');
  const raw = 'edge.invalid|8000|' + hidden + '|example';
  const paste = () => byTag('textarea')[0].events.paste({preventDefault(){},clipboardData:{getData:()=>raw}});
  const plan = {valid:0,authenticated:0,duplicates:0,rejected:1,ambiguous:true,
                issues:[{line:1,code:'ambiguous_columns',sample:hidden}],system_available:false};
  answer(plan);
  paste();
  await tick();
  assert.ok(byTag('details')[0].open);
  assert.match(root.textContent,/Which column is the login/);
  assert.ok(!root.textContent.includes(hidden));
  byTag('select')[0].value = 'host,port,password,user';
  answer({...plan,valid:1,authenticated:1,ambiguous:false,issues:[],rejected:0});
  paste();
  await tick();
  assert.deepEqual(calls.at(-1),['/api/personal/preview',{text:raw,order:'host,port,password,user'}]);
  answer(plan);
  paste();
  await tick();
  assert.deepEqual(calls.at(-1),['/api/personal/preview',{text:raw}]);
  assert.ok(!root.textContent.includes(hidden));
})().catch(err=>{console.error(err);process.exitCode=1;});
""")
