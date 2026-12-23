"""Giving up a session after somebody else has changed the proxy. Synthetic settings and temporary journals only."""
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
from proxy_workbench.network.system_proxy_gnome import DesktopGNOME
from tests.network.test_system_proxy import HEALTHY, PORT, PREVIOUS, FakeOperations, Stop
from tests.network.test_system_proxy_runtime136 import DesktopRoute, wait
from tests.network.test_system_proxy_windows136 import encode
from tests.network import test_sysrestore199 as native


FOREIGN = {
    sp.MacOS: {'HTTPEnable': 1, 'HTTPProxy': '127.0.0.1', 'HTTPPort': 7890, 'HTTPSEnable': 0},
    sp.Windows: {'ProxyEnable': 1, 'ProxyServer': '127.0.0.1:10808'},
}
TURNED_OFF = {
    sp.MacOS: dict(sp.MacOS.target(PORT), HTTPEnable=0, HTTPSEnable=0),
    sp.Windows: dict(sp.Windows.target(PORT), ProxyEnable=0),
}
MIXED = {
    sp.MacOS: dict(sp.MacOS.target(PORT), HTTPSPort=7890),
    sp.Windows: {'ProxyEnable': 1, 'ProxyServer': f'http=127.0.0.1:{PORT};https=other.invalid:80'},
}


class Case(unittest.TestCase):
    def pending(self, adapter, fields, **changes):
        """A session that ended because the settings had changed."""
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'system-proxy'
        ops = FakeOperations(adapter)
        manager = runtime.Manager(None, folder, adapter, ops)
        self.addCleanup(manager.close)

        def change():
            ops.state = replace(ops.state, fields=dict(fields), **changes)

        with self.assertRaises(sp.ProxyError):
            manager.switch.run(PORT, confirmed=True, stop=Stop(change), probe=lambda port: HEALTHY)
        self.assertTrue(manager.switch.journal.exists())
        ops.writes.clear()
        return manager, ops

    def archives(self, manager):
        return sorted(manager.switch.directory.glob('system-proxy-released-*.json'))

    def starts(self, manager, ops):
        """A new session works on top of the current settings and returns exactly to them."""
        before = ops.state
        manager.switch.run(PORT + 1, confirmed=True, stop=Stop(), probe=lambda port: replace(HEALTHY, port=port))
        self.assertEqual(ops.state, before)
        self.assertEqual(len(ops.writes), 2)


