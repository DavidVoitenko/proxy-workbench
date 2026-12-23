"""Recover interrupted Desktop sessions using only temporary files and fake native transports."""
from dataclasses import replace
import os
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
from proxy_workbench.desktop.updates import version_notice
from tests.network import test_system_proxy_browser136 as browser, test_system_proxy_watch150 as process
from tests.network import test_sysrestore199 as native
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.network.test_system_proxy import FakeOperations, PORT, PREVIOUS
from tests.network.test_system_proxy_runtime136 import wait


class RecoveryPlans(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(runtime, 'select', side_effect=AssertionError('no gateway')))

    def folder(self):
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def pending(self, adapter, ops, original):
        manager = runtime.Manager(None, self.folder() / 'session', adapter, ops, enabled=False)
        self.addCleanup(manager.close)
        switch = manager.switch
        with switch._guard():
            switch._save(switch._record(original, PORT, watch='a' * 64))
        return manager

    def approve(self, manager, review):
        return manager.action(dict(action='recover', confirm=True, review=review))

    def test_saved_and_effective_routes_determine_exact_operation_on_both_platforms(self):
        # Simulate an ordinary desktop identity even on Linux CI running as root.
        self.enterContext(patch.object(runtime, 'os', SimpleNamespace(name='nt')))
        for adapter, old in native.ORIGINAL.items():
            target = adapter.target(PORT)
            for disk, live, plan, writes in (
                    (target, target, 'restore', 1), (target, old, 'revert_saved', 1),
                    (old, target, 'refresh', 0), (old, old, 'retire', 0)):
                with self.subTest(platform=adapter.name, plan=plan), native._native(adapter, disk, live) as (ops, api):
                    scope = api.scope if adapter == sp.MacOS else 'windows:' + api.scope + ':default-lan'
                    original = sp.Snapshot(scope, old, False, False, False, False)
                    manager = self.pending(adapter, ops, original)
                    journal = manager.switch.journal
                    saved = journal.read_bytes()
                    result = manager.action(dict(action='inspect'))
                    self.assertEqual(set(result), {'plan', 'review', 'port'})
                    self.assertEqual((result['plan'], result['port']), (plan, PORT))
                    self.assertNotIn('review', manager.status())
                    self.assertEqual(journal.read_bytes(), saved)
                    self.assertFalse(api.writes if adapter == sp.MacOS else api.events)
                    self.approve(manager, result['review'])
                    wait(manager, 'off')
                    self.assertEqual(ops.read(), original)
                    self.assertFalse(journal.exists())
                    self.assertFalse(manager.status()['available'])
                    if adapter == sp.MacOS:
                        self.assertEqual(len(api.writes), writes)
                        self.assertEqual(api.disk['ExceptionsList'], ['keep.invalid'])
                    else:
                        self.assertEqual(api.events, ['commit'] * writes + ([39, 37] if plan != 'retire' else []))
                        self.assertEqual(api.values['ProxyOverride'], native.encode('untouched.invalid'))

    def test_changed_journal_plan_scope_or_new_edit_after_review_refuses_confirmation(self):
        for adapter in PREVIOUS:
            for change, code in (('record', 'stale_review'), ('plan', 'stale_review'),
                                 ('scope', 'scope_changed'), ('route', 'settings_changed'),
                                 ('policy', 'unsupported_settings')):
                with self.subTest(platform=adapter.name, change=change):
                    ops = FakeOperations(adapter)
                    old = ops.state
                    manager = self.pending(adapter, ops, old)
                    ops.state = replace(old, fields=adapter.target(PORT))
                    review = manager.action(dict(action='inspect'))['review']
                    if change == 'record':
                        # Same scope, port and prior fields. Different watched session.
                        record = dict(manager.switch._load(), watch='b' * 64)
                        manager.switch.journal.write_bytes(sp._encode(record))
                    elif change == 'plan':
                        ops.state = old
                    elif change == 'scope':
                        ops.state = replace(ops.state, scope='different')
                    elif change == 'policy':
                        ops.state = replace(ops.state, managed=True)
                    else:
                        ops.state = replace(ops.state, fields=adapter.target(PORT + 1))
                    saved = manager.switch.journal.read_bytes()
                    self.approve(manager, review)
                    wait(manager, 'recovery')
                    self.assertEqual(manager.status()['code'], code)
                    self.assertFalse(ops.writes)
                    self.assertEqual(manager.switch.journal.read_bytes(), saved)
                    with self.assertRaisesRegex(sp.ProxyError, 'stale_review'):
                        self.approve(manager, review)

    def test_recheck_expiry_stop_and_payload_validation(self):
        ops = FakeOperations(sp.Windows)
        manager = self.pending(sp.Windows, ops, ops.state)
        ops.state = replace(ops.state, fields=sp.Windows.target(PORT))
        check = dict(action='inspect')
        first = manager.action(check)['review']
        manager.action(check)
        with self.assertRaisesRegex(sp.ProxyError, 'stale_review'):
            self.approve(manager, first)
        review = manager.action(check)['review']
        with patch.object(runtime, 'time', SimpleNamespace(monotonic=lambda: float('inf'))):
            with self.assertRaisesRegex(sp.ProxyError, 'stale_review'):
                self.approve(manager, review)
        review = manager.action(check)['review']
        manager.stop()
        with self.assertRaisesRegex(sp.ProxyError, 'stale_review'):
            self.approve(manager, review)
        for payload in (dict(action='inspect', port=PORT), dict(action='recover', review=review),
                        dict(action='recover', confirm=True, review=None),
                        dict(action='recover', confirm=True, review=review, before={})):
            with self.assertRaises(ValueError):
                manager.action(payload)
        with manager.switch._guard():
            self.assertEqual(manager.action(check), dict(plan='blocked', code='session_busy'))
        manager.switch.journal.write_bytes(b'invalid')
        self.assertEqual(manager.action(check), dict(plan='blocked', code='invalid_recovery_journal'))
        self.assertFalse(ops.writes)

    def test_forced_exit_watcher_and_desktop_restart_after_scope_change(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='0'))
        for adapter in PREVIOUS:
            with self.subTest(platform=adapter.name):
                root = self.folder()
                ops = process.FileOperations(root, 'desktop')
                original = sp.Snapshot('fixture', PREVIOUS[adapter], False, False, False, False)
                ops.save(original)
                crashed = subprocess.run(process._command('parent', root, adapter, 'scope'), timeout=20,
                                         cwd=web_support.ROOT, capture_output=True,
                                         env=dict(os.environ, HOME=str(root), USERPROFILE=str(root)))
                self.assertEqual(crashed.returncode, 47, crashed.stderr)
                deadline = time.monotonic() + 10
                while not (root / 'exit-1').exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue((root / 'exit-1').exists())
                self.assertEqual(ops.current(), replace(original, scope='other', fields=adapter.target(PORT)))
                with patch.object(runtime, 'default_dir', return_value=root / 'journal'), \
                     patch.object(runtime, 'native', return_value=(adapter, ops)):
                    server = web_support.ServerFixture(root / 'desktop')
                try:
                    def send(action, **options):
                        reply = server.client.post('/api/system-proxy', json=dict(action=action, **options))
                        self.assertEqual(reply.status_code, 200)
                        self.assertNotIn('office.invalid', reply.text)
                        self.assertNotIn('fixture', reply.text)
                        return reply.json()

                    manager = server.app.system_proxy
                    self.assertEqual(send('status')['state'], 'recovery')
                    self.assertNotIn('desktop read', ops.events.read_text())
                    self.assertEqual(send('inspect'), dict(plan='blocked', code='scope_changed'))
                    ops.save(replace(original, fields=adapter.target(PORT + 1)))
                    self.assertEqual(send('inspect'), dict(plan='blocked', code='settings_changed'))
                    ops.save(replace(original, fields=adapter.target(PORT)))
                    preview = send('inspect')
                    self.assertEqual(preview['plan'], 'restore')
                    self.assertNotIn('desktop exchange', ops.events.read_text())
                    self.assertEqual(manager.switch.journal.read_bytes(), (root / 'at-exit').read_bytes())
                    send('recover', confirm=True, review=preview['review'])
                    wait(manager, 'off')
                    self.assertEqual(ops.current(), original)
                    self.assertEqual(ops.events.read_text().count('desktop exchange'), 1)
                    self.assertFalse(manager.switch.journal.exists())
                finally:
                    server.close()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class RecoveryBanner(unittest.TestCase):
    setUp = browser.SystemProxyBrowser.setUp

    def test_return_to_original_service_then_recheck_after_an_external_restore(self):
        from playwright.sync_api import expect

        switch = self.server.app.system_proxy.switch
        original = self.ops.state
        with switch._guard():
            switch._save(switch._record(original, PORT, watch='c' * 64))
        self.ops.state = replace(original, scope='different', fields=sp.MacOS.target(PORT))
        self.page.reload()
        inspect = self.banner.locator('#system-proxy-inspect')
        recover = self.banner.locator('#system-proxy-recover')
        inspect.click()
        expect(self.banner).to_contain_text('original network service')
        expect(recover).to_be_hidden()
        self.ops.state = replace(self.ops.state, scope=original.scope)
        inspect.click()
        expect(recover).to_be_visible()
        self.ops.state = original
        self.page.once('dialog', lambda dialog: dialog.accept())
        recover.click()
        expect(self.banner).to_contain_text('Check again')
        expect(recover).to_be_hidden()
        self.assertTrue(switch.journal.exists())
        inspect.click()
        expect(recover).to_have_text('Finish recovery')
        self.assertNotIn('office.invalid', self.banner.inner_html())
        self.page.once('dialog', lambda dialog: dialog.accept())
        recover.click()
        self.page.wait_for_function("() => state.system_proxy?.state === 'off'")
        self.assertFalse(switch.journal.exists())
        self.assertFalse(self.ops.writes)
