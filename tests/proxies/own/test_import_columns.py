"""Localized CSV/TSV headings for private imports. Synthetic data only."""
import json
import unittest

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.own.imports import MixedRows
from tests.support.offline_guard import offline_network


LOGIN = 'synthetic-login-marker'
PASSWORD = 'synthetic-pass-marker'


class ImportColumnsTest(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])

    def parse(self, text, **options):
        entries, plan = personal.parse_list(text, **options)
        for marker in (LOGIN, PASSWORD):
            self.assertNotIn(marker, json.dumps(plan))
            self.assertNotIn(marker, repr(entries))
        return entries, plan

    def test_localized_headers_in_each_language(self):
        headers = {
            'ru': 'Хост;Порт;Имя пользователя;Пароль',
            'ru-spelling': 'IP-адрес;ПОРТ ПРОКСИ;Логин_прокси;Пароль прокси:',
            'uk': "Адреса;Порт;Ім’я користувача;Пароль",
            'uk-login': 'Проксі\tПорт\tЛогін\tПароль',
            'en': 'Proxy Address,Proxy-Port,User Name,Proxy Password',
            'de': 'IP-Adresse;Port;Benutzername;Kennwort',
            'de-alt': 'Adresse;Port;Benutzer;Passwort',
            'es': 'Dirección IP;Puerto;Nombre de usuario;Contraseña',
            'es-plain': 'Servidor|Puerto|Usuario|Contrasena',
        }
        for language, header in headers.items():
            delimiter = next(sep for sep in '\t;|,' if sep in header)
            row = delimiter.join(['edge.invalid', '8080', LOGIN, PASSWORD])
            with self.subTest(language=language):
                entries, plan = self.parse(f'{header}\n{row}')
                self.assertEqual(plan['issues'], [])
                self.assertEqual(entries[0].endpoint.canonical, 'http://edge.invalid:8080')
                self.assertEqual((entries[0].username, entries[0].password), (LOGIN, PASSWORD))

    def test_localized_scheme_column_and_labeled_lines(self):
        entries, plan = self.parse('\n'.join([
            'Protokoll;Host;Port;Benutzer;Passwort', f'socks5h;a.invalid;1080;{LOGIN};{PASSWORD}', '',
            'Tipo,Servidor,Puerto', 'https,b.invalid,8443', '',
            'Проксі: c.invalid:3128', f'Логін: {LOGIN}', f'Пароль: {PASSWORD}', '',
            'Servidor: d.invalid:3129', f'Usuario: {LOGIN}', f'Contraseña: {PASSWORD}',
        ]))
        self.assertEqual(plan['issues'], [])
        self.assertEqual([entry.endpoint.canonical for entry in entries],
                         ['socks5h://a.invalid:1080', 'https://b.invalid:8443',
                          'http://c.invalid:3128', 'http://d.invalid:3129'])
        self.assertEqual([entry.password for entry in entries], [PASSWORD, None, PASSWORD, PASSWORD])

    def test_safe_columns_are_dropped_and_order_is_kept(self):
        text = '\n'.join([
            '№;Страна;Хост;Порт;Логин;Пароль;Комментарий;Срок действия',
            f'1;DE;b.invalid;8001;{LOGIN}1;{PASSWORD}1;office;2027-01-01',
            f'2;NL;a.invalid;8002;{LOGIN}2;{PASSWORD}2;"note; with delimiter";2027-02-01',
            f'3;US;c.invalid;8003;{LOGIN}3;{PASSWORD}3;;',
        ])
        entries, plan = self.parse(text)
        self.assertEqual(plan['issues'], [])
        self.assertEqual([entry.endpoint.canonical for entry in entries],
                         ['http://b.invalid:8001', 'http://a.invalid:8002', 'http://c.invalid:8003'])
        self.assertEqual([entry.password for entry in entries], [f'{PASSWORD}{n}' for n in (1, 2, 3)])
        entries, plan = self.parse('Country\tName\tProxy\nDE\tWork\tsocks5://e.invalid:1080')
        self.assertEqual((plan['valid'], plan['authenticated']), (1, 0))

    def test_quoted_passwords_are_preserved_literally(self):
        secrets = ['a;b,c|d', 'quote"inside', ' padded ', 'percent%40literal', 'Ünïcødé пароль']
        rows = ['Хост,Порт,Логин,Пароль']
        for number, secret in enumerate(secrets):
            quoted = '"' + secret.replace('"', '""') + '"'
            rows.append(f'h{number}.invalid,80{number},"{LOGIN}",{quoted}')
        entries, plan = self.parse('\n'.join(rows))
        self.assertEqual(plan['issues'], [])
        self.assertEqual([entry.password for entry in entries], secrets)
        self.assertEqual({entry.username for entry in entries}, {LOGIN})

    def test_spreadsheet_trailing_blank_columns_and_separator_hint(self):
        text = '\n'.join(['sep=;', 'Host;Port;Benutzer;Passwort;;',
                          f'a.invalid;80;{LOGIN};{PASSWORD};;', f'b.invalid;81;{LOGIN};{PASSWORD}'])
        entries, plan = self.parse(text)
        self.assertEqual((plan['valid'], plan['issues']), (2, []))
        # Without a heading, a filled trailing cell is unexplained data.
        entries, plan = self.parse(f'Host;Port;Login;Password;\na.invalid;80;{LOGIN};{PASSWORD};extra')
        self.assertEqual((entries, plan['issues']), ([], [dict(line=2, code='invalid_table')]))
        # The hint line itself is neither a record nor an issue.
        entries, plan = self.parse('SEP=,\nedge.invalid,8080')
        self.assertEqual((plan['valid'], plan['issues']), (1, []))
        parser = MixedRows()
        list(parser.records(['sep=|']))
        self.assertEqual(parser.separator, '|')

    def test_duplicate_ambiguous_and_unknown_headings_are_refused(self):
        cases = {
            'two logins': f'Логин;Пароль;Хост;Порт;Username\n{LOGIN};{PASSWORD};a.invalid;80;{LOGIN}',
            'two passwords': f'Host,Port,Passwort,Kennwort\na.invalid,80,{PASSWORD},{PASSWORD}',
            'two hosts': 'IP;Хост;Порт\n192.0.2.1;a.invalid;80',
            'secret column': f'Host,Port,User,Password,Token\na.invalid,80,{LOGIN},{PASSWORD},{PASSWORD}',
            'unnamed middle': f'Host;;Port;User;Password\na.invalid;{PASSWORD};80;{LOGIN};{PASSWORD}',
            'combined credentials': f'Host;Port;Login:Password\na.invalid;80;{LOGIN}:{PASSWORD}',
            'login only': f'Хост;Порт;Логин\na.invalid;80;{LOGIN}',
            'password only': f'Host;Port;Name;Password\na.invalid;80;{LOGIN};{PASSWORD}',
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                entries, plan = self.parse(text)
                self.assertEqual(entries, [])
                self.assertEqual(plan['issues'][0], dict(line=1, code='invalid_table'))

    def test_unlabeled_rows_after_a_refused_header_never_guess(self):
        text = f'Хост;Порт;Секрет;Пароль\na.invalid;80;{LOGIN};{PASSWORD}'
        entries, plan = self.parse(text)
        self.assertEqual(entries, [])
        self.assertEqual(plan['issues'], [dict(line=1, code='invalid_table'),
                                          dict(line=2, code='ambiguous_columns')])
        self.assertTrue(plan['ambiguous'])

    def test_headings_with_one_meaning_only(self):
        from proxy_workbench.proxies.own import imports as personal_import
        overlap = set(personal_import._ROLES) & {personal_import._fold(name) for name in personal_import._SAFE}
        self.assertEqual(overlap, set())
        for word in ('key', 'token', 'url', 'secret', 'ключ', 'токен', 'clave', 'имя', 'nombre'):
            self.assertIsNone(personal_import._COLUMNS.get(personal_import._fold(word)), word)


if __name__ == '__main__':
    unittest.main()
