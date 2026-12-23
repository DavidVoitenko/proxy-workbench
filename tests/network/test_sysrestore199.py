"""Interrupt actual switch/watch processes at synthetic native commit boundaries."""
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
from proxy_workbench.network import system_proxy_macos as mac, system_proxy_windows as win
from proxy_workbench.network import system_proxy_watch as watch
from tests.support.offline_guard import offline_network
from tests.network.test_system_proxy import PORT, HEALTHY, Stop
from tests.network.test_system_proxy_macos136 import FakeSC
from tests.network.test_system_proxy_windows136 import SyntheticDLLs, encode


ORIGINAL = {
    sp.MacOS: dict(HTTPEnable=1, HTTPProxy='office.invalid', HTTPPort=8080, HTTPSEnable=0),
    sp.Windows: dict(ProxyEnable=1, ProxyServer='office.invalid:8080'),
}


class Registry(SyntheticDLLs):
    """Only notify updates the simulated LAN view."""

    def get_option(self, *args):
        with patch.object(self, 'values', self.live):
            return super().get_option(*args)

    def notify(self):
        super().notify()
        self.live = self.values.copy()


def _fields(values):
    return {name: win._decode(name, value) for name, value in values.items() if name in win._OWNED}


@contextmanager
def _native(adapter, disk, live):
    with ExitStack() as stack:
        # Never load the real bindings, even on a supported test host.
        stack.enter_context(patch.object(mac, '_bindings', side_effect=AssertionError))
        stack.enter_context(patch.object(win, '_Native', side_effect=AssertionError))
        clock = SimpleNamespace(sleep=lambda _: None)
        stack.enter_context(patch.object(win, 'time', clock))
        stack.enter_context(patch.object(mac, 'time', clock))
        if adapter == sp.MacOS:
            api = FakeSC()
            api.disk = dict(disk, ExceptionsList=['keep.invalid'])
            api.live = live.copy()
            stack.enter_context(patch.object(mac, '_bindings', return_value=api))
            for method in ('_cf', '_scalar', '_items'):
                stack.enter_context(patch.object(mac._Native, method, lambda self, value: value))
            yield mac.Operations(), api
        else:
            api = Registry()
            api.values.update({k: encode(v) for k, v in disk.items()})
            api.live = {k: encode(v) for k, v in live.items()}
            stack.enter_context(patch.object(win, '_Native', return_value=api))
            yield win.Operations(), api


def _command(role, root, adapter, number):
    return [sys.executable, '-B', '-c', 'from tests.network.test_sysrestore199 import _child; _child()',
            role, str(root), adapter.name, str(number)]


def _child():
    from proxy_workbench.__main__ import main

    role, folder, name, number = sys.argv[1:]
    adapter = {'macos': sp.MacOS, 'windows': sp.Windows}[name]
    root = Path(folder)
    runtime.default_dir = lambda: root / 'journal'
    runtime.select = lambda *a, **kw: SimpleNamespace(port=PORT, personal=True, probe=lambda p: HEALTHY)
    old, target = ORIGINAL[adapter], adapter.target(PORT)
    if os.name == 'posix' and os.geteuid() == 0:
        os.geteuid = lambda: 1000
    watch.sys = SimpleNamespace(platform='darwin' if adapter == sp.MacOS else 'win32',
                                executable=sys.executable)
    with offline_network(), _native(adapter, old, old) as (operations, api):
        runtime.native = lambda: (adapter, operations)
        state_file = root / 'interrupted'
        if role == 'watch':
            # The watcher starts before activation. Load the settings left by
            # the owner only after its pipe closes and the lock is acquired.
            read = operations.read_for_restore

            def load(before, port):
                disk, live = json.loads(state_file.read_bytes())
                if adapter == sp.MacOS:
                    api.disk, api.live = disk, live
                else:
                    api.values.update({k: encode(v) for k, v in disk.items()})
                    api.live = {k: encode(v) for k, v in live.items()}
                return read(before, port)

            operations.read_for_restore = load
            code = main(['--system-proxy-watch'])
            if adapter == sp.MacOS:
                assert api.disk == api.live == dict(old, ExceptionsList=['keep.invalid'])
                commits = len(api.writes)
            else:
                assert _fields(api.values) == _fields(api.live) == old
                assert api.values['ProxyOverride'] == encode('untouched.invalid')
                commits = api.events.count('commit')
            (root / 'result').write_bytes(bytes([code, commits]))
            raise SystemExit(code)

        popen = subprocess.Popen

        def spawn(command, **options):
            assert command == [sys.executable, '-m', 'proxy_workbench.system_proxy_watch']
            return popen(_command('watch', root, adapter, number), **options)

        subprocess.Popen = spawn
        method = 'SCPreferencesCommitChanges' if adapter == sp.MacOS else 'commit'
        commit = getattr(api, method)

        def interrupt(handle):
            result = commit(handle)
            if adapter == sp.MacOS:
                count, disk, live = len(api.writes), api.disk, api.live
            else:
                count, disk, live = api.events.count('commit'), _fields(api.values), _fields(api.live)
            if count == int(number):
                assert all(disk[k] == v for k, v in (target if count == 1 else old).items())
                state_file.write_text(json.dumps([disk, live]), encoding='ascii')
                os._exit(47)
            return result

        setattr(api, method, interrupt)
        manager = runtime.Manager(None, runtime.default_dir(), adapter, operations)
        active = manager._active

        def stop():
            active()
            manager.action({'action': 'stop'})

        manager._active = stop
        offer = manager.action({'action': 'prepare', 'allow_public': False})
        manager.action(dict(action='start', review=offer['review'], allow_public=False, confirm=True))
        thread = manager._thread
        if thread:
            thread.join(12)
        raise AssertionError(manager.status())


