"""Guard the first conflicting OS observation during crash recovery."""
from contextlib import nullcontext
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
from proxy_workbench.network import system_proxy_watch as watch, system_proxy_windows as win
from tests.network import test_sysrestore199 as native
from tests.support.offline_guard import offline_network
from tests.network.test_system_proxy import HEALTHY, PORT


class RecoveryConflicts(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.enterContext(patch.object(runtime, 'os', SimpleNamespace(name='nt')))
        self.enterContext(patch.object(runtime, 'select', side_effect=AssertionError('no gateway')))

    def manager(self, adapter, ops, *, enabled=False):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'system-proxy'
        manager = runtime.Manager(None, folder, adapter, ops, enabled=enabled)
        self.addCleanup(manager.close)
        return manager

    def pending(self, adapter, ops, api):
        manager = self.manager(adapter, ops)
        scope = api.scope if adapter == sp.MacOS else 'windows:' + api.scope + ':default-lan'
        before = sp.Snapshot(scope, native.ORIGINAL[adapter], False, False, False, False)
        switch = manager.switch
        with switch._guard():
            switch._save(switch._record(before, PORT, watch='e' * 64))
        return manager

    def live(self, adapter, fields):
        return fields.copy() if adapter == sp.MacOS else {k: native.encode(v) for k, v in fields.items()}

    def finish(self, manager, expected):
        worker = manager._thread
        if worker:
            worker.join(timeout=3)
        self.assertEqual(manager.status()['state'], expected)

    def test_watcher_stops_on_conflict_then_user_checks_and_approves(self):
        for adapter in native.ORIGINAL:
            target, other = adapter.target(PORT), adapter.target(PORT + 1)
            with self.subTest(adapter=adapter.name), native._native(adapter, target, other) as (ops, api):
                manager = self.pending(adapter, ops, api)
                switch = manager.switch
                saved = switch.journal.read_bytes()

                # A second attempt would find an apparent match and overwrite it.
                def retry(_):
                    api.live = self.live(adapter, target)

                with patch.object(sp, 'time', SimpleNamespace(sleep=retry)), self.assertRaises(sp.ProxyError):
                    watch._recover(switch, switch._load())
                self.assertEqual(api.live, self.live(adapter, other))
                check = dict(action='inspect')
                self.assertEqual(manager.action(check), dict(plan='blocked', code='settings_changed'))
                self.assertEqual(manager.status()['code'], 'settings_changed')
                self.assertEqual(switch.journal.read_bytes(), saved)
                self.assertFalse(api.writes if adapter == sp.MacOS else api.events)
                api.live = self.live(adapter, target)
                preview = manager.action(check)
                self.assertEqual(preview['plan'], 'restore')
                manager.action(dict(action='recover', confirm=True, review=preview['review']))
                self.finish(manager, 'off')
                self.assertEqual(ops.read().fields, native.ORIGINAL[adapter])
                self.assertFalse(switch.journal.exists())
                self.assertEqual(len(api.writes) if adapter == sp.MacOS else api.events.count('commit'), 1)

    def test_later_wininet_agreement_does_not_clear_a_conflict_during_approval(self):
        target = sp.Windows.target(PORT)
        with native._native(sp.Windows, target, target) as (ops, api):
            manager = self.pending(sp.Windows, ops, api)
            saved = manager.switch.journal.read_bytes()
            preview = manager.action(dict(action='inspect'))
            api.live = self.live(sp.Windows, sp.Windows.target(PORT + 1))
            win.time.sleep = lambda _: setattr(api, 'live', self.live(sp.Windows, target))
            manager.action(dict(action='recover', confirm=True, review=preview['review']))
            self.finish(manager, 'recovery')
            self.assertEqual(manager.status()['code'], 'settings_changed')
            self.assertFalse(api.events)
            self.assertEqual(manager.switch.journal.read_bytes(), saved)

    def test_scope_change_during_inspection_blocks_approval(self):
        for adapter, old in native.ORIGINAL.items():
            with self.subTest(adapter=adapter.name), native._native(adapter, adapter.target(PORT), old) as (ops, api):
                manager = self.pending(adapter, ops, api)
                saved = manager.switch.journal.read_bytes()
                if adapter == sp.MacOS:
                    read = api.SCDynamicStoreCopyProxies

                    def move_service(store):
                        api.scope = 'other-service'
                        return read(store)

                    api.SCDynamicStoreCopyProxies = move_service
                else:
                    win.time.sleep = lambda _: setattr(api, 'scope', 'S-1-5-21-555')
                self.assertEqual(manager.action(dict(action='inspect')), dict(plan='blocked', code='scope_changed'))
                self.assertEqual(manager.switch.journal.read_bytes(), saved)
                self.assertFalse(api.writes if adapter == sp.MacOS else api.events)

    def test_desktop_loses_watcher_after_switch_with_and_without_conflict(self):
        choice = SimpleNamespace(port=PORT, personal=True, probe=lambda _: HEALTHY)
        for adapter, old in native.ORIGINAL.items():
            for conflict in (False, True):
                with self.subTest(adapter=adapter.name, conflict=conflict), \
                        native._native(adapter, old, old) as (ops, api):
                    manager = self.manager(adapter, ops, enabled=True)
                    other = adapter.target(PORT + 1)
                    events = api.writes if adapter == sp.MacOS else api.events

                    def check():
                        if events:
                            if conflict:
                                api.live = self.live(adapter, other)
                            raise sp.ProxyError('watch_failed')

                    manager._watch = lambda record, proof: nullcontext(check)
                    with patch.object(runtime, 'select', return_value=choice):
                        review = manager.action(dict(action='prepare', allow_public=False))
                        manager.action(dict(action='start', confirm=True, allow_public=False, review=review['review']))
                        self.finish(manager, 'recovery' if conflict else 'error')
                    self.assertEqual(manager.status()['code'], 'settings_changed' if conflict else 'watch_failed')
                    self.assertEqual(manager.switch.journal.exists(), conflict)
                    if conflict:
                        self.assertEqual(api.live, self.live(adapter, other))
                        self.assertEqual(len(api.writes) if adapter == sp.MacOS else api.events.count('commit'), 1)
                    else:
                        self.assertEqual(ops.read().fields, old)

    def test_watcher_can_still_wait_for_native_lock_release(self):
        target = sp.MacOS.target(PORT)
        with native._native(sp.MacOS, target, target) as (ops, api):
            manager = self.pending(sp.MacOS, ops, api)
            switch = manager.switch
            api.busy = True
            clock = SimpleNamespace(sleep=lambda _: setattr(api, 'busy', False))
            with patch.object(sp, 'time', clock):
                self.assertEqual(watch._recover(switch, switch._load()), 0)
            self.assertEqual(ops.read().fields, native.ORIGINAL[sp.MacOS])
            self.assertEqual(len(api.writes), 1)
            self.assertFalse(switch.journal.exists())