class Release(Case):
    def test_foreign_settings_are_released_without_anybody_and_the_next_session_starts(self):
        for adapter in FOREIGN:
            with self.subTest(adapter=adapter.name):
                manager, ops = self.pending(adapter, FOREIGN[adapter])
                saved, state = manager.switch.journal.read_bytes(), ops.state
                with self.assertRaisesRegex(sp.ProxyError, '^recovery_pending$'):
                    manager.switch.run(PORT, confirmed=True, stop=Stop(), probe=lambda port: HEALTHY)
                self.assertEqual(manager.release(), 'none')
                self.assertEqual((ops.state, ops.writes), (state, []))
                self.assertFalse(manager.switch.journal.exists())
                [archive] = self.archives(manager)
                self.assertEqual(archive.read_bytes(), saved)
                if os.name == 'posix':
                    self.assertEqual(archive.stat().st_mode & 0o077, 0)
                self.assertEqual((manager.status()['state'], manager.status()['code']), ('off', ''))
                self.starts(manager, ops)

    def test_anything_of_ours_needs_the_owner_and_an_address_in_use_needs_an_explicit_choice(self):
        cases = [(adapter, fields[adapter], keep) for adapter in FOREIGN
                 for fields, keep in ((TURNED_OFF, False), (MIXED, True))]
        # Detection was on before the session. That it is off now is our doing.
        cases.append((sp.Windows, FOREIGN[sp.Windows], False))
        for number, (adapter, fields, keep) in enumerate(cases):
            with self.subTest(adapter=adapter.name, fields=fields):
                previous = dict(PREVIOUS[adapter], **{'AutoDetect': None} if number == len(cases) - 1 else {})
                with patch.dict(PREVIOUS, {adapter: previous}):
                    manager, ops = self.pending(adapter, fields)
                state = ops.state
                for call in (manager.switch.release, manager.release, lambda: manager.release(keep=True)):
                    with self.assertRaises(sp.ProxyError):
                        call()
                if keep:
                    with self.assertRaisesRegex(sp.ProxyError, '^settings_changed$'):
                        manager.release(confirmed=True)
                self.assertTrue(manager.switch.journal.exists())
                self.assertEqual(self.archives(manager), [])
                self.assertEqual(manager.release(confirmed=True, keep=keep), 'active' if keep else 'saved')
                self.assertEqual((ops.state, ops.writes), (state, []))
                self.starts(manager, ops)

    def test_confirmation_without_the_reviewed_plan_is_not_enough(self):
        manager, _ = self.pending(sp.Windows, MIXED[sp.Windows])
        with self.assertRaisesRegex(sp.ProxyError, '^release_requires_consent$'):
            manager.switch.release(confirmed=True)
        plan = manager.switch.inspect_release()
        with self.assertRaisesRegex(sp.ProxyError, '^release_requires_consent$'):
            manager.switch.release(reviewed=plan)
        manager.switch.release(confirmed=True, reviewed=plan)
        self.assertFalse(manager.switch.journal.exists())

    def test_settings_that_can_be_restored_are_never_given_up(self):
        for adapter in FOREIGN:
            for state in (adapter.target(PORT), PREVIOUS[adapter]):
                with self.subTest(adapter=adapter.name, state=state):
                    manager, ops = self.pending(adapter, FOREIGN[adapter])
                    ops.state = replace(ops.state, fields=dict(state))
                    with self.assertRaisesRegex(sp.ProxyError, '^recovery_available$'):
                        manager.release(confirmed=True, keep=True)
                    self.assertTrue(manager.switch.journal.exists())

    def test_unknown_settings_need_an_explicit_choice(self):
        for change in (dict(scope='another-service'), dict(managed=True), 'unreadable', 'damaged'):
            with self.subTest(change=change):
                manager, ops = self.pending(sp.MacOS, FOREIGN[sp.MacOS])
                reason = 'read_failed'
                if change == 'unreadable':
                    ops.read = None
                elif change == 'damaged':
                    manager.switch.journal.write_bytes(b'broken')
                    reason = 'invalid_recovery_journal'
                else:
                    ops.state = replace(ops.state, **change)
                    reason = 'scope_changed' if 'scope' in change else 'unsupported_settings'
                if change == dict(managed=True):        # Readable, and nothing in it is ours.
                    self.assertEqual(manager.release(), 'none')
                    continue
                with self.assertRaisesRegex(sp.ProxyError, '^recovery_pending$'):
                    manager.release()
                with self.assertRaisesRegex(sp.ProxyError, f'^{reason}$'):
                    manager.release(confirmed=True)
                self.assertTrue(manager.switch.journal.exists())
                self.assertEqual(manager.release(confirmed=True, keep=True), 'unknown')
                self.assertEqual(len(self.archives(manager)), 1)
                self.assertFalse(manager.switch.journal.exists() or ops.writes)

    def test_a_session_of_another_feature_or_process_is_left_alone(self):
        manager, _ = self.pending(sp.Windows, FOREIGN[sp.Windows])
        with self.assertRaisesRegex(sp.ProxyError, '^recovery_pending$'):
            manager.release(port=PORT + 5)
        with manager.switch._guard(), self.assertRaisesRegex(sp.ProxyError, '^session_busy$'):
            manager.release(port=PORT)
        self.assertEqual(manager.release(port=PORT), 'none')
        with self.assertRaisesRegex(sp.ProxyError, '^stale_review$'):
            manager.release()

    def test_only_the_last_archives_are_kept(self):
        manager, ops = self.pending(sp.Windows, FOREIGN[sp.Windows])
        switch = manager.switch
        with switch._guard():
            for second in range(8):
                clock = SimpleNamespace(gmtime=lambda: None, strftime=lambda form, now: f'20990101-00000{second}')
                if second:
                    switch._save(switch._record(ops.state, PORT + second))
                with patch.object(sp, 'time', clock):
                    switch._archive()
        ports = [json.loads(path.read_bytes().partition(b'\n')[2])['port'] for path in self.archives(manager)]
        self.assertEqual(ports, [PORT + second for second in range(3, 8)])

    def test_gnome_leftovers(self):
        target, other = DesktopGNOME.target(PORT), DesktopGNOME.target(PORT + 1)
        for fields, before, found in ((target, {}, 'active'), (dict(target, mode='none'), {}, 'saved'),
                                      (dict(other, mode='none'), {'use-same-proxy': False}, 'none'),
                                      (dict(other, mode='none'), {}, 'saved'), ({}, {}, 'none')):
            with self.subTest(fields=fields, before=before):
                self.assertEqual(sp._remains_by_mode(fields, before, PORT), found)

    def test_foreign_formats_of_windows_are_released_through_the_real_adapter(self):
        """The usual conflict: another program saves a proxy in a form that a session could not restore."""
        old = native.ORIGINAL[sp.Windows]
        with native._native(sp.Windows, old, old) as (operations, api):
            self.enterContext(patch.object(runtime, 'os', SimpleNamespace(name='nt')))
            folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'system-proxy'
            manager = runtime.Manager(None, folder, sp.Windows, operations)
            self.addCleanup(manager.close)

            def change():
                api.values.update(ProxyEnable=encode(1), ProxyServer=encode('socks=127.0.0.1:10808'))
                api.live = api.values.copy()

            with self.assertRaises(sp.ProxyError):
                manager.switch.run(PORT, confirmed=True, stop=Stop(change), probe=lambda port: HEALTHY)
            api.events.clear()
            values = dict(api.values)
            self.assertEqual(manager.release(port=PORT), 'none')
            self.assertEqual((api.values, api.events), (values, []))
            self.assertFalse(manager.switch.journal.exists())


