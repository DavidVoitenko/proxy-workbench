"""One real loopback socket. Synthetic process handles, security descriptors and profiles."""
from contextlib import contextmanager, nullcontext, redirect_stdout
import ctypes as c
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
from socketserver import ThreadingTCPServer
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn.wireguard import port, port_windows as win
from proxy_workbench.vpn.wireguard import port_job as job
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.windows.test_port_windows184 import _ADDR, _PID, _row, _Socks, Windows
from tests.vpn.wireguard.test_wireguard_profile import Case, FULL, PRIVATE, PEER_PUBLIC


_PASSWORD = 'temporary-fixture-password-123'
_USER = 'S-1-5-21-555-777-888-1000'
_ACL = f'O:{_USER}D:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FA;;;{_USER})'


class WindowsPort(Case):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.conf = self.home / 'client.conf'
        self.conf.write_text(FULL)
        self.binary = self.home / 'binary.exe'
        self.binary.write_bytes(b'fixture')
        self.binary.chmod(0o600)
        self.api = Windows()
        self.enterContext(patch.object(c, 'WinDLL', self.api.load, create=True))
        self.enterContext(patch.object(port, 'sys', SimpleNamespace(platform='win32')))
        self.enterContext(patch.object(win, 'sys', SimpleNamespace(
            version_info=(3, 13), getwindowsversion=lambda: SimpleNamespace(major=10))))
        self.enterContext(patch.object(win, '_local_paths'))
        self.native_identity = win._identity
        self.enterContext(patch.object(win, '_identity', return_value=_USER))
        self.descriptor = self.enterContext(patch.object(win, '_descriptor', return_value=_ACL))
        self.enterContext(patch.object(win, '_pin', side_effect=lambda path: nullcontext()))
        self.enterContext(patch.object(win.vpn_distribution, 'resolve_pinned', return_value=(
            self.binary, hashlib.sha256(b'fixture').hexdigest(), 'v1.19.35')))
        self.password = self.enterContext(patch.object(port, '_password', return_value=_PASSWORD))
        self.launch = self.enterContext(patch.object(job, 'run', side_effect=self.run_core))
        self.connect = win.socket.create_connection
        self.enterContext(patch.object(win.socket, 'create_connection', side_effect=self.track))
        self.args = ['wireguard-port', '--data', str(self.home), '--conf', str(self.conf),
                     '--allow', 'service.example.test=192.0.2.3:443', '--seconds', '1']
        self.events, self.results = [], []
        self.allow_all, self.foreign, self.invalid = False, False, False
        self.on_greeting = lambda: None

    def track(self, endpoint, **kwargs):
        self.assertEqual(endpoint[0], _ADDR)
        sock = self.connect(endpoint, **kwargs)
        source, target = sock.getsockname()[1], endpoint[1]
        owner = _PID + int(self.foreign and self.results == [False])
        self.api.rows = [_row(target), _row(target, source, owner), _row(source, target, os.getpid())]
        return sock

    @contextmanager
    def run_core(self, core, payload, *, check=False):
        self.assertEqual(core.read_bytes(), b'fixture')
        if check:
            self.events.append('check')
            yield SimpleNamespace(poll=lambda timeout: int(self.invalid))
            return
        self.events.append('start')
        config = json.loads(payload)
        self.assertEqual(config['rules'], ['NETWORK,UDP,REJECT',
                         'AND,((DOMAIN,service.example.test),(DST-PORT,443)),Personal', 'MATCH,REJECT'])
        self.assertEqual(config['proxies'][0]['peers'][0]['allowed-ips'], ['192.0.2.3/32'])
        self.assertEqual(config['hosts'], {'service.example.test': '192.0.2.3'})
        self.assertFalse(config['allow-lan'] or config['tun']['enable'] or config['dns']['enable'])
        self.assertEqual(config['authentication'], ['workbench:' + _PASSWORD])
        self.assertNotIn('DIRECT', str(config))
        self.assertNotIn('external-controller', config)
        number = config['mixed-port']
        self.api.rows = [_row(number)]
        with ThreadingTCPServer((config['bind-address'], number), _Socks) as mixed:
            mixed.method = b'\x05\x02'
            mixed.on_greeting = self.on_greeting
            mixed.password, mixed.results, mixed.allow_all = _PASSWORD.encode(), self.results, self.allow_all
            thread = threading.Thread(target=mixed.serve_forever, args=(.01,), daemon=True)
            thread.start()
            try:
                yield SimpleNamespace(pid=_PID, _handle=2**34, poll=lambda: None)
            finally:
                mixed.shutdown()
                thread.join(2)
                self.events.append('stop')

    def invoke(self, *extra, code=0):
        with redirect_stdout(StringIO()) as output:
            result = __main__.main([*self.args, *extra])
        self.assertEqual(result, code, output.getvalue())
        for literal in (_PASSWORD, PRIVATE, PEER_PUBLIC, _USER, str(self.conf), 'service.example.test', '192.0.2.3'):
            self.assertNotIn(literal, output.getvalue())
        return [json.loads(row) for row in output.getvalue().splitlines()]

    def test_preview_and_confirm_only_authenticate_on_loopback(self):
        preview, = self.invoke()
        self.password.assert_not_called()
        self.launch.assert_not_called()
        listening, closed = self.invoke('--confirm', preview['confirm'])
        self.assertEqual((listening['state'], listening['host'], listening['delivery'], closed['state']),
                         ('listening', _ADDR, 'unverified', 'closed'))
        self.assertEqual(self.events, ['check', 'start', 'stop'])
        self.assertEqual(self.results, [False, True])
        self.api.GetProcessId.assert_called_with(2**34)

    def test_ownership_loss_or_auth_failure_stops_before_announcement(self):
        for attr, reason in [('foreign', 'not_owned'), ('allow_all', 'auth_unconfirmed')]:
            with self.subTest(attr=attr), patch.object(self, attr, True):
                self.events.clear()
                self.results.clear()
                token = self.invoke()[0]['confirm']
                self.assertEqual(self.invoke('--confirm', token, code=2), [dict(ok=False, code=reason)])
                self.assertEqual(self.events, ['check', 'start', 'stop'])
                self.assertEqual(self.results, [False])

    def _replace_listener(self):
        row = self.api.rows[0]
        self.api.rows[0] = row[:24] + (124).to_bytes(8, 'little') + row[32:]

    def test_same_process_rebind_before_password(self):
        self.on_greeting = self._replace_listener
        token = self.invoke()[0]['confirm']
        self.assertEqual(self.invoke('--confirm', token, code=2), [dict(ok=False, code='not_owned')])
        self.assertEqual(self.results, [])
        self.assertEqual(self.events, ['check', 'start', 'stop'])

    def test_same_process_rebind_during_service_stops_job(self):
        token = self.invoke()[0]['confirm']
        with patch.object(port.time, 'sleep', side_effect=lambda _: self._replace_listener()):
            listening, error = self.invoke('--confirm', token, code=2)
        self.assertEqual(listening['state'], 'listening')
        self.assertEqual(error['code'], 'not_owned')
        self.assertEqual(self.events, ['check', 'start', 'stop'])

    def test_invalid_or_replaced_core_never_listens(self):
        token = self.invoke()[0]['confirm']
        self.invalid = True
        self.assertEqual(self.invoke('--confirm', token, code=2)[0]['code'], 'invalid_core_config')
        self.binary.write_bytes(b'changed')
        self.assertEqual(self.invoke('--confirm', token, code=2)[0]['code'], 'binary_mismatch')
        self.assertEqual(self.events, ['check'])

    def test_profile_changed_while_listening_stops_the_job(self):
        token = self.invoke()[0]['confirm']
        with patch.object(port.time, 'sleep', side_effect=lambda _: self.conf.write_text(FULL + '# edit')):
            listening, error = self.invoke('--confirm', token, code=2)
        self.assertEqual(listening['state'], 'listening')
        self.assertEqual(error['code'], 'profile_changed')
        self.assertEqual(self.events, ['check', 'start', 'stop'])

    def test_elevation_and_service_session_refused(self):
        for elevation, session in ((1, 1), (0, 0)):
            api = Mock()

            def info(token, kind, value, length, size):
                value._obj.value = {20: elevation, 12: session}[kind]
                size._obj.value = 4
                return 1

            api.GetTokenInformation.side_effect = info
            with (patch.object(c, 'WinDLL', return_value=api),
                  patch.object(win, '_identity', self.native_identity)):
                self.assertEqual(self.invoke(code=2)[0]['code'], 'ordinary_user_required')
            api.CloseHandle.assert_called_once()
            self.launch.assert_not_called()

    def test_limit_scope_and_revalidate_private_acl(self):
        for args in (['--allow', '192.0.2.4:443'], ['--conf', str(self.conf)], ['--at', '01:00'],
                     ['--group', 'deadbeefdeadbeef']):
            self.assertEqual(self.invoke(*args, code=2)[0]['code'], 'single_profile_and_service_required')
        token = self.invoke()[0]['confirm']
        for acl in (_ACL + '(A;ID;FR;;;BU)', _ACL.replace(_USER, 'S-1-5-99'), f'O:{_USER}D:NO_ACCESS_CONTROL'):
            self.descriptor.return_value = acl
            self.assertEqual(self.invoke(code=2)[0]['code'], 'private_conf_required')
        self.descriptor.return_value = f'O:{_USER}D:P(A;;FA;;;{_USER})'
        self.assertEqual(self.invoke('--confirm', token, code=2)[0]['code'], 'review_changed')
        self.password.assert_not_called()
        self.launch.assert_not_called()


