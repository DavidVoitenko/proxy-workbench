"""Burp Suite, OWASP ZAP and mitmproxy settings, and the redirect report from their files.

The live test runs a real mitmdump between a client and the Workbench gateway. It is
skipped without the program in PATH or in PROXY_WORKBENCH_TEST_MITMDUMP. Only 127.0.0.1
is contacted.
"""
import asyncio
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import tempfile
import unittest
from unittest import mock

from proxy_workbench.integrations.dev import appsec_tools as appsec
from proxy_workbench.gateway import group_ports
from proxy_workbench.workspace import yaml as workspace_yaml
from proxy_workbench.integrations.dev.appsec_tools import Target, har_summary, render, save
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.support.gateway_support import GatewayCase, shutdown

MITMDUMP = os.environ.get('PROXY_WORKBENCH_TEST_MITMDUMP') or shutil.which('mitmdump')
SECRET = 'p,a=s:s\\w ${HOME} #"x'


def files(tool, *targets, account=('', ''), host='127.0.0.1', port=17890):
    return {name: content.decode() for name, content in render(tool, host, port, *account, targets).items()}


def properties(text):
    """The part of java.util.Properties that matters here: a key, `=`, a value, backslash escapes."""
    pairs = (line.split('=', 1) for line in text.splitlines())
    return {key: re.sub(r'\\(.)', r'\1', value.lstrip(' ')) for key, value in pairs}


class CodeCase(unittest.TestCase):
    def refused(self, code, call, *args, **options):
        with self.assertRaises(UnblockError) as caught:
            call(*args, **options)
        self.assertEqual(caught.exception.code, code)
        return caught.exception


class TargetTests(CodeCase):
    def test_accepted_forms(self):
        for text, expected in {
            'App.Example.test': Target('app.example.test'),
            ' app.example.test. ': Target('app.example.test'),
            'app.example.test:8443': Target('app.example.test', 8443),
            'app.example.test:443': Target('app.example.test', 443, 'https'),
            'https://app.example.test/': Target('app.example.test', 443, 'https'),
            'http://app.example.test:8080': Target('app.example.test', 8080, 'http'),
            '*.example.test': Target('example.test', None, '', True),
            'пример.рф': Target('xn--e1afmkfd.xn--p1ai'),
            '192.0.2.7:81': Target('192.0.2.7', 81),
            '2001:DB8::1': Target('2001:db8::1'),
            'https://[2001:db8::1]:8443': Target('2001:db8::1', 8443, 'https'),
        }.items():
            with self.subTest(text):
                self.assertEqual(Target.of(text), expected)

    def test_refused_forms(self):
        for code, values in {
            'target_too_wide': ('*', '*.test', 'https://*.com', '*.192.0.2.7'),
            'target_path': ('https://app.example.test/login', 'app.example.test/a', 'https://app.example.test/?q=1',
                            'https://app.example.test#x'),
            'invalid_target': ('', 'ftp://app.example.test', 'https://user:key@app.example.test', 'app.example.test:0',
                               'app.example.test:99999', 'a b.test', 'app.*.test', '0.0.0.0', '224.0.0.1',
                               'fe80::1%en0', 'app.example.test\n', 'https://[::1', None, 7),
        }.items():
            for value in values:
                with self.subTest(value):
                    error = self.refused(code, Target.of, value)
                    self.assertNotIn('key', repr(error))

    def test_a_list_needs_one_target_and_keeps_order_without_repeats(self):
        self.refused('no_targets', appsec.parse_targets, [])
        self.refused('no_targets', appsec.parse_targets, None)
        self.refused('too_many_targets', appsec.parse_targets, [f'a{n}.test' for n in range(appsec.MAX_TARGETS + 1)])
        found = appsec.parse_targets(['b.test', 'https://a.test', 'B.test', 'a.test:443'])
        self.assertEqual([target.host for target in found], ['b.test', 'a.test'])

    def test_only_addresses_of_this_computer_are_local(self):
        local = ('localhost:3000', 'app.localhost', '127.0.0.1', '127.8.0.1', '[::1]:80')
        remote = ('app.example.test', 'localhost.example.test', 'notlocalhost', '10.0.0.5', '192.168.1.4')
        self.assertTrue(all(Target.of(value).local for value in local))
        self.assertFalse(any(Target.of(value).local for value in remote))

    def test_the_url_pattern_cannot_be_widened_by_a_foreign_address(self):
        def matches(target, url):
            return bool(re.fullmatch(Target.of(target).url_pattern + '(/.*)?', url))

        wide, exact = '*.example.test', 'https://app.example.test:8443'
        for url in ('https://example.test/', 'http://a.b.example.test:81/x?y', 'https://example.test'):
            self.assertTrue(matches(wide, url), url)
        for url in ('https://evil.test/a.example.test/', 'https://example.test.evil.test/', 'https://badexample.test/',
                    'https://exampleXtest/', 'https://evil.test?example.test/', 'https://example.test@evil.test/'):
            self.assertFalse(matches(wide, url), url)
        self.assertTrue(matches(exact, 'https://app.example.test:8443/a'))
        for url in ('http://app.example.test:8443/', 'https://app.example.test/', 'https://x.app.example.test:8443/',
                    'https://app.example.test:84430/'):
            self.assertFalse(matches(exact, url), url)
        # A browser hides the default port, a CONNECT request does not.
        for url in ('https://app.example.test/', 'https://app.example.test:443/'):
            self.assertTrue(matches('https://app.example.test', url), url)
        self.assertTrue(matches('[2001:db8::1]', 'https://[2001:db8::1]/'))

    def test_the_start_page_without_a_scheme_follows_the_usual_ports(self):
        for text, url in {
            'app.example.test': 'https://app.example.test/', 'app.example.test:80': 'http://app.example.test/',
            'app.example.test:8080': 'http://app.example.test:8080/',
            'app.example.test:8443': 'https://app.example.test:8443/',
            'https://app.example.test:3000': 'https://app.example.test:3000/',
            'localhost': 'http://localhost/', 'localhost:3000': 'http://localhost:3000/',
            'localhost:443': 'https://localhost/', 'https://localhost:3000': 'https://localhost:3000/',
        }.items():
            with self.subTest(text):
                self.assertEqual(Target.of(text).url, url)


