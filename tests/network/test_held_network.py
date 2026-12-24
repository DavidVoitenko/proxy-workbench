"""Files that another process holds for a moment, across the network helpers."""
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import held, local_files
from proxy_workbench.network import ipv6_prefix, pace, router_profile_refresh as refresh
from proxy_workbench.network import system_proxy as sp, trust_panel
from proxy_workbench.network.corporate import pac
from proxy_workbench.network.dns import system as dns, system_apply as apply
from proxy_workbench.network.trusted import networks as tn
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.vpn.exits import VpnError
from tests.network import test_network_trust_panel162 as trust_tests
from tests.network.test_system_proxy import HEALTHY, PORT, PREVIOUS, FakeOperations


class _Ticks:
    """Zero-sleep Event stand-in that yields a fixed number of poll turns."""

    def __init__(self, turns, on_wait=None):
        self.left = turns
        self.on_wait = on_wait

    def is_set(self):
        return False

    def wait(self, seconds):
        if self.on_wait is not None:
            self.on_wait()
        if self.left <= 0:
            return True
        self.left -= 1
        return False


class _HeldCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(held, 'TRIES', 3))
        self.enterContext(patch.object(held, 'PAUSE', 0))

    def _refuse_once(self, target_fn, target_path, *, times=1):
        """Wrap an os/Path callable so it raises PermissionError `times` times for `target_path`."""
        left = [times]
        name = str(target_path)

        def wrapped(*args, **kwargs):
            hit = any(str(arg) == name for arg in args)
            if hit and left[0] > 0:
                left[0] -= 1
                raise PermissionError(13, 'held')
            return target_fn(*args, **kwargs)

        return wrapped, left


class _FakeDnsBackend:
    kind = 'services'
    protocols = ('doh',)
    interactive = False
    admin = False
    port = 5353
    watch = 1

    def __init__(self):
        self.servers = {'Wi-Fi': ['192.0.2.1']}
        self.reads = []

    def problem(self):
        return None

    def read(self, keys=None):
        if keys is not None and self.reads:
            step = self.reads.pop(0)
            if isinstance(step, Exception):
                raise step
            return step
        return dict(self.servers)

    def target(self, before, choice, port):
        return {'Wi-Fi': ['127.0.0.1']}

    def commands(self, before, after):
        return ()

    def write(self, before, after):
        self.servers = dict(after)


