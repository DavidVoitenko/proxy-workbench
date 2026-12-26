"""Held files and passing read errors in the gateway."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import held
from proxy_workbench.gateway import (
    dashboard_widgets as dw,
    exit_pauses,
    group_plan,
    group_ports,
    listener_usage,
    password as gateway_password,
)
from proxy_workbench.gateway.rotation import (
    automatic,
    pool_alerts as alerts,
    settings as rotation_settings,
)
from proxy_workbench.proxies.checks.engine import atomic
from proxy_workbench.vpn.exits import VpnError


def _canon(path):
    return os.path.normcase(os.path.realpath(path))


def _flaky(real, target, refusals):
    """Raise PermissionError for ``target`` the first ``refusals`` times."""
    left = [refusals]
    wanted = _canon(target)

    def wrapped(first, *args, **kwargs):
        if left[0] and _canon(first) == wanted:
            left[0] -= 1
            raise PermissionError(13, 'held')
        return real(first, *args, **kwargs)

    wrapped.left = left
    return wrapped


def _flaky_replace(real, dst, refusals):
    """Raise PermissionError when replacing ``dst`` the first ``refusals`` times."""
    left = [refusals]
    wanted = _canon(dst)

    def wrapped(src, target, *args, **kwargs):
        if left[0] and _canon(target) == wanted:
            left[0] -= 1
            raise PermissionError(13, 'held')
        return real(src, target, *args, **kwargs)

    wrapped.left = left
    return wrapped


def _alert_state():
    return dict(
        version=alerts.STATE_VERSION,
        state=alerts.HEALTHY,
        available=3,
        minimum=2,
        since=100,
        notified_at=None,
        pending=[],
        dropped=0,
    )


class HeldCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        if os.name == 'posix':
            os.chmod(self.home, 0o700)
        self.enterContext(mock.patch.object(held, 'TRIES', 3))
        self.enterContext(mock.patch.object(held, 'PAUSE', 0))


class PasswordHeldTests(HeldCase):
    def test_save_retries_tmp_unlink_and_cleans_up_on_error(self):
        path = self.home / gateway_password.FILENAME
        temp = path.with_name(path.name + '.tmp')
        temp.write_text('stale', encoding='utf-8')
        secret = 'A' * 32

        # Held .tmp unlink before writing succeeds on retry.
        unlink = _flaky(Path.unlink, temp, 2)
        with mock.patch.object(Path, 'unlink', unlink):
            gateway_password._save(path, secret)
        self.assertEqual(unlink.left[0], 0)
        self.assertEqual(json.loads(path.read_text('utf-8')), {'password': secret})
        self.assertFalse(temp.exists())

        # Held .tmp unlink during cleanup after fsync failure retries and removes plaintext temp.
        cleanup = _flaky(Path.unlink, temp, 1)
        with mock.patch.object(gateway_password.os, 'fsync', side_effect=OSError('disk')), \
                mock.patch.object(Path, 'unlink', cleanup):
            with self.assertRaises(OSError):
                gateway_password._save(path, 'B' * 32)
        self.assertEqual(cleanup.left[0], 0)
        self.assertFalse(temp.exists())

        # Persistent PermissionError on os.replace still raises and cleans up temp.
        replace = _flaky_replace(os.replace, path, 99)
        with mock.patch.object(gateway_password.os, 'replace', replace):
            with self.assertRaises(PermissionError):
                gateway_password._save(path, 'C' * 32)
        self.assertEqual(replace.left[0], 96)
        self.assertFalse(temp.exists())


class ExitPausesHeldTests(HeldCase):
    def test_publish_and_refresh_retry_and_propagate_persistent_error(self):
        cache = exit_pauses.Cache(self.home)
        active = self.home / '.exit-pauses' / 'active'
        backup = self.home / '.exit-pauses' / 'backup'

        replace = _flaky_replace(os.replace, active, 2)
        with mock.patch.object(exit_pauses.os, 'replace', replace):
            cache.pause_many(['192.0.2.10'], lambda: 100.0)
        self.assertEqual(replace.left[0], 0)
        self.assertIn('192.0.2.10', cache.blocked)

        # Transient refusal on os.open during refresh retries and reads the saved pause.
        reader = exit_pauses.Cache(self.home)
        opened = _flaky(os.open, active, 2)
        with mock.patch.object(exit_pauses.os, 'open', opened):
            reader.refresh(lambda: 105.0)
        self.assertEqual(opened.left[0], 0)
        self.assertIn('192.0.2.10', reader.blocked)

        # Persistent PermissionError on os.replace still raises and removes staging files.
        persisted = _flaky_replace(os.replace, backup, 99)
        with mock.patch.object(exit_pauses.os, 'replace', persisted):
            with self.assertRaises(PermissionError):
                cache.pause_many(['192.0.2.11'], lambda: 110.0)
        self.assertEqual(persisted.left[0], 96)
        self.assertEqual(list((self.home / '.exit-pauses').glob('.stage-*')), [])

    def test_publish_aborts_if_target_changes_between_retries(self):
        folder, scope = exit_pauses._folder(self.home, True)
        target = folder / 'active'
        target.write_bytes(b'original')
        if os.name == 'posix':
            os.chmod(target, 0o600)
        os.utime(target, (1_700_000_000, 1_700_000_000))
        stamp = exit_pauses._stamp(target)
        state = exit_pauses._State(1, b'0' * 16, {})

        real_replace = os.replace
        mutated = [False]

        def mutate_then_fail(src, dst, *args, **kwargs):
            if not mutated[0] and _canon(dst) == _canon(target):
                mutated[0] = True
                target.write_bytes(b'concurrent-edit')
                os.utime(target, (1_700_000_120, 1_700_000_120))
                raise PermissionError(13, 'held')
            return real_replace(src, dst, *args, **kwargs)

        with mock.patch.object(exit_pauses.os, 'replace', mutate_then_fail):
            with self.assertRaises(ValueError):
                exit_pauses._publish(target, scope, stamp, state)
        self.assertTrue(mutated[0])
        self.assertEqual(target.read_bytes(), b'concurrent-edit')
        self.assertEqual(list(folder.glob('.stage-*')), [])


class LedgerHeldTests(HeldCase):
    def test_load_retries_and_save_fails_closed_immediately(self):
        budget = automatic.Budget(requests=10)
        clock = lambda: 1_700_000_000.0  # noqa: E731
        day = int(clock()) // 86400

        path1 = self.home / 'ledger-1.json'
        path1.write_text(json.dumps(dict(day=day, bytes=0, requests=2)), encoding='utf-8')
        opened = _flaky(os.open, path1, 2)
        with mock.patch.object(automatic.os, 'open', opened):
            ledger = automatic.Ledger(budget, path1, clock=clock)
        self.assertEqual(opened.left[0], 0)
        self.assertEqual(ledger.snapshot()['used_requests'], 2)

        # _save must not retry os.replace (never sleeps on the event loop).
        replace = _flaky_replace(os.replace, path1, 2)
        with mock.patch.object(automatic.os, 'replace', replace):
            self.assertFalse(ledger.take())
        self.assertEqual(replace.left[0], 1)
        self.assertEqual(list(self.home.glob(f'.{path1.name}.*')), [])

        # Persistent PermissionError on load marks ledger damaged (fails closed)
        # and is bounded by held.BRIEF even when held.TRIES is larger.
        path2 = self.home / 'ledger-2.json'
        path2.write_text(json.dumps(dict(day=day, bytes=0, requests=1)), encoding='utf-8')
        persisted_open = _flaky(os.open, path2, 99)
        with mock.patch.object(held, 'TRIES', 40), mock.patch.object(automatic.os, 'open', persisted_open):
            damaged = automatic.Ledger(budget, path2, clock=clock)
        self.assertEqual(99 - persisted_open.left[0], held.BRIEF)
        self.assertTrue(damaged._use.damaged)
        self.assertFalse(damaged.take())

    def test_load_rejects_oversized_and_symlinked_ledger(self):
        budget = automatic.Budget(requests=10)
        clock = lambda: 1_700_000_000.0  # noqa: E731
        day = int(clock()) // 86400

        big = self.home / 'ledger-big.json'
        big.write_text(json.dumps(dict(day=day, bytes=0, requests=1)) + ' ' * automatic.MAX_LEDGER_BYTES,
                       encoding='utf-8')
        damaged_big = automatic.Ledger(budget, big, clock=clock)
        self.assertTrue(damaged_big._use.damaged)
        self.assertFalse(damaged_big.take())

        target = self.home / 'ledger-real.json'
        target.write_text(json.dumps(dict(day=day, bytes=0, requests=1)), encoding='utf-8')
        linked = self.home / 'ledger-link.json'
        try:
            linked.symlink_to(target)
        except OSError as exc:
            if os.name == 'nt' and getattr(exc, 'winerror', None) == 1314:
                return
            raise
        damaged_link = automatic.Ledger(budget, linked, clock=clock)
        self.assertTrue(damaged_link._use.damaged)
        self.assertFalse(damaged_link.take())

    def test_take_on_event_loop_does_not_stall_loop_on_refused_replace(self):
        budget = automatic.Budget(requests=100)
        path = self.home / 'ledger-loop.json'
        ledger = automatic.Ledger(budget, path)
        self.assertTrue(ledger.take())

        real_replace = os.replace

        def refuse(src, dst, *args, **kwargs):
            if _canon(dst) == _canon(path):
                raise PermissionError(13, 'held')
            return real_replace(src, dst, *args, **kwargs)

        async def run():
            gaps = []
            stop = asyncio.Event()

            async def heartbeat():
                last = time.monotonic()
                while not stop.is_set():
                    await asyncio.sleep(0.02)
                    now = time.monotonic()
                    gaps.append(now - last)
                    last = now

            async def caller():
                await asyncio.sleep(0)
                return ledger.take()

            beat = asyncio.create_task(heartbeat())
            try:
                results = await asyncio.gather(*(caller() for _ in range(4)))
                await asyncio.sleep(0.05)
            finally:
                stop.set()
                await beat
            return results, max(gaps)

        with mock.patch.object(held, 'TRIES', 40), mock.patch.object(held, 'PAUSE', 0.05), \
                mock.patch.object(automatic.os, 'replace', refuse):
            results, longest_gap = asyncio.run(run())
        self.assertEqual(results, [False, False, False, False])
        self.assertLess(longest_gap, 0.25)


class GroupPlanHeldTests(HeldCase):
    def test_restore_retries_replace_and_unlink_and_cleans_up_on_persistent_error(self):
        path = self.home / group_ports.CONFIG
        original = b'{"groups":[]}'
        path.write_bytes(original)
        stamp = group_ports._config_stamp(path)

        replace = _flaky_replace(os.replace, path, 2)
        with mock.patch.object(group_plan.os, 'replace', replace):
            self.assertTrue(group_plan._restore(self.home, original, stamp))
        self.assertEqual(replace.left[0], 0)
        self.assertEqual(path.read_bytes(), original)
        stamp = group_ports._config_stamp(path)

        persisted = _flaky_replace(os.replace, path, 99)
        with mock.patch.object(group_plan.os, 'replace', persisted):
            with self.assertRaises(PermissionError):
                group_plan._restore(self.home, original, stamp)
        self.assertEqual(persisted.left[0], 96)
        self.assertEqual(list(self.home.glob(f'{group_ports.CONFIG}.*.tmp')), [])

        unlink = _flaky(Path.unlink, path, 2)
        with mock.patch.object(Path, 'unlink', unlink):
            self.assertTrue(group_plan._restore(self.home, None, stamp))
        self.assertEqual(unlink.left[0], 0)
        self.assertFalse(path.exists())

    def test_restore_replace_aborts_if_target_changes_between_retries(self):
        path = self.home / group_ports.CONFIG
        original = b'{"groups":[]}'
        path.write_bytes(original)
        os.utime(path, (1_700_000_000, 1_700_000_000))
        stamp = group_ports._config_stamp(path)

        real_replace = os.replace
        mutated = [False]

        def mutate_then_fail(src, dst, *args, **kwargs):
            if not mutated[0] and _canon(dst) == _canon(path):
                mutated[0] = True
                path.write_bytes(b'{"groups":[{"id":"other"}]}')
                os.utime(path, (1_700_000_120, 1_700_000_120))
                raise PermissionError(13, 'held')
            return real_replace(src, dst, *args, **kwargs)

        with mock.patch.object(group_plan.os, 'replace', mutate_then_fail):
            with self.assertRaises(group_plan.PlanError) as caught:
                group_plan._restore(self.home, original, stamp)
        self.assertEqual(caught.exception.code, 'config_changed')
        self.assertTrue(mutated[0])
        self.assertEqual(path.read_bytes(), b'{"groups":[{"id":"other"}]}')
        self.assertEqual(list(self.home.glob(f'{group_ports.CONFIG}.*.tmp')), [])

    def test_restore_unlink_aborts_if_target_changes_between_retries(self):
        path = self.home / group_ports.CONFIG
        path.write_bytes(b'{"groups":[]}')
        os.utime(path, (1_700_000_000, 1_700_000_000))
        stamp = group_ports._config_stamp(path)

        real_unlink = Path.unlink
        mutated = [False]

        def mutate_then_fail(target, *args, **kwargs):
            if not mutated[0] and _canon(target) == _canon(path):
                mutated[0] = True
                path.write_bytes(b'{"groups":[{"id":"other"}]}')
                os.utime(path, (1_700_000_120, 1_700_000_120))
                raise PermissionError(13, 'held')
            return real_unlink(target, *args, **kwargs)

        with mock.patch.object(Path, 'unlink', mutate_then_fail):
            with self.assertRaises(group_plan.PlanError) as caught:
                group_plan._restore(self.home, None, stamp)
        self.assertEqual(caught.exception.code, 'config_changed')
        self.assertTrue(mutated[0])
        self.assertEqual(path.read_bytes(), b'{"groups":[{"id":"other"}]}')


class DashboardWidgetsHeldTests(HeldCase):
    def test_write_outputs_retries_replace_and_propagates_persistent_error(self):
        out = self.home / 'widgets'
        out.mkdir()
        name = dw.OUTPUT_FILES['json']
        first = dw.write_outputs(out, {name: '{"v":1}\n'})
        work = out / '.dashboard-widgets-writing'
        old_target = work / dw.MANIFEST_FILE

        replace = _flaky_replace(os.replace, old_target, 2)
        with mock.patch.object(dw.os, 'replace', replace):
            second = dw.write_outputs(out, {name: '{"v":2}\n'}, expected_revision=first['revision'])
        self.assertEqual(replace.left[0], 0)
        self.assertEqual((out / name).read_text('utf-8'), '{"v":2}\n')
        self.assertFalse(work.exists())

        persisted = _flaky_replace(os.replace, old_target, 99)
        with mock.patch.object(dw.os, 'replace', persisted):
            with self.assertRaises(PermissionError):
                dw.write_outputs(out, {name: '{"v":3}\n'}, expected_revision=second['revision'])
        self.assertEqual(persisted.left[0], 96)
        self.assertFalse(work.exists())
        self.assertEqual((out / name).read_text('utf-8'), '{"v":2}\n')

    def test_rollback_unlink_aborts_if_target_replaced_between_retries(self):
        out = self.home / 'widgets-race'
        out.mkdir()
        name = dw.OUTPUT_FILES['json']
        target = out / name
        foreign = self.home / 'foreign.json'
        foreign.write_text('{"foreign":true}\n', encoding='utf-8')

        real_link = os.link
        real_unlink = Path.unlink
        links = [0]
        swapped = [False]

        def fail_manifest_link(src, dst, *args, **kwargs):
            if _canon(dst) == _canon(out / dw.MANIFEST_FILE):
                raise OSError('disk full')
            links[0] += 1
            return real_link(src, dst, *args, **kwargs)

        def swap_then_fail(path, *args, **kwargs):
            if not swapped[0] and _canon(path) == _canon(target):
                swapped[0] = True
                os.replace(foreign, target)
                raise PermissionError(13, 'held')
            return real_unlink(path, *args, **kwargs)

        with mock.patch.object(dw.os, 'link', fail_manifest_link), \
                mock.patch.object(Path, 'unlink', swap_then_fail):
            with self.assertRaises(dw.RevisionError) as caught:
                dw.write_outputs(out, {name: '{"v":1}\n'})
        self.assertEqual(caught.exception.code, 'recovery_required')
        self.assertTrue(swapped[0])
        self.assertEqual(target.read_text('utf-8'), '{"foreign":true}\n')


class PoolAlertsHeldTests(HeldCase):
    def test_save_and_load_state_retry_and_propagate_persistent_error(self):
        path = self.home / alerts.STATE_FILE
        state = _alert_state()

        replace = _flaky_replace(os.replace, path, 2)
        with mock.patch.object(alerts.os, 'replace', replace):
            alerts.save_state(path, state)
        self.assertEqual(replace.left[0], 0)

        read = _flaky(Path.read_bytes, path, 2)
        with mock.patch.object(Path, 'read_bytes', read):
            self.assertEqual(alerts.load_state(path), state)
        self.assertEqual(read.left[0], 0)

        persisted = _flaky_replace(os.replace, path, 99)
        with mock.patch.object(alerts.os, 'replace', persisted):
            with self.assertRaises(PermissionError):
                alerts.save_state(path, state)
        self.assertEqual(persisted.left[0], 96)


class _FakeConn:
    def __init__(self, row_map):
        self._row_map = row_map

    def execute(self, sql, _params=()):
        key = 'policy' if 'device_policies' in sql else 'session'
        return SimpleNamespace(fetchone=lambda: self._row_map[key])


class _FakeUsageStore:
    def __init__(self, now, device, session, meter):
        self._now = now
        start = int(now())
        self._rows = dict(
            policy=dict(state='active', limit_source='measured', expires_at=start + 60),
            session=dict(device_id=device, source_kind='local_gateway', meter_id=meter, state='open', started_at=start),
        )

    @contextmanager
    def _transaction(self, write=False):
        yield _FakeConn(self._rows)

    def _tick(self, _conn, write=False):
        return self._now(), False


class GrantGuardTransientTests(unittest.TestCase):
    def _guard(self, now, *, timeout=listener_usage.REVOKE_CHECK_TIMEOUT):
        pinned = ('grt_test', ('id1', 1, 'session', '0' * 64))
        return listener_usage.GrantGuard(
            '.', pinned, session='ses_1', meter='gw-1', expires_at=now[0] + 60.0,
            destination_document=None, timeout=timeout, clock=lambda: now[0], hours=(0, None),
        )

    def test_unverified_guard_revokes_immediately_on_store_unavailable(self):
        now = [1000.0]
        guard = self._guard(now)
        snapshot = mock.Mock(side_effect=VpnError('store_unavailable'))
        with mock.patch.object(listener_usage, '_grant_snapshot', snapshot):
            self.assertFalse(guard.verify_sync())
        self.assertTrue(guard.revoked)
        self.assertEqual(snapshot.call_count, 1)


    def test_verified_guard_revokes_immediately_on_denied_or_expiry(self):
        now = [1000.0]
        guard = self._guard(now)
        store = _FakeUsageStore(lambda: now[0], 'grt_test', 'ses_1', 'gw-1')
        ok_snapshot = (now[0] + 60.0, None, (0, None))
        with mock.patch.object(listener_usage, '_grant_snapshot', return_value=ok_snapshot), \
                mock.patch.object(listener_usage.device_usage, 'DeviceUsageStore', return_value=store):
            self.assertTrue(guard.verify_sync())

        with mock.patch.object(listener_usage, '_grant_snapshot', side_effect=VpnError('denied')):
            self.assertFalse(guard.verify_sync())
        self.assertTrue(guard.revoked)

        # Expiry still revokes immediately even if the error is store_unavailable.
        guard2 = self._guard(now)
        with mock.patch.object(listener_usage, '_grant_snapshot', return_value=ok_snapshot), \
                mock.patch.object(listener_usage.device_usage, 'DeviceUsageStore', return_value=store):
            self.assertTrue(guard2.verify_sync())
        now[0] += 61.0
        snapshot = mock.Mock(side_effect=VpnError('store_unavailable'))
        with mock.patch.object(listener_usage, '_grant_snapshot', snapshot):
            self.assertFalse(guard2.verify_sync())
        self.assertTrue(guard2.revoked)
        self.assertEqual(snapshot.call_count, 1)


if __name__ == '__main__':
    unittest.main()
