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

from proxy_workbench.base.held import patiently
from proxy_workbench.gateway import container_health   # noqa: F401  (before the tests name another system)
from proxy_workbench.vpn import container as container_vpn   # noqa: F401  (before the tests name another system)
from proxy_workbench.proxies.own import history as personal_history   # noqa: F401  (before the tests name another system)
from proxy_workbench.unblock.terminal import cli
from proxy_workbench.unblock.connection import controller, remote_access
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

    def test_up_listen_reaches_begin_with_and_without_tun_and_for_container(self):
        """Real CLI path `up --listen` through actions.start -> Connection.start -> Connection.prepare -> profile.build -> Connection.begin."""
        from proxy_workbench.vpn import container
        self.add()
        secret = self.data / 'password'
        secret.write_text(PASSWORD + '\n')
        begun = []

        def fake_begin(connection, settings):
            begun.append((settings, connection.options(settings)))
            raise UnblockError('no_nodes')

        with mock.patch.object(service_connection.Connection, 'begin', fake_begin), \
                mock.patch.object(service_connection.Connection, 'check_apps', lambda *_: None), \
                mock.patch.object(Service, 'core', lambda self: dict(installed=True, download_bytes=1)):
            self.run_cli('up', '--listen', '7890', '--password-file', str(secret))
            self.run_cli('up', '--device', '--listen', '7890', '--password-file', str(secret))
            env = {cli.PASSWORD: PASSWORD, 'PW_VPN_KEY': 'vless://x'}
            words = [word for word in container.command(env, ['node']) if word != '--install']
            self.run_cli(*words, '--password-file', str(secret))
        self.assertEqual(len(begun), 3)
        for (settings, options), expected_tun, expected_port in zip(begun, (False, True, False), (7890, 7890, container.PORT)):
            self.assertEqual(settings['listen'], dict(port=expected_port, password=PASSWORD))
            self.assertTrue(options.lan)
            self.assertEqual(options.tun, expected_tun)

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
    def test_the_core_starts_where_docker_lets_programs_start(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        left = home / 'run' / 'pwb-wg-old'
        left.mkdir(parents=True)
        self.addCleanup(setattr, tempfile, 'tempdir', tempfile.tempdir)
        with mock.patch.dict(os.environ), mock.patch.object(os, 'ST_NOEXEC', 8, create=True):
            for flag, folder in ((0, tempfile.gettempdir()), (8, str(home / 'run'))):
                with self.subTest(noexec=bool(flag)), \
                        mock.patch.object(os, 'statvfs', return_value=self.place(1 << 30, flag), create=True):
                    container_vpn.working_folder(home)
                    self.assertEqual(tempfile.gettempdir(), folder)
                    self.assertFalse(left.exists())
            self.assertEqual(os.environ['TMPDIR'], str(home / 'run'))

    @staticmethod
    def place(free, flag=0):
        return mock.Mock(f_flag=flag, f_bavail=free // 4096, f_frsize=4096)

    def test_a_temporary_folder_that_is_too_small_for_the_core_is_left_for_the_volume(self):
        """The compose file of a home server stays as it is, while the core in the image grows."""
        usual, home = tempfile.gettempdir(), Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(setattr, tempfile, 'tempdir', tempfile.tempdir)
        mib = 1 << 20
        with mock.patch.dict(os.environ), mock.patch.object(container_vpn, 'core_room', return_value=195 * mib):
            for name, temporary, volume, folder in (
                    ('the limit of older compose files', 64 * mib, 4096 * mib, str(home / 'run')),
                    ('enough', 256 * mib, 4096 * mib, usual), ('the volume has even less', 64 * mib, 32 * mib, usual)):
                tempfile.tempdir = usual
                with self.subTest(name), mock.patch.object(os, 'statvfs', create=True, side_effect=lambda path: self.place(
                        volume if Path(path) == home else temporary)):
                    container_vpn.working_folder(home)
                    self.assertEqual(tempfile.gettempdir(), folder)

    def test_every_compose_file_has_room_for_the_pinned_core(self):
        found = 0
        for path in (ROOT / 'compose.vpn.yml', ROOT / 'compose.gateway.yml', *(ROOT / 'examples').rglob('compose*.y*ml')):
            text = path.read_text(encoding='utf-8')
            if 'proxy_workbench.container_vpn' not in text:
                continue
            found += 1
            size = int(re.search(r'- /tmp:rw,exec,nosuid,nodev,size=(\d+)m\n', text)[1]) << 20
            for target in ('linux-amd64', 'linux-arm64'):
                with self.subTest(path.name, target=target), \
                        mock.patch.object(container_vpn.distribution, '_target', return_value=target):
                    self.assertGreater(container_vpn.core_room(), 0)
                    self.assertGreaterEqual(size, container_vpn.core_room())
        self.assertEqual(found, 3)

    def test_a_full_temporary_folder_has_its_own_name_in_the_log(self):
        full = OSError(28, 'No space left on device')
        with mock.patch.object(controller.vpn_distribution, 'resolve_pinned', side_effect=full), \
                self.assertRaises(UnblockError) as caught, controller.Cores(Path('/synthetic')):
            pass
        self.assertEqual(caught.exception.code, 'disk_full')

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

    def test_gateway_settings_validation_and_sensitive_reuse(self):
        from proxy_workbench.vpn import sensitive
        self.assertEqual(container_vpn.mode_of({}), 'proxy')
        self.assertEqual(container_vpn.mode_of({'PW_VPN_MODE': 'proxy'}), 'proxy')
        self.assertEqual(container_vpn.mode_of({'PW_VPN_MODE': 'gateway'}), 'gateway')
        with self.assertRaises(ValueError):
            container_vpn.mode_of({'PW_VPN_MODE': 'router'})
        gs = container_vpn.gateway_settings({
            'PW_VPN_MODE': 'gateway',
            'PW_VPN_DEVICES': '192.168.1.50, 10.0.0.0/24',
            'PW_VPN_DIRECT_DEVICES': '192.168.1.70',
            'PW_VPN_UDP': 'yes',
            'PW_VPN_HIDE_ADDRESS': 'yes',
            'PW_VPN_DNS': 'udp://192.168.1.1:53',
            'PW_VPN_TEST_URL': 'http://192.168.1.1/generate_24',
        })
        self.assertEqual(gs['when_down'], 'closed')
        self.assertEqual(gs['devices'], ('192.168.1.50/32', '10.0.0.0/24'))
        self.assertEqual(gs['direct_devices'], ('192.168.1.70/32',))
        self.assertTrue(gs['udp'] and gs['hide_address'])
        self.assertEqual(container_vpn.gateway_settings({'PW_VPN_MODE': 'gateway', 'PW_VPN_WHEN_DOWN': 'direct'})['when_down'], 'direct')
        self.assertEqual(container_vpn.gateway_settings({'PW_VPN_MODE': 'gateway', 'PW_NET_DRIVER': 'macvlan'})['when_down'], 'closed')
        for bad in (
            {'PW_VPN_MODE': 'gateway', 'PW_NET_DRIVER': 'ipvlan'},
            {'PW_VPN_MODE': 'gateway', 'PW_NET_DRIVER': 'bridge'},
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_WHEN_DOWN': 'maybe'},
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_DEVICES': '8.8.8.8'},
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_DIRECT_DEVICES': '203.0.113.5'},
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_DNS': 'not-dns'},
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_TEST_URL': 'ftp://example.com'},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                container_vpn.gateway_settings(bad)
        self.assertEqual(container_vpn.stranger_direct_domains(),
                         (*sensitive._GROUPS['finance'], *sensitive._GROUPS['government'], *sensitive.SELLERS))

    def test_steps_page_prints_real_numbers_and_all_devices(self):
        env = {'PW_NET_ADDRESS': '192.168.50.250', 'PW_NET_SUBNET': '192.168.50.0/24', 'PW_NET_ROUTER': '192.168.50.1'}
        for lang, title, expected in (
            ('en', 'VPN for the whole home: console, TV, iPhone', (
                'PlayStation 5', 'PlayStation 4', 'Options button', 'Advanced Settings',
                'Use Wi-Fi or Use a LAN Cable', 'Custom', 'IPv6', 'adapter properties',
            )),
            ('ru', 'VPN на весь дом: приставка, телевизор, iPhone', (
                'PlayStation 5', 'PlayStation 4', 'кнопка Options', 'Расширенные настройки',
                'Использовать Wi-Fi или Использовать кабель LAN', 'Специальный',
                'Системные настройки → Интернет → Интернет-настройки', 'IPv6', 'свойствах адаптера',
            )),
        ):
            with mock.patch('proxy_workbench.base.i18n.LANG', lang):
                out = io.StringIO()
                with redirect_stdout(out):
                    rc = container_vpn.main(env, ['steps'])
                text = out.getvalue()
                self.assertEqual(rc, 0)
                self.assertIn(title, text)
                for marker in ('192.168.50.250', '255.255.255.0', '24', '192.168.50.100',
                               'Xbox', 'Switch', 'Apple TV', 'iPhone', 'Android', 'Windows', *expected):
                    self.assertIn(marker, text)
                self.assertNotIn('Another free one', text)
                self.assertNotIn('Другой свободный', text)
                self.assertNotIn(KEY, text)

    def test_gateway_runtime_banks_udp_and_human_logs(self):
        from types import SimpleNamespace
        from proxy_workbench.unblock.nodes import profile
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        calls_recorded = []
        cleared = []

        def run_case(env, own_nodes, states, calls_job_outcome=None, retry_pauses=(5, 10, 20, 40, 60)):
            calls_recorded.clear()
            cleared.clear()
            stop = container_vpn.threading.Event()
            idx = [0]
            udp_job = SimpleNamespace(state='done', code=None)
            if calls_job_outcome == 'no_calls_server':
                udp_job.state, udp_job.code = 'failed', 'no_calls_server'

            class FakeService:
                def __init__(self, _data, extra=None, control=False):
                    calls_recorded.append(('init', extra, control))
                    self.jobs = SimpleNamespace(get=lambda _id: udp_job, wait=lambda *_: True)
                    self.started = False

                def act(self, payload):
                    calls_recorded.append(('act', payload))
                    action = payload['action']
                    if action in ('start', 'auto.start'):
                        self.started = True
                        return {'ok': True}
                    if action == 'state':
                        if not self.started:
                            return dict(ok=True, core=dict(installed=True))
                        st = states[min(idx[0], len(states) - 1)]
                        idx[0] += 1
                        if idx[0] >= len(states):
                            stop.set()
                        return st
                    if action == 'calls.server':
                        return {'ok': True, 'job': 'j1'}
                    return {'ok': True}

                def close(self):
                    calls_recorded.append(('close',))

            class FakeWall:
                def clear(self):
                    cleared.append(1)

            buf = io.StringIO()

            def fake_prepare(_data, _env):
                calls_recorded.append(('prepare',))
                return own_nodes

            with mock.patch.object(container_vpn, '_prepare', side_effect=fake_prepare), \
                    mock.patch('proxy_workbench.base.i18n.LANG', 'en'), \
                    redirect_stdout(buf):
                rc = container_vpn._run_gateway(
                    data, env, service_factory=FakeService,
                    wall_factory=lambda when_down, sources: (calls_recorded.append(('wall', when_down, sources)) or FakeWall()),
                    stop_event=stop, poll_interval=0, retry_pauses=retry_pauses,
                )
            return rc, buf.getvalue()

        connected = dict(
            ok=True, core=dict(installed=True),
            session=dict(phase='connected', current=dict(id='n1', name='secret.example:443')),
            nodes=[dict(id='n1', country='DE')],
            truth=dict(calls='blocked'),
        )
        changed = dict(
            ok=True, core=dict(installed=True),
            session=dict(phase='connected', current=dict(id='n2', name='other.example:443')),
            nodes=[dict(id='n2', country='NL')],
            truth=dict(calls='pass'),
        )
        down = dict(ok=True, core=dict(installed=True), session=dict(phase='reconnecting', current=None), nodes=[], truth={})
        blocked = dict(ok=True, core=dict(installed=True), session=dict(phase='blocked', current=None), nodes=[], truth={})
        stopped_state = dict(ok=True, core=dict(installed=True), session=dict(phase='stopped', current=None),
                             auto=dict(running=False), nodes=[], truth={})

        # Strangers without hide_address: banks/state services go direct; UDP warning logged once; wall never cleared.
        rc, log = run_case(
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_STRANGERS': 'yes', 'PW_VPN_UDP': 'yes'},
            0, [connected, connected, changed, down, blocked], calls_job_outcome='no_calls_server',
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(cleared), 0)
        self.assertIn('cable', log)
        self.assertIn('macvlan', log)
        order = [item[0] for item in calls_recorded if item[0] in ('wall', 'prepare')]
        self.assertEqual(order, ['wall', 'prepare'])
        saved = [p for kind, *rest in calls_recorded if kind == 'act' for p in rest if p['action'] == 'save_options'][0]
        self.assertEqual(saved['mode'], 'except')
        self.assertIn('sberbank.ru', saved['direct_domains'])
        self.assertIn('gosuslugi.ru', saved['direct_domains'])
        self.assertIn('Connected to DE', log)
        self.assertIn('Server changed: NL', log)
        self.assertEqual(log.count('No working server. Device traffic is blocked.'), 1)
        self.assertEqual(log.count('No server with UDP was found, but regular TCP connections still work.'), 1)
        self.assertNotIn('secret.example', log)
        self.assertNotIn('other.example', log)

        # Wall is loaded BEFORE _prepare even when _prepare finds no server.
        calls_recorded.clear()
        with mock.patch.object(container_vpn, '_prepare', side_effect=lambda *_: (calls_recorded.append(('prepare',)) or 0)), \
                mock.patch('proxy_workbench.base.i18n.LANG', 'en'), \
                redirect_stdout(io.StringIO()):
            with self.assertRaises(ValueError):
                container_vpn._run_gateway(
                    data, {'PW_VPN_MODE': 'gateway', 'PW_VPN_KEY': KEY},
                    wall_factory=lambda wd, src: calls_recorded.append(('wall', wd, src)),
                )
        self.assertEqual([item[0] for item in calls_recorded], ['wall', 'prepare'])

        # Wall is loaded even when settings are wrong (e.g. public IP in PW_VPN_DEVICES).
        calls_recorded.clear()
        with mock.patch('proxy_workbench.base.i18n.LANG', 'en'), redirect_stdout(io.StringIO()):
            with self.assertRaises(ValueError):
                container_vpn._run_gateway(
                    data, {'PW_VPN_MODE': 'gateway', 'PW_VPN_DEVICES': '8.8.8.8'},
                    wall_factory=lambda wd, src: calls_recorded.append(('wall', wd, src)),
                )
        self.assertEqual([item[0] for item in calls_recorded], ['wall'])
        self.assertEqual(calls_recorded[0], ('wall', 'closed', ()))

        # PW_VPN_DIRECT_DEVICES alone must NOT lock out the rest of the home network.
        rc, _ = run_case(
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_KEY': KEY, 'PW_VPN_DIRECT_DEVICES': '192.168.1.70'},
            1, [connected],
        )
        self.assertEqual(rc, 0)
        wall_call = next(item for item in calls_recorded if item[0] == 'wall')
        self.assertEqual(wall_call[2], profile.PRIVATE_UNICAST)

        # Strangers WITH hide_address: mode stays 'all', no direct domains.
        rc, _ = run_case(
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_STRANGERS': 'yes', 'PW_VPN_HIDE_ADDRESS': 'yes'},
            0, [connected],
        )
        self.assertEqual(rc, 0)
        saved = [p for kind, *rest in calls_recorded if kind == 'act' for p in rest if p['action'] == 'save_options'][0]
        self.assertEqual((saved['mode'], saved['direct_domains']), ('all', []))

        # Own key with WHEN_DOWN=direct: fail_open=True, kill_switch=False, mode='all'.
        rc, log = run_case(
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_KEY': KEY, 'PW_VPN_WHEN_DOWN': 'direct'},
            1, [down],
        )
        self.assertEqual(rc, 0)
        init_extra = [item[1] for item in calls_recorded if item[0] == 'init'][0]
        self.assertTrue(init_extra['fail_open'])
        started = [p for kind, *rest in calls_recorded if kind == 'act' for p in rest if p['action'] == 'start'][0]
        self.assertFalse(started['kill_switch'])
        self.assertIn('No working server. Devices are going directly.', log)
        self.assertNotIn(KEY, log)

        # If phase stays 'stopped', the main loop retries starting the connection.
        rc, _ = run_case(
            {'PW_VPN_MODE': 'gateway', 'PW_VPN_KEY': KEY, 'PW_VPN_WHEN_DOWN': 'direct'},
            1, [stopped_state, stopped_state, connected], retry_pauses=(0,),
        )
        self.assertEqual(rc, 0)
        starts = [p for kind, *rest in calls_recorded if kind == 'act' for p in rest if p['action'] == 'start']
        self.assertGreaterEqual(len(starts), 2)

    def test_compose_gateway_uses_macvlan_disables_redirects_and_notes_cable(self):
        text = (ROOT / 'compose.gateway.yml').read_text(encoding='utf-8')
        self.assertIn('driver: macvlan', text)
        self.assertIn('net.ipv4.conf.all.send_redirects: "0"', text)
        self.assertIn('net.ipv4.conf.default.send_redirects: "0"', text)
        self.assertIn('cable', text)
        for word in ('banks', 'payment services', 'seller accounts', 'state services'):     # `sensitive.not_through_strangers`
            self.assertIn(word, text.partition('PW_VPN_HIDE_ADDRESS yes')[2].partition('PROXY_WORKBENCH_LANG')[0])
        self.assertNotIn('ipvlan', text)
        self.assertNotIn('PW_NET_DRIVER', text)

    @unittest.skipUnless(shutil.which('docker-compose') or shutil.which('docker'), 'requires Compose')
    def test_compose_reads_the_file_of_the_gateway(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        compose = shutil.which('docker-compose')
        command = [compose] if compose else ['docker', 'compose']
        (home / 'empty').touch()

        def render(**env):
            return subprocess.run(
                [*command, '--env-file', str(home / 'empty'), '-f', 'compose.gateway.yml', 'config', '--format', 'json'],
                cwd=ROOT, capture_output=True, text=True, timeout=60,
                env=dict(PATH=os.environ['PATH'], HOME=str(home), DOCKER_CONFIG=str(home), **env),
            )

        base = dict(PW_NET_CARD='eth0', PW_NET_SUBNET='192.168.1.0/24', PW_NET_ROUTER='192.168.1.1', PW_NET_ADDRESS='192.168.1.250')
        if 'PW_NET_CARD' not in render().stderr:
            self.skipTest('Compose does not start here')
        found = render(**base)
        self.assertEqual(found.returncode, 0, found.stderr)
        doc = json.loads(found.stdout)
        service, = doc['services'].values()
        network, = doc['networks'].values()
        self.assertEqual(service['read_only'], True)
        self.assertEqual(service['cap_drop'], ['ALL'])
        self.assertEqual(service['cap_add'], ['NET_ADMIN'])
        self.assertFalse(service.get('privileged', False))
        self.assertFalse(service.get('ports'))
        self.assertEqual(service['sysctls']['net.ipv4.ip_forward'], '1')
        self.assertEqual(service['sysctls']['net.ipv4.ip_unprivileged_port_start'], '53')
        self.assertEqual(service['sysctls']['net.ipv4.conf.all.send_redirects'], '0')
        self.assertEqual(service['sysctls']['net.ipv4.conf.default.send_redirects'], '0')
        self.assertEqual(network['driver'], 'macvlan')


class GatewayRealServiceTests(unittest.TestCase):
    """Run the real `_run_gateway` with the real Service, Session, profile and FAKE_CORE on loopback."""

    def setUp(self):
        import base64
        from tests.unblock.connection import test_unblock_runtime as rt_tests
        from proxy_workbench.unblock.connection import controller, runtime
        from proxy_workbench.unblock.diagnosis import diagnose
        from proxy_workbench.unblock.nodes import public_nodes, seed
        from proxy_workbench.unblock.service import guard as service_guard, proxies as service_proxies, sites as service_sites, truth as service_truth
        from proxy_workbench.base import local_network

        self.rt = rt_tests
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pwb-gw-real-')))
        self.core_dir = self.data / 'fake-core'
        self.core_dir.mkdir()
        (self.core_dir / 'core.py').write_text(rt_tests.FAKE_CORE, encoding='utf-8')
        self.health(tun='up')
        self.alive_strangers = set()
        self.captured_payloads = []
        self.b64 = base64
        self.timing = runtime.Timing(tick=.02, probe=.08, retry=.02, timeout=1, failures=2, rescan=(.15,), restart=(.15,))

        def make_ss(name, host, port=443):
            auth = base64.urlsafe_b64encode(b'aes-128-gcm:very-secret-password').decode().rstrip('=')
            return f'ss://{auth}@{host}:{port}#{name}'

        self.make_ss = make_ss
        self.own_keys = make_ss('Own1', '192.0.2.1', 443) + '\n' + make_ss('Own2', '192.0.2.2', 444)
        self.stranger_nodes = [
            Node.build(dict(type='ss', server='198.51.100.7', port=443, cipher='aes-128-gcm',
                            password='very-secret-password'), 'Stranger1', 'public'),
            Node.build(dict(type='ss', server='198.51.100.8', port=444, cipher='aes-128-gcm',
                            password='very-secret-password'), 'Stranger2', 'public'),
        ]

        orig_load = controller.Controller.load
        captured_payloads = self.captured_payloads

        def spy_load(ctrl, payload, **kw):
            captured_payloads.append(json.loads(payload))
            return orig_load(ctrl, payload, **kw)

        async def _false(*_a, **_kw):
            return False

        async def _whitelist(_network=None):
            return diagnose.WhitelistReport(False, 'high', names=())

        async def _collect(_fetch, *, consent, limit=0, exclude=(), sources=None, early=None):
            return public_nodes.Collected(tuple(self.stranger_nodes), ())

        async def _search(*_a, **_kw):
            return None

        async def _exit_address(proxy=None):
            return service_auto.Address('203.0.113.200' if proxy else '203.0.113.5')

        def _look(found, nodes, sites, options, stopped, want, in_order=False):
            alive = [n for n in nodes if n.server in self.alive_strangers]
            for n in nodes:
                found.keep(n, dict.fromkeys(sites, None if n.server in self.alive_strangers else 'throttled'))
            return alive

        async def _clock(*_a, **_kw):
            return False

        self.enterContext(mock.patch.object(controller.Controller, 'load', spy_load))
        self.enterContext(mock.patch.object(controller, 'Cores', lambda _data: rt_tests.FakeCores(self.core_dir)))
        self.enterContext(mock.patch.object(runtime, 'Cores', lambda _data: rt_tests.FakeCores(self.core_dir)))
        self.enterContext(mock.patch.object(runtime, '_privileged', return_value=True))
        self.enterContext(mock.patch.object(runtime, '_near_dns', return_value=()))
        self.enterContext(mock.patch.object(runtime, '_past_the_adapter', lambda _on: None))
        self.enterContext(mock.patch.object(local_network, 'route_addresses', return_value=('10.0.0.2',)))
        self.enterContext(mock.patch.object(Service, 'core', lambda _s: dict(installed=True, version='v1', download_bytes=0)))
        self.enterContext(mock.patch.object(service_guard, 'FIRST', 1000.0))
        self.enterContext(mock.patch.object(service_auto, 'PATIENCE', .1))
        self.enterContext(mock.patch.object(service_auto, 'PAUSE', (.15,)))
        self.enterContext(mock.patch.object(service_auto, 'exit_address', _exit_address))
        self.enterContext(mock.patch.object(service_sites.Sites, '_look', _look))
        self.enterContext(mock.patch.object(diagnose, 'whitelist', _whitelist))
        self.enterContext(mock.patch.object(diagnose, 'portal', _false))
        self.enterContext(mock.patch.object(diagnose, 'names_answer', _false))
        self.enterContext(mock.patch.object(public_nodes, 'collect', _collect))
        self.enterContext(mock.patch.object(public_nodes, 'public_host', lambda name: not name.startswith(('192.168.', '127.'))))
        self.enterContext(mock.patch.object(service_proxies, 'search', _search))
        self.enterContext(mock.patch.object(service_proxies.Found, 'rows', lambda _f: ([], [], 'one')))
        self.enterContext(mock.patch.object(seed, 'nodes', lambda limited=False: []))
        self.enterContext(mock.patch.object(service_truth, 'clock_wrong', _clock))
        self.enterContext(mock.patch.object(service_truth, 'datagrams', lambda *_a, **_kw: True))
        self.enterContext(mock.patch.object(service_truth, '_other_vpn', lambda: False))
        self.enterContext(mock.patch.object(service_truth, '_notice', lambda *_a, **_kw: None))
        self.enterContext(mock.patch('proxy_workbench.base.i18n.LANG', 'en'))

    def health(self, **entries):
        data = {'tun.test': 'up', **entries}
        path = self.core_dir / 'health.json'
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data), encoding='utf-8')
        patiently(lambda: os.replace(tmp, path))

    def calls(self):
        lines = []
        for path in sorted(self.core_dir.glob('calls-*.log')):
            lines.extend(path.read_text(encoding='utf-8').splitlines())
        return lines

    def run_gateway(self, env, wall=None):
        import threading
        stop = threading.Event()
        buf = io.StringIO()
        services = []

        def factory(data, extra=None, control=False):
            svc = Service(data, extra=extra, timing=self.timing, control=False)
            svc.tick = .05
            svc.guard.known = ()
            make = svc.session

            def session(settings):
                found = make(settings)      # It has taken `route_addresses` at its import. Without a network it would only wait.
                found._route = lambda: ['10.0.0.2']
                return found
            svc.session = session
            services.append(svc)
            return svc

        def runner():
            try:
                with redirect_stdout(buf):
                    container_vpn._run_gateway(
                        self.data, env, service_factory=factory,
                        wall_factory=lambda _wd, _src: wall, stop_event=stop, poll_interval=.05,
                        retry_pauses=(.15,),
                    )
            except BaseException as exc:
                services.append(exc)

        thread = threading.Thread(target=runner, daemon=True)
        thread.start()

        def finish():
            stop.set()
            thread.join(15)
            for item in services:
                if isinstance(item, Service):
                    item.close()

        self.addCleanup(finish)
        return stop, buf, services, thread

    @staticmethod
    def wait_for(pred, timeout=15.0):
        import time
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if pred():
                return
            time.sleep(.03)
        raise AssertionError('timed out waiting for gateway condition')

    def test_closed_own_keys_connect_block_and_recover(self):
        self.health(**{'192.0.2.1': 1, '192.0.2.2': 1})
        env = {'PW_VPN_MODE': 'gateway', 'PW_VPN_WHEN_DOWN': 'closed',
               'PW_VPN_KEY': self.own_keys, 'PW_VPN_TEST_URL': 'http://127.0.0.1:9/generate_204'}
        stop, buf, _svcs, thread = self.run_gateway(env)
        self.wait_for(lambda: 'Connected.' in buf.getvalue() or 'Connected to' in buf.getvalue())
        self.assertEqual(sum(line.startswith('START ') for line in self.calls()), 1)
        self.assertNotIn('local_helper_needs_bypass', buf.getvalue())
        self.health()
        self.wait_for(lambda: 'No working server. Device traffic is blocked.' in buf.getvalue())
        self.assertIn('PUT proxies/Open REJECT', self.calls())
        stop.set()
        thread.join(15)

    def test_direct_own_keys_start_dead_stay_direct_then_connect(self):
        self.health()
        env = {'PW_VPN_MODE': 'gateway', 'PW_VPN_WHEN_DOWN': 'direct',
               'PW_VPN_KEY': self.own_keys, 'PW_VPN_TEST_URL': 'http://127.0.0.1:9/generate_204'}
        stop, buf, svcs, thread = self.run_gateway(env)
        self.wait_for(lambda: 'No working server. Devices are going directly.' in buf.getvalue()
                      and 'PUT proxies/Open DIRECT' in self.calls())
        svc = next(item for item in svcs if isinstance(item, Service))
        self.assertNotEqual(svc.act(dict(action='state'))['session']['phase'], 'stopped')
        self.health(**{'192.0.2.1': 1})
        self.wait_for(lambda: 'Connected.' in buf.getvalue() or 'Connected to' in buf.getvalue())
        stop.set()
        thread.join(15)

    def test_closed_strangers_connect_with_valid_nameserver_policy(self):
        self.health(**{'198.51.100.7': 1, '198.51.100.8': 1})
        self.alive_strangers = {'198.51.100.7', '198.51.100.8'}
        env = {'PW_VPN_MODE': 'gateway', 'PW_VPN_WHEN_DOWN': 'closed',
               'PW_VPN_STRANGERS': 'yes', 'PW_VPN_TEST_URL': 'http://127.0.0.1:9/generate_204'}
        stop, buf, _svcs, thread = self.run_gateway(env)
        self.wait_for(lambda: 'Connected.' in buf.getvalue() or 'Connected to' in buf.getvalue())
        self.assertTrue(self.captured_payloads)
        gw_policies = [p['dns'].get('nameserver-policy') for p in self.captured_payloads
                       if p.get('dns', {}).get('enhanced-mode') == 'redir-host']
        self.assertTrue(gw_policies)
        for policy in gw_policies:
            self.assertIn('+.sberbank.ru', policy)
            self.assertEqual(len(policy), len(container_vpn.stranger_direct_domains()))
        for payload in self.captured_payloads:
            for key in (payload.get('dns', {}).get('nameserver-policy') or {}):
                self.assertLessEqual(len(key), 1024)
        stop.set()
        thread.join(15)

    def wall(self):
        """A wall that writes down who may come in, and where the spare way led at that moment."""
        test = self

        class Wall:
            notes, found = True, {}

            def __init__(self):
                self.rows, self.fresh = [], []

            def load(self, allowed, pages=(), notes=False):
                calls = test.calls()
                spare = [at for at, line in enumerate(calls) if line.startswith('PUT proxies/Spare ')]
                direct = [at for at in spare if calls[at].endswith(' DIRECT')]
                self.rows.append((tuple(allowed), tuple(pages), notes, calls[spare[-1]].split()[-1] if spare else None))
                # Whether the core has got a new document, and with it a new resolver, since names were asked directly.
                self.fresh.append(not direct or 'PUT configs' in calls[direct[-1]:])

            def refused(self):
                return self.found
        return Wall()

    def spare(self):
        return [line.split()[-1] for line in self.calls() if line.startswith('PUT proxies/Spare ')]

    def check_spare_way(self, **more):
        everybody, few = ('192.168.1.50/32', '192.168.1.80/32'), ('192.168.1.80/32',)
        self.enterContext(mock.patch.object(container_vpn.home_devices.Gate, 'QUIET', .3))
        self.health()
        wall = self.wall()
        stop, buf, _svcs, thread = self.run_gateway({
            'PW_VPN_MODE': 'gateway', 'PW_VPN_DEVICES': '192.168.1.50', 'PW_VPN_DIRECT_WHEN_DOWN': '192.168.1.80',
            'PW_VPN_TEST_URL': 'http://127.0.0.1:9/generate_204', **more}, wall)
        self.wait_for(lambda: self.spare()[-1:] == ['DIRECT'])
        self.assertEqual(wall.rows, [(few, everybody, True, None)])                 # Closed for the others before that.
        self.wait_for(lambda: 'No working server.' in buf.getvalue())
        self.assertIn('Only these go directly: 192.168.1.80/32', buf.getvalue())

        self.alive_strangers = {'198.51.100.7'}
        self.health(**{'192.0.2.1': 1, '198.51.100.7': 1})
        self.wait_for(lambda: 'Connected' in buf.getvalue() and len(wall.rows) == 2)
        self.assertEqual(wall.rows[1], (everybody, everybody, True, 'Open'))        # The spare way was back first.
        self.assertTrue(wall.fresh[1], 'the wall opened for everybody before the core had a new resolver')

        self.alive_strangers = set()
        self.health()
        self.wait_for(lambda: self.spare()[-1:] == ['DIRECT'])
        self.assertEqual(wall.rows[2], (few, everybody, True, 'Open'))
        self.assertNotIn('PUT proxies/Open DIRECT', self.calls())
        documents = [item for item in self.captured_payloads if (item.get('tun') or {}).get('enable')]
        self.assertTrue(documents)
        for item in documents:                  # Also the one without any server keeps the way of this device.
            self.assertTrue(all(name.endswith('#Spare') for name in item['dns']['nameserver']))
            self.assertIn('SRC-IP-CIDR,192.168.1.80/32,Spare', item['rules'])
        stop.set()
        thread.join(15)

    def test_one_device_goes_directly_while_the_others_stay_closed(self):
        self.check_spare_way(PW_VPN_KEY=self.own_keys)

    def test_the_same_while_a_server_of_a_stranger_is_looked_for(self):
        self.check_spare_way(PW_VPN_STRANGERS='yes')

    def test_nobody_goes_directly_when_the_wall_does_not_close(self):
        class Stubborn:
            notes = False

            def load(self, *_args, **_more):
                tried.append(1)
                raise OSError(1, 'refused')
        tried = []
        self.health()
        env = {'PW_VPN_MODE': 'gateway', 'PW_VPN_DIRECT_WHEN_DOWN': '192.168.1.80', 'PW_VPN_KEY': self.own_keys,
               'PW_VPN_TEST_URL': 'http://127.0.0.1:9/generate_204'}
        stop, _buf, _svcs, thread = self.run_gateway(env, Stubborn())
        self.wait_for(lambda: len(tried) > 4)           # Asked again after each look for a server.
        self.assertEqual(self.spare(), [])
        stop.set()
        thread.join(15)

    def test_what_the_devices_did_is_known_without_their_sites(self):
        line = '[TCP] {}:50000 --> visited.example:443 match {} using {}'
        self.health(**{'192.0.2.1': 1, 'lines.test': [
            line.format('192.168.1.50', 'Match', 'Open[Own1]'),
            line.format('192.168.1.50', 'RuleSet(refused)', 'REJECT'),
            line.format('192.168.1.60', 'AND(((SrcIPCIDR,192.168.1.60/32) && (RuleSet,kids)))', 'REJECT'),
            line.format('192.168.1.70', 'SrcIPCIDR(192.168.1.70/32)', 'DIRECT'),
            line.format('192.168.1.71', 'Match', 'Open[REJECT]'),
            line.format('192.168.1.72', 'AND(((DstPort,80/8080)))', 'Stopped'),
            line.format('198.18.0.1', 'Match', 'Open[Own1]'), 'something else --> visited.example using DIRECT'],
            'visits.test': [dict(id='00000000-0000-4000-8000-0000000000aa', chains=['Own1', 'Open'], rule='Match',
                                 metadata=dict(sourceIP='192.168.1.90', host='visited.example', type='Tun'))]})
        wall = self.wall()
        wall.found = {'192.168.1.99': 70.0}
        env = {'PW_VPN_MODE': 'gateway', 'PW_VPN_KEY': self.own_keys, 'PW_VPN_DIRECT_DEVICES': '192.168.1.70',
               'PW_VPN_TEST_URL': 'http://127.0.0.1:9/generate_204'}
        stop, _buf, svcs, thread = self.run_gateway(env, wall)
        self.wait_for(lambda: svcs and svcs[0].home is not None and len(svcs[0].home.seen.rows()) >= 5)
        view = svcs[0].act(dict(action='home.view'))
        ways = {row['address']: [way for way in ('vpn', 'direct', 'refused') if row[way] is not None] for row in view['devices']}
        self.assertEqual(ways, {'192.168.1.50': ['vpn'], '192.168.1.70': ['direct'], '192.168.1.71': ['refused'], '192.168.1.72': ['refused'],
                                '192.168.1.90': ['vpn'], '192.168.1.99': ['refused']})
        self.assertGreaterEqual(next(row['refused'] for row in view['devices'] if row['address'] == '192.168.1.99'), 70)
        self.assertNotIn('visited.example', json.dumps(view) + repr(vars(svcs[0].home.seen)))
        stop.set()
        thread.join(15)

    def test_a_child_waits_for_the_list_and_the_ads_do_not(self):
        lists = {'https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/porn-only/hosts':
                 b'0.0.0.0 adult.example\n0.0.0.0 www.adult.example\n'}
        asked = []

        def fetch(_service, *, partial=False, strict=False):
            async def get(url):
                asked.append((url, strict))
                if url not in lists:
                    raise UnblockError('source_timeout')
                return lists[url]
            return get
        self.enterContext(mock.patch.object(Service, 'fetch', fetch))
        self.health(**{'192.0.2.1': 1})
        env = {'PW_VPN_MODE': 'gateway', 'PW_VPN_KEY': self.own_keys, 'PW_VPN_KIDS': '192.168.1.60', 'PW_VPN_BLOCK_ADS': 'yes',
               'PW_VPN_TEST_URL': 'http://127.0.0.1:9/generate_204'}
        stop, buf, svcs, thread = self.run_gateway(env)
        self.wait_for(lambda: 'The list of sites for adults is here: 1 names.' in buf.getvalue())
        self.wait_for(lambda: 'AND,((SRC-IP-CIDR,192.168.1.60/32),(RULE-SET,kids)),REJECT' in self.captured_payloads[-1]['rules'])
        self.assertIn('SRC-IP-CIDR,192.168.1.60/32,REJECT', self.captured_payloads[0]['rules'])
        self.assertEqual(self.captured_payloads[-1]['rule-providers']['kids']['payload'], ['+.adult.example'])
        self.assertNotIn('refused', self.captured_payloads[-1]['rule-providers'])
        self.assertTrue(all(strict for _, strict in asked) and len(asked) == 2, asked)     # And not again every second.
        view = svcs[0].act(dict(action='home.view'))
        self.assertEqual((view['kids'], view['ads']), (1, 0))
        stop.set()
        thread.join(15)

    def test_direct_strangers_start_dead_stay_direct_then_connect(self):
        self.health()
        self.alive_strangers = set()
        env = {'PW_VPN_MODE': 'gateway', 'PW_VPN_WHEN_DOWN': 'direct',
               'PW_VPN_STRANGERS': 'yes', 'PW_VPN_TEST_URL': 'http://127.0.0.1:9/generate_204'}
        stop, buf, svcs, thread = self.run_gateway(env)
        self.wait_for(lambda: 'No working server. Devices are going directly.' in buf.getvalue()
                      and 'PUT proxies/Open DIRECT' in self.calls())
        svc = next(item for item in svcs if isinstance(item, Service))
        self.assertNotEqual(svc.act(dict(action='state'))['session']['phase'], 'stopped')
        self.health(**{'198.51.100.7': 1})
        self.alive_strangers = {'198.51.100.7'}
        self.wait_for(lambda: 'Connected.' in buf.getvalue() or 'Connected to' in buf.getvalue())
        stop.set()
        thread.join(15)


if __name__ == '__main__':
    unittest.main()
