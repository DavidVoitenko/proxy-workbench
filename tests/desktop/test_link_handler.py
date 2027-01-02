"""Links of servers opened by a click: the entry of this account in the system, and the way of one link to the page."""
import contextlib
import os
from dataclasses import replace
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as launcher
from proxy_workbench.desktop import commands, host as desktop, link_handler as links
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.web import app as gui

PYTHON = sys.executable
LINK = 'vless://11111111-2222-4333-8444-555555555555@192.0.2.1:443?security=none#My server'


class Registry:
    """HKCU in memory. HKEY_CLASSES_ROOT shows it together with what another program has written for everybody."""
    HKEY_CURRENT_USER, HKEY_CLASSES_ROOT = 'user', 'all'
    KEY_QUERY_VALUE, KEY_SET_VALUE, REG_SZ = 1, 2, 1

    def __init__(self, everybody=()):
        self.user, self.everybody = {}, dict(everybody)

    def _path(self, root, name):
        return name if root == 'user' else 'Software\\Classes\\' + name

    def OpenKey(self, root, name, _reserved, access):
        path = self._path(root, name)
        if path not in self.user and not (root == 'all' and path in self.everybody):
            raise FileNotFoundError
        return contextlib.nullcontext((path, access, root))

    def CreateKeyEx(self, root, name, reserved, access):
        assert root == 'user' and name.startswith('Software\\Classes\\')
        parts = name.split('\\')
        for size in range(3, len(parts) + 1):
            self.user.setdefault('\\'.join(parts[:size]), {})
        return self.OpenKey(root, name, reserved, access)

    def QueryValueEx(self, key, name):
        path, access, root = key
        assert access & 1
        values = {**(self.everybody.get(path, {}) if root == 'all' else {}), **self.user.get(path, {})}
        if name not in values:
            raise FileNotFoundError
        return values[name], 1

    def SetValueEx(self, key, name, _reserved, _kind, value):
        assert key[1] & 2
        self.user[key[0]][name] = value

    def DeleteValue(self, key, name):
        if self.user[key[0]].pop(name, None) is None:
            raise FileNotFoundError

    def DeleteKey(self, root, name):
        assert root == 'user'
        if name not in self.user:
            raise FileNotFoundError
        if any(path.startswith(name + '\\') for path in self.user):
            raise PermissionError
        del self.user[name]


