"""Regression tests for security hardening and OS-vault integration."""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import signal
import stat
import tempfile
import unittest
from unittest import mock

from proxy_workbench.base import diagnostics, vault
from proxy_workbench.base.storage import db_connection
from proxy_workbench.desktop import profile as desktop_profile, removal
from proxy_workbench.desktop.updates import self_install
from proxy_workbench.gateway import password as gateway_password
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.store import Store
from proxy_workbench.unblock.service import undo as service_undo
from proxy_workbench.unblock.terminal import cli
from proxy_workbench.unblock.ways import warp
from proxy_workbench.workspace import records as workspace_records
from tests.unblock.service import test_unblock_service as base


class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name).resolve()

    @unittest.skipIf(os.name != 'posix', 'POSIX permissions only')
    def test_ensure_layout_tightens_directories_to_0700(self):
        layout = desktop_profile.Layout(
            self.data / 'data', self.data / 'cache', self.data / 'logs', 'environment', self.data, '',
        )
        for folder in (layout.data, layout.cache, layout.logs):
            folder.mkdir(mode=0o755)
            os.chmod(folder, 0o755)
        desktop_profile.ensure_layout(layout)
        for folder in (layout.data, layout.cache, layout.logs):
            self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)

    def test_desktop_journal_redacts_secrets_and_sets_0600(self):
        layout = desktop_profile.Layout(
            self.data / 'data', self.data / 'cache', self.data / 'logs', 'environment', self.data, '',
        )
        desktop_profile.journal(
            layout,
            'test',
            password='my-top-secret-password',
            url='http://user:pass123@proxy.example:8080',
            note='plain',
        )
        path = desktop_profile.journal_path(layout)
        text = path.read_text(encoding='utf-8')
        self.assertNotIn('my-top-secret-password', text)
        self.assertNotIn('pass123', text)
        self.assertIn('plain', text)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_copy_tree_and_self_install_exclude_raw_secrets_and_tighten_modes(self):
        src = self.data / 'src'
        (src / 'unblock').mkdir(parents=True)
        (src / 'gui-settings.json').write_text('{}', encoding='utf-8')
        (src / 'gateway-password.json').write_text('{"password":"' + 'X' * 32 + '"}', encoding='utf-8')
        (src / 'desktop-instance.lock').write_text('{"token":"tok"}', encoding='utf-8')
        (src / 'unblock/owner.json').write_text('{"token":"owner-tok"}', encoding='utf-8')
        (src / 'unblock/nodes.json').write_text('{"nodes":[]}', encoding='utf-8')

        dst = self.data / 'dst'
        self.assertEqual(desktop_profile._copy_tree(src, dst), dst)
        self.assertTrue((dst / 'gui-settings.json').is_file())
        self.assertFalse((dst / 'gateway-password.json').exists())
        self.assertFalse((dst / 'desktop-instance.lock').exists())
        self.assertFalse((dst / 'unblock/owner.json').exists())
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(dst.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((dst / 'gui-settings.json').stat().st_mode), 0o600)

        self_install.copy_data(src, '9.9.9')
        settings_copy = src / 'backups' / 'settings-before-update-9.9.9'
        self.assertTrue((settings_copy / 'gui-settings.json').is_file())
        self.assertFalse((settings_copy / 'gateway-password.json').exists())
        self.assertFalse((settings_copy / 'unblock/owner.json').exists())

    @unittest.skipIf(os.name != 'posix', 'POSIX permissions only')
    def test_atomic_diagnostics_db_and_worker_log_are_0600(self):
        atomic_target = self.data / 'atomic.json'
        proxytool.atomic(atomic_target, '{"ok":true}')
        self.assertEqual(stat.S_IMODE(atomic_target.stat().st_mode), 0o600)

        bundle = diagnostics.build_bundle()
        diag_target = self.data / 'diag.json'
        bundle.save(diag_target)
        self.assertEqual(stat.S_IMODE(diag_target.stat().st_mode), 0o600)

        db_path = self.data / 'proxies.sqlite3'
        conn = db_connection.connect(db_path)
        conn.close()
        self.assertEqual(stat.S_IMODE(db_path.stat().st_mode), 0o600)

        # Simulate worker log opening semantics via the real worker file helper check.
        from proxy_workbench.web import worker as web_worker
        src = Path(web_worker.__file__).read_text(encoding='utf-8')
        self.assertIn('0o600', src)
        self.assertIn('O_NOFOLLOW', src)

    def test_workspace_records_excludes_vault_files(self):
        for name in ('vault-state.json', 'nodes.vault', 'gateway-password.vault'):
            self.assertEqual(workspace_records.classify_excluded_entry(name)['reason'], 'raw_secret_file_excluded')


