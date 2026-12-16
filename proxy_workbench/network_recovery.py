"""Run a bounded loopback HTTP recovery check through the local TCP network lab."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import hashlib
import time
from types import SimpleNamespace

from . import network_lab as lab, proxytool as engine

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
        self._writers = set()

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
        self._writers.add(writer)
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
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()
            writer.transport.abort()

    @asynccontextmanager
    async def open(self):
        tasks = set()
        stopping = False

        def accept(reader, writer):
            if stopping or len(tasks) >= lab.MAX_CLIENTS:
                writer.close()
                writer.transport.abort()
                return
            task = peers.create_task(self._handle(reader, writer))
            tasks.add(task)
            task.add_done_callback(tasks.discard)

        server = await asyncio.start_server(
            accept, lab.HOST, 0, start_serving=False, backlog=lab.MAX_CLIENTS, limit=lab.BLOCK
        )
        async with server:
            self._sockets = tuple(server.sockets)
            self.port = server.sockets[0].getsockname()[1]
            async with asyncio.TaskGroup() as peers:
                try:
                    await server.start_serving()
                    yield self
                finally:
                    stopping = True
                    server.close()
                    for task in list(tasks):
                        task.cancel()
                    for writer in list(self._writers):
                        writer.transport.abort()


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