class SystemDnsHeldTests(_HeldCase):
    def setUp(self):
        super().setUp()
        self.backend = _FakeDnsBackend()
        self.choice = dns.Choice.of(dns.load().resolvers['cloudflare'], 'doh')
        self.guard = Mock(alive=True)
        self.guard.close.return_value = True
        self.switch = apply.Switch(
            self.root / 'dns', {'local': self.backend}, check=lambda: True,
            guard=lambda *a: self.guard, tick=0.001,
        )
        self.switch.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.record = dict(
            version=1, method='local', kind=self.backend.kind, state='active',
            before={'Wi-Fi': ['192.0.2.1']}, after={'Wi-Fi': ['127.0.0.1']},
            choice=self.choice.public(), port=5353,
        )

    def test_journal_save_load_retire_retry_once_and_fail_when_held(self):
        wrapped, left = self._refuse_once(os.replace, self.switch.journal, times=1)
        with patch.object(os, 'replace', wrapped):
            self.switch._save(self.record)
        self.assertEqual(left[0], 0)

        wrapped, left = self._refuse_once(Path.read_bytes, self.switch.journal, times=1)
        with patch.object(Path, 'read_bytes', wrapped):
            self.assertEqual(self.switch._load(), self.record)
        self.assertEqual(left[0], 0)

        wrapped, left = self._refuse_once(Path.unlink, self.switch.journal, times=1)
        with patch.object(Path, 'unlink', wrapped):
            self.switch._retire()
        self.assertEqual(left[0], 0)
        self.assertFalse(self.switch.journal.exists())

        with patch.object(os, 'replace', side_effect=PermissionError(13, 'held')):
            with self.assertRaises(UnblockError) as err:
                self.switch._save(self.record)
            self.assertEqual(err.exception.code, 'journal_write_failed')
        self.assertEqual(list(self.switch.directory.glob('.system-dns-*')), [])

        self.switch._save(self.record)
        with patch.object(Path, 'read_bytes', side_effect=PermissionError(13, 'held')):
            with self.assertRaises(UnblockError) as err:
                self.switch._load()
            self.assertEqual(err.exception.code, 'invalid_recovery_journal')
        with patch.object(Path, 'unlink', side_effect=PermissionError(13, 'held')):
            with self.assertRaises(PermissionError):
                self.switch._retire()

    def test_run_forgives_two_transient_read_errors_and_exits_on_third_or_change(self):
        with patch.object(dns, 'check_port'):
            plan = self.switch.preview(self.choice, 'local')
        # First read is _activate read-back; next 2 fail transiently; 4th succeeds; 5th is final revert read.
        self.backend.reads = [
            {'Wi-Fi': ['127.0.0.1']},
            UnblockError('read_failed'),
            UnblockError('system_timeout'),
            {'Wi-Fi': ['127.0.0.1']},
        ]
        self.switch.run(plan, 'data', _Ticks(3), confirmed=True)
        self.assertEqual(self.backend.servers, {'Wi-Fi': ['192.0.2.1']})

        self.backend.reads = [
            {'Wi-Fi': ['127.0.0.1']},
            UnblockError('read_failed'),
            UnblockError('read_failed'),
            UnblockError('system_timeout'),
        ]
        with self.assertRaises(UnblockError) as err:
            self.switch.run(plan, 'data', _Ticks(5), confirmed=True)
        self.assertEqual(err.exception.code, 'system_timeout')
        self.assertEqual(self.backend.servers, {'Wi-Fi': ['192.0.2.1']})

        self.backend.reads = [
            {'Wi-Fi': ['127.0.0.1']},
            {'Wi-Fi': ['198.51.100.9']},
        ]
        with self.assertRaises(UnblockError) as err:
            self.switch.run(plan, 'data', _Ticks(5), confirmed=True)
        self.assertEqual(err.exception.code, 'settings_changed')

    def test_run_rechecks_next_tick_after_forgiven_read_error(self):
        self.backend.watch = 60
        with patch.object(dns, 'check_port'):
            plan = self.switch.preview(self.choice, 'local')
        plain = {'Wi-Fi': ['198.51.100.9']}
        self.backend.reads = [
            {'Wi-Fi': ['127.0.0.1']},
            UnblockError('system_timeout'),
            UnblockError('system_timeout'),
            plain,
            plain,
        ]
        ticks = [0]
        with self.assertRaises(UnblockError) as err:
            self.switch.run(plan, 'data', _Ticks(1000, lambda: ticks.__setitem__(0, ticks[0] + 1)), confirmed=True)
        self.assertEqual(err.exception.code, 'settings_changed')
        self.assertEqual(ticks[0], 62)

        # A good read on tick 61 resets read_misses so the next read waits until tick 120.
        self.backend.servers = {'Wi-Fi': ['192.0.2.1']}
        read_ticks = []
        tick = [0]

        def tracked_read(keys=None):
            if keys is not None and tick[0] > 0:
                read_ticks.append(tick[0])
                if tick[0] == 60:
                    raise UnblockError('system_timeout')
                return dict(self.backend.servers)
            return dict(self.backend.servers)

        self.backend.read = tracked_read
        self.switch.run(plan, 'data', _Ticks(125, lambda: tick.__setitem__(0, tick[0] + 1)), confirmed=True)
        self.assertEqual(read_ticks[:3], [60, 61, 120])


