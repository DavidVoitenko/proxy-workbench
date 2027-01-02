"""Programs that go past the VPN are named, and nothing else about them is told."""
from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.service import service
from proxy_workbench.unblock.service.checkup import outside
from proxy_workbench.unblock.service.checkup.outside import Open

CHAT, MAIL = '/opt/chat/chat', '/opt/mail/mail'
SITE = '93.184.216.34'


def names(rows, **more):
    return [row['name'] for row in outside.past(rows, **more)]


class PastTests(unittest.TestCase):
    def test_only_the_program_past_the_port_is_named(self):
        rows = [Open(1, MAIL, '127.0.0.1', '127.0.0.1', 8899), Open(2, CHAT, '192.168.1.7', SITE, 443)]
        found = outside.past(rows, port=8899)
        self.assertEqual(found, [dict(name='chat', path=CHAT, rule=None)])

    def test_neighbours_and_other_programs_of_this_computer_are_no_internet(self):
        rows = [Open(1, CHAT, '127.0.0.1', '127.0.0.1', 5432), Open(1, CHAT, '192.168.1.7', '192.168.1.20', 631),
                Open(1, CHAT, 'fe80::1%en0', 'fe80::2%en0', 5353), Open(1, CHAT, '::1', '::1', 80)]
        self.assertEqual(names(rows, port=8899), [])

    def test_behind_the_card_everything_goes_to_the_server(self):
        rows = [Open(1, CHAT, '198.18.0.1', SITE, 443), Open(1, CHAT, 'fdfe:dcba:9876::1', '2606:4700::1', 443),
                Open(2, MAIL, '::ffff:198.18.0.1', '::ffff:198.18.0.77', 443)]
        self.assertEqual(names(rows, device=True), [])
        self.assertEqual(names([Open(3, CHAT, '192.168.1.7', SITE, 443)], device=True), ['chat'], 'it has chosen the real card')

    def test_the_rules_of_the_person_work_behind_the_card(self):
        rows = [Open(1, CHAT, '198.18.0.1', SITE, 443), Open(2, MAIL, '198.18.0.1', SITE, 443)]
        self.assertEqual(outside.past(rows, device=True, direct=(CHAT,)), [dict(name='chat', path=CHAT, rule='remove')])
        self.assertEqual(outside.past(rows, device=True, only=(CHAT,)), [dict(name='mail', path=MAIL, rule='add')])

    def test_a_program_is_named_once_and_by_its_usual_name(self):
        rows = [Open(1, '/Applications/Google Chrome.app/Contents/Frameworks/Helper.app/Contents/MacOS/Helper', '10.0.0.2', SITE, 443),
                Open(2, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '10.0.0.2', SITE, 80),
                Open(3, r'C:\Program Files\Chat\Chat.exe', '10.0.0.2', SITE, 443),
                Open(4, '/System/Library/Frameworks/WebKit.framework/Versions/A/XPCServices/com.apple.WebKit.Networking.xpc/'
                        'Contents/MacOS/com.apple.WebKit.Networking', '10.0.0.2', SITE, 443), Open(5, '', '10.0.0.2', SITE, 443)]
        found = outside.past(rows)
        self.assertEqual([row['name'] for row in found], ['Chat', 'Google Chrome', 'Safari (WebKit)'])
        self.assertEqual(found[1]['path'], '/Applications/Google Chrome.app', 'the rule of the person names the bundle')


