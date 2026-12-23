"""A computer without a screen: the way in over SSH, the unit of systemd, the port for other devices, the container."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from proxy_workbench.gateway import container_health   # noqa: F401  (before the tests name another system)
from proxy_workbench.vpn import container as container_vpn   # noqa: F401  (before the tests name another system)
from proxy_workbench.proxies.own import history as personal_history   # noqa: F401  (before the tests name another system)
from proxy_workbench.unblock.terminal import cli
from proxy_workbench.unblock.connection import remote_access
from proxy_workbench.unblock.servers import unit as server_unit
from proxy_workbench.unblock.service import auto as service_auto, connection as service_connection
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service.service import Service


ROOT = Path(__file__).resolve().parents[3]
KEY = 'trojan://synthetic-key@server.example:443#Own'
PASSWORD = 'synthetic-password-1'
HOME = '192.168.1.7'
AWAY = '203.0.113.9'


class Proc:
    """`/proc` of a Linux computer, as far as it is read."""

    def __init__(self, folder):
        self.path = Path(folder)
        (self.path / 'net').mkdir()
        self.sockets = []
        self.listen()

    def listen(self, *rows):
        self.sockets += rows
        head = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n'
        for name, wide in (('tcp', False), ('tcp6', True)):
            (self.path / 'net' / name).write_text(head + ''.join(
                f'   0: {"0" * (32 if wide else 8)}:{port:04X} {"0" * 8}:0000 {state} 00000000:00000000 00:00000000 00000000 '
                f'    0        0 {inode} 1 0 100 0 0 10 0\n' for port, state, inode, six in self.sockets if six == wide))

    def process(self, number, name, parent, *, environ=None, sockets=()):
        folder = self.path / str(number)
        (folder / 'fd').mkdir(parents=True)
        (folder / 'comm').write_text(name + '\n')
        (folder / 'stat').write_text(f'{number} ({name}) S {parent} {number} 0 0')
        (folder / 'environ').write_bytes(b'\0'.join(f'{key}={value}'.encode() for key, value in (environ or {}).items()))
        for place, inode in enumerate(sockets):
            (folder / 'fd' / str(place)).symlink_to(f'socket:[{inode}]')


@unittest.skipUnless(os.name == 'posix', 'links to sockets')
class TheWayIn(unittest.TestCase):
    def setUp(self):
        self.proc = Proc(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(remote_access.os, 'getpid', lambda: 900))

    def answers(self, environ=None, chosen=(), platform='linux'):
        return remote_access.answers(chosen, environ or {}, platform=platform, proc=self.proc.path)

    def test_the_session_names_its_port(self):
        self.assertEqual(self.answers({'SSH_CONNECTION': f'{AWAY} 50123 198.51.100.20 2222'}), ([2222], None))
        self.assertEqual(self.answers({'SSH_CONNECTION': '2001:db9::7 50123 2001:db9::1 22'}, [443]), ([22, 443], None))
        self.assertEqual(self.answers(), ([], None))                # At the computer itself nothing is opened.

    def test_sudo_hides_the_session_and_the_processes_above_still_tell_it(self):
        self.proc.process(900, 'python3', 800)
        self.proc.process(800, 'sudo', 700)
        self.proc.process(700, 'ba) sh (x', 600, environ={'SSH_CONNECTION': f'{AWAY} 50123 198.51.100.20 2200'})
        self.proc.process(600, 'sshd', 1)
        self.assertEqual(self.answers(), ([2200], None))

    def test_a_listening_server_counts_without_any_session(self):
        """The service that starts with the system, or a terminal inside tmux."""
        self.proc.listen((22, '0A', 5001, False), (22, '0A', 5002, True), (8022, '0A', 5003, False),
                         (22, '01', 5004, False), (80, '0A', 5005, False))
        self.proc.process(500, 'sshd', 1, sockets=(5001, 5002, 5004))
        self.proc.process(501, 'dropbear', 1, sockets=(5003,))
        self.proc.process(502, 'nginx', 1, sockets=(5005,))
        self.assertEqual(self.answers(), ([22, 8022], None))

    def test_the_usual_port_counts_also_where_systemd_waits_in_the_place_of_sshd(self):
        self.proc.listen((22, '0A', 5001, True), (8080, '0A', 5002, False))
        self.proc.process(1, 'systemd', 0, sockets=(5001, 5002))
        self.assertEqual(self.answers(), ([22], None))

    def test_a_login_through_another_vpn_is_refused(self):
        """The packets of WireGuard or Tailscale themselves would not leave, whatever port of SSH stays open."""
        login = {'SSH_CONNECTION': '100.64.0.7 50123 100.64.0.1 22'}
        with mock.patch.object(remote_access, '_tunnelled', lambda address: str(address) == '100.64.0.1'):
            self.assertEqual(self.answers(login, [22]), ([], 'remote_login_tunnel'))
            self.assertEqual(self.answers({'SSH_CONNECTION': f'{AWAY} 50123 198.51.100.20 22'}), ([22], None))
        self.assertEqual(self.answers(login), ([22], None))
        for refusal, closed, refused in (('remote_login_tunnel', False, True), ('remote_login_lost', False, True),
                                         ('remote_port_unknown', False, False), ('remote_port_unknown', True, True)):
            with self.subTest(refusal=refusal, closed=closed), mock.patch.object(
                    remote_access, 'answers', lambda chosen: ([], refusal)):
                if refused:
                    with self.assertRaises(UnblockError) as caught:
                        remote_access.kept((), closed)
                    self.assertEqual(caught.exception.code, refusal)
                else:
                    self.assertEqual(remote_access.kept((), closed), [])

    def test_the_card_of_a_vpn_is_known_by_the_address_of_the_server(self):
        from proxy_workbench.unblock.connection import elevated
        for card, links, tunnel in (('wg0', {'eth0'}, True), ('tailscale0', {'eth0'}, True), ('eth0', {'eth0'}, False),
                                    # The line of a home provider is no VPN, and people who dial into this server are one.
                                    ('ppp0', {'ppp0'}, False), ('ppp0', {'eth0'}, True), (None, {'eth0'}, False)):
            with self.subTest(card=card, links=links), \
                    mock.patch.object(elevated, '_linux_link', lambda family, source: card), \
                    mock.patch.object(elevated, '_default_links', lambda family: links), \
                    mock.patch.object(Path, 'exists', lambda path: False), \
                    mock.patch.object(Path, 'read_text', lambda path, **more: 'INTERFACE=eth0\n'):
                self.assertIs(elevated.behind_tunnel('100.64.0.1'), tunnel)
        with mock.patch.object(elevated, '_linux_link', side_effect=OSError):
            self.assertFalse(elevated.behind_tunnel('fd00::1'))

    def test_an_unknown_port_is_a_refusal_and_not_a_guess(self):
        self.assertEqual(self.answers({'SSH_TTY': '/dev/pts/0'}), ([], 'remote_port_unknown'))
        self.assertEqual(self.answers({'SSH_CONNECTION': 'nonsense'}), ([], 'remote_port_unknown'))
        self.proc.process(900, 'python3', 600)
        self.proc.process(600, 'sshd', 1)
        self.assertEqual(self.answers(), ([], 'remote_port_unknown'))
        self.assertEqual(self.answers(chosen=[22]), ([22], None))

    def test_other_systems_cannot_tell_the_answers_apart(self):
        for client, code in ((AWAY, None), ('8.8.8.8', 'remote_login_lost'), (HOME, None)):
            with self.subTest(client=client):
                self.assertEqual(self.answers({'SSH_CONNECTION': f'{client} 50123 10.0.0.1 22'}, platform='darwin'), ([], code))
        self.assertEqual(self.answers({'SSH_TTY': 'x'}, platform='win32'), ([], 'remote_login_lost'))
        self.assertEqual(self.answers(chosen=[22], platform='darwin'), ([], 'remote_login_lost'))


@unittest.skipIf(os.name == 'nt', 'the commands of a Linux server')
class Commands(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(mock.patch.dict(os.environ, {'PROXY_WORKBENCH_LANG': 'en'}))
        self.enterContext(mock.patch.object(cli.sys, 'platform', 'linux'))
        self.enterContext(mock.patch.object(server_unit, 'user', lambda: None))
        self.ports, self.refusal, self.sent = [22], None, []
        self.enterContext(mock.patch.object(cli.remote_access, 'answers', lambda chosen: (
            sorted({*self.ports, *chosen}), self.refusal)))

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(['--data', str(self.data), *argv])
        return code, out.getvalue(), err.getvalue()

    def add(self):
        service = Service(self.data)
        try:
            self.assertTrue(service.act(dict(action='add', text=KEY))['ok'])
        finally:
            service.close()

    def test_a_terminal_that_would_be_lost_stops_the_kill_switch(self):
        self.add()
        self.ports, self.refusal = [], 'remote_port_unknown'
        with mock.patch.object(service_connection.Connection, 'start', side_effect=AssertionError('nothing may start')):
            code, _, err = self.run_cli('up', '--device', '--kill-switch')
        self.assertEqual(code, 1)
        self.assertIn('--open-port 22', err)

    def test_a_computer_without_ssh_says_that_nobody_gets_in(self):
        self.add()
        self.ports = []
        with mock.patch.object(service_connection.Connection, 'start', side_effect=UnblockError('no_nodes')), \
                mock.patch.object(Service, 'core', lambda self: dict(installed=True, download_bytes=1)):
            self.assertIn('nobody will get into this computer', self.run_cli('up', '--device', '--kill-switch')[2])
            self.assertNotIn('nobody will get', self.run_cli('up', '--device')[2])

    def test_a_change_from_the_page_keeps_the_way_in(self):
        """The page and other terminals send their wishes to the process that holds the connection."""
        self.add()
        service = Service(self.data)
        self.addCleanup(service.close)
        wish = dict(device=True, kill_switch=True)
        listen = dict(port=7890, password=PASSWORD)
        self.assertEqual(service_auto.reached(service, wish, None, None), dict(answer_ports=[22]))
        self.assertEqual([(row['code'], row['name']) for row in service._events], [('way_in_open', '22')])     # Never in silence.
        service._events.clear()
        self.assertEqual(service_auto.reached(service, dict(device=False, kill_switch=True), None, None), {})
        service.connection.session, service.connection.settings = object(), dict(answer_ports=[2222], listen=listen)
        try:
            self.assertEqual(service_auto.reached(service, wish, None, None), dict(answer_ports=[2222], listen=listen))
            self.assertEqual(service_auto.reached(service, wish, ['443'], None)['answer_ports'], [443])
            self.assertEqual(service_auto.reached(service, dict(wish, without_server=True, device=False), None, None), {})
        finally:
            service.connection.session = None
        self.assertEqual(list(service._events), [])
        self.ports, self.refusal = [], 'remote_port_unknown'
        with mock.patch.object(service_connection.Connection, 'begin', side_effect=AssertionError('nothing may start')):
            self.assertEqual(service.act(dict(action='start', **wish))['code'], 'remote_port_unknown')
            search = service.jobs.get(service.act(dict(action='auto.start', **wish))['job'])
            service.jobs.wait(search, 20)
        self.assertEqual((search.state, search.code), ('failed', 'remote_port_unknown'))

    def test_the_ports_reach_the_connection_and_are_said(self):
        self.add()

        def start(connection, settings, changes=None, pressed=None):
            self.sent.append((settings, changes, connection.options(settings)))
            raise UnblockError('no_nodes')
        with mock.patch.object(service_connection.Connection, 'start', start), \
                mock.patch.object(Service, 'core', lambda self: dict(installed=True, download_bytes=1)):
            code, _, err = self.run_cli('up', '--device', '--kill-switch', '--open-port', '443')
            self.run_cli('up', '--open-port', '443')
        self.assertEqual(code, 1)
        self.assertIn('stays open: port 22, 443. Its answers go past the VPN.', err)
        (settings, changes, options), (plain, _, plain_options) = self.sent
        self.assertEqual((settings['answer_ports'], changes), ([22, 443], None))
        self.assertEqual((options.answer_ports, options.tun), (('22', '443'), True))
        self.assertEqual((plain.get('answer_ports'), plain_options.answer_ports), (None, ()))

    def test_a_port_for_other_devices_needs_a_password_that_is_no_argument(self):
        self.add()
        with mock.patch.object(cli.sys, 'stdin', io.StringIO('')), mock.patch.dict(os.environ):
            os.environ.pop(cli.PASSWORD, None)
            code, _, err = self.run_cli('up', '--listen', '7890')
        self.assertEqual((code, '--password-file' in err), (1, True))
        secret = self.data / 'password'
        secret.write_text(PASSWORD + '\n')

        def start(connection, settings, changes=None, pressed=None):
            session = connection._service.session(settings)
            self.sent.append((session.port, session.credentials(), connection.options(settings).lan))
            raise UnblockError('no_nodes')
        with mock.patch.object(service_connection.Connection, 'start', start), \
                mock.patch.object(Service, 'core', lambda self: dict(installed=True, download_bytes=1)):
            code, out, err = self.run_cli('up', '--listen', '7890', '--password-file', str(secret))
        self.assertEqual(self.sent, [(7890, ('workbench', PASSWORD), True)])
        self.assertNotIn(PASSWORD, out + err + (self.data / 'unblock' / 'service.json').read_text('utf-8')
                         if (self.data / 'unblock' / 'service.json').exists() else out + err)

    def test_a_weak_password_or_port_is_refused(self):
        service = Service(self.data)
        self.addCleanup(service.close)
        off = dict(device=False, kill_switch=False)
        self.assertEqual(service_auto.reached(service, off, None, None), {})
        self.assertEqual(service_auto.reached(service, off, ['22'], dict(port=7890, password=PASSWORD)),
                         dict(answer_ports=[22], listen=dict(port=7890, password=PASSWORD)))
        for ports, listen, code in ((['x'], None, 'invalid_port'), (['0'], None, 'invalid_port'),
                                    (None, dict(port=7890), 'lan_needs_password'),
                                    (None, dict(port=7890, password='short'), 'weak_secret'),
                                    (None, dict(port=7890, password='with a space inside'), 'weak_secret'),
                                    (None, dict(port=70000, password=PASSWORD), 'invalid_port')):
            with self.subTest(code=code), self.assertRaises(UnblockError) as caught:
                service_auto.reached(service, off, ports, listen)
            self.assertEqual(caught.exception.code, code)

    def test_the_unit_repeats_what_was_tried_and_names_the_port(self):
        self.assertIn('unblock add', self.run_cli('service', '--device')[2])        # Nothing to connect through.
        self.add()
        with mock.patch.object(Path, 'cwd', lambda: Path('/root')):
            code, unit, notes = self.run_cli('service', '--device', '--kill-switch', '--must-open=site.example')
        self.assertEqual(code, 0)
        line = re.search('^ExecStart=(.*)$', unit, re.M)[1]
        self.assertTrue(line.endswith(
            f'-m proxy_workbench unblock --data {self.data} up --device --kill-switch --must-open site.example --open-port 22'), line)
        for row in ('Type=exec', 'Restart=on-failure', 'KillMode=process', 'SuccessExitStatus=130', 'WantedBy=multi-user.target',
                    f'WorkingDirectory={ROOT}', 'After=network-online.target'):
            self.assertIn(row + '\n', unit)
        self.assertNotIn('User=', unit)
        self.assertIn('works directly', unit)                       # What the kill switch of a service cannot promise.
        self.assertIn('--try-minutes 5', notes)
        self.assertNotIn('sudo proxy-workbench unblock up', notes)
        with mock.patch.dict(os.environ, SUDO_USER='admin'):        # Root has other keys than the person.
            self.assertIn("sudo proxy-workbench unblock up --device --site 'a b' ",
                          self.run_cli('service', '--device', '--site', 'a b')[2])
        self.assertIn('systemctl enable --now ' + server_unit.NAME, notes)
        self.assertEqual(json.loads(self.run_cli('service', '--json')[1])['name'], server_unit.NAME)
        with mock.patch.object(server_unit, 'user', lambda: 'admin'):
            self.assertIn('sudo', self.run_cli('service', '--device')[2])
            self.assertIn('User=admin\n', self.run_cli('service')[1])
        for refused in (('--listen', '7890'), ('--try-minutes', '5'), ('--open-port', '0'), ('--device', '--open-port', '70000')):
            self.assertEqual(self.run_cli('service', *refused)[:2], (1, ''))
        self.assertIn('1 to 65535', self.run_cli('up', '--device', '--open-port', '70000')[2])

    def test_words_of_a_unit_survive_systemd(self):
        with mock.patch.object(server_unit, 'program', lambda: (['/opt/My App/run'], None)):
            unit = server_unit.unit(['--site', 'a%b$c"d'], data='/var/lib/x', device=False, user='vpn')
        self.assertIn('KillMode=mixed\n', unit)
        self.assertIn('ExecStart="/opt/My App/run" unblock --data /var/lib/x up --site "a%%b$$c\\"d"\n', unit)
        self.assertEqual(server_unit.words(['--data=/x', '--json', '--archive', '/a b', '--mode=all']),
                         ['--archive', str(Path('/a b').resolve()), '--mode', 'all'])


class Container(unittest.TestCase):
    def test_what_the_environment_asks_for(self):
        base = {cli.PASSWORD: PASSWORD}
        up = ['up', '--install', '--no-system-proxy', '--kill-switch', '--listen', '7890']
        self.assertEqual(container_vpn.command(base, 1), up)
        self.assertEqual(container_vpn.command({**base, 'PW_VPN_STRANGERS': 'Yes'}, 0),
                         [*up, '--auto', '--agree', '--hide-address'])
        self.assertEqual(container_vpn.command({**base, 'PW_VPN_STRANGERS': 'yes'}, 1), up)     # Own ones first.
        for env, nodes in (({}, 1), (base, 0), ({**base, 'PW_VPN_STRANGERS': 'no'}, 0)):
            with self.assertRaises(ValueError):
                container_vpn.command(env, nodes)
        with self.assertRaises(ValueError) as caught:       # A silent subscription is no consent to strangers.
            container_vpn.command({**base, 'PW_VPN_KEY': 'https://site.example/sub', 'PW_VPN_STRANGERS': 'yes'}, 0)
        self.assertIn('PW_VPN_KEY', str(caught.exception))
        cli._parser().parse_args(up)

    def test_the_key_of_the_environment_is_saved_once(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for _ in range(2):
            self.assertEqual(container_vpn._prepare(data, {'PW_VPN_KEY': f'\n{KEY}\n'}), 1)
        with self.assertRaises(ValueError) as caught:
            container_vpn._prepare(data, {'PW_VPN_KEY': 'synthetic-rubbish'})
        self.assertNotIn('rubbish', str(caught.exception))

    def test_the_probe_asks_the_process_and_opens_no_site(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.assertFalse(container_health.vpn_ready(data))
        for phase, ready in (('connected', True), ('reconnecting', False), ('starting', False)):
            with mock.patch('proxy_workbench.unblock.service.service.ask', lambda *_, **more: dict(ok=True, session=dict(phase=phase))):
                self.assertIs(container_health.vpn_ready(data), ready)

    def test_the_image_starts_both_kinds_of_commands(self):
        text = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('ENTRYPOINT ["python", "-m", "proxy_workbench"]', text)
        self.assertRegex(text, r'(?m)^EXPOSE .*\b7890\b')
        self.assertEqual(container_vpn.PORT, 7890)
        for words in (['--version'], ['unblock', '--help'], ['preset', 'list', '--json']):
            found = subprocess.run([sys.executable, '-m', 'proxy_workbench', *words], cwd=ROOT, capture_output=True, timeout=60)
            self.assertEqual(found.returncode, 0, found.stderr)

    def test_ports_stay_on_this_computer_until_one_variable_says_otherwise(self):
        for name in ('compose.yml', 'compose.vpn.yml'):
            text = (ROOT / name).read_text(encoding='utf-8')
            ports = re.findall(r'^\s+- "(.*:\d+)"$', text, re.M)
            self.assertTrue(ports)
            for row in ports:
                self.assertTrue(row.startswith('${PW_BIND:-127.0.0.1}:'), row)
            self.assertIn('image: ${PW_IMAGE:-ghcr.io/davidvoitenko/proxy-workbench:latest}', text)
            self.assertIn('unencrypted', text)

    @unittest.skipUnless(shutil.which('docker-compose') or shutil.which('docker'), 'requires Compose')
    def test_compose_reads_the_file_of_the_vpn(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        compose = shutil.which('docker-compose')
        command = [compose] if compose else ['docker', 'compose']
        (home / 'empty').touch()

        def render(**env):
            return subprocess.run([*command, '--env-file', str(home / 'empty'), '-f', 'compose.vpn.yml', 'config', '--format', 'json'],
                                  cwd=ROOT, capture_output=True, text=True, timeout=60,
                                  env=dict(PATH=os.environ['PATH'], HOME=str(home), DOCKER_CONFIG=str(home), **env))
        if 'PROXY_WORKBENCH_VPN_PASSWORD' not in render().stderr:
            self.skipTest('Compose does not start here')
        for bind in (None, '192.168.1.10'):
            found = render(PROXY_WORKBENCH_VPN_PASSWORD=PASSWORD, PW_VPN_KEY=KEY, **({'PW_BIND': bind} if bind else {}))
            self.assertEqual(found.returncode, 0, found.stderr)
            service, = json.loads(found.stdout)['services'].values()
            port, = service['ports']
            self.assertEqual((port['host_ip'], port['target'], port['published']), (bind or '127.0.0.1', 7890, '7890'))
            self.assertEqual((service['read_only'], service['cap_drop'], service['user']), (True, ['ALL'], '10001:10001'))
            self.assertEqual(service['environment']['PW_VPN_STRANGERS'], '')


if __name__ == '__main__':
    unittest.main()
