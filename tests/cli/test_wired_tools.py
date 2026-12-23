"""The antidetect, IPv6 prefix and app-testing tools are reachable from the page and the command line."""
import contextlib
import io
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench import __main__ as entry
from proxy_workbench.web import antidetect_panel, assets as gui_assets
from proxy_workbench.proxies.export import antidetect_push
from proxy_workbench.cli import completion
from proxy_workbench.network import ipv6_prefix
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.support import web_support as ws
from tests.support.gateway_support import export_row, write_export
from tests.proxies.export.test_antidetect import Browser
from tests.gateway.test_group_ports import free_port

LIST = 'http://192.0.2.1:80\nsocks5h://me:private-word@192.0.2.2:1080\nhttp://me:bad:word@192.0.2.3:80\n'


def command(*argv, stdin=''):
    """Exit code, output and errors of `proxy-workbench ...`."""
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
            mock.patch('sys.stdin', io.StringIO(stdin)):
        try:
            code = entry.main(list(argv))
        except SystemExit as stop:
            code = stop.code
    return code, output.getvalue(), errors.getvalue()


class Case(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch('proxy_workbench.base.i18n.LANG', 'en'))

    def open(self):
        self.fixture = ws.ServerFixture(self.home)
        self.addCleanup(self.fixture.close)
        self.fixture.app.personal._factory = lambda: None
        return self.fixture

    def post(self, path, status=200, **body):
        reply = self.fixture.client.post(path, json=body)
        self.assertEqual(reply.status_code, status, reply.text)
        return reply.json()

    def browser(self, vendor='adspower', **options):
        found = Browser(vendor, **options)
        self.addCleanup(found.close)
        self.enterContext(mock.patch.object(antidetect_push, '_sleep', mock.AsyncMock()))
        return found


