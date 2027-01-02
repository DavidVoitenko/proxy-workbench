"""Files held for a moment in proxy_workbench.unblock."""
from __future__ import annotations

import asyncio
import base64
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from proxy_workbench.base import held
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.store import Store
from proxy_workbench.unblock.servers import cloud_ip, entry_wizard, portmap, server
from proxy_workbench.unblock.service import countries, files, moving, programs, rules, shield
from proxy_workbench.unblock.service import service as service_module
from proxy_workbench.unblock.service.service import Private, Service
from proxy_workbench.unblock.ways import psiphon, tor_bundle, warp
from proxy_workbench.vpn import distribution as vpn_distribution


def _warp_account(byte=b'\x11', device_id='dev-1'):
    b64 = lambda data: base64.b64encode(data).decode('ascii')
    client = b64(X25519PrivateKey.from_private_bytes(byte * 32).private_bytes_raw())
    peer = b64(X25519PrivateKey.from_private_bytes(b'\x22' * 32).public_key().public_bytes_raw())
    return warp.Account(
        device_id=device_id, token='tok-1', private_key=client, peer_key=peer,
        ipv4='172.16.0.2', ipv6='2606:4700:110:8a36::2', reserved=(1, 2, 3),
        servers=('162.159.192.7',), accepted='2026-12-22T00:00:00Z',
    )


def _plan():
    return server.create_plan('203.0.113.9', cover='cover.example.org', now=1.797e9)


def _flaky(real, target, *, failures=1, predicate=None):
    """Fail the first `failures` matching calls with PermissionError, then delegate to `real`."""
    state = [failures, 0]

    def wrapper(*args, **kwargs):
        matches = predicate(*args, **kwargs) if predicate else (target is None or (args and str(args[0]) == str(target)))
        if matches and state[0] > 0:
            state[0] -= 1
            state[1] += 1
            raise PermissionError(13, 'held')
        return real(*args, **kwargs)

    return wrapper, state


class HeldUnblockCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.folder = self.data / 'unblock'
        self.folder.mkdir(parents=True, exist_ok=True)
        for patcher in (mock.patch.object(held, 'TRIES', 3), mock.patch.object(held, 'PAUSE', 0)):
            patcher.start()
            self.addCleanup(patcher.stop)


class ShieldWarpCacheTests(HeldUnblockCase):
    def _shield(self):
        service = SimpleNamespace(folder=self.folder)
        return shield.Shield(service)


    def test_deleted_warp_file_drops_immediately(self):
        p1, _ = warp.account_paths(self.folder)
        account = _warp_account()
        warp.save(account, p1)
        made = self._shield()
        self.assertEqual(made._warp_accounts(), (account,))
        p1.unlink()
        self.assertEqual(made._warp_accounts(), ())

    def test_a_closed_password_store_is_no_missing_account(self):
        account, path = _warp_account(), warp.account_paths(self.folder)[0]
        warp.save(account, path)
        made = self._shield()
        for code in ('vault_locked', 'vault_key_lost'):
            with mock.patch.object(warp, 'load', side_effect=UnblockError(code)):
                self.assertEqual(made._warp_accounts(), ())     # The state of the page goes on.
                for ask in (warp.load_accounts, warp.pick_account):
                    with self.assertRaises(UnblockError) as caught:     # Else a second registration would follow.
                        ask(self.folder)
                    self.assertEqual(caught.exception.code, code)
        self.assertEqual(made._warp_accounts(), (account,))     # The file has not changed, only the store is open.


class PrivateAndCoreTests(HeldUnblockCase):

    def test_damaged_json_still_counts_as_empty(self):
        path = self.folder / 'service.json'
        path.write_text('{bad json', encoding='utf-8')
        self.assertEqual(Private(path).get('options', {}), {})


    def test_register_through_any_does_not_block_loop_during_core_check(self):
        import time
        node = SimpleNamespace(kind='trojan', server='203.0.113.5', options={'type': 'trojan'}, source='personal')
        service = SimpleNamespace(
            data=self.data,
            options=lambda: {'allow_public': False},
            core=lambda: (time.sleep(0.15), {'installed': False})[1],
        )

        async def run():
            gaps, last = [], time.monotonic()

            async def beat():
                nonlocal last
                while True:
                    await asyncio.sleep(0.01)
                    now = time.monotonic()
                    gaps.append(now - last)
                    last = now

            task = asyncio.create_task(beat())
            await asyncio.sleep(0.03)
            with (mock.patch.object(shield, 'own_servers', return_value=[node]),
                  mock.patch.object(shield, 'carries_udp', return_value=True),
                  mock.patch.object(shield, 'proven', return_value=True)):
                with self.assertRaises(UnblockError) as caught:
                    await shield.register_through_any(service, lambda: False)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            self.assertEqual(caught.exception.code, 'core_missing')
            return max(gaps)

        self.assertLess(asyncio.run(run()), 0.1)


