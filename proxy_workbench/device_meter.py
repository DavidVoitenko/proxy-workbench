"""Explicit device-session metering adapter and verified VM lab extractor.

No sockets, subprocesses, OS privilege calls, or IP/share attribution.
Every measurement is bound to an explicit device alias (``grt_...`` or
``dev_...``) and a stable session identifier (``ses_...``).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
import time
from typing import Protocol

from .vpn_exits import VpnError


SOURCE_KINDS = ('local_gateway', 'device_adapter', 'guest_lab_telemetry')
MAX_BYTES = 2**53 - 1

DEVICE_ID_RE = re.compile(r'^(?:grt_[0-9a-f]{24}|dev_[a-z0-9][a-z0-9_-]{0,31})$', re.ASCII)
SESSION_ID_RE = re.compile(r'^ses_[A-Za-z0-9][A-Za-z0-9._-]{3,63}$', re.ASCII)
SAMPLE_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$', re.ASCII)
METER_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$', re.ASCII)


def validate_device_id(value: object) -> str:
    """Require an explicit device alias (grt_... or dev_...); reject IPs, tokens, URLs."""
    if type(value) is not str or not DEVICE_ID_RE.fullmatch(value):
        raise VpnError('invalid_device_id')
    return value


def reject_unbound_attribution(*, by_ip: bool = False, by_share: bool = False) -> None:
    """Explicitly refuse attributing device traffic by IP address or shared ratio."""
    if by_ip or by_share:
        raise VpnError('unbound_attribution_refused')


def validate_session_id(value: object) -> str:
    if type(value) is not str or not SESSION_ID_RE.fullmatch(value):
        raise VpnError('invalid_session_id')
    return value


def validate_sample_id(value: object) -> str:
    if type(value) is not str or not SAMPLE_ID_RE.fullmatch(value):
        raise VpnError('invalid_sample_id')
    return value


def validate_meter_id(value: object) -> str:
    if type(value) is not str or not METER_ID_RE.fullmatch(value):
        raise VpnError('invalid_meter_id')
    return value


def validate_source_kind(value: object) -> str:
    if type(value) is not str or value not in SOURCE_KINDS:
        raise VpnError('invalid_source_kind')
    return value


def validate_nonneg_int(value: object, *, code: str = 'invalid_counter') -> int:
    if type(value) is not int or not 0 <= value <= MAX_BYTES:
        raise VpnError(code)
    return value


def _validate_timestamp(value: object) -> int | None:
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise VpnError('invalid_timestamp')
    ts = int(value)
    if ts <= 0 or ts > 253_399_622_400:
        raise VpnError('invalid_timestamp')
    return ts


@dataclass(frozen=True, slots=True)
class MeterReading:
    """One cumulative counter observation from a pinned device meter."""

    bytes_up: int
    bytes_down: int
    failed_bytes: int = 0
    requests: int = 0
    errors: int = 0
    verified: bool = True
    counter_reset: bool = False
    at: int | None = None

    def __post_init__(self):
        validate_nonneg_int(self.bytes_up)
        validate_nonneg_int(self.bytes_down)
        validate_nonneg_int(self.failed_bytes)
        validate_nonneg_int(self.requests)
        validate_nonneg_int(self.errors)
        if type(self.verified) is not bool or type(self.counter_reset) is not bool:
            raise VpnError('invalid_counter')
        total = self.bytes_up + self.bytes_down
        if total > MAX_BYTES or self.failed_bytes > total or self.errors > self.requests:
            raise VpnError('inconsistent_counters')
        if self.at is not None:
            object.__setattr__(self, 'at', _validate_timestamp(self.at))


class DeviceMeterSink(Protocol):
    """Persistence sink for start/sample/end session metering."""

    def check_access(self, device_id: str, *, at: int | None = None) -> dict: ...

    def start_session(
        self,
        device_id: str,
        session_id: str,
        *,
        started_at: int | None = None,
        initial_up: int = 0,
        initial_down: int = 0,
        initial_failed: int = 0,
        initial_requests: int = 0,
        initial_errors: int = 0,
        source_kind: str = 'device_adapter',
        meter_id: str | None = None,
        require_access: bool = False,
    ) -> dict: ...

    def sample_session(
        self,
        session_id: str,
        *,
        bytes_up: int,
        bytes_down: int,
        failed_bytes: int = 0,
        requests: int = 0,
        errors: int = 0,
        at: int | None = None,
        sample_id: str | None = None,
        counter_reset: bool = False,
        meter_id: str | None = None,
        verified: bool = True,
    ) -> dict: ...

    def end_session(
        self,
        session_id: str,
        *,
        bytes_up: int | None = None,
        bytes_down: int | None = None,
        failed_bytes: int | None = None,
        requests: int | None = None,
        errors: int | None = None,
        at: int | None = None,
        verified: bool = True,
        counter_reset: bool = False,
        meter_id: str | None = None,
    ) -> dict: ...


class DeviceSessionMeter:
    """Stateful start/sample/end adapter with increment, reset, and budget checks."""

    def __init__(
        self,
        sink: DeviceMeterSink,
        device_id: str,
        session_id: str,
        *,
        source_kind: str = 'device_adapter',
        meter_id: str | None = None,
        clock=None,
        enforce_budget: bool = True,
    ):
        self.sink = sink
        self.device_id = validate_device_id(device_id)
        self.session_id = validate_session_id(session_id)
        self.source_kind = validate_source_kind(source_kind)
        if self.source_kind == 'guest_lab_telemetry':
            raise VpnError('invalid_source_kind')
        self.meter_id = validate_meter_id(f'meter-{id(self)}' if meter_id is None else meter_id)
        if type(enforce_budget) is not bool:
            raise VpnError('invalid_request')
        self._clock = time.time if clock is None else clock
        self._enforce_budget = enforce_budget
        self._started = False
        self._ended = False
        self._last = MeterReading(0, 0)

    def _now(self) -> int:
        ts = _validate_timestamp(self._clock())
        assert ts is not None
        return ts

    def start(self, reading: MeterReading | None = None) -> dict:
        if self._ended:
            raise VpnError('session_already_settled')
        if self._started:
            raise VpnError('session_already_open')
        if reading is not None and not isinstance(reading, MeterReading):
            raise VpnError('invalid_counter')
        baseline = reading or MeterReading(0, 0)
        at = baseline.at if baseline.at is not None else self._now()
        if self._enforce_budget:
            decision = self.sink.check_access(self.device_id, at=at)
            if not decision.get('allowed'):
                reasons = decision.get('reasons') or ['access_denied']
                raise VpnError(reasons[0])
        result = self.sink.start_session(
            self.device_id,
            self.session_id,
            started_at=at,
            initial_up=baseline.bytes_up,
            initial_down=baseline.bytes_down,
            initial_failed=baseline.failed_bytes,
            initial_requests=baseline.requests,
            initial_errors=baseline.errors,
            source_kind=self.source_kind,
            meter_id=self.meter_id,
            require_access=self._enforce_budget,
        )
        self._started = True
        self._last = baseline
        return result

    def sample(self, reading: MeterReading, *, sample_id: str | None = None) -> dict:
        if self._ended:
            raise VpnError('session_already_settled')
        if not self._started:
            raise VpnError('session_not_open')
        if not isinstance(reading, MeterReading):
            raise VpnError('invalid_counter')
        if sample_id is not None:
            sample_id = validate_sample_id(sample_id)
        at = reading.at if reading.at is not None else self._now()
        reset = reading.counter_reset or (
            reading.bytes_up < self._last.bytes_up
            or reading.bytes_down < self._last.bytes_down
            or reading.failed_bytes < self._last.failed_bytes
            or reading.requests < self._last.requests
            or reading.errors < self._last.errors
        )
        result = self.sink.sample_session(
            self.session_id,
            bytes_up=reading.bytes_up,
            bytes_down=reading.bytes_down,
            failed_bytes=reading.failed_bytes,
            requests=reading.requests,
            errors=reading.errors,
            at=at,
            sample_id=sample_id,
            counter_reset=reset,
            meter_id=self.meter_id,
            verified=reading.verified,
        )
        if not result.get('duplicate_sample'):
            self._last = reading
        if self._enforce_budget:
            decision = self.sink.check_access(self.device_id, at=at)
            result['budget_exhausted'] = not decision.get('allowed', False)
            result['remaining_bytes'] = decision.get('remaining_bytes')
        return result

    def end(self, reading: MeterReading | None = None) -> dict:
        if self._ended:
            raise VpnError('session_already_settled')
        if not self._started:
            raise VpnError('session_not_open')
        if reading is not None and not isinstance(reading, MeterReading):
            raise VpnError('invalid_counter')
        at = (reading.at if reading is not None and reading.at is not None else self._now())
        if reading is None:
            result = self.sink.end_session(
                self.session_id,
                at=at,
                meter_id=self.meter_id,
            )
        else:
            reset = reading.counter_reset or (
                reading.bytes_up < self._last.bytes_up
                or reading.bytes_down < self._last.bytes_down
                or reading.failed_bytes < self._last.failed_bytes
                or reading.requests < self._last.requests
                or reading.errors < self._last.errors
            )
            result = self.sink.end_session(
                self.session_id,
                bytes_up=reading.bytes_up,
                bytes_down=reading.bytes_down,
                failed_bytes=reading.failed_bytes,
                requests=reading.requests,
                errors=reading.errors,
                at=at,
                verified=reading.verified,
                counter_reset=reset,
                meter_id=self.meter_id,
            )
            self._last = reading
        self._ended = True
        return result


class PersonalGatewayMeter:
    """Bind a PersonalListener or GatewayStats instance to an explicit device session."""

    def __init__(
        self,
        source,
        sink: DeviceMeterSink,
        device_id: str,
        session_id: str,
        *,
        clock=None,
        enforce_budget: bool = True,
    ):
        self._source = source
        self._clock = time.time if clock is None else clock
        if hasattr(source, 'final_usage') and hasattr(source, 'gateway'):
            self._is_listener = True
            target = source.gateway._traffic
        elif hasattr(source, 'billing_counts'):
            self._is_listener = False
            target = source
        else:
            raise VpnError('invalid_meter_source')
        self._meter = DeviceSessionMeter(
            sink,
            device_id,
            session_id,
            source_kind='local_gateway',
            meter_id=f'pwb-gw-{id(target)}',
            clock=clock,
            enforce_budget=enforce_budget,
        )

    @property
    def device_id(self) -> str:
        return self._meter.device_id

    @property
    def session_id(self) -> str:
        return self._meter.session_id

    @property
    def meter_id(self) -> str:
        return self._meter.meter_id

    def _read_counts(self, *, final: bool = False) -> MeterReading:
        if self._is_listener:
            counts = self._source.final_usage() if final else self._source.gateway._traffic.billing_counts()
        else:
            counts = self._source.billing_counts()
        ts = _validate_timestamp(self._clock())
        return MeterReading(
            bytes_up=counts['bytes_up'],
            bytes_down=counts['bytes_down'],
            failed_bytes=counts.get('failed_bytes', 0),
            requests=counts.get('requests', 0),
            errors=counts.get('errors', 0),
            verified=bool(counts.get('verified', False)),
            at=ts,
        )

    def start(self) -> dict:
        return self._meter.start(self._read_counts(final=False))

    def sample(self, *, sample_id: str | None = None) -> dict:
        return self._meter.sample(self._read_counts(final=False), sample_id=sample_id)

    def end(self) -> dict:
        return self._meter.end(self._read_counts(final=True))


_VM_LAB_VERIFIED_CODES = frozenset({
    'stable',
    'transfer_check_verified',
    'recovery_verified',
    'udp_check_verified',
})


def extract_vm_lab_measurement(report: dict) -> dict:
    """Extract verified guest TUN metrics from packaging/vm_lab/verify_console.py output.

    Strictly separated from provider billing and host VPN usage.
    """
    if type(report) is not dict or report.get('experiment_complete') is not True:
        raise VpnError('unverified_vm_lab_report')
    code = report.get('code')
    if code not in _VM_LAB_VERIFIED_CODES:
        raise VpnError('unverified_vm_lab_report')

    payload_bytes = 0
    verified_payload_bytes = 0
    overhead_bytes = 0

    try:
        if code == 'stable':
            rx = validate_nonneg_int(report.get('guest_tun_rx_bytes'), code='unverified_vm_lab_report')
            tx = validate_nonneg_int(report.get('guest_tun_tx_bytes'), code='unverified_vm_lab_report')
            exits = (report.get('guest_exit_traffic') or {}).get('exits')
            if isinstance(exits, dict):
                for item in exits.values():
                    if not isinstance(item, dict):
                        raise VpnError('unverified_vm_lab_report')
                    payload_bytes += validate_nonneg_int(
                        item.get('http_response_body_bytes', 0), code='unverified_vm_lab_report'
                    )
                    overhead_bytes += validate_nonneg_int(
                        item.get('tun_overhead_rx_bytes', 0), code='unverified_vm_lab_report'
                    )
                    overhead_bytes += validate_nonneg_int(
                        item.get('tun_overhead_tx_bytes', 0), code='unverified_vm_lab_report'
                    )
        elif code == 'transfer_check_verified':
            if report.get('transfer_check_verified') is not True:
                raise VpnError('unverified_vm_lab_report')
            rx = validate_nonneg_int(report.get('guest_tun_rx_bytes'), code='unverified_vm_lab_report')
            tx = validate_nonneg_int(report.get('guest_tun_tx_bytes'), code='unverified_vm_lab_report')
            totals = report.get('totals')
            windows = report.get('windows')
            if not isinstance(totals, dict) or not isinstance(windows, dict):
                raise VpnError('unverified_vm_lab_report')
            payload_bytes = validate_nonneg_int(totals.get('payload_rx_bytes'), code='unverified_vm_lab_report')
            verified_payload_bytes = validate_nonneg_int(
                totals.get('verified_payload_rx_bytes'), code='unverified_vm_lab_report'
            )
            for win in windows.values():
                if not isinstance(win, dict):
                    raise VpnError('unverified_vm_lab_report')
                overhead_bytes += validate_nonneg_int(
                    win.get('tun_overhead_rx_bytes', 0), code='unverified_vm_lab_report'
                )
                overhead_bytes += validate_nonneg_int(
                    win.get('tun_overhead_tx_bytes', 0), code='unverified_vm_lab_report'
                )
        elif code == 'recovery_verified':
            if report.get('recovery_verified') is not True:
                raise VpnError('unverified_vm_lab_report')
            phases = report.get('phases')
            if not isinstance(phases, dict):
                raise VpnError('unverified_vm_lab_report')
            rx = 0
            tx = 0
            for phase_name in ('before', 'after'):
                phase = phases.get(phase_name)
                if not isinstance(phase, dict):
                    raise VpnError('unverified_vm_lab_report')
                rx += validate_nonneg_int(phase.get('guest_tun_rx_bytes'), code='unverified_vm_lab_report')
                tx += validate_nonneg_int(phase.get('guest_tun_tx_bytes'), code='unverified_vm_lab_report')
                exit_info = phase.get('exit')
                if isinstance(exit_info, dict):
                    payload_bytes += validate_nonneg_int(
                        exit_info.get('http_response_body_bytes', 0), code='unverified_vm_lab_report'
                    )
                    overhead_bytes += validate_nonneg_int(
                        exit_info.get('tun_overhead_rx_bytes', 0), code='unverified_vm_lab_report'
                    )
                    overhead_bytes += validate_nonneg_int(
                        exit_info.get('tun_overhead_tx_bytes', 0), code='unverified_vm_lab_report'
                    )
        else:  # udp_check_verified
            if report.get('udp_check_verified') is not True:
                raise VpnError('unverified_vm_lab_report')
            rx = validate_nonneg_int(report.get('guest_tun_rx_bytes'), code='unverified_vm_lab_report')
            tx = validate_nonneg_int(report.get('guest_tun_tx_bytes'), code='unverified_vm_lab_report')
    except VpnError:
        raise
    except (TypeError, KeyError, AttributeError):
        raise VpnError('unverified_vm_lab_report') from None

    if rx + tx > MAX_BYTES or payload_bytes > MAX_BYTES or overhead_bytes > MAX_BYTES:
        raise VpnError('unverified_vm_lab_report')

    return {
        'report_code': code,
        'bytes_up': tx,
        'bytes_down': rx,
        'guest_tun_rx_bytes': rx,
        'guest_tun_tx_bytes': tx,
        'payload_bytes': payload_bytes,
        'verified_payload_bytes': verified_payload_bytes,
        'overhead_bytes': overhead_bytes,
        'measurement_basis': 'guest_lab_telemetry',
        'is_provider_bill': False,
        'is_host_vpn': False,
    }
