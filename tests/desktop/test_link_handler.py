"""Links of servers opened by a click: the entry of this account in the system, and the way of one link to the page."""
import contextlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as launcher
from proxy_workbench.desktop import commands, host as desktop, link_handler as links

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
        self.assertEqual(other.read_bytes(), b'\xff\xfe\x00')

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
        self.assertEqual(sent, [dict(action=links.ACTION, link=LINK)])
        self.assertEqual((said, out.write.call_args_list), ([], []))
        self.assertEqual([path for path in self.home.rglob('*') if path.is_file() and LINK[:20] in path.read_text(errors='ignore')], [])

    def test_a_copy_of_macos_begins_anew_with_its_link(self):
        from proxy_workbench.desktop import macos_events
        begun, given = [], ['--no-browser', '--data', str(self.layout.data)]
        here = dict(XPC_SERVICE_NAME='application.org.proxyworkbench.app.1.2', HOME='/Users/me')
        with patch.object(desktop.sys, 'platform', 'darwin'), patch.object(desktop, 'frozen', return_value=True), \
                patch.object(desktop, 'macos_bundle', return_value=Path('/Applications/Proxy Workbench.app')), \
                patch.object(links.os, 'execve', side_effect=lambda *call: begun.append(call)), \
                patch.dict(os.environ, here), patch.object(macos_events, 'launched_with', return_value=LINK) as first:
            self.assertEqual(links.started_by(given, dict(os.environ)), LINK)       # Here `execve` has come back.
            (program, argv, environment), = begun
            self.assertEqual((program, argv), (sys.executable, [sys.executable, *given, links.FLAG, LINK]))
            self.assertEqual((environment[links.ASKED], environment['HOME']), ('1', '/Users/me'))
            self.assertEqual(links.split(argv[1:]), (given, LINK))
            first.return_value = None                                               # An ordinary start keeps its arguments.
            self.assertIsNone(links.started_by(given, dict(os.environ)))
            self.assertEqual(begun[1][1], [sys.executable, *given])
            first.side_effect = AssertionError('asked without a reason')
            again = dict(os.environ, **{links.ASKED: '1'})
            self.assertIsNone(links.started_by(given, again))                       # Once, and nobody inherits the mark.
            self.assertNotIn(links.ASKED, again)
            self.assertIsNone(links.started_by([*given, '--background'], dict(os.environ)))     # The login item.
            with patch.dict(os.environ, XPC_SERVICE_NAME='0'):
                self.assertIsNone(links.started_by(given, dict(os.environ)))        # A terminal.
            with patch.object(desktop, 'macos_bundle', return_value=None):
                self.assertIsNone(links.started_by(given, dict(os.environ)))
        self.assertEqual(len(begun), 2)

    def test_a_second_copy_hands_its_link_over(self):
        sent = []
        with patch.dict(os.environ), patch.object(desktop, 'resolve_layout', return_value=self.layout), \
                patch.object(desktop.DesktopHost, 'claim', return_value=False), \
                patch.object(links, 'hand_over', lambda layout, link: sent.append(link) or True):
            self.assertEqual(commands.main(['--data', str(self.layout.data), links.FLAG, LINK]), 0)
        self.assertEqual(sent, [LINK])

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

    def test_the_bundle_names_the_same_kinds_of_links(self):
        text = (Path(__file__).parents[2] / 'packaging' / 'proxy-workbench-macos.spec').read_text()
        self.assertIn('link_handler.SCHEMES', text)
        self.assertEqual(launcher.OPEN_LINK, links.FLAG)


@unittest.skipUnless(sys.platform == 'darwin', 'Launch Services')
class Mac(unittest.TestCase):
    def test_nobody_has_started_this_process_with_a_link(self):
        code = ('import time\nfrom proxy_workbench.desktop import macos_events as e\nbegan = time.monotonic()\n'
                'print(e.launched_with(.4), time.monotonic() - began < 5)')
        done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=60,
                              cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(done.stdout.split(), ['None', 'True'], done.stderr[-800:])

    def test_reading_who_opens_a_link(self):
        self.assertEqual(links._macos_opener('proxy-workbench-nobody'), '')
        self.assertTrue(links._macos_opener('https'))
        done = subprocess.run([sys.executable, '-c', 'from proxy_workbench.desktop import link_handler as l, host as h, json\n'
                               'print(l.status(h.resolve_layout()))'.replace(', json', '')], capture_output=True, text=True, timeout=60,
                              cwd=Path(__file__).resolve().parents[2])
        self.assertIn("'reason': 'bundle'", done.stdout, done.stderr[-800:])


if __name__ == '__main__':
    unittest.main()
