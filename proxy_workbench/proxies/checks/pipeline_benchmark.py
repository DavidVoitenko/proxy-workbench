"""Deterministic, local fixtures and measurements of a synthetic pipeline run."""
from __future__ import annotations

import asyncio
import hashlib
import tracemalloc
from dataclasses import dataclass
from typing import Any, AsyncIterator, Iterable, Sequence

from .pipeline_contract import (
    EXPENSIVE_UNTIL_N, E_VALIDATION_FIELD, DEADLINE_EXCEEDED, ValidationError, StageOutcome,
)
from .pipeline_limits import Budgets
from .pipeline_items import Item, StageLimit, FindPolicy
from .pipeline_config import SourceSpec, Runner, Runners, PipelineConfig


# --------------------------------------------------------------------------
# benchmarks
# --------------------------------------------------------------------------

BENCHMARK_SCHEMA = 1
BENCHMARK_FIXTURE = 'synthetic-http-v1'

SYNTHETIC_NOTICE = (
    'Локальная синтетическая фикстура: ни один публичный прокси, ни DNS, ни DNSBL и ни один сетевой '
    'запрос не использовались. Числа описывают только эту фикстуру и не являются измерением скорости '
    'живых публичных прокси.'
)

#: Documentation ranges only (RFC 5737, RFC 3849).  Nothing here is routable, so
#: a fixture can never turn into real traffic.
_FIXTURE_V4 = ('198.51.100.', '203.0.113.', '192.0.2.')
_FIXTURE_V6 = '2001:db8::'
_FIXTURE_PORTS = (8080, 3128, 1080)


def synthetic_endpoints(count: int) -> tuple[str, ...]:
    """A deterministic corpus of canonical endpoints from documentation ranges.

    Deterministic on purpose: the same ``count`` gives the same corpus on every
    machine, so a benchmark is comparable between runs and between revisions.
    """
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise ValidationError(E_VALIDATION_FIELD,
                              f'synthetic_endpoints.count: целое >= 1, получено {count!r}.')
    out = []
    for index in range(count):
        if index % 8 == 7:
            # IPv6 is bracketed in a canonical address (proxytool._normalize_proxy),
            # and the counter starts at 1 so no host is the ``::0`` spelling whose
            # compressed form is the bare ``::``.
            host = f'[{_FIXTURE_V6}{index // 8 + 1:x}]'
        else:
            host = f'{_FIXTURE_V4[index % len(_FIXTURE_V4)]}{index % 254 + 1}'
        out.append(f'http://{host}:{_FIXTURE_PORTS[index % len(_FIXTURE_PORTS)]}')
    return tuple(out)


def fixture_digest(endpoints: Iterable[str]) -> str:
    """A content address of a corpus, so a benchmark states which fixture it ran."""
    return hashlib.sha256('\n'.join(endpoints).encode('utf-8')).hexdigest()[:20]


def fixture_normalize(value: str) -> str | None:
    """A normaliser for the documentation ranges the fixture lives in.

    The public normaliser rejects them on purpose — RFC 5737 and RFC 3849 space
    is not globally routable, and a benchmark corpus must not be.  This function
    exists only so the benchmark can drive the real chain, and it is never used
    by a run that talks to real endpoints.  It answers like the project's
    normaliser: a canonical string, or ``None`` for anything it cannot read.
    """
    from .pipeline import _ip_of

    if not isinstance(value, str):
        return None
    text = value.strip()
    scheme = 'http'
    if '://' in text:
        scheme, _, text = text.partition('://')
        scheme = scheme.lower()
        if scheme not in ('http', 'https', 'socks4', 'socks5'):
            return None
    host, _, port = text.rpartition(':')
    if not host or not port.isdigit():
        return None
    bare = host[1:-1] if host.startswith('[') and host.endswith(']') else host
    address = _ip_of(bare)
    if address is None:
        return None
    # An IPv6 literal is bracketed in a canonical address, exactly as the
    # project's own normaliser writes it.
    canonical = f'[{address}]' if ':' in address else address
    return f'{scheme}://{canonical}:{int(port)}'


@dataclass(frozen=True)
class Benchmark:
    """A measurement of *this* fixture, on this machine, at this moment.

    ``synthetic`` is not decoration: the only way to fill a :class:`Benchmark` is
    :func:`benchmark`, which never touches the network, and every public view
    carries :data:`SYNTHETIC_NOTICE` so the number cannot be quoted as the
    throughput of live public proxies.
    """

    fixture: str
    schema: int
    digest: str
    items: int
    find_n: int
    find_what: str
    measured: int
    wall_s: float
    time_to_first_s: float
    time_to_first_pass_s: float | None
    time_to_n_s: float | None
    items_per_s: float
    peak_ram_bytes: int
    ram_delta_bytes: int
    peak_inflight: int
    requests: int
    bytes: int
    workers: int
    state: str
    synthetic: bool = True
    notice: str = SYNTHETIC_NOTICE

    def to_public(self) -> dict:
        return {'fixture': self.fixture, 'schema': self.schema, 'digest': self.digest, 'items': self.items,
                'find_n': self.find_n, 'find_what': self.find_what, 'measured': self.measured,
                'wall_s': round(self.wall_s, 4), 'time_to_first_s': round(self.time_to_first_s, 4),
                'time_to_first_pass_s': (None if self.time_to_first_pass_s is None
                                         else round(self.time_to_first_pass_s, 4)),
                'time_to_n_s': None if self.time_to_n_s is None else round(self.time_to_n_s, 4),
                'items_per_s': round(self.items_per_s, 2), 'peak_ram_bytes': self.peak_ram_bytes,
                'ram_delta_bytes': self.ram_delta_bytes, 'peak_inflight': self.peak_inflight,
                'requests': self.requests, 'bytes': self.bytes, 'workers': self.workers,
                'state': self.state, 'synthetic': self.synthetic, 'notice': self.notice}


