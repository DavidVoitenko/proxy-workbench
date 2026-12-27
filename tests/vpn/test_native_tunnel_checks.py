"""Rehearse the disposable-machine tunnel checks. No local filter, service or route changes."""
from contextlib import redirect_stderr, redirect_stdout
import ctypes
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from proxy_workbench.vpn.clients import profile_review as vpn_profile_review
from proxy_workbench.vpn.windows import service as vpn_windows_service
from proxy_workbench.vpn.exits import VpnError

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ROOT / 'packaging' / 'native_checks'
GUARD_SOURCE = (ROOT / 'native' / 'windows-tun' / 'guard_windows.go').read_text(encoding='utf-8')
HOSTED = {'GITHUB_ACTIONS': 'true', 'RUNNER_ENVIRONMENT': 'github-hosted'}


def load(name):
    spec = importlib.util.spec_from_file_location('native_check_' + name, CHECKS / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


win, mac = load('windows_tunnel'), load('macos_pf')


class Refusal(unittest.TestCase):
    def run_main(self, module, environ, *argv):
        err = io.StringIO()
        with (patch.dict(os.environ, environ, clear=True), redirect_stderr(err),
              patch('subprocess.Popen', side_effect=AssertionError('changed this machine'))):
            return module.main(list(argv)), err.getvalue()

    def test_owner_and_self_hosted_machines_are_never_touched(self):
        for module, platform in ((win, 'win32'), (mac, 'darwin')):
            for environ in ({}, {'GITHUB_ACTIONS': 'true'}, {'RUNNER_ENVIRONMENT': 'github-hosted'},
                            dict(HOSTED, GITHUB_ACTIONS='1'), dict(HOSTED, RUNNER_ENVIRONMENT='self-hosted')):
                with self.subTest(module=module.__name__, environ=environ):
                    with self.assertRaises(module.Refused):
                        module.require_disposable(environ, platform)
                    self.assertEqual(self.run_main(module, environ),
                                     (2, 'requires a disposable GitHub-hosted machine\n'))
            with self.assertRaises(module.Refused):
                module.require_disposable(HOSTED, 'linux')
            module.require_disposable(HOSTED, platform)

    def test_helper_modes_need_an_accepted_run(self):
        self.assertEqual(self.run_main(mac, {}, '--devices')[0], 2)
        with tempfile.TemporaryDirectory() as folder:
            code, message = self.run_main(win, HOSTED, '--rescue', folder)
            self.assertEqual((code, message), (2, 'no accepted run left a marker\n'))
            self.assertEqual(os.listdir(folder), [])


class Engine:
    """Win32 calls of Wfp against an in-memory table, with real ctypes structures."""

    def __init__(self, module):
        self.module = module
        self.calls = []
        self.refuse = {}
        self.objects = {}
        self.keep = []
        for name in ('FwpmFilter', 'FwpmProvider', 'FwpmSubLayer'):
            setattr(self, name + 'DeleteByKey0', lambda engine, key: self._delete(key))
        self.FwpmFilterGetByKey0 = lambda engine, key, out: self._get(key, out, win.FILTER_MISSING)
        self.FwpmProviderGetByKey0 = lambda engine, key, out: self._get(key, out, win.PROVIDER_MISSING)
        self.FwpmEngineOpen0 = lambda *args: 0
        self.FwpmEngineClose0 = lambda engine: self.calls.append('close')
        self.FwpmFreeMemory0 = lambda pointer: self.calls.append('free')

        def add(engine, row, security):
            self.objects[bytes(row._obj.key)] = row._obj
            return 0
        self.FwpmProviderAdd0 = add

    def _get(self, key, out, missing):
        row = self.objects.get(bytes(key))
        if row is None:
            return missing
        out._obj.contents = row
        return 0

    def _delete(self, key):
        number = key[15]
        self.calls.append(number)
        if number in self.refuse:
            return self.refuse[number]
        if self.objects.pop(bytes(key), None) is None:
            return {1: win.PROVIDER_MISSING, 2: win.SUBLAYER_MISSING}.get(number, win.FILTER_MISSING)
        return 0

    def put(self, number, *, flags=1, action=win.ACTION_BLOCK):
        row = win._Filter(id=1000 + number, flags=flags, action=action)
        self.objects[object_bytes(number)] = row

    def register(self, data):
        blob = ctypes.create_string_buffer(data, len(data))
        self.keep.append(blob)
        self.objects[object_bytes(1)] = win._Provider(
            data=win._Blob(len(data), ctypes.cast(blob, ctypes.c_void_p)))


def object_bytes(number):
    return win.object_key(number).bytes_le


class FilteringEngine(unittest.TestCase):
    def setUp(self):
        self.engine = Engine(win)
        self.enterContext(patch.object(ctypes, 'WinDLL', create=True, return_value=self.engine))

    def test_keys_and_layout_match_the_service(self):
        one, two, three, tail = re.search(
            r'Data1: 0x(\w+), Data2: 0x(\w+), Data3: 0x(\w+), Data4: \[8\]byte\{(.*?), n\}', GUARD_SOURCE).groups()
        data4 = bytes(int(value, 16) for value in tail.split(', '))
        for number in (1, 2, 3, 9):
            expected = struct.pack('<IHH', int(one, 16), int(two, 16), int(three, 16)) + data4 + bytes([number])
            self.assertEqual(object_bytes(number), expected)
        self.assertIn(f'wf.ProviderID(guardID({win.PROVIDER}))', GUARD_SOURCE)
        self.assertIn(f'wf.SublayerID(guardID({win.SUBLAYER}))', GUARD_SOURCE)
        self.assertIn(f'filter(byte({win.BLOCKS[0]}+i)', GUARD_SOURCE)
        self.assertEqual(tuple(int(n) for n in re.findall(r'\n\t\tfilter\((\d+), wf\.Layer', GUARD_SOURCE)),
                         win.SESSION)
        # FWPM_FILTER0 and FWPM_PROVIDER0 on 64-bit Windows.
        self.assertEqual((win._Filter.flags.offset, win._Filter.action.offset, win._Filter.id.offset,
                          ctypes.sizeof(win._Filter)), (32, 128, 176, 200))
        self.assertEqual((win._Provider.data.offset, ctypes.sizeof(win._Provider)), (40, 64))

    def test_reads_only_intact_persistent_blocks(self):
        with win.Wfp() as engine:
            self.assertEqual(engine.read(), win.Guard())
            self.engine.register(b'sealed receipt')
            for number in (3, 4):
                self.engine.put(number)
            self.engine.put(5, flags=0)
            self.assertEqual(engine.read(), win.Guard(b'sealed receipt', (1003, 1004), 1, False))
            for change in (dict(flags=0), dict(action=0x1002)):
                self.engine.put(4, **change)
                self.assertEqual(engine.read(), win.Guard(b'sealed receipt', (1003,), 1, True))
            del self.engine.objects[object_bytes(4)]
            self.assertTrue(engine.read().damaged)
        self.assertEqual(self.engine.calls[-1], 'close')
        self.assertGreater(self.engine.calls.count('free'), 5)

    def test_removal_lifts_the_blocks_first_and_retries_a_busy_sublayer(self):
        self.engine.register(b'receipt')
        for number in (3, 4):
            self.engine.put(number)
        self.engine.refuse = {2: 0x8032000A}  # FWP_E_IN_USE
        pauses = []

        def pause(seconds):
            pauses.append(seconds)
            if len(pauses) == 2:
                self.engine.refuse = {}

        self.assertEqual(win.remove_guard(pause=pause), {})
        self.assertEqual([n for n in self.engine.calls if type(n) is int][:4], [3, 4, 5, 6])
        self.assertEqual((pauses, self.engine.objects), ([1, 1], {}))
        self.engine.put(3)
        self.engine.refuse = {3: 5}
        self.assertEqual(win.remove_guard(attempts=2, pause=pauses.append), {3: '00000005'})

    def test_removal_survives_an_engine_that_is_busy_at_first(self):
        for number in (3, 4):
            self.engine.put(number)
        answers = [0x80320012, 0, 0]  # FWP_E_TIMEOUT while the service holds its transaction
        self.engine.FwpmEngineOpen0 = lambda *args: answers.pop(0)
        read = self.engine.FwpmProviderGetByKey0
        self.engine.FwpmProviderGetByKey0 = lambda *args: 0x80320012 if answers else read(*args)
        pauses = []
        self.assertEqual(win.remove_guard(pause=pauses.append), {})
        self.assertEqual((pauses, answers, self.engine.objects), ([1, 1], [], {}))
        self.engine.FwpmEngineOpen0 = lambda *args: 0x80320012
        self.assertEqual(win.remove_guard(attempts=3, pause=pauses.append), {0: 'engine_open_80320012'})

    def test_rehearsal_provider_is_visible_until_removed(self):
        with win.Wfp() as engine:
            engine.plant()
            self.assertEqual(engine.read(), win.Guard(registration=b''))
            self.assertNotEqual(engine.read(), win.Guard())
        self.assertEqual(win.remove_guard(pause=self.fail), {})


class WindowsObservations(unittest.TestCase):
    def table(self, *rows):
        def end(address, port):
            return struct.unpack('<I', socket.inet_aton(address))[0], socket.htons(port)
        return struct.pack('<I', len(rows)) + b''.join(
            struct.pack('<6I', state, *end(*local), *end(*remote), pid) for state, local, remote, pid in rows)

    def test_only_a_completed_core_handshake_counts(self):
        exit_, here = ('1.1.1.1', 443), ('10.1.0.4', 50001)
        for state, local, remote, pid, expected in (
                (5, here, exit_, 77, True), (11, here, exit_, 0, True), (3, here, exit_, 77, False),
                (5, here, exit_, 78, False), (5, here, ('1.1.1.1', 80), 77, False),
                (5, here, ('8.8.8.8', 443), 77, False), (11, ('10.1.0.4', 50000), exit_, 0, False)):
            with self.subTest(state=state, local=local, remote=remote, pid=pid):
                rows = win.tcp_rows(self.table((2, ('0.0.0.0', 135), ('0.0.0.0', 0), 4), (state, local, remote, pid)))
                self.assertEqual(rows[1], win.Row(state, local, remote, pid))
                self.assertIs(win.core_connection(rows, {('10.1.0.4', 50000)}, exit_, {77}), expected)

    def test_probe_distinguishes_open_refused_and_silent(self):
        self.assertTrue(win.loopback())
        with socket.create_server(('127.0.0.1', 0)) as server:
            port = server.getsockname()[1]
        self.assertNotIn(win.probe('tcp', '127.0.0.1', '127.0.0.1', port), ('open', 'timeout'))
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
            server.bind(('127.0.0.1', 0))
            target = server.getsockname()
            self.assertEqual(win.probe('udp', '127.0.0.1', *target, 0.05), 'timeout')
            query = server.recv(512)
            self.assertEqual((query[2:12], query[-4:]), (bytes.fromhex('01000001000000000000'), b'\0\1\0\1'))

            def reply():
                data, peer = server.recvfrom(512)
                server.sendto(data[:2] + b'\x81\x80', peer)

            worker = threading.Thread(target=reply)
            worker.start()
            self.assertEqual(win.probe('udp', '127.0.0.1', *target, 5), 'open')
            worker.join()

    def test_drops_are_counted_by_our_filter_ids(self):
        event = '<item><header/><classifyDrop><filterId>{}</filterId><layerId>13</layerId></classifyDrop></item>'
        raw = '<netEvents>' + ''.join(map(event.format, (1003, 7, 1004, 1003, ''))) + '</netEvents>'
        ours = {1003: 'ipv4', 1004: 'ipv6'}
        self.assertEqual(win.attributed_drops(raw.encode('utf-16'), ours), {'ipv4': 2, 'ipv6': 1})
        self.assertEqual(win.attributed_drops(raw.encode(), {}), {'ipv4': 0, 'ipv6': 0})
        self.assertIsNone(win.attributed_drops(b'not xml', ours))

    def test_installation_matches_the_reviewed_export_and_consent(self):
        raw = win.profile_bytes('93.184.216.34', '93.184.216.35', 8443)
        self.assertEqual(raw, (ROOT / 'native/windows-tun/testdata/public.json').read_bytes())
        vpn_profile_review.approved_default(win.profile_bytes('1.1.1.1', '8.8.8.8'), target='windows')
        digest = win.hashlib.sha256(raw).hexdigest()
        for target, lines in (('windows-amd64', 1), ('windows-amd64-compatible', 2)):
            files = win.installation(b'service', SimpleNamespace(target=target, size=5, sha256='ab'), b'core!', raw)
            self.assertEqual(set(files), {'service.exe', 'mihomo.exe', 'profile.json', 'profile.sha256',
                                          'guard.approval'})
            self.assertTrue(files['profile.sha256'].startswith(digest.encode() + b'\n'))
            self.assertEqual(files['profile.sha256'].count(b'\n'), lines)
            self.assertEqual(files['guard.approval'], b'pwb-wfp-v1 ' + files['profile.sha256'])

    def test_survey_keeps_only_destinations_that_work_before_the_guard(self):
        works = {('tcp', '8.8.8.8', 443), ('tcp', '9.9.9.9', 443), ('udp', '1.1.1.1', 53)}
        with patch.object(win, 'probe', side_effect=lambda kind, source, host, port:
                          'open' if (kind, host, port) in works else 'timeout'):
            self.assertEqual(win.survey('10.1.0.4'), (
                '10.1.0.4', ('8.8.8.8', 443), [('tcp', '9.9.9.9', 443), ('udp', '1.1.1.1', 53)]))
            works.intersection_update({('tcp', '8.8.8.8', 443)})
            with self.assertRaisesRegex(win.CheckError, 'no_baseline_connectivity'):
                win.survey('10.1.0.4')


class FakeWindows:
    """The documented behavior of the service. `fault` breaks one property at a time."""

    def __init__(self, fault=None, console=False):
        self.fault, self.console = fault, console
        self.calls, self.log, self.state = [], [], win.State('stopped')
        self.found = win.Guard()
        self.serial = 0
        self.restored = False

    def left(self):
        return 0  # one observation is enough, the fake changes state at once

    def absent(self):
        return self.fault != 'existing'

    def install(self):
        self.calls.append('install')

    def arm(self):
        self.calls.append('arm')
        return 0 if self.fault == 'unscheduled' else 180

    def plant(self):
        self.found = win.Guard(registration=b'')

    def rescue_now(self):
        self.calls.append('rescue')
        if self.fault == 'rescue':
            return
        self.log.append(dict(at=1, failures={}))
        self._down()
        self.found = win.Guard()

    def rescue_log(self):
        return self.log

    def _down(self, error=0):
        self.state = win.State('stopped', error=error)

    def start(self, resume=False):
        self.calls.append('resume' if resume else 'start')
        if resume and not self.found.registration:
            self.state = win.State('stopped', error=1066, specific=8)
            if self.fault == 'eager':
                self._up(b'new')
            return
        if self.fault == 'no route':
            self.state = win.State('stopped', error=1066, specific=6)
            self.found = win.Guard(b'x', (1, 2), 0)
            return
        self.serial += 1
        kept = self.found.registration if self.fault != 'replaced' else None
        self._up(kept or b'receipt %d' % self.serial)

    def _up(self, registration):
        self.state = win.State('active', 4000 + self.serial)
        self.found = win.Guard(registration, (1, 2), 5)

    def stop(self):
        self.calls.append('stop')
        self._down()
        if self.fault != 'sticky':
            self.found = win.Guard()

    def crash(self):
        self.calls.append('crash')
        self._down(win.CRASHED)
        self.found = win.Guard() if self.fault == 'volatile' else self.found._replace(session=0)

    def console_release(self):
        self.calls.append('console')
        if self.console:
            self.found = win.Guard()
            return 0
        return 0 if self.fault == 'remote release' else 2

    def service(self):
        return self.state

    def guard(self):
        return self.found

    def network(self):
        return ('up', 'adapter', 'adapter') if self.state.name == 'active' else ('missing', 'other', 'no_route')

    def attached(self):
        return self.state.name == 'active' or self.fault == 'adapter stays' and 'crash' in self.calls

    def core_pids(self):
        return {5000} if self.state.name == 'active' or self.fault == 'orphan' and 'crash' in self.calls else set()

    def direct(self):
        blocked = bool(self.found.blocks) and not (
            self.fault == 'leak' or self.fault == 'leak after crash' and self.state.error)
        return {'tcp:9.9.9.9:443': 'timeout' if blocked else 'open', 'udp:1.1.1.1:53': 'timeout'
                if blocked or self.found.blocks else 'open'}

    def foreign_exit(self):
        if self.state.name == 'active':
            return 'open' if self.fault == 'shared exit' else win.ACCESS_REFUSED
        return 'timeout'

    def loopback(self):
        return self.fault != 'loopback'

    def core_exit(self):
        return self.fault != 'core blocked'

    def at_console(self):
        return self.console

    def drops(self):
        return None

    def restore(self):
        self.restored = True
        return ['guard: still_present'] if self.fault == 'unrestored' else []


class WindowsScenario(unittest.TestCase):
    def play(self, machine):
        report = win.Report(out=lambda line: json.loads(line))
        try:
            win.run(machine, report)
        finally:
            self.assertTrue(machine.restored)
            self.assertEqual(report.rows[-1]['check'], 'restored')
        return report

    def test_full_cycle_arms_the_rescue_before_every_block(self):
        remote = FakeWindows()
        report = self.play(remote)
        self.assertEqual(remote.calls, [
            'install', 'arm', 'rescue', 'arm', 'resume', 'start', 'crash', 'resume', 'stop',
            'arm', 'start', 'crash', 'console', 'rescue'])
        self.assertGreater(sum(row.get('ok', False) for row in report.rows), 40)
        local = FakeWindows(console=True)
        self.play(local)
        self.assertEqual(local.calls[9:], ['arm', 'start', 'crash', 'console', 'arm', 'start', 'crash', 'rescue'])

    def test_each_broken_property_is_named_and_still_restored(self):
        for fault, check in {
                'existing': 'clean machine',
                'unscheduled': 'rehearsal: rescue is scheduled',
                'rescue': 'rehearsal: the SYSTEM task reports a release',
                'eager': 'resume without a guard is refused',
                'no route': 'start: service runs',
                'leak': 'start: direct traffic is refused',
                'shared exit': 'start: other programs cannot use the exit',
                'loopback': 'start: loopback works',
                'core blocked': 'start: the core reaches the exit',
                'orphan': 'crash: core and adapter are gone',
                'adapter stays': 'crash: core and adapter are gone',
                'volatile': 'crash: only the guard outlives the process',
                'leak after crash': 'crash: direct traffic stays refused',
                'replaced': 'resume: the registration is unchanged',
                'sticky': 'stop: no guard remains',
                'remote release': 'remote session cannot release the guard',
                'unrestored': 'restore'}.items():
            with self.subTest(fault=fault), self.assertRaises(win.CheckError) as caught:
                self.play(FakeWindows(fault))
            self.assertEqual(str(caught.exception), check)

    def test_nothing_is_blocked_without_a_working_rescue(self):
        for fault in ('unscheduled', 'rescue'):
            machine = FakeWindows(fault)
            with self.assertRaises(win.CheckError):
                self.play(machine)
            self.assertFalse({'start', 'resume'} & set(machine.calls))

    def test_interruption_restores_the_network(self):
        machine = FakeWindows()
        machine.crash = lambda: (_ for _ in ()).throw(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.play(machine)


class WindowsMachine(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.machine = win.Machine({}, ('1.1.1.1', 443), [], '10.1.0.4', self.folder / 'rescue')
        self.machine.root = self.folder / 'installed'
        self.commands = []
        self.answers = {}
        self.enterContext(patch.object(win.subprocess, 'run', side_effect=self.execute))

    def execute(self, command, **options):
        name = re.split(r'[\\/]', command[0])[-1]
        self.commands.append((name, tuple(command[1:]), options.get('env')))
        code, out = self.answers.get(name, (0, b''))
        return subprocess.CompletedProcess(command, code, out, b'')

    def test_countdown_is_registered_without_interpolating_paths(self):
        self.answers['powershell.exe'] = (0, b'179\r\n')
        with patch.dict(os.environ, {'PSModulePath': r'C:\Program Files\PowerShell\7\Modules', 'PWB_KEPT': '1'}):
            self.assertEqual(self.machine.arm(), 179)
        self.assertTrue(120 < self.machine.left() <= win.CYCLE_SECONDS < win.RESCUE_SECONDS == 180)
        (_, arguments, env), = self.commands
        script = win.base64.b64decode(arguments[-1]).decode('utf-16-le')
        self.assertNotIn(str(self.folder), script)
        self.assertEqual((env['PWB_FOLDER'], env['PWB_SECONDS'], env['PWB_PYTHON']),
                         (str(self.folder / 'rescue'), '180', sys.executable))
        self.assertIn(r"-UserId 'NT AUTHORITY\SYSTEM'", script)
        # Python started by PowerShell 7 hands down module paths that Windows PowerShell cannot load.
        self.assertNotIn('PSMODULEPATH', [name.upper() for name in env])
        self.assertEqual(env['PWB_KEPT'], '1')
        self.assertTrue((self.folder / 'rescue/armed').is_file())
        self.answers['powershell.exe'] = (1, b'Access is denied.')
        with self.assertRaisesRegex(win.CheckError, 'Access is denied'):
            self.machine.arm()

    def test_rescue_task_survives_until_the_guard_is_gone(self):
        self.answers['powershell.exe'] = (0, b'179')
        self.machine.arm()
        self.machine.installed = True
        self.machine.root.mkdir()
        marker = self.folder / 'rescue/armed'
        for outcome in ({3: '00000005'}, OSError('engine')):
            self.commands.clear()
            with patch.object(win, 'remove_guard', side_effect=[outcome]):
                failed = self.machine.restore()
            self.assertEqual(len(failed), 1, failed)
            self.assertEqual([name for name, _, _ in self.commands], ['taskkill.exe', 'sc.exe'])
            self.assertTrue(marker.is_file())
        self.commands.clear()
        with patch.object(win, 'remove_guard', return_value={}):
            self.assertEqual(self.machine.restore(), [])
        self.assertEqual(self.commands[-1][:2], ('schtasks.exe', ('/Delete', '/TN', win.TASK, '/F')))
        self.assertFalse(marker.exists() or self.machine.root.exists())

    def test_scheduled_rescue_stops_the_service_before_the_guard(self):
        self.machine.folder.mkdir()
        (self.machine.folder / 'armed').write_text('1')
        for failures, code in (({}, 0), ({3: '00000005'}, 1)):
            def remove():
                self.assertEqual(self.commands.pop()[1],
                                 ('/F', '/FI', 'SERVICES eq ProxyWorkbenchTunnel', '/IM', '*'))
                return failures
            self.assertEqual(win.rescue(self.machine.folder, run=self.execute, remove=remove), code)
            self.assertEqual(self.commands, [])
        self.assertEqual([row['failures'] for row in self.machine.rescue_log()], [{}, {'3': '00000005'}])
        # A service that cannot be stopped is no reason to keep the machine offline.
        for error in (subprocess.TimeoutExpired('taskkill', 30), OSError('taskkill')):
            removed = []
            self.assertEqual(win.rescue(self.machine.folder, run=lambda *a, **k: (_ for _ in ()).throw(error),
                                        remove=lambda: removed.append(1) or {}), 0)
            self.assertEqual((removed, self.machine.rescue_log()[-1]['kill']), ([1], type(error).__name__))

    def test_the_adapter_is_looked_for_in_both_families(self):
        for text, found in ((b' 19   0  9000  connected  PWBTUN0\r\n', True), (b' 14  10  1500  connected  Ethernet\r\n', False)):
            self.answers['netsh.exe'] = (0, text)
            self.assertIs(self.machine.attached(), found)

    def test_core_processes_are_read_from_the_task_list(self):
        self.answers['tasklist.exe'] = (0, b'"mihomo.exe","4120","Services","0","60,120 K"\r\n')
        self.assertEqual(self.machine.core_pids(), {4120})
        self.answers['tasklist.exe'] = (0, b'INFO: No tasks are running which match the specified criteria.\r\n')
        self.assertEqual(self.machine.core_pids(), set())

    def test_installation_is_private_before_any_file_is_written(self):
        root = self.folder / 'ProxyWorkbenchTunnel'
        self.machine.files = {'service.exe': b'service', 'profile.json': b'profile'}
        seen = []

        def execute(command, **options):
            seen.append((re.split(r'[\\/]', command[0])[-1], *command[1:], sorted(os.listdir(root))))
            return subprocess.CompletedProcess(command, 0, b'', b'')

        path = f'"{root / "service.exe"}"'
        with patch.object(vpn_windows_service, '_service_path', return_value=path), \
                patch.object(win.subprocess, 'run', side_effect=execute):
            self.machine.install()
        both = ['profile.json', 'service.exe']
        self.assertEqual(seen, [
            ('icacls.exe', str(root), '/inheritance:r', '/grant:r', '*S-1-5-18:(OI)(CI)F',
             '/grant:r', '*S-1-5-32-544:(OI)(CI)F', []),
            ('icacls.exe', str(root), '/setowner', '*S-1-5-32-544', '/T', both),
            ('sc.exe', 'create', 'ProxyWorkbenchTunnel', 'binPath=', path, 'type=', 'own', 'start=', 'demand',
             'obj=', 'LocalSystem', both)])
        self.assertEqual((root / 'profile.json').read_bytes(), b'profile')
        # An existing folder belongs to somebody else and must survive our recovery.
        other = win.Machine({}, ('1.1.1.1', 443), [], '10.1.0.4', self.folder / 'rescue')
        with (patch.object(vpn_windows_service, '_service_path', return_value=path),
              patch.object(win, 'remove_guard', return_value={}), self.assertRaises(FileExistsError)):
            try:
                other.install()
            finally:
                self.assertEqual(other.restore(), [])
        self.assertTrue(root.is_dir())

    def test_service_states_between_two_reads_are_not_failures(self):
        for code, expected in (('unavailable', win.State('unknown')), ('untrusted_installation', None)):
            with patch.object(self.machine, '_control', side_effect=VpnError(code)):
                if expected:
                    self.assertEqual(self.machine.service(), expected)
                else:
                    self.assertRaisesRegex(win.CheckError, code, self.machine.service)
        with patch.object(self.machine, '_control', return_value=('stopped', 0, 0, 1066, 8, 'path')):
            self.assertEqual(self.machine.service(), win.State('stopped', 0, 1066, 8))

    def test_core_exit_needs_a_new_connection_of_the_core(self):
        old, new = ('10.1.0.4', 50000), ('10.1.0.4', 50001)
        exit_ = ('1.1.1.1', 443)
        # A previous test's server threads can finish during this check.
        before = set(threading.enumerate())
        for rows, expected in (([win.Row(5, old, exit_, 77)], False), ([win.Row(5, new, exit_, 78)], False),
                               ([win.Row(5, old, exit_, 77), win.Row(5, new, exit_, 77)], True)):
            tables = iter([[win.Row(5, old, exit_, 77)]])
            asked, workers = [], set()

            def probe(*args):
                workers.add(threading.current_thread())
                asked.append(args)
                return 'open'

            with (patch.object(self.machine, '_tcp', side_effect=lambda: next(tables, rows)),
                  patch.object(self.machine, 'core_pids', return_value={77}),
                  patch.object(win, 'probe', side_effect=probe)):
                self.assertIs(self.machine.core_exit(0.05), expected)
            # Through the tunnel, so never from the physical address and never to the exit itself.
            self.assertEqual(set(asked), {('tcp', None, '8.8.8.8', 443, 1)})
            self.assertEqual(len(workers), 1)
            self.assertFalse(any(worker.is_alive() for worker in workers))
            self.assertEqual(set(threading.enumerate()) - before, set())

    def test_drop_evidence_never_decides_the_check(self):
        self.machine.folder.mkdir()
        output = self.machine.folder / 'netevents.xml'
        event = '<e><classifyDrop><filterId>{}</filterId></classifyDrop></e>'
        with patch.object(win, 'Wfp') as engine:
            read = engine.return_value.__enter__.return_value.read
            for found in (win.Guard(b'x', (8, 9), 5), win.Guard(b'x', (7,), 0, True), win.Guard()):
                read.return_value = found
                self.assertEqual(self.machine.guard(), found)
        output.write_text(event.format(8))  # left by an earlier cycle
        self.assertIsNone(self.machine.drops())

        def netsh(command, **options):
            output.write_text(f'<all>{event.format(9)}{event.format(7)}</all>')  # 7 came from a damaged guard
            return subprocess.CompletedProcess(command, 1, b'', b'')
        with patch.object(win.subprocess, 'run', side_effect=netsh):
            self.assertEqual(self.machine.drops(), {'ipv4': 0, 'ipv6': 1})
        for error in (subprocess.TimeoutExpired('netsh', 60), OSError('netsh')):
            with patch.object(win.subprocess, 'run', side_effect=error):
                self.assertIsNone(self.machine.drops())


SCRUB = 'scrub-anchor "com.apple/*" all fragment reassemble\n'


class PacketFilter(unittest.TestCase):
    def setUp(self):
        self.filter = mac.read_filter()

    def test_rules_come_from_the_helper_source(self):
        rules = self.filter.rules(mac.EXIT, mac.PORT, '7').splitlines()
        self.assertEqual(rules[:6], [
            'block drop out quick on ! utun7 inet6 all',
            'block drop out quick on ! utun7 inet from any to ! 93.184.216.34',
            'block drop out quick on ! utun7 inet proto tcp from any to 93.184.216.34 port != 8443',
            'block drop out quick on ! utun7 inet proto tcp from any to 93.184.216.34 user != 0',
            'block drop out quick on ! utun7 inet proto tcp from any to 93.184.216.34 user = unknown',
            'block drop out quick on ! utun7 inet all fragment'])
        self.assertEqual(len(rules), 7)
        numbers = re.fullmatch(r'block drop out quick on ! utun7 proto \{ (.*) \} all', rules[6])[1].split(', ')
        self.assertEqual([int(n) for n in numbers], [n for n in range(1, 256) if n != 6])
        self.assertEqual(self.filter.load, ('-a', self.filter.anchor, '-R', '-o', 'none', '-f', '-'))
        self.assertIn('-n', self.filter.dry)
        self.assertEqual(self.filter.show, ('-a', self.filter.anchor, '-s', 'rules'))
        source, strict = mac.HELPER.read_text(encoding='utf-8'), 'root.lines().next()'
        self.assertIs(self.filter.first_line, strict in source)
        self.assertFalse(mac.read_filter(source.replace(strict, 'root.lines().find(filter)')).first_line)
        for change in (('fn rules(', 'fn other('), ('(1..=255)', '(1..=254)'), ('const LOAD', 'const LOADED')):
            with self.assertRaisesRegex(mac.CheckError, 'unrecognized_helper_source'):
                mac.read_filter(source.replace(*change))

    def test_hook_position(self):
        conf = ('# comment\nscrub-anchor "com.apple/*"\nrdr-anchor "com.apple/*"\n'
                'anchor "com.apple/*"\nload anchor "x"\n')
        lines = mac.with_hook(conf, self.filter.hook).splitlines()
        self.assertEqual(lines[2:5], ['rdr-anchor "com.apple/*"', self.filter.hook, 'anchor "com.apple/*"'])
        self.assertEqual(mac.with_hook('', self.filter.hook), self.filter.hook + '\n')
        hook, enabled = self.filter.hook + '\n', 'Status: Enabled for 0 days 00:00:01'
        apple = 'anchor "com.apple/*" all\n'
        for info, root, first, accepted in (
                (enabled, hook + apple, True, True), (enabled, SCRUB + hook + apple, True, False),
                (enabled, apple + hook, False, False), (enabled, 'pass quick all\n' + hook, False, False),
                (enabled, hook + hook, False, False), (enabled, '', False, False),
                ('Status: Disabled', hook + apple, False, False)):
            with self.subTest(info=info, root=root):
                self.assertIs(mac.hook_first(info, root, self.filter.hook), first)
                for strict, expected in ((True, accepted), (False, first)):
                    source = self.filter._replace(first_line=strict)
                    self.assertIs(mac.helper_accepts(info, root, source), expected)

    @unittest.skipUnless(sys.platform == 'darwin' and Path(mac.PFCTL).is_file(), 'Apple pfctl')
    def test_apple_pfctl_parses_both_files_without_loading_them(self):
        self.assertIn('-n', self.filter.dry)
        result = subprocess.run([mac.PFCTL, *self.filter.dry], input=self.filter.rules(mac.EXIT, mac.PORT, '7'),
                                capture_output=True, text=True, timeout=10)
        lines = result.stdout.splitlines()
        self.assertEqual((result.returncode, len(lines)), (0, mac.LISTED_RULES), result.stderr)
        self.assertTrue(all(line.startswith('block drop out quick ') for line in lines))
        result = subprocess.run([mac.PFCTL, '-n', '-f', '-'], input=mac.with_hook(mac.CONF.read_text(),
                                self.filter.hook), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_packets_are_matched_by_flow(self):
        def v4(number, body):
            return (b'\0\0\0\2' + b'\x46' + bytes(8) + bytes([number]) + bytes(2) + socket.inet_aton('10.213.78.1')
                    + socket.inet_aton(mac.OTHER) + bytes(4) + body)

        ports = struct.pack('>HH', 50000, 8443)
        self.assertEqual(mac.parse_packet(v4(6, ports)), ('tcp', 50000, mac.OTHER, 8443))
        self.assertEqual(mac.parse_packet(v4(17, ports)), ('udp', 50000, mac.OTHER, 8443))
        self.assertEqual(mac.parse_packet(v4(1, b'\x08\0')), ('icmp', 0, mac.OTHER, 0))
        v6 = (b'\0\0\0\x1e' + b'\x60' + bytes(5) + b'\x11' + bytes(17)
              + socket.inet_pton(socket.AF_INET6, mac.OUTSIDE_PEER6))
        self.assertEqual(mac.parse_packet(v6 + ports), ('udp', 50000, mac.OUTSIDE_PEER6, 8443))
        for noise in (b'', b'\0\0\0\2', v4(2, b''), v4(6, b'\1'), v6[:20]):
            self.assertIsNone(mac.parse_packet(noise))
        echo = struct.unpack(f'>{len(mac._echo()) // 2}H', mac._echo())
        total = sum(echo)
        self.assertEqual((total & 0xffff) + (total >> 16), 0xffff)

    def test_capture_continues_when_reading_one_packet_unblocks_the_next(self):
        device = unittest.mock.Mock()
        device.recv.side_effect = [b'first', BlockingIOError(), b'next']
        ready = ([device], [], [])
        with patch.object(mac.select, 'select', side_effect=[ready, ready, ready, ([], [], [])]), \
                patch.object(mac.time, 'monotonic', return_value=0), patch.object(mac, 'parse_packet', bytes):
            self.assertEqual(mac.collect({'tunnel': (device, 'utun7')}), {'tunnel': [b'first', b'next']})

    def test_send_reports_the_source_port_that_left(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
            server.bind(('127.0.0.1', 0))
            server.settimeout(5)
            sport = mac.send('udp', *server.getsockname())
            self.assertEqual(server.recvfrom(100), (b'proxy-workbench-pf-check', ('127.0.0.1', sport)))
            # Only a SYN is needed. The connection is dropped before it can complete.
            self.assertGreater(mac.send('tcp', *server.getsockname()), 0)


class FakeMac:
    """A correct filter over the probe table. `fault` breaks one property at a time."""

    def __init__(self, fault=None):
        self.fault = fault
        self.source = mac.read_filter()
        self.calls, self.devices = [], {}
        self.anchor = ''
        self.hooked = False
        self.original = SCRUB + 'anchor "com.apple/*" all\n'
        self.restored = False

    def baseline(self):
        self.calls.append('baseline')

    def open_devices(self):
        self.devices = {'tunnel': 'utun7', 'outside': 'utun8'}

    def arm(self):
        self.calls.append('arm')
        return self.fault != 'no rescue'

    def install_hook(self):
        self.calls.append('hook')
        self.hooked = True

    def info(self):
        return 'Status: Enabled for 0 days' if self.hooked else 'Status: Disabled'

    def root_rules(self):
        hook = self.source.hook + '\n' if self.hooked else ''
        late = 'pass quick all\n' if self.hooked and self.fault == 'late hook' else ''
        return SCRUB + late + hook + 'anchor "com.apple/*" all\n'

    def rules(self):
        return self.source.rules(mac.EXIT, mac.PORT, '7')

    def compile(self):
        return self.anchor_for(self.rules())

    @staticmethod
    def anchor_for(text):
        return ''.join(f'block drop out quick {i}\n' for i in range(260)) if text.count('\n') > 1 else text

    def load(self, text):
        self.calls.append('load' if text.startswith('block') else 'clear' if not text else 'harmless')
        self.anchor = self.anchor_for(text)
        if self.fault == 'altered' and text.startswith('block'):
            self.anchor += 'pass out quick all\n'

    def show(self):
        return self.anchor

    def cleared(self):
        return self.anchor == ''

    def _blocked(self):
        return self.hooked and self.anchor.startswith('block')

    def probes(self):
        found = {item.name for item in mac.PROBES if item.allowed or not self._blocked()}
        if self._blocked() and self.fault == 'leak':
            found.add('user IPv6')
        if self._blocked() and self.fault == 'cut tunnel':
            found.discard('tunnel TCP')
        return {name for name in found if 'tunnel' in self.devices or not name.startswith('tunnel ')}

    def internet(self):
        return {'1.1.1.1': not self._blocked() or self.fault == 'internet', '8.8.8.8': False}

    def loopback(self):
        return True

    def drop_tunnel(self):
        self.calls.append('drop')
        del self.devices['tunnel']
        if self.fault == 'tied to tunnel':
            self.anchor = ''

    def rescue_now(self):
        self.calls.append('rescue')
        if self.fault == 'weak rescue':
            return True
        self.anchor, self.hooked = '', False
        return True

    def restore(self):
        self.restored = True
        return ['verify: rules_differ'] if self.fault == 'unrestored' else []


class MacScenario(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(mac, 'until', lambda ready, seconds: ready()))

    def play(self, machine):
        report = mac.Report(out=lambda line: json.loads(line))
        try:
            mac.run(machine, report)
        finally:
            self.assertTrue(machine.restored)
        return report

    def test_full_cycle_starts_the_countdown_before_every_block(self):
        machine = FakeMac()
        report = self.play(machine)
        self.assertEqual(machine.calls, [
            'baseline', 'arm', 'hook', 'harmless', 'rescue', 'arm', 'hook', 'load', 'rescue',
            'arm', 'hook', 'load', 'drop', 'clear'])
        # Apple's own scrub line precedes the hook. A helper that wants the very first line refuses it.
        for strict in (True, False):
            machine = FakeMac()
            machine.source = machine.source._replace(first_line=strict)
            accepted = [row['accepted'] for row in self.play(machine).rows if 'accepted' in row]
            self.assertEqual(accepted, [not strict] * 3)

    def test_each_broken_property_is_named_and_still_restored(self):
        for fault, check in {
                'no rescue': 'rehearsal: rescue is running',
                'late hook': 'rehearsal: the hook is the first filter rule',
                'weak rescue': 'rehearsal: the original rules are back',
                'altered': 'rescue: PF lists exactly the reviewed rules',
                'leak': 'rescue: only the tunnel and the exit connection leave',
                'cut tunnel': 'rescue: only the tunnel and the exit connection leave',
                'internet': 'rescue: direct Internet access is refused',
                'tied to tunnel': 'after a crash: only the tunnel and the exit connection leave',
                'unrestored': 'restore'}.items():
            with self.subTest(fault=fault), self.assertRaises(mac.CheckError) as caught:
                self.play(FakeMac(fault))
            self.assertEqual(str(caught.exception), check)


# A pfctl that keeps its state in files. It reports `Status` and echoes loaded rules.
PFCTL = '''#!/bin/sh
state={state}
echo "$*" >> "$state/calls"
[ -e "$state/fail" ] && [ "$(cat "$state/fail")" = "$*" ] && exit 1
case "$*" in
  "-s info") echo "Status: $(cat "$state/status") for 0 days";;
  "-s rules") cat "$state/root";;
  *"-s rules") cat "$state/anchor";;
  "-E") echo Enabled > "$state/status"; echo "Token : 42" >&2;;
  "-X 42"|"-d") echo Disabled > "$state/status";;
  *"-F rules") : > "$state/anchor";;
  *"-R -o none -f -") cat > "$state/anchor";;
  "-f "*) cat "$2" > "$state/root";;
esac
'''


@unittest.skipUnless(os.name == 'posix' and shutil.which('sh'), 'POSIX shell')
class MacMachine(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.state = self.folder / 'state'
        self.state.mkdir()
        self.put(status='Disabled\n', root='', anchor='')
        self.conf = self.folder / 'original.conf'
        self.conf.write_text('scrub-anchor "a"\nanchor "b"\n')
        self.pfctl = self.folder / 'pfctl'
        self.pfctl.write_text(PFCTL.format(state=self.state))
        self.pfctl.chmod(0o700)
        self.machine = self.new()
        self.machine.baseline()

    def new(self):
        machine = mac.Machine(mac.read_filter(), self.folder, sudo=(), pfctl=self.pfctl, conf=self.conf)
        self.addCleanup(lambda: machine._end(machine.watch))
        return machine

    def put(self, **files):
        for name, text in files.items():
            (self.state / name).write_text(text)

    def read(self, name):
        return (self.state / name).read_text()

    def blocked(self):
        self.assertTrue(self.machine.arm(120))
        self.machine.install_hook()
        self.machine.load('block all\n')
        self.assertEqual((self.read('status'), self.machine.show()), ('Enabled\n', 'block all\n'))
        self.assertIn(self.machine.source.hook, self.read('root'))

    def assert_original(self, status='Disabled\n'):
        self.assertEqual((self.read('anchor'), self.read('root'), self.read('status')),
                         ('', self.conf.read_text(), status))

    def test_restore_returns_pf_and_ends_the_countdown(self):
        self.blocked()
        watch = self.machine.watch
        self.assertEqual(self.machine.restore(), [])
        self.assert_original()
        self.assertIsNotNone(watch.poll())
        self.assertFalse(self.machine.log.exists())

    def test_countdown_stays_while_the_original_rules_are_not_confirmed(self):
        self.blocked()
        self.put(fail=f'-a {self.machine.source.anchor} -F rules')
        failed = self.machine.restore()
        self.assertEqual([row.split(':')[0] for row in failed], ['anchor', 'verify'])
        self.assertIsNone(self.machine.watch.poll())

    def test_a_vanished_anchor_counts_as_cleared_but_other_errors_do_not(self):
        for message, cleared in (('DIOCGETRULES: Invalid argument', True), ('Permission denied', False)):
            with patch.object(self.machine, 'pf', side_effect=mac.CheckError('pfctl_1: ' + message)):
                self.assertIs(self.machine.cleared(), cleared)

    def test_expired_countdown_lifts_a_block_without_this_process(self):
        self.blocked()
        self.machine.arm(0.2)  # on a busy machine it may expire before this returns
        self.machine.watch.wait(60)
        self.assert_original()
        self.assertEqual(self.machine.log.read_text(), 'released\n')

    def test_lost_parent_releases_the_filter_without_waiting_for_the_deadline(self):
        self.blocked()
        watch = self.machine.watch
        watch.stdin.close()
        self.assertEqual(watch.wait(10), 0)
        self.assert_original()
        self.assertEqual(self.machine.log.read_text(), 'released\n')

    def test_each_recovery_step_runs_even_after_a_failure(self):
        self.blocked()
        self.put(fail=f'-a {self.machine.source.anchor} -F rules', calls='')
        self.assertTrue(self.machine.rescue_now())
        self.assertEqual(self.read('calls').splitlines(), [
            f'-a {self.machine.source.anchor} -F rules', f'-f {self.conf}', '-d'])
        self.assertEqual(self.read('status'), 'Disabled\n')
        # After a rescue the next cycle must enable PF again.
        self.machine.install_hook()
        self.assertEqual(self.read('status'), 'Enabled\n')

    def test_pf_enabled_by_the_system_stays_enabled(self):
        self.put(status='Enabled\n')
        self.machine = self.new()
        self.machine.baseline()
        self.blocked()
        self.assertTrue(self.machine.rescue_now())
        self.assertNotIn('-d', self.read('calls').splitlines())
        self.assert_original('Enabled\n')

    def test_rearming_replaces_the_whole_previous_session(self):
        self.assertTrue(self.machine.arm(120))
        previous = self.machine.watch
        self.assertTrue(self.machine.arm(120))
        self.assertIsNotNone(previous.poll())
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                os.killpg(previous.pid, 0)
            except (ProcessLookupError, PermissionError):
                break
            time.sleep(0.02)
        else:
            self.fail('the previous countdown is still running')
        self.assertIsNone(self.machine.watch.poll())

    def test_probes_report_only_packets_that_reached_a_device(self):
        """The real protocol between both processes. Unix datagram pairs stand in for utun."""
        kernel, devices, blocked = {}, [], set()
        for name in ('utun7', 'utun8'):
            device, kernel[name] = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
            device.setblocking(False)
            self.addCleanup(kernel[name].close)
            self.addCleanup(device.close)
            devices.append((device, name))
        ports, here = iter(range(50000, 60000)), threading.current_thread()

        def emit(kind, host, port):
            sport = 0 if kind == 'icmp' else next(ports)
            sender = 'user' if threading.current_thread() is here else 'root'
            if (sender, kind, host, port) in blocked:
                return sport
            number = {'icmp': 1, 'tcp': 6, 'udp': 17}[kind]
            inside = host in (mac.TUNNEL_PEER, mac.TUNNEL_PEER6)
            if ':' in host:
                head = b'\0\0\0\x1e\x60' + bytes(5) + bytes([number]) + bytes(17) + socket.inet_pton(
                    socket.AF_INET6, host)
            else:
                head = b'\0\0\0\2\x45' + bytes(8) + bytes([number]) + bytes(6) + socket.inet_aton(host)
            kernel['utun7' if inside else 'utun8'].send(head + struct.pack('>HH', sport, port))
            return sport

        (ours, theirs), (answers, replies) = (os.pipe() for _ in range(2))
        requests, stdin = os.fdopen(ours), os.fdopen(theirs, 'w')
        stdout, answer = os.fdopen(answers), os.fdopen(replies, 'w')
        for stream in (requests, stdin, stdout, answer):
            self.addCleanup(stream.close)
        configured = []
        with (patch.object(mac, '_utun', side_effect=devices), patch.object(mac, 'send', side_effect=emit),
              patch.object(mac.subprocess, 'run', side_effect=lambda command, **options: configured.append(command)),
              patch.object(mac.time, 'sleep')):
            worker = threading.Thread(target=mac.serve, args=(requests, answer))
            worker.start()
            self.machine.root_side = SimpleNamespace(stdin=stdin, stdout=stdout, wait=worker.join)
            self.machine.devices = self.machine._answer()
            self.assertEqual(self.machine.devices, {'tunnel': 'utun7', 'outside': 'utun8'})
            self.assertEqual(self.machine.probes(), mac.ALL)
            blocked.update(item[1:5] for item in mac.PROBES if not item.allowed)
            self.assertEqual(self.machine.probes(), mac.ALLOWED)
            self.machine.drop_tunnel()
            self.assertEqual((devices[0][0].fileno(), list(self.machine.devices)), (-1, ['outside']))
            self.machine._close_devices()
        self.assertFalse(worker.is_alive())
        routes = [command[-3:] for command in configured if command[0] == '/sbin/route']
        self.assertEqual(routes, [(host, '-interface', 'utun8') for host in (mac.EXIT, mac.OTHER)])

    def test_device_process_loss_is_an_error(self):
        self.machine.root_side = SimpleNamespace(stdout=io.StringIO(''))
        with self.assertRaisesRegex(mac.CheckError, 'device_process_ended'):
            self.machine._answer()


if __name__ == '__main__':
    unittest.main()
