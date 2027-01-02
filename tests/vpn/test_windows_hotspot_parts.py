"""Unit tests for Windows hotspot WFP wall, PowerShell WinRT wrapper, actions and refresh."""
from __future__ import annotations

import base64
import ctypes as c
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.unblock.nodes.profile import Options
from proxy_workbench.unblock.service import actions, jobs, service
from proxy_workbench.vpn.windows import hotspot, hotspot_wall, hotspot_winrt


GUID = 'c03ebeb3-71a7-4e8d-a5a2-f7181bc8497d'
OWNER = 'a' * 64
RECORD = dict(off=True, before='1' * 64, vpn=77, guid=GUID, wifi=[34, 52], owner=OWNER)


def _guid_bytes(guid_struct):
    return bytes(guid_struct.raw)


def _struct_at(ptr, cls):
    return cls.from_address(ptr)


class _WinFunc:
    """Mutable callable mimicking a ctypes WinDLL function (supports argtypes/restype)."""

    def __init__(self, fn):
        self._fn = fn
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        return self._fn(*args)


def _hid(handle):
    return handle.value if isinstance(handle, c.c_void_p) else handle


class FakeWfp:
    """In-memory fake of fwpuclnt.dll used by hotspot_wall.Wall."""

    def __init__(self):
        self.next_handle = 10
        self.calls = []
        self.sessions = {}
        self.sublayers = []
        self.filters = []
        self.deleted_filters = []
        self.deleted_sublayers = []
        self.fail_filter_add = 0
        self.fail_delete_filter = {}
        self.fail_delete_sublayer = 0
        self.fail_close = 0
        self.aborted = 0
        self.committed = 0
        self.FwpmFilterDeleteByKey0 = _WinFunc(self._filter_delete)
        self.FwpmSubLayerDeleteByKey0 = _WinFunc(self._sublayer_delete)

    def FwpmEngineOpen0(self, server, authn, identity, session_ref, handle_ref):
        session = session_ref._obj
        handle = self.next_handle
        self.next_handle += 1
        self.sessions[handle] = dict(name=session.name, flags=session.flags, wait=session.wait, closed=False)
        handle_ref._obj.value = handle
        self.calls.append(('open', handle, session.flags))
        return 0

    def FwpmTransactionBegin0(self, handle, flags):
        self.calls.append(('begin', _hid(handle)))
        return 0

    def FwpmTransactionCommit0(self, handle):
        self.committed += 1
        self.calls.append(('commit', _hid(handle)))
        return 0

    def FwpmTransactionAbort0(self, handle):
        self.aborted += 1
        self.calls.append(('abort', _hid(handle)))
        return 0

    def FwpmEngineClose0(self, handle):
        hid = _hid(handle)
        self.calls.append(('close', hid))
        if hid in self.sessions:
            self.sessions[hid]['closed'] = True
        return self.fail_close

    def FwpmSubLayerAdd0(self, handle, layer_ref, sd):
        hid = _hid(handle)
        layer = layer_ref._obj
        self.sublayers.append(dict(
            handle=hid,
            key=_guid_bytes(layer.key),
            name=layer.name,
            flags=layer.flags,
            weight=layer.weight,
        ))
        self.calls.append(('sublayer_add', hid))
        return 0

    def FwpmFilterAdd0(self, handle, filter_ref, sd, id_out):
        if self.fail_filter_add:
            return self.fail_filter_add
        hid = _hid(handle)
        rule = filter_ref._obj
        conditions = []
        if rule.count and rule.conditions:
            array_type = hotspot_wall.win._Condition * rule.count
            for cond in array_type.from_address(rule.conditions):
                val_type = cond.value.type
                word = cond.value.word
                if val_type == 4:
                    word = c.c_uint64.from_address(word).value
                conditions.append((_guid_bytes(cond.field), cond.match, val_type, word))
        self.filters.append(dict(
            handle=hid,
            key=_guid_bytes(rule.key),
            name=rule.name,
            flags=rule.flags,
            layer=_guid_bytes(rule.layer),
            sublayer=_guid_bytes(rule.sublayer),
            weight=(rule.weight.type, rule.weight.word),
            action=rule.action,
            conditions=conditions,
        ))
        self.calls.append(('filter_add', hid))
        return 0

    def _filter_delete(self, handle, key_ref):
        key = _guid_bytes(key_ref._obj)
        self.deleted_filters.append(key)
        self.calls.append(('filter_del', _hid(handle), key))
        return self.fail_delete_filter.get(key, 0)

    def _sublayer_delete(self, handle, key_ref):
        key = _guid_bytes(key_ref._obj)
        self.deleted_sublayers.append(key)
        self.calls.append(('sublayer_del', _hid(handle), key))
        return self.fail_delete_sublayer


class WallTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeWfp()
        self.enterContext(patch.object(hotspot_wall.win, '_dll', return_value=self.fake))
        self.wall = hotspot_wall.Wall()

    def test_protect_creates_persistent_sublayer_and_four_blocks_per_wifi(self):
        self.wall.protect(RECORD)
        self.assertEqual(len(self.fake.sublayers), 1)
        sub = self.fake.sublayers[0]
        self.assertEqual(sub['flags'], 1)
        self.assertEqual(sub['weight'], 0xFFF1)
        self.assertEqual(sub['key'], _guid_bytes(hotspot_wall._key(OWNER, 'layer')))

        self.assertEqual(len(self.fake.filters), 8)
        expected_layers = [
            _guid_bytes(hotspot_wall._FORWARD[0]),
            _guid_bytes(hotspot_wall._FORWARD[1]),
            _guid_bytes(hotspot_wall._INBOUND[0]),
            _guid_bytes(hotspot_wall._INBOUND[1]),
        ]
        for idx, luid in enumerate(RECORD['wifi']):
            chunk = self.fake.filters[idx * 4:(idx + 1) * 4]
            self.assertEqual([item['layer'] for item in chunk], expected_layers)
            for num, item in enumerate(chunk):
                self.assertEqual(item['flags'], 1)
                self.assertEqual(item['action'], hotspot_wall.win._BLOCK)
                self.assertEqual(item['weight'], (1, 0))
                self.assertEqual(item['sublayer'], sub['key'])
                self.assertEqual(item['conditions'][0], (_guid_bytes(hotspot_wall.win._LINK), 0, 4, luid))
                if num == 2:
                    self.assertEqual(len(item['conditions']), 2)
                    self.assertEqual(item['conditions'][1], (_guid_bytes(hotspot_wall._LOCAL_PORT), 10, 2, 67))
                else:
                    self.assertEqual(len(item['conditions']), 1)

        self.assertEqual(self.fake.committed, 1)
        self.assertEqual(self.fake.aborted, 0)
        self.assertTrue(self.fake.sessions[10]['closed'])

    def test_protect_aborts_and_closes_handle_on_filter_error(self):
        self.fake.fail_filter_add = 0x80320001
        with self.assertRaises(OSError):
            self.wall.protect(RECORD)
        self.assertEqual(self.fake.committed, 0)
        self.assertEqual(self.fake.aborted, 1)
        self.assertTrue(self.fake.sessions[10]['closed'])

    def test_allow_uses_dynamic_session_and_close_detaches_atomically(self):
        self.wall.allow(RECORD, 52)
        self.assertEqual(self.fake.sessions[10]['flags'], 1)
        self.assertFalse(self.fake.sessions[10]['closed'])
        self.assertIsNotNone(self.wall._permit)
        self.assertEqual(len(self.fake.filters), 1)
        rule = self.fake.filters[0]
        self.assertEqual(rule['flags'], 0)
        self.assertEqual(rule['action'], hotspot_wall.win._PERMIT)
        self.assertEqual(rule['weight'], (1, 15))
        self.assertEqual(rule['layer'], _guid_bytes(hotspot_wall._FORWARD[0]))
        self.assertEqual(rule['conditions'], [
            (_guid_bytes(hotspot_wall.win._LINK), 0, 4, 52),
            (_guid_bytes(hotspot_wall._EGRESS), 0, 4, 77),
        ])

        self.wall.close()
        self.assertIsNone(self.wall._permit)
        self.assertTrue(self.fake.sessions[10]['closed'])
        calls_before = len(self.fake.calls)
        self.wall.close()
        self.assertEqual(len(self.fake.calls), calls_before)

    def test_close_clears_permit_even_when_engine_close_fails(self):
        self.wall.allow(RECORD, 52)
        self.fake.fail_close = 0x80320001
        with self.assertRaises(OSError):
            self.wall.close()
        self.assertIsNone(self.wall._permit)
        self.assertTrue(self.fake.sessions[10]['closed'])

    def test_remove_deletes_filters_before_sublayer_and_ignores_gone(self):
        first_key = _guid_bytes(hotspot_wall._key(OWNER, '0.0'))
        self.fake.fail_delete_filter[first_key] = hotspot_wall._FILTER_GONE
        self.fake.fail_delete_sublayer = hotspot_wall._LAYER_GONE
        self.wall.remove(RECORD)
        self.assertEqual(self.fake.FwpmFilterDeleteByKey0.argtypes, (hotspot_wall.w.HANDLE, c.c_void_p))
        self.assertEqual(self.fake.FwpmFilterDeleteByKey0.restype, hotspot_wall.w.DWORD)
        self.assertEqual(self.fake.FwpmSubLayerDeleteByKey0.argtypes, (hotspot_wall.w.HANDLE, c.c_void_p))
        self.assertEqual(self.fake.FwpmSubLayerDeleteByKey0.restype, hotspot_wall.w.DWORD)
        self.assertEqual(len(self.fake.deleted_filters), 8)
        self.assertEqual(len(self.fake.deleted_sublayers), 1)
        last_filter_idx = max(i for i, item in enumerate(self.fake.calls) if item[0] == 'filter_del')
        sublayer_idx = next(i for i, item in enumerate(self.fake.calls) if item[0] == 'sublayer_del')
        self.assertLess(last_filter_idx, sublayer_idx)
        self.assertTrue(self.fake.sessions[10]['closed'])

        self.fake.fail_delete_filter[first_key] = 0x80320009
        with self.assertRaises(OSError):
            self.wall.remove(RECORD)
        self.assertTrue(self.fake.sessions[11]['closed'])