class RenderTests(CodeCase):
    def test_burp_sends_every_host_through_the_port_and_drops_foreign_requests(self):
        document = json.loads(files('burp', 'https://app.example.test', '*.example.test')['burp-project.json'])
        connections = document['project_options']['connections']
        self.assertEqual(connections['upstream_proxy'], {'use_user_options': False, 'servers': [
            {'auth_type': 'none', 'destination_host': '*', 'enabled': True, 'proxy_host': '127.0.0.1',
             'proxy_port': 17890}]})
        self.assertEqual(connections['out_of_scope_requests'], {'drop_all_out_of_scope': True, 'scope_option': 'suite'})
        scope = document['target']['scope']
        self.assertIs(scope['advanced_mode'], True)
        self.assertEqual(scope['include'], [
            {'enabled': True, 'protocol': 'https', 'host': '^app[.]example[.]test$', 'port': '^443$'},
            {'enabled': True, 'protocol': 'any', 'host': '^([a-z0-9_-]+[.])*example[.]test$'}])

    def test_burp_uses_the_first_matching_rule_so_local_hosts_come_before_the_star(self):
        text = files('burp', 'app.example.test', 'localhost:3000', '*.app.localhost',
                     account=('workbench', SECRET))['burp-project.json']
        servers = json.loads(text)['project_options']['connections']['upstream_proxy']['servers']
        self.assertEqual([(rule['destination_host'], rule['proxy_host']) for rule in servers],
                         [('localhost', ''), ('app.localhost', ''), ('*.app.localhost', ''), ('*', '127.0.0.1')])
        self.assertEqual([rule.get('password') for rule in servers], [None, None, None, SECRET])
        self.assertEqual((servers[-1]['auth_type'], servers[-1]['username']), ('basic', 'workbench'))

    def test_zap_signs_in_only_with_the_connection_file(self):
        found = files('zap', 'https://app.example.test:8443', '*.example.test', account=('workbench', SECRET))
        self.assertEqual(properties(found['zap.properties']), {
            'network.connection.httpProxy.enabled': 'true', 'network.connection.httpProxy.host': '127.0.0.1',
            'network.connection.httpProxy.port': '17890', 'network.connection.httpProxy.authEnabled': 'true',
            'network.connection.httpProxy.username': 'workbench', 'network.connection.httpProxy.password': SECRET,
            'view.mode': 'protect'})
        plan = workspace_yaml.loads_yaml(found['zap-plan.yaml'])
        # Without the first file the plan must meet a 407, not connect directly.
        self.assertEqual(plan['env']['proxy'], {'hostname': '127.0.0.1', 'port': 17890, 'username': 'workbench',
                                                'password': SECRET})
        self.assertEqual(plan['env']['contexts'], [{
            'name': 'workbench', 'urls': ['https://app.example.test:8443/'],
            'includePaths': ['https://app[.]example[.]test:8443(/.*)?',
                             'https?://([a-z0-9_-]+[.])*example[.]test(:[0-9]+)?(/.*)?'],
            'excludePaths': ['(?!(?:https://app[.]example[.]test:8443|'
                             'https?://([a-z0-9_-]+[.])*example[.]test(:[0-9]+)?)(?:/.*)?$).*']}])
        self.assertEqual([job['type'] for job in plan['jobs']], ['spider', 'passiveScan-wait', 'export'])
        self.assertIs(plan['jobs'][0]['parameters']['postForm'], False)
        self.assertGreater(plan['jobs'][0]['parameters']['maxDuration'], 0)      # 0 means without a limit.
        self.assertIs(plan['jobs'][2]['alwaysRun'], True)

    def test_the_zap_scope_does_not_hold_a_foreign_host_with_a_similar_name(self):
        def in_scope(url, *targets):
            """ContextWrapper.createContext and Context.isInContext of ZAP."""
            context = workspace_yaml.loads_yaml(files('zap', *targets)['zap-plan.yaml'])['env']['contexts'][0]
            include = [address + '.*' for address in context['urls']] + context['includePaths']
            self.assertTrue(all(any(re.fullmatch(rule, page) for rule in include) for page in context['urls']))
            return any(re.fullmatch(rule, url, re.IGNORECASE) for rule in include) \
                and not any(re.fullmatch(rule, url, re.IGNORECASE) for rule in context['excludePaths'])

        targets = ('http://app.example.test', 'https://b.own.test:8443', '*.wide.test', 'http://[2001:db8::1]:81')
        for url in ('http://app.example.test/', 'http://app.example.test:80/a/b', 'http://APP.example.test',
                    'https://b.own.test:8443/x', 'https://a.wide.test/', 'http://wide.test:81/x',
                    'http://[2001:db8::1]:81/x'):
            self.assertTrue(in_scope(url, *targets), url)
        for url in ('http://app-example.test/', 'http://app-example.test/app.example.test/', 'https://b-own.test:8443/',
                    'https://app.example.test/', 'https://awide.test/', 'https://b.own.test:84430/'):
            self.assertFalse(in_scope(url, *targets), url)

    def test_zap_without_an_account_and_with_local_hosts(self):
        found = files('zap', '*.example.test', 'localhost:3000', '[::1]:81')
        values = properties(found['zap.properties'])
        self.assertEqual(values['network.connection.httpProxy.authEnabled'], 'false')
        self.assertNotIn('network.connection.httpProxy.password', values)
        base = 'network.connection.httpProxy.exclusions.exclusion'
        for number, host in enumerate(('localhost', '::1')):
            self.assertEqual(values[f'{base}({number}).enabled'], 'true')
            self.assertTrue(re.fullmatch(values[f'{base}({number}).host'], host))
        self.assertNotIn(f'{base}(2).host', values)
        plan = workspace_yaml.loads_yaml(found['zap-plan.yaml'])
        self.assertEqual(plan['env']['proxy'], {'hostname': '127.0.0.1', 'port': 17890})
        self.assertEqual(plan['env']['contexts'][0]['urls'], ['http://localhost:3000/', 'http://[::1]:81/'])
        # `urls` is mandatory in ZAP, so a lone wildcard still names its own domain.
        only = workspace_yaml.loads_yaml(files('zap', '*.example.test')['zap-plan.yaml'])
        self.assertEqual(only['env']['contexts'][0]['urls'], ['https://example.test/'])

    def test_properties_keep_a_leading_space_and_backslashes(self):
        for password in (' lead', '\\', '\\ x\\\\', '#!=: tail '):
            text = files('zap', 'a.example.test', account=('u', password))['zap.properties']
            self.assertEqual(properties(text)['network.connection.httpProxy.password'], password)

    def test_mitmproxy_decrypts_and_records_only_own_hosts(self):
        config = workspace_yaml.loads_yaml(files('mitmproxy', 'https://app.example.test', '*.own.test',
                                                 account=('workbench', SECRET))['config.yaml'])
        self.assertEqual(config['mode'], ['upstream:http://127.0.0.1:17890'])
        self.assertEqual(config['upstream_auth'], f'workbench:{SECRET}')
        self.assertEqual(config['listen_host'], '127.0.0.1')

        def allowed(address):
            return any(re.search(pattern, address, re.IGNORECASE) for pattern in config['allow_hosts'])

        self.assertTrue(all(map(allowed, ('app.example.test:443', 'own.test:80', 'x.own.test:8443'))))
        self.assertFalse(any(map(allowed, ('app.example.test:8443', 'x.app.example.test:443', 'bank.test:443',
                                           'app.example.test.evil:443', 'notown.test:443'))))
        recorded = re.findall(r'~u "([^"]+)"', config['save_stream_filter'])
        self.assertEqual(len(recorded), 2)
        self.assertTrue(re.search(recorded[0], 'https://app.example.test/login'))
        self.assertFalse(re.search(recorded[0], 'https://bank.test/?next=https://app.example.test/'))

    def test_mitmproxy_cannot_reach_a_local_host_and_brackets_an_ipv6_port(self):
        self.refused('local_target', files, 'mitmproxy', 'app.example.test', 'localhost:3000')
        config = workspace_yaml.loads_yaml(files('mitmproxy', 'app.example.test', host='::1')['config.yaml'])
        self.assertEqual(config['mode'], ['upstream:http://[::1]:17890'])
        self.assertNotIn('upstream_auth', config)

    def test_refused_settings_never_show_the_password(self):
        for code, account in {'incomplete_account': ('workbench', ''), 'invalid_account': ('a:b', 'hush'),
                              }.items():
            self.refused(code, files, 'zap', 'a.example.test', account=account)
        self.refused('incomplete_account', files, 'burp', 'a.example.test', account=('', 'hush'))
        for password in ('hush\n', 'hush\x7f', 'пароль', 'hush' * 100):
            error = self.refused('invalid_account', files, 'burp', 'a.example.test', account=('workbench', password))
            self.assertNotIn('hush', repr(error) + str(error.detail))
        self.refused('invalid_port', files, 'burp', 'a.example.test', port=0)
        self.refused('invalid_server', files, 'burp', 'a.example.test', host='bad host')
        self.refused('unknown_tool', files, 'nmap', 'a.example.test')
        self.refused('no_targets', files, 'mitmproxy')
        self.assertNotIn('hush', repr(appsec._upstream('127.0.0.1', 1, 'workbench', 'hush')))


