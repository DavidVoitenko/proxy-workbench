"""Bounded downloads and timing for complete and partial speed measurements."""
from __future__ import annotations

import asyncio
import inspect
import time
from dataclasses import dataclass, replace

from .probe_contract import (
    E_VALIDATION_SCHEMA, E_VALIDATION_FIELD, E_VALIDATION_TARGET_UNSAFE, WHOLE_PROBE_TIMEOUT,
    DNS_ERROR, INSUFFICIENT_SAMPLE, ProbeError,
)
from .probe_targets import (
    DNS_MODES, SCOPES, LIMITS, _number, _choice, _reject_unknown, ProbeOptions, time_budget,
    SAFE_HEADERS, _validate_url,
)


@dataclass(frozen=True)
class SpeedTarget:
    """A bounded download used only for the throughput measurement."""

    url: str
    max_bytes: int = 5_000_000
    dns_mode: str = 'proxy'
    scope: str = 'public'
    headers: tuple[tuple[str, str], ...] = ()
    timeout_s: float | None = None

    def to_public(self) -> dict:
        data = {'url': self.url, 'max_bytes': self.max_bytes, 'dns_mode': self.dns_mode,
                'scope': self.scope, 'headers': dict(self.headers)}
        # An automatic deadline must preserve the identity of older plans.
        if self.timeout_s is not None:
            data['timeout_s'] = self.timeout_s
        return data


def validate_speed_timeout(value):
    if value is None:
        return None
    if type(value) not in (int, float) or not 0.1 <= value <= 600:
        raise ProbeError(E_VALIDATION_FIELD, 'speedtest.timeout_s: от 0.1 до 600')
    return float(value)


def validate_speed_target(data) -> SpeedTarget | None:
    if not data:
        return None
    if not isinstance(data, dict):
        raise ProbeError(E_VALIDATION_SCHEMA, 'Цель измерения скорости: ожидается объект.')
    _reject_unknown(data, ('url', 'max_bytes', 'dns_mode', 'scope', 'headers', 'timeout_s'),
                    'Цель измерения скорости')
    if not str(data.get('url') or '').strip():
        return None
    url = _validate_url(data.get('url'), 'Цель измерения скорости: url')
    scope = _choice(data.get('scope'), 'Цель измерения скорости: scope', SCOPES, default='public')
    max_bytes = _number(data.get('max_bytes'), 'Цель измерения скорости: max_bytes', LIMITS['speed_max_bytes'],
                        integer=True, default=5_000_000)
    dns_mode = _choice(data.get('dns_mode'), 'Цель измерения скорости: dns_mode', DNS_MODES, default='proxy')
    headers = data.get('headers') or {}
    if not isinstance(headers, dict):
        raise ProbeError(E_VALIDATION_FIELD, 'Цель измерения скорости: headers должен быть объектом.')
    for name in headers:
        if not isinstance(name, str) or name.lower() not in SAFE_HEADERS:
            raise ProbeError(E_VALIDATION_TARGET_UNSAFE,
                             f'Цель измерения скорости: заголовок {name} не разрешён для публичной цели.')
    return SpeedTarget(url=url, max_bytes=max_bytes, dns_mode=dns_mode, scope=scope,
                       headers=tuple(sorted(headers.items())), timeout_s=validate_speed_timeout(data.get('timeout_s')))


# --------------------------------------------------------------------------
# speed measurement
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class SpeedLimits:
    """Minimum sample for an honest number."""

    min_bytes: int = 1 << 20
    min_seconds: float = 0.25
    min_chunks: int = 2
    max_bytes: int = 200_000_000

    def describe(self) -> dict:
        return {'min_bytes': self.min_bytes, 'min_seconds': self.min_seconds,
                'min_chunks': self.min_chunks, 'max_bytes': self.max_bytes}


SPEED_LIMITS = SpeedLimits()