class _FakeChild:
    def __init__(self, stdout_data=b'{}', returncode=0, block_wait=None):
        self.stdin = io.BytesIO()
        self.stdin_bytes = b''
        original_close = self.stdin.close

        def capture_close():
            self.stdin_bytes = self.stdin.getvalue()
            original_close()

        self.stdin.close = capture_close
        self.stdout = io.BytesIO(stdout_data)
        self.returncode = returncode
        self.killed = False
        self._block_wait = block_wait
        self._polled = None

    def poll(self):
        return self._polled

    def kill(self):
        self.killed = True
        self._polled = -9

    def wait(self, timeout=None):
        if self._polled is not None:
            return self._polled
        if self._block_wait is not None:
            self._block_wait.wait(timeout)
        self._polled = self.returncode
        return self.returncode

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class WinRtTests(unittest.TestCase):
    def setUp(self):
        self.win_root = Path('/Windows')
        self.enterContext(patch.object(hotspot_winrt.win, 'system', return_value=self.win_root))
        self.enterContext(patch.object(hotspot_winrt.win, '_environment', return_value=dict(SystemRoot='/Windows')))

    def test_command_uses_fixed_powershell_and_passes_secret_on_stdin_only(self):
        child = _FakeChild(stdout_data=b'{"off":true}\n')
        with patch.object(hotspot_winrt.subprocess, 'Popen', return_value=child) as popen:
            reply = hotspot_winrt.run('start', ssid='PWB-abcdef1234', password='super-secret-password')
        self.assertEqual(reply, dict(off=True))
        args, kwargs = popen.call_args
        cmd = args[0]
        self.assertEqual(cmd[0], str(self.win_root / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'))
        self.assertIn('-NoProfile', cmd)
        self.assertIn('-NoLogo', cmd)
        self.assertIn('-NonInteractive', cmd)
        self.assertIn('-EncodedCommand', cmd)
        self.assertNotIn('super-secret-password', ' '.join(cmd))
        self.assertNotIn('PWB-abcdef1234', ' '.join(cmd))
        self.assertEqual(kwargs['cwd'], self.win_root / 'System32')
        self.assertEqual(
            kwargs['env']['PSModulePath'],
            str(self.win_root / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'Modules'),
        )
        sent = json.loads(child.stdin_bytes.decode('ascii'))
        self.assertEqual(sent['ssid'], 'PWB-abcdef1234')
        self.assertEqual(sent['password'], 'super-secret-password')

        encoded = cmd[cmd.index('-EncodedCommand') + 1]
        script = base64.b64decode(encoded.encode('ascii')).decode('utf-16le')
        check_idx = script.index('$private.Count -ne 1')
        index_idx = script.index('$private[0].guid')
        self.assertLess(check_idx, index_idx)

    def test_rejects_oversized_input_without_spawning(self):
        with patch.object(hotspot_winrt.subprocess, 'Popen') as popen:
            with self.assertRaises(ValueError):
                hotspot_winrt.run('start', ssid='a' * 2050)
        popen.assert_not_called()

    def test_rejects_oversized_output_nonzero_exit_bad_json_and_timeout(self):
        for child in (
            _FakeChild(stdout_data=b'x' * 2049),
            _FakeChild(stdout_data=b'{"off":true}', returncode=1),
            _FakeChild(stdout_data=b'{broken'),
        ):
            with patch.object(hotspot_winrt.subprocess, 'Popen', return_value=child):
                with self.assertRaises(ValueError):
                    hotspot_winrt.run('probe')

        child = _FakeChild(stdout_data=b'{"off":true}', returncode=0)
        fired = []

        class ImmediateTimer:
            def __init__(self, interval, callback):
                self.callback = callback

            def start(self):
                fired.append(True)
                self.callback()

            def cancel(self):
                pass

            def join(self):
                pass

        with (
            patch.object(hotspot_winrt.subprocess, 'Popen', return_value=child),
            patch.object(hotspot_winrt.threading, 'Timer', ImmediateTimer),
        ):
            with self.assertRaises(ValueError):
                hotspot_winrt.run('probe')
        self.assertTrue(fired)
        self.assertTrue(child.killed)


class ServiceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'windows-hotspot.json'
        self.platform = SimpleNamespace(platform='win32')
        self.enterContext(patch.object(hotspot, 'sys', self.platform))
        self.enterContext(patch.object(hotspot.win, 'administrator', return_value=True))
        self.wall = self.enterContext(patch.object(hotspot, 'Wall')).return_value
        self.session = SimpleNamespace(closes=True, _locked=True, _loaded=Options(tun=True, platform='windows'))
        self.connection = SimpleNamespace(
            session=self.session,
            steady=Mock(return_value=True),
            view=Mock(return_value=dict(phase='connected', device=True, way='key')),
        )
        loop = jobs.Loop()
        self.addCleanup(loop.close)
        self.service = SimpleNamespace(
            folder=self.path.parent,
            _life=threading.RLock(),
            _closed=False,
            tools={},
            connection=self.connection,
            shield=SimpleNamespace(shown=lambda row: row),
            open=Mock(),
            wake=Mock(),
            warm_up=Mock(),
            loop=loop,
            state=lambda: dict(tools={}),
        )
        self.service.hold = lambda *args: service.Service.hold(self.service, *args)
        self.service.drop = lambda name: service.Service.drop(self.service, name)
        self.service.application = SimpleNamespace(_unblock=SimpleNamespace(service=self.service))

    def test_actions_state_exposes_winhot_only_for_windows_desktop_owner(self):
        with patch('sys.platform', 'win32'):
            result = actions.state(self.service)
            self.assertEqual(result['tools']['winhot'], dict(status='off', running=False))
        with patch('sys.platform', 'linux'):
            result = actions.state(self.service)
            self.assertNotIn('winhot', result['tools'])
        self.service.application = None
        with patch('sys.platform', 'win32'):
            result = actions.state(self.service)
            self.assertNotIn('winhot', result['tools'])

    def test_gateway_option_is_rejected(self):
        self.session._loaded = Options(tun=True, platform='windows', gateway=True)
        with patch.object(hotspot.hotspot_winrt, 'run') as runner:
            reply = hotspot.change(self.service, 'start')
        self.assertEqual(reply, dict(status='vpn'))
        runner.assert_not_called()

    def test_tor_is_refused_because_a_console_asks_for_names_over_udp(self):
        self.service.connection.view.return_value = dict(phase='connected', device=True, way='key', current=dict(tool='tor'))
        with patch.object(hotspot.hotspot_winrt, 'run') as runner:
            reply = hotspot.change(self.service, 'start')
        self.assertEqual(reply, dict(status='vpn'))
        runner.assert_not_called()

    def test_refresh_checks_after_interval_and_closes_wall_before_stop_on_mismatch(self):
        calls = []
        stopped = threading.Event()
        ap = {}

        def fake_run(op, **args):
            calls.append(op)
            if op == 'probe':
                return dict(off=True, before='1' * 64, vpn=77, guid=GUID, wifi=[34, 52])
            if op == 'start':
                ap.update(public=GUID, private=52, owner=args['owner'])
                return dict(ap)
            if op == 'check':
                return dict(public='other', private=52, owner=args['owner'])
            if op == 'stop':
                stopped.set()
                return dict(off=True, before='1' * 64)
            raise AssertionError(op)

        for method in ('protect', 'allow', 'close', 'remove'):
            getattr(self.wall, method).side_effect = lambda *args, name=method: calls.append(name)

        now = [100.0]
        with (
            self.assertNoLogs('proxy_workbench'),
            patch.object(hotspot.hotspot_winrt, 'run', side_effect=fake_run),
            patch.object(hotspot, 'time', SimpleNamespace(monotonic=lambda: now[0])),
        ):
            started = hotspot.change(self.service, 'start')
            self.assertEqual(started['status'], 'on')
            spot = hotspot.panel(self.service)
            spot.refresh()
            self.assertNotIn('check', calls)
            now[0] = 131.0
            spot.refresh()
            self.assertTrue(stopped.wait(5))
        with spot.lock:
            self.assertEqual(spot.status, 'off')
        self.assertLess(calls.index('check'), calls.index('close'))
        self.assertLess(calls.index('close'), calls.index('stop'))
        self.assertLess(calls.index('stop'), calls.index('remove'))

    def test_unexpected_journal_flips_status_to_restore_on_start(self):
        spot = hotspot.panel(self.service)
        self.assertEqual(spot.view(), dict(status='off', running=False))
        self.path.write_text('{}')
        reply = hotspot.change(self.service, 'start')
        self.assertEqual(reply, dict(status='restore'))
        self.assertEqual(hotspot.panel(self.service).view(), dict(status='restore', running=False))

    def test_panel_does_not_submit_recovery_when_service_is_closed(self):
        self.path.write_text('{}')
        self.service._closed = True
        with patch.object(self.service.loop, 'submit') as submit:
            spot = hotspot.panel(self.service)
        self.assertEqual(spot.status, 'restore')
        submit.assert_not_called()
