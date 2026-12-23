"""Tests for isolated per-device traffic usage, budgets, renewals, and metering."""
import argparse
import contextlib
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import pickle
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import meter as device_meter, usage as device_usage, grants as vpn_grants
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.vpn import personal as vpn_personal
from proxy_workbench.vpn.exits import VpnError
from tests.proxies.own import test_personal_gateway_limits as gw_fixture
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_limits import PASSED
from tests.project.test_vm_console import NONCE, capture, console as verify_console
from tests.project.test_vm_per_exit import PER_EXIT_RECORDS


def _ts(year, month, day, hour=0, minute=0, second=0):
    return int(datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc).timestamp())


T_JAN_MID = _ts(2026, 1, 15, 12, 0, 0)
T_JAN_END = _ts(2026, 1, 31, 23, 59, 0)
T_FEB_START = _ts(2026, 2, 1, 0, 0, 0)


class Clock:
    def __init__(self, value=T_JAN_MID):
        self.value = float(value)
        self.lock = threading.Lock()

    def __call__(self):
        with self.lock:
            return self.value

    def advance(self, seconds):
        with self.lock:
            self.value += seconds

    def set(self, value):
        with self.lock:
            self.value = float(value)


def _vpn_code(test, call, *args, **kwargs):
    with test.assertRaises(VpnError) as caught:
        call(*args, **kwargs)
    return caught.exception.code


class DeviceUsageUnitTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected subprocess')))
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clock = Clock(T_JAN_MID)
        self.store = device_usage.DeviceUsageStore(self.data, clock=self.clock)

    def reopen(self, *, read_only=False):
        return device_usage.DeviceUsageStore(self.data, clock=self.clock, read_only=read_only)

    def cli(self, *args):
        output = io.StringIO()
        with patch('time.time', self.clock), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                status = device_usage.main(['--data', str(self.data), *args])
            except SystemExit as exc:
                status = exc.code
        return status, output.getvalue()

    def test_storage_isolation_permissions_and_serialization_safety(self):
        root = self.data / 'vpn-device-usage'
        db = root / 'device_usage.sqlite3'
        self.assertTrue(root.is_dir() and not root.is_symlink())
        self.assertTrue(db.is_file() and not db.is_symlink())
        if os.name == 'posix':
            self.assertEqual(os.stat(root).st_mode & 0o777, 0o700)
            self.assertEqual(os.stat(db).st_mode & 0o777, 0o600)
        elif os.name == 'nt':
            from tests.vpn.sharing.test_privatewin322 import assert_windows_private
            assert_windows_private(self, db)
        self.assertEqual(repr(self.store), 'DeviceUsageStore(<private>)')
        with self.assertRaises(TypeError):
            pickle.dumps(self.store)

        # Check both link types in a directory with a real private ACL.
        other = Path(self.enterContext(tempfile.TemporaryDirectory()))
        linked = device_usage.DeviceUsageStore(other)._path
        real_file = linked.with_name('real.sqlite3')
        linked.rename(real_file)
        linked.hardlink_to(real_file)
        self.assertEqual(_vpn_code(self, device_usage.DeviceUsageStore, other), 'unsafe_path')
        linked.unlink()
        try:
            linked.symlink_to(real_file)
        except OSError as exc:
            if os.name != 'nt' or exc.winerror != 1314:  # no symlink privilege
                raise
        else:
            self.assertEqual(_vpn_code(self, device_usage.DeviceUsageStore, other), 'unsafe_path')

    def test_refuses_ip_share_and_malformed_device_identifiers(self):
        for bad in (
            '127.0.0.1',
            '192.0.2.1',
            '192.0.2.0/24',
            '2001:db8::1',
            'pwg_' + 'A' * 43,
            'http://example.invalid',
            'My Tablet',
            '',
            None,
            123,
        ):
            self.assertEqual(_vpn_code(self, device_meter.validate_device_id, bad), 'invalid_device_id')
            self.assertEqual(
                _vpn_code(self, self.store.set_policy, bad, limit_bytes=1000, confirm=True),
                'invalid_device_id',
            )
        self.assertEqual(_vpn_code(self, device_meter.reject_unbound_attribution, by_ip=True), 'unbound_attribution_refused')
        self.assertEqual(_vpn_code(self, device_meter.reject_unbound_attribution, by_share=True), 'unbound_attribution_refused')

    def test_duplicate_charging_and_idempotent_samples_blocked(self):
        dev = 'dev_phone01'
        self.store.set_policy(dev, limit_bytes=10_000, period='month', confirm=True)
        meter = device_meter.DeviceSessionMeter(self.store, dev, 'ses_dup_001', clock=self.clock)
        meter.start(device_meter.MeterReading(0, 0, at=T_JAN_MID))
        self.clock.advance(5)
        r1 = meter.sample(device_meter.MeterReading(100, 400, requests=1, at=int(self.clock())), sample_id='s1')
        self.assertFalse(r1['duplicate_sample'])
        self.assertEqual((r1['acc_up'], r1['acc_down']), (100, 400))

        # Replaying the exact sample_id must not double-charge.
        r1_dup = self.store.sample_session(
            'ses_dup_001', bytes_up=200, bytes_down=800, requests=2, at=int(self.clock()), sample_id='s1', meter_id=meter.meter_id
        )
        self.assertTrue(r1_dup['duplicate_sample'])
        self.assertEqual((r1_dup['acc_up'], r1_dup['acc_down']), (100, 400))

        self.clock.advance(5)
        settled = meter.end(device_meter.MeterReading(250, 750, requests=2, at=int(self.clock())))
        self.assertEqual(settled['total_bytes'], 1000)

        # Second end() on adapter or store is rejected.
        self.assertEqual(_vpn_code(self, meter.end), 'session_already_settled')
        self.assertEqual(_vpn_code(self, self.store.end_session, 'ses_dup_001'), 'session_already_settled')
        self.assertEqual(
            _vpn_code(self, self.store.sample_session, 'ses_dup_001', bytes_up=300, bytes_down=800),
            'session_already_settled',
        )
        self.assertEqual(_vpn_code(self, self.store.start_session, dev, 'ses_dup_001'), 'duplicate_session')

        # Mismatched device or meter binding on existing session is rejected.
        self.store.start_session(dev, 'ses_bind_001', meter_id='m1')
        self.assertEqual(
            _vpn_code(self, self.store.sample_session, 'ses_bind_001', bytes_up=10, bytes_down=10, meter_id='m2'),
            'session_binding_mismatch',
        )
        self.assertEqual(
            _vpn_code(self, self.store.start_session, 'dev_other', 'ses_bind_001', meter_id='m1'),
            'session_binding_mismatch',
        )

        report = self.store.summary(device_id=dev, month='2026-01')
        self.assertEqual(report['devices'][0]['measured']['total_bytes'], 1000)

    def test_restart_persistence_unfinished_and_incomplete_sessions(self):
        dev = 'dev_laptop01'
        self.store.set_policy(dev, limit_bytes=5000, period='month', confirm=True)
        meter = device_meter.DeviceSessionMeter(self.store, dev, 'ses_restart_01', meter_id='gw-1', clock=self.clock)
        meter.start(device_meter.MeterReading(0, 0, at=T_JAN_MID))
        self.clock.advance(10)
        meter.sample(device_meter.MeterReading(300, 700, requests=1, at=int(self.clock())), sample_id='tick1')

        # Reopen store simulating a process restart before end().
        restarted = self.reopen(read_only=True)
        rep = restarted.summary(device_id=dev, month='2026-01')['devices'][0]
        self.assertEqual(rep['measured']['state'], 'partial')
        self.assertIn('unfinished_session', rep['measured']['reasons'])
        self.assertEqual(rep['measured']['unfinished_bytes'], 1000)
        self.assertEqual(rep['measured']['total_bytes'], 0)
        # Budget conservatively deducts unfinished bytes.
        self.assertEqual(rep['budget']['remaining_bytes'], 4000)

        # Resume and settle cleanly after restart.
        rw = self.reopen()
        self.clock.advance(10)
        rw.end_session(
            'ses_restart_01',
            bytes_up=450,
            bytes_down=1050,
            requests=2,
            at=int(self.clock()),
            meter_id='gw-1',
        )
        rep2 = rw.summary(device_id=dev, month='2026-01')['devices'][0]
        self.assertEqual(rep2['measured']['state'], 'complete')
        self.assertEqual(rep2['measured']['total_bytes'], 1500)
        self.assertEqual(rep2['measured']['unfinished_bytes'], 0)
        self.assertEqual(rep2['budget']['remaining_bytes'], 3500)

        # Interrupted session after crash cannot be settled later and stays partial.
        rw.start_session(dev, 'ses_crash_02', meter_id='gw-2')
        self.clock.advance(5)
        rw.sample_session('ses_crash_02', bytes_up=200, bytes_down=300, requests=1, meter_id='gw-2')
        self.clock.advance(5)
        rw.mark_interrupted('ses_crash_02')
        self.assertEqual(_vpn_code(self, rw.end_session, 'ses_crash_02'), 'session_not_open')
        rep3 = rw.summary(device_id=dev, month='2026-01')['devices'][0]
        self.assertEqual(rep3['measured']['state'], 'partial')
        self.assertIn('incomplete_session', rep3['measured']['reasons'])
        self.assertEqual(rep3['measured']['unfinished_bytes'], 500)
        self.assertEqual(rep3['budget']['remaining_bytes'], 3000)

    def test_counter_reset_mid_session_preserves_accumulated_traffic(self):
        dev = 'dev_reset01'
        self.store.set_policy(dev, limit_bytes=10_000, period='month', confirm=True)
        meter = device_meter.DeviceSessionMeter(self.store, dev, 'ses_reset_01', clock=self.clock)
        meter.start(device_meter.MeterReading(0, 0, at=T_JAN_MID))

        self.clock.advance(5)
        meter.sample(device_meter.MeterReading(500, 1000, requests=2, at=int(self.clock())))

        # Meter restarted from zero and already delivered 150/250 before next sample (implicit drop detected).
        self.clock.advance(5)
        s2 = meter.sample(device_meter.MeterReading(150, 250, requests=1, at=int(self.clock())))
        self.assertTrue(s2['counter_reset'])
        self.assertEqual((s2['acc_up'], s2['acc_down']), (650, 1250))

        # Explicit counter_reset=True even if new value happens to be >= previous.
        self.clock.advance(5)
        s3 = meter.sample(device_meter.MeterReading(400, 600, requests=2, counter_reset=True, at=int(self.clock())))
        self.assertTrue(s3['counter_reset'])
        self.assertEqual((s3['acc_up'], s3['acc_down']), (1050, 1850))

        self.clock.advance(5)
        settled = meter.end(device_meter.MeterReading(450, 700, requests=3, at=int(self.clock())))
        self.assertEqual((settled['bytes_up'], settled['bytes_down']), (1100, 1950))
        self.assertEqual(settled['counter_resets'], 2)

        dev_rep = self.store.summary(device_id=dev, month='2026-01')['devices'][0]
        self.assertEqual(dev_rep['measured']['total_bytes'], 3050)
        self.assertEqual(dev_rep['measured']['counter_resets'], 2)
        self.assertEqual(dev_rep['budget']['remaining_bytes'], 6950)

    def test_billing_month_boundary_and_no_prorating(self):
        dev = 'dev_month01'
        self.store.set_policy(dev, limit_bytes=5000, period='month', confirm=True)

        # 1. Clean session ending exactly at Feb 1 00:00:00Z belongs 100% to Jan.
        self.clock.set(_ts(2026, 1, 31, 23, 50, 0))
        m1 = device_meter.DeviceSessionMeter(self.store, dev, 'ses_jan_clean', clock=self.clock)
        m1.start(device_meter.MeterReading(0, 0, at=_ts(2026, 1, 31, 23, 50, 0)))
        self.clock.set(_ts(2026, 2, 1, 0, 0, 0))
        m1.end(device_meter.MeterReading(400, 600, requests=1, at=_ts(2026, 2, 1, 0, 0, 0)))

        jan = self.store.summary(device_id=dev, month='2026-01')['devices'][0]
        feb = self.store.summary(device_id=dev, month='2026-02')['devices'][0]
        self.assertEqual(jan['measured']['total_bytes'], 1000)
        self.assertEqual(jan['measured']['state'], 'complete')
        self.assertEqual(feb['measured']['total_bytes'], 0)
        self.assertEqual(feb['measured']['state'], 'no_data')

        # 2. Segment crossing midnight (Feb 28 23:55 -> Mar 1 00:05) is NOT prorated; both months report overlap.
        self.clock.set(_ts(2026, 2, 28, 23, 55, 0))
        m2 = device_meter.DeviceSessionMeter(self.store, dev, 'ses_cross_01', clock=self.clock)
        m2.start(device_meter.MeterReading(0, 0, at=_ts(2026, 2, 28, 23, 55, 0)))
        self.clock.set(_ts(2026, 3, 1, 0, 5, 0))
        m2.end(device_meter.MeterReading(200, 300, requests=1, at=_ts(2026, 3, 1, 0, 5, 0)))

        feb2 = self.store.summary(device_id=dev, month='2026-02')['devices'][0]
        mar2 = self.store.summary(device_id=dev, month='2026-03')['devices'][0]
        self.assertEqual(feb2['measured']['total_bytes'], 0)
        self.assertEqual(feb2['measured']['overlap_bytes'], 500)
        self.assertEqual(feb2['measured']['state'], 'partial')
        self.assertIn('period_boundary_overlap', feb2['measured']['reasons'])
        self.assertEqual(mar2['measured']['total_bytes'], 0)
        self.assertEqual(mar2['measured']['overlap_bytes'], 500)
        self.assertEqual(mar2['measured']['state'], 'partial')
        # Conservative deduction reduces Mar remaining budget by overlap_bytes.
        self.assertEqual(mar2['budget']['remaining_bytes'], 4500)
        self.assertTrue(mar2['budget']['conservative_deduction'])

        # Custom range covering the whole boundary interval sees 500B complete.
        span = self.store.summary(
            device_id=dev,
            start=_ts(2026, 2, 28, 23, 45, 0),
            end=_ts(2026, 3, 1, 0, 10, 0),
        )['devices'][0]
        self.assertEqual(span['measured']['total_bytes'], 500)
        self.assertEqual(span['measured']['state'], 'complete')
        self.assertEqual(span['measured']['overlap_bytes'], 0)

        # 3. Multi-sample session spanning Mar 31 -> Apr 1 splits cleanly per segment.
        self.clock.set(_ts(2026, 3, 31, 23, 50, 0))
        m3 = device_meter.DeviceSessionMeter(self.store, dev, 'ses_multi_span', clock=self.clock)
        m3.start(device_meter.MeterReading(0, 0, at=_ts(2026, 3, 31, 23, 50, 0)))
        self.clock.set(_ts(2026, 3, 31, 23, 58, 0))
        m3.sample(device_meter.MeterReading(100, 200, requests=1, at=_ts(2026, 3, 31, 23, 58, 0)))
        self.clock.set(_ts(2026, 4, 1, 0, 2, 0))
        m3.sample(device_meter.MeterReading(200, 350, requests=2, at=_ts(2026, 4, 1, 0, 2, 0)))
        self.clock.set(_ts(2026, 4, 1, 0, 10, 0))
        m3.end(device_meter.MeterReading(300, 550, requests=3, at=_ts(2026, 4, 1, 0, 10, 0)))

        mar3 = self.store.summary(device_id=dev, month='2026-03')['devices'][0]
        apr3 = self.store.summary(device_id=dev, month='2026-04')['devices'][0]
        self.assertEqual(mar3['measured']['total_bytes'], 300)
        self.assertEqual(mar3['measured']['overlap_bytes'], 500 + 250)
        self.assertEqual(apr3['measured']['total_bytes'], 300)
        self.assertEqual(apr3['measured']['overlap_bytes'], 250)

        # Year rollover Dec -> Jan check.
        dec_start, dec_end = device_usage.month_window('2026-12')
        jan_next_start, _ = device_usage.month_window('2027-01')
        self.assertEqual(dec_end, jan_next_start)
        self.assertEqual(dec_start, _ts(2026, 12, 1, 0, 0, 0))
        self.assertEqual(jan_next_start, _ts(2027, 1, 1, 0, 0, 0))

    def test_listing_limit_does_not_restore_spent_bytes_or_allow_session_replay(self):
        dev = 'dev_phone01'
        self.store.set_policy(dev, limit_bytes=200, period='total', confirm=True)
        with patch.object(device_usage, 'MAX_SESSIONS', 1):
            for seq in range(2):
                meter = device_meter.DeviceSessionMeter(self.store, dev, f'ses_count_{seq}', clock=self.clock)
                meter.start()
                self.clock.advance(1)
                meter.end(device_meter.MeterReading(25, 75))
        state = self.reopen().check_access(dev)
        self.assertEqual(state['remaining_bytes'], 0)
        self.assertFalse(state['allowed'])
        self.assertEqual(_vpn_code(self, self.store.start_session, dev, 'ses_count_0'), 'duplicate_session')

    def test_grant_bound_policy_requires_a_live_grant_store_and_monotonic_clock(self):
        missing = 'grt_' + '1' * 24
        self.assertEqual(
            _vpn_code(self, self.store.set_policy, missing, limit_bytes=10, confirm=True),
            'grant_unavailable',
        )
        grants = vpn_grants.GrantStore(self.data, clock=self.clock)
        entries = [dict(id='acc_' + 'a' * 24, revision=1, storage='session')]
        grant = grants.issue(entries, available=entries, ttl=3600, confirm=True).grant['id']
        self.store.set_policy(grant, limit_bytes=10, confirm=True)
        self.assertTrue(self.store.check_access(grant)['allowed'])
        status = grants.status()
        with patch.object(vpn_grants.GrantStore, 'status', return_value=dict(status, clock_rollback=True)):
            check = self.store.check_access(grant)
            self.assertFalse(check['allowed'])
            self.assertFalse(check['renewal_eligible'])
            self.assertIn('grant_unavailable', check['reasons'])

    def test_period_budget_renewal_grant_coordination_and_clock_rollback(self):
        grants = vpn_grants.GrantStore(self.data, clock=self.clock)
        cand = [dict(id='acc_' + 'a' * 24, revision=1, storage='session')]
        issued = grants.issue(cand, available=cand, ttl=10 * device_usage.DAY, confirm=True)
        grant_id = issued.grant['id']
        token = issued.take()

        self.store.set_policy(grant_id, limit_bytes=2000, period='month', ttl=5 * device_usage.DAY, confirm=True)
        self.assertTrue(self.store.check_access(grant_id)['allowed'])

        # Spend 1500B, then renew device: renewal extends term without erasing current-period usage.
        m1 = device_meter.DeviceSessionMeter(self.store, grant_id, 'ses_grt_01', clock=self.clock)
        m1.start()
        self.clock.advance(5)
        m1.end(device_meter.MeterReading(500, 1000, requests=1))

        self.clock.advance(device_usage.DAY)
        grants.renew(grant_id, available=cand, ttl=30 * device_usage.DAY)
        renewed = self.store.renew_device(grant_id, ttl=30 * device_usage.DAY, confirm=True)
        self.assertEqual(renewed['renewals'], 1)
        check_after = self.store.check_access(grant_id)
        self.assertTrue(check_after['allowed'])
        self.assertEqual(check_after['used_bytes'], 1500)
        self.assertEqual(check_after['remaining_bytes'], 500)

        # Exhaust remaining 500B -> budget_exhausted blocks new sessions.
        m2 = device_meter.DeviceSessionMeter(self.store, grant_id, 'ses_grt_02', clock=self.clock)
        m2.start()
        self.clock.advance(5)
        m2.end(device_meter.MeterReading(200, 300, requests=1))
        exhausted = self.store.check_access(grant_id)
        self.assertFalse(exhausted['allowed'])
        self.assertIn('budget_exhausted', exhausted['reasons'])
        self.assertEqual(
            _vpn_code(self, device_meter.DeviceSessionMeter(self.store, grant_id, 'ses_grt_03', clock=self.clock).start),
            'budget_exhausted',
        )

        # Next month resets monthly budget, but grant revocation immediately blocks access and renewal.
        self.clock.set(_ts(2026, 2, 2, 12, 0, 0))
        self.assertTrue(self.store.check_access(grant_id)['allowed'])
        grants.revoke(grant_id)
        revoked_check = self.store.check_access(grant_id)
        self.assertFalse(revoked_check['allowed'])
        self.assertIn('grant_revoked', revoked_check['reasons'])
        self.assertEqual(_vpn_code(self, self.store.renew_device, grant_id, ttl=3600, confirm=True), 'grant_not_active')
        self.assertNotIn(token, json.dumps(self.store.summary()))

        # Clock rollback > 5s fails closed.
        dev2 = 'dev_clock01'
        self.store.set_policy(dev2, limit_bytes=1000, period='month', ttl=3600, confirm=True)
        self.clock.advance(-60)
        self.assertEqual(_vpn_code(self, self.store.renew_device, dev2, ttl=3600, confirm=True), 'clock_rollback')
        rb_check = self.store.check_access(dev2)
        self.assertFalse(rb_check['allowed'])
        self.assertIn('clock_rollback', rb_check['reasons'])

        reset_info = self.store.reset_clock(confirm=True)
        self.assertGreaterEqual(reset_info['suspended_devices'], 1)
        self.assertEqual(_vpn_code(self, self.store.renew_device, dev2, ttl=3600, confirm=True), 'device_suspended')

    def test_real_vm_lab_measurements_are_strictly_separated_from_measured_and_provider_billing(self):
        dev = 'dev_lab01'
        self.store.set_policy(dev, limit_bytes=100_000, period='month', confirm=True)

        # Produce a genuine verified report from packaging/vm_lab/verify_console.py.
        raw_console = capture(PER_EXIT_RECORDS)
        vm_report = verify_console.verify_console(raw_console, NONCE)
        self.assertEqual(vm_report['code'], 'stable')

        vm_file = self.data / 'vm-stable.json'
        vm_file.write_text(json.dumps(vm_report), encoding='utf-8')
        status, out = self.cli(
            '--json',
            'import-vm-lab',
            '--device', dev,
            '--session', 'ses_vmlab_01',
            '--file', str(vm_file),
            '--started-at', str(T_JAN_MID - 20),
            '--ended-at', str(T_JAN_MID - 10),
            '--confirm',
        )
        self.assertEqual(status, 0, out)
        imported = json.loads(out)
        self.assertFalse(imported['is_provider_bill'])
        self.assertFalse(imported['is_host_vpn'])
        self.assertEqual(imported['source_kind'], 'guest_lab_telemetry')
        self.assertEqual(imported['guest_tun_rx_bytes'], vm_report['guest_tun_rx_bytes'])
        self.assertEqual(imported['guest_tun_tx_bytes'], vm_report['guest_tun_tx_bytes'])

        # Duplicate import of the same VM lab session must fail.
        dup_status, dup_out = self.cli(
            '--json',
            'import-vm-lab',
            '--device', dev,
            '--session', 'ses_vmlab_01',
            '--file', str(vm_file),
            '--started-at', str(T_JAN_MID - 20),
            '--ended-at', str(T_JAN_MID - 10),
            '--confirm',
        )
        self.assertEqual(dup_status, 1)
        self.assertEqual(json.loads(dup_out)['code'], 'duplicate_session')

        # Unverified VM lab report must be rejected.
        bad_report = dict(vm_report, experiment_complete=False, code='incomplete')
        self.assertEqual(
            _vpn_code(
                self,
                self.store.record_vm_lab,
                dev,
                bad_report,
                session_id='ses_vmlab_bad',
                started_at=T_JAN_MID - 5,
                confirm=True,
            ),
            'unverified_vm_lab_report',
        )

        # Also test transfer_check_verified report extraction.
        transfer_report = {
            'code': 'transfer_check_verified',
            'experiment_complete': True,
            'transfer_check_verified': True,
            'guest_tun_rx_bytes': 800_000,
            'guest_tun_tx_bytes': 12_000,
            'totals': {
                'payload_rx_bytes': 540_672,
                'verified_payload_rx_bytes': 524_288,
            },
            'windows': {
                'full': {'tun_overhead_rx_bytes': 1200, 'tun_overhead_tx_bytes': 300},
                'recovery': {'tun_overhead_rx_bytes': 1200, 'tun_overhead_tx_bytes': 300},
            },
        }
        self.store.record_vm_lab(
            dev,
            transfer_report,
            session_id='ses_vmlab_xfer',
            started_at=T_JAN_MID - 5,
            ended_at=T_JAN_MID,
            confirm=True,
        )

        # Summary keeps guest_telemetry strictly separate from measured traffic & measured budget.
        summary = self.store.summary(device_id=dev, month='2026-01')
        self.assertFalse(summary['is_provider_bill'])
        self.assertTrue(summary['guest_telemetry_separated'])
        entry = summary['devices'][0]
        self.assertEqual(entry['measured']['state'], 'no_data')
        self.assertEqual(entry['measured']['total_bytes'], 0)
        self.assertEqual(entry['guest_telemetry']['sessions'], 2)
        self.assertEqual(
            entry['guest_telemetry']['tun_total_bytes'],
            vm_report['guest_tun_rx_bytes'] + vm_report['guest_tun_tx_bytes'] + 812_000,
        )
        self.assertEqual(entry['budget']['used_bytes'], 0)
        self.assertEqual(entry['budget']['remaining_bytes'], 100_000)

    def test_cli_commands_and_completion_parser_compatibility(self):
        dev = 'dev_cli01'
        st, out = self.cli(
            '--json', 'set-limit', '--device', dev, '--limit-bytes', '2048', '--period', 'month', '--ttl', '7200', '--confirm'
        )
        self.assertEqual(st, 0, out)
        self.assertTrue(json.loads(out)['ok'])

        st, out = self.cli('--json', 'check', '--device', dev)
        self.assertEqual(st, 0)
        self.assertTrue(json.loads(out)['allowed'])

        st, out = self.cli('--json', 'renew', '--device', dev, '--ttl', '14400', '--limit-bytes', '4096', '--confirm')
        self.assertEqual(st, 0)
        self.assertEqual(json.loads(out)['policy']['renewals'], 1)
        self.assertEqual(json.loads(out)['policy']['limit_bytes'], 4096)

        st, out = self.cli('summary', '--device', dev, '--month', '2026-01')
        self.assertEqual(st, 0)
        self.assertIn(dev, out)

        st, out = self.cli('--json', 'revoke', '--device', dev, '--confirm')
        self.assertEqual(st, 0)
        self.assertEqual(json.loads(out)['policy']['state'], 'revoked')

        st, out = self.cli('--json', 'check', '--device', dev)
        self.assertEqual(st, 1)
        self.assertFalse(json.loads(out)['allowed'])

        st, out = self.cli('--json', 'sessions', '--device', dev)
        self.assertEqual(st, 0)
        self.assertEqual(json.loads(out)['sessions'], [])

        st, out = self.cli('--json', 'journal')
        self.assertEqual(st, 0)
        self.assertGreaterEqual(len(json.loads(out)['journal']), 3)

        # Invalid arguments return code 2 without echoing private args.
        st, out = self.cli('--unknown-flag', 'secret-token-xyz')
        self.assertEqual((st, out), (2, '{"code":"invalid_arguments","ok":false}\n'))

        # Verify _parser() compatibility with cli/completion.py introspection.
        parser = device_usage._parser()
        sub_action = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        self.assertEqual(
            set(sub_action.choices),
            {'summary', 'set-limit', 'renew', 'revoke', 'check', 'import-vm-lab', 'sessions', 'journal'},
        )