class Antidetect(Case):
    PATH = '/api/antidetect'

    def ask(self, status=200, **body):
        return self.post(self.PATH, status, **body)

    def own(self):
        ticket = self.fixture.client.post('/api/personal/preview', json=dict(text=LIST)).json()['ticket']
        rows = self.fixture.client.post('/api/personal/import', json=dict(ticket=ticket, storage='session')).json()
        return {item['proxy']: item['id'] for item in rows['items']}

    def test_results_become_a_file_and_skipped_rows_say_why(self):
        write_export(self.home, [], rows=[export_row('socks5h://192.0.2.1:1080', 'DE'), export_row('http://192.0.2.2:80'),
                                          export_row('socks4://192.0.2.3:1080')])
        self.open()
        options = self.ask(action='options')
        self.assertIn('multilogin', [item['id'] for item in options['formats']])
        self.assertIn('adspower', [item['id'] for item in options['services']])
        shown = self.ask(action='preview', source='results', browser='adspower')
        self.assertEqual({row['address']: row['reason'] for row in shown['rows']},
                         {'192.0.2.1:1080': None, '192.0.2.2:80': None, '192.0.2.3:1080': 'unsupported_scheme'})
        self.assertNotIn('files', shown)
        saved = self.ask(action='file', source='results', browser='adspower', prefix='Shop')
        self.assertEqual(sorted(saved['files'][0].split()), ['1}', '2}', 'http://192.0.2.2:80{Shop', 'socks5://192.0.2.1:1080{Shop'])
        chosen = self.ask(action='file', source='results', browser='adspower', chosen=['http://192.0.2.2:80'])
        self.assertEqual(chosen['files'], ['http://192.0.2.2:80\n'])

    def test_own_logins_reach_the_file_only_after_a_confirmation(self):
        self.open()
        ids = self.own()
        self.assertEqual(self.ask(409, action='file', source='personal', browser='adspower')['code'], 'confirm_required')
        shown = self.ask(action='preview', source='personal', browser='adspower')
        self.assertEqual({row['address']: row['reason'] for row in shown['rows']},
                         {'192.0.2.1:80': None, '192.0.2.2:1080': None, '192.0.2.3:80': 'reserved_character'})
        self.assertNotIn('private-word', json.dumps(shown))
        saved = self.ask(action='file', source='personal', browser='adspower', confirm=True,
                         chosen=[ids['socks5h://192.0.2.2:1080']])
        self.assertEqual(saved['files'], ['socks5://me:private-word@192.0.2.2:1080\n'])
        plain = self.ask(action='file', source='personal', browser='adspower', logins=False)
        self.assertNotIn('private-word', json.dumps(plain))
        self.assertEqual(self.ask(409, action='preview', source='personal', browser='adspower', chosen=['gone'])['code'],
                         'own_changed')

    def test_running_group_ports_are_offered(self):
        write_export(self.home, ['http://192.0.2.1:80'])
        self.open()
        self.assertEqual(self.ask(409, action='preview', source='groups', browser='adspower')['code'], 'no_groups')
        port = free_port()
        group = self.post('/api/group-ports', action='save', name='Team', port=port)['groups'][0]
        self.post('/api/group-ports', action='start', id=group['id'])
        saved = self.ask(action='file', source='groups', browser='adspower', type='http')
        self.assertEqual(saved['files'], [f'http://127.0.0.1:{port}{{Team}}\n'])

    def test_api_needs_the_confirmation_of_the_same_check(self):
        browser = self.browser()
        self.open()
        self.own()
        body = dict(source='personal', browser='adspower', key='k1', address=f'127.0.0.1:{browser.port}')
        shown = self.ask(action='check', **body)
        self.assertEqual((shown['create'], browser.writes), (3, []))
        self.assertNotIn('private-word', json.dumps(shown))
        self.ask(action='send', confirm=shown['confirm'], **dict(body, prefix='Other'))
        self.assertEqual(self.finished()['code'], 'confirm_changed')
        self.assertEqual(browser.writes, [])
        self.ask(action='send', confirm=shown['confirm'], **body)
        done = self.finished()
        self.assertEqual((done['state'], done['counts']), ('done', dict(created=3)))
        self.assertEqual({item['password'] for item in browser.proxies.values()}, {'', 'private-word', 'bad:word'})
        again = self.ask(action='check', **body)
        self.assertEqual((again['create'], {row['reason'] for row in again['rows']}), (0, {'exists'}))

    def finished(self):
        deadline = time.monotonic() + 10
        while (state := self.ask(action='state'))['state'] == 'running' and time.monotonic() < deadline:
            time.sleep(.02)
        return state

    def test_a_second_transfer_waits_and_the_first_can_be_stopped(self):
        browser, held = self.browser(), threading.Event()
        self.addCleanup(held.set)
        browser.before = lambda request: held.wait(10) and None if request[1].endswith('/create') else None
        self.open()
        self.own()
        body = dict(source='personal', browser='adspower', address=str(browser.port and f'127.0.0.1:{browser.port}'))
        confirm = self.ask(action='check', **body)['confirm']
        self.assertEqual(self.ask(action='state')['state'], 'idle')
        self.ask(action='send', confirm=confirm, **body)
        self.assertEqual(self.ask(409, action='send', confirm=confirm, **body)['code'], 'already_running')
        deadline = time.monotonic() + 5
        while not browser.writes and time.monotonic() < deadline:
            time.sleep(.02)
        self.ask(action='cancel')
        done = self.finished()
        self.assertEqual((done['state'], done['counts']), ('cancelled', dict(unknown=3)))

    def test_requests_are_strict_and_stay_with_the_owner(self):
        self.open()
        for body in (dict(action='x'), dict(action='options', more=1), dict(action='preview', source='all', browser='octo'),
                     dict(action='preview', source='results', browser='octo', limit=0),
                     dict(action='preview', source='results', browser='octo', chosen='http://192.0.2.1:80'),
                     dict(action='check', source='results', browser='octo', key=5)):
            self.assertEqual(self.ask(400, **body)['code'], 'invalid_request', body)
        self.assertEqual(self.ask(409, action='preview', source='results', browser='octo')['code'], 'no_rows')
        self.assertEqual(self.fixture.client.post(self.PATH, json=dict(action='options'),
                                                  headers={'X-Workbench-Token': ''}).status_code, 403)

    def test_command_saves_a_file_and_leaves_logins_out_unless_asked(self):
        source, target = self.home / 'in.txt', self.home / 'out.txt'
        source.write_text(LIST)
        code, output, errors = command('antidetect', 'file', '--browser', 'adspower', '--input', str(source),
                                       '--output', str(target))
        self.assertEqual(code, 0, errors)
        self.assertNotIn('private-word', target.read_text())
        self.assertIn('--with-passwords', output)
        code, _, errors = command('antidetect', 'file', '--browser', 'adspower', '--input', '-', '--with-passwords',
                                  '--output', str(target), stdin=LIST)
        self.assertEqual((code, target.read_text()),
                         (0, 'http://192.0.2.1:80\nsocks5://me:private-word@192.0.2.2:1080\n'))
        self.assertIn('Row 3 skipped: the login or password has a character', errors)
        write_export(self.home, ['http://192.0.2.9:80'])
        code, _, errors = command('antidetect', 'file', '--browser', 'multilogin', '--results', '--data', str(self.home),
                                  '--output', str(target))
        self.assertEqual((code, target.read_text()), (0, '192.0.2.9:80\n'), errors)

    def test_command_sends_only_with_the_code_of_the_preview(self):
        browser = self.browser()
        source = self.home / 'in.txt'
        source.write_text(LIST)
        base = ['antidetect', 'send', '--browser', 'adspower', '--input', str(source), '--address',
                f'127.0.0.1:{browser.port}', '--key-stdin']
        code, output, errors = command(*base, stdin='k1\n')
        self.assertEqual((code, browser.writes), (0, []), errors)
        self.assertIn('Records to create: 3', output)
        confirm = re.search(r'--confirm (\S+)', output)[1]
        self.assertEqual(command(*base, '--confirm', '0' * 16 + '.' + '0' * 64, stdin='k1\n')[0], 2)
        self.assertEqual(browser.writes, [])
        code, output, _ = command(*base, '--confirm', confirm, stdin='k1\n')
        self.assertEqual((code, len(browser.proxies)), (0, 3), output)
        self.assertEqual(browser.requests[0]['headers']['Authorization'], 'Bearer k1')

    def test_command_says_that_a_row_without_an_answer_may_exist(self):
        browser = self.browser()
        source = self.home / 'in.txt'
        source.write_text(LIST)
        base = ['antidetect', 'send', '--browser', 'adspower', '--input', str(source), '--address', str(browser.port)]
        confirm = re.search(r'--confirm (\S+)', command(*base)[1])[1]
        browser.after = lambda request, answer: 'drop' if browser.writes else None      # The work is done, the answer is lost.
        code, _, errors = command(*base, '--confirm', confirm)
        self.assertEqual((code, len(browser.proxies)), (1, 3))
        self.assertIn('Row 1: the connection to the browser was lost, look in the browser whether it was done', errors)