class SaveTests(CodeCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def test_files_are_private_and_never_replace_a_foreign_configuration_silently(self):
        folder = self.home / 'deep' / 'mitm'
        paths = save(folder, {'config.yaml': b'one'})
        self.assertEqual([path.read_bytes() for path in paths], [b'one'])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(paths[0].stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.refused('output_exists', save, folder, {'new.txt': b'x', 'config.yaml': b'two'})
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ['config.yaml'])
        self.assertEqual(paths[0].read_bytes(), b'one')
        save(folder, {'config.yaml': b'two'}, replace=True)
        self.assertEqual(paths[0].read_bytes(), b'two')

    def test_a_failed_replacement_keeps_the_old_file_and_no_temporary_one(self):
        save(self.home, {'config.yaml': b'one'})
        with mock.patch.object(appsec.os, 'replace', side_effect=PermissionError('hush')):
            error = self.refused('output_failed', save, self.home, {'config.yaml': b'two'}, replace=True)
        self.assertIsNone(error.detail)
        self.assertEqual({path.name: path.read_bytes() for path in self.home.iterdir()}, {'config.yaml': b'one'})
        self.refused('output_failed', save, self.home / 'config.yaml', {'a': b''})

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
    def test_a_folder_that_other_users_can_open_is_refused(self):
        # The tools write the recorded traffic with ordinary permissions, and ZAP its copy of the password.
        shared = self.home / 'shared'
        shared.mkdir()
        for mode in (0o755, 0o750, 0o701):
            shared.chmod(mode)
            self.refused('open_folder', save, shared, {'config.yaml': b'hush'}, replace=True)
            self.assertEqual((list(shared.iterdir()), stat.S_IMODE(shared.stat().st_mode)), ([], mode))
        shared.chmod(0o700)
        save(shared, {'config.yaml': b'one'})

    def test_a_group_is_found_by_id_or_exact_name(self):
        self.refused('groups_unavailable', appsec.group_port, self.home, 'DE')
        manager = group_ports.GroupPorts(self.home)
        self.addCleanup(manager.close)
        for name, port in (('DE', 18181), ('Twin', 18182), ('Twin', 18183)):
            groups = manager.action(dict(action='save', name=name, port=port))['groups']
        self.assertEqual(appsec.group_port(self.home, 'DE'), 18181)
        last = next(group['id'] for group in groups if group['port'] == 18183)
        self.assertEqual(appsec.group_port(self.home, last), 18183)
        self.refused('ambiguous_group', appsec.group_port, self.home, 'Twin')
        self.refused('unknown_group', appsec.group_port, self.home, 'de')


ITEMS = ('<?xml version="1.0"?>\n<!DOCTYPE items [\n<!ELEMENT items (item*)>\n'
         '<!ATTLIST items burpVersion CDATA "">\n<!ELEMENT item (time, url, host, port, protocol, method, path,'
         ' extension, request, status, responselength, mimetype, response, comment)>\n'
         '<!ATTLIST response base64 (true|false) "false">\n%s]>\n'
         '<items burpVersion="2026.1.4" exportTime="Tue Mar 24 09:40:51 IST 2026">\n%s</items>\n')


def item(clock, url, status, location='', *, encoded=True, body='x' * 40):
    moved = f'LOCATION: {location}\r\n' if location else ''
    response = f'HTTP/1.1 {status} X\r\nServer: s\r\n{moved}Set-Cookie: sid=hush\r\n\r\n{body}' if status else ''
    if encoded:
        response = base64.b64encode(response.encode()).decode()
    return (f'  <item>\n    <time>Tue Mar 24 {clock} IST 2026</time>\n    <url><![CDATA[{url}]]></url>\n'
            f'    <host ip="192.0.2.1">app.example.test</host>\n    <method><![CDATA[GET]]></method>\n'
            f'    <request base64="true"><![CDATA[aHVzaA==]]></request>\n    <status>{status or ""}</status>\n'
            f'    <response base64="{str(encoded).lower()}"><![CDATA[{response}]]></response>\n'
            f'    <comment></comment>\n  </item>\n')


def har(*rows, version='1.2'):
    """`(second, url, status, location)`, in the shape that ZAP and mitmproxy write."""
    return json.dumps({'log': {'version': version, 'creator': {'name': 'ZAP', 'version': '2.17.1'}, 'entries': [
        {'startedDateTime': f'2026-12-22T11:33:{second:02}.6Z', 'time': 1,
         'request': {'method': 'GET', 'url': url, 'headers': [{'name': 'Cookie', 'value': 'sid=hush'}]},
         'response': {'status': status, 'headers': [], 'redirectURL': location}}
        for second, url, status, location in rows]}})


class HarTests(CodeCase):
    CHAIN = (('/', 302, '/login'), ('/login', 303, 'https://app.example.test/home'), ('/home', 200, ''))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def file(self, text):
        path = self.home / f'trace-{len(list(self.home.iterdir()))}'
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        return path

    def signatures(self, report):
        return [chain['signature'] for chain in report['runs'][0]['chains']]

    def items(self, *clocks, **options):
        rows = [item(clock, 'https://app.example.test' + path, status, location, **options)
                for clock, (path, status, location) in zip(clocks, self.CHAIN)]
        return rows

    def test_a_har_gives_the_ordinary_redirect_report(self):
        path = self.file(har((1, 'https://app.example.test/', 302, '/home'),
                             (3, 'https://app.example.test/home', 200, ''), (2, 'https://cdn.test/x.js', 200, '')))
        report = har_summary(path, ['https://app.example.test'])
        self.assertEqual(self.signatures(report), ['302>200'])
        self.assertEqual(report['runs'][0]['summary']['out_of_scope'], 1)
        for word in ('hush', 'example', 'cdn', '/home'):
            self.assertNotIn(word, json.dumps(report))
        self.assertEqual(har_summary(path)['runs'][0]['summary']['out_of_scope'], 0)

    def test_burp_items_follow_the_requests_however_the_table_was_sorted(self):
        seconds, same = ('09:40:34', '09:40:35', '09:40:36'), ('09:40:34',) * 3
        for encoded in (True, False):
            for clocks in (seconds, same):
                rows = self.items(*clocks, encoded=encoded)
                for order in (rows, rows[::-1]):
                    with self.subTest(encoded=encoded, clocks=clocks, first=order[0] == rows[0]):
                        report = har_summary(self.file(ITEMS % ('', ''.join(order))), ['app.example.test'])
                        self.assertEqual(self.signatures(report), ['302>303>200'])
        shuffled = [self.items(*seconds)[index] for index in (1, 2, 0)]
        self.assertEqual(self.signatures(har_summary(self.file(ITEMS % ('', ''.join(shuffled))))), ['302>303>200'])

    def test_a_burp_item_without_a_response_is_a_broken_chain_and_a_long_body_is_not_kept(self):
        first = item('09:40:34', 'https://app.example.test/', 302, '/late', body='z' * 600_000)
        text = ITEMS % ('', first + item('09:40:35', 'https://app.example.test/late', 0))
        report = har_summary(self.file('\ufeff' + text), ['app.example.test'])
        self.assertEqual(self.signatures(report), ['302>no_response'])
        self.assertNotIn('hush', json.dumps(report))
        lines = item('09:40:34', 'https://app.example.test/', 302, '/late', encoded=False, body='z\n' * 300_000)
        reader = appsec._BurpItems()
        reader.parser.Parse(ITEMS % ('', lines), True)
        self.assertEqual(sum(map(len, reader.item['response'])), reader.HEAD)
        self.assertEqual(reader.entries[0]['response'],
                         {'status': 302, 'headers': [{'name': 'Location', 'value': '/late'}]})

    def test_a_burp_file_of_many_empty_items_does_not_fill_the_memory(self):
        reader = appsec._BurpItems()
        with mock.patch.object(appsec.redirect_report, 'MAX_ENTRIES', 3):
            reader.parser.Parse('<items>' + '<item/>' * 3)
            error = self.refused('invalid_har', reader.parser.Parse, '<item/>')
            self.assertEqual((len(reader.entries), error.detail), (3, 'more than 3 items'))
            self.refused('invalid_har', har_summary, self.file(ITEMS % ('', '<item/>' * 4)))
        self.refused('invalid_har', har_summary, self.file(ITEMS % ('', '<item>' + '<a>' * 9 + '</a>' * 9 + '</item>')))

    def test_refused_files(self):
        entity = '<!ENTITY a "hush">\n'
        for text in (ITEMS % (entity, ''), '<html/>', '<items><item>', '{}', '[1]', '', 'hush', '{"log": "hush"}',
                     har(version='2.0'), ITEMS % ('', '<item><url>http://a.test/</url><status>1</status>'
                                                  '<response base64="true">абвг</response></item>')):
            with self.subTest(text[:40]):
                error = self.refused('invalid_har', har_summary, self.file(text))
                self.assertNotIn('hush', str(error.detail))
        self.refused('har_unreadable', har_summary, self.home / 'missing')
        self.refused('har_unreadable', har_summary, self.home)
        with mock.patch.object(appsec.redirect_report, 'DEFAULT_MAX_BYTES', 300):
            self.refused('har_too_large', har_summary, self.file(ITEMS % ('', '')))
            self.refused('har_too_large', har_summary, self.file(har((1, 'https://a.test/' + 'a' * 300, 200, ''))))


class CommandTests(CodeCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def run_main(self, *argv, stdin=''):
        out, err = io.StringIO(), io.StringIO()
        stdin = io.TextIOWrapper(io.BytesIO(stdin if isinstance(stdin, bytes) else stdin.encode()))
        with mock.patch('sys.stdin', stdin), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            try:
                code = appsec.main([str(value) for value in argv])
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def test_the_password_comes_from_standard_input_and_is_never_printed(self):
        folder = self.home / 'mitm'
        argv = ('--tool', 'mitmproxy', '--port', 17890, '--target', 'https://app.example.test', '--output', folder)
        code, out, err = self.run_main(*argv, '--password-stdin', stdin=SECRET + '\r\n')
        self.assertEqual((code, err), (0, ''))
        self.assertNotIn(SECRET, out)
        self.assertIn(f'confdir={folder}', out)
        config = workspace_yaml.loads_yaml((folder / 'config.yaml').read_text())
        self.assertEqual(config['upstream_auth'], f'workbench:{SECRET}')
        code, out, err = self.run_main(*argv)
        self.assertEqual((code, out), (2, ''))
        self.assertIn('--replace', err)
        self.assertEqual(self.run_main(*argv, '--replace')[0], 0)
        self.assertNotIn('upstream_auth', (folder / 'config.yaml').read_text())
        self.assertEqual(self.run_main(*argv, '--replace', '--password-stdin', stdin='')[0], 2)

    def test_a_password_that_cannot_be_read_is_an_error_without_a_traceback(self):
        folder = self.home / 'zap'
        argv = ('--tool', 'zap', '--port', 17890, '--target', 'app.example.test', '--output', folder)
        for stdin in (b'hush\xff\n', 'hush'.encode('utf-16'), b'hush' * 1_000):
            code, out, err = self.run_main(*argv, '--password-stdin', stdin=stdin)
            self.assertEqual((code, out), (2, ''))
            self.assertNotIn('hush', err)
        terminal = mock.Mock(isatty=mock.Mock(return_value=True))
        with mock.patch('sys.stdin', terminal), mock.patch.object(appsec.getpass, 'getpass', side_effect=EOFError):
            self.refused('invalid_account', appsec._password)
        with mock.patch('sys.stdin', None):
            self.refused('invalid_account', appsec._password)
        # A login without its password would silently give a setup that the port rejects.
        code, _, err = self.run_main(*argv, '--username', 'own')
        self.assertEqual((code, '--password-stdin' in err), (2, True))
        self.assertFalse(folder.exists())
        # Notepad starts a UTF-8 file with a mark, which is not a part of the password.
        self.assertEqual(self.run_main(*argv, '--password-stdin', '--username', 'own',
                                       stdin=b'\xef\xbb\xbfhush\r\nnext')[0], 0)
        values = properties((folder / 'zap.properties').read_text())
        self.assertEqual([values[f'network.connection.httpProxy.{name}'] for name in ('username', 'password')],
                         ['own', 'hush'])

    def test_a_group_name_becomes_its_port(self):
        manager = group_ports.GroupPorts(self.home)
        self.addCleanup(manager.close)
        manager.action(dict(action='save', name='Own DE', port=18181))
        argv = ('--tool', 'burp', '--data', self.home, '--target', 'app.example.test', '--output', self.home / 'burp')
        self.assertEqual(self.run_main(*argv, '--group', 'Own FR')[0], 2)
        self.assertEqual(self.run_main(*argv, '--group', 'Own DE')[0], 0)
        document = json.loads((self.home / 'burp' / 'burp-project.json').read_text())
        connections = document['project_options']['connections']
        self.assertEqual(connections['upstream_proxy']['servers'][0]['proxy_port'], 18181)

    def test_incomplete_or_mixed_arguments_write_nothing(self):
        out = self.home / 'out'
        base = ('--tool', 'zap', '--output', out)
        for argv in ((), base, (*base, '--port', 1), (*base, '--group', 'DE', '--target', 'a.example.test'),
                     (*base, '--port', 1, '--data', self.home, '--target', 'a.example.test'),
                     (*base, '--group', 'DE', '--data', self.home, '--password-stdin', '--target', 'a.example.test'),
                     (*base, '--port', 1, '--group', 'DE', '--data', self.home), (*base, '--har', 'x')):
            with self.subTest(argv):
                self.assertEqual(self.run_main(*argv)[0], 2)
        self.assertFalse(out.exists())

    def test_the_report_and_its_exit_codes(self):
        path = self.home / 'a.har'
        path.write_text(har((1, 'https://app.example.test/', 302, '/home'),
                            (2, 'https://app.example.test/home', 200, '')))
        code, out, _ = self.run_main('--har', path, '--target', 'app.example.test')
        self.assertEqual((code, json.loads(out)['kind']), (0, 'redirect_report'))
        path.write_text(har((1, 'https://app.example.test/', 302, '/home')))
        self.assertEqual(self.run_main('--har', path)[0], 1)
        path.write_text('hush')
        code, out, err = self.run_main('--har', path)
        self.assertEqual((code, out), (2, ''))
        self.assertNotIn('hush', err)

    def test_every_code_has_a_message_in_both_languages(self):
        source = Path(appsec.__file__).read_text(encoding='utf-8')
        codes = set(re.findall(r"UnblockError\('(\w+)'", source)) | set(re.findall(r"UnblockError\('(\w+)' if", source))
        codes |= {'unknown_group', 'invalid_server', 'invalid_port'}
        self.assertEqual(codes, set(appsec.MESSAGES))
        self.assertTrue(all(ru and en and ru != en for ru, en in appsec.MESSAGES.values()))


@unittest.skipUnless(MITMDUMP and os.name == 'posix', 'needs mitmdump')
class LiveMitmproxyTests(GatewayCase):
    """client -> mitmdump -> the Workbench gateway with a password -> an exit that plays both sites."""

    async def exit(self):
        self.seen = []

        async def handler(reader, writer):
            with contextlib.suppress(OSError, asyncio.IncompleteReadError):
                last = False
                while not last:
                    head = await reader.readuntil(b'\r\n\r\n')
                    self.seen.append(head.split(b'\r\n')[0].decode())
                    if head.startswith(b'CONNECT '):
                        writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                        continue
                    # The gateway sends one plain request per connection. A tunnel stays open.
                    last = b'\r\nconnection: close\r\n' in head.lower()
                    path = re.sub(rb'^http://[^/]+', b'', head.split(b' ')[1])
                    writer.write(b'HTTP/1.1 %s\r\nContent-Length: 0\r\n%s\r\n' % (
                        b'302 Found\r\nLocation: /home' if path == b'/' else b'200 OK',
                        b'Connection: close\r\n' if last else b''))
                    await writer.drain()
            await shutdown(writer)

        return await self.listen(handler)

    async def ask(self, port, host, *, tunnel):
        """`/` and its redirect. Inside the tunnel they are what a decrypted connection would hold."""
        for paths in ((('/', '/home'),) if tunnel else (('/',), ('/home',))):
            reader, writer = await asyncio.open_connection('127.0.0.1', port)
            try:
                if tunnel:
                    writer.write(f'CONNECT {host}:8443 HTTP/1.1\r\nHost: {host}:8443\r\n\r\n'.encode())
                    self.assertIn(b' 200 ', await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 8))
                for path in paths:
                    prefix, name = ('', f'{host}:8443') if tunnel else (f'http://{host}', host)
                    writer.write(f'GET {prefix}{path} HTTP/1.1\r\nHost: {name}\r\n\r\n'.encode())
                    head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 8)
                    self.assertIn(b' 302 ' if path == '/' else b' 200 ', head.split(b'\r\n')[0])
            finally:
                await shutdown(writer)

    async def test_own_traffic_is_recorded_and_foreign_traffic_only_passes_through_the_port(self):
        self.publish([f'http://127.0.0.1:{await self.exit()}'])
        _, address = await self.start(token=SECRET)
        folder = self.home / 'mitm'
        save(folder, render('mitmproxy', '127.0.0.1', int(address.rpartition(':')[2]), 'workbench', SECRET,
                            ['http://app.example.test', 'app.example.test:8443']))
        command = appsec.launch('mitmproxy', folder)
        process = await asyncio.create_subprocess_exec(
            MITMDUMP, *command[1:], '--set', 'listen_port=0', stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            env=dict(os.environ, PYTHONUNBUFFERED='1'))
        try:
            line = await asyncio.wait_for(process.stdout.readline(), 30)
            found = re.search(rb'listening at 127\.0\.0\.1:(\d+)', line)
            self.assertTrue(found, line)
            port = int(found[1])
            for host in ('app.example.test', 'foreign.test'):
                for tunnel in (False, True):
                    await self.ask(port, host, tunnel=tunnel)
            process.send_signal(signal.SIGINT)
            await asyncio.wait_for(process.communicate(), 10)
        finally:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
        # Every request left through the Workbench port, including the hosts that are not recorded.
        for line in ('GET http://app.example.test/ ', 'CONNECT app.example.test:8443 ', 'GET http://foreign.test/ ',
                     'CONNECT foreign.test:8443 '):
            self.assertTrue(any(seen.startswith(line) for seen in self.seen), (line, self.seen))
        recorded = json.loads((folder / 'mitmproxy.har').read_text())['log']['entries']
        self.assertEqual([entry['request']['url'] for entry in recorded],
                         ['http://app.example.test/', 'http://app.example.test/home',
                          'http://app.example.test:8443/', 'http://app.example.test:8443/home'])
        report = har_summary(folder / 'mitmproxy.har', ['app.example.test'])
        self.assertEqual([chain['signature'] for chain in report['runs'][0]['chains']], ['302>200', '302>200'])


if __name__ == '__main__':
    unittest.main()