class SystemProxyHeldTests(_HeldCase):
    def setUp(self):
        super().setUp()
        self.backend = FakeOperations(sp.Windows)
        self.switch = sp.Switch(self.root / 'proxy', sp.Windows, self.backend)
        self.switch.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.record = self.switch._record(self.backend.state, PORT)

    def test_journal_load_retire_archive_retry_once_and_fail_when_held(self):
        self.switch._save(self.record)
        wrapped, left = self._refuse_once(Path.open, self.switch.journal, times=1)
        with patch.object(Path, 'open', wrapped):
            self.assertEqual(self.switch._load(), self.record)
        self.assertEqual(left[0], 0)

        wrapped, left = self._refuse_once(Path.unlink, self.switch.journal, times=1)
        with patch.object(Path, 'unlink', wrapped):
            self.switch._retire(self.record)
        self.assertEqual(left[0], 0)

        self.switch._save(self.record)
        wrapped, left = self._refuse_once(os.replace, self.switch.journal, times=1)
        with patch.object(os, 'replace', wrapped):
            self.switch._archive()
        self.assertEqual(left[0], 0)
        self.assertFalse(self.switch.journal.exists())

        self.switch._save(self.record)
        with patch.object(Path, 'open', side_effect=PermissionError(13, 'held')):
            with self.assertRaisesRegex(sp.ProxyError, '^invalid_recovery_journal$'):
                self.switch._load()
        with patch.object(Path, 'unlink', side_effect=PermissionError(13, 'held')):
            with self.assertRaisesRegex(sp.ProxyError, '^journal_cleanup_failed$'):
                self.switch._retire(self.record)
        with patch.object(os, 'replace', side_effect=PermissionError(13, 'held')):
            with self.assertRaisesRegex(sp.ProxyError, '^journal_cleanup_failed$'):
                self.switch._archive()

    def test_run_forgives_two_read_failed_ticks_after_verify_and_fails_immediately_otherwise(self):
        real_read = self.backend.read
        calls = [0]

        def transient():
            calls[0] += 1
            # 1: preflight, 2: initial verify, 3-4: transient misses, 5: recover, 6: restore read
            if calls[0] in (3, 4):
                raise RuntimeError('transient')
            return real_read()

        self.backend.read = transient
        self.switch.run(PORT, probe=lambda port: HEALTHY, stop=_Ticks(3), confirmed=True)
        self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])

        calls[0] = 0

        def three_misses():
            calls[0] += 1
            if calls[0] in (3, 4, 5):
                raise RuntimeError('transient')
            return real_read()

        self.backend.read = three_misses
        with self.assertRaisesRegex(sp.ProxyError, '^read_failed$'):
            self.switch.run(PORT, probe=lambda port: HEALTHY, stop=_Ticks(5), confirmed=True)
        self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])

        # Immediate exit on settings_changed even after verification.
        calls[0] = 0

        def changed():
            calls[0] += 1
            if calls[0] == 3:
                return replace(real_read(), fields={'ProxyEnable': 0})
            return real_read()

        self.backend.read = changed
        with self.assertRaisesRegex(sp.ProxyError, '^settings_changed$'):
            self.switch.run(PORT, probe=lambda port: HEALTHY, stop=_Ticks(5), confirmed=True)
        # 1 preflight, 2 verify, 3 changed, 4 restore plan, 5 restore read-back (no retry).
        self.assertEqual(calls[0], 5)

        # Immediate exit on gateway_unavailable (real withdrawal or lost listener).
        probes = iter((HEALTHY, HEALTHY, HEALTHY, replace(HEALTHY, available=0)))
        self.backend.read = real_read
        with self.assertRaisesRegex(sp.ProxyError, '^gateway_unavailable$'):
            self.switch.run(PORT, probe=lambda port: next(probes), stop=_Ticks(5), confirmed=True)