class Prefix(Case):
    PATH = '/api/ipv6-prefix'
    FORM = dict(prefix='2001:db8:1:2::5/64'.replace('2001:db8', '2a01:4f8'), interface='eth0')

    def test_page_shows_the_plan_and_gives_files_and_the_entry(self):
        self.open()
        plan = self.post(self.PATH, action='plan', **self.FORM)
        self.assertEqual((plan['listen'], plan['on_link']), (['127.0.0.1'], True))
        files = self.post(self.PATH, action='files', plan=plan['plan'])['files']
        self.assertEqual(files.keys(), {'install.sh', 'rollback.sh'})
        line = self.post(self.PATH, action='entry', plan=plan['plan'], session='shop')['entry']
        password = re.search(r'pwb-session-shop:(\S+)@127\.0\.0\.1:1080', line)[1]
        self.assertIn('pwb:' + password, files['install.sh'])
        self.assertNotIn(password, json.dumps(plan))
        opened = self.post(self.PATH, action='plan', reach='open', **self.FORM)
        self.assertEqual(opened['listen'], ['0.0.0.0', '::'])
        self.assertIn('cleartext_password', opened['warnings'])
        self.assertEqual(self.post(self.PATH, 409, action='files', plan='gone')['code'], 'plan_changed')
        self.assertEqual(self.post(self.PATH, 409, action='plan', prefix='10.0.0.0/8', interface='eth0')['code'],
                         'invalid_prefix')
        self.assertEqual(self.post(self.PATH, 400, action='plan', password='x', **self.FORM)['code'], 'invalid_request')

    def test_command_plans_saves_and_prints_the_same_entry(self):
        options = ['--prefix', self.FORM['prefix'], '--interface', 'eth0']
        code, output, _ = command('ipv6-prefix', 'plan', *options)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)['interface'], 'eth0')
        self.assertFalse(list(self.home.iterdir()))
        folder = self.home / 'server'
        code, output, _ = command('ipv6-prefix', 'files', *options, '--output', str(folder), '--mode', 'session')
        self.assertEqual((code, sorted(path.name for path in folder.iterdir())),
                         (0, ['install.sh', 'plan.json', 'rollback.sh']))
        code, line, _ = command('ipv6-prefix', 'entry', '--folder', str(folder), '--port', '1090', '--session', 'a')
        password = re.fullmatch(r'socks5h://pwb-session-a:(\S+)@127\.0\.0\.1:1090\n', line)[1]
        self.assertIn('pwb:' + password, (folder / 'install.sh').read_text())
        self.assertNotIn(password, output)
        code, _, errors = command('ipv6-prefix', 'plan', '--prefix', '10.0.0.0/8', '--interface', 'eth0')
        self.assertEqual((code, 'prefix is not valid' in errors), (2, True))
        self.assertEqual(command('ipv6-prefix', 'entry', '--folder', str(self.home))[0], 2)

    def test_every_error_and_warning_of_the_plan_has_a_text(self):
        from proxy_workbench.cli import ipv6_prefix as ipv6_prefix_cli
        source = Path(ipv6_prefix.__file__).read_text()
        for code in re.findall(r"'(open_firewall_port|cleartext_password|own_link_prefix_only|server_ipv4_visible)'", source):
            self.assertIn(code, ipv6_prefix_cli.WARNINGS)


