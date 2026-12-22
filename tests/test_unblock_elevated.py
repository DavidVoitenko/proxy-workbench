"""The whole-computer mode: the question of the system, the private channel and the administrator's process.

Nothing here has administrator rights or touches the network settings. The administrator's process runs as this
user with a scripted core, a folder of the test and a kill switch that only writes down what it would do.
packaging/native_checks/device_vpn.py repeats the important parts with real rights on disposable machines.
"""
from __future__ import annotations

import base64
from contextlib import suppress
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench import vpn_distribution
from proxy_workbench.unblock import desync_strategy, elevated, elevated_host as host, options, profile, runtime
from proxy_workbench.unblock.model import FIELDS, UnblockError
from tests import test_unblock_runtime as fake
from tests.test_unblock_runtime import node


ROOT = Path(__file__).resolve().parents[1]
POSIX = os.name == 'posix'
PINNED = hashlib.sha256(b'pinned').hexdigest()

#: The administrator's process without administrator's rights. Everything else is the real code.
HOST = '''
import json, os, sys
sys.path.insert(0, sys.argv.pop(1))
from pathlib import Path
from proxy_workbench.unblock import elevated_host as host

folder = Path(sys.argv.pop(1))

class Wall:
    def note(self, *words):
        with open(folder / 'wall.log', 'a') as stream:
            stream.write(json.dumps(words) + '\\n')
    now = None
    def build(self, outside, lan, core):
        if self.now != (outside, lan):
            self.now = outside, lan
            self.note('build', list(outside), lan)
    def opened(self):
        self.note('opened')
    def drop(self):
        self.now = None
        self.note('drop')
    def clear(self, receipt=None):
        self.now = None
        self.note('clear', os.getpid())

class Host(host.Posix):
    bases, patience = (str(folder / 'administrator'),), .5
    def prepare(self, owner):
        (folder / 'process').write_text(str(os.getpid()))
    def _wall(self):
        return Wall()
    def open(self, channel):
        super().open(channel)
        (folder / 'second').write_text(str(self._watcher))
    @staticmethod
    def identity():
        return {}

host._PINS = folder / 'pins.json'
if (folder / 'silence').exists():
    host.SILENCE = float((folder / 'silence').read_text())
code = host.main(sys.argv[1:], Host())
(folder / 'code').write_text(str(code))
os._exit(code)
'''


def fake_core(folder):
    """The scripted core of the runtime tests as one file that listens where the administrator's process wants."""
    text = fake.FAKE_CORE.replace("folder = sys.argv[1]", f'folder = {str(folder)!r}').replace(
        "control, secret = int(idle['external-controller'].split(':')[1]), idle['secret']",
        "control, secret = idle['external-controller-unix'], idle['secret']").replace(
        "Server(('127.0.0.1', control), Handler).serve_forever()", '''
import socketserver
class Local(Server):
    address_family = socket.AF_UNIX
    server_bind = socketserver.TCPServer.server_bind
with open(os.path.join(folder, 'environment.json'), 'w') as stream:
    json.dump([dict(os.environ), sys.argv[1:], idle], stream)
Local(control, Handler).serve_forever()''')
    return f'#!{sys.executable} -IS\n{text}'.encode()


@unittest.skipUnless(POSIX, 'the second process and Unix sockets')
class DeviceCase(fake.FakeCase):
    def setUp(self):
        with mock.patch.object(tempfile, 'tempdir', '/tmp'):       # The address of a Unix socket is short.
            super().setUp()
        self.folder = self.folder.resolve()
        (self.folder / 'administrator').mkdir(mode=0o700)
        binary = self.folder / 'core'
        binary.write_bytes(fake_core(self.folder))
        binary.chmod(0o700)
        self.binary, self.digest = binary, hashlib.sha256(binary.read_bytes()).hexdigest()
        self.pin(binary.stat().st_size, self.digest)
        self.place = self.folder / 'administrator' / host.FOLDER
        self.questions = 0
        for target, name, value in (
                (vpn_distribution, 'resolve_pinned', lambda data: (self.binary, self.digest, 'fake')),
                (elevated, '_ADMINISTRATOR', os.getuid()), (elevated, 'other_vpn', lambda: False),
                (elevated, '_command', self.command)):
            self.enterContext(mock.patch.object(target, name, value))

    def pin(self, size, digest):
        (self.folder / 'pins.json').write_text(json.dumps(
            {'targets': {f'{sys.platform}-any': dict(size=size, sha256=digest)}, 'compatible': {}}))

    def command(self, *rest):
        return [sys.executable, '-c', HOST, str(ROOT), str(self.folder), *rest]

    def ask(self, command, how):
        self.questions += 1
        self.assertEqual(how, 'direct')
        return elevated.Question(how, command)

    def device(self, **more):
        device = elevated.Device(self.folder, ask=self.ask, **more)
        self.addCleanup(device.close)
        return device

    def session(self, **more):
        session = runtime.Session(self.folder, cores=lambda: self.cores, timing=more.pop('timing', fake.FAST),
                                  device=lambda data, cancelled: self.device(cancelled=cancelled),
                                  route=lambda: ('192.0.2.9',), **more)
        self.addCleanup(session.stop)
        return session

    def number(self, name):
        return int((self.folder / name).read_text())

    def wall(self):
        path = self.folder / 'wall.log'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def core_pid(self):
        return int([line for line in self.calls() if line.startswith('START')][-1].split()[1])

    def left(self):
        """What is still there of a session."""
        found = [name for name in ('process', 'second') if (self.folder / name).exists()
                 and not fake.gone(self.number(name)) and not self.reaped(self.number(name))]
        found += ['folder'] if self.place.exists() else []
        cores = [int(line.split()[1]) for line in self.calls() if line.startswith('START')]
        return found + [pid for pid in cores if not fake.gone(pid)]

    @staticmethod
    def reaped(pid):
        with suppress(ChildProcessError):       # A child of this test stays in the list until somebody asks.
            return os.waitpid(pid, os.WNOHANG)[0] == pid
        return False


OPTIONS = dict(tun=True, platform=elevated.PLATFORM)