class Place(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.layout = desktop.Layout(self.home / 'data', self.home / 'cache', self.home / 'logs', 'per-user', self.home, '')
        self.layout.data.mkdir()
        self.enterContext(patch.object(links, '_platform', return_value=self.system))
        self.enterContext(patch.object(links, 'WAITING', links.Waiting()))


class Windows(Place):
    system = 'win32'

    def registry(self, **everybody):
        registry = Registry({f'Software\\Classes\\{name}\\shell\\open\\command': {'': text} for name, text in everybody.items()})
        self.enterContext(patch.dict(sys.modules, winreg=registry))
        return registry

    def test_on_and_off_leave_only_what_was_there(self):
        registry = self.registry(vmess='"C:\\Other\\other.exe" "%1"')
        self.assertFalse(links.status(self.layout)['on'])
        self.assertEqual(registry.user, {})                             # Looking writes nothing.
        now = links.turn(self.layout, True)
        self.assertEqual((now['on'], now['other']), (True, ['vmess']))
        self.assertNotIn('Software\\Classes\\vmess', registry.user)
        text = registry.user['Software\\Classes\\vless\\shell\\open\\command']['']
        self.assertTrue(text.endswith(f' {links.FLAG} "%1"'), text)
        self.assertIn(str(self.layout.data), text)
        self.assertEqual(registry.user['Software\\Classes\\vless'], {'': 'URL:vless', 'URL Protocol': '', links.MARK: '1'})
        self.assertFalse(links.turn(self.layout, False)['on'])
        self.assertEqual(registry.user, {})

    def test_another_program_that_came_later_keeps_its_entry(self):
        registry = self.registry()
        links.turn(self.layout, True)
        registry.user['Software\\Classes\\ss\\shell\\open\\command'][''] = 'other.exe "%1"'
        self.assertEqual(links.left_over(), [])
        self.assertEqual({path for path in registry.user if '\\ss' not in path}, set())
        self.assertEqual(registry.user['Software\\Classes\\ss\\shell\\open\\command'][''], 'other.exe "%1"')
        self.assertNotIn(links.MARK, registry.user['Software\\Classes\\ss'])

    def test_a_choice_in_the_settings_of_windows_counts(self):
        registry = self.registry(**{'Their.Url': 'their.exe "%1"'})
        registry.user[f'{links._CHOICES}\\vless\\UserChoice'] = {'ProgId': 'Their.Url'}
        registry.user[f'{links._CHOICES}\\ss\\UserChoice'] = {'ProgId': 'Gone.Url'}          # That program is not there any more.
        before = {path: dict(values) for path, values in registry.user.items()}
        self.assertEqual(links.status(self.layout)['other'], ['vless'])
        now = links.turn(self.layout, True)
        self.assertEqual((now['on'], now['other']), (True, ['vless']))
        self.assertNotIn('Software\\Classes\\vless', registry.user)
        links.turn(self.layout, False)
        self.assertEqual(registry.user, before)

    def test_nothing_stays_when_the_switch_cannot_be_turned_on(self):
        registry = self.registry(**dict.fromkeys(links.SCHEMES, 'other.exe "%1"'))
        now = links.turn(self.layout, True)
        self.assertEqual((now['on'], now['stale'], now['other'], registry.user), (False, False, [*links.SCHEMES], {}))
        registry = self.registry()
        write, left = registry.CreateKeyEx, [5]

        def refuse(*args):
            left[0] -= 1
            if left[0] < 0:
                raise PermissionError
            return write(*args)
        with patch.object(registry, 'CreateKeyEx', refuse), self.assertRaises(OSError):
            links.turn(self.layout, True)
        self.assertEqual(registry.user, {})

    def test_the_uninstaller_takes_the_entry_out_and_an_update_does_not(self):
        registry = self.registry()
        links.turn(self.layout, True)
        with patch.object(desktop, 'resolve_layout', return_value=self.layout), patch.object(commands, '_quit_running', return_value=0):
            self.assertEqual(commands.main(['--quit']), 0)
            self.assertTrue(registry.user)
            self.assertEqual(commands.main(['--quit', '--uninstall']), 0)
        self.assertEqual(registry.user, {})

    def test_a_moved_program_is_not_called_on(self):
        self.registry()
        links.turn(self.layout, True)
        with patch.object(links, 'command', return_value=('D:\\new.exe', links.FLAG)):
            now = links.status(self.layout)
        self.assertEqual((now['on'], now['stale']), (False, True))

    def test_user_choice_overriding_all_schemes_reports_off(self):
        registry = self.registry(**{'Their.Url': 'their.exe "%1"'})
        links.turn(self.layout, True)
        for name in links.SCHEMES:
            registry.user[f'{links._CHOICES}\\{name}\\UserChoice'] = {'ProgId': 'Their.Url'}
        now = links.status(self.layout)
        self.assertEqual((now['on'], now['stale'], now['other']), (False, False, list(links.SCHEMES)))


class Linux(Place):
    system = 'linux'

    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, XDG_DATA_HOME=str(self.home / 'share'), XDG_CONFIG_HOME=str(self.home / 'config'),
                                     XDG_DATA_DIRS=str(self.home / 'system')))
        self.enterContext(patch.object(links, '_linux_told'))
        self.entry, self.chosen = links._linux_paths()

    def test_on_and_off_leave_only_what_was_there(self):
        self.chosen.parent.mkdir()
        before = '[Added Associations]\ntext/plain=a.desktop;\n\n[Default Applications]\ntext/html=web.desktop\n' \
                 'x-scheme-handler/vmess=other.desktop\n'
        self.chosen.write_text(before)
        now = links.turn(self.layout, True)
        self.assertEqual((now['on'], now['other']), (True, ['vmess']))
        entry = self.entry.read_text()
        self.assertIn(f'"{links.FLAG}" %u\n', entry)
        self.assertIn('NoDisplay=true', entry)
        choices = links._linux_choices(self.chosen.read_text())
        self.assertEqual((choices['vless'], choices['vmess']), ([links.DESKTOP_NAME], ['other.desktop']))
        links.turn(self.layout, True)                                   # A second time adds nothing.
        self.assertEqual(self.chosen.read_text().count('x-scheme-handler/vless='), 1)
        self.assertFalse(links.turn(self.layout, False)['on'])
        self.assertEqual((self.chosen.read_text(), self.entry.exists()), (before, False))

    def test_a_list_somewhere_else_and_a_damaged_one(self):
        other = self.home / 'dotfiles'
        other.write_text('[Default Applications]\ntext/html=web.desktop\n')
        self.chosen.parent.mkdir()
        self.chosen.symlink_to(other)
        links.turn(self.layout, True)
        self.assertTrue(self.chosen.is_symlink() and links.DESKTOP_NAME in other.read_text())
        links.turn(self.layout, False)
        self.assertEqual((self.chosen.is_symlink(), other.read_text()), (True, '[Default Applications]\ntext/html=web.desktop\n'))
        other.write_bytes(b'\xff\xfe\x00')
        self.assertEqual(links.turn(self.layout, True)['reason'], 'unreadable')
        with self.assertRaises(OSError):
            links.turn(self.layout, False)
        self.assertEqual(links.left_over(), ['links'])                  # The removal of the program goes on and names it.
        self.assertEqual(other.read_bytes(), b'\xff\xfe\x00')

    def test_nothing_stays_when_the_list_cannot_be_written(self):
        real = links._replace

        def refuse(path, text):
            if path == self.chosen:
                raise PermissionError
            real(path, text)
        with patch.object(links, '_replace', refuse), self.assertRaises(OSError):
            links.turn(self.layout, True)
        self.assertFalse(self.entry.exists())
        folder = self.home / 'system' / 'applications'
        folder.mkdir(parents=True)
        (folder / 'mimeinfo.cache').write_text(''.join(f'x-scheme-handler/{name}=their.desktop;\n' for name in links.SCHEMES))
        self.assertEqual(links.turn(self.layout, True)['other'], [*links.SCHEMES])
        self.assertFalse(self.entry.exists() or self.chosen.exists())

    def test_a_new_account_without_a_list(self):
        self.assertTrue(links.turn(self.layout, True)['on'])
        self.assertEqual(self.chosen.read_text().split('\n')[0], '[Default Applications]')
        self.assertEqual(links.left_over(), [])
        self.assertNotIn('proxy-workbench', self.chosen.read_text())

    def test_a_program_that_only_offers_itself_keeps_its_links(self):
        folder = self.home / 'system' / 'applications'
        folder.mkdir(parents=True)
        (folder / 'mimeinfo.cache').write_text('[MIME Cache]\nx-scheme-handler/trojan=their.desktop;\n')
        self.assertEqual(links.turn(self.layout, True)['other'], ['trojan'])
        self.assertNotIn('trojan', links._linux_choices(self.chosen.read_text()))
        self.assertNotIn('x-scheme-handler/trojan;', self.entry.read_text())

    def test_crlf_lists_are_cleaned_without_leaving_entries(self):
        self.chosen.parent.mkdir()
        before = '[Default Applications]\r\ntext/html=web.desktop\r\nx-scheme-handler/vmess=other.desktop\r\n'
        self.chosen.write_bytes(before.encode('utf-8'))
        folder = self.home / 'system' / 'applications'
        folder.mkdir(parents=True)
        (folder / 'mimeinfo.cache').write_bytes(b'[MIME Cache]\r\nx-scheme-handler/trojan=their.desktop;\r\n')
        now = links.turn(self.layout, True)
        self.assertEqual((now['on'], sorted(now['other'])), (True, ['trojan', 'vmess']))
        self.assertNotIn('x-scheme-handler/trojan;', self.entry.read_text())
        self.assertFalse(links.turn(self.layout, False)['on'])
        self.assertNotIn(links.DESKTOP_NAME, self.chosen.read_text())
        self.assertFalse(self.entry.exists())

    def test_a_portable_copy_writes_nothing(self):
        portable = desktop.Layout(self.layout.data, self.home, self.home, 'portable', self.home, '')
        self.assertEqual(links.turn(portable, True)['reason'], 'portable')
        self.assertFalse(self.entry.exists() or self.chosen.exists())