class PaceHeldTests(_HeldCase):
    def setUp(self):
        super().setUp()
        self.file = self.root / 'pace.json'
        self.initial = dict(
            salt='shared-salt',
            routers={'other': dict(proven=300, limit=500, rate=40.0, knee=35.0, at=int(time.time()))},
        )
        self.file.write_text(json.dumps(self.initial), encoding='utf-8')
        self.pace = pace.Pace(threads=False)
        self.pace.share(self.root)
        self.pace._router = 'mine'

    def test_read_and_flush_do_not_retry_or_stall_event_loop_under_lock(self):
        with patch.object(held, 'TRIES', 5), patch.object(held, 'PAUSE', 0.05):
            reads = [0]
            real_read = Path.read_text

            def refuse_read(path, *args, **kwargs):
                if path == self.file:
                    reads[0] += 1
                    raise PermissionError(13, 'held')
                return real_read(path, *args, **kwargs)

            with patch.object(Path, 'read_text', refuse_read):
                self.assertEqual(self.pace._salt(), self.pace._own_salt)
            self.assertEqual(reads[0], 1)

            replaces = [0]
            real_replace = os.replace

            def refuse_replace(src, dst, *args, **kwargs):
                if str(dst) == str(self.file):
                    replaces[0] += 1
                    raise PermissionError(13, 'held')
                return real_replace(src, dst, *args, **kwargs)

            with patch.object(os, 'replace', refuse_replace):
                self.pace.flush()
            self.assertEqual(replaces[0], 1)

            # _said() runs under Pace._lock in pace-look and must not block the asyncio loop.
            started = threading.Event()
            p = self.pace

            def fall():
                with p._lock:
                    p.full = True
                    p._fell = (p._clock(), 100., .1, 100, False)
                    p._troubles.append([0, None])
                    started.set()
                    p._said(p._clock(), (0.0, False))

            async def run_loop():
                worst = 0.0
                thread = threading.Thread(target=fall)

                async def beat():
                    nonlocal worst
                    last = time.monotonic()
                    while thread.is_alive() or not started.is_set():
                        await asyncio.sleep(0.005)
                        now = time.monotonic()
                        worst = max(worst, now - last)
                        last = now

                task = asyncio.create_task(beat())
                await asyncio.sleep(0)
                thread.start()
                started.wait()
                await p.turn(first=True)
                await task
                return worst

            with patch.object(Path, 'read_text', refuse_read), patch.object(os, 'replace', refuse_replace):
                stall = asyncio.run(run_loop())
            self.assertLess(stall, 0.1)

    def test_flush_preserves_on_windows_and_self_heals_on_posix_when_read_refused(self):
        original = self.file.read_text('utf-8')
        with patch.object(Path, 'read_text', side_effect=PermissionError(13, 'held')):
            with patch.object(pace.os, 'name', 'nt'):
                self.pace.flush()
        self.assertEqual(self.file.read_text('utf-8'), original)

        with patch.object(Path, 'read_text', side_effect=PermissionError(13, 'held')):
            with patch.object(pace.os, 'name', 'posix'):
                self.pace.flush()
        saved = json.loads(self.file.read_text('utf-8'))
        self.assertEqual(saved['salt'], self.pace._own_salt)
        self.assertIn('mine', saved['routers'])

        if os.name == 'posix' and os.geteuid() != 0:
            self.file.write_text('{}', encoding='utf-8')
            self.file.chmod(0)
            p = pace.Pace(threads=False)
            p.share(self.root)
            p._router = 'mine'
            p.proven = 300
            p.flush()
            self.assertTrue(self.file.stat().st_mode & 0o400)
            healed = json.loads(self.file.read_text('utf-8'))
            self.assertIn('salt', healed)
            self.assertIn('mine', healed['routers'])


class RouterProfileHeldTests(_HeldCase):
    def setUp(self):
        super().setUp()
        self.state = self.root / '.profile.refresh.json'
        record = dict(
            schema=refresh._SCHEMA, binding='b' * 64, options='o' * 64, policy='p' * 64,
            members=['m' * 64], count=1, outputs=['x' * 64],
        )
        self.record = record
        self.state.write_bytes(refresh._encode(dict(record, checksum=refresh._digest(record))))
        self.state.chmod(0o600)

    def test_read_and_load_retry_once_and_fail_when_held(self):
        wrapped, left = self._refuse_once(os.open, self.state, times=1)
        with patch.object(os, 'open', wrapped):
            loaded, _ = refresh._load(self.state, 'b' * 64, refresh._SCHEMA)
        self.assertEqual(left[0], 0)
        self.assertEqual(loaded, self.record)

        with patch.object(os, 'open', side_effect=PermissionError(13, 'held')):
            with self.assertRaises(VpnError) as err:
                refresh._load(self.state, 'b' * 64, refresh._SCHEMA)
            self.assertEqual(err.exception.code, 'approval_unavailable')

    def test_read_check_and_publish_do_not_nest_patiently(self):
        target = self.root / 'new-out.yaml'
        _, state_info = refresh._read(self.state, refresh._STATE_LIMIT, 'approval_unavailable')
        previous = refresh._revision(state_info)
        real_open = os.open
        calls = [0]

        def refuse(path, *args, **kwargs):
            if str(path) == str(self.state):
                calls[0] += 1
                raise PermissionError(13, 'held')
            return real_open(path, *args, **kwargs)

        with patch.object(os, 'open', refuse):
            with self.assertRaises(VpnError):
                refresh._read(self.state, refresh._STATE_LIMIT, 'approval_unavailable')
        self.assertEqual(calls[0], held.TRIES)

        calls[0] = 0
        with patch.object(os, 'open', refuse):
            with self.assertRaises(PermissionError):
                refresh._check(self.state, previous)
        self.assertEqual(calls[0], held.TRIES)

        parent = self.root.lstat()
        pub_calls = [0]

        def refuse_pub(*args, **kwargs):
            pub_calls[0] += 1
            raise PermissionError(13, 'held')

        with refresh._stage(None, target, b'new') as staged:
            with patch.object(local_files, '_publish', refuse_pub):
                with self.assertRaises(PermissionError):
                    refresh._publish(None, parent, staged, target, None)
        self.assertEqual(pub_calls[0], 1)