class SessionTests(DeviceCase):
    def test_one_question_one_session_and_nothing_left(self):
        self.health(tun='up', a=1, b=30)
        session = self.session()
        state = session.start([node('a'), node('b')], profile.Options(tun=True))
        self.assertEqual((state['state'], state['device'], state['current']['name']), ('on', 'on', 'a'))
        self.assertEqual(fake.request(state['port']), 'a')
        self.wait(lambda: session.state()['traffic']['down_total'] == 40)
        session.select('b')
        self.assertEqual(fake.request(state['port']), 'b')
        self.assertEqual({row.code for row in session.test()}, {None})
        # Other settings use the same process.
        state = session.reload([node('b')], profile.Options(tun=True, platform=elevated.PLATFORM, block_quic=True))
        self.assertEqual((state['state'], state['current']['name'], self.questions), ('on', 'b', 1))
        self.assertIs(desync_strategy.outside, elevated.outside)
        self.assertTrue(self.place.exists())
        self.assertEqual(self.place.stat().st_mode & 0o777, 0o700)
        self.assertEqual(session.stop()['state'], 'off')
        self.assertIsNone(session.state()['device'])
        self.assertIsNone(desync_strategy.outside)
        self.wait(lambda: not self.left())
        self.assertEqual(self.number('code'), 0)
        self.assertEqual([row[0] for row in self.wall()][-1], 'clear')
        # Private things of the core stay on the other side, and its environment has no word of the person.
        environment, arguments, idle = json.loads((self.folder / 'environment.json').read_text())
        self.assertLessEqual(environment.keys(), {'PATH', 'HOME', 'TMPDIR', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME',
                                                  'LC_ALL', 'LC_CTYPE', '__CF_USER_TEXT_ENCODING'})
        self.assertEqual(environment['HOME'], arguments[1])
        self.assertTrue(idle['external-controller-unix'].startswith(str(self.place)))
        self.assertNotIn('external-controller', idle)
        self.assertNotIn(idle['secret'], json.dumps(session.state()))

    def test_core_that_crashed_comes_back_without_a_question_behind_the_closed_wall(self):
        self.health(tun='up', a=1)
        session = self.session(kill_switch=True)
        session.start([node('a')], profile.Options(tun=True))
        first = self.core_pid()
        fake.kill(first)
        self.wait(lambda: session.state()['restarts'] == 1 and session.state()['state'] == 'on')
        self.assertNotEqual(self.core_pid(), first)
        self.assertEqual(self.questions, 1)
        # One wall for both cores: it was not opened for a moment between them.
        self.assertEqual([row[0] for row in self.wall()], ['clear', 'build', 'opened', 'opened'])
        self.assertEqual(self.wall()[1][1:], [list(profile.ROUTE_PROBES), True])

    def test_wall_follows_the_kill_switch_and_leaves_the_local_bypass_alone(self):
        self.health(tun='up', a=1)
        session = self.session(kill_switch=False)
        session.start([node('a')], profile.Options(tun=True))
        self.assertNotIn('build', [row[0] for row in self.wall()])
        session.kill_switch = True
        session.reload([node('a')], profile.Options(tun=True, bypass_addresses=('198.51.100.7',)))
        self.assertIn('198.51.100.7/32', self.wall()[-2][1])
        # Sites past the VPN are the purpose here.
        session.reload([node('a')], profile.Options(tun=True, mode='blocked', desync_port=1081, domains=('a.example',)))
        self.assertEqual(self.wall()[-1][0], 'drop')

    def test_killed_administrator_process_leaves_nothing_and_ends_the_session(self):
        self.health(tun='up', a=1)
        events = []
        session = self.session(on_event=events.append)
        session.start([node('a')], profile.Options(tun=True))
        os.kill(self.number('process'), signal.SIGKILL)
        self.wait(lambda: not self.left(), 15)
        state = self.wait(lambda: (row := session.state())['state'] == 'off' and row)
        self.assertEqual((state['code'], state['device'], events[-1]['event']), ('device_lost', None, 'device_lost'))
        self.assertEqual([row[0] for row in self.wall()][-1], 'clear')
        self.assertEqual(self.questions, 1)
        # The person connects again: a new question and a working session.
        self.assertFalse(self.place.exists())
        self.assertEqual(session.start([node('a')], profile.Options(tun=True))['state'], 'on')
        self.assertEqual(self.questions, 2)

    def test_killed_second_process_ends_the_session_too(self):
        self.health(tun='up', a=1)
        session = self.session()
        session.start([node('a')], profile.Options(tun=True))
        os.kill(self.number('second'), signal.SIGKILL)
        self.wait(lambda: not self.left(), 15)
        self.wait(lambda: session.state()['code'] == 'device_lost')

    def test_killed_application_leaves_nothing(self):
        self.health(tun='up', a=1)
        child = subprocess.Popen([sys.executable, '-c', '''
import os, sys, time, unittest
from tests import test_unblock_elevated as here
class Case(here.DeviceCase):
    def runTest(self): pass
case = Case()
case._outcome = None
here.DeviceCase.setUp(case)
case.health(tun='up', a=1)
session = case.session()
session.start([here.node('a')], here.profile.Options(tun=True))
print(case.folder, flush=True)
time.sleep(60)
'''], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        folder = child.stdout.readline().decode().strip()
        self.assertTrue(folder)
        self.addCleanup(shutil.rmtree, folder, True)
        self.folder = Path(folder)
        self.place = self.folder / 'administrator' / host.FOLDER
        self.assertEqual(len(self.left()), 4)
        child.kill()
        self.wait(lambda: not self.left(), 15)

    def test_silent_application_does_not_hold_the_computer(self):
        (self.folder / 'silence').write_text('.6')
        self.enterContext(mock.patch.object(elevated, 'PULSE', 60))
        device = self.device()
        device.__enter__()
        device.core()
        self.wait(lambda: device.lost, 15)
        self.wait(lambda: not self.left())

    def test_turning_the_mode_on_and_off_keeps_the_port(self):
        self.health(tun='up', a=1)
        session = self.session()
        with mock.patch.object(runtime, '_past_the_adapter', wraps=runtime._past_the_adapter) as switch:
            port = session.start([node('a')], profile.Options())['port']
            self.assertEqual((session.state()['device'], self.questions), (None, 0))
            state = session.reload([node('a')], profile.Options(tun=True))
            self.assertEqual((state['state'], state['device'], state['port'], self.questions), ('on', 'on', port, 1))
            self.assertEqual(fake.request(port), 'a')
            state = session.reload([node('a')], profile.Options())
            self.assertEqual((state['state'], state['device'], state['port']), ('on', None, port))
            self.assertEqual([call.args[0] for call in switch.call_args_list], [False, True, False])
        self.assertEqual(fake.request(port), 'a')
        self.wait(lambda: not self.place.exists())

    def test_refused_question_changes_nothing(self):
        self.health(tun='up', a=1)
        session = self.session()

        def refuse(command, how):
            return SimpleNamespace(passed=False, poll=lambda: 'device_refused', cancel=int, finish=int)

        self.ask = refuse
        self.fails('device_refused', session.start, [node('a')], profile.Options(tun=True))
        self.assertEqual((session.state()['state'], self.calls(), self.wall()), ('off', [], []))
        port = session.start([node('a')], profile.Options())['port']
        self.fails('device_refused', session.reload, [node('a')], profile.Options(tun=True))
        self.assertEqual((fake.request(port), session.state()['device']), ('a', None))
        self.assertFalse(self.place.exists())

    def test_adapter_that_did_not_start_is_a_failure(self):
        self.health(a=1)
        self.fails('tun_failed', self.session().start, [node('a')], profile.Options(tun=True))
        self.wait(lambda: not self.left())

    def test_a_node_that_the_core_refuses_is_found_from_here(self):
        self.health(tun='up', a=1)
        bad = node('bad', cipher='broken')
        with mock.patch.object(options, '_CIPHERS', re.compile('.*')):
            state = self.session().start([bad, node('a')], profile.Options(tun=True))
        self.assertEqual({row['name']: row['code'] for row in state['nodes']}, {'a': None, 'bad': 'invalid'})

    def test_stop_during_the_question(self):
        session = self.session()

        def wait(command, how):
            session._stop.set()
            return SimpleNamespace(passed=False, poll=lambda: None, cancel=int, finish=int)

        self.ask = wait
        self.fails('interrupted', session.start, [node('a')], profile.Options(tun=True))
        self.assertEqual(session.state()['state'], 'off')

    def test_other_vpn_is_noticed_before_the_question(self):
        with mock.patch.object(elevated, 'other_vpn', lambda: True):
            self.fails('other_vpn', self.session().start, [node('a')], profile.Options(tun=True))
        self.assertEqual(self.questions, 0)

    def test_country_database_stays_outside(self):
        self.fails('device_without_geoip', self.session().start, [node('a')], profile.Options(tun=True, geoip=True))
        self.assertEqual(self.questions, 0)


class HostTests(DeviceCase):
    def start(self, *arguments):
        child = subprocess.Popen(self.command(*arguments), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        return child

    def channel(self, folder=None):
        """A listener like the one of the application."""
        listener = elevated.Listener()
        self.addCleanup(listener.close)
        return listener

    def test_core_must_be_a_pinned_one(self):
        self.digest = PINNED                    # The size is right, the content is not.
        self.pin(self.binary.stat().st_size, PINNED)
        self.fails('binary_mismatch', self.device().__enter__)
        self.pin(5, self.digest)
        self.fails('binary_mismatch', self.device().__enter__)
        self.assertEqual(self.calls(), [])
        self.wait(lambda: not self.left())

    def test_two_sessions_cannot_share_the_computer(self):
        first = self.device()
        first.__enter__()
        self.fails('device_busy', self.device().__enter__)
        self.assertTrue(self.place.exists())
        first.close()
        self.device().__enter__()

    def test_folder_of_a_dead_session_is_emptied_and_a_strange_one_is_refused(self):
        self.place.mkdir(mode=0o700)
        (self.place / 'core').write_bytes(b'old')
        (self.place / 'run-1').mkdir()
        device = self.device()
        device.__enter__()
        self.assertEqual((self.place / 'core').read_bytes(), self.binary.read_bytes())
        self.assertFalse((self.place / 'run-1').exists())
        device.close()
        self.wait(lambda: not self.place.exists())
        elsewhere = self.folder / 'elsewhere'
        elsewhere.mkdir()
        self.place.symlink_to(elsewhere)
        self.fails('device_failed', self.device().__enter__)
        self.place.unlink()
        self.place.mkdir()
        self.place.chmod(0o755)
        self.fails('device_folder_unavailable', self.device().__enter__)
        (self.folder / 'administrator').chmod(0o777)
        self.place.rmdir()
        self.fails('device_folder_unavailable', self.device().__enter__)

    def test_only_the_application_that_asked_is_served(self):
        proof = hashlib.sha256(b'token').hexdigest()
        user = str(os.getuid())
        for arguments in ((), ('1',), ('2', '/x', user, proof), ('1', '/x', 'root', proof), ('1', '/x', user, 'A' * 64),
                          ('1', '/x', user, proof, 'more')):
            self.assertEqual(self.start(*arguments).wait(10), 2, arguments)
        # Another user at the other end, a wrong text and a folder that others can enter.
        for owner, token, open_folder in ((str(os.getuid() + 1), 'token', False), (user, 'other', False),
                                          (user, 'token', True)):
            listener = self.channel()
            if open_folder:
                Path(listener.endpoint).parent.chmod(0o755)
            child = self.start('1', listener.endpoint, owner, proof)
            if listener.accept(5):
                channel = listener.channel(host.MAX_ANSWER)
                with suppress(EOFError):
                    channel.send(dict(token=token))
                with self.assertRaises(EOFError):
                    channel.receive(10)
                channel.close()
            self.assertEqual(child.wait(10), 3, (owner, token, open_folder))
        self.assertFalse(self.place.exists())

    def test_requests_outside_the_list_reach_no_core(self):
        self.health(tun='up', a=1)
        device = self.device()
        device.__enter__()
        core = device.core()
        run = core._run
        for method, path, body in (
                ('PUT', '/configs?force=true', {'path': '/etc/passwd'}), ('PUT', '/configs', {'payload': '{}'}),
                ('PATCH', '/configs', {'tun': {'enable': False}}), ('PATCH', '/configs', {'mixed-port': 9999}),
                ('PATCH', '/configs', {'mixed-port': 0, 'allow-lan': True}), ('POST', '/upgrade', None),
                ('POST', '/restart', None), ('GET', '/proxies/%41/../../configs', None), ('GET', '/logs', None),
                ('PUT', '/proxies/%41', {'name': 'x', 'more': 1}), ('PUT', '/proxies/A', {'name': 'x'}),
                ('GET', '/version', {'a': 1}), ('GET', 'http://192.0.2.1/', None), ('GET', '/debug/pprof', None),
                ('DELETE', '/connections/..%2F', None), ('PUT', '/providers/rules/x', None), ('TRACE', '/version', None)):
            with self.subTest(method=method, path=path):
                self.fails('not_allowed', device.request, 'call', run=run, method=method, path=path, body=body)
        self.fails('invalid_request', device.request, 'shell', command='id')
        self.fails('controller_unavailable', device.request, 'call', run=run + 1, method='GET', path='/version')
        self.assertEqual(core.controller.version(), 'v0.0.0')
        self.assertEqual([line for line in self.calls() if not line.startswith('START')], [])
        core.close()
        self.assertFalse(core.alive())
        self.fails('controller_unavailable', core.controller.version)


class ConfigurationTests(unittest.TestCase):
    """What the administrator's side makes of the parts it receives."""

    def message(self, *nodes, options=None, **more):
        chosen = profile.Options(**dict(OPTIONS, **options or {}))
        return dict(dict(nodes=[dict(name=item.name, options=item.options, source=item.source)
                                for item in nodes or (node('a'),)],
                         options={name: getattr(chosen, name) for name in chosen.__dataclass_fields__},
                         port=7890, listen=0, password=None), **more)

    def code(self, message):
        with self.assertRaises(UnblockError) as caught:
            host.configuration(json.loads(json.dumps(message)))
        return caught.exception.code

    def test_the_document_equals_that_of_the_application(self):
        nodes = [node('a'), node('b')]
        for chosen in ({}, dict(mode='blocked', domains=['a.example'], direct_domains=['b.example']),
                       dict(chain=[nodes[0].key, nodes[1].key]), dict(ipv6=True, udp=False),
                       dict(mode='blocked', domains=['a.example'], near_dns=['192.168.1.1'])):
            message = json.loads(json.dumps(self.message(*nodes, options=chosen)))
            with mock.patch.object(host, 'has_ipv6', lambda: True):
                config, found = host.configuration(message)
            session = runtime.Session('unused', port=7890)
            core = SimpleNamespace(controller=SimpleNamespace(port=9), secret='-')
            with mock.patch.object(runtime, '_near_dns', lambda: tuple(chosen.get('near_dns', ()))):
                own = session._config(core, nodes, session._accept(profile.Options(**dict(OPTIONS, **chosen))))
            for name in ('external-controller', 'secret', 'external-controller-cors'):
                own.pop(name)
            self.assertEqual(config, dict(own, **{'mixed-port': 0}))
            self.assertTrue(config['tun']['strict-route'] and config['tun']['enable'])
            self.assertLessEqual(config.keys(), host._SECTIONS)
        with mock.patch.object(host, 'has_ipv6', lambda: False):
            self.assertEqual(host.configuration(message)[0]['tun']['inet6-address'], [])

    def test_a_ready_configuration_or_another_shape_is_refused(self):
        good = self.message()
        for changes, code in (
                (dict(nodes=None), 'invalid_request'), (dict(nodes=good['nodes'] * 300), 'invalid_request'),
                (dict(options=dict(good['options'], listeners=[])), 'invalid_request'),
                (dict(options=dict(good['options'], tun=False)), 'invalid_option'),
                (dict(options=dict(good['options'], platform=None)), 'invalid_option'),
                (dict(options=dict(good['options'], geoip=True)), 'device_without_geoip'),
                (dict(options=dict(good['options'], lan=True)), 'lan_needs_password'),
                (dict(options=dict(good['options'], test_url='file:///etc/passwd')), 'invalid_test_url'),
                (dict(port=80), 'invalid_port'), (dict(port='7890'), 'invalid_port'), (dict(listen=8080), 'invalid_port'),
                (dict(password=''), 'invalid_secret'), (dict(password='a\nb'), 'invalid_secret')):
            self.assertEqual(self.code(dict(good, **changes)), code, changes)
        lan = self.message(options=dict(lan=True), password='pass')
        self.assertEqual(host.configuration(lan)[0]['authentication'], ['workbench:pass'])

    def test_nothing_can_name_a_file(self):
        def row(kind, **more):
            return dict(name='x', source='personal', options=dict(dict(type=kind, server='a.test', port=443), **more))

        path = '/etc/master.passwd'
        # A whole key for the parsers, which leave out every return. The core finds no `PRIVATE KEY` in it.
        torn = '-----BEGIN PRIVATE\r KEY-----\n%s\n-----END PRIVATE\r KEY-----\n' % base64.b64encode(b'0<' + bytes(60)).decode()
        options.make(dict(type='ssh', server='a.test', port=22, username='u', **{'private-key': torn}))
        for bad in (
                row('ssh', username='u', **{'private-key': path}),
                # The core looks for the words `PRIVATE KEY`, not for the first line.
                row('ssh', username='u', **{'private-key': '-----BEGIN x/../../../../' + path}),
                row('ssh', username='u', **{'private-key': torn}),
                row('ss', cipher='aes-128-gcm', password='p', plugin='v2ray-plugin',
                    **{'plugin-opts': {'mode': 'websocket', 'certificate': path, 'private-key': path}}),
                row('ss', cipher='aes-128-gcm', password='p', plugin='unknown', **{'plugin-opts': {'path': path}}),
                row('snell', psk='p' * 16, version=4, **{'obfs-opts': {'mode': 'shadow-tls', 'certificate': path}}),
                row('vless', uuid='u', network='xhttp', **{'xhttp-opts': {'download-settings': {'private-key': path}}}),
                row('vless', uuid='u', **{'ech-opts': {'enable': True, 'file': path}}),
                row('vless', uuid='u', certificate=path), row('http', **{'dialer-proxy': 'DIRECT'}),
                row('vless', uuid='u', **{'interface-name': 'en0'}), row('direct'), dict(row('http'), path=path), path):
            with self.subTest(bad=bad), self.assertRaises(UnblockError) as caught:
                host.configuration(self.message(nodes=[*self.message()['nodes'], bad]))
            self.assertEqual((caught.exception.code, caught.exception.detail), ('invalid_node', 1))

    def test_values_that_the_parsers_refuse_are_refused_here_too(self):
        key = base64.b64encode(bytes(32)).decode()
        good = dict(type='wireguard', server='a.test', port=443, ip='10.0.0.2', **{'private-key': key, 'public-key': key})
        plain = dict(type='http', server='a.test', port=443)
        for options_, bad in (
                (good, {'remote-dns-resolve': True, 'dns': ['dhcp://en0']}),
                (good, {'remote-dns-resolve': True, 'dns': ['https://1.1.1.1/dns-query#DIRECT']}),
                (good, {'private-key': 'x'}), (plain, {'headers': {'X': 'a\nProxy: b'}}), (plain, {'headers': ['X']}),
                (plain, {'username': {'a': 1}}), (plain, {'server': 'a.test/../b'})):
            with self.subTest(bad=bad):
                host.configuration(dict(self.message(), nodes=[dict(name='x', source='personal', options=options_)]))
                self.assertEqual(self.code(dict(self.message(), nodes=[
                    dict(name='x', source='personal', options=dict(options_, **bad))])), 'invalid_node')

    def test_every_field_of_a_node_has_a_known_shape(self):
        for kind, names in FIELDS.items():
            self.assertLessEqual(names, options.OPTIONS.keys(), kind)
        for forbidden in ('certificate', 'private-key', 'ca', 'ca-str', 'path-in-bundle'):
            nested = [schema for schema in (*options.OPTIONS.values(), *options._PLUGINS.values())
                      if isinstance(schema, dict)]
            nested += [part for schema in nested for part in schema.values() if isinstance(part, dict)]
            self.assertFalse([schema for schema in nested if forbidden in schema], forbidden)

    def test_nodes_of_every_kind_and_chains_pass(self):
        from tests import test_unblock_profile as samples
        nodes = [samples.reality(), *(samples.node(kind, server=f'{kind}.example', **(
            {'username': 'u'} if kind == 'ssh' else {})) for kind in FIELDS),
                 node('b', plugin='obfs', **{'plugin-opts': {'mode': 'tls', 'host': 'x.test'}})]
        config, _ = host.configuration(self.message(*nodes))
        self.assertEqual({row['type'] for row in config['proxies']}, set(FIELDS))
        # What a proxy cannot carry is refused after each rule that leads to it.
        self.assertEqual(config['rules'][-2:], ['MATCH,Open', 'MATCH,REJECT'])
        chain = [item.key for item in nodes[:2]]
        proxies = host.configuration(self.message(*nodes[:2], options=dict(chain=chain)))[0]['proxies']
        self.assertEqual(proxies[1]['dialer-proxy'], proxies[0]['name'])

    def test_pins_are_those_of_the_program(self):
        manifest = json.loads((ROOT / 'proxy_workbench' / 'vpn-cores.json').read_bytes())
        self.assertIn(sys.platform.replace('win32', 'windows'), {name.partition('-')[0] for name in manifest['targets']})
        self.assertGreaterEqual(len(host.pins()), 2)
        self.assertTrue(all(re.fullmatch('[0-9a-f]{64}', digest) and size > 1 << 20 for size, digest in host.pins()))


class CoreTests(unittest.TestCase):
    def test_nothing_is_said_to_a_stranger_at_the_port_of_the_core(self):
        import threading
        # On Windows the controller has a port. Another program takes it as soon as the core has crashed.
        heard = []
        with socket.create_server(('127.0.0.1', 0)) as stranger:
            def listen():
                client, _ = stranger.accept()
                with client:
                    client.settimeout(10)
                    heard.append(client.recv(1024))

            thread = threading.Thread(target=listen, daemon=True)
            thread.start()
            asked = []
            core = host.Core.__new__(host.Core)
            core.secret, core.child = 'secret', SimpleNamespace(pid=77)
            core._control = {'external-controller': '127.0.0.1:%d' % stranger.getsockname()[1]}
            core._host = SimpleNamespace(owns=lambda pid, control: asked.append(pid))
            with self.assertRaises(UnblockError) as caught:
                core.call('PUT', '/configs?force=true', dict(path='', payload='keys'))
            thread.join(10)
        self.assertEqual((caught.exception.code, heard, asked), ('controller_unavailable', [b''], [77]))

    @unittest.skipUnless(POSIX, 'the second process')
    def test_second_process_never_ends_a_program_with_the_number_of_a_dead_core(self):
        def after(*lines):
            reader, writer = os.pipe()
            os.write(writer, ''.join(json.dumps(line) + '\n' for line in lines).encode())
            os.close(writer)
            side, killed = host.Posix(), []
            side.folder, side.wall = Path('/nonexistent/x'), SimpleNamespace(clear=lambda token: killed.append(token))

            def kill(pid, number):
                killed.append(pid)
                raise ProcessLookupError

            with mock.patch.object(host.os, 'kill', kill), mock.patch.object(host.signal, 'signal'):
                side._stand_by(reader)
            return killed

        self.assertEqual(after(dict(core=5), dict(wall='1')), [5, '1'])
        self.assertEqual(after(dict(core=5), dict(gone=5)), [None])
        # The news of a crash can come after the next core has already started.
        self.assertEqual(after(dict(core=5), dict(core=6), dict(gone=5)), [6, None])
        self.assertEqual(after(dict(core=5), dict(end=True)), [])


class WallTests(unittest.TestCase):
    OUTSIDE = (*profile.ROUTE_PROBES, '198.51.100.7/32')

    def test_linux_rules_refuse_new_connections_and_know_the_core(self):
        calls, table = [], {'-4': ['0:\tfrom all lookup local', '9001:\tnot from all dport 53 lookup main'], '-6': []}

        def run(argv, text=None):
            calls.append(argv[1:])
            _, family, _, verb, *rest = argv
            if verb == 'show':
                return 0, '\n'.join(table[family])
            number = rest[1]
            if verb == 'add':
                table[family].append(f'{number}:\t{" ".join(rest[2:])}')
            else:
                table[family].remove(next(row for row in table[family] if row.startswith(number + ':')))
            return 0, ''

        with mock.patch.object(host, '_run', run), mock.patch.object(host.os, 'access', lambda *_: True), \
                mock.patch.object(host.Path, 'exists', lambda path: True):
            wall = host.LinuxWall()
            wall.build(self.OUTSIDE, True, None)
            four, six = table['-4'][2:], table['-6']
            self.assertEqual(four[0], '9200:\tto 192.0.2.0/24 lookup main')
            self.assertEqual([row.partition('\t')[2] for row in four[2:]], [
                f'fwmark {host.MARK} lookup main',
                'from 0.0.0.0 ipproto udp dport 53 unreachable', 'from 0.0.0.0 ipproto tcp dport 53 unreachable',
                'from 0.0.0.0 lookup main suppress_prefixlength 0', 'from 0.0.0.0 unreachable',
                'from 198.18.0.0/15 unreachable', 'not iif lo lookup main suppress_prefixlength 0', 'not iif lo unreachable'])
            self.assertEqual(six[-1].partition('\t')[2], 'unreachable')
            numbers = [int(row.partition(':')[0]) for row in four]
            self.assertEqual(numbers, sorted(set(numbers)))         # The kernel follows the numbers.
            self.assertGreater(min(numbers), max(host.LinuxWall._CORE))
            before = len(calls)
            wall.build(self.OUTSIDE, True, None)
            self.assertEqual(len(calls), before)                    # A new core finds the wall closed.
            table['-4'] += ['9002:\tfrom all lookup 2022']           # Of the core.
            wall.drop()                                             # The kill switch is turned off in a running session.
            self.assertEqual([row[:4] for row in table['-4']], ['0:\tf', '9001', '9002'])
            wall.build(self.OUTSIDE, True, None)
            wall.clear()                                            # The core was killed and left it there.
            self.assertEqual(table, {'-4': ['0:\tfrom all lookup local', '9001:\tnot from all dport 53 lookup main'],
                                     '-6': []})
            wall.build(self.OUTSIDE, False, None)
            self.assertNotIn('suppress_prefixlength', ' '.join(table['-4'][2:]))
        with mock.patch.object(host.os, 'access', lambda *_: False):
            with self.assertRaises(UnblockError) as caught:
                host.LinuxWall().build(self.OUTSIDE, True, None)
        self.assertEqual(caught.exception.code, 'kill_switch_unavailable')

    def test_mac_filter_is_loaded_before_the_adapter_and_goes_with_its_receipt(self):
        calls, told = [], []

        def run(argv, text=None):
            calls.append((argv[1:], text))
            if argv[1:] == ['-s', 'rules']:
                return 0, 'scrub-anchor "com.apple/*" all fragment reassemble\nanchor "com.apple/*" all\n'
            if argv[0] == '/sbin/ifconfig':
                return 0, 'inet 198.18.0.1 --> 198.18.0.1' if argv[1] == 'utun7' else 'inet 10.0.0.1'
            return 0, 'pf enabled\nToken : 1234567890\n' if '-E' in argv else ''

        with mock.patch.object(host, '_run', run), mock.patch.object(
                host.socket, 'if_nameindex', lambda: [(1, 'lo0'), (2, 'utun1'), (3, 'utun7')], create=True):
            wall = host.MacWall(lambda **news: told.append(news))
            wall.build(self.OUTSIDE, True, None)
            loaded = [text for _, text in calls if text]
            self.assertNotIn('utun', loaded[0])
            wall.opened()
            wall.opened()
            loaded = [text for _, text in calls if text]
            self.assertEqual(len(loaded), 2)
            self.assertIn('pass out quick on utun7 all no state\n', loaded[1])
            self.assertEqual(told, [{'wall': '1234567890'}])
            wall.clear()
            self.assertEqual([argv for argv, _ in calls[-2:]], [
                ['-a', 'com.apple/proxy-workbench-device', '-F', 'rules'], ['-X', '1234567890']])
        with mock.patch.object(host, '_run', lambda argv, text=None: (0, '')):
            with self.assertRaises(UnblockError) as caught:         # Nobody would read the rules.
                host.MacWall().build(self.OUTSIDE, True, None)
        self.assertEqual(caught.exception.code, 'kill_switch_unavailable')

    @unittest.skipUnless(sys.platform == 'darwin', 'pfctl of macOS reads the rules without loading them')
    def test_mac_rules_are_readable_and_in_order(self):
        for lan in (True, False):
            text = host.MacWall().rules(self.OUTSIDE, lan, 'utun5')
            done = subprocess.run(['/sbin/pfctl', '-n', '-v', '-R', '-o', 'none', '-f', '-'], input=text.encode(),
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
            rows = done.stdout.decode().splitlines()
            self.assertEqual(done.returncode, 0)
            self.assertIn(f'group = {host.GROUP}', rows[0])
            self.assertEqual(rows[-1], 'block return out quick on ! lo0 all')
            dns = next(place for place, row in enumerate(rows) if row.endswith('port = 53'))
            self.assertEqual(any('10.0.0.0/8' in row for row in rows[dns:]), lan)
            self.assertFalse(any('10.0.0.0/8' in row for row in rows[:dns]))


class QuestionTests(unittest.TestCase):
    @unittest.skipUnless(POSIX, 'the windows of macOS and Linux')
    def test_answers_of_the_system_become_codes(self):
        def script(code, text=''):
            return [sys.executable, '-c', f'import sys; sys.stderr.write({text!r}); sys.exit({code})']

        for how, code, text, expected in (
                ('osascript', 1, '0:1: execution error: User canceled. (-128)', 'device_refused'),
                ('osascript', 1, 'execution error: The administrator user name or password was incorrect. (-60005)', 'device_refused'),
                ('osascript', 1, 'execution error: No user interaction allowed. (-1713)', 'device_unavailable'),
                ('osascript', 0, '', None), ('pkexec', 126, '', 'device_refused'),
                ('pkexec', 127, 'Error executing command as another user: Not authorized', 'device_refused'),
                ('pkexec', 127, 'Error: No authentication agent found.', 'device_unavailable'),
                ('pkexec', 3, '', 'device_failed'), ('direct', 3, '', 'device_failed')):
            with self.subTest(how=how, code=code, text=text), \
                    mock.patch.object(elevated, '_applescript', lambda command: script(code, text)), \
                    mock.patch.object(elevated, '_pkexec', lambda: script(code, text)[0]):
                question = elevated.Question(how, script(code, text)[how == 'pkexec':])
                question._child.wait(10)
                self.assertEqual((question.poll(), question.passed), (expected, expected is None))
                question.finish()
                self.assertEqual(question.poll(), expected)

    @unittest.skipUnless(sys.platform == 'darwin', 'osacompile of macOS')
    def test_script_of_the_mac_window_is_valid_and_keeps_every_word(self):
        words = ['/Applications/A "B"/x', "it's", 'back\\slash', '$HOME', '; id', 'ю']
        program, _, text = elevated._applescript(words)
        self.assertEqual(program, '/usr/bin/osascript')
        self.assertTrue(text.endswith(' with administrator privileges'))
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(['/usr/bin/osacompile', '-o', folder + '/x.scpt', '-e', text], capture_output=True, timeout=30)
            self.assertEqual((done.returncode, done.stderr), (0, b''))
            # The same line without the rights and with a program that only prints what it received.
            line = text.partition(' with prompt ')[0].removeprefix('do shell script ')
            print_all = [sys.executable, '-c', 'import json, sys; open(sys.argv[1], "w").write(json.dumps(sys.argv[2:]))',
                         folder + '/words']
            # `env` alone would read this path as a variable and start the next word.
            program = Path(folder, 'a=b "c"')
            program.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n')
            program.chmod(0o700)
            line = elevated._applescript([str(program), *print_all[1:], *words])[2].partition(' with prompt ')[0]
            subprocess.run(['/usr/bin/osascript', '-e', line], check=True, timeout=30)
            end = time.monotonic() + 10
            while not (found := Path(folder, 'words')).exists() or not found.read_text():
                self.assertLess(time.monotonic(), end)
                time.sleep(.02)
            self.assertEqual(json.loads(found.read_text()), words)

    def test_command_starts_this_program_and_shows_no_secret(self):
        with mock.patch.object(elevated.sys, 'frozen', True, create=True), \
                mock.patch.object(elevated.sys, 'executable', '/program'), mock.patch.dict(os.environ, clear=False) as env:
            env.pop('APPIMAGE', None)
            self.assertEqual(elevated._command('1', 'x'), ['/program', '--wireguard-guard', 'device', '1', 'x'])
        command = elevated._command('1')
        self.assertEqual(command[1:5], ['-I', '-S', '-B', '-c'])
        # The real command from a checkout: no packages of the person are needed to say no.
        self.assertEqual(subprocess.run(command, timeout=60).returncode, 2)

    @unittest.skipUnless(POSIX, 'AppImage')
    def test_only_the_image_behind_our_own_mount_gets_the_rights(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.NamedTemporaryFile() as image:
            own = str(Path(folder).resolve() / 'usr/bin/proxy-workbench')
            for system, program, mounted, variables, expected in (
                    ('linux', own, True, dict(APPIMAGE=image.name, APPDIR=folder), image.name),
                    # An unpacked copy, or another program, started from a terminal that is an AppImage itself.
                    ('linux', own, False, dict(APPIMAGE=image.name, APPDIR=folder), own),
                    ('linux', '/opt/program', True, dict(APPIMAGE=image.name, APPDIR=folder), '/opt/program'),
                    ('linux', own, True, dict(APPIMAGE=image.name), own),
                    ('linux', own, True, dict(APPIMAGE=image.name + '-gone', APPDIR=folder), own),
                    ('darwin', own, True, dict(APPIMAGE=image.name, APPDIR=folder), own)):
                with mock.patch.object(elevated.sys, 'frozen', True, create=True), \
                        mock.patch.object(elevated.sys, 'executable', program), \
                        mock.patch.object(elevated.sys, 'platform', system), \
                        mock.patch.object(elevated.os.path, 'ismount', lambda path: mounted), \
                        mock.patch.dict(os.environ, variables):
                    if 'APPDIR' not in variables:
                        os.environ.pop('APPDIR', None)
                    self.assertEqual(elevated._command()[0], expected, (system, program, mounted, variables))

    @unittest.skipUnless(POSIX, 'a named pipe as a file')
    def test_administrator_part_does_not_read_the_openssl_settings_of_the_person(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkfifo(folder + '/settings')         # Whoever opens it waits for ever.
            done = subprocess.run(elevated._command('1'), env=dict(os.environ, OPENSSL_CONF=folder + '/settings'), timeout=60)
        self.assertEqual(done.returncode, 2)

    def test_packaged_program_reaches_the_administrator_part(self):
        from proxy_workbench import __main__
        with mock.patch.object(__main__.sys, 'frozen', True, create=True), \
                mock.patch.object(host, 'run', side_effect=lambda argv: 7) as run:
            self.assertEqual(__main__.main(['--wireguard-guard', 'device', '1', 'x']), 7)
        run.assert_called_once_with(['1', 'x'])

    def test_portable_copies_leave_the_profile_of_the_person_alone(self):
        import importlib.util
        from proxy_workbench import __main__, portable_profile
        words = ['--wireguard-guard', 'device', '1', 'x']
        with mock.patch.object(portable_profile.desktop, 'portable_root', side_effect=AssertionError):
            self.assertIsNone(portable_profile.prepare_windows(words))
        spec = importlib.util.spec_from_file_location('linux_portable_device', ROOT / 'packaging' / 'linux_portable.py')
        module = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
            spec.loader.exec_module(module)
        with mock.patch.object(os, 'umask'), mock.patch.object(os, 'geteuid', lambda: 0, create=True), \
                mock.patch.object(__main__, 'main', side_effect=lambda argv: 7) as run, \
                mock.patch.object(portable_profile, 'failure', lambda error, *_, **__: str(error)):
            self.assertEqual(module.frozen_main(words), 7)
            self.assertIn('normal user', module.frozen_main(['gui']))
        run.assert_called_once_with(words)

    def test_what_this_computer_can_do(self):
        with mock.patch.object(elevated, 'administrator', lambda: False), mock.patch.object(elevated.sys, 'platform', 'linux'):
            with mock.patch.object(elevated, '_pkexec', lambda: None):
                self.assertEqual((elevated.available(), elevated.problem()), (None, 'pkexec_missing'))
            with mock.patch.object(elevated, '_pkexec', lambda: '/usr/bin/pkexec'):
                self.assertEqual(elevated.available()['how'], 'pkexec')
                self.assertIsNone(elevated.problem())
        with mock.patch.object(elevated, 'administrator', lambda: True):
            self.assertEqual(elevated.available(), dict(platform=elevated.PLATFORM, how='direct'))

    def test_another_vpn_is_known_by_its_adapter(self):
        def route(link):
            return lambda argv, text=None: (0, f'   route to: 8.8.8.8\n  interface: {link}\n      flags: <UP>\n')

        with mock.patch.object(elevated.sys, 'platform', 'darwin'):
            for link, expected in (('en0', False), ('utun4', True), ('ppp0', True), ('bridge100', False)):
                with mock.patch.object(host, '_run', route(link)):
                    self.assertEqual(elevated.other_vpn(), expected, link)

    def test_helper_goes_past_the_adapter(self):
        bound = []
        sock = SimpleNamespace(family=socket.AF_INET, bind=bound.append, setsockopt=lambda *row: bound.append(row))
        with mock.patch.object(elevated, '_source', lambda family, target: '192.168.1.5'), \
                mock.patch.object(elevated, '_card', lambda family, source: 7):
            for system, expected in (('linux', ('192.168.1.5', 0)), ('darwin', (0, 25, (7).to_bytes(4, sys.byteorder))),
                                     ('win32', (0, 31, bytes((0, 0, 0, 7))))):
                bound.clear()
                with mock.patch.object(elevated.sys, 'platform', system):
                    elevated.outside(sock)
                self.assertEqual(bound, [expected], system)


class WindowsRulesTests(unittest.TestCase):
    """What needs no Windows."""

    def test_only_a_pipe_of_the_application_is_opened(self):
        from proxy_workbench.unblock import elevated_windows as windows
        good = r'\\.\pipe\proxy-workbench-' + 'a1' * 16
        with mock.patch.object(windows, '_dll', side_effect=ZeroDivisionError):
            for endpoint in (good + r'\..\..\C:\Windows\win.ini', good + 'x', good + '\n', good.replace('.', 'server', 1),
                             r'\\.\pipe\other', r'\\.\C:', ''):
                with self.subTest(endpoint=endpoint), self.assertRaises(UnblockError):
                    windows.Host().connect(endpoint, 'S-1-5-21-1')
            with self.assertRaises(ZeroDivisionError):      # The first call of the system.
                windows.Host().connect(good, 'S-1-5-21-1')

    def test_variables_of_the_person_do_not_stay(self):
        from proxy_workbench.unblock import elevated_windows as windows
        with mock.patch.dict(os.environ, {'OPENSSL_CONF': 'x', 'SystemRoot': 'x', 'PATH': 'x'}), \
                mock.patch.object(windows, 'administrator', lambda: True), mock.patch.object(windows.os, 'chdir'), \
                mock.patch.object(windows, 'system', lambda: Path('/Windows')), \
                mock.patch.object(windows.c, 'windll', mock.Mock(), create=True):
            windows.Host().prepare('S-1-5-21-1')
            found = {name.upper(): value for name, value in os.environ.items()}
        self.assertEqual(found.keys(), {'SYSTEMROOT', 'WINDIR', 'SYSTEMDRIVE', 'PATH'})
        self.assertEqual(found['PATH'], str(Path('/Windows/System32')))


@unittest.skipUnless(os.name == 'nt', 'structures of Windows')
class WindowsTests(unittest.TestCase):
    def test_structures_have_the_sizes_of_the_system(self):
        from proxy_workbench.unblock import elevated_windows as windows
        for kind, size in ((windows._Filter, 200), (windows._Condition, 40), (windows._Session, 72), (windows._Sublayer, 72),
                           (windows._Execute, 112), (windows._Entry, 568), (windows._Limits, 144), (windows._Security, 24)):
            self.assertEqual(ctypes.sizeof(kind), size, kind.__name__)

    def test_pipe_admits_this_user_and_carries_both_ways(self):
        import threading
        from proxy_workbench.unblock import elevated_windows as windows
        listener = windows.Listener('proxy-workbench-' + os.urandom(8).hex())
        self.addCleanup(listener.close)
        found = []
        thread = threading.Thread(target=lambda: found.append(windows.Host().connect(listener.endpoint, windows.user())))
        thread.start()
        self.assertEqual(listener.accept(10), os.getpid())
        thread.join(10)
        ours, theirs = listener.channel(host.MAX_ANSWER), found[0]
        body = base64.b64encode(os.urandom(3 << 20)).decode()
        receiver = threading.Thread(target=lambda: found.append(theirs.receive(30)))
        receiver.start()                        # Reading and writing at the same time on one side.
        theirs.send(dict(body=body))
        self.assertEqual(ours.receive(30), dict(body=body))
        ours.send(b'\0\1')
        receiver.join(30)
        self.assertEqual(found[1], b'\0\1')
        ours.close()
        with self.assertRaises(EOFError):
            theirs.receive(10)

    def test_system_answers(self):
        from proxy_workbench.unblock import elevated_windows as windows
        self.assertRegex(windows.user(), r'^S-1-')
        self.assertTrue((windows.system() / 'System32' / 'kernel32.dll').exists())
        self.assertIn(windows.metered(), (None, True, False))
        self.assertIn(windows.tunnelled(), (True, False))
        self.assertIn(os.getpid(), windows._parents())
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            sock.listen()
            control = {'external-controller': '127.0.0.1:%d' % sock.getsockname()[1]}
            self.assertTrue(windows.Host.owns(os.getpid(), control))
            self.assertFalse(windows.Host.owns(os.getpid() + 1, control))


if __name__ == '__main__':
    unittest.main()