class Job(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.CreateJobObjectW.return_value = 2**35
        self.api.WaitForSingleObject.return_value = 0
        self.enterContext(patch.object(job, '_kernel', return_value=self.api))
        self.native_spawn = job._spawn
        self.spawn = self.enterContext(patch.object(job, '_spawn', return_value=job._Child(self.api, 2**36, _PID)))
        self.write = self.enterContext(patch.object(job.os, 'write', return_value=6))

    def test_no_payload_without_job_membership(self):
        self.api.SetInformationJobObject.return_value = 0
        with self.assertRaisesRegex(VpnError, 'job_unavailable'), job.run(None, b'secret'):
            self.fail()
        self.spawn.assert_not_called()
        self.api.SetInformationJobObject.return_value = 1
        with self.assertRaisesRegex(VpnError, 'job_unavailable'), job.run(None, b'secret'):
            self.fail()
        self.write.assert_not_called()
        self.api.WaitForSingleObject.assert_called_once_with(2**36, 5000)

    def test_creation_must_assign_job_and_restrict_handle_inheritance(self):
        def size(attrs, count, flags, result):
            result._obj.value = 128
            return attrs is not None

        def create(exe, command, process, thread, inherit, flags, env, cwd, startup, info):
            self.assertEqual(exe, str(Path(cwd) / 'core.exe'))
            self.assertEqual(command.value, job.subprocess.list2cmdline([exe, '-d', cwd, '-f', '-']))
            self.assertTrue(inherit)
            self.assertEqual(flags, 0x08080400)
            opts = startup._obj
            self.assertEqual((opts.size, opts.flags, opts.stdin, opts.stdout, opts.stderr),
                             (112, 0x100, 100, 101, 101))
            self.assertTrue(opts.attributes)
            info._obj.process, info._obj.thread, info._obj.pid = 2**36, 2**37, _PID
            return 1

        self.api.InitializeProcThreadAttributeList.side_effect = size
        self.api.CreateProcessW.side_effect = create
        core = Path('temp fixture') / 'core.exe'
        crt = Mock(get_osfhandle=Mock(side_effect=[100, 101]))
        with (patch.dict(sys.modules, msvcrt=crt),
              patch.object(job.vpn_local_routes, '_windows_directory', return_value=Path('Windows/System32')),
              patch.object(os, 'set_handle_inheritable', create=True)):
            child = self.native_spawn(self.api, 2**35, core, False, 4)
        self.assertEqual((child._handle, child.pid), (2**36, _PID))
        self.assertEqual([(call.args[2], list(call.args[3])) for call in self.api.UpdateProcThreadAttribute.call_args_list],
                         [(0x2000D, [2**35]), (0x20002, [100, 101])])
        self.api.UpdateProcThreadAttribute.return_value = 0
        with self.assertRaisesRegex(VpnError, 'job_unavailable'), job._attributes(self.api, 2**35, 100, 101):
            self.fail()
        self.assertEqual(self.api.DeleteProcThreadAttributeList.call_count, 2)

    def test_limit_one_and_kill_on_close_even_on_error(self):
        self.api.IsProcessInJob.side_effect = lambda handle, obj, member: setattr(member._obj, 'value', 1) or 1
        with self.assertRaisesRegex(VpnError, 'fixture'), job.run(None, b'secret'):
            raise VpnError('fixture')
        self.write.assert_called_once()
        handle, kind, limits, size = self.api.SetInformationJobObject.call_args.args
        self.assertEqual((handle, kind, size), (2**35, 9, 144))
        self.assertEqual((limits._obj.flags, limits._obj.active), (0x2008, 1))
        self.assertEqual([x.args[0] for x in self.api.CloseHandle.call_args_list], [2**35, 2**36])
        self.api.WaitForSingleObject.return_value = job._WAIT_TIMEOUT
        with self.assertRaisesRegex(VpnError, 'cleanup_unconfirmed'), job.run(None, b'secret'):
            pass