def fixture_source(source_id: str, endpoints: Sequence[str], *, chunk: int = 64) -> SourceSpec:
    """A source that yields its corpus in bounded chunks, with no I/O at all."""
    body = ('\n'.join(endpoints) + '\n').encode('utf-8')

    async def fetch() -> AsyncIterator[bytes]:
        for start in range(0, len(body), chunk):
            yield body[start:start + chunk]

    return SourceSpec(source_id=source_id, fetch=fetch)


def fixture_runner(*, ok_every: int = 1, latency_s: float = 0.0, body_bytes: int = 1024) -> tuple[Runner, list]:
    """A local stub with the runner contract.

    It never opens a socket, and it reports the requests and bytes it is charged
    for, so the budgets stay honest instead of being bypassed by the fixture.
    """
    calls: list[str] = []

    async def runner(item: Item, *, stage: str, limit: StageLimit) -> StageOutcome:
        calls.append(item.endpoint)
        if limit.remaining_s is not None and limit.remaining_s <= 0:
            return StageOutcome(stage, False, code=DEADLINE_EXCEEDED, failed_stage='target')
        if latency_s > 0:
            await asyncio.sleep(latency_s)
        good = (len(calls) % ok_every) == 0
        return StageOutcome(kind=stage, ok=good, code=None if good else 'UNREACHABLE',
                            failed_stage=None if good else 'tcp', latency_ms=latency_s * 1000.0,
                            bytes=body_bytes, requests=1,
                            exit_ip=f'203.0.113.{len(calls) % 254 + 1}' if good else None)

    return runner, calls


def _ram_measurement(enabled: bool, block):
    """Run ``block`` and report (memory before, peak memory) of its allocations.

    Tracing is started and stopped here, so this helper owns the counters for
    the duration of the block and must not be nested inside another measurement.
    ``tracemalloc.is_running`` is missing on some builds of this interpreter, so
    nothing depends on it.  A build with no working ``tracemalloc`` at all
    reports zeros rather than raising: a benchmark that cannot see its own memory
    is no reason to fail a run, but it must not report a number it did not
    measure either.
    """
    if not enabled:
        block()
        return 0, 0
    try:
        tracemalloc.start()
    except (RuntimeError, ValueError):  # pragma: no cover - build without tracemalloc
        block()
        return 0, 0
    try:
        before = tracemalloc.get_traced_memory()[0]
        block()
        return before, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def benchmark(*, items: int = 2000, find_n: int = 20, what: str = 'exit', latency_s: float = 0.0,
              ok_every: int = 4, measure_ram: bool = True, max_queue_items: int = 128) -> Benchmark:
    """Time-to-first, time-to-N and RAM of the chain on the agreed fixture.

    Everything is local and deterministic: the corpus is
    :func:`synthetic_endpoints`, the measurement is :func:`fixture_runner`, and
    no clock, socket, DNS or third-party service is involved.  Absolute numbers
    are machine dependent; the reproducible parts are ``digest`` (the corpus),
    ``state`` (what the chain decided) and the RAM ceiling, which follows the
    budget rather than the corpus size.  Call it from synchronous code: it
    owns its own event loop.
    """
    from .pipeline import SystemClock, fixture_runner, fixture_source, run_pipeline, synthetic_endpoints

    endpoints = synthetic_endpoints(items)
    clock = SystemClock()
    cheap, cheap_calls = fixture_runner(ok_every=ok_every, latency_s=latency_s)
    basic, _ = fixture_runner(ok_every=ok_every, latency_s=latency_s)
    expensive, _ = fixture_runner(ok_every=1, latency_s=latency_s)
    config = PipelineConfig(
        sources=(fixture_source('fixture', endpoints),),
        budgets=Budgets(max_queue_items=max_queue_items, max_results_pending=max_queue_items,
                        max_requests=None, max_bytes=None),
        find=FindPolicy(n=find_n, what=what),
        runners=Runners(cheap=cheap, basic=basic, expensive=expensive),
        expensive_policy=EXPENSIVE_UNTIL_N, normalize=fixture_normalize, on_result=None)
    holder: dict[str, Any] = {}
    before, peak = _ram_measurement(
        measure_ram, lambda: holder.setdefault('result', asyncio.run(run_pipeline(config, clock=clock))))
    result = holder['result']
    return Benchmark(
        fixture=BENCHMARK_FIXTURE, schema=BENCHMARK_SCHEMA, digest=fixture_digest(endpoints), items=items,
        find_n=find_n, find_what=what, measured=result.metrics.measured, wall_s=result.metrics.wall_s,
        time_to_first_s=result.metrics.time_to_first_s or 0.0,
        time_to_first_pass_s=result.metrics.time_to_first_pass_s, time_to_n_s=result.metrics.time_to_n_s,
        items_per_s=result.metrics.items_per_s, peak_ram_bytes=peak, ram_delta_bytes=max(0, peak - before),
        peak_inflight=result.metrics.peak_inflight, requests=result.counters.requests,
        bytes=result.counters.bytes, workers=result.metrics.workers, state=result.state)