class ReleaseAction(DesktopRoute):
    """The same through the local owner interface of the desktop."""
    test_access_and_strict_payloads = test_approval_is_short_lived_and_bound_to_selection = None
    test_active_verified_before_tray_stop_sleep_and_close = None
    test_conflict_requires_explicit_recovery_even_after_restart = None

    def conflict(self, fields):
        self.send('start', **self.request())
        wait(self.manager, 'active')
        self.ops.state = replace(self.ops.state, fields=dict(fields))
        self.send('stop')
        wait(self.manager, 'recovery')

    def test_review_then_release(self):
        self.conflict(MIXED[sp.MacOS])
        foreign, writes = self.ops.state, len(self.ops.writes)
        self.assertEqual(self.send('inspect'), dict(plan='blocked', code='settings_changed'))
        review = self.send('inspect_release')
        self.assertEqual({key: review[key] for key in review if key != 'review'},
                         dict(plan='release', remains='active', code='settings_changed', port=PORT))
        self.assertEqual(self.send('status')['code'], 'settings_changed')
        self.send('release', 400, confirm=True)                     # Only a reviewed plan can be approved.
        self.send('release', 400, review=review['review'])
        self.send('release', 409, confirm=True, review='x')
        review = self.send('inspect_release')
        self.send('recover', 409, confirm=True, review=review['review'])
        self.ops.state = replace(foreign, fields=dict(FOREIGN[sp.MacOS]))
        self.send('release', confirm=True, review=self.send('inspect_release')['review'])
        wait(self.manager, 'off')
        self.assertEqual((self.ops.state.fields, len(self.ops.writes)), (FOREIGN[sp.MacOS], writes))
        self.assertFalse(self.manager.switch.journal.exists())
        self.send('start', **self.request())
        wait(self.manager, 'active')
        self.send('stop')
        wait(self.manager, 'off')
        self.assertEqual(self.ops.state.fields, FOREIGN[sp.MacOS])

    def test_a_change_after_the_review_cancels_the_release(self):
        self.conflict(FOREIGN[sp.MacOS])
        review = self.send('inspect_release')
        self.assertEqual(review['remains'], 'none')
        self.ops.state = replace(self.ops.state, fields=dict(MIXED[sp.MacOS]))
        self.send('release', confirm=True, review=review['review'])
        wait(self.manager, 'recovery')
        self.assertEqual(self.send('status')['code'], 'stale_review')
        self.assertTrue(self.manager.switch.journal.exists())

    def test_there_is_nothing_to_release_while_recovery_is_possible(self):
        self.conflict(FOREIGN[sp.MacOS])
        self.ops.state = replace(self.ops.state, fields=sp.MacOS.target(PORT))
        self.assertEqual(self.send('inspect_release'), dict(plan='blocked', code='recovery_available'))


del DesktopRoute


if __name__ == '__main__':
    unittest.main()