@dataclass
class TransferTrace:
    """Chunk-level timing of one download, filled by the reader.

    The window is measured from the first byte to the last byte of the body, so
    the old "start counting after the first chunk" bug cannot produce a
    plausible-looking number out of a single chunk.  ``connection`` says whether
    the bytes travelled over a connection that was opened for this transfer or
    over a reused one: a reused connection has no connect or handshake in its
    timings, so the two kinds are never averaged together.
    """

    url: str = ''
    bytes: int = 0
    chunks: int = 0
    started_at: float | None = None
    first_byte_at: float | None = None
    finished_at: float | None = None
    code: str | None = None
    status: int | None = None
    detail: str | None = None
    connection: str = 'cold'
    connect_ms: float | None = None
    handshake_ms: float | None = None
    last_byte_at: float | None = None
    truncated: bool = False

    def begin(self, at):
        self.started_at = at
        return self

    def add(self, size, at):
        if self.started_at is None:
            self.started_at = at
        if self.first_byte_at is None:
            self.first_byte_at = at
        self.last_byte_at = at
        self.chunks += 1
        self.bytes += int(size)
        return self

    def finish(self, at):
        self.finished_at = at
        return self

    def fail(self, code, at=None, detail=None):
        self.code = code
        if detail:
            self.detail = detail
        if at is not None:
            self.finished_at = at
        return self

    @property
    def complete(self) -> bool:
        return (not self.code and not self.truncated and self.started_at is not None
                and self.first_byte_at is not None and self.finished_at is not None)

    def to_public(self) -> dict:
        return {'url': self.url, 'bytes': self.bytes, 'chunks': self.chunks, 'status': self.status,
                'code': self.code, 'complete': self.complete, 'detail': self.detail,
                'connection': self.connection, 'connect_ms': self.connect_ms,
                'handshake_ms': self.handshake_ms}


@dataclass(frozen=True)
class SpeedMeasurement:
    """Only a successful full measurement carries a rankable ``mbps``."""

    state: str
    mbps: float | None = None
    bytes: int = 0
    chunks: int = 0
    ttfb_ms: float | None = None
    transfer_ms: float | None = None
    total_ms: float | None = None
    code: str | None = None
    detail: str | None = None
    connection: str = 'cold'
    connect_ms: float | None = None
    handshake_ms: float | None = None
    partial: bool = False
    partial_mbps: float | None = None

    @property
    def measured(self) -> bool:
        return self.state == 'ok'

    def to_public(self) -> dict:
        return {'state': self.state, 'mbps': self.mbps, 'bytes': self.bytes, 'chunks': self.chunks,
                'partial': self.partial, 'partial_mbps': self.partial_mbps,
                'ttfb_ms': self.ttfb_ms, 'transfer_ms': self.transfer_ms, 'total_ms': self.total_ms,
                'code': self.code, 'detail': self.detail, 'connection': self.connection,
                'connect_ms': self.connect_ms, 'handshake_ms': self.handshake_ms}


def measure_speed(trace: TransferTrace, limits: SpeedLimits = SPEED_LIMITS) -> SpeedMeasurement:
    """Turn a finished trace into an honest measurement.

    Only a complete transfer meeting the minimums qualifies for ranking.
    An interrupted prefix can carry a separate estimate if enough data
    arrived over a measurable first-to-last-byte interval.
    """
    base = dict(bytes=trace.bytes, chunks=trace.chunks, connection=trace.connection,
                connect_ms=trace.connect_ms, handshake_ms=trace.handshake_ms)
    if not trace.complete and trace.bytes > 0:
        # A timeout may happen long after the last byte. An estimate must
        # cover only the observed prefix, never that final idle interval.
        base['partial'] = True
        if trace.first_byte_at is not None and trace.last_byte_at is not None:
            window = trace.last_byte_at - trace.first_byte_at
            base['transfer_ms'] = round(window * 1000, 2)
            if (trace.chunks >= max(2, limits.min_chunks) and limits.min_bytes <= trace.bytes <= limits.max_bytes
                    and window > 0 and window >= limits.min_seconds):
                base['partial_mbps'] = round(trace.bytes * 8 / window / 1e6, 2)
    if trace.code:
        return SpeedMeasurement(state='error', code=trace.code,
                                detail=trace.detail or f'замер прерван: {trace.code}', **base)
    if not trace.complete:
        missing = 'замер не завершён' if trace.finished_at is None else 'нет отметки первого байта'
        if trace.truncated:
            missing = 'достигнут лимит чтения, полная загрузка не подтверждена'
        return SpeedMeasurement(state='insufficient', code=INSUFFICIENT_SAMPLE,
                                detail=f'{missing}: {trace.bytes} байт, {trace.chunks} чанков', **base)
    ttfb_ms = round((trace.first_byte_at - trace.started_at) * 1000, 2)
    transfer_s = trace.finished_at - trace.first_byte_at
    total_ms = round((trace.finished_at - trace.started_at) * 1000, 2)
    transfer_ms = round(transfer_s * 1000, 2)
    def insufficient(reason):
        return SpeedMeasurement(state='insufficient', ttfb_ms=ttfb_ms, transfer_ms=transfer_ms,
                                total_ms=total_ms, code=INSUFFICIENT_SAMPLE, detail=reason, **base)
    if trace.chunks < max(1, limits.min_chunks):
        return insufficient(f'одного чанка недостаточно: нужно минимум {limits.min_chunks} (окно {transfer_s:.3f} с)')
    if trace.bytes < limits.min_bytes:
        return insufficient(f'мало данных: {trace.bytes} байт при минимуме {limits.min_bytes}')
    if transfer_s < limits.min_seconds:
        return insufficient(f'окно передачи {transfer_s:.3f} с короче минимума {limits.min_seconds} с')
    if trace.bytes > limits.max_bytes:
        return insufficient(f'превышен лимит замера: {trace.bytes} байт при максимуме {limits.max_bytes}')
    mbps = round(trace.bytes * 8 / transfer_s / 1e6, 2)
    return SpeedMeasurement(state='ok', mbps=mbps, ttfb_ms=ttfb_ms,
                            transfer_ms=transfer_ms, total_ms=total_ms, **base)