class Ipv6PrefixHeldTests(_HeldCase):
    def test_save_retries_replace_and_cleanup_and_fails_when_held(self):
        plan = ipv6_prefix.plan('2d00:5057:2::/64', 'eth0')
        out = self.root / 'ipv6'
        wrapped, left = self._refuse_once(os.replace, out / 'install.sh', times=1)
        with patch.object(os, 'replace', wrapped):
            install, rollback = ipv6_prefix.save(plan, out)
        self.assertEqual(left[0], 0)
        self.assertTrue(install.is_file() and rollback.is_file())

        real_unlink = Path.unlink
        unlinked = [0]

        def flaky_unlink(path, *args, **kwargs):
            if path.name.endswith('.new') and unlinked[0] == 0:
                unlinked[0] += 1
                raise PermissionError(13, 'held')
            return real_unlink(path, *args, **kwargs)

        with (patch.object(os, 'replace', side_effect=PermissionError(13, 'held')),
              patch.object(Path, 'unlink', flaky_unlink)):
            with self.assertRaises(UnblockError) as err:
                ipv6_prefix.save(plan, out)
            self.assertEqual(err.exception.code, 'save_failed')
        self.assertEqual(unlinked[0], 1)
        self.assertEqual(list(out.glob('*.new')), [])


class TrustedAndPanelHeldTests(_HeldCase):


    def test_private_still_rejects_mid_read_replacement_immediately(self):
        path = self.root / 'snapshot.json'
        path.write_bytes(b'{"a": 1}')
        path.chmod(0o600)
        os.utime(path, ns=(10**18, 10**18))
        real_read = tn._read

        def swap(target):
            raw = real_read(target)
            target.write_bytes(b'{"a": 22}')
            return raw

        with patch.object(tn, '_read', swap), self.assertRaises(VpnError) as err:
            trust_panel._private(path)
        self.assertEqual(err.exception.code, 'changed_file')


class TrustPanelLockAndPolicyHeldTests(trust_tests.ScheduleTrustTests):
    def test_allowed_does_not_hold_guard_lock_while_waiting_for_held_policy(self):
        self.limit()
        limit = self.schedule.plans[self.plan]['network_limit']
        owner = limit.panel
        real_open = os.open
        seen = threading.Event()
        calls = [0]

        def refuse(path, *args, **kwargs):
            if str(path).endswith('trusted-networks.json'):
                calls[0] += 1
                seen.set()
                raise PermissionError(13, 'held')
            return real_open(path, *args, **kwargs)

        with (patch.object(held, 'TRIES', 6), patch.object(held, 'PAUSE', 0.05),
              patch.object(os, 'open', refuse)):
            out = []
            thread = threading.Thread(target=lambda: out.append(limit.allowed()))
            thread.start()
            self.assertTrue(seen.wait(timeout=1))
            t0 = time.monotonic()
            owner.interrupt_port()
            waited = time.monotonic() - t0
            thread.join(timeout=5)
        self.assertEqual(out, [False])
        self.assertLess(waited, 0.05)


class CorporatePacHeldTests(_HeldCase):
    def test_read_local_bytes_retries_once_and_fails_when_held(self):
        path = self.root / 'proxy.pac'
        body = b'function FindProxyForURL(url, host) { return "DIRECT"; }\n'
        path.write_bytes(body)
        path.chmod(0o600)

        wrapped, left = self._refuse_once(os.open, path, times=1)
        with patch.object(os, 'open', wrapped):
            self.assertEqual(pac._read_local_bytes(path, 'pac'), body)
        self.assertEqual(left[0], 0)

        with patch.object(os, 'open', side_effect=PermissionError(13, 'held')):
            with self.assertRaises(pac.CorporatePACError) as err:
                pac._read_local_bytes(path, 'pac')
            self.assertEqual(err.exception.code, 'pac_unavailable')


if __name__ == '__main__':
    unittest.main()
