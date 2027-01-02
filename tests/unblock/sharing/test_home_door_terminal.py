"""`proxy-workbench unblock door`: the same service as the window, so both sides of one invitation fit together."""
import contextlib
import io
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import i18n
from proxy_workbench.unblock.service.service import Service
from proxy_workbench.unblock.servers import portmap
from proxy_workbench.unblock.sharing import door, friend
from proxy_workbench.unblock.terminal import cli, door as terminal
from tests.unblock.sharing.test_home_door import Wire
from tests.unblock.sharing.test_unblock_friend import FakeCore, FakePorts, Site, until


class Terminal(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.game, self.ports, self.homes = Site(), FakePorts(), []
        self.addCleanup(self.game.close)
        for name, value in dict(own_networks=lambda outside: (), _ORDINARY=(), tunnelled=lambda local: False,
                                local_address=lambda target: None).items():
            self.enterContext(patch.object(portmap, name, value))
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.enterContext(patch.object(Service, 'core', lambda service: dict(installed=True, download_bytes=0)))
        make = door.HomeDoor

        def home(data):
            self.homes.append(make(data, ports=self.ports, core=lambda data: FakeCore(), tick=.05))
            return self.homes[-1]
        self.enterContext(patch.object(door, 'HomeDoor', home))
        self.enterContext(patch.object(friend, '_start_core', lambda data: Wire(self.homes[0])))

    def run_it(self, folder, *args, hold=None, typed=''):
        """One command to its end. `hold` runs instead of the waiting for Ctrl+C."""
        out, error = io.StringIO(), io.StringIO()

        def wait(client, alive, stop, tick=None):
            self.assertTrue(alive(client.act('state')))
            hold(client)
            stop()
        with patch.object(terminal, 'hold', wait), patch('proxy_workbench.unblock.terminal.shared.hold', wait), \
                patch('sys.stdin', io.StringIO(typed)), contextlib.redirect_stdout(out), contextlib.redirect_stderr(error):
            code = cli.main(['door', *args, '--data', str(self.data / folder)])
        return code, out.getvalue(), error.getvalue()

    def test_an_invitation_of_one_terminal_opens_in_another(self):
        seen = {}

        def played(client):
            here = client.act('state')['tools']['visit']['ports'][0]['here']
            with socket.create_connection(('127.0.0.1', here), 5) as line:
                line.settimeout(5)
                line.sendall(b'hello')
                seen['heard'] = line.recv(10)
            until(lambda: self.homes[0].view()['connected'])
            seen['now'] = [(row['name'], row['connected']) for row in self.homes[0].view()['guests']]

        def opened(client):
            seen['code'] = json.loads(lines.getvalue())['invite']['code']
            seen['joined'] = self.run_it('guest', 'join', '--yes', '--json', typed='Hi!\n' + seen['code'] + '\n', hold=played)

        lines = io.StringIO()
        show = cli.Client.show

        def note(client, body, *rest):
            if client.data.name == 'home' and client.json:
                lines.write(json.dumps(body))
            return show(client, body, *rest)
        with patch.object(cli.Client, 'show', note):
            code, _, error = self.run_it('home', 'open', 'minecraft_java', '--port', str(self.game.port), '--name', 'Anna', '--yes', '--json',
                                         hold=opened)
        self.assertEqual((code, error), (0, ''))
        self.assertEqual(seen['joined'][0], 0, seen['joined'])
        self.assertTrue(json.loads(seen['joined'][1])['reached'])
        self.assertEqual((seen['heard'], seen['now']), (b'hello', [('Anna', True)]))
        self.assertEqual(self.ports.mappings, [])                   # Ctrl+C has closed the door.
        code, out, _ = self.run_it('home', 'status')
        self.assertEqual(code, 0)
        self.assertIn('The access is closed.', out)
        self.assertIn('Anna', out)

    def test_nothing_opens_without_a_yes(self):
        code, out, error = self.run_it('home', 'open', 'desktop')
        self.assertNotEqual(code, 0)
        self.assertIn('The router opens a port', out)
        self.assertEqual(self.ports.log, [])
        code, _, error = self.run_it('guest', 'join', '--yes', typed='PWDOOR1-short')
        self.assertNotEqual(code, 0)
        self.assertIn('not a whole invitation', error)


if __name__ == '__main__':
    unittest.main()