class Testing(Case):
    def test_command_saves_the_settings_of_the_tool(self):
        folder = self.home / 'burp'
        code, output, errors = command('appsec-tools', '--tool', 'burp', '--port', '8901', '--target', 'app.example.test',
                                       '--output', str(folder))
        self.assertEqual(code, 0, errors)
        self.assertIn('8901', (folder / 'burp-project.json').read_text())
        self.assertIn('--config-file=', output)


class Wiring(unittest.TestCase):
    """Fails when a button, a script or a command is taken out."""

    def test_page_has_every_section_button_and_script(self):
        page = ws.INDEX_HTML.read_text(encoding='utf-8')
        for name in ('exit-rotation', 'ipv6-prefix', 'appsec-tools'):
            self.assertEqual(page.count(f'id="{name}"'), 1)
        for name in ('exit-rotation', 'antidetect', 'ipv6-prefix', 'appsec-tools'):
            self.assertIn(f'<script src="/{name}.js" defer>', page)
            self.assertTrue(gui_assets.UI_ASSETS[f'/{name}.js'][0].is_file())
        for name in ('results-antidetect', 'action-antidetect-selected'):
            self.assertIn(f'id="{name}"', page)
        folder = ws.INDEX_HTML.parent
        self.assertIn("PWBAntidetect.open({source:'personal'", (folder / 'personal.js').read_text(encoding='utf-8'))
        self.assertIn("PWBAntidetect.open({source:'groups'", (folder / 'group-ports.js').read_text(encoding='utf-8'))

    def test_completion_knows_the_commands(self):
        _, table = completion._grammar({})
        for name in ('antidetect', 'ipv6-prefix', 'appsec-tools'):
            self.assertIn(name, table['root'])
        self.assertIn('--auto-change', table['flags'])
        self.assertEqual(table['after/ipv6-prefix'], ['entry', 'files', 'plan'])

    def test_every_reason_of_a_file_has_a_text(self):
        from proxy_workbench.proxies.export import antidetect
        from proxy_workbench.cli import antidetect as antidetect_cli
        source = Path(antidetect.__file__).read_text()
        body = source[source.index('def _refusal'):source.index('def export(')]
        script = (ws.INDEX_HTML.parent / 'antidetect.js').read_text(encoding='utf-8')
        for code in [*re.findall(r"return '(\w+)'", body), 'duplicate', 'exists', 'password_hidden']:
            self.assertIn(code, antidetect_cli.REASONS)
            self.assertIn(code, script)

    def test_every_fault_of_sending_has_a_text(self):
        from proxy_workbench.cli import antidetect as antidetect_cli
        source = Path(antidetect_push.__file__).read_text()
        codes = set(re.findall(r"(?:_Fault|UnblockError)\('(\w+)'", source)) | antidetect_push._STOP | {
            'row_skipped', 'proxy_missing', 'profile_has_proxy', 'profile_unavailable', 'api_missing', 'invalid_port'}
        self.assertEqual(codes - {'unknown_service'} - (antidetect_cli.REASONS | antidetect_cli.ERRORS).keys(), set())

    def test_published_refuses_a_broken_address(self):
        with self.assertRaises(UnblockError):
            antidetect_panel.endpoint_row('not a proxy')


if __name__ == '__main__':
    unittest.main()