class Recovery(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def folder(self):
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_owner_dies_after_commit_before_publication(self):
        for adapter in ORIGINAL:
            for number in (1, 2):
                with self.subTest(platform=adapter.name, commit=number):
                    root = self.folder()
                    proc = subprocess.run(_command('owner', root, adapter, number), timeout=18,
                                          cwd=watch.paths.PACKAGE.parent, capture_output=True,
                                          env=dict(os.environ, HOME=str(root), USERPROFILE=str(root)))
                    self.assertEqual(proc.returncode, 47, proc.stderr)
                    result = root / 'result'
                    deadline = time.monotonic() + 8
                    while not (result.exists() and result.stat().st_size == 2) and time.monotonic() < deadline:
                        time.sleep(0.01)
                    self.assertEqual(result.read_bytes(), bytes([0, 2 - number]))
                    self.assertFalse((root / 'journal' / 'system-proxy-recovery.json').exists())

    def test_recovery_refuses_foreign_live_or_stored_route(self):
        for adapter, old in ORIGINAL.items():
            target, other = adapter.target(PORT), adapter.target(PORT + 1)
            for disk, live in ((target, other), (other, target), (old, other)):
                with self.subTest(platform=adapter.name), _native(adapter, disk, live) as (operations, api):
                    switch = sp.Switch(self.folder(), adapter, operations)
                    scope = api.scope if adapter == sp.MacOS else 'windows:' + api.scope + ':default-lan'
                    record = switch._record(sp.Snapshot(scope, old, False, False, False, False), PORT)
                    switch._save(record)
                    with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
                        switch.recover(confirmed=True)
                    self.assertEqual(switch._load(), record)
                    self.assertFalse(api.writes if adapter == sp.MacOS else api.events)

    def test_live_edit_during_stop_aborts_staged_changes(self):
        for adapter, old in ORIGINAL.items():
            with self.subTest(platform=adapter.name), _native(adapter, old, old) as (operations, api):
                switch = sp.Switch(self.folder(), adapter, operations)
                other = adapter.target(PORT + 1)

                def race():
                    if adapter == sp.MacOS:
                        api.after_stage = lambda: setattr(api, 'live', other)
                    else:
                        write = api.SetValueEx

                        def change(*args):
                            write(*args)
                            api.live = {k: encode(v) for k, v in other.items()}

                        api.SetValueEx = change

                with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
                    switch.run(PORT, confirmed=True, probe=lambda _: HEALTHY, stop=Stop(race))
                self.assertTrue(switch.journal.is_file())
                if adapter == sp.MacOS:
                    self.assertEqual(len(api.writes), 1)
                    self.assertEqual(api.live, other)
                else:
                    self.assertEqual(api.events, ['commit', 39, 37])
                    self.assertEqual(_fields(api.live), other)