class SystemTests(unittest.TestCase):
    @unittest.skipUnless(hasattr(os, 'getuid'), 'a folder of Linux cannot be made here')
    def test_linux(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            (proc / 'net').mkdir()
            head = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n'
            tail = ' 00000000:00000000 00:00000000 00000000  1000        0 '
            (proc / 'net/tcp').write_text(head + '   0: 0701A8C0:C351 22D8B85D:01BB 01' + tail + '111 1\n'
                                          '   1: 00000000:0050 00000000:0000 0A' + tail + '222 1\n'
                                          '   2: 0701A8C0:C352 22D8B85D:01BB 06' + tail + '333 1\n')
            (proc / 'net/udp6').write_text(head + '   0: 000080FE00000000FF005450B6AD1DFE:C351 00470626000000000000000011110000:01BB 01'
                                           + tail + '444 1\n')
            (proc / '77/fd').mkdir(parents=True)
            (proc / '77/exe').symlink_to(CHAT + ' (deleted)')
            for number, inode in enumerate((111, 222, 333, 444)):
                (proc / f'77/fd/{number}').symlink_to(f'socket:[{inode}]')
            self.assertEqual(sorted(outside._linux(proc, os.getuid()), key=lambda row: ':' in row.there), [
                Open(77, CHAT, '192.168.1.7', SITE, 443), Open(77, CHAT, 'fe80::5054:ff:fe1d:adb6', '2606:4700::1111', 443)])
            self.assertEqual([*outside._linux(proc, os.getuid() + 1)], [], 'the programs of somebody else')

    def test_macos(self):
        text = 'p41\nf12\nn192.168.1.5:55000->93.184.216.34:443\nn*:5353\nf13\nn[2001:db8::5]:55001->[2606:4700::1111]:443\n' \
               'p42\nf3\nn127.0.0.1:55002->127.0.0.1:8899\n'
        self.assertEqual([*outside._mac_rows(text, {41: CHAT, 42: MAIL}.get)], [
            Open(41, CHAT, '192.168.1.5', SITE, 443), Open(41, CHAT, '2001:db8::5', '2606:4700::1111', 443),
            Open(42, MAIL, '127.0.0.1', '127.0.0.1', 8899)])

    def test_this_very_system_tells_about_a_program_of_this_account(self):
        """Another program opens a connection, and the reader of this system finds it with its file and both ends."""
        with socket.create_server(('127.0.0.1', 0)) as waiting:
            port = waiting.getsockname()[1]
            child = subprocess.Popen([sys.executable, '-I', '-S', '-c', 'import socket,sys;'
                                      f's=socket.create_connection(("127.0.0.1",{port}));print(1,flush=True);sys.stdin.read()'],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                child.stdout.readline()
                found = [row for row in outside.read() if row.port == port]
            finally:
                child.communicate()
        self.assertEqual([(row.pid, row.here, row.there) for row in found], [(child.pid, '127.0.0.1', '127.0.0.1')])
        self.assertTrue(os.path.isabs(found[0].path) and found[0].path.lower().find('python') > 0, 'no file of the program')


class ActionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.found = service.Service(Path(folder.name)).open()
        self.addCleanup(self.found.close)

    def ask(self, rows, **view):
        connection = self.found.connection
        core = SimpleNamespace(pid=900)
        connection.session = SimpleNamespace(loaded=SimpleNamespace(apps=(), direct_apps=()), _core=core)
        self.addCleanup(setattr, connection, 'session', None)
        with mock.patch.object(connection, 'view', lambda: dict(dict(phase='connected', port=8899), **view)), \
                mock.patch.object(connection, 'captured', lambda: False), mock.patch.object(outside, 'read', lambda: rows):
            return self.found.act(dict(action='outside.check'))

    def test_the_answer_goes_to_whoever_asks_and_nowhere_else(self):
        def files():
            return {path: (path.stat().st_size, path.stat().st_mtime_ns) for path in self.found.folder.rglob('*') if path.is_file()}
        before = files()
        reply = self.ask([Open(2, CHAT, '192.168.1.7', SITE, 443)])
        self.assertEqual((reply['ok'], reply['on'], [row['name'] for row in reply['programs']]), (True, True, ['chat']))
        self.assertNotIn(SITE, repr(reply))
        state = repr(self.found.jobs.rows())
        self.assertIn('outside.check', state)
        self.assertNotIn('chat', state, 'the list of finished jobs keeps what was seen')
        self.assertEqual(files(), before)

    def test_this_application_and_its_helpers_are_left_out(self):
        helper = self.found.data / 'vpn-core' / 'tool'
        reply = self.ask([Open(os.getpid(), CHAT, '192.168.1.7', SITE, 443), Open(900, MAIL, '192.168.1.7', SITE, 443),
                          Open(5, str(helper), '192.168.1.7', SITE, 443),
                          Open(6, '/Library/Application Support/proxy-workbench-device/run-1/core', '192.168.1.7', SITE, 443)])
        self.assertEqual(reply['programs'], [])

    def test_without_a_connection_nothing_is_read(self):
        with mock.patch.object(outside, 'read') as read:
            reply = self.found.act(dict(action='outside.check'))
        self.assertEqual((reply['on'], reply['programs']), (False, []))
        read.assert_not_called()

    def test_a_system_that_does_not_answer_is_no_empty_list(self):
        def silent():
            raise OSError
        with mock.patch.object(outside, '_linux', silent), mock.patch.object(outside, '_mac', silent), \
                mock.patch.object(outside, '_windows', silent):
            read = outside.read
            self.assertRaises(OSError, read)
        connection = self.found.connection
        connection.session = SimpleNamespace(loaded=None, _core=None)
        self.addCleanup(setattr, connection, 'session', None)
        with mock.patch.object(connection, 'view', lambda: dict(phase='connected', port=1)), \
                mock.patch.object(connection, 'captured', lambda: False), mock.patch.object(outside, 'read', silent):
            self.assertEqual(self.found.act(dict(action='outside.check'))['code'], 'check_failed')


if __name__ == '__main__':
    unittest.main()
