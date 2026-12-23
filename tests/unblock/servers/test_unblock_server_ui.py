"""The key of a rented server is made by the page: nobody has to type two commands into a terminal."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from proxy_workbench.unblock.servers.entry_wizard import add_key
from proxy_workbench.unblock.service.service import Service
from tests.unblock.servers.test_unblock_ui import Desktop as Browser


LINE = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPJ0Xk7cXb2m0wq7Q0q4l0Yh2nUe5z1mJxTq3c9pLs8d proxy-workbench'
COMMAND = add_key(LINE)


class KeyPage(Browser):
    """The tests of the base class run in their own module."""

    def test_the_page_makes_the_key_and_says_where_it_goes(self):
        from playwright.sync_api import expect
        self.stub.replies['server.create_key'] = dict(ok=True, path='/data/unblock/server-ssh', public=LINE, command=COMMAND)
        self.open()
        own = self.section('own')
        lines = own.locator('#ob-server-key-lines')
        expect(lines).to_be_hidden()
        own.locator('#ob-server-key').click()
        expect(lines).to_be_visible()
        self.assertEqual(own.locator('#ob-own-identity').input_value(), '/data/unblock/server-ssh')
        self.assertEqual((own.locator('#ob-server-key-line').text_content(), own.locator('#ob-server-key-command').text_content()),
                         (LINE, COMMAND))
        self.assertEqual(own.locator('input[type=password]').count(), 0)
        if folder := os.environ.get('PROXY_WORKBENCH_PICTURES'):
            for language in ('en', 'ru'):
                self.page.set_viewport_size(dict(width=1440, height=1000))
                self.page.evaluate('scrollTo(0, 0)')
                self.page.locator('#lang-toggle').click()
                self.page.locator(f'.lang-menu-item[data-code={language}]').click()
                for width in (1440, 390):
                    self.page.set_viewport_size(dict(width=width, height=1000))
                    own.scroll_into_view_if_needed()
                    self.page.wait_for_timeout(500)
                    own.screenshot(path=str(Path(folder) / f'own-key-{language}-{width}.png'))
        for width in (1440, 390):
            self.page.set_viewport_size(dict(width=width, height=1000))
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

    def test_the_page_tells_what_the_kill_switch_leaves_open_and_why_it_refuses(self):
        from playwright.sync_api import expect
        self.stub.state['events'] = [dict(at=1790000400, code='way_in_open', name='22')]
        self.stub.replies['server.create_key'] = dict(ok=False, code='remote_login_tunnel')     # Any request: the words are shared.
        self.open()
        expect(self.section('log').locator('#ob-log-list li')).to_contain_text('Its answers go past the VPN · \u206822')
        own = self.section('own')
        own.locator('#ob-server-key').click()
        expect(own.locator('#ob-own-message')).to_contain_text('unblock up --device')
        expect(own.locator('#ob-server-key-lines')).to_be_hidden()
        if folder := os.environ.get('PROXY_WORKBENCH_PICTURES'):
            for language in ('en', 'ru'):
                self.page.set_viewport_size(dict(width=1440, height=1000))
                self.page.evaluate('scrollTo(0, 0)')
                self.page.locator('#lang-toggle').click()
                self.page.locator(f'.lang-menu-item[data-code={language}]').click()
                for width in (1440, 390):
                    self.page.set_viewport_size(dict(width=width, height=1000))
                    for name in ('own-message', 'log'):
                        self.page.locator(f'#ob-{name}').screenshot(path=str(Path(folder) / f'way-in-{name}-{language}-{width}.png'))


for _name in [name for name in dir(Browser) if name.startswith('test_')]:
    setattr(KeyPage, _name, None)
del Browser


class KeyOfTheServer(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix', 'the shell of a server')
    def test_the_command_keeps_a_key_whose_line_has_no_end(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for before, wanted in ((None, [LINE]), ('ssh-ed25519 OLD somebody', ['ssh-ed25519 OLD somebody', LINE])):
            file = home / '.ssh' / 'authorized_keys'
            if before:
                file.write_text(before, 'utf-8')
            subprocess.run(['/bin/sh', '-c', COMMAND], env=dict(HOME=str(home), PATH=os.environ['PATH']), check=True, timeout=20)
            self.assertEqual([row for row in file.read_text('utf-8').splitlines() if row], wanted)
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)

    def test_the_key_is_made_once_and_only_its_public_half_is_told(self):
        service = Service(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(service.close)
        first, again = (service.act(dict(action='server.create_key')) for _ in range(2))
        self.assertEqual(first, again)
        path = Path(first['path'])
        self.assertEqual((first['ok'], path.name), (True, 'server-ssh'))
        self.assertRegex(first['public'], r'^ssh-ed25519 [A-Za-z0-9+/=]+ proxy-workbench$')
        self.assertIn(first['public'], first['command'])
        self.assertNotIn('PRIVATE', str(first))
        if os.name == 'posix':
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with mock.patch('proxy_workbench.unblock.servers.entry_wizard.os.replace', side_effect=OSError):
            path.unlink()
            self.assertEqual(service.act(dict(action='server.create_key'))['code'], 'identity_unavailable')


if __name__ == '__main__':
    unittest.main()