class VaultIntegrationTests(base.Case):
    def setUp(self):
        super().setUp()
        self.backend = vault.MemoryBackend()
        patch = mock.patch.object(vault, '_BACKEND_OVERRIDE', self.backend)
        patch.start()
        self.addCleanup(patch.stop)

    def test_store_sealed_roundtrip_locked_and_repair_safety(self):
        self.ok('add', text=base.link('One'))
        store = Store(self.data)
        self.assertEqual(len(store.nodes(enabled=None)), 1)

        pv = vault.ProfileVault(self.data)
        status = pv.enable()
        self.assertEqual(status['state'], 'ok')
        sealed_raw = (self.data / 'unblock/nodes.json').read_bytes()
        self.assertTrue(vault.is_sealed(sealed_raw))
        self.assertNotIn(base.PASSWORD.encode(), sealed_raw)

        # Fresh Store reads sealed file transparently.
        store2 = Store(self.data)
        self.assertEqual(len(store2.nodes(enabled=None)), 1)

        # When locked: raises vault_locked and repair() does NOT touch the file.
        self.backend.lock()
        store3 = Store(self.data)
        with self.assertRaises(UnblockError) as ctx:
            store3.nodes(enabled=None)
        self.assertEqual(ctx.exception.code, 'vault_locked')
        with self.assertRaises(UnblockError) as rctx:
            store3.repair()
        self.assertEqual(rctx.exception.code, 'vault_locked')
        self.assertEqual((self.data / 'unblock/nodes.json').read_bytes(), sealed_raw)

        # Service.state() stays usable and reports locked vault instead of crashing.
        self.service.store._cache = None
        self.service.store._vault = None
        self.service._list = (None, ())
        state = self.ok('state')
        self.assertEqual(state['vault']['state'], 'locked')
        self.assertEqual(state['nodes'], [])

        # Unlocking restores access immediately via vault.retry.
        self.backend.unlock()
        retried = self.ok('vault.retry')
        self.assertEqual(retried['state'], 'ok')
        state2 = self.ok('state')
        self.assertEqual(len(state2['nodes']), 1)

    def test_gateway_password_sealed_and_locked_preserves_file(self):
        saved = gateway_password.load(self.data)
        pv = vault.ProfileVault(self.data)
        pv.enable()
        raw = (self.data / gateway_password.FILENAME).read_bytes()
        self.assertTrue(vault.is_sealed(raw))
        self.assertNotIn(saved.encode(), raw)
        self.assertEqual(gateway_password.load(self.data), saved)

        self.backend.lock()
        session_pw = gateway_password.load(self.data)
        self.assertNotEqual(session_pw, saved)
        self.assertEqual((self.data / gateway_password.FILENAME).read_bytes(), raw)

    def test_warp_account_sealed_roundtrip(self):
        import base64
        priv = base64.b64encode(bytes(range(32))).decode('ascii')
        peer = base64.b64encode(bytes(range(32, 64))).decode('ascii')
        account = warp.Account(
            device_id='dev-1', token='tok-1', private_key=priv, peer_key=peer,
            ipv4='172.16.0.2', ipv6='2606:4700::2', servers=('162.159.192.1',),
            reserved=(1, 2, 3),
        )
        path = self.data / 'unblock/warp.json'
        warp.save(account, path)
        pv = vault.ProfileVault(self.data)
        pv.enable()
        self.assertTrue(vault.is_sealed(path.read_bytes()))
        self.assertNotIn(priv.encode(), path.read_bytes())
        self.assertEqual(warp.load(path).private_key, priv)

        self.backend.lock()
        with self.assertRaises(UnblockError) as ctx:
            warp.load(path)
        self.assertEqual(ctx.exception.code, 'vault_locked')

    def test_undo_and_removal_handle_vault_key_and_traces(self):
        self.ok('add', text=base.link('One'))
        self.ok('vault.enable')
        self.backend.lock()
        looked = self.ok('undo.look')
        self.assertTrue(looked['vault_locked'])
        self.assertTrue(looked['vault_key'])
        self.assertIn('logs', looked)

        self.backend.unlock()
        deleted, left = service_undo.forget_passwords(self.service)
        self.assertEqual((deleted, left), (1, 0))

        # removal.wipe cleans vault-state.json, *.vault, and .pwb-* leftovers
        (self.data / 'nodes.locked-deadbeef.vault').write_bytes(b'x')
        (self.data / '.pwb-tmp-0123456789abcdef').write_bytes(b'x')
        (self.data / 'keep-me.txt').write_text('ok', encoding='utf-8')
        self.service.close()  # Farewell waits for the service lock before wiping the workspace.
        left_files = removal.wipe([removal.Place(self.data, False)])
        self.assertEqual(left_files, [])
        self.assertFalse((self.data / vault.STATE_FILE).exists())
        self.assertFalse((self.data / 'nodes.locked-deadbeef.vault').exists())
        self.assertFalse((self.data / '.pwb-tmp-0123456789abcdef').exists())
        self.assertTrue((self.data / 'keep-me.txt').exists())

    def test_only_a_press_about_the_lock_lets_the_system_ask(self):
        """Nobody waits for the question of a Mac at a start, and behind it the application would stand still."""
        asks = []

        def watched(name):
            real = getattr(vault.ProfileVault, name)

            def call(self, *args, **options):
                asks.append((name, getattr(vault._ASKS, 'now', False)))
                return real(self, *args, **options)
            return mock.patch.object(vault.ProfileVault, name, call)
        with watched('enable'), watched('disable'), watched('reset'):
            for name, options in (('enable', {}), ('disable', {}), ('reset', dict(agree=True))):
                self.ok('vault.' + name, **options)
        self.assertEqual(asks, [('enable', True), ('disable', True), ('reset', True)])
        asks.clear()
        with watched('status'):
            self.ok('vault.retry')
            self.assertIn(('status', True), asks)
            asks.clear()
            self.ok('state')
        self.assertEqual(set(asks), {('status', False)})

    def test_vault_cli_offline_status_on_off_reset(self):
        self.service.store.add_text(base.link('One'))
        self.service.close()

        def run_cli(*args):
            out = io.StringIO()
            before = signal.getsignal(signal.SIGTERM)
            with redirect_stdout(out):
                # The CLI restores the caller's signal handlers after Client suppresses interrupts on exit.
                code = cli.main(['vault', *args, '--data', str(self.data), '--json'])
            self.assertEqual(signal.getsignal(signal.SIGTERM), before)
            return code, json.loads(out.getvalue())

        code, res = run_cli('status')
        self.assertEqual((code, res['state']), (0, 'off'))
        code, res = run_cli('on')
        self.assertEqual((code, res['state'], res['enabled']), (0, 'ok', True))
        code, res = run_cli('off')
        self.assertEqual((code, res['state'], res['enabled']), (0, 'off', False))
        run_cli('on')
        self.backend.clear()
        code, res = run_cli('reset', '--yes')
        self.assertEqual((code, res['state']), (0, 'off'))
        self.assertEqual(len(res['moved_aside']), 1)


if __name__ == '__main__':
    unittest.main()