class RealPersonalGatewayStreamTests(unittest.TestCase):
    """End-to-end synthetic stream through PersonalListener + GrantStore + PersonalGatewayMeter."""

    add = gw_fixture.ListenerLimits.add
    check = gw_fixture.ListenerLimits.check
    client = gw_fixture.ListenerLimits.client
    wait = gw_fixture.ListenerLimits.wait

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        self.upstream.settimeout(3)
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.access = self.add('Alpha West', 'user')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(self.access)
            self.desk.worker.join(3)

    def _relay(self, tag, status=200):
        client = self.client(tag)
        with self.upstream.accept()[0] as upstream:
            upstream.settimeout(3)
            request = b''
            while not request.endswith(b'\r\n\r\n'):
                part = upstream.recv(4096)
                self.assertTrue(part)
                request += part
            upstream.sendall(b'HTTP/1.1 %d test\r\nContent-Length: 4\r\nConnection: close\r\n\r\nbody' % status)
        response = b''
        while part := client.recv(4096):
            response += part
        self.assertIn(b' %d ' % status, response)
        self.wait(active=0)
        return len(request), len(response)

    def test_live_personal_gateway_binds_devices_isolates_grants_and_matches_exact_bytes(self):
        # Issue two independent device grants in GrantStore.
        grants = vpn_grants.GrantStore(self.home)
        cand = vpn_personal.PersonalPool(self.desk).candidates()
        selection = [dict(id=cand[0]['id'], revision=cand[0]['revision'], storage=cand[0]['storage'])]
        dev_a = grants.issue(selection, available=cand, ttl=vpn_grants.DAY, confirm=True)
        dev_b = grants.issue(selection, available=cand, ttl=vpn_grants.DAY, confirm=True)
        dev_a_id, tok_a = dev_a.grant['id'], dev_a.take()
        dev_b_id, tok_b = dev_b.grant['id'], dev_b.take()
        grants.set_label(dev_a_id, 'Owner Laptop', confirm=True)

        usage_store = device_usage.DeviceUsageStore(self.home)
        usage_store.set_policy(dev_a_id, limit_bytes=5000, period='month', ttl=vpn_grants.DAY, confirm=True)
        usage_store.set_policy(dev_b_id, limit_bytes=5000, period='month', ttl=vpn_grants.DAY, confirm=True)

        # Session 1: PersonalListener bound explicitly to dev_a_id.
        self.desk.handle('connect', dict(ids=[self.access], confirm=True))
        self.listener = self.desk.listener
        meter_a = device_meter.PersonalGatewayMeter(self.listener, usage_store, dev_a_id, 'ses_live_a1')
        meter_a.start()

        up1, down1 = self._relay('first-path')
        mid = meter_a.sample(sample_id='mid-1')
        self.assertEqual((mid['delta_up'], mid['delta_down']), (up1, down1))

        up2, down2 = self._relay('second-failed', status=403)
        self.desk.handle('disconnect', {})
        settled_a = meter_a.end()

        self.assertEqual(settled_a['bytes_up'], up1 + up2)
        self.assertEqual(settled_a['bytes_down'], down1 + down2)
        self.assertEqual(settled_a['total_bytes'], up1 + down1 + up2 + down2)
        self.assertEqual(settled_a['failed_bytes'], up2 + down2)
        self.assertEqual(settled_a['requests'], 2)
        self.assertEqual(settled_a['errors'], 1)
        self.assertTrue(settled_a['verified'])

        # Session 2: second connection bound explicitly to dev_b_id.
        self.desk.handle('connect', dict(ids=[self.access], confirm=True))
        self.listener = self.desk.listener
        meter_b = device_meter.PersonalGatewayMeter(self.listener, usage_store, dev_b_id, 'ses_live_b1')
        meter_b.start()
        up_b, down_b = self._relay('device-b-path')
        self.desk.handle('disconnect', {})
        settled_b = meter_b.end()
        self.assertEqual(settled_b['total_bytes'], up_b + down_b)

        # Verify strict isolation, no leaks of tokens/labels/URLs/paths/credentials.
        report = usage_store.summary()
        dumped = json.dumps(report)
        for secret in (tok_a, tok_b, 'Owner Laptop', 'private-password', 'service.invalid', 'private.invalid', 'first-path', 'device-b-path'):
            self.assertNotIn(secret, dumped)

        by_id = {row['device_id']: row for row in report['devices']}
        self.assertEqual(by_id[dev_a_id]['measured']['total_bytes'], up1 + down1 + up2 + down2)
        self.assertEqual(by_id[dev_a_id]['budget']['remaining_bytes'], 5000 - (up1 + down1 + up2 + down2))
        self.assertEqual(by_id[dev_b_id]['measured']['total_bytes'], up_b + down_b)
        self.assertEqual(by_id[dev_b_id]['budget']['remaining_bytes'], 5000 - (up_b + down_b))


if __name__ == '__main__':
    unittest.main()