class OneLink(Place):
    system = 'linux'

    def host(self, url='http://127.0.0.1:5000/'):
        opened = []
        return SimpleNamespace(layout=self.layout, url=url, _quitting=False, open_interface=opened.append, opened=opened)

    def test_the_command_line_gives_one_link_and_no_command(self):
        self.assertEqual(links.split(['--data', '/x', links.FLAG, LINK]), (['--data', '/x'], LINK))
        for rest in ([LINK, 'scan'], [LINK, '--quit'], [], ['--quit'], ['scan'], ['file:///etc/passwd'], ['vless://a\nb'],
                     ['vless://' + 'a' * links.MAX_LINK]):
            self.assertEqual(links.split(['--data', '/x', links.FLAG, *rest]), (['--data', '/x'], None), rest[:1])
            self.assertEqual(launcher.resolve(['--data', '/x', links.FLAG, *rest])[0], 'desktop')
        self.assertEqual(links.split(['--status']), (['--status'], None))

    def test_a_link_is_dropped_until_the_switch_is_on(self):
        host = self.host()
        with patch.object(links, 'enabled', return_value=False):
            self.assertTrue(links.received(host, LINK)['ok'])
        self.assertIsNone(links.WAITING.look())
        self.assertEqual(host.opened, ['http://127.0.0.1:5000/?ob=links#unblock'])

    def test_the_page_gets_a_link_once(self):
        host = self.host()
        with patch.object(links, 'enabled', return_value=True):
            for _ in range(3):
                links.received(host, LINK)
        self.assertEqual(host.opened, ['http://127.0.0.1:5000/?ob=open-link#unblock'])      # Not a tab for each of them.
        self.assertEqual(links.WAITING.look(), dict(id=3, open=False))
        self.assertEqual((links.WAITING.take(), links.WAITING.take(), links.WAITING.look()), (LINK, None, None))

    def test_a_forgotten_link_goes(self):
        now = [0.0]
        waiting = links.Waiting(clock=lambda: now[0])
        waiting.put(LINK, told=False)
        self.assertEqual(waiting.look(), dict(id=1, open=True))
        now[0] = links.KEEP
        self.assertIsNone(waiting.look())
        self.assertIsNone(waiting.take())

    def test_a_second_start_hands_the_link_over_without_a_trace(self):
        said, sent = [], []
        running = SimpleNamespace(control='x', token='t', url='http://127.0.0.1:1/')

        def send(_address, _token, request):
            sent.append(request)
            return dict(ok=True)
        with patch.object(desktop, 'control_request', send), patch.object(desktop, 'read_instance', return_value=running), \
                patch.object(desktop, 'resolve_layout', return_value=self.layout), \
                patch.object(desktop.DesktopHost, 'claim', return_value=False), \
                patch.object(desktop, 'journal', lambda *args, **fields: said.append((args, fields))), \
                patch.dict(os.environ), patch.object(sys, 'stdout') as out, \
                patch.object(desktop.DesktopHost, 'forward', side_effect=AssertionError('a second page')):
            self.assertEqual(commands.main(['--data', str(self.layout.data), links.FLAG, LINK]), 0)
        self.assertEqual(sent, [dict(action=links.ACTION, link=LINK, first=False)])
        self.assertEqual((said, out.write.call_args_list), ([], []))
        self.assertEqual([path for path in self.home.rglob('*') if path.is_file() and LINK[:20] in path.read_text(errors='ignore')], [])

    def test_a_closing_program_does_not_take_it(self):
        running = SimpleNamespace(control='x', token='t')
        answers = [dict(ok=False, error='starting'), dict(ok=True)]
        self.assertTrue(links.hand_over(self.layout, LINK, send=lambda *_: answers.pop(0), read=lambda _: running))
        self.assertFalse(links.hand_over(self.layout, LINK, send=lambda *_: dict(ok=False, error='closing'), read=lambda _: running))
        self.assertFalse(links.hand_over(self.layout, LINK, send=None, read=lambda _: None, wait=0))
        host = self.host()
        host._quitting = True
        self.assertEqual(links.received(host, LINK)['error'], 'closing')
        self.assertEqual(links.received(self.host(url=''), LINK)['error'], 'starting')

    def test_the_first_page_of_a_start_by_a_click_is_the_question(self):
        # The usual first page can be another one, such as the search for proxies, and nobody would be asked there.
        args = ['--no-tray', '--no-api', '--no-gateway', '--data', str(self.layout.data)]
        for more, tail in (([], '/'), ([links.FLAG, LINK], '/?ob=open-link#unblock')):
            with patch.dict(os.environ, {desktop.CACHE_ENV: str(self.layout.cache), desktop.LOGS_ENV: str(self.layout.logs)}), \
                    patch.object(desktop, 'network_fingerprint', return_value=[]), patch.object(desktop.DesktopHost, 'start_platform'), \
                    patch.object(links, 'enabled', return_value=True), patch.object(jobrunner, 'runner_for'), \
                    patch.object(gui.LocalHTTPServer, 'serve_forever', autospec=True), \
                    patch.object(gui.webbrowser, 'open') as page, patch('sys.stdout'), patch('sys.stderr'):
                self.assertIn(launcher.main([*args, *more]), (0, None))
            page.assert_called_once()
            self.assertRegex(page.call_args.args[0], r'^http://127\.0\.0\.1:[0-9]+' + re.escape(tail) + '$')

    def test_a_link_that_comes_while_the_first_page_opens_gets_a_page_of_its_own(self):
        host = self.host(url='')

        def slow(_layout):                      # The system is asked who opens links, and meanwhile the program is up.
            host.url = 'http://127.0.0.1:5000/'
            return True
        with patch.object(links, 'enabled', slow):
            self.assertTrue(links.received(host, LINK, told=False)['ok'])
        self.assertEqual(host.opened, ['http://127.0.0.1:5000/?ob=open-link#unblock'])

    def test_a_second_link_within_tab_pause_after_take_still_asks_to_open(self):
        now = [10.0]
        waiting = links.Waiting(clock=lambda: now[0])
        host = self.host()
        with patch.object(links, 'WAITING', waiting), patch.object(links, 'enabled', return_value=True):
            links.received(host, LINK)
            self.assertEqual(len(host.opened), 1)
            self.assertEqual(waiting.take(), LINK)
            now[0] += 0.5
            links.received(host, LINK)
            self.assertEqual(len(host.opened), 1)
            self.assertEqual(waiting.look(), dict(id=2, open=True))

    def test_a_failed_open_interface_lets_an_open_page_take_the_link(self):
        opened = []
        host = SimpleNamespace(layout=self.layout, url='http://127.0.0.1:5000/', _quitting=False,
                               open_interface=lambda url: (opened.append(url), dict(opened=False, reason='x'))[1])
        with patch.object(links, 'enabled', return_value=True):
            self.assertTrue(links.received(host, LINK)['ok'])
        self.assertEqual(opened, ['http://127.0.0.1:5000/?ob=open-link#unblock'])
        self.assertEqual(links.WAITING.look(), dict(id=1, open=True))

    def test_the_launcher_knows_the_same_word(self):
        self.assertEqual(launcher.OPEN_LINK, links.FLAG)


