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
import ipaddress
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
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.unblock.ways import desync_strategy
from proxy_workbench.unblock.connection import device_dns, elevated, elevated_host as host, elevated_linux as linux, runtime
from proxy_workbench.unblock.nodes import options, profile
from proxy_workbench.unblock.nodes.model import FIELDS, UnblockError
from tests.unblock.connection import test_unblock_runtime as fake
from tests.unblock.connection.test_unblock_runtime import node


ROOT = Path(__file__).resolve().parents[3]
POSIX = os.name == 'posix'
PINNED = hashlib.sha256(b'pinned').hexdigest()

#: The administrator's process without administrator's rights. Everything else is the real code.
HOST = '''
import json, os, sys
sys.path.insert(0, sys.argv.pop(1))
from pathlib import Path
from proxy_workbench.unblock.connection import elevated_host as host

folder = Path(sys.argv.pop(1))

class Wall:
    def prepare(self, tun): pass
    def core_loading(self): pass
    def core_loaded(self): pass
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
    def open(self, outside):
        self.now = None
        self.note('open')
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
if (folder / 'hand').exists():
    host.HAND = float((folder / 'hand').read_text())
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
class Local(Server):
    address_family = socket.AF_UNIX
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
        self.lookup = self.enterContext(mock.patch.object(device_dns, '_lookup', return_value=['198.18.0.5']))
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


class DeviceDNSTests(unittest.TestCase):
    def test_exhausted_connection_budget_does_not_start_a_resolver(self):
        with mock.patch.object(device_dns, '_lookup') as lookup, self.assertRaises(UnblockError) as caught:
            device_dns.confirm('198.18.0.1/16', threading.Event(), deadline=time.monotonic())
        self.assertEqual(caught.exception.code, 'tun_failed')
        lookup.assert_not_called()

    def test_only_the_systems_current_fake_range_counts(self):
        def answer(address):
            return (socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 0))

        calls = [socket.gaierror(), [], [answer('198.19.0.5')], [answer('198.18.0.8'), answer('192.168.64.1')],
                 [answer('198.18.0.9')]]
        with mock.patch.object(socket, 'getaddrinfo', side_effect=calls) as lookup:
            device_dns.confirm('198.18.0.1/16', threading.Event())
        self.assertEqual(lookup.call_count, len(calls))
        for call in lookup.call_args_list:
            self.assertEqual(call.args[1:], (None, socket.AF_INET, socket.SOCK_STREAM))

    def test_a_blocked_lookup_cannot_hold_a_stop_or_supply_the_next_answer(self):
        stop, release, finished = threading.Event(), threading.Event(), threading.Event()
        slots = threading.BoundedSemaphore(1)

        def blocked(name):
            stop.set()
            release.wait(5)
            finished.set()
            return ['198.18.0.5']

        with mock.patch.object(device_dns, '_slots', slots), mock.patch.object(device_dns, '_lookup', blocked):
            try:
                with self.assertRaises(UnblockError) as caught:
                    device_dns.confirm('198.18.0.1/16', stop)
                self.assertEqual(caught.exception.code, 'interrupted')
                self.assertFalse(finished.is_set())
                with mock.patch.object(device_dns, 'TIMEOUT', .05), self.assertRaises(UnblockError) as caught:
                    device_dns.confirm('198.18.0.1/16', threading.Event())
                self.assertEqual(caught.exception.code, 'tun_failed')
            finally:
                release.set()
                self.assertTrue(slots.acquire(timeout=5))
                slots.release()


class SessionTests(DeviceCase):
    def test_adapter_before_system_dns_never_announces_a_site_too_soon(self):
        self.health(tun='up', a=1)
        first, switched, sites = threading.Event(), threading.Event(), []

        def resolver(name):
            address = '198.18.0.5' if switched.is_set() else '192.168.64.1'
            first.set()
            return [address]

        def event(row):
            if row['event'] == 'node_found':
                sites.append(switched.is_set())
                first.set()

        self.lookup.side_effect = resolver
        session = self.session(on_event=event, kill_switch=True)
        options = profile.Options(tun=True, mode='blocked', domains=('visited.example.com',))
        states = []
        worker = threading.Thread(target=lambda: states.append(session.start([node('a')], options)))
        worker.start()
        try:
            self.assertTrue(first.wait(10))
            self.assertEqual(self.wall()[-1], ['opened'])
            self.assertEqual((session.state()['state'], sites), ('starting', []))
        finally:
            switched.set()
            worker.join(10)
        self.assertEqual(([state['state'] for state in states], sites), (['on'], [True]))
        names = [call.args[0] for call in self.lookup.call_args_list]
        self.assertGreaterEqual(len(names), 2)
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(name.endswith('.example.com.') and 'visited' not in name for name in names))

    def test_stale_resolver_fails_the_start_and_restores_the_machine(self):
        self.health(tun='up', a=1)
        self.lookup.return_value = ['203.0.113.1']
        session = self.session()
        with mock.patch.object(device_dns, 'TIMEOUT', .1):
            self.fails('tun_failed', session.start, [node('a')], profile.Options(tun=True))
        self.assertEqual(session.state()['state'], 'off')
        self.assertNotIn('node_found', [row['event'] for row in session.state()['events']])
        self.wait(lambda: not self.left())

    def test_device_dns_follows_the_adapter_not_the_choice_of_server(self):
        self.health(tun='up', a=1, b=2)
        near = self.enterContext(mock.patch.object(runtime, '_near_dns', return_value=()))
        session = self.session(kill_switch=False)
        rows = [node('a'), node('b')]
        session.start(rows, profile.Options(tun=True))
        self.assertTrue(self.lookup.called)
        self.lookup.reset_mock()
        session.select('b')
        self.lookup.assert_not_called()     # This changes a group in the same running adapter.
        session.reload(rows[1:])
        self.assertTrue(self.lookup.called)
        for reason in ('wake', 'network'):
            if reason == 'network':
                near.return_value = ('192.168.64.1',)
            waiting, ready = threading.Event(), threading.Event()

            def lookup(name):
                waiting.set()
                return ['198.18.0.5'] if ready.is_set() else []

            self.lookup.side_effect = lookup
            session.notify(reason)
            try:
                self.assertTrue(waiting.wait(5))
                self.assertEqual(session.state()['state'], 'starting')
            finally:
                ready.set()
            self.wait(lambda: session.state()['state'] == 'on')
        session.reload(rows, profile.Options())
        self.lookup.reset_mock()
        session.reload(rows[:1])
        self.lookup.assert_not_called()
        self.assertIsNone(session.state()['device'])

    def test_wake_timeout_keeps_the_filter_and_retries_before_reconnecting(self):
        self.health(tun='up', a=1)
        session = self.session(kill_switch=True)
        session.start([node('a')], profile.Options(tun=True))
        self.lookup.return_value = []
        with mock.patch.object(device_dns, 'TIMEOUT', .15):
            session.notify('wake')
            self.wait(lambda: session.state()['code'] == 'tun_failed')
            self.assertNotEqual(session.state()['state'], 'on')
            self.assertEqual([row[0] for row in self.wall()], ['clear', 'build', 'opened'])
            self.lookup.return_value = ['198.18.0.7']
            self.wait(lambda: session.state()['state'] == 'on')
        self.assertEqual(session.state()['restarts'], 0)

    def test_move_during_the_first_server_test_invalidates_the_first_dns_answer(self):
        self.health(tun='up', a=1)
        lookups = []
        session = self.session(on_event=lambda row: lookups.append(self.lookup.call_count)
                               if row['event'] == 'node_found' else None)
        original = session._test

        def move(*args, **kwargs):
            session._test = original
            session.notify('network')
            return original(*args, **kwargs)

        session._test = move
        self.assertEqual(session.start([node('a')], profile.Options(tun=True))['state'], 'on')
        self.assertEqual(len(lookups), 1)
        self.assertGreaterEqual(lookups[0], 2)

    def test_failed_dns_on_reload_confirms_the_restored_configuration(self):
        self.health(tun='up', a=1, b=2)
        session = self.session()
        session.start([node('a')], profile.Options(tun=True))
        with mock.patch.object(device_dns, 'confirm', side_effect=[UnblockError('tun_failed'), None]) as check:
            self.fails('tun_failed', session.reload, [node('b')])
            self.assertEqual(check.call_count, 2)
        self.assertEqual(fake.request(session.port), 'a')

    def test_one_question_one_session_and_nothing_left(self):
        self.health(tun='up', a=1, b=30)
        session = self.session()
        state = session.start([node('a'), node('b')], profile.Options(tun=True))
        self.assertEqual((state['state'], state['device'], state['current']['name']), ('on', 'on', 'a'))
        self.assertEqual(fake.request(state['port']), 'a')
        self.wait(lambda: session.state()['traffic']['down_total'] >= 40)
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
        self.assertEqual(self.wall()[-1][0], 'open')
        # In the other modes no site uses the bypass, even when it is on.
        for mode, sites in (('all', ()), ('except', ('a.example',))):
            session.reload([node('a')], profile.Options(tun=True, mode=mode, desync_port=1081, direct_domains=sites))
            self.assertEqual(self.wall()[-1][0], 'opened', mode)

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
from tests.unblock.connection import test_unblock_elevated as here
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

    def test_stop_before_first_start_never_asks_or_opens_device(self):
        session = self.session()
        session.stop()
        self.fails('interrupted', session.start, [node('a')], profile.Options(tun=True))
        self.assertEqual((self.questions, session.state()['state']), (0, 'off'))

    def test_cancel_during_helper_session_closes_channel_without_delivering(self):
        from proxy_workbench.unblock.connection import elevated_helper
        cancelled = [False]
        channel = mock.Mock()
        delivered = []

        def fake_session(**kwargs):
            cancelled[0] = True
            return channel

        device = elevated.Device(self.folder, cancelled=lambda: cancelled[0], ask=self.ask)
        with mock.patch.object(elevated_helper, '_allowed', lambda: True), \
                mock.patch.object(elevated_helper, 'state', lambda: dict(state='ready', works=True)), \
                mock.patch.object(elevated_helper, 'session', fake_session), \
                mock.patch.object(device, '_deliver', lambda *a, **k: delivered.append(a)), \
                mock.patch.object(elevated, '_summon', side_effect=AssertionError('must not prompt')):
            self.fails('interrupted', device._helped, self.binary)
        channel.close.assert_called_once()
        self.assertEqual(delivered, [])
        self.assertEqual(self.questions, 0)

    def test_windows_knock_stops_immediately_when_cancelled(self):
        from proxy_workbench.unblock.connection import elevated_helper_windows
        here = elevated_helper_windows.Windows()
        with mock.patch.object(here, '_wake', side_effect=AssertionError('must not wake')):
            self.fails('interrupted', here.knock, 45, lambda: True)

    def test_another_wish_takes_the_question_back(self):
        self.health(tun='up', a=1)
        session, taken = self.session(), []
        self.ask = lambda command, how: SimpleNamespace(passed=False, poll=lambda: None, cancel=lambda: taken.append(1),
                                                        finish=int)
        port = session.start([node('a')], profile.Options())['port']
        threading.Timer(.5, session.decline).start()
        self.fails('interrupted', session.reload, [node('a')], profile.Options(tun=True))
        # The connection without the adapter goes on.
        self.assertEqual((taken, session.state()['state'], session.state()['device'], fake.request(port)), ([1], 'on', None, 'a'))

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

    def test_a_silent_administrator_process_is_no_endless_wait(self):
        self.enterContext(mock.patch.object(elevated, 'HAND', .5))
        silent = ('import socket, sys\ns = socket.socket(socket.AF_UNIX)\ns.connect(sys.argv[2])\n'
                  's.sendall(%r)\nwhile s.recv(65536): pass')
        word = json.dumps(dict(open=host.PROTOCOL)).encode()
        for answer, step in ((b'', 'greeting'), (len(word).to_bytes(4, 'big') + word, 'approval')):
            with mock.patch.object(elevated, '_command', lambda *rest: [sys.executable, '-c', silent % answer, *rest]):
                self.assertEqual(self.fails('device_failed', self.device().__enter__).detail, step + ': EOFError')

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
        lan = self.message(options=dict(lan=True), password='twelve-signs')
        self.assertEqual(host.configuration(lan)[0]['authentication'], ['workbench:twelve-signs'])
        self.assertEqual(self.code(dict(lan, password='eleven-sign')), 'weak_secret')
        self.assertEqual(self.code(dict(good, listen=False)), 'invalid_port')

    def test_a_small_message_does_not_become_a_huge_document(self):
        """Guests and pairs name a server again and again, and each time the document holds all of it."""
        large = node('a', password='x' * 8000)
        for rows, code in ((dict(guests=[f'guest-{number:08d}>' + '>'.join([large.key] * 8) for number in range(1000)]), 'profile_too_large'),
                           (dict(pairs=[f'{large.key}:{large.key}'] * 4000), 'chain_repeats')):
            message = self.message(large, options=rows)
            self.assertLess(len(json.dumps(message)), 1 << 20)
            self.assertEqual(self.code(message), code)
        # What the application itself sends at once, see `runtime_guests.AT_ONCE`.
        host.configuration(json.loads(json.dumps(self.message(large, options=dict(
            guests=[f'guest-{number:08d}>{large.key}>{large.key}' for number in range(24)])))))

    def test_a_large_server_counts_as_often_as_it_is_named(self):
        """24 candidates at once are the usual measurement, and the largest server of the list is none of them."""
        headers = {f'X-{number}': 'x' * 8190 for number in range(64)}
        large = options.make(dict(type='trojan', server='large.example', port=443, password='p', network='ws', **{
            'ws-opts': dict(path='/', headers=headers)}), 'large')
        self.assertGreater(len(json.dumps(large.options)), 520_000)
        rows = [large, *(node(f'small-{number}') for number in range(4))]
        for number in (23, 24):
            message = self.message(*rows, options=dict(
                guests=[f'guest-{index:08d}>{rows[1].key}>{rows[2].key}' for index in range(number)]))
            config, _ = host.configuration(json.loads(json.dumps(message)))
            self.assertEqual(sum(item['name'].startswith('Guest-') for item in config['proxies']), 2 * number)
            self.assertLess(len(json.dumps(message)), 1 << 20)
            self.assertLess(len(profile.encode(config)), 1 << 20)
        named = self.message(*rows, options=dict(guests=[f'guest-{index:08d}>{rows[0].key}>{rows[0].key}' for index in range(24)]))
        self.assertEqual(self.code(named), 'profile_too_large')

    def test_both_sides_judge_a_password_and_a_size_by_one_rule(self):
        from proxy_workbench.unblock.service import auto
        service = SimpleNamespace(connection=SimpleNamespace(session=None, settings={}))
        for password, code in (('twelve-signs', None), ('x' * 255, None), ('x' * 256, 'weak_secret'), ('eleven-sign', 'weak_secret'),
                               ('a blank in it', 'weak_secret'), ('двенадцать-букв', 'weak_secret'), ('tab\tin-the-middle', 'weak_secret'),
                               (123456789012, 'weak_secret'), ('', 'lan_needs_password'), (None, 'lan_needs_password')):
            found = []
            for check in (lambda: host.configuration(self.message(options=dict(lan=True), password=password)),
                          lambda: auto.reached(service, dict(device=False, kill_switch=False), None, dict(port=8080, password=password)),
                          lambda: profile.build([node('a')], profile.Options(lan=True), mixed_port=8080, password=password)):
                try:
                    check()
                    found.append(None)
                except UnblockError as exc:
                    found.append(exc.code)
            self.assertEqual(found, [code] * 3, password)
        with mock.patch.object(profile, 'MAX_DOCUMENT', 2000):
            for check in (lambda: host.configuration(self.message(node('a', password='x' * 3000))),
                          lambda: profile.encode(dict(text='x' * 3000))):
                with self.assertRaises(UnblockError) as caught:
                    check()
                self.assertEqual(caught.exception.code, 'profile_too_large')
            tiny = node('a')
            with mock.patch.object(profile, 'guests', side_effect=AssertionError('built too much')):
                with self.assertRaises(UnblockError) as caught:
                    profile.build([tiny], profile.Options(guests=tuple(f'guest-{i:08d}>{tiny.key}' for i in range(15))),
                                  mixed_port=8080)
                self.assertEqual(caught.exception.code, 'profile_too_large')
            multibyte = node('a', password='ж' * 1200)
            with mock.patch.object(profile, 'guests', side_effect=AssertionError('built too much')):
                with self.assertRaises(UnblockError) as caught:
                    profile.build([multibyte], profile.Options(), mixed_port=8080)
                self.assertEqual(caught.exception.code, 'profile_too_large')

    def test_linux_serializes_final_document_before_changing_wall(self):
        class FakeWall:
            def __init__(self):
                self.calls, self.dns_guard, self.answers, self.multicast = [], False, (), False

            def prepare(self, tun):
                self.calls.append('prepare')
                tun.update({'iproute2-table-index': 123, 'iproute2-rule-index': 9000})

            def build(self, *args):
                self.calls.append('build')

            def open(self, *args):
                self.calls.append('open')
                return False

            def core_loading(self):
                self.calls.append('core_loading')

            def core_loaded(self):
                self.calls.append('core_loaded')

        wall = FakeWall()
        core = mock.Mock(number=1)
        core.child.poll.return_value = None
        fake_host = SimpleNamespace(wall=wall, folder='/tmp/none')
        server = host.Server(fake_host, mock.Mock())
        server._core = core
        message = self.message(node('a'), run=1, kill_switch=True, options=dict(platform='linux'))
        with mock.patch.object(host, 'PLATFORM', 'linux'):
            base_size = len(profile.encode(host.configuration(message)[0]))
            limit = base_size + 20
            with mock.patch.object(profile, 'MAX_DOCUMENT', limit):
                with self.assertRaises(UnblockError) as caught:
                    server._load(message)
        self.assertEqual(caught.exception.code, 'profile_too_large')
        self.assertEqual(wall.calls, ['prepare'])
        self.assertFalse(server._closed)
        core.call.assert_not_called()

    def test_openvpn_configuration_works_under_isolated_interpreter(self):
        """With and without `cryptography`, OpenVPN checks enforce strict anchored PEM/DER and return canonical nodes."""
        import base64
        import subprocess
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import dsa, rsa
        from cryptography.x509.oid import NameOID
        import datetime

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        dsa_key = dsa.generate_private_key(key_size=2048)
        now = datetime.datetime.now(datetime.timezone.utc)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'test-ovpn')])
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=10)).sign(key, hashes.SHA256()))
        ca_pem = cert.public_bytes(serialization.Encoding.PEM).decode()
        key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()
        dsa_pkcs8_pem = dsa_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                              serialization.NoEncryption()).decode()
        enc_key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.BestAvailableEncryption(b'secret')).decode()
        static_pem = ('-----BEGIN OpenVPN Static key V1-----\n'
                      + '\n'.join('00' * 16 for _ in range(16))
                      + '\n-----END OpenVPN Static key V1-----')
        v2_pem = ('-----BEGIN OpenVPN tls-crypt-v2 client key-----\n'
                  + base64.b64encode(b'\x11' * 300).decode()
                  + '\n-----END OpenVPN tls-crypt-v2 client key-----')

        def fake_pem(label, raw):
            return f'-----BEGIN {label}-----\n{base64.b64encode(raw).decode()}\n-----END {label}-----\n'

        cert_der = cert.public_bytes(serialization.Encoding.DER)
        dsa_trad_pem = fake_pem('DSA PRIVATE KEY', b'\x30\x03\x02\x01\x00')
        good = dict(type='openvpn', server='ovpn.example', port=1194, proto='udp', ca=ca_pem, cert=ca_pem, key=key_pem)
        bads = [
            dict(good, ca='/etc/passwd'),
            dict(good, key='not-a-key'),
            dict(good, key=enc_key_pem),
            dict(good, ca='/etc/shadow\n' + ca_pem),
            dict(good, cert='/etc/shadow\n' + ca_pem),
            dict(good, key='/etc/shadow\n' + key_pem),
            dict(good, **{'tls-auth': '/etc/shadow\n' + static_pem}),
            dict(good, **{'tls-crypt': '/etc/shadow\n' + static_pem}),
            dict(good, **{'tls-crypt-v2': '/etc/shadow\n' + v2_pem}),
            dict(good, ca=fake_pem('CERTIFICATE', b'\x30')),
            dict(good, ca=fake_pem('CERTIFICATE', b'0/etc/passwd')),
            dict(good, ca=fake_pem('CERTIFICATE', b'\x30\x82\x01\x00')),
            dict(good, ca=fake_pem('CERTIFICATE', b'\x30\x80\x00\x00')),
            dict(good, ca=fake_pem('CERTIFICATE', cert_der + b'TRAILING')),
            dict(good, key=dsa_trad_pem),
            dict(good, key=dsa_pkcs8_pem),
            dict(good, key=key_pem + '\n' + key_pem),
            dict(good, **{'remote-dns-resolve': True, 'dns': ['1.1.1.1#DIRECT']}),
            dict(good, **{'remote-dns-resolve': True, 'dns': ['dhcp://en0']}),
            dict(good, **{'remote-dns-resolve': True, 'dns': ['not a dns server /etc/passwd']}),
        ]
        # Verify with cryptography present in this interpreter.
        msg = dict(nodes=[dict(name='v', source='personal', options=dict(
            good, ca='\n  ' + ca_pem + '  \n',
            **{'remote-dns-resolve': True, 'dns': ['1.1.1.1', 'https://1.1.1.1/dns-query']}))],
                   options=dict(tun=True, platform=host.PLATFORM), port=7890, listen=0)
        cfg, _ = host.configuration(msg)
        self.assertTrue(cfg['proxies'][0]['ca'].startswith('-----BEGIN CERTIFICATE-----'))
        for idx, bad in enumerate(bads):
            with self.subTest(with_cryptography=idx):
                with self.assertRaises(UnblockError) as caught:
                    host.configuration(dict(msg, nodes=[dict(name='b', source='personal', options=bad)]))
                self.assertEqual(caught.exception.code, 'invalid_node')
        # Verify identical rejection under `python -I -S -B` without cryptography.
        script = (
            'import json, sys; sys.path.insert(0, sys.argv[1]); '
            'from proxy_workbench.unblock.connection import elevated_host as h; '
            'from proxy_workbench.unblock.nodes.model import UnblockError; '
            'good, bads = json.loads(sys.argv[2]); '
            'msg = dict(nodes=[dict(name="v", source="personal", options=good)], '
            'options=dict(tun=True, platform=h.PLATFORM), port=7890, listen=0); '
            'cfg, _ = h.configuration(msg); '
            'out = {"ok": cfg["proxies"][0]["ca"].startswith("-----BEGIN CERTIFICATE-----"), "bad": []};\n'
            'for b in bads:\n'
            '    try:\n'
            '        h.configuration(dict(msg, nodes=[dict(name="b", source="personal", options=b)]))\n'
            '        out["bad"].append("accepted")\n'
            '    except UnblockError as e:\n'
            '        out["bad"].append(e.code)\n'
            'print(json.dumps(out))'
        )
        done = subprocess.run([sys.executable, '-I', '-S', '-B', '-c', script, str(ROOT),
                               json.dumps([dict(good, ca='\n  ' + ca_pem + '  \n'), bads])],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result, dict(ok=True, bad=['invalid_node'] * len(bads)))

    def test_nothing_can_name_a_file(self):
        def row(kind, **more):
            return dict(name='x', source='personal', options=dict(dict(type=kind, server='a.test', port=443), **more))

        path = '/etc/master.passwd'
        # A whole key for the parsers, which leave out every return. The core finds no `PRIVATE KEY` in it.
        torn = '-----BEGIN PRIVATE\r KEY-----\n%s\n-----END PRIVATE\r KEY-----\n' % base64.b64encode(b'0<' + bytes(60)).decode()
        with self.assertRaises(UnblockError) as caught:
            options.make(dict(type='ssh', server='a.test', port=22, username='u', **{'private-key': torn}))
        self.assertEqual(caught.exception.code, 'invalid_field')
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
        # Later defense-in-depth inside host._node when build/limits are bypassed.
        with (mock.patch.object(host.Node, 'build', side_effect=lambda opts, name='', source='personal': host.Node(name, opts, source)),
              mock.patch.object(host.limits, 'make', side_effect=lambda opts, name='', source='personal': host.Node(name, opts, source)),
              self.assertRaises(UnblockError) as caught):
            host._node(row('ssh', username='u', **{'private-key': torn}))
        self.assertEqual(caught.exception.code, 'unsupported_key_file')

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
        from tests.unblock.nodes import test_unblock_profile as samples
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

    def test_non_canonical_node_remaps_all_option_key_references(self):
        """When limits.make() changes a node's key (e.g. trojan with tls=True), every reference must remap."""
        raw_trojan = dict(type='trojan', server='t.example', port=443, password='pw', tls=True)
        raw_node = host.Node.build(raw_trojan, 't', 'personal')
        canon_node = host.limits.make(raw_trojan, 't', 'personal')
        self.assertNotEqual(raw_node.key, canon_node.key)
        entry_node = node('entry', server='e.example')
        raw_row = dict(name='t', source='personal', options=raw_trojan)
        entry_row = dict(name='entry', source='personal', options=entry_node.options)
        raw_key, raw_id = raw_node.key, raw_node.key[:16]

        # strangers: plain HTTP protection must NOT silently disappear.
        cfg, opts = host.configuration(dict(
            nodes=[raw_row],
            options=dict(tun=True, platform=host.PLATFORM, strangers=[raw_key], allow_plain_http=False),
            port=7890, listen=0))
        self.assertEqual(opts.strangers, (canon_node.key,))
        self.assertTrue(any(rule.startswith('DST-PORT,') and '/80/' in rule and rule.endswith(',REJECT')
                            for rule in cfg['rules']), cfg['rules'])

        # chain by short IDs.
        cfg, opts = host.configuration(dict(
            nodes=[entry_row, raw_row],
            options=dict(tun=True, platform=host.PLATFORM, chain=[entry_node.key[:16], raw_id]),
            port=7890, listen=0))
        self.assertEqual(opts.chain, (entry_node.key[:16], canon_node.key[:16]))
        self.assertEqual(len(cfg['proxies']), 2)

        # pairs by short IDs.
        _, opts = host.configuration(dict(
            nodes=[entry_row, raw_row],
            options=dict(tun=True, platform=host.PLATFORM, pairs=[f'{entry_node.key[:16]}:{raw_id}']),
            port=7890, listen=0))
        self.assertEqual(opts.pairs, (f'{entry_node.key[:16]}:{canon_node.key[:16]}',))

        # guests, country_exits, site_pins+pin_exits, site_paths, trial.
        _, opts = host.configuration(dict(
            nodes=[entry_row, raw_row],
            options=dict(
                tun=True, platform=host.PLATFORM,
                guests=[f'guestuser1>{raw_key}'],
                site_countries={'example.com': 'DE'},
                country_exits=[f'DE>{raw_key}'],
                site_pins={'pin.example': raw_id},
                pin_exits=[f'{raw_id}>{raw_key}'],
                two_paths=True,
                site_paths=[f'one.example>{raw_id}'],
                trial=[raw_id, 'chrome'],
            ),
            port=7890, listen=0))
        self.assertEqual(opts.guests, (f'guestuser1>{canon_node.key}',))
        self.assertEqual(opts.country_exits, (f'DE>{canon_node.key}',))
        self.assertEqual(opts.site_pins, {'pin.example': canon_node.key[:16]})
        self.assertEqual(opts.pin_exits, (f'{canon_node.key[:16]}>{canon_node.key}',))
        self.assertEqual(opts.site_paths, (f'one.example>{canon_node.key[:16]}',))
        self.assertEqual(opts.trial, (canon_node.key[:16], 'chrome'))


class CoreTests(unittest.TestCase):
    def test_nothing_is_said_to_a_stranger_at_the_port_of_the_core(self):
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


def rules(rows):
    """Rows of `ip rule` as (number, conditions, action), in the order in which the kernel looks at them."""
    found = []
    for row in rows:
        number, _, text = row.partition(':')
        words, conditions, action = text.split(), {}, ()
        while words:
            word = words.pop(0)
            if word == 'not':
                conditions['not'] = True
            elif word in ('unreachable', 'nop'):
                action = word,
            elif word in ('lookup', 'goto'):
                action = word, words.pop(0)
            elif word == 'suppress_prefixlength':
                action += words.pop(0),
            else:
                conditions[word] = words.pop(0)
        found.append((int(number), conditions, action))
    return sorted(found, key=lambda rule: rule[0])


def lookup(rules, tables, target, *, source=None, iif='lo', kind='tcp', port=443, mark=0, card=None, own=None, **_):
    """The card that the policy routing of Linux finds, 'refused' or None. `card` is that of SO_BINDTODEVICE.

    A refusal does not stop a socket with a card: the kernel takes the target for a neighbour of that card.
    """
    def inside(address, network):
        return ipaddress.ip_address(address) in ipaddress.ip_network(network, strict=False)

    def matches(rule):
        checks = dict(
            to=lambda value: inside(target, value), iif=lambda value: value == iif, fwmark=lambda value: int(value) == mark,
            oif=lambda value: value == card, ipproto=lambda value: value == kind, dport=lambda value: port is not None and int(value) == port,
            sport=lambda value: int(value) == own,
            # IPv6 never matches a source that is not chosen yet. For IPv4 it is 0.0.0.0.
            **{'from': lambda value: inside(source or '0.0.0.0', value) if '.' in target else source is not None and inside(
                source, value)})
        return all(checks[name](value) for name, value in rule.items() if name != 'not') != rule.get('not', False)

    jump = 0
    for number, conditions, (action, *more) in rules:
        if number < jump or not matches(conditions) or action == 'nop':
            continue
        if action == 'goto':
            jump = int(more[0])
        elif action == 'unreachable':
            return card or 'refused'
        else:
            least = int(more[1]) if len(more) > 1 else -1
            found = [(size, link) for network, link in tables[more[0]] if card in (None, link)
                     and inside(target, network) and (size := ipaddress.ip_network(network).prefixlen) > least]
            if found:
                return max(found)[1]
    return None


def leaves(rows, link, target, *, kind='tcp', port=443, mark=0, own=None, flags=0x02, **_):
    """What the filter behind these rules says about a packet."""
    protocol = dict(tcp=6, udp=17, icmp=1)[kind]
    checks = dict(card=lambda value: value == link, mark=lambda value: value == mark, port=lambda value: value == port,
                  protocol=lambda value: value == protocol, kind=lambda value: False, answer=lambda value: flags & value == value,
                  to=lambda value: ipaddress.ip_address(target) in ipaddress.ip_network(value))
    checks['from port'] = lambda value: value == own
    return next((verdict for conditions, verdict in rows if all(checks[name](value) for name, value in conditions)), 1)


class WallTests(unittest.TestCase):
    OUTSIDE = (*profile.ROUTE_PROBES, '198.51.100.7/32')

    def linux(self, table, calls=None, routes=None):
        """`ip rule` over a table of this test."""
        self.tags = {}

        def run(argv, text=None, *, limit=None):
            if calls is not None:
                calls.append(argv[1:])
            _, family, kind, verb, *rest = [word for word in argv if word not in ('-N', '-d')]
            if kind == 'route':
                self.assertEqual([verb, *rest], ['show', 'table', 'all'])
                return 0, (routes or {}).get(family, '')
            self.assertEqual(kind, 'rule')
            if verb == 'show':
                return 0, '\n'.join(row + self.tags.get((family, row), '') for row in table[family])
            number = rest[1]
            if verb == 'add':
                tag = ''
                if rest[-2] == 'proto':
                    tag = ' proto ' + rest.pop()
                    rest.pop()
                row = f'{number}:\t{" ".join(rest[2:])}'
                table[family].append(row)
                self.tags[family, row] = tag
            else:
                self.assertEqual(verb, 'del')
                row = next(row for row in table[family] if row.startswith(number + ':'))
                table[family].remove(row)
                self.tags.pop((family, row), None)
            return 0, ''

        self.loaded = []
        for target, name, value in ((host, '_run', run), (host.os, 'access', lambda *_: True),
                                    (host.Path, 'exists', lambda path: True),
                                    (linux.Filter, 'load', lambda _, rows: self.loaded.append(rows)),
                                    (linux.Filter, 'clear', lambda _: self.loaded.clear())):
            self.enterContext(mock.patch.object(target, name, value))
        return linux.Wall()

    def test_linux_foreign_priorities_survive_start_rebuild_and_stop(self):
        original = {f: ['8750:\tfrom all lookup 99', '8700:\tfrom all lookup 88', '8999:\tfrom all lookup 77']
                    for f in ('-4', '-6')}
        table = {f: rows[:] for f, rows in original.items()}
        calls = []
        wall = self.linux(table, calls)
        wall.clear()                    # Posix.open also does this on a fresh boot.
        self.assertEqual(table, original)
        for lan in (True, False):
            wall.build(self.OUTSIDE, lan, None)
            for f in table:
                self.assertEqual(table[f][:3], original[f])
                numbers = [row.partition(':')[0] for row in table[f]]
                self.assertEqual(len(numbers), len(set(numbers)))
                for row in table[f]:
                    if 'goto' in row:
                        self.assertIn(row.split('goto ')[1].split()[0], numbers[3:])
        wall.clear()
        self.assertEqual(table, original)
        self.assertTrue(all('proto' in call for call in calls if 'del' in call))

    def test_linux_numeric_ipproto_dump_preserves_foreign_rules_and_releases_dns(self):
        original = {f: ['8750:\tfrom all ipproto ipproto-17 dport 53 lookup 99 proto 4'] for f in ('-4', '-6')}
        table = {f: rows[:] for f, rows in original.items()}
        wall = self.linux(table)
        run = wall._ip

        def numeric(family, verb, *args):
            status, text = run(family, verb, *args)
            if verb == 'show':
                text = text.replace('ipproto udp', 'ipproto ipproto-17').replace('ipproto tcp', 'ipproto ipproto-6')
                text = text.replace('unreachable proto', '7 proto')
            return status, text

        with mock.patch.object(wall, '_ip', numeric):
            wall.answers = (22,)
            wall.build((), True, None)
            wall.build((), False, None)
            for rows in table.values():
                self.assertEqual(sum('dport 53' in row for row in rows), 5)
            wall.clear()
        self.assertEqual(table, original)

    def test_linux_8750_and_a_late_core_neighbour_survive_without_a_receipt(self):
        table = {'-4': ['8750:\tfrom all lookup 99'], '-6': []}
        wall = self.linux(table)
        wall.build((), False, None)
        table['-6'].append('9002:\tfrom all fwmark 0x5 lookup 2022')
        table['-4'].append('9002:\tfrom all lookup 2022')
        wall.clear()
        self.assertEqual(table, {'-4': ['8750:\tfrom all lookup 99', '9002:\tfrom all lookup 2022'],
                                 '-6': ['9002:\tfrom all fwmark 0x5 lookup 2022']})

    def test_linux_clear_cannot_take_an_unowned_nft_table_by_name(self):
        with mock.patch.object(linux.Filter, '_open') as opened, mock.patch.object(linux.Filter, '_send') as sent:
            linux.Filter().clear()
            linux.GatewayFilter().clear()
        sent.assert_not_called()
        opened.assert_not_called()

    @unittest.skipUnless(POSIX, 'iproute2 dumps on Unix')
    def test_linux_never_uses_a_partial_dump(self):
        cmd = [sys.executable, '-c', 'print("8750: from all lookup 99")']
        self.assertEqual(host._run(cmd, limit=8), (-1, ''))
        self.assertEqual(host._run(cmd, limit=64), (0, '8750: from all lookup 99\n'))
        wall = self.linux({'-4': [], '-6': []})
        with mock.patch.object(wall, '_ip', return_value=(2, '')), self.assertRaises(UnblockError):
            wall.prepare({})

    def test_linux_replacements_must_still_match_every_selector_and_the_owner(self):
        table, calls = {'-4': [], '-6': []}, []
        wall = self.linux(table, calls)
        wall.build((), False, None)
        changed = []
        for old, new in (('fwmark 20567', 'fwmark 20568'), ('lookup 2022', 'lookup 99'),
                         ('oif pwbopen0', 'oif pwbopen1'), ('dport 53', 'dport 54')):
            row = next(row for row in table['-4'] if old in row)
            table['-4'].remove(row)
            changed.append(row.replace(old, new) + ' proto ' + wall._proto)
        row = next(row for row in table['-4'] if 'nop' in row)
        table['-4'].remove(row)
        changed.append(row + ' proto 4')
        table['-4'].extend(changed)
        shared = table['-6'][1].split(':')[0] + ': from all fwmark 0x5 lookup 99'
        table['-6'].append(shared)
        wall.clear()
        self.assertEqual(table, {'-4': changed, '-6': [shared]})
        for call in calls:
            if 'del' in call:
                self.assertEqual(call[-2:], ['proto', wall._proto])
                self.assertGreater(len(call[call.index('del'):]), 5)
                self.assertNotIn(call[call.index('pref') + 1], {r.split(':')[0] for r in changed} if '-4' in call else ())

    def test_linux_mid_build_failure_rolls_back_successes_only(self):
        table = {'-4': ['8750: from all lookup 99'], '-6': []}
        wall = self.linux(table)
        run = wall._ip
        other = []

        def refuse(family, verb, *args):
            if family == 6 and verb == 'add' and 'fwmark' in args:
                other.append(f'{args[1]}: from all fwmark 0x5057 lookup main proto 4')
                table['-6'].extend(other)
                return 2, 'File exists'
            return run(family, verb, *args)

        with mock.patch.object(wall, '_ip', refuse), self.assertRaisesRegex(UnblockError, 'kill_switch_unavailable'):
            wall.build((), False, None)
        self.assertTrue(other)
        self.assertEqual((table, self.loaded), ({'-4': ['8750: from all lookup 99'], '-6': other}, []))
        wall.build((), True, None)
        wall.clear()
        self.assertEqual(table, {'-4': ['8750: from all lookup 99'], '-6': other})

    def test_linux_route_tables_and_the_core_window_are_shared_by_neither_family(self):
        table = {'-4': ['8750: from all lookup 2023', '9005: from all lookup 99'], '-6': ['9010: from all nop']}
        original = {f: list(rows) for f, rows in table.items()}
        calls = []
        wall = self.linux(table, calls, routes={'-6': 'default dev eth0 table 2022 proto static'})
        tun = {}
        wall.prepare(tun)
        self.assertEqual(tun, {'iproute2-rule-index': 9011, 'iproute2-table-index': 2024})
        wall.build((), False, None)
        self.assertTrue(all(any('lookup 2024' in row for row in rows) for rows in table.values()))
        self.assertNotIn('lookup 2022', str(table))
        wall.core_loading()
        table['-4'].extend(['9011: from all to 198.18.0.0/30 lookup 2024 proto 0',
                            '9012: not from all dport 53 lookup 254 suppress_prefixlength 0 proto 0',
                            '9012: from all iif pwbopen0 [detached] goto 9021 proto 0',
                            '9021: from all nop proto 0'])
        wall.core_loaded()
        self.assertTrue(wall.safe_to_stop())
        changed = ['9012: from all iif pwbopen0 goto 9021 proto 4', '9015: from all lookup 2024 proto 0']
        table['-4'].extend(changed)
        self.assertFalse(wall.safe_to_stop())
        with self.assertRaisesRegex(UnblockError, 'kill_switch_unavailable'):
            wall.prepare(tun)                     # A reload would also sweep those numbers.
        helper = host.Posix()
        helper._child, helper.wall = mock.Mock(), wall
        helper.interrupt()
        helper._child.kill.assert_called_once_with()
        helper._child.terminate.assert_not_called()
        wall.clear()
        self.assertEqual(table, {'-4': original['-4'] + changed, '-6': original['-6']})
        self.assertTrue(all('rule' in call or ('route' in call and 'show' in call) for call in calls))

    def test_linux_server_load_passes_free_indices_to_the_core_and_rechecks_routes(self):
        routes = {'-4': 'blackhole default table 2022'}
        table = {'-4': [], '-6': ['9010: from all lookup 99']}
        wall = self.linux(table, routes=routes)
        helper = SimpleNamespace(folder=None, wall=wall)
        server = host.Server(helper, mock.Mock())
        self.addCleanup(server._pool.shutdown)
        core = server._core = mock.Mock(number=1)
        core.child.poll.return_value = None
        core.call.return_value = (204, b'')
        item = node('a')
        msg = dict(run=1, port=8899, listen=8899, kill_switch=True, options=dict(tun=True, platform='linux'),
                   nodes=[dict(name=item.name, options=item.options, source=item.source)])
        with mock.patch.object(host, 'PLATFORM', 'linux'), mock.patch.object(host, 'has_ipv6', return_value=True):
            server._load(msg)
            config = json.loads(core.call.call_args.args[2]['payload'])
            self.assertEqual(config['routing-mark'], host.MARK)
            self.assertFalse(config['tun']['auto-redirect'])     # No nft or iptables redirection by Mihomo.
            self.assertEqual(config['tun']['iproute2-rule-index'], 9011)
            self.assertEqual(config['tun']['iproute2-table-index'], 2023)
            routes['-6'] = 'default dev eth0 table 2023'
            with self.assertRaisesRegex(UnblockError, 'kill_switch_unavailable'):
                server._load(msg)
            core.call.assert_called_once()
            self.assertTrue(self.loaded)
        wall.clear()
        self.assertEqual(table, {'-4': [], '-6': ['9010: from all lookup 99']})

    @unittest.skipUnless(POSIX, 'the administrator directory and file ownership on Unix')
    def test_linux_watcher_recovers_only_this_boot_and_namespace(self):
        table = {'-4': ['8750: from all lookup 99'], '-6': []}
        self.linux(table)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with mock.patch.object(linux.Wall, '_scope', return_value=['boot', 1]) as scope:
            watcher = linux.Wall(folder)           # Forked before the first add.
            wall = linux.Wall(folder)
            wall.prepare({})
            wall.build(self.OUTSIDE, True, None)
            wall.core_loading()
            table['-6'].extend(['9001: from all iif pwbopen0 goto 9010 proto 0', '9002: from all lookup 2022 proto 0'])
            wall.core_loaded()
            before = {f: list(rows) for f, rows in table.items()}
            saved = wall._journal.read_bytes()
            for other in (['reboot', 1], ['boot', 2]):
                scope.return_value = other
                fresh = linux.Wall(folder)
                self.assertFalse(fresh.recover())
                fresh.clear()
                self.assertEqual(before, table)
                wall._journal.write_bytes(saved)
            scope.return_value = ['boot', 1]
            tampered = json.loads(saved)
            tampered['rows'].append([4, 8750, 'lookup', '99', 'proto', '4'])
            for raw in (json.dumps(tampered).encode(), b'{', b'[' * 131073):
                wall._journal.write_bytes(raw)
                self.assertFalse(linux.Wall(folder).recover())
            wall._journal.write_bytes(saved)
            self.assertTrue(watcher.recover())
            watcher.clear()
            self.assertEqual(table, {'-4': ['8750: from all lookup 99'], '-6': []})

    @unittest.skipUnless(POSIX, 'the administrator directory and file ownership on Unix')
    def test_linux_kill_between_kernel_add_and_ack_or_during_core_load(self):
        table = {'-4': [], '-6': []}
        self.linux(table)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with mock.patch.object(linux.Wall, '_scope', return_value=['boot', 1]):
            wall = linux.Wall(folder)
            run = wall._ip

            def interrupted(family, verb, *args):
                result = run(family, verb, *args)
                if verb == 'add' and 'fwmark' in args:
                    table['-4'].append(f'{args[1]}: from all fwmark 0x5057 lookup 254 proto 4')
                    raise SystemExit
                return result

            with mock.patch.object(wall, '_ip', interrupted), self.assertRaises(SystemExit):
                wall.build((), False, None)
            watcher = linux.Wall(folder)
            self.assertTrue(watcher.recover())
            watcher.clear()
            foreign = ['8700: from all fwmark 0x5057 lookup 254 proto 4']
            self.assertEqual(table['-4'], foreign)
            wall = linux.Wall(folder)
            wall.prepare({})
            wall.core_loading()
            table['-4'].extend(['9000: from all to 198.18.0.0/30 lookup 2022 proto 0',
                                '9001: from all iif pwbopen0 goto 9010 [unresolved] proto 0'])
            table['-6'].append('9010: from all nop proto 0')    # No device or table matches for this family.
            watcher = linux.Wall(folder)
            self.assertTrue(watcher.recover())
            self.assertFalse(watcher.safe_to_stop())
            watcher.clear()
            self.assertEqual(table, {'-4': foreign, '-6': ['9010: from all nop proto 0']})

    def test_linux_numeric_dump_and_ip_arguments_describe_the_same_rule(self):
        for args, text in (
                ('to 198.51.100.7/32 lookup main', 'from all to 198.51.100.7 lookup 254'),
                ('fwmark 20567 lookup main', 'from all fwmark 0x5057 lookup 254'),
                ('iif pwbopen0 lookup main suppress_prefixlength 0',
                 'from all iif pwbopen0 [detached] lookup 254 suppress_prefixlength 0'),
                ('ipproto udp dport 53 unreachable', 'from all ipproto 17 dport 53 7'),
                ('from 0.0.0.0 goto 8751', 'from 0.0.0.0 goto 8751 [unresolved]')):
            self.assertEqual(linux.Wall._row(4, 8750, (args + ' proto 221').split()),
                             linux.Wall._row(4, 8750, (text + ' proto 221').split()))

    def test_linux_nft_collision_and_legacy_handle_replacement(self):
        import errno
        for kind, rows in ((linux.Filter, linux.filters((), True)), (linux.GatewayFilter, ())):
            with self.subTest(kind=kind), mock.patch.object(kind, '_open') as opened, \
                    mock.patch.object(kind, '_send', side_effect=OSError(errno.EEXIST, 'taken')) as sent:
                guard = kind()
                with self.assertRaises(OSError):
                    guard.load(rows)
                guard.clear()
                self.assertEqual(sent.call_count, 1)
                self.assertEqual(sent.call_args.args[1][:2], (0, 0x600))
                opened.return_value.close.assert_called_once()
            with mock.patch.object(kind, '_open'), mock.patch.object(kind, '_lookup', side_effect=[b'1' * 8, b'2' * 8]), \
                    mock.patch.object(kind, '_send', side_effect=[OSError(errno.EOPNOTSUPP, 'old'), None]) as sent:
                guard = kind()
                guard.load(rows)
                guard.clear()
                self.assertEqual(sent.call_count, 2)       # No third batch to delete the replacement.
            with mock.patch.object(kind, '_open') as opened, mock.patch.object(kind, '_send') as sent:
                guard = kind()
                guard.load(rows)
                guard.load(rows)
                self.assertEqual([msg[0] for msg in sent.call_args.args[1:3]], [2, 0])
                self.assertEqual(sent.call_args.args[2][1], 0x600)
                guard.clear()
                self.assertEqual(sent.call_count, 2)
                opened.return_value.close.assert_called_once()

    def test_linux_rules_come_before_those_of_the_core_and_go_with_the_session(self):
        strange = ['0:\tfrom all lookup local', '9001:\tnot from all dport 53 lookup main']
        calls, table = [], {'-4': strange[:], '-6': []}
        wall = self.linux(table, calls)
        tun = {}
        wall.prepare(tun)
        first = tun['iproute2-rule-index']
        self.assertGreater(first, 9001)
        wall.build(self.OUTSIDE, True, None)
        for family in (4, 6):
            rows = [row for row in table[f'-{family}'] if row not in strange]
            numbers = [int(row.partition(':')[0]) for row in rows]
            self.assertEqual(rows[0], '8999:\tnop')                # A jump to a missing rule does nothing.
            self.assertEqual(numbers[1:], sorted(set(numbers[1:])))
            self.assertLess(max(numbers), min(linux.Wall._CORE))
            self.assertEqual(rows[-2:], [f'{numbers[-2]}:\tlookup 2022', f'{numbers[-1]}:\tunreachable'])
            self.assertIn(f'\tfwmark {host.MARK} lookup main', ''.join(rows))
        self.assertIn('8700:\tto 192.0.2.0/24 lookup main', table['-4'])
        before = len(calls)
        wall.build(self.OUTSIDE, True, None)
        self.assertEqual(len(calls), before)                        # A new core finds the wall closed.
        wall.core_loading()
        core_rules = [f'{first + 1}:\tfrom all iif pwbopen0 goto {first + 10} proto 0',
                      f'{first + 2}:\tfrom all lookup 2022 proto 0', f'{first + 10}:\tfrom all nop proto 0']
        table['-6'].extend(core_rules)
        wall.core_loaded()
        wall.drop()                                                 # The kill switch is turned off in a running session.
        self.assertEqual((table, self.loaded), ({'-4': strange, '-6': core_rules}, []))
        wall.build(self.OUTSIDE, True, None)
        wall.clear()                                                # The core was killed and left it there.
        self.assertEqual(table, {'-4': strange, '-6': []})
        wall.build(self.OUTSIDE, False, None)
        self.assertNotIn('192.168.0.0/16', ' '.join(table['-4']))
        wall.open(self.OUTSIDE)                                     # Without the kill switch.
        self.assertNotIn('suppress_prefixlength', ' '.join(table['-4'][8:]))
        self.assertEqual([row for row in table['-6'] if 'lookup 2022' in row and 'dport 53' not in row], [])
        wall.clear()
        for tool, outside, trouble in (
                ('', self.OUTSIDE, None), ('ip', [f'198.51.100.{number}/32' for number in range(256)] * 2, None),
                ('ip', self.OUTSIDE, OSError(95, 'x'))):
            wall = linux.Wall()
            wall._tool = tool
            with mock.patch.object(linux.Filter, 'load', side_effect=trouble):
                with self.assertRaises(UnblockError) as caught:
                    wall.build(outside, True, None)
                self.assertEqual(caught.exception.code, 'kill_switch_unavailable')
                wall.open(outside)                                  # Only the promise of the kill switch needs it.
            self.assertEqual(table['-4'], strange)

    def test_linux_kernel_would_lead_nothing_past_the_adapter(self):
        """The rules of this wall and of the core in a model of the policy routing of Linux."""
        table, walls = {'-4': [], '-6': []}, {}
        wall = self.linux(table)
        for near in (False, True):
            wall.build(self.OUTSIDE, near, None)
            walls[near] = {family: rules(table[f'-{family}']) for family in (4, 6)}, self.loaded[-1]
        wall.open(self.OUTSIDE)
        walls[None] = {family: rules(table[f'-{family}']) for family in (4, 6)}, self.loaded[-1]
        # What sing-tun 0.4.30 of the pinned core adds, `rules()` in tun_linux.go.
        core = {4: rules([
            '9000: to 198.18.0.0/30 lookup 2022', '9001: not dport 53 lookup main suppress_prefixlength 0',
            '9001: iif pwbopen0 goto 9010', '9002: not iif lo lookup 2022', '9002: iif lo from 0.0.0.0 lookup 2022',
            '9002: iif lo from 198.18.0.0/30 lookup 2022', '9010: nop']), 6: rules([
                '9000: not dport 53 lookup main suppress_prefixlength 0', '9000: iif lo from fdfe:dcba:9876::/126 lookup 2022',
                '9001: iif pwbopen0 goto 9010', '9001: iif lo from ::/1 goto 9010', '9001: iif lo from 8000::/1 goto 9010',
                '9002: lookup 2022', '9010: nop'])}
        end = rules(['32766: lookup main'])
        own = [('0.0.0.0/0', 'eth0'), ('192.168.1.0/24', 'eth0'), ('172.17.0.0/16', 'docker0'), ('::/0', 'eth0'),
               ('2001:db9:1::/64', 'eth0'), ('fe80::/64', 'eth0')]
        # A router that wants to see the traffic (DHCP option 121, route information of IPv6): it names whole networks.
        pushed = [('1.0.0.0/8', 'eth0'), ('128.0.0.0/1', 'eth0'), ('0.0.0.0/1', 'eth0'), ('2000::/3', 'eth0')]
        adapter = [('0.0.0.0/0', 'tun'), ('::/0', 'tun')]

        def way(target, *, routes=own, on=True, alive=True, closed=True, near=True, **more):
            """Where a new connection goes. The kernel asks once more when the first answer has given it an address."""
            family = 6 if ':' in target else 4
            found = sorted([*(walls[near][0][family] if closed else []), *(core[family] if on else []), *end],
                           key=lambda rule: rule[0])
            tables = {'main': routes, '2022': adapter if alive else []}
            first = lookup(found, tables, target, **more)
            if first in ('tun', 'eth0') and 'source' not in more and more.get('iif', 'lo') == 'lo':
                chosen = {'tun': ('198.18.0.1', 'fdfe:dcba:9876::1'), 'eth0': ('192.168.1.5', '2001:db9:1::5')}[first]
                self.assertEqual(lookup(found, tables, target, source=chosen[family == 6], **more), first, target)
            if closed and more.get('iif', 'lo') == 'lo' and first == 'eth0' and not leaves(walls[near][1], first, target, **more):
                return 'dropped'
            return first

        self.assertEqual(way('1.1.1.1', routes=own + pushed, closed=False), 'eth0')     # The core alone.
        for routes in (own, own + pushed):
            for target in ('1.1.1.1', '203.0.113.9', '2606:4700::1111', '2001:db9:1::9'):
                for more in ({}, dict(kind='udp'), dict(kind='udp', port=53), dict(port=53), dict(kind='icmp', port=None),
                             dict(iif='docker0', source='172.17.0.2' if ':' not in target else 'fd00::2')):
                    with self.subTest(target=target, pushed=routes is not own, more=more):
                        self.assertEqual(way(target, routes=routes, **more), 'tun')
                        for state in (dict(alive=False), dict(alive=False, on=False), dict(on=False)):
                            self.assertIn(way(target, routes=routes, **state, **more), ('refused', 'tun'))
                            self.assertEqual(way(target, routes=routes, on=state.get('on', True), alive=False, **more), 'refused')
                # The core itself, and a program that insists on the real card.
                self.assertEqual(way(target, routes=routes, mark=host.MARK), 'eth0')
                for more in (dict(card='eth0'), dict(source='192.168.1.5' if '.' in target else '2001:db9:1::5')):
                    for alive in (True, False):
                        self.assertIn(way(target, routes=routes, alive=alive, **more), (
                            'dropped', *(('tun', 'refused') if ':' in target else ())))
            # The own network stays near, but not its DNS server. A private network somewhere else goes into the VPN.
            self.assertEqual(way('192.168.1.20', routes=routes), 'eth0')
            self.assertEqual(way('192.168.1.1', routes=routes, kind='udp', port=53), 'tun')
            self.assertEqual(way('192.168.1.1', routes=routes, kind='udp', port=53, iif='docker0', source='172.17.0.2'), 'tun')
            self.assertEqual(way('192.168.1.1', routes=routes, kind='udp', port=53, alive=False), 'refused')
            self.assertEqual(way('192.168.1.20', routes=routes, near=False), 'tun')
            self.assertEqual(way('fe80::1', routes=routes), 'eth0')
            self.assertEqual(way('10.9.9.9', routes=routes[:7]), 'tun')
            # systemd-resolved asks the server of the card itself. Without the kill switch it must not either.
            for near in (True, None):
                for more in (dict(card='eth0'), dict(source='192.168.1.5')):
                    self.assertEqual(way('192.168.1.1', routes=routes, near=near, kind='udp', port=53, **more), 'dropped')
                self.assertEqual(way('192.168.1.1', routes=routes, near=near, kind='udp', port=53, mark=host.MARK), 'eth0')
            self.assertEqual(way('1.1.1.1', routes=own + pushed, near=None), 'eth0')
            self.assertEqual(way('8.8.8.8', routes=routes, near=None, kind='udp', port=53), 'tun')
            # The core cannot add its routes when the kernel does not find their gateway in the adapter.
            for target in ('198.18.0.2', 'fdfe:dcba:9876::2'):
                near = routes + [('198.18.0.0/30', 'pwbopen0'), ('fdfe:dcba:9876::/126', 'pwbopen0'), ('198.18.0.0/15', 'eth0')]
                self.assertEqual(way(target, routes=near, on=False, alive=False, card='pwbopen0', port=None), 'pwbopen0')
                self.assertEqual(way('198.18.7.7', routes=near), 'tun')
            # Answers for a container, and the question about the real network that is asked while the VPN is on.
            for near in (False, True):
                self.assertEqual(way('172.17.0.2', routes=routes, iif='pwbopen0', source='1.1.1.1', near=near), 'docker0')
            self.assertEqual(way('192.0.2.1', routes=routes), 'eth0')
            # The check of `rp_filter` for an answer to the core. It asks the rules only, and the packet carries no mark.
            found = sorted([*walls[True][0][4], *core[4], *end], key=lambda rule: rule[0])
            self.assertEqual(lookup(found, {'main': routes, '2022': adapter}, '203.0.113.9', source='192.168.1.5',
                                    port=40000), 'eth0')

    def test_linux_lets_the_answers_of_named_ports_out_and_nothing_that_begins_here(self):
        """The SSH session of the administrator, from any public address, with the kill switch closed."""
        table = {'-4': [], '-6': []}
        wall = self.linux(table)
        routes = {'main': [('0.0.0.0/0', 'eth0'), ('::/0', 'eth0')], '2022': [('0.0.0.0/0', 'tun'), ('::/0', 'tun')]}
        core = {4: rules([
            '9000: to 198.18.0.0/30 lookup 2022', '9001: not dport 53 lookup main suppress_prefixlength 0',
            '9002: not iif lo lookup 2022', '9002: iif lo from 0.0.0.0 lookup 2022', '9010: nop']), 6: rules([
                '9000: not dport 53 lookup main suppress_prefixlength 0', '9001: iif lo from ::/1 goto 9010',
                '9001: iif lo from 8000::/1 goto 9010', '9002: lookup 2022', '9010: nop'])}

        def passes(target, on=True, **more):
            family = 6 if ':' in target else 4
            found = sorted([*rules(table[f'-{family}']), *(core[family] if on else []), *rules(['32766: lookup main'])],
                           key=lambda rule: rule[0])
            source = {4: '198.51.100.20', 6: '2001:db9:1::5'}[family]
            link = lookup(found, {**routes, **({} if on else {'2022': []})}, target, source=source, **more)
            return link == 'eth0' and bool(leaves(self.loaded[-1], link, target, **more))

        answer = dict(own=22, port=50123, flags=0x12)
        for target in ('203.0.113.9', '2606:4700::1111'):
            wall.answers = ()
            wall.build(self.OUTSIDE, True, None)
            self.assertFalse(passes(target, **answer))              # This is how the administrator lost his terminal.
            wall.answers = (22, 443)
            wall.build(self.OUTSIDE, True, None)                    # Other ports are another wall.
            for on in (True, False):                                # Also while no core runs.
                for flags in (0x12, 0x10, 0x18, 0x11):              # SYN with ACK, ACK, data, the end.
                    self.assertTrue(passes(target, on, **{**answer, 'flags': flags}))
                self.assertTrue(passes(target, on, **{**answer, 'own': 443}))
                for more in (dict(flags=0x02), dict(own=8080), dict(kind='udp'), dict(port=53, own=40000)):
                    self.assertFalse(passes(target, on, **{**answer, **more}), more)
        self.assertEqual(linux.filters(self.OUTSIDE, True), linux.filters(self.OUTSIDE, True, answers=()))
        # `tcp flags & ack == ack`: load one byte at 13 of the TCP header, keep one bit, compare.
        parts = linux._condition('answer', 0x10)
        self.assertEqual([part[8:].split(b'\0')[0] for part in parts], [b'payload', b'bitwise', b'cmp'])

    @unittest.skipUnless(sys.byteorder == 'little', 'the numbers of netlink have the order of the processor')
    def test_filter_of_linux_is_the_one_that_a_real_kernel_has_shown(self):
        # `nft list ruleset` of Linux 6.12 printed these very rules. After a change look at them there again.
        rows = linux.filters(self.OUTSIDE, True)
        raw = b''.join(b''.join(linux._rule(*row)) for row in rows)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), '1b1588e49082f230752f7788331ca81f63b59d7793b5ad3341e68850d51f8481')
        self.assertEqual((rows[0], rows[-1]), (([('card', 'lo')], 1), ([], 0)))
        self.assertEqual([row for row in linux.filters((), True, everything=False) if row[1] == 0],
                         [([('protocol', 17), ('port', 53)], 0), ([('protocol', 6), ('port', 53)], 0)])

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

    def test_mac_dns_is_guarded_even_with_the_local_bypass(self):
        calls = []

        def run(argv, text=None):
            if text:
                calls.append(text)
            if '-s' in argv:
                return 0, 'anchor "com.apple/*" all'
            if '-E' in argv:
                return 0, 'Token : 5'
            return 0, 'inet 198.18.0.1' if argv[0] == '/sbin/ifconfig' else ''

        with mock.patch.object(host, '_run', run), mock.patch.object(
                host.socket, 'if_nameindex', lambda: [(1, 'utun3')], create=True):
            wall = host.MacWall()
            self.assertTrue(wall.open(self.OUTSIDE))
            with mock.patch.object(wall, '_load', return_value=False), self.assertRaises(UnblockError):
                wall.opened()
            wall.opened()
            before, after = calls
            self.assertNotIn('utun', before)
            self.assertIn('pass out quick on utun3', after)
            for text in calls:
                self.assertTrue(all('port 53' in line for line in text.splitlines()))
                self.assertIn('block return out quick on ! lo0 proto { tcp, udp } to any port 53', text)
            wall.build(('192.168.64.1/32',), True, None)
            full = calls[-1]
            self.assertLess(full.index('port 53'), full.index('192.168.64.1/32'))
            with mock.patch.object(wall, '_load', return_value=False), self.assertRaises(UnblockError):
                wall.open(self.OUTSIDE)
            self.assertTrue(wall._load())
            self.assertEqual(calls[-1], full)
            wall.drop()
            self.assertIsNone(wall._now)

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
        for link in (None, 'utun7'):
            text = host.MacWall().rules((), False, link, dns_only=True)
            done = subprocess.run(['/sbin/pfctl', '-n', '-v', '-R', '-o', 'none', '-f', '-'], input=text.encode(),
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
            self.assertEqual(done.returncode, 0)
            self.assertTrue(all('port = 53' in line for line in done.stdout.decode().splitlines()))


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
        from proxy_workbench import __main__
        from proxy_workbench.desktop.updates import portable_profile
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
        def system(link, *others):
            table = ('Destination        Gateway            Flags               Netif Expire\n'
                     'default            link#20            UCSg                 %s\n127                127.0.0.1          UCS  lo0\n' % link
                     + ''.join(f'default            192.168.1.1        UGScIg               {other}\n' for other in others))
            return lambda argv, text=None: (0, table if argv[0].endswith('netstat') else (
                f'   route to: 8.8.8.8\n  interface: {link}\n      flags: <UP>\n'))

        with mock.patch.object(elevated.sys, 'platform', 'darwin'):
            for links, expected in (
                    (('en0',), False), (('utun4',), True), (('utun4', 'en0'), True), (('bridge100',), False),
                    # The line of a home without a router, also with the adapters that macOS makes for itself.
                    (('ppp0',), False), (('ppp0', 'utun0', 'utun1'), False),
                    # A VPN of the system settings, over a card and over such a line.
                    (('ppp0', 'en0'), True), (('ppp1', 'ppp0'), True), (('ipsec0', 'en0'), True)):
                with mock.patch.object(host, '_run', system(*links)):
                    self.assertEqual(elevated.other_vpn(), expected, links)

    def test_a_ppp_line_on_linux_is_not_a_vpn(self):
        def files(links, links6):
            head = 'Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n'
            rows = ''.join(f'{link}\t00000000\t0101A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0\n'
                           f'{link}\t0001A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0\n' for link in links)
            six = ''.join(f'{"0" * 32} 00 {"0" * 32} 00 {"0" * 32} 00000400 00000001 00000000 00000003 {link:>8}\n'
                          for link in (*links6, 'lo'))
            text = {'route': head + rows, 'ipv6_route': six, 'uevent': 'INTERFACE=x\n'}
            return lambda path, *_, **__: text[path.name]

        with mock.patch.object(elevated.sys, 'platform', 'linux'), \
                mock.patch.object(elevated, '_source', lambda family, target: str(family)), \
                mock.patch.object(elevated.Path, 'exists', lambda path: False):
            for links, links6, expected in (
                    (('eth0',), ('eth0',), False), (('ppp0',), ('ppp0',), False), (('ppp0',), ('eth0',), False),
                    (('ppp0', 'wlan0'), ('wlan0',), True), (('eth0',), ('ppp0', 'eth0'), True), (('tun0',), ('eth0',), True)):
                first = {socket.AF_INET: links[0], socket.AF_INET6: links6[0]}
                with mock.patch.object(elevated.Path, 'read_text', files(links, links6)), \
                        mock.patch.object(elevated, '_linux_link', lambda family, source: first[family]):
                    self.assertEqual(elevated.other_vpn(), expected, (links, links6))

    def test_ipv6_that_windows_has_turned_off_is_not_used(self):
        def registry(value):
            def query(key, name):
                self.assertEqual(name, 'DisabledComponents')
                if value is None:
                    raise FileNotFoundError
                return value, 4
            return SimpleNamespace(HKEY_LOCAL_MACHINE=1, OpenKey=lambda *_: tempfile.TemporaryFile(), QueryValueEx=query)

        with mock.patch.object(host.sys, 'platform', 'win32'), mock.patch.object(host.socket, 'socket'):
            for value, expected in ((None, True), (0, True), (0x20, True), (1, True), (0x10, False), (0x11, False),
                                    (0xFF, False), (0xFFFFFFFF, False), ('255', True)):
                with mock.patch.dict(sys.modules, winreg=registry(value)):
                    self.assertEqual(host.has_ipv6(), expected, value)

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

    def test_windows_dns_only_before_the_adapter_then_allow_its_link(self):
        from proxy_workbench.unblock.connection import elevated_windows as windows
        wall = windows.Wall('core.exe')
        api = mock.Mock()
        api.ConvertInterfaceAliasToLuid.return_value = 0
        with mock.patch.object(windows, '_dll', return_value=api), mock.patch.object(wall, '_call'), \
                mock.patch.object(wall, '_condition', side_effect=lambda field, match, kind, value: (field, value)), \
                mock.patch.object(wall, '_add') as add:
            self.assertTrue(wall.open(()))
            rows = [call.args for call in add.call_args_list]
            for family in (4, 6):
                self.assertEqual([row[3:] for row in rows if row[:3] == (windows._BLOCK, 9, family)], [
                    ((windows._PROTOCOL, protocol), (windows._PORT, 53)) for protocol in (6, 17)])
            self.assertTrue(all((windows._PORT, 53) in row[3:] for row in rows))
            self.assertFalse(any(row[1] == 13 for row in rows))
            add.reset_mock()
            wall.opened()
            self.assertEqual([(call.args[:3], call.args[3][0], call.args[4]) for call in add.call_args_list], [
                ((windows._PERMIT, 13, family), windows._LINK, (windows._PORT, 53)) for family in (4, 6)])
            wall.drop()
            api.FwpmEngineClose0.assert_called_once()

    def test_only_a_pipe_of_the_application_is_opened(self):
        from proxy_workbench.unblock.connection import elevated_windows as windows
        good = r'\\.\pipe\proxy-workbench-' + 'a1' * 16
        with mock.patch.object(windows, '_dll', side_effect=ZeroDivisionError):
            for endpoint in (good + r'\..\..\C:\Windows\win.ini', good + 'x', good + '\n', good.replace('.', 'server', 1),
                             r'\\.\pipe\other', r'\\.\C:', ''):
                with self.subTest(endpoint=endpoint), self.assertRaises(UnblockError):
                    windows.Host().connect(endpoint, 'S-1-5-21-1')
            with self.assertRaises(ZeroDivisionError):      # The first call of the system.
                windows.Host().connect(good, 'S-1-5-21-1')

    def test_a_ppp_line_is_not_a_vpn(self):
        from proxy_workbench.unblock.connection import elevated_windows as windows
        kinds = {1: 6, 2: 71, 3: 23, 4: 23, 5: 53, 6: 131, 7: 0}
        with mock.patch.object(windows, '_card', lambda index: (kinds[index], b'')):
            for links, expected in (({3}, True), ({3, 5, 6}, True), ({3, 1}, False), ({3, 2}, False), ({3, 4}, False),
                                    ({3, 7}, False)):
                self.assertEqual(windows._line(3, links), expected, links)

    def test_a_core_for_this_processor_is_alone_in_its_job(self):
        from proxy_workbench.unblock.connection import elevated_windows as windows
        with tempfile.TemporaryDirectory() as folder:
            for machine, processes in ((0x8664, 2), (0xAA64, 1)):
                core = bytearray(5000)
                core[60:64], core[128:134] = (128).to_bytes(4, 'little'), b'PE\0\0' + machine.to_bytes(2, 'little')
                Path(folder, 'core.exe').write_bytes(core)
                side, limits = windows.Host(), []
                side.folder, side._job = Path(folder), 5
                with mock.patch.object(windows, '_native', lambda: 0xAA64), \
                        mock.patch.object(windows, '_check', lambda done: done), \
                        mock.patch.object(windows, '_Limits', lambda **row: limits.append(row) or ctypes.c_int()), \
                        mock.patch.object(windows, '_dll', lambda name: mock.Mock()):
                    side.stored()
                self.assertEqual(limits, [dict(flags=0x2008, active=processes)])
            Path(folder, 'core.exe').write_bytes(bytes(5000))
            self.assertRaises(UnblockError, windows._machine, Path(folder, 'core.exe'))

    def test_variables_of_the_person_do_not_stay(self):
        from proxy_workbench.unblock.connection import elevated_windows as windows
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
        from proxy_workbench.unblock.connection import elevated_windows as windows
        for kind, size in ((windows._Filter, 200), (windows._Condition, 40), (windows._Session, 72), (windows._Sublayer, 72),
                           (windows._Execute, 112), (windows._Entry, 568), (windows._Limits, 144), (windows._Security, 24)):
            self.assertEqual(ctypes.sizeof(kind), size, kind.__name__)

    def test_pipe_admits_this_user_and_carries_both_ways(self):
        from proxy_workbench.unblock.connection import elevated_windows as windows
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
        big = []
        reader = threading.Thread(target=lambda: big.append(ours.receive(30)))
        reader.start()                          # A message that has no room waits for its reader.
        theirs.send(dict(body=body))
        reader.join(30)
        self.assertEqual(big, [dict(body=body)])
        ours.send(b'\0\1')
        receiver.join(30)
        self.assertEqual(found[1], b'\0\1')
        # Without a reader the end of the conversation frees the one who waits.
        threading.Timer(.5, theirs.end).start()
        with self.assertRaises(EOFError):
            theirs.send(dict(body=body))
        ours.close()
        with self.assertRaises(EOFError):
            theirs.receive(10)

    def test_pipe_of_somebody_else_is_refused(self):
        from proxy_workbench.unblock.connection import elevated_windows as windows
        listener = windows.Listener('proxy-workbench-' + os.urandom(8).hex())
        self.addCleanup(listener.close)
        for owner in ('S-1-5-32-544', 'S-1-5-18', windows.user()[:-1]):
            with self.assertRaises((UnblockError, OSError)) as caught:
                windows.Host().connect(listener.endpoint, owner)
            if isinstance(caught.exception, UnblockError):      # Later the only place is taken.
                self.assertEqual(caught.exception.code, 'not_allowed')

    def test_system_answers(self):
        from proxy_workbench.unblock.connection import elevated_windows as windows
        self.assertRegex(windows.user(), r'^S-1-')
        self.assertTrue((windows.system() / 'System32' / 'kernel32.dll').exists())
        self.assertIn(windows.metered(), (None, True, False))
        self.assertIn(windows.tunnelled(), (True, False))
        index = ctypes.c_uint32()
        target = (socket.AF_INET).to_bytes(2, 'little') + bytes(2) + bytes((8, 8, 8, 8)) + bytes(8)
        if not windows._dll('iphlpapi').GetBestInterfaceEx(ctypes.create_string_buffer(target, 16), ctypes.byref(index)):
            self.assertIn(index.value, windows._default_links(socket.AF_INET))
            self.assertTrue(windows._card(index.value)[0])
        self.assertIsInstance(windows._default_links(socket.AF_INET6), set)
        self.assertIn(windows._native(), (0x8664, 0xAA64))
        self.assertIn(windows._machine(windows.system() / 'System32' / 'kernel32.dll'), (0x8664, 0xAA64))
        self.assertIn(os.getpid(), windows._parents())
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            sock.listen()
            control = {'external-controller': '127.0.0.1:%d' % sock.getsockname()[1]}
            self.assertTrue(windows.Host.owns(os.getpid(), control))
            self.assertFalse(windows.Host.owns(os.getpid() + 1, control))


class GatewayWallTests(unittest.TestCase):
    def test_elevated_host_refuses_gateway_option(self):
        chosen = profile.Options(tun=True, platform=elevated.PLATFORM, gateway=True)
        message = dict(
            nodes=[dict(name='a', options=node('a').options, source='personal')],
            options={name: getattr(chosen, name) for name in chosen.__dataclass_fields__},
            port=7890, listen=0, password=None,
        )
        with self.assertRaises(UnblockError) as caught:
            host.configuration(json.loads(json.dumps(message)))
        self.assertEqual((caught.exception.code, caught.exception.detail), ('invalid_option', 'gateway'))

    def test_gateway_filters_and_netlink_batch(self):
        forward, incoming, output = linux.gateway_filters(('192.168.1.50/32', '10.88.0.0/24', 'fd00::/64'))
        self.assertEqual(forward[0], ([('family', 6)], linux.DROP))
        self.assertEqual(forward[1], ([('in card', profile.DEVICE)], linux.ACCEPT))
        self.assertIn(([('card', profile.DEVICE), ('from', '192.168.1.50/32')], linux.ACCEPT), forward)
        self.assertIn(([('card', profile.DEVICE), ('from', '10.88.0.0/24')], linux.ACCEPT), forward)
        self.assertNotIn(([('card', profile.DEVICE), ('from', 'fd00::/64')], linux.ACCEPT), forward)
        self.assertEqual(incoming[:2], [([('in card', 'lo')], linux.ACCEPT),
                                        ([('in card', profile.DEVICE)], linux.ACCEPT)])
        for proto in (linux._UDP, linux._TCP):
            drop_idx = incoming.index(([('protocol', proto), ('port', 53)], linux.DROP))
            allow_idx = incoming.index(([('protocol', proto), ('port', 53), ('from', '192.168.1.50/32')], linux.ACCEPT))
            self.assertLess(allow_idx, drop_idx)
        self.assertEqual(output, [([('protocol', linux._ICMP), ('kind', linux._ICMP_REDIRECT)], linux.DROP),
                                  ([('protocol', linux._ICMP6), ('kind', linux._ICMP6_REDIRECT)], linux.DROP)])

        sent = []
        gf = linux.GatewayFilter()
        with mock.patch.object(linux.Filter, '_open', return_value=object()), \
                mock.patch.object(linux.Filter, '_send', lambda _, sock, *msgs: sent.append(msgs)):
            gf.load(('192.168.1.50/32',))
        self.assertEqual(len(sent), 1)
        msgs = sent[0]
        # Exclusive table creation, forward chain, input chain, output chain, rules.
        self.assertEqual(msgs[0][:2], (0, 0x600))
        self.assertEqual([m[0] for m in msgs[:4]], [0, 3, 3, 3])
        self.assertTrue(all(m[0] == 6 for m in msgs[4:]))
        expected_rules = sum(len(part) for part in linux.gateway_filters(('192.168.1.50/32',)))
        self.assertEqual(len(msgs[4:]), expected_rules)
        # Verify 'family', 'from' (IPv4 offset 12, IPv6 offset 8) and 'in card' conditions encode cleanly.
        self.assertTrue(linux._condition('family', 6))
        self.assertTrue(linux._condition('from', '192.168.1.50/32'))
        self.assertTrue(linux._condition('from', 'fd00::1/128'))
        self.assertTrue(linux._condition('in card', profile.DEVICE))

    def test_the_wall_notes_whom_it_refuses_and_lets_only_the_home_see_its_page(self):
        forward, incoming, _ = linux.gateway_filters(('192.168.1.80/32',), ('192.168.1.50/32', '192.168.1.80/32'), True)
        sender = [('family', 4), ('from', '192.168.0.0/16')]
        self.assertEqual(forward[-1][1], linux.NOTE)                    # After every permission, and the policy refuses.
        self.assertIn((sender, linux.NOTE), forward)
        names = [('protocol', linux._UDP), ('port', 53)]
        self.assertLess(incoming.index((names + [('from', '192.168.1.80/32')], linux.ACCEPT)), incoming.index((names + sender, linux.NOTE)))
        self.assertLess(incoming.index((names + sender, linux.NOTE)), incoming.index((names, linux.DROP)))
        page = [('protocol', linux._TCP), ('port', 80)]
        self.assertEqual(incoming[-3:], [(page + [('from', '192.168.1.50/32')], linux.ACCEPT),
                                         (page + [('from', '192.168.1.80/32')], linux.ACCEPT), (page, linux.DROP)])
        rule = linux._rule_in('t', 'c', sender, linux.NOTE)[2]
        self.assertIn(b'dynset\0', rule)
        self.assertNotIn(b'immediate\0', rule)

    def test_an_old_kernel_gets_the_wall_without_the_notes(self):
        import errno
        sent = []

        class Sock:
            def close(self):
                sent.append('closed')

        def send(_filter, _sock, *messages):
            noted = any(kind == 9 for kind, _, _ in messages)
            sent.append(noted)
            if noted:
                raise OSError(errno.ENOENT, 'no such set')
        with mock.patch.object(linux.Filter, '_open', side_effect=Sock), mock.patch.object(linux.Filter, '_send', send):
            wall = linux.GatewayFilter()
            wall.load(('192.168.1.50/32',), pages=('192.168.1.50/32',), notes=True)
        self.assertEqual(sent, [True, 'closed', True, 'closed', False])
        self.assertEqual((wall.notes, wall.refused()), (False, {}))

    def test_a_refused_change_leaves_the_wall_as_it_is(self):
        """The table goes with its socket, and without the table the kernel would forward everything."""
        import errno
        events, broken = [], []

        class Sock:
            def settimeout(self, _seconds):
                pass

            def recv(self, _size):
                events.append('drained')
                raise BlockingIOError

            def close(self):
                events.append('closed')

        def send(_filter, sock, *messages):
            events.append(sock)
            if broken:
                raise OSError(errno.ENOBUFS, 'full')
        with mock.patch.object(linux.Filter, '_open', side_effect=Sock) as opened, mock.patch.object(linux.Filter, '_send', send):
            wall = linux.GatewayFilter()
            wall.load(('192.168.1.0/24',), notes=True)
            broken.append(1)
            with self.assertRaises(OSError):
                wall.load(('192.168.1.80/32',), notes=True)
            broken.clear()
            wall.load(('192.168.1.80/32',), notes=True)
        self.assertEqual(opened.call_count, 1)
        self.assertEqual((events.count('closed'), events.count('drained'), len(events)), (0, 1, 4))

    def test_the_refused_senders_are_read_from_the_answer_of_the_kernel(self):
        import struct

        def element(address, left):
            return linux._pack(1, [linux._pack(1, [linux._pack(1, address)]), linux._pack(8, b''),
                                   linux._pack(5, struct.pack('!Q', left))])

        def message(kind, body):
            return struct.pack('=IHHII', 20 + len(body), kind, 2, 1, 0) + struct.pack('!BBH', 1, 0, 0) + body
        rows = linux._pack(3, [element(b'\xc0\xa8\x01\x63', 530_000), element(b'\x0a\0\0\x07', 599_500)])
        answers = [message(10 << 8 | 12, linux._pack(1, 'proxy-workbench-gateway') + linux._pack(2, 'refused') + rows),
                   struct.pack('=IHHIIi', 20, 3, 2, 1, 0, 0)]
        asked = []

        class Sock:
            def sendto(self, raw, _where):
                asked.append(raw)

            def recv(self, _size):
                return answers.pop(0)

            def close(self):
                pass
        wall = linux.GatewayFilter()
        wall._form = (2, True)
        with mock.patch.object(linux.Filter, '_open', side_effect=Sock):
            self.assertEqual(wall.refused(), {'192.168.1.99': 70.0, '10.0.0.7': 0.5})
        self.assertEqual(struct.unpack_from('=IHH', asked[0]), (len(asked[0]), 10 << 8 | 13, 0x301))

    def test_fallback_without_owner_flag_reopens_socket_on_queued_errors(self):
        import errno
        import struct

        def ack(code, seq):
            return struct.pack('=IHHIIiIHHII', 36, 2, 0, seq, 0, code, 16, 0, 0, seq, 0)

        class OldKernelSocket:
            def __init__(self, index):
                self.index = index
                self.closed = False
                self.queue = []

            def sendto(self, raw, _addr):
                if struct.unpack_from('=H', raw, 4)[0] == 10 << 8 | 1:
                    body = raw[16:] + linux._pack(4, struct.pack('!Q', 1234))
                    self.queue.append(struct.pack('=IHHII', len(body) + 16, 10 << 8, 0, 1, 0) + body)
                    return
                pos, has_owner, last_msg_seq = 0, False, 0
                while pos < len(raw):
                    size, kind, _flags, seq, _pid = struct.unpack_from('=IHHII', raw, pos)
                    if seq == 1:
                        attr_pos = pos + 20
                        while attr_pos + 4 <= pos + size:
                            alen, akind = struct.unpack_from('=HH', raw, attr_pos)
                            if alen < 4:
                                break
                            if akind == 2 and attr_pos + 8 <= pos + size:
                                has_owner = struct.unpack_from('!I', raw, attr_pos + 4)[0] == 2
                                break
                            attr_pos += (alen + 3) & ~3
                    if kind not in (0x10, 0x11):
                        last_msg_seq = seq
                    pos += max((size + 3) & ~3, 16)
                if has_owner:
                    # Linux < 5.12 returns EINVAL and leaves extra ENOENT error datagrams queued.
                    self.queue.extend([ack(-errno.EINVAL, 1), ack(-errno.ENOENT, 2), ack(-errno.ENOENT, 3)])
                else:
                    self.queue.append(ack(0, last_msg_seq))

            def recv(self, _size):
                if not self.queue:
                    raise OSError(errno.EAGAIN, 'empty')
                return self.queue.pop(0)

            def close(self):
                self.closed = True

        for label, make_filter, arg in (
            ('Filter', linux.Filter, linux.filters((), True)),
            ('GatewayFilter', linux.GatewayFilter, ('192.168.1.50/32',)),
        ):
            with self.subTest(label=label):
                sockets = []

                def open_sock():
                    sock = OldKernelSocket(len(sockets))
                    sockets.append(sock)
                    return sock

                filt = make_filter()
                with mock.patch.object(linux.Filter, '_open', side_effect=open_sock):
                    filt.load(arg)
                self.assertEqual(len(sockets), 2)
                self.assertTrue(sockets[0].closed)
                self.assertFalse(sockets[1].closed)
                self.assertIs(filt._socket, sockets[1])


if __name__ == '__main__':
    unittest.main()
