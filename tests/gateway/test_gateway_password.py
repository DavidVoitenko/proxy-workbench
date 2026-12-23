"""The password of the rotating proxy stays the same between starts, and nobody else gets to see it."""
from contextlib import closing, redirect_stderr, redirect_stdout
import http.client
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench import __main__ as launcher
from proxy_workbench.desktop import host as desktop, commands as desktop_commands
from proxy_workbench.gateway import password as gateway_password
from proxy_workbench.web import app as gui
from proxy_workbench.workspace import records as workspace_records
from proxy_workbench.base.secrets import proxy_authorization
from tests.support import web_support as ws


class Case(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / gateway_password.FILENAME
        self.enterContext(mock.patch.dict(os.environ))
        os.environ.pop('PROXY_WORKBENCH_GATEWAY_TOKEN', None)


class SavedPassword(Case):
    def test_the_next_start_reads_it(self):
        password = gateway_password.load(self.home)
        self.assertRegex(password, r'\A[A-Za-z0-9_-]{32}\Z')
        self.assertEqual([gateway_password.load(self.home) for _ in range(2)], [password] * 2)
        self.assertNotEqual(gateway_password.renew(self.home), password)
        self.assertNotEqual(gateway_password.load(self.home), password)
        self.assertEqual([path.name for path in self.home.iterdir()], [gateway_password.FILENAME])

    def test_a_damaged_file_is_replaced(self):
        for text in ('', '{', '[]', 'null', '{"password": ""}', '{"password": 5}', '{"password": "a b"}', '[' * 1000):
            with self.subTest(text):
                self.path.write_text(text)
                self.path.chmod(0o600)
                password = gateway_password.load(self.home)
                self.assertEqual(json.loads(self.path.read_text()), {'password': password})

    @unittest.skipUnless(os.name == 'posix', 'file modes of POSIX')
    def test_only_the_owner_can_read_it(self):
        previous = os.umask(0)
        self.addCleanup(os.umask, previous)
        password = gateway_password.load(self.home)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        for mode in (0o640, 0o604, 0o622):
            with self.subTest(oct(mode)):
                self.path.chmod(mode)
                before, password = password, gateway_password.load(self.home)
                self.assertNotEqual(password, before)
                self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        other = self.home / 'other'
        self.path.rename(other)
        self.path.symlink_to(other)
        self.assertNotEqual(gateway_password.load(self.home), password)
        self.assertFalse(self.path.is_symlink())

    def test_a_full_disk_does_not_stop_the_start(self):
        with mock.patch.object(gateway_password.os, 'fsync', side_effect=OSError):
            self.assertRegex(gateway_password.load(self.home), r'\A[A-Za-z0-9_-]{32}\Z')
            self.assertRaises(OSError, gateway_password.renew, self.home)
        self.assertEqual(list(self.home.iterdir()), [])


class Application(Case):
    def start(self):
        fixture = ws.ServerFixture(self.home)
        self.addCleanup(fixture.close)
        fixture.app.gateway_bind = dict(host='127.0.0.1', port=0)
        return fixture

    def status(self, app, password):
        with closing(http.client.HTTPConnection('127.0.0.1', app.gateway.port, timeout=10)) as connection:
            connection.request('GET', '/status', headers={'Proxy-Authorization': proxy_authorization('workbench', password)})
            return connection.getresponse().status

    def test_a_program_needs_the_password_once(self):
        passwords = []
        for _ in range(2):
            fixture = ws.ServerFixture(self.home)
            try:
                fixture.app.gateway_bind = dict(host='127.0.0.1', port=0)
                passwords.append(fixture.client.post('/api/gateway/start', json={}).json()['password'])
                self.assertEqual(self.status(fixture.app, passwords[0]), 200)
                self.assertNotEqual(passwords[-1], fixture.app.token)
            finally:
                fixture.close()
        self.assertEqual(passwords[0], passwords[1])

    def test_a_new_password_ends_the_old_one_at_once(self):
        fixture = self.start()
        old = fixture.client.post('/api/gateway/start', json={}).json()['password']
        reply = fixture.client.post('/api/gateway/password', json={})
        self.assertEqual((reply.status_code, reply.json()), (200, {'renewed': True}))
        new = fixture.client.get('/api/state').json()['gateway']['password']
        self.assertNotEqual(new, old)
        self.assertEqual((self.status(fixture.app, old), self.status(fixture.app, new)), (407, 200))
        self.assertEqual(gateway_password.load(self.home), new)

    def test_a_stopped_gateway_stays_stopped(self):
        fixture = self.start()
        self.assertEqual(fixture.client.post('/api/gateway/password', json={}).status_code, 200)
        self.assertIsNone(fixture.app.gateway_state())
        self.assertEqual(fixture.app.gateway_token, gateway_password.load(self.home))

    def test_the_network_and_a_failed_write_keep_the_password(self):
        fixture, saved = self.start(), gateway_password.load(self.home)
        with mock.patch.object(fixture.app, 'gateway', SimpleNamespace(lan=True), create=True):
            self.assertEqual(fixture.client.post('/api/gateway/password', json={}).status_code, 400)
        with mock.patch.object(gateway_password.os, 'fsync', side_effect=OSError):
            self.assertEqual(fixture.client.post('/api/gateway/password', json={}).status_code, 400)
        self.assertEqual((fixture.app.gateway_token, gateway_password.load(self.home)), (saved, saved))

    def main(self, app, *arguments, serve=lambda: None):
        self.addCleanup(os.umask, os.umask(0o077))
        runner = SimpleNamespace(app=app, server_port=18888, serve_forever=serve, server_close=lambda: None)
        with mock.patch.object(gui, 'make_server', return_value=runner), mock.patch.object(app, 'close'), \
                redirect_stdout(io.StringIO()) as output:
            gui.main(['--data', str(self.home), '--no-browser', '--no-api', '--gateway-port', '0', *arguments])
        return output

    def test_the_network_never_gets_the_saved_password(self):
        fixture = self.start()
        with mock.patch.object(fixture.app, '_open_gateway', side_effect=ValueError) as opened, \
                mock.patch.object(fixture.app, '_gateway_addresses', return_value={'192.168.1.5': {}}):
            self.main(fixture.app, '--lan')
            self.main(fixture.app, '--lan', '--gateway-token', 'my-own-password')
        self.assertEqual([call.kwargs['password'] for call in opened.call_args_list], [None, 'my-own-password'])

    def test_a_given_password_wins_and_is_not_saved(self):
        fixture, saved = self.start(), gateway_password.load(self.home)
        output = self.main(fixture.app, '--gateway-token', 'my-own-password', serve=lambda: self.assertEqual(
            self.status(fixture.app, 'my-own-password'), 200))
        self.assertEqual(fixture.client.post('/api/gateway/password', json={}).status_code, 400)
        self.assertEqual(gateway_password.load(self.home), saved)
        self.assertNotIn('my-own-password', output.getvalue())

    def test_it_stays_out_of_reports_logs_and_exports(self):
        fixture, saved = self.start(), gateway_password.load(self.home)
        self.assertIn(saved, fixture.app.diagnostic_needles())
        with mock.patch.object(fixture.app, 'gateway_token', 'network'), \
                mock.patch.object(fixture.app, '_local_gateway_token', saved, create=True):
            self.assertIn(saved, fixture.app.diagnostic_needles())
            with self.assertRaises(ValueError):
                fixture.app._check_view_credentials([dict(name='list ' + saved, query={})])
        fixture.client.post('/api/gateway/start', json={}).raise_for_status()
        fixture.client.post('/api/diagnostics/bundle', json={'action': 'preview'})
        fixture.close()                                         # Windows lets nobody read the lock of an open application.
        self.assertEqual([path.name for path in self.home.rglob('*') if path.is_file() and saved.encode() in path.read_bytes()],
                         [gateway_password.FILENAME])
        self.assertEqual(workspace_records.classify_excluded_entry(gateway_password.FILENAME)['reason'],
                         'raw_secret_file_excluded')


class Command(Case):
    def call(self, running=None, answer=None, held=False):
        self.asked = mock.Mock(return_value=answer)
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.multiple(desktop, resolve_layout=lambda: SimpleNamespace(data=self.home), control_request=self.asked,
                                 read_instance=lambda layout: running, interface_holder=lambda layout: held), \
                redirect_stdout(output), redirect_stderr(errors):
            code = desktop_commands.main(['--new-gateway-password'])
        return code, output.getvalue(), errors.getvalue()

    def test_it_reaches_the_saved_password(self):
        self.assertEqual(launcher.resolve(['--new-gateway-password']), ('desktop', ['--new-gateway-password']))
        before = gateway_password.load(self.home)
        code, output, errors = self.call()
        after = gateway_password.load(self.home)
        self.assertEqual((code, errors), (0, ''))
        self.assertNotEqual(after, before)
        self.assertNotIn(after, output)

    def test_a_running_application_changes_it_itself(self):
        saved, running = gateway_password.load(self.home), SimpleNamespace(control='here', token='key')
        self.assertEqual(self.call(running, dict(ok=True))[0], 0)
        self.asked.assert_called_once_with('here', 'key', dict(action='gateway-password'))
        self.assertEqual(self.call(running, dict(ok=False, error='the reason')), (2, '', 'the reason\n'))
        self.assertEqual(self.call(held=True)[0], 2)
        self.assertEqual(gateway_password.load(self.home), saved)

    def test_the_desktop_host_answers_the_command(self):
        app = mock.Mock()
        host = SimpleNamespace(app=app, _quitting=False, layout=None, status=lambda: dict(ok=True))
        with mock.patch.object(desktop, 'journal') as journal:
            self.assertEqual(desktop.DesktopHost.handle(host, dict(action='gateway-password')), dict(ok=True))
            app.new_gateway_password.side_effect = ValueError('the reason')
            self.assertEqual(desktop.DesktopHost.handle(host, dict(action='gateway-password')),
                             dict(ok=False, error='the reason'))
        journal.assert_called_once_with(None, 'gateway.password')
        host.app = None
        self.assertFalse(desktop.DesktopHost.handle(host, dict(action='gateway-password'))['ok'])


if __name__ == '__main__':
    unittest.main()
