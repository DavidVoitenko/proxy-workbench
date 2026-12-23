"""The quiet sign of the project: one wording, one address, one switch, and nothing about the person."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.providers import audit_compare
from proxy_workbench.base import branding, i18n, project_sign
from proxy_workbench.reports import check_explanation
from proxy_workbench.cli import parser as cli_parser
from proxy_workbench.network.corporate import pac as corporate_pac
from proxy_workbench.desktop import host as desktop, tray_texts
from proxy_workbench.proxies.export import service as exportsvc, formats
from proxy_workbench.vpn.devices import phone_control_page
from proxy_workbench.integrations.telegram import profile as telegram_profile, receive as telegram_receive
from proxy_workbench.vpn.sharing import invite_page as vpn_invite_page, reach_page as vpn_reach_page
from proxy_workbench.unblock.terminal import cli as unblock_cli
from proxy_workbench.unblock.nodes import formats as unblock_formats
from proxy_workbench.unblock.sharing import handoff_page, share, share_home, share_page
from proxy_workbench.unblock.nodes.model import Node
from tests.unblock.servers import test_unblock_ui

ROOT = Path(__file__).resolve().parents[2]
UUID = '11111111-2222-4333-8444-555555555555'
CLOCK = project_sign._clock
ROWS = [dict(proxy='http://203.0.113.7:8080'), dict(proxy='socks5://198.51.100.9:1080')]


def text(path):
    return (ROOT / path).read_text(encoding='utf-8')


class Terminal(io.StringIO):
    def __init__(self, person=True):
        super().__init__()
        self.person = person

    def isatty(self):
        return self.person


class Sign(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        before = project_sign._folder
        self.addCleanup(lambda: setattr(project_sign, '_folder', before))
        project_sign.use(self.data)
        clean = {key: value for key, value in os.environ.items() if key not in (project_sign.ENV, 'TZ', 'CI', 'TERM')}
        self.enterContext(patch.dict(os.environ, clean, clear=True))
        self.clock = self.enterContext(patch.object(project_sign, '_clock', return_value='Europe/Paris'))

    def save(self, shown):
        return project_sign.handler(SimpleNamespace(data=self.data), dict(action='save', shown=shown))


class Switch(Sign):
    def test_a_restricted_country_shows_nothing_until_the_person_chooses(self):
        self.assertTrue(project_sign.shown())
        for zone in ('Asia/Tehran', 'Asia/Shanghai', 'Africa/Cairo', 'America/Caracas', 'China Standard Time',
                     'Turkey Standard Time', 'Russia Time Zone 3'):
            self.clock.return_value = zone
            self.assertFalse(project_sign.shown(), zone)
            self.assertEqual((project_sign.comment(), project_sign.footer(), project_sign.card(), project_sign.field(),
                              project_sign.unit()), ('', '', None, {}, ''))
        self.assertTrue(self.save(True)['shown'])
        self.assertTrue(project_sign.shown())

    def test_a_clock_without_a_place_shows_nothing_either(self):
        for zone in ('', 'UTC', 'Etc/UTC', 'Etc/GMT-3', 'GMT0', 'UTC-02', 'MSK-3', '<+0330>-3:30', '/etc/localtime'):
            self.clock.return_value = zone
            self.assertFalse(project_sign.shown(), zone)
            self.assertTrue(project_sign.invited(), zone)       # Only the person at the terminal sees that one.
        for zone in ('Europe/Kyiv', 'America/Argentina/Buenos_Aires', 'Japan', 'GMT Standard Time', 'W. Europe Standard Time'):
            self.clock.return_value = zone
            self.assertTrue(project_sign.shown(), zone)
        self.clock.return_value = 'UTC'
        with patch.dict(os.environ, {project_sign.ENV: 'on'}):
            self.assertTrue(project_sign.shown())

    def test_commands_with_a_folder_of_their_own_follow_the_choice_in_it(self):
        from proxy_workbench.gateway import dashboard_widgets
        from proxy_workbench.reports import pool_report
        project_sign.use(None)
        (self.data / 'project-sign.json').write_text(json.dumps(dict(mode='off')))
        commands = ((pool_report.main, ['--output', str(self.data / 'x' / 'pool.html')]), (dashboard_widgets.main, []),
                    (telegram_profile.main, []))
        for main, extra in commands:
            project_sign.use(self.data / 'other')
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                main(['--data', str(self.data), *extra])
            self.assertFalse(project_sign.shown(), main.__module__)

    def test_the_choice_is_kept_and_the_environment_wins(self):
        self.assertEqual(self.save(False), dict(ok=True, shown=False, fixed=False, url=branding.PROJECT_URL))
        self.assertEqual(json.loads((self.data / 'project-sign.json').read_text()), dict(mode='off'))
        self.assertFalse(project_sign.shown())
        with patch.dict(os.environ, {project_sign.ENV: 'on'}):
            self.assertTrue(project_sign.shown())
            reply = project_sign.handler(SimpleNamespace(data=self.data), dict(action='status'))
            self.assertEqual((reply['shown'], reply['fixed']), (True, True))

    def test_a_damaged_file_and_a_wrong_question_change_nothing(self):
        for damaged in ('[]', '['):                 # It may have said "off".
            (self.data / 'project-sign.json').write_text(damaged)
            self.assertEqual(project_sign.mode(), 'off')
        app = SimpleNamespace(data=self.data)
        for wrong in (None, {}, dict(action='save'), dict(action='save', shown='no'), dict(action='save', shown=True, x=1),
                      dict(action='status', shown=True), dict(action='forget')):
            self.assertEqual(project_sign.handler(app, wrong), dict(ok=False, code='invalid_settings'))
        self.assertEqual((self.data / 'project-sign.json').read_text(), '[')

    def test_the_time_zone_is_read_without_asking_anybody(self):
        links = {'/etc/localtime': '/usr/share/zoneinfo/Asia/Yangon', '/custom': '/usr/share/zoneinfo/Europe/Paris'}
        with patch.object(project_sign.sys, 'platform', 'linux'), \
                patch.object(project_sign.os.path, 'realpath', side_effect=links.get):
            self.assertEqual(CLOCK(), 'Asia/Yangon')
            for value, expected in (('Asia/Tehran', 'Asia/Tehran'), (':Asia/Tehran', 'Asia/Tehran'), (':/custom', 'Europe/Paris')):
                with patch.dict(os.environ, TZ=value):
                    self.assertEqual(CLOCK(), expected)
            links['/etc/localtime'] = '/usr/share/zoneinfo/posix/Asia/Yangon'
            self.assertEqual(CLOCK(), 'Asia/Yangon')
            links['/etc/localtime'] = '/etc/localtime'          # A copy: the name is in the file beside it.
            with patch.object(Path, 'read_text', return_value='Asia/Tehran\n'):
                self.assertEqual(CLOCK(), 'Asia/Tehran')
            with patch.object(Path, 'read_text', side_effect=FileNotFoundError):
                self.assertEqual(CLOCK(), '')


class Words(Sign):
    def test_one_wording_and_one_address(self):
        self.assertEqual(project_sign.LINE, 'Proxy Workbench: free VPN and free proxies, open source. ' + branding.PROJECT_URL)
        self.assertTrue(project_sign.LINE.isascii())
        for language, index in (('ru', 0), ('en', 1)):
            pack = text(f'frontend/app/{language}.mjs')
            for key in ('about', 'project'):
                self.assertIn(f"'tray.{key}': {json.dumps(tray_texts.TEXTS[key][index], ensure_ascii=False)}", pack)
        for path in ('compose.yml', 'compose.workspace.yml', 'integrations/compose.monitors.yaml',
                     'integrations/changedetection/compose.yaml'):
            self.assertIn('# ' + project_sign.LINE + '\n', text(path), path)

    def test_files_outside_python_name_the_same_address(self):
        url = branding.PROJECT_URL
        self.assertIn(f'#define AppUrl "{url}"', text('packaging/windows-installer.iss'))
        self.assertIn(f'org.opencontainers.image.source="{url}"', text('Dockerfile'))
        self.assertIn(f'<a href="{url}" target="_blank" rel="noopener noreferrer">', text('integrations/browser/shared/popup.html'))
        for target in ('chrome', 'firefox'):
            self.assertEqual(json.loads(text(f'integrations/browser/{target}/manifest.json'))['homepage_url'], url)
        for name in ('n8n', 'crawlee'):
            package = json.loads(text(f'integrations/{name}/package.json'))
            self.assertEqual(package['homepage'], url + '#readme')
            self.assertIn('free proxy', package['keywords'])
        self.assertEqual(apiv1.openapi_document()['info']['contact'], dict(name='Proxy Workbench', url=url))
        self.assertIn(f'repo_url: "{url}"', text('docs/_config.yml'))

    def test_the_package_for_crawlee_can_be_installed_next_to_this_version(self):
        limit = re.search(r'"proxy-workbench>=[^",]+,<(\d+)"', text('integrations/crawlee/pyproject.toml'))
        self.assertLess(int(branding.PRODUCT_VERSION.split('.')[0]), int(limit[1]))

    def test_the_installer_offers_the_page_and_never_opens_it_alone(self):
        line = next(line for line in text('packaging/windows-installer.iss').splitlines() if line.startswith('Filename: "{#AppUrl}"'))
        for flag in ('postinstall', 'skipifsilent', 'unchecked'):
            self.assertIn(flag, line)
        self.assertIn('Check: OrdinaryInstall', line)


class Files(Sign):
    def test_comments_do_not_change_what_programs_read(self):
        with_sign = formats.clash(ROWS), formats.pac(row['proxy'] for row in ROWS), exportsvc.render_proxychains(ROWS)
        self.save(False)
        without = formats.clash(ROWS), formats.pac(row['proxy'] for row in ROWS), exportsvc.render_proxychains(ROWS)
        for signed, plain in zip(with_sign, without):
            self.assertIn(project_sign.LINE, signed)
            self.assertNotIn('Workbench', plain)
            self.assertNotIn('github', plain)
            kept = [line for line in signed.splitlines() if project_sign.LINE not in line]
            self.assertEqual(kept, plain.splitlines())
        self.assertEqual(len(unblock_formats.parse(with_sign[0]).nodes), 2)

    def test_lists_for_programs_stay_clean(self):
        for made in (exportsvc.render_txt(ROWS), exportsvc.render_hostport(ROWS), exportsvc.render_csv(ROWS),
                     exportsvc.render_json(ROWS), formats.singbox(ROWS)):
            self.assertNotIn('github', made)
            self.assertNotIn('Workbench', made)

    def test_a_profile_for_a_phone_is_still_json_and_comes_back(self):
        node = Node.build({'type': 'vless', 'server': 'a.example', 'port': 443, 'uuid': UUID, 'tls': True,
                           'servername': 'www.example.com'}, 'x', 'personal')
        file = share.export([node], 'flclash').file
        self.assertEqual(json.loads(file.content)['x-project'], project_sign.LINE)
        self.assertEqual(unblock_formats.parse(file.content).nodes[0].server, 'a.example')
        self.save(False)
        self.assertNotIn(b'Workbench', share.export([node], 'flclash').file.content)


    def test_a_saved_telegram_page_opens_wherever_it_was_made(self):
        item = SimpleNamespace(endpoint=telegram_profile._endpoint('socks5://8.8.8.8:1080'), credentials=None, latency=12,
                               checked=1797985779.0, deadline=1797992991.0)
        pages = {}
        for shown in (True, False):
            self.save(shown)
            pages[shown] = telegram_profile._page([item]).decode()
            self.assertEqual(project_sign.ADDRESS in pages[shown], shown)
        older_words = pages[True].replace('open source', 'made by people')
        for here in (True, False):
            self.save(here)
            for page in (*pages.values(), older_words):
                self.assertEqual(len(telegram_receive._parse(page)), 1)
            for wrong in ('<b>x</b>', '<script>x</script>', '</span><a href="https://x.example">x</a><span>'):
                with self.assertRaises(ValueError):
                    telegram_receive._parse(pages[True].replace('open source', wrong))
            with self.assertRaises(ValueError):
                telegram_receive._parse(pages[True].replace('<footer>', '<footer><small>x</small></footer>\n<footer>'))


class Pages(Sign):
    PAGES = vpn_invite_page.page, vpn_reach_page.page, phone_control_page.page

    def test_static_pages_carry_the_sign_only_while_it_is_on(self):
        for page in self.PAGES:
            made = page().decode()
            self.assertEqual(made.count(f'href="{branding.PROJECT_URL}"'), 1)
            self.assertIn('rel="noopener noreferrer"', made)
            self.assertLess(made.index('<footer>'), made.index('</main>'))
        self.save(False)
        for page in self.PAGES:
            self.assertNotIn('github', page().decode())

    def test_pages_in_the_wifi_say_it_after_the_code_and_in_twelve_languages(self):
        card = project_sign.card()
        self.assertEqual(card['url'], branding.PROJECT_URL)
        self.assertEqual(set(card['text']), set(tray_texts.LANGUAGES))
        self.assertEqual(set(card), {'url', 'text'})
        for module in (share_page, handoff_page, share_home):
            for mime, body in module._ASSETS.values():          # What a stranger sees before the code.
                self.assertNotIn(b'github.com/DavidVoitenko', body)
            self.assertIn(b'if (data.sign)' if module is not share_home else b'data.sign ?',
                          b''.join(body for _, body in module._ASSETS.values()))
        for module in (share_page, share_home):                     # The answer to the code brings it.
            self.assertIn('sign=project_sign.card()', Path(module.__file__).read_text(encoding='utf-8'))

    def test_reports_name_the_address_without_a_link(self):
        line = project_sign.footer('ru', link=False)
        self.assertIn(project_sign.ADDRESS, line)
        self.assertNotIn('href', line)
        self.assertNotIn('://', line)
        self.assertEqual(project_sign.sign('<body>x</body></html>', link=False).count('<footer>'), 1)
        for module in (audit_compare, check_explanation):
            self.assertIn('link=False', Path(module.__file__).read_text(encoding='utf-8'))


class TerminalWords(Sign):
    def thank(self, *, person=True, errors=True):
        stream = Terminal(person)
        with redirect_stderr(Terminal(errors)):
            project_sign.thank(self.data, stream=stream)
        return stream.getvalue()

    def test_the_invitation_comes_once_and_only_to_a_person(self):
        self.assertEqual(self.thank(person=False), '')
        self.assertEqual(self.thank(errors=False), '')
        for name, value in (('CI', 'true'), ('TERM', 'dumb')):
            with patch.dict(os.environ, {name: value}):
                self.assertEqual(self.thank(), '')
        first = self.thank()
        self.assertEqual(first.count(branding.PROJECT_URL), 1)
        self.assertEqual(self.thank(), '')
        self.save(False)
        self.assertEqual(self.thank(), '')
        self.assertEqual(json.loads((self.data / 'project-sign.json').read_text()), dict(mode='off', thanked=True))

    def test_whoever_was_asked_on_the_page_is_not_asked_here(self):
        (self.data / 'project-sign.json').write_text(json.dumps(dict(version='4.0.0', thanked=True)))
        self.assertEqual(self.thank(), '')

    def test_a_restricted_country_is_not_invited_to_a_public_star(self):
        self.clock.return_value = 'Asia/Tehran'
        self.assertEqual(self.thank(), '')
        self.assertFalse((self.data / 'project-sign.json').exists())

    def test_the_switch_and_a_closed_folder_keep_the_terminal_quiet(self):
        self.save(False)
        self.assertEqual(self.thank(), '')
        self.save(True)
        with patch.object(project_sign, '_write', side_effect=OSError):
            self.assertEqual(self.thank(), '')

    def test_help_ends_with_the_address(self):
        for language in ('ru', 'en'):
            with patch.object(i18n, 'LANG', language):
                for parser in (cli_parser.parser(), unblock_cli._parser()):
                    last = re.sub(r'\s+', ' ', parser.format_help().strip()).rsplit(' ', 1)[-1]
                    self.assertEqual(last, branding.PROJECT_URL)

    def test_the_log_of_a_container_starts_with_the_version(self):
        for environment, expected in (({}, ''), ({'PROXY_WORKBENCH_CONTAINER': '1'},
                                                 f'Proxy Workbench {branding.PRODUCT_VERSION} · {branding.PROJECT_URL}\n')):
            with patch.dict(os.environ, environment), redirect_stderr(io.StringIO()) as log:
                project_sign.banner()
            self.assertEqual(log.getvalue(), expected)
        with patch.dict(os.environ, {'PROXY_WORKBENCH_CONTAINER': '1', project_sign.ENV: 'off'}), \
                redirect_stderr(io.StringIO()) as log:
            project_sign.banner()
        self.assertEqual(log.getvalue(), '')


class Menu(Sign):
    def test_the_menu_opens_the_page_of_the_project(self):
        status = dict(language='ru', run=dict(phase='idle', progress=None, running=False), headline='', pool=dict(
            available=0, in_use=0, expired=0), autostart=None, platform=None, vault=None)
        entry = next(item for item in desktop.tray_menu(status) if item.get('action') == 'project')
        self.assertEqual(entry, dict(label='О проекте на GitHub', action='project'))
        host = SimpleNamespace(status=lambda: dict(ok=True), opened=[])
        host.open_interface = lambda url=None: host.opened.append(url) or dict(opened=True, url=url)
        self.assertTrue(desktop.DesktopHost.handle(host, dict(action='project'))['ok'])
        self.assertEqual(host.opened, [branding.PROJECT_URL])


class PageScript(unittest.TestCase):
    def test_a_pac_file_with_the_sign_is_still_understood(self):
        with patch.dict(os.environ, {project_sign.ENV: 'on'}):
            source = formats.pac(['http://203.0.113.7:8080'])
        self.assertTrue(corporate_pac._Parser(corporate_pac._tokenize(source, 'x'), 'x').parse())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Page(test_unblock_ui.Desktop):
    """The switch on the page Internet, with the real server behind it."""

    def test_the_switch_is_saved_and_a_report_follows_it(self):
        from playwright.sync_api import expect
        self.enterContext(patch.object(project_sign, '_clock', return_value='Europe/Paris'))
        self.open()
        self.section('others')
        switch = self.page.locator('#ob-sign-on')
        expect(switch).to_be_checked()
        self.assertEqual(self.page.evaluate('projectSign()'),
                         f'<p>{tray_texts.TEXTS["about"][1]}<br>{project_sign.ADDRESS}</p>')
        if folder := os.environ.get('PROXY_WORKBENCH_SHOTS'):
            for width in (1280, 375):
                self.page.set_viewport_size(dict(width=width, height=900))
                self.page.locator('#ob-others').screenshot(path=f'{folder}/switch-{width}.png')
        switch.click()
        expect(switch).to_be_enabled()
        expect(switch).not_to_be_checked()
        self.assertEqual(project_sign.mode(self.server.app.data), 'off')
        self.assertEqual(self.page.evaluate('projectSign()'), '')
        self.page.reload()
        self.section('others')
        expect(self.page.locator('#ob-sign-on')).not_to_be_checked()
        with patch.dict(os.environ, {project_sign.ENV: 'on'}):
            self.page.reload()
            self.section('others')
            expect(self.page.locator('#ob-sign-on')).to_be_disabled()
            expect(self.page.locator('#ob-sign-note')).to_have_text('Chosen for this launch by PROXY_WORKBENCH_SIGN.')


def load_tests(loader, tests, pattern):
    """Only the page test of this file: the ones it inherits run in their own file."""
    chosen = unittest.TestSuite()
    for case in (Switch, Words, Files, Pages, TerminalWords, Menu, PageScript):
        chosen.addTests(loader.loadTestsFromTestCase(case))
    chosen.addTest(Page('test_the_switch_is_saved_and_a_report_follows_it'))
    return chosen


if __name__ == '__main__':
    unittest.main()