class StoreHeldTests(HeldUnblockCase):
    def test_repair_reads_and_rolls_back_patiently(self):
        store = Store(self.data)
        store.path.parent.mkdir(parents=True, exist_ok=True)
        store.path.write_text('{damaged', encoding='utf-8')
        original_replace = os.replace
        flaky_replace, state = _flaky(
            original_replace, None, failures=1,
            predicate=lambda src, dst: Path(src).name.startswith('nodes.damaged-') and Path(dst) == store.path,
        )
        with (mock.patch.object(Store, '_save', side_effect=UnblockError('store_unwritable')),
              mock.patch.object(os, 'replace', side_effect=flaky_replace)):
            with self.assertRaises(UnblockError) as caught:
                store.repair()
        self.assertEqual(caught.exception.code, 'store_unwritable')
        self.assertEqual(state[1], 1)
        self.assertTrue(store.path.exists())
        self.assertEqual(store.path.read_text('utf-8'), '{damaged')

    def test_save_cleanup_unlink_retries_once_and_persistent_refusal_raises(self):
        store = Store(self.data)
        store.folder.mkdir(parents=True, exist_ok=True)
        temp = store.folder / '.nodes-new.tmp'
        flaky_unlink, state = _flaky(
            Path.unlink, None, failures=1,
            predicate=lambda p, *_, **__: Path(p) == temp and temp.exists(),
        )
        with (mock.patch.object(os, 'replace', side_effect=PermissionError(13, 'held')),
              mock.patch.object(Path, 'unlink', flaky_unlink)):
            with self.assertRaises(UnblockError) as caught:
                store._save(store._load())
        self.assertEqual(caught.exception.code, 'store_unwritable')
        self.assertEqual(state[1], 1)
        self.assertFalse(temp.exists())

        def refuse_existing_temp(p, *_, **__):
            if Path(p) == temp and temp.exists():
                raise PermissionError(13, 'held')
            return real_unlink(p, *_, **__)

        real_unlink = Path.unlink
        with (mock.patch.object(os, 'replace', side_effect=PermissionError(13, 'held')),
              mock.patch.object(Path, 'unlink', refuse_existing_temp)):
            with self.assertRaises(UnblockError) as caught:
                store._save(store._load())
        self.assertEqual(caught.exception.code, 'store_unwritable')
        self.assertTrue(temp.exists())


class ServerAndMovingHeldTests(HeldUnblockCase):
    def test_save_and_load_plan_retry_and_fail_on_persistent_refusal(self):
        path = self.folder / 'server.json'
        made = _plan()
        flaky_replace, rep_state = _flaky(os.replace, None, failures=1, predicate=lambda src, dst: Path(dst) == path)
        with mock.patch.object(os, 'replace', side_effect=flaky_replace):
            server.save_plan(path, made)
        self.assertEqual(rep_state[1], 1)
        self.assertTrue(path.exists())

        flaky_open, open_state = _flaky(open, path, failures=1)
        with mock.patch('builtins.open', side_effect=flaky_open):
            self.assertEqual(server.load_plan(path).address, made.address)
        self.assertEqual(open_state[1], 1)

        with mock.patch.object(os, 'replace', side_effect=PermissionError(13, 'held')):
            with self.assertRaises(PermissionError):
                server.save_plan(path, made)
        self.assertEqual(list(self.folder.glob('.server-*')), [])

        flaky_unlink, unl_state = _flaky(os.unlink, None, failures=1, predicate=lambda p: Path(p).name.startswith('.server-'))
        with (mock.patch.object(os, 'replace', side_effect=OSError('no')),
              mock.patch.object(os, 'unlink', side_effect=flaky_unlink)):
            with self.assertRaises(OSError):
                server.save_plan(path, made)
        self.assertEqual(unl_state[1], 1)
        self.assertEqual(list(self.folder.glob('.server-*')), [])

    def test_moving_take_rented_retries_rollback_unlink(self):
        path = self.folder / 'server.json'
        service = SimpleNamespace(folder=self.folder, private=Private(self.folder / 'service.json'))
        part = dict(private=dict(server={}), files={'server.json': json.dumps(dict(bad=True))})
        flaky_unlink, state = _flaky(Path.unlink, None, failures=1, predicate=lambda p, **_: Path(p) == path)
        with mock.patch.object(Path, 'unlink', flaky_unlink):
            moving._take_rented(service, part)
        self.assertEqual(state[1], 1)
        self.assertFalse(path.exists())