class MacOS(Place):
    """The small program of the switch. Launch Services itself is asked on the machines of `.github/workflows/open-links.yml`."""
    system = 'darwin'

    def setUp(self):
        super().setUp()
        self.program = self.home / 'Proxy Workbench.app' / 'Contents' / 'MacOS' / 'Proxy Workbench'
        self.helper = self.home / 'helper'
        self.helper.write_bytes(b'native')
        self.others, self.told = {'vmess': 'com.example.other'}, []
        self.bundle, self.command = links._macos_paths(self.layout)

        def opener(name):
            kinds = plistlib.loads((self.bundle / 'Contents' / 'Info.plist').read_bytes())['CFBundleURLTypes'][0][
                'CFBundleURLSchemes'] if self.told and self.bundle.is_dir() else []
            return self.others.get(name) or (links.LINKS_ID if name in kinds else '')

        self.enterContext(patch.object(desktop.sys, 'executable', str(self.program)))
        self.enterContext(patch.object(desktop.sys, 'frozen', True, create=True))
        self.enterContext(patch.object(links, '_macos_helper', lambda: self.helper if self.helper.is_file() else None))
        self.enterContext(patch.object(links, '_macos_opener', opener))
        self.enterContext(patch.object(links, '_macos_told', self.told.append))
        self.run = self.enterContext(patch.object(links.subprocess, 'run'))

    def test_on_and_off(self):
        self.assertEqual(links.status(self.layout), dict(supported=True, on=False, stale=False, other=['vmess'], reason=''))
        self.assertEqual([*self.layout.data.iterdir()], [])
        now = links.turn(self.layout, True)
        self.assertEqual((now['on'], now['other'], self.told), (True, ['vmess'], [self.bundle]))
        plist = plistlib.loads((self.bundle / 'Contents' / 'Info.plist').read_bytes())
        self.assertEqual(plist['CFBundleURLTypes'][0]['CFBundleURLSchemes'], [name for name in links.SCHEMES if name != 'vmess'])
        self.assertTrue(plist['LSUIElement'])
        self.assertEqual((self.bundle / 'Contents' / 'MacOS' / plist['CFBundleExecutable']).read_bytes(), b'native')
        self.assertEqual(self.command.read_text().split('\n'), [str(self.program), '--data', str(self.layout.data), links.FLAG, ''])
        # The page asks with the folder from the environment, the host with the same one as its usual place.
        self.assertTrue(links.enabled(replace(self.layout, mode='environment')))
        self.run.assert_not_called()
        self.assertFalse(links.turn(self.layout, False)['on'])
        self.assertEqual(self.run.call_args.args[0], [links._REGISTER, '-u', str(self.bundle)])
        self.assertEqual([*self.layout.data.iterdir()], [])
        links.turn(self.layout, True)
        self.assertEqual((links.left_over(self.layout), [*self.layout.data.iterdir()]), ([], []))

    def test_a_start_after_an_update_or_a_move(self):
        links.renew(self.layout)
        self.assertEqual(self.told, [])                     # Off stays off.
        links.turn(self.layout, True)
        links.renew(self.layout)
        self.assertEqual(len(self.told), 1)                 # Nothing has changed.
        self.helper.write_bytes(b'newer')
        links.renew(self.layout)
        self.assertEqual((self.bundle / 'Contents' / 'MacOS' / links.HELPER_NAME).read_bytes(), b'newer')
        with patch.object(desktop.sys, 'executable', str(self.home / 'Moved.app' / 'Contents' / 'MacOS' / 'Proxy Workbench')):
            self.assertEqual((links.status(self.layout)['on'], links.status(self.layout)['stale']), (False, True))
            links.renew(self.layout)
            self.assertTrue(links.status(self.layout)['on'])
            self.assertIn('Moved.app', self.command.read_text())
        self.helper.unlink()
        links.renew(self.layout)
        self.assertEqual(links.status(self.layout)['reason'], 'bundle')

    def test_renew_repairs_missing_program_file_and_on_skips_empty_schemes(self):
        links.turn(self.layout, True)
        self.command.unlink()
        links.renew(self.layout)
        self.assertTrue(self.command.is_file())
        self.assertTrue(links.status(self.layout)['on'])
        self.others = dict.fromkeys(links.SCHEMES, 'com.example.other')
        links._macos_on(self.layout)
        self.assertFalse(self.bundle.exists())
        self.assertFalse(self.command.exists())

    def test_the_system_starts_the_program_and_the_link_follows(self):
        running, sent, started = [], [], []

        def start(command, **_options):
            started.append(command)
            running.append(SimpleNamespace(control='x', token='t'))

        def send(_address, _token, request):
            sent.append(request)
            return dict(ok=True)
        with patch.object(desktop, 'control_request', send), \
                patch.object(desktop, 'read_instance', lambda _: running[0] if running else None), \
                patch.object(desktop, 'resolve_layout', lambda environ=None: self.layout if environ is None else usual[0]), \
                patch.dict(os.environ), patch.object(desktop.DesktopHost, 'claim', side_effect=AssertionError('this process became the program')):
            given, usual = ['--data', str(self.layout.data)], [replace(self.layout, data=self.home / 'usual')]
            self.assertEqual(commands.main([*given, links.FLAG, LINK]), 0)      # The switch is off.
            self.assertEqual((sent, started), ([], []))
            links.turn(self.layout, True)
            self.run.side_effect = start
            self.assertEqual(commands.main([*given, links.FLAG, LINK]), 0)
            self.assertEqual(started, [['/usr/bin/open', str(self.program.parents[2]), '--args', *given]])
            self.assertEqual(commands.main([*given, links.FLAG, LINK]), 0)      # It runs now.
            self.assertEqual(len(started), 1)
            self.assertEqual(sent, [dict(action=links.ACTION, link=LINK, first=first) for first in (True, False)])
            usual[0] = self.layout
            running.clear()
            self.assertEqual(commands.main([*given, links.FLAG, LINK]), 0)
            self.assertEqual(len(started[1]), 2)                                # Its usual folder needs no word.

    def test_the_first_page_takes_the_link_that_came_before_it(self):
        host = desktop.DesktopHost(self.layout, ['--no-tray'])
        with patch.object(links, 'enabled', return_value=True), patch.object(host, 'open_interface') as page:
            request = dict(action=links.ACTION, link=LINK)
            self.assertEqual(host.handle(request)['error'], 'starting')
            self.assertEqual(host.handle(dict(request, first=True)), dict(ok=True))
            self.assertEqual(links.WAITING.look()['open'], True)
            page.assert_not_called()

    @unittest.skipUnless(sys.platform == 'darwin', 'Launch Services')
    def test_reading_who_opens_a_link(self):
        code = ('from proxy_workbench.desktop import link_handler as l, host as h\n'
                'print([l._macos_opener("proxy-workbench-nobody"), bool(l._macos_opener("https")), l.status(h.resolve_layout())["reason"]])')
        done = subprocess.Popen([PYTHON, '-c', code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                cwd=Path(__file__).resolve().parents[2])
        out, err = done.communicate(timeout=60)
        self.assertEqual(out.strip(), "['', True, 'bundle']", err[-800:])


if __name__ == '__main__':
    unittest.main()
