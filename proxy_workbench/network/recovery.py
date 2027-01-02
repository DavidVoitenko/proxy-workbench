"""Run a bounded loopback HTTP recovery check through the local TCP network lab."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import hashlib
import time
from types import SimpleNamespace

from . import lab
from proxy_workbench.proxies.checks import engine

FIXTURE_HOST = 'fixture.invalid'
AVAILABLE_BODY_BYTES = 1024
STREAM_BODY_BYTES = 32 * 1024
MID_STREAM_CUTOFF_BYTES = 4096
MAX_RESPONSE_BYTES = 64 * 1024
MAX_REQUEST_HEAD_BYTES = 8192
STUB_READ_TIMEOUT_S = 2.0
STREAM_DELAY_MS = 10
DELAY_PHASE_MS = 450
TIMEOUT_PHASE_S = 0.25
NORMAL_TIMEOUT_S = 3.0
NORMAL_CONNECT_TIMEOUT_S = 1.5
OVERLOAD_RETRY_AFTER_S = 1
OVERLOAD_COOLDOWN_S = 0.85
MAX_RETRY_AFTER_S = 5.0
RECOVERY_CHECK_SECONDS = 25.0

_SMALL_BODY = (b'proxy-workbench-recovery-fixture-' * 32)[:AVAILABLE_BODY_BYTES]
_SMALL_SHA256 = hashlib.sha256(_SMALL_BODY).hexdigest()
_STREAM_BODY = bytes(range(256)) * (STREAM_BODY_BYTES // 256)
_STREAM_SHA256 = hashlib.sha256(_STREAM_BODY).hexdigest()


class _StubHttpGateway:
    """Inert, non-forwarding loopback HTTP fixture for recovery checks."""

    def __init__(self, *, stay_overloaded=False, retry_after_s=OVERLOAD_RETRY_AFTER_S,
                 cooldown_s=OVERLOAD_COOLDOWN_S):
        self.stay_overloaded = stay_overloaded
        self.retry_after_s = retry_after_s
        self.cooldown_s = cooldown_s
        self.visits = {}
        self.overload_until = None
        self.port = None
        self._sockets = ()

    @property
    def closed(self):
        return not self._sockets or all(sock.fileno() == -1 for sock in self._sockets)

    async def _read_head(self, reader):
        buffer = bytearray()
        try:
            async with asyncio.timeout(STUB_READ_TIMEOUT_S):
                while b'\r\n\r\n' not in buffer:
                    chunk = await reader.read(min(1024, MAX_REQUEST_HEAD_BYTES - len(buffer)))
                    if not chunk:
                        return None
                    buffer.extend(chunk)
                    if len(buffer) >= MAX_REQUEST_HEAD_BYTES and b'\r\n\r\n' not in buffer:
                        return None
        except (TimeoutError, OSError):
            return None
        line = bytes(buffer).split(b'\r\n', 1)[0].decode('latin-1', 'replace')
        parts = line.split(' ')
        if len(parts) != 3:
            return None
        return parts[0], parts[1]

    async def _write_response(self, writer, status_line, body, *,
                              content_type='application/octet-stream', extra_headers=()):
        lines = [
            f'HTTP/1.1 {status_line}',
            f'Content-Type: {content_type}',
            f'Content-Length: {len(body)}',
            'Connection: close',
            *(f'{name}: {value}' for name, value in extra_headers),
        ]
        head = ('\r\n'.join(lines) + '\r\n\r\n').encode('ascii')
        writer.write(head + body)
        await writer.drain()

    async def _handle(self, reader, writer):
        try:
            parsed = await self._read_head(reader)
            if parsed is None:
                return
            method, target = parsed
            prefix = f'http://{FIXTURE_HOST}/'
            if method != 'GET' or not target.startswith(prefix):
                await self._write_response(writer, '400 Bad Request', b'', content_type='text/plain')
                return
            path = target.removeprefix(f'http://{FIXTURE_HOST}')
            self.visits[path] = self.visits.get(path, 0) + 1
            if path in ('/available', '/slow'):
                await self._write_response(writer, '200 OK', _SMALL_BODY)
            elif path == '/stream':
                await self._write_response(writer, '200 OK', _STREAM_BODY)
            elif path == '/overload':
                now = asyncio.get_running_loop().time()
                if self.overload_until is None:
                    self.overload_until = now + self.cooldown_s
                    overloaded = True
                else:
                    overloaded = self.stay_overloaded or now < self.overload_until
                if overloaded:
                    await self._write_response(
                        writer, '503 Service Unavailable', b'overloaded',
                        content_type='text/plain',
                        extra_headers=(('Retry-After', str(self.retry_after_s)),),
                    )
                else:
                    await self._write_response(writer, '200 OK', _SMALL_BODY)
            else:
                await self._write_response(writer, '404 Not Found', b'', content_type='text/plain')
        except OSError:
            pass
        finally:
            await lab._close((writer,))

    @asynccontextmanager
    async def open(self):
        async with lab._loopback_server(self._handle) as server:
            self._sockets = tuple(server.sockets)
            self.port = self._sockets[0].getsockname()[1]
            yield self


def _make_config(path, *, expected_bytes, expected_sha256, timeout_s, connect_timeout_s):
    args = SimpleNamespace(
        attempts=1, timeout=timeout_s, connect_timeout=connect_timeout_s, max_bytes=MAX_RESPONSE_BYTES
    )
    target = {
        'url': f'http://{FIXTURE_HOST}{path}',
        'statuses': [200],
        'sha256': expected_sha256,
        'min_body_bytes': expected_bytes,
        'max_body_bytes': expected_bytes,
    }
    config = engine.validate_targets([target], args)
    return config, config['targets'][0]


def _classify_attempt(result, *, expected_bytes):
    ok = bool(result.get('ok'))
    bytes_received = int(result.get('bytes') or 0)
    status = result.get('status')
    error = result.get('error')
    error_code = result.get('error_code')
    partial = 0 < bytes_received < expected_bytes
    if ok and bytes_received < expected_bytes:
        return 'false_success_partial', True, True
    if ok and bytes_received == expected_bytes:
        return 'complete', False, False
    if error_code == 'TIMEOUT' or error in ('TimeoutError', 'ReadTimeout', 'ConnectTimeout', 'WriteTimeout', 'PoolTimeout'):
        return 'timeout', partial, False
    if partial:
        return 'partial_interrupted', True, False
    if status == 503:
        return 'overloaded_no_retry_after', False, False
    return 'interrupted', False, False


def _phase_entry(scenario, phase, planned, observed, *, expected_bytes, result, elapsed_ms,
                 partial=False, extra=None):
    entry = {
        'scenario': scenario,
        'phase': phase,
        'planned': planned,
        'observed': observed,
        'ok': bool(result.get('ok')) and observed == 'complete',
        'http_status': result.get('status'),
        'bytes_received': int(result.get('bytes') or 0),
        'expected_bytes': expected_bytes,
        'partial': partial,
        'elapsed_ms': elapsed_ms,
        'error': result.get('error'),
    }
    if extra:
        entry.update(extra)
    return entry


async def run_recovery_check(*, budget_seconds=RECOVERY_CHECK_SECONDS, stub_factory=None, request_fn=None) -> dict:
    """Execute the fixed loopback HTTP recovery, timeout, and 503 Retry-After checks."""
    stub_factory = stub_factory or _StubHttpGateway
    request_fn = request_fn or engine.request_once
    stub = stub_factory()
    loop = asyncio.get_running_loop()
    started = loop.time()
    deadline = started + budget_seconds

    phases = []
    recovery_ms = {
        'stream_recovery': None,
        'delay_recovery': None,
        'overload_recovery': None,
        'total': None,
    }
    false_success_on_partial = False
    budget_exhausted = False
    listener_error = False
    target_still_overloaded = False
    deferred_retries_suppressed = 0
    extra_unexpected = 0

    async def run_probe(proxy, path, *, expected_bytes, expected_sha256, timeout_s, connect_timeout_s, rate=None):
        config, target = _make_config(
            path, expected_bytes=expected_bytes, expected_sha256=expected_sha256,
            timeout_s=timeout_s, connect_timeout_s=connect_timeout_s,
        )
        used_rate = rate if rate is not None else engine.Rate(0, targets=[target])
        t0 = loop.time()
        result = await request_fn(proxy, target, config, used_rate)
        elapsed_ms = round((loop.time() - t0) * 1000, 2)
        return result, elapsed_ms, used_rate

    try:
        async with asyncio.timeout(budget_seconds), stub.open():
            # Stage 1: available -> mid-stream drop -> reset -> recovered
            stream_settings = lab.Settings(
                stub.port,
                delay_ms=STREAM_DELAY_MS,
                disconnect_after_bytes=MID_STREAM_CUTOFF_BYTES,
                disconnect_connections=2,
                outage_cycle=(3, 1),
            )
            async with lab.listen(stream_settings) as lab_port:
                proxy = f'http://{lab.HOST}:{lab_port}'
                res, ms, _ = await run_probe(
                    proxy, '/available', expected_bytes=AVAILABLE_BODY_BYTES,
                    expected_sha256=_SMALL_SHA256, timeout_s=NORMAL_TIMEOUT_S,
                    connect_timeout_s=NORMAL_CONNECT_TIMEOUT_S,
                )
                obs, partial, false_ok = _classify_attempt(res, expected_bytes=AVAILABLE_BODY_BYTES)
                false_success_on_partial = false_success_on_partial or false_ok
                phases.append(_phase_entry(
                    'stream_recovery', 'available', 'complete', obs,
                    expected_bytes=AVAILABLE_BODY_BYTES, result=res, elapsed_ms=ms, partial=partial,
                ))

                drop_started = loop.time()
                res, ms, _ = await run_probe(
                    proxy, '/stream', expected_bytes=STREAM_BODY_BYTES,
                    expected_sha256=_STREAM_SHA256, timeout_s=NORMAL_TIMEOUT_S,
                    connect_timeout_s=NORMAL_CONNECT_TIMEOUT_S,
                )
                obs, partial, false_ok = _classify_attempt(res, expected_bytes=STREAM_BODY_BYTES)
                false_success_on_partial = false_success_on_partial or false_ok
                phases.append(_phase_entry(
                    'stream_recovery', 'mid_stream_drop', 'partial_interrupted', obs,
                    expected_bytes=STREAM_BODY_BYTES, result=res, elapsed_ms=ms, partial=partial,
                ))

                visits_before = stub.visits.get('/stream', 0)
                res, ms, _ = await run_probe(
                    proxy, '/stream', expected_bytes=STREAM_BODY_BYTES,
                    expected_sha256=_STREAM_SHA256, timeout_s=NORMAL_TIMEOUT_S,
                    connect_timeout_s=NORMAL_CONNECT_TIMEOUT_S,
                )
                await asyncio.sleep(0.02)
                obs, partial, false_ok = _classify_attempt(res, expected_bytes=STREAM_BODY_BYTES)
                false_success_on_partial = false_success_on_partial or false_ok
                if stub.visits.get('/stream', 0) != visits_before:
                    extra_unexpected += 1
                    obs = 'unexpected_stub_visit'
                phases.append(_phase_entry(
                    'stream_recovery', 'stream_reset', 'interrupted', obs,
                    expected_bytes=STREAM_BODY_BYTES, result=res, elapsed_ms=ms, partial=partial,
                ))

                res, ms, _ = await run_probe(
                    proxy, '/stream', expected_bytes=STREAM_BODY_BYTES,
                    expected_sha256=_STREAM_SHA256, timeout_s=NORMAL_TIMEOUT_S,
                    connect_timeout_s=NORMAL_CONNECT_TIMEOUT_S,
                )
                obs, partial, false_ok = _classify_attempt(res, expected_bytes=STREAM_BODY_BYTES)
                false_success_on_partial = false_success_on_partial or false_ok
                if obs == 'complete':
                    recovery_ms['stream_recovery'] = round((loop.time() - drop_started) * 1000, 2)
                phases.append(_phase_entry(
                    'stream_recovery', 'recovered', 'complete', obs,
                    expected_bytes=STREAM_BODY_BYTES, result=res, elapsed_ms=ms, partial=partial,
                ))

            # Stage 2: delay/timeout -> delayed recovery
            delay_settings = lab.Settings(stub.port, delay_ms=DELAY_PHASE_MS)
            async with lab.listen(delay_settings) as delay_port:
                proxy = f'http://{lab.HOST}:{delay_port}'
                delay_started = loop.time()
                res, ms, _ = await run_probe(
                    proxy, '/slow', expected_bytes=AVAILABLE_BODY_BYTES,
                    expected_sha256=_SMALL_SHA256, timeout_s=TIMEOUT_PHASE_S,
                    connect_timeout_s=TIMEOUT_PHASE_S,
                )
                obs, partial, false_ok = _classify_attempt(res, expected_bytes=AVAILABLE_BODY_BYTES)
                false_success_on_partial = false_success_on_partial or false_ok
                phases.append(_phase_entry(
                    'delay_timeout', 'timeout', 'timeout', obs,
                    expected_bytes=AVAILABLE_BODY_BYTES, result=res, elapsed_ms=ms, partial=partial,
                ))

                res, ms, _ = await run_probe(
                    proxy, '/slow', expected_bytes=AVAILABLE_BODY_BYTES,
                    expected_sha256=_SMALL_SHA256, timeout_s=NORMAL_TIMEOUT_S,
                    connect_timeout_s=NORMAL_CONNECT_TIMEOUT_S,
                )
                obs, partial, false_ok = _classify_attempt(res, expected_bytes=AVAILABLE_BODY_BYTES)
                false_success_on_partial = false_success_on_partial or false_ok
                if obs == 'complete' and ms < 0.75 * (2 * DELAY_PHASE_MS):
                    obs = 'delay_not_observed'
                if obs == 'complete':
                    recovery_ms['delay_recovery'] = round((loop.time() - delay_started) * 1000, 2)
                phases.append(_phase_entry(
                    'delay_timeout', 'delayed_recovered', 'complete', obs,
                    expected_bytes=AVAILABLE_BODY_BYTES, result=res, elapsed_ms=ms, partial=partial,
                ))

            # Stage 3: temporary overload 503 + Retry-After -> deferred retry -> recovered
            overload_settings = lab.Settings(stub.port, delay_ms=STREAM_DELAY_MS)
            async with lab.listen(overload_settings) as overload_port:
                proxy = f'http://{lab.HOST}:{overload_port}'
                config, target = _make_config(
                    '/overload', expected_bytes=AVAILABLE_BODY_BYTES, expected_sha256=_SMALL_SHA256,
                    timeout_s=NORMAL_TIMEOUT_S, connect_timeout_s=NORMAL_CONNECT_TIMEOUT_S,
                )
                rate = engine.Rate(0, targets=[target])
                overload_started = loop.time()
                wall_before = time.time()
                t0 = loop.time()
                next_attempt_at = None
                try:
                    res = await request_fn(proxy, target, config, rate)
                    ms = round((loop.time() - t0) * 1000, 2)
                    obs, partial, false_ok = _classify_attempt(res, expected_bytes=AVAILABLE_BODY_BYTES)
                    false_success_on_partial = false_success_on_partial or false_ok
                    phases.append(_phase_entry(
                        'overload_503', 'overloaded_503', 'overloaded_retry_after', obs,
                        expected_bytes=AVAILABLE_BODY_BYTES, result=res, elapsed_ms=ms, partial=partial,
                        extra={'stop_reason': None, 'retry_suppressed': False, 'retry_after_s': None},
                    ))
                except engine.MeasurementDeferred:
                    ms = round((loop.time() - t0) * 1000, 2)
                    backoff = rate.backoff
                    stop_reason = backoff.get('stop_reason')
                    target_status = backoff.get('target_status')
                    next_attempt_at = backoff.get('next_attempt_at')

                    retry_suppressed = False
                    visits_before = stub.visits.get('/overload', 0)
                    with suppress(engine.MeasurementDeferred):
                        await request_fn(proxy, target, config, rate)
                    if stub.visits.get('/overload', 0) == visits_before:
                        try:
                            rate.check()
                        except engine.MeasurementDeferred:
                            retry_suppressed = True
                            deferred_retries_suppressed += 1

                    valid_defer = (
                        stop_reason == 'TARGET_UNAVAILABLE'
                        and target_status == 503
                        and isinstance(next_attempt_at, (int, float))
                        and next_attempt_at > wall_before
                        and retry_suppressed
                    )
                    retry_after_s = max(1, round(next_attempt_at - wall_before)) if valid_defer else None
                    obs = 'overloaded_retry_after' if valid_defer else 'overloaded_invalid_defer'
                    if not valid_defer:
                        target_still_overloaded = True
                    phases.append({
                        'scenario': 'overload_503',
                        'phase': 'overloaded_503',
                        'planned': 'overloaded_retry_after',
                        'observed': obs,
                        'ok': False,
                        'http_status': target_status,
                        'bytes_received': 0,
                        'expected_bytes': AVAILABLE_BODY_BYTES,
                        'partial': False,
                        'elapsed_ms': ms,
                        'error': stop_reason,
                        'stop_reason': stop_reason,
                        'retry_suppressed': retry_suppressed,
                        'retry_after_s': retry_after_s,
                    })

                if next_attempt_at is not None:
                    wait_s = max(0.0, next_attempt_at - time.time())
                    if wait_s > MAX_RETRY_AFTER_S or loop.time() + wait_s + 0.1 >= deadline:
                        raise TimeoutError
                    await asyncio.sleep(wait_s + 0.05)

                fresh_rate = engine.Rate(0, targets=[target])
                t0 = loop.time()
                try:
                    res = await request_fn(proxy, target, config, fresh_rate)
                    ms = round((loop.time() - t0) * 1000, 2)
                    obs, partial, false_ok = _classify_attempt(res, expected_bytes=AVAILABLE_BODY_BYTES)
                    false_success_on_partial = false_success_on_partial or false_ok
                    if obs == 'complete':
                        recovery_ms['overload_recovery'] = round((loop.time() - overload_started) * 1000, 2)
                    elif obs == 'overloaded_no_retry_after':
                        target_still_overloaded = True
                    phases.append(_phase_entry(
                        'overload_503', 'overload_recovered', 'complete', obs,
                        expected_bytes=AVAILABLE_BODY_BYTES, result=res, elapsed_ms=ms, partial=partial,
                    ))
                except engine.MeasurementDeferred:
                    ms = round((loop.time() - t0) * 1000, 2)
                    backoff = fresh_rate.backoff
                    target_still_overloaded = True
                    phases.append({
                        'scenario': 'overload_503',
                        'phase': 'overload_recovered',
                        'planned': 'complete',
                        'observed': 'overloaded_retry_after',
                        'ok': False,
                        'http_status': backoff.get('target_status'),
                        'bytes_received': 0,
                        'expected_bytes': AVAILABLE_BODY_BYTES,
                        'partial': False,
                        'elapsed_ms': ms,
                        'error': backoff.get('stop_reason', 'TARGET_UNAVAILABLE'),
                    })
    except* TimeoutError:
        budget_exhausted = True
    except* OSError:
        listener_error = True

    listeners_closed = stub.closed
    recovery_ms['total'] = round((loop.time() - started) * 1000, 2)

    unexpected_failures = extra_unexpected + sum(
        1 for phase in phases if phase['observed'] != phase['planned']
    )
    summary = {
        'complete_responses': sum(1 for phase in phases if phase['observed'] == 'complete'),
        'interrupted_responses': sum(
            1 for phase in phases if phase['observed'] in ('partial_interrupted', 'interrupted', 'false_success_partial')
        ),
        'partial_responses': sum(1 for phase in phases if phase['partial']),
        'timed_out_responses': sum(1 for phase in phases if phase['observed'] == 'timeout'),
        'overloaded_responses': sum(
            1 for phase in phases if phase['observed'] in ('overloaded_retry_after', 'overloaded_invalid_defer', 'overloaded_no_retry_after')
        ),
        'deferred_retries_suppressed': deferred_retries_suppressed,
        'false_success_on_partial': false_success_on_partial,
        'unexpected_failures': unexpected_failures,
    }

    if false_success_on_partial:
        diagnosis = 'false_success_on_partial'
    elif listener_error or not listeners_closed:
        diagnosis = 'listener_error'
    elif budget_exhausted or any(phase['planned'] == 'complete' and phase['observed'] == 'timeout' for phase in phases):
        diagnosis = 'stand_overloaded'
    elif target_still_overloaded:
        diagnosis = 'target_still_overloaded'
    elif unexpected_failures > 0 or len(phases) != 8:
        diagnosis = 'recovery_failed'
    else:
        diagnosis = 'ok'

    return {
        'version': 1,
        'mode': 'recovery_check',
        'transport': 'http_over_tcp_lab',
        'scope': 'loopback_only',
        'verdict': 'pass' if diagnosis == 'ok' else 'fail',
        'diagnosis': diagnosis,
        'summary': summary,
        'recovery_ms': recovery_ms,
        'limits': {
            'budget_seconds': budget_seconds,
            'max_response_bytes': MAX_RESPONSE_BYTES,
            'cutoff_bytes': MID_STREAM_CUTOFF_BYTES,
        },
        'phases': phases,
        'listeners_closed': listeners_closed,
    }


# -- Home gateway forwarding journal ----------------------------------------

HOME_GATEWAY_JOURNAL_VERSION = 1
_HOME_JOURNAL_MAX_BYTES = 131072
_HOME_PLATFORMS = frozenset(('macos', 'windows', 'linux'))
_HOME_PREV_KEYS = frozenset((
    'ip_forwarding', 'interface_forwarding', 'pf_anchor', 'pf_token',
    'nat_name', 'firewall_rules', 'nft_table',
))


def _valid_home_iface(value):
    import re
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_ .:-]{1,64}', value):
        return False
    return '..' not in value and '/' not in value and '\\' not in value


def _valid_home_ipv4(value):
    import ipaddress
    if type(value) is not str or len(value) > 15:
        return False
    try:
        addr = ipaddress.IPv4Address(value)
    except ValueError:
        return False
    return str(addr) == value and not addr.is_multicast and not addr.is_loopback


def _valid_home_previous(previous):
    import re
    if type(previous) is not dict or set(previous) - _HOME_PREV_KEYS:
        return False
    if 'ip_forwarding' in previous and previous['ip_forwarding'] not in (None, 0, 1, False, True):
        return False
    if 'interface_forwarding' in previous:
        table = previous['interface_forwarding']
        if type(table) is not dict or len(table) > 16:
            return False
        for name, val in table.items():
            if not _valid_home_iface(name) or val not in (0, 1, False, True, 'Enabled', 'Disabled'):
                return False
    if 'pf_anchor' in previous and previous['pf_anchor'] is not None:
        if type(previous['pf_anchor']) is not str or not re.fullmatch(r'com\.apple/[A-Za-z0-9._-]{1,64}', previous['pf_anchor']):
            return False
    if 'pf_token' in previous and previous['pf_token'] is not None:
        if type(previous['pf_token']) is not str or not re.fullmatch(r'\d{1,30}', previous['pf_token']):
            return False
    if 'nat_name' in previous and previous['nat_name'] is not None:
        if type(previous['nat_name']) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', previous['nat_name']):
            return False
    if 'firewall_rules' in previous and previous['firewall_rules'] is not None:
        rules = previous['firewall_rules']
        if type(rules) is not list or len(rules) > 64 or any(
                type(r) is not str or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,96}', r) for r in rules):
            return False
    if 'nft_table' in previous and previous['nft_table'] is not None:
        if type(previous['nft_table']) is not str or not re.fullmatch(r'proxy-workbench-home-gateway(?:-[0-9a-f]{1,24})?', previous['nft_table']):
            return False
    return True


class HomeGatewayJournal:
    """Atomic, tamper-checked journal of host settings before Mode 'everything' runs.

    Stores only the minimal pre-change forwarding, anchor, NAT, and firewall identifiers
    needed to restore the machine cleanly after a stop, crash, or restart.
    """

    def __init__(self, path, *, scope=''):
        from pathlib import Path
        self.path = Path(path)
        self.scope = str(scope)

    def _validate(self, data):
        import ipaddress
        import math
        if type(data) is not dict:
            return None
        if data.get('version') != HOME_GATEWAY_JOURNAL_VERSION:
            return None
        if data.get('platform') not in _HOME_PLATFORMS:
            return None
        if self.scope and data.get('scope') != self.scope:
            return None
        if type(data.get('active')) is not bool:
            return None
        if type(data.get('pid')) is not int or data['pid'] < 0:
            return None
        started_at = data.get('started_at')
        if (not isinstance(started_at, (int, float)) or isinstance(started_at, bool)
                or not math.isfinite(started_at)):
            return None
        if not _valid_home_iface(data.get('interface')) or not _valid_home_iface(data.get('tun_interface')):
            return None
        if not _valid_home_ipv4(data.get('lan_host')):
            return None
        try:
            net = ipaddress.IPv4Network(str(data.get('lan_network')), strict=False)
            if not 22 <= net.prefixlen <= 30:
                return None
        except ValueError:
            return None
        devices = data.get('devices')
        if type(devices) is not list or len(devices) > 16 or any(not _valid_home_ipv4(item) for item in devices):
            return None
        if not _valid_home_previous(data.get('previous')):
            return None
        return data

    def _write(self, data):
        import json
        import os
        from pathlib import Path
        import tempfile

        validated = self._validate(data)
        if validated is None:
            raise ValueError('invalid home gateway journal record')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.path.parent, prefix='.home-gw-', suffix='.tmp')
        try:
            os.chmod(temp, 0o600)
            with os.fdopen(fd, 'w', encoding='ascii') as stream:
                json.dump(validated, stream, separators=(',', ':'), sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self.path)
        finally:
            Path(temp).unlink(missing_ok=True)
        return validated

    def record_before(self, snapshot):
        """Persist the pre-change OS snapshot atomically before modifying any system setting."""
        record = {
            'version': HOME_GATEWAY_JOURNAL_VERSION,
            'platform': snapshot['platform'],
            'scope': snapshot.get('scope', self.scope),
            'active': True,
            'pid': int(snapshot.get('pid', 0)),
            'started_at': float(snapshot.get('started_at', time.time())),
            'interface': snapshot['interface'],
            'tun_interface': snapshot['tun_interface'],
            'lan_host': snapshot['lan_host'],
            'lan_network': str(snapshot['lan_network']),
            'devices': list(snapshot.get('devices', ())),
            'previous': dict(snapshot.get('previous', {})),
        }
        return self._write(record)

    def mark_active(self, **updates):
        """Update tracked runtime handles (such as pf_token, nat_name, nft_table) atomically."""
        current = self.read()
        if current is None:
            raise ValueError('home gateway journal missing')
        next_record = dict(current)
        if 'active' in updates:
            next_record['active'] = bool(updates.pop('active'))
        previous = dict(current.get('previous') or {})
        for key, value in updates.items():
            if key not in _HOME_PREV_KEYS:
                raise ValueError(f'unexpected journal key: {key}')
            previous[key] = value
        next_record['previous'] = previous
        return self._write(next_record)

    def read(self):
        """Read and strictly validate the journal using O_NOFOLLOW when available."""
        import json
        import os
        import stat

        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        try:
            fd = os.open(self.path, flags)
        except OSError:
            return None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > _HOME_JOURNAL_MAX_BYTES:
                return None
            if os.name == 'posix' and info.st_nlink != 1:
                return None
            chunks = []
            total = 0
            limit = _HOME_JOURNAL_MAX_BYTES + 1
            while total < limit:
                piece = os.read(fd, limit - total)
                if not piece:
                    break
                chunks.append(piece)
                total += len(piece)
            if total > _HOME_JOURNAL_MAX_BYTES:
                return None
            raw = b''.join(chunks)
            data = json.loads(raw.decode('ascii'))
        except (OSError, UnicodeDecodeError, ValueError, RecursionError):
            return None
        finally:
            with suppress(OSError):
                os.close(fd)
        return self._validate(data)

    def needs_recovery(self):
        record = self.read()
        return bool(record and record.get('active'))

    def restore(self, apply_fn):
        """Idempotently restore OS settings from the journal. Clears the file only on success."""
        record = self.read()
        if record is None:
            return False
        apply_fn(record)
        self.clear()
        return True

    def clear(self):
        with suppress(OSError):
            self.path.unlink(missing_ok=True)

