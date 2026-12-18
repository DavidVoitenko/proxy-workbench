"""No native libraries, system settings or platform processes are used in these tests."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import system_proxy as sp, system_proxy_macos as mac
from tests.offline_guard import offline_network
from tests.test_system_proxy import HEALTHY, PORT, Stop


TARGET = sp.MacOS.target(PORT)
ORIGINAL = dict(HTTPEnable=0, HTTPSEnable=0, ExceptionsList=['one.invalid'], FTPPassive=1)


class FakeSC:
    """Synthetic SC handles. Disk, staged edits and effective state are separate."""

    def __init__(self):
        self.scope = 'service-a'
        self.interface = 'en0'
        self.disk = ORIGINAL.copy()
        self.live = self.disk.copy()
        self.staged = None
        self.extra_service = {}
        self.forced = set()
        self.writes = []
        self.locked = False
        self.busy = False
        self.after_lock = self.after_stage = self.before_apply = lambda: None
        self.commit_ok = True
        self.apply_failures = 0

    def SCPreferencesCreate(self, *args):
        return self

    def CFRelease(self, ref):
        pass

    def SCPreferencesLock(self, prefs, wait):
        assert prefs is self and not wait and not self.locked
        if self.busy:
            return False
        self.locked = True
        self.after_lock()
        return True

    def SCPreferencesUnlock(self, prefs):
        assert self.locked
        self.locked = False
        return True

    def SCPreferencesSynchronize(self, prefs):
        assert self.locked
        self.staged = None

    def SCDynamicStoreCopyMultiple(self, store, keys, patterns):
        assert self.locked
        return {key: dict(PrimaryService=self.scope, PrimaryInterface=self.interface) for key in keys}

    def SCPreferencesPathGetValue(self, prefs, path):
        return dict(Proxies=self.disk, **self.extra_service)

    def CFPreferencesAppValueIsForced(self, key, domain):
        return key in self.forced

    def SCNetworkServiceCopy(self, prefs, scope):
        assert scope == self.scope
        return self

    def SCNetworkServiceGetEnabled(self, service):
        return True

    def SCNetworkServiceGetInterface(self, service):
        return self

    def SCNetworkInterfaceGetBSDName(self, interface):
        return self.interface

    def SCNetworkServiceCopyProtocol(self, service, kind):
        assert kind == 'Proxies'
        return self

    def SCNetworkProtocolGetEnabled(self, protocol):
        return True

    def SCNetworkProtocolGetConfiguration(self, protocol):
        return self.disk

    def SCDynamicStoreCopyProxies(self, store):
        return self.live

    def CFDictionaryCreateMutableCopy(self, allocator, capacity, config):
        return config.copy()

    def CFDictionaryRemoveValue(self, config, key):
        config.pop(key, None)

    def CFDictionarySetValue(self, config, key, value):
        config[key] = value

    def SCNetworkProtocolSetConfiguration(self, protocol, config):
        assert self.locked
        self.staged = config
        self.after_stage()
        return True

    def SCPreferencesCommitChanges(self, prefs):
        assert self.locked
        if self.commit_ok:
            self.disk = self.staged
            self.writes.append(self.disk.copy())
        return self.commit_ok

    def SCPreferencesApplyChanges(self, prefs):
        assert self.locked
        self.before_apply()
        if self.apply_failures:
            self.apply_failures -= 1
            return False
        self.live = self.disk.copy()
        return True


class MacOSOperationsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(mac.ct, 'CDLL', side_effect=AssertionError('unexpected native call')))
        self.api = FakeSC()
        self.enterContext(patch.object(mac, '_bindings', return_value=self.api))
        # Values in this fake are plain Python objects, never native pointers.
        for method in ('_cf', '_scalar', '_items'):
            self.enterContext(patch.object(mac._Native, method, lambda self, value: value))
        self.backend = mac.Operations()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.switch = sp.Switch(folder, sp.MacOS, self.backend)
        self.addCleanup(self.assertUnlocked)

    def assertUnlocked(self):
        self.assertFalse(self.api.locked)

    def run_switch(self, during=lambda: None):
        self.switch.run(PORT, confirmed=True, stop=Stop(during), probe=lambda _: HEALTHY)

    def test_restore_keeps_foreign_exclusions_and_exact_absence(self):
        def during():
            self.assertTrue(self.switch.journal.is_file())
            self.assertEqual(self.backend.read().fields, TARGET)
            self.api.disk['ExceptionsList'] = ['two.invalid']
            self.api.live = self.api.disk.copy()

        self.run_switch(during)
        self.assertEqual(self.api.disk, dict(ORIGINAL, ExceptionsList=['two.invalid']))
        self.assertEqual(self.api.live, self.api.disk)
        self.assertEqual(len(self.api.writes), 2)
        self.assertFalse(self.switch.journal.exists())

    def test_lock_contention_race_and_changed_scope_do_not_commit(self):
        before = self.backend.read()
        self.api.busy = True
        with self.assertRaises(sp.ProxyError):
            self.backend.compare_exchange(before, TARGET)
        self.api.busy = False
        self.api.after_lock = lambda: setattr(self.api, 'scope', 'service-b')
        self.assertFalse(self.backend.compare_exchange(before, TARGET))
        self.api.after_lock = lambda: None
        self.api.scope = before.scope
        self.api.after_stage = lambda: setattr(self.api, 'scope', 'service-c')
        self.assertFalse(self.backend.compare_exchange(before, TARGET))
        self.assertIsNone(self.api.staged)
        self.assertEqual(self.api.writes, [])

    def test_unknowns_flags_and_authentication_fail_closed(self):
        before = self.backend.read()
        for change in (dict(ProxyAutoConfigEnable=1), dict(ProxyAutoDiscoveryEnable=True),
                       dict(HTTPUser='PRIVATE'), dict(HTTPSPassword='PRIVATE'), dict(Managed=True),
                       dict(ProxyAutoConfigURLString='PRIVATE'), dict(HTTPEnable=1),
                       dict(HTTPProxy='secret@private.invalid'), dict(Unknown=123)):
            with self.subTest(field=next(iter(change))):
                self.api.disk = dict(ORIGINAL, **change)
                with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
                    self.backend.compare_exchange(before, TARGET)
        self.api.disk = ORIGINAL.copy()
        self.api.forced.add('Proxies')
        with self.assertRaises(sp.ProxyError):
            self.backend.read()
        self.api.forced.clear()
        self.api.extra_service['PayloadUUID'] = 'PRIVATE'
        with self.assertRaises(sp.ProxyError):
            self.backend.read()
        self.api.extra_service.clear()
        self.api.live['__SCOPED__'] = {'en0': dict(ProxyAutoDiscoveryEnable=1)}
        with self.assertRaises(sp.ProxyError):
            self.backend.read()
        self.api.live = ORIGINAL.copy()
        for bad in (replace(before, authenticated=None), replace(before, managed=True),
                    replace(before, pac=0), replace(before, fields=dict(HTTPEnable=False))):
            with self.assertRaises(sp.ProxyError):
                self.backend.compare_exchange(bad, TARGET)
        self.assertFalse(self.api.writes)

    def test_effective_proxy_drift_and_split_primary_services_are_refused(self):
        before = self.backend.read()
        self.api.live = TARGET.copy()
        with self.assertRaises(sp.ProxyError):
            self.backend.compare_exchange(before, TARGET)
        self.api.live = ORIGINAL.copy()
        split = {'v4': dict(PrimaryService='service-a', PrimaryInterface='en0'),
                 'v6': dict(PrimaryService='service-b', PrimaryInterface='en1')}
        with patch.object(self.api, 'SCDynamicStoreCopyMultiple', return_value=split):
            with self.assertRaises(sp.ProxyError):
                self.backend.compare_exchange(before, TARGET)
        self.assertFalse(self.api.writes)

    def test_acknowledged_but_invisible_apply_does_not_count_as_success(self):
        with patch.object(self.api, 'SCPreferencesApplyChanges', return_value=True), patch.object(mac.time, 'sleep'):
            with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
                self.run_switch()
        self.assertEqual(self.api.disk, ORIGINAL)
        self.assertEqual(self.api.live, ORIGINAL)
        self.assertFalse(self.switch.journal.exists())

    def test_commit_and_apply_errors_do_not_report_success(self):
        self.api.commit_ok = False
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_switch()
        self.assertEqual(self.api.writes, [])
        self.api.commit_ok = True
        self.api.apply_failures = 1
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_switch()
        self.assertEqual(len(self.api.writes), 2)
        self.assertEqual(self.api.disk, ORIGINAL)
        self.assertEqual(self.api.live, ORIGINAL)
        self.assertFalse(self.switch.journal.exists())

    def test_intervening_edit_is_not_overwritten_on_failure(self):
        def foreign_change():
            self.api.disk = self.api.live = dict(ORIGINAL, **sp.MacOS.target(PORT + 1))

        self.api.before_apply = foreign_change
        self.api.apply_failures = 1
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.run_switch()
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(self.api.live['HTTPPort'], PORT + 1)
        self.assertTrue(self.switch.journal.is_file())

    def test_failed_restore_is_recoverable_only_after_explicit_confirmation(self):
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.run_switch(lambda: setattr(self.api, 'apply_failures', 1))
        self.assertTrue(self.switch.journal.is_file())
        self.assertEqual(self.api.disk, ORIGINAL)
        self.assertEqual(mac._manual(self.api.live), TARGET)
        self.assertEqual(self.switch.inspect_recovery().action, 'refresh')
        self.switch.recover(confirmed=True)
        self.assertEqual(len(self.api.writes), 2)
        self.assertEqual(self.api.disk, ORIGINAL)
        self.assertEqual(self.api.live, ORIGINAL)
        self.assertFalse(self.switch.journal.exists())