class WaysAndWizardHeldTests(HeldUnblockCase):
    def test_entry_wizard_new_identity_retries_replace_and_cleanup(self):
        path = self.folder / 'entry-ssh'
        flaky_replace, rep_state = _flaky(os.replace, None, failures=1, predicate=lambda src, dst: Path(dst) == path.resolve())
        with mock.patch.object(os, 'replace', side_effect=flaky_replace):
            made = entry_wizard.new_identity(self.folder)
        self.assertEqual(rep_state[1], 1)
        self.assertEqual(Path(made['path']), path.resolve())

        other = self.folder / 'second'
        other.mkdir()
        flaky_unlink, unl_state = _flaky(
            Path.unlink, None, failures=1, predicate=lambda p, **_: Path(p).name.startswith('.entry-ssh-'),
        )
        with (mock.patch.object(os, 'replace', side_effect=PermissionError(13, 'held')),
              mock.patch.object(Path, 'unlink', flaky_unlink)):
            with self.assertRaises(UnblockError) as caught:
                entry_wizard.new_identity(other)
        self.assertEqual(caught.exception.code, 'identity_unavailable')
        self.assertEqual(unl_state[1], 1)
        self.assertEqual(list(other.glob('.entry-ssh-*')), [])


    def test_psiphon_start_retries_config_unlink(self):
        cfg = self.folder / 'run.json'
        cfg.write_text('{}', encoding='utf-8')
        prog = self.folder / 'psiphon'
        prog.write_bytes(b'bin')
        client = psiphon.Client.__new__(psiphon.Client)
        client._starting = client._stopping = False
        client._reader = None
        client._program = prog
        client._sha256 = 'abc'
        client._reset = lambda: None
        client._write_config = lambda: cfg
        client._launch = mock.AsyncMock(side_effect=UnblockError('psiphon_start_failed'))
        client._end = mock.AsyncMock()
        flaky_unlink, state = _flaky(Path.unlink, None, failures=1, predicate=lambda p, **_: Path(p) == cfg)
        with (mock.patch.object(psiphon, 'fingerprint', return_value='abc'),
              mock.patch.object(Path, 'unlink', flaky_unlink)):
            with self.assertRaises(UnblockError):
                asyncio.run(client.start())
        self.assertEqual(state[1], 1)
        self.assertFalse(cfg.exists())

    def test_warp_reregister_retries_extra_unlink(self):
        p1, p2 = warp.account_paths(self.folder)
        first = _warp_account(b'\x11', 'dev-1')
        second = _warp_account(b'\x33', 'dev-2')
        warp.save(first, p1)
        warp.save(second, p2)
        service = SimpleNamespace(
            folder=self.folder,
            registering=asyncio.Lock(),
            connection=SimpleNamespace(settings={}),
            _shield=None,
            auto=SimpleNamespace(way=None),
        )
        job = SimpleNamespace(stopped=lambda: False)
        flaky_unlink, state = _flaky(Path.unlink, None, failures=1, predicate=lambda p, **_: Path(p) == p2)
        with (mock.patch('proxy_workbench.unblock.service.ways._server_proxy', return_value='http://127.0.0.1:1080'),
              mock.patch.object(warp, 'remove', new=mock.AsyncMock()),
              mock.patch.object(warp, 'register', new=mock.AsyncMock(return_value=first)),
              mock.patch.object(Path, 'unlink', flaky_unlink)):
            asyncio.run(programs.warp_reregister(service, job, accept_terms=True))
        self.assertEqual(state[1], 1)
        self.assertFalse(p2.exists())


class TorBundleHeldTests(HeldUnblockCase):
    def _setup_existing(self):
        target = self.folder / f'tor-{tor_bundle.VERSION}'
        bin_dir = target / 'tor'
        bin_dir.mkdir(parents=True)
        exe = bin_dir / ('tor.exe' if os.name == 'nt' else 'tor')
        exe.write_bytes(b'old-tor')
        return target, exe

    def _fake_unpack(self, _archive, stage):
        bin_dir = stage / 'tor'
        bin_dir.mkdir(parents=True)
        (bin_dir / ('tor.exe' if os.name == 'nt' else 'tor')).write_bytes(b'new-tor')

    def test_install_retries_replace_of_existing_bundle(self):
        target, exe = self._setup_existing()
        flaky_replace, state = _flaky(
            os.replace, None, failures=1,
            predicate=lambda src, dst: Path(src).name.startswith('.tor-') and Path(dst) == target,
        )
        with (mock.patch.object(vpn_distribution, '_packed', return_value=b'x'),
              mock.patch.object(tor_bundle, '_unpack', side_effect=self._fake_unpack),
              mock.patch.object(tor_bundle, '_seal'),
              mock.patch.object(os, 'replace', side_effect=flaky_replace)):
            installed = tor_bundle.install(self.data, lambda *_: None, ())
        self.assertEqual(state[1], 1)
        self.assertEqual(installed.read_bytes(), b'new-tor')
        self.assertEqual(exe, installed)