def comparable_speed(measurements, connection='cold'):
    """Only the measurements made on one kind of connection.

    F20 forbids mixing them: a reused connection has no connect or handshake in
    its timings, so averaging it with a cold one would invent a number that no
    connection actually produced.
    """
    return tuple(item for item in measurements
                 if isinstance(item, SpeedMeasurement) and item.connection == connection)


def mixed_speed_connections(measurements) -> bool:
    """True when a set of measurements cannot be compared with one another."""
    kinds = {getattr(item, 'connection', None) for item in measurements or ()}
    return len(kinds - {None}) > 1


def download_kwargs(transport, *, reuse, trace):
    """Pass optional timing state only to readers that explicitly support it."""
    try:
        parameters = inspect.signature(transport.download).parameters
    except (TypeError, ValueError, AttributeError):
        return {}
    extra = {'trace': trace} if 'trace' in parameters and trace is not None else {}
    if reuse and ('reuse' in parameters or any(item.kind is inspect.Parameter.VAR_KEYWORD
                                                for item in parameters.values())):
        extra['reuse'] = True
    return extra


async def run_speed_test(target: SpeedTarget, options: ProbeOptions, transport, *, limits=SPEED_LIMITS,
                         reuse=False) -> SpeedMeasurement:
    """Run a bounded download through the transport and measure it.

    The transport provides ``download(target, options=options) -> TransferTrace``
    and owns the socket, mirroring how ``proxytool.measure_speed`` is wired.
    ``reuse=True`` asks for a kept-alive connection; the measurement then says
    so, and must not be compared with cold ones.
    """
    from .probes import download_kwargs, measure_speed

    if target is None:
        raise ProbeError(E_VALIDATION_FIELD, 'Нужна цель измерения скорости.')
    time_budget(options)
    started = time.perf_counter()
    progress = TransferTrace(url=target.url)
    extra = download_kwargs(transport, reuse=reuse, trace=progress)
    deadline = options.whole_probe_timeout_s
    if target.timeout_s is not None:
        deadline = min(deadline, validate_speed_timeout(target.timeout_s))
    try:
        async with asyncio.timeout(deadline):
            trace = await transport.download(target, options=options, **extra)
    except (TimeoutError, asyncio.TimeoutError):
        trace = progress.fail(WHOLE_PROBE_TIMEOUT, time.perf_counter(),
                              detail=f'весь срок {deadline:g} с исчерпан')
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # a broken proxy raises more than httpx errors
        trace = progress.fail(type(exc).__name__, time.perf_counter())
    if trace is None:
        return SpeedMeasurement(state='error', code=DNS_ERROR, connection='reused' if extra.get('reuse') else 'cold',
                                detail='транспорт не вернул замер')
    measurement = measure_speed(trace, limits)
    if extra.get('reuse') and measurement.connection == 'cold':
        # The transport ignored the request; do not let the label lie.
        measurement = replace(measurement, connection='cold',
                              detail=((measurement.detail + '; ') if measurement.detail else '')
                              + 'транспорт открыл новое соединение вместо повторного')
    if measurement.total_ms is None:
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        return replace(measurement, total_ms=elapsed)
    return measurement