class CloudCountriesRulesFilesHeldTests(HeldUnblockCase):
    def test_cloud_ip_write_and_rows_retry_and_persist_refusal_raises(self):
        path = self.folder / 'cloud-ip.json'
        guard = cloud_ip.Guard(path)
        record = dict(id='r1', provider='hetzner', place='eu', server='s1', at=1, done=False)
        flaky_replace, rep_state = _flaky(os.replace, None, failures=1, predicate=lambda src, dst: Path(dst) == path)
        with mock.patch.object(os, 'replace', side_effect=flaky_replace):
            guard.save(record)
        self.assertEqual(rep_state[1], 1)

        flaky_read, read_state = _flaky(Path.read_text, None, failures=1, predicate=lambda p, **_: Path(p) == path)
        with mock.patch.object(Path, 'read_text', flaky_read):
            self.assertEqual(len(guard.rows()), 1)
        self.assertEqual(read_state[1], 1)

        with mock.patch.object(os, 'replace', side_effect=PermissionError(13, 'held')):
            with self.assertRaises(UnblockError) as caught:
                guard.save(dict(record, id='r2'))
        self.assertEqual(caught.exception.code, 'rotation_record_unwritable')
        self.assertEqual(list(self.folder.glob('cloud-ip.json.*')), [])

    def test_countries_summary_does_not_cache_permission_error(self):
        lists = countries.Lists(SimpleNamespace(folder=self.folder))
        lists.path.write_text(json.dumps(dict(at=100, counts=dict(DE=3))), encoding='utf-8')
        flaky_read, state = _flaky(Path.read_text, None, failures=1, predicate=lambda p, *_, **__: Path(p) == lists.path)
        with mock.patch.object(Path, 'read_text', flaky_read):
            self.assertEqual(lists.summary(), (100, {'DE': 3}))
        self.assertEqual(state[1], 1)

        fresh = countries.Lists(SimpleNamespace(folder=self.folder))
        with mock.patch.object(Path, 'read_text', side_effect=PermissionError(13, 'held')):
            self.assertEqual(fresh.summary(), (None, {}))
        self.assertEqual(fresh.summary(), (100, {'DE': 3}))

    def test_rules_names_save_retries_and_persistent_refusal_raises(self):
        names = rules.Names(self.folder)
        flaky_replace, rep_state = _flaky(os.replace, None, failures=1, predicate=lambda src, dst: Path(dst) == names.path)
        with mock.patch.object(os, 'replace', side_effect=flaky_replace):
            names.save(['example.org'])
        self.assertEqual(rep_state[1], 1)
        self.assertEqual(names.rows(), ('example.org',))

        flaky_unlink, unl_state = _flaky(os.unlink, None, failures=1, predicate=lambda p: Path(p).name.startswith('.ads'))
        with (mock.patch.object(os, 'replace', side_effect=PermissionError(13, 'held')),
              mock.patch.object(os, 'unlink', side_effect=flaky_unlink)):
            with self.assertRaises(UnblockError) as caught:
                names.save(['other.org'])
        self.assertEqual(caught.exception.code, 'storage_failed')
        self.assertEqual(unl_state[1], 1)
        self.assertEqual(list(self.folder.glob('.ads*')), [])

    def test_uploads_drop_retries_unlink_and_clears_state(self):
        uploads = files.Uploads(self.folder)
        uploads.begin(10)
        target = Path(uploads._path)
        flaky_unlink, state = _flaky(os.unlink, target, failures=1)
        with mock.patch.object(os, 'unlink', side_effect=flaky_unlink):
            uploads.drop()
        self.assertEqual(state[1], 1)
        self.assertFalse(target.exists())
        self.assertIsNone(uploads._path)

        uploads.begin(10)
        target2 = Path(uploads._path)
        with mock.patch.object(os, 'unlink', side_effect=PermissionError(13, 'held')):
            uploads.drop()
        self.assertIsNone(uploads._path)
        self.assertTrue(target2.exists())


if __name__ == '__main__':
    unittest.main()
