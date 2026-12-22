"""Resource budgets, request accounting and concurrency limits for the pipeline."""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import math
from collections import deque
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from .pipeline_contract import (
    E_LIMIT_BUDGET, E_VALIDATION_FIELD, DEADLINE_EXCEEDED, DEFAULT_MAX_LINE_BYTES, ValidationError,
    MeasurementDeferred, BudgetExhausted, TargetBudgetExhausted, PipelineClock, SystemClock,
    StageOutcome,
)


# --------------------------------------------------------------------------
# budgets
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Budgets:
    """Every ceiling and total of a run, in one place with its unit."""

    # ceilings — hitting them blocks, it never ends the run
    max_inflight: int = 64
    max_open_fds: int = 256
    fds_per_request: int = 3
    max_ram_bytes: int = 64 * 1024 * 1024
    ram_per_inflight_bytes: int = 256 * 1024
    max_queue_items: int = 128
    #: TCP connects of the cheap stage beside the ``max_inflight`` checks.  A
    #: connect holds one descriptor and no body, and most public addresses only
    #: ever cost its timeout.  0 keeps the cheap stage inside ``max_inflight``.
    cheap_inflight: int = 0
    max_results_pending: int = 64
    max_line_bytes: int = DEFAULT_MAX_LINE_BYTES
    # totals — hitting them ends the run with state='budget'
    max_requests: int | None = 200_000
    max_bytes: int | None = 512 * 1024 * 1024
    max_source_bytes: int | None = 32 * 1024 * 1024
    max_items: int | None = None
    max_cpu_seconds: float | None = None
    deadline_s: float | None = None
    max_stored_results: int = 4096

    def __post_init__(self):
        for name in ('max_inflight', 'max_open_fds', 'fds_per_request', 'max_queue_items',
                     'max_results_pending', 'max_line_bytes', 'max_stored_results'):
            self._int(name, getattr(self, name), 1)
        self._int('cheap_inflight', self.cheap_inflight, 0)
        for name in ('max_requests', 'max_bytes', 'max_source_bytes', 'max_items'):
            value = getattr(self, name)
            if value is not None:
                self._int(name, value, 0)
        for name in ('max_ram_bytes', 'ram_per_inflight_bytes'):
            self._int(name, getattr(self, name), 1)
        for name in ('max_cpu_seconds', 'deadline_s'):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)
                                      or not math.isfinite(value) or value <= 0):
                raise ValidationError(E_VALIDATION_FIELD,
                                      f'budgets.{name}: ожидается число > 0 или None, получено {value!r}.')
        if self.fd_ceiling < 1 or self.ram_ceiling < 1:
            raise ValidationError(E_VALIDATION_FIELD,
                                  'Бюджеты FD и RAM не оставляют ни одного слота: увеличьте max_open_fds '
                                  'или max_ram_bytes либо уменьшите fds_per_request / ram_per_inflight_bytes.')

    @staticmethod
    def _int(name: str, value: Any, low: int) -> None:
        if not isinstance(value, int) or isinstance(value, bool) or value < low:
            raise ValidationError(E_VALIDATION_FIELD,
                                  f'budgets.{name}: ожидается целое >= {low}, получено {value!r}.')

    @property
    def fd_ceiling(self) -> int:
        """How many in-flight probes the file-descriptor budget allows."""
        return self.max_open_fds // self.fds_per_request

    @property
    def ram_ceiling(self) -> int:
        """How many in-flight probes the RAM budget allows."""
        return self.max_ram_bytes // self.ram_per_inflight_bytes

    def worker_ceiling(self) -> int:
        """The worker count, derived — never configured directly."""
        return max(1, min(self.max_inflight, self.fd_ceiling, self.ram_ceiling))

    def to_public(self) -> dict:
        return {
            'max_inflight': self.max_inflight, 'max_open_fds': self.max_open_fds,
            'fds_per_request': self.fds_per_request, 'max_ram_bytes': self.max_ram_bytes,
            'ram_per_inflight_bytes': self.ram_per_inflight_bytes, 'fd_ceiling': self.fd_ceiling,
            'ram_ceiling': self.ram_ceiling, 'worker_ceiling': self.worker_ceiling(),
            'max_queue_items': self.max_queue_items, 'cheap_inflight': self.cheap_inflight,
            'max_line_bytes': self.max_line_bytes,
            'max_requests': self.max_requests, 'max_bytes': self.max_bytes,
            'max_source_bytes': self.max_source_bytes, 'max_items': self.max_items,
            'max_cpu_seconds': self.max_cpu_seconds, 'deadline_s': self.deadline_s,
        }


@dataclass(frozen=True)
class TargetPolicy:
    """One target's own limits, so a single slow target cannot eat the job."""

    target_id: str
    max_inflight: int = 4
    max_requests: int | None = None

    def __post_init__(self):
        if not isinstance(self.target_id, str) or not self.target_id:
            raise ValidationError(E_VALIDATION_FIELD, 'TargetPolicy.target_id: непустая строка.')
        if not isinstance(self.max_inflight, int) or isinstance(self.max_inflight, bool) or self.max_inflight < 1:
            raise ValidationError(E_VALIDATION_FIELD, 'TargetPolicy.max_inflight: целое >= 1.')
        if self.max_requests is not None and (not isinstance(self.max_requests, int)
                                              or isinstance(self.max_requests, bool)
                                              or self.max_requests < 0):
            raise ValidationError(E_VALIDATION_FIELD, 'TargetPolicy.max_requests: целое >= 0 или None.')


@dataclass(frozen=True)
class Limits:
    """Per-host and per-target limits; everything not named here is global."""

    max_per_host: int = 1
    min_host_interval_s: float = 0.0
    targets: tuple[TargetPolicy, ...] = ()

    def __post_init__(self):
        if not isinstance(self.max_per_host, int) or isinstance(self.max_per_host, bool) or self.max_per_host < 1:
            raise ValidationError(E_VALIDATION_FIELD, 'limits.max_per_host: целое >= 1.')
        if (not isinstance(self.min_host_interval_s, (int, float)) or isinstance(self.min_host_interval_s, bool)
                or not math.isfinite(self.min_host_interval_s) or self.min_host_interval_s < 0):
            raise ValidationError(E_VALIDATION_FIELD, 'limits.min_host_interval_s: число >= 0.')
        seen = set()
        for policy in self.targets:
            if policy.target_id in seen:
                raise ValidationError(E_VALIDATION_FIELD,
                                      f'limits.targets: повторяется target_id={policy.target_id!r}.')
            seen.add(policy.target_id)

    def to_public(self) -> dict:
        return {'max_per_host': self.max_per_host, 'min_host_interval_s': self.min_host_interval_s,
                'targets': [{'target_id': item.target_id, 'max_inflight': item.max_inflight,
                             'max_requests': item.max_requests} for item in self.targets]}


# --------------------------------------------------------------------------
# resource governance
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ResourceSnapshot:
    """What was reserved at the peak, and what was spent in total."""

    inflight: int = 0
    peak_inflight: int = 0
    peak_fds: int = 0
    peak_ram_bytes: int = 0
    requests: int = 0
    bytes: int = 0
    cpu_s: float = 0.0
    blocked_waits: int = 0
    peak_requests: int = 0
    active_requests: int = 0

    def to_public(self) -> dict:
        return {'inflight': self.inflight, 'peak_inflight': self.peak_inflight, 'peak_fds': self.peak_fds,
                'peak_ram_bytes': self.peak_ram_bytes, 'requests': self.requests, 'bytes': self.bytes,
                'cpu_s': round(self.cpu_s, 3), 'blocked_waits': self.blocked_waits,
                'peak_requests': self.peak_requests, 'active_requests': self.active_requests}


@dataclass(frozen=True)
class Reservation:
    """What one in-flight measurement holds for as long as it runs.

    A total is *reserved before* the work and the real cost is charged in its
    place afterwards, which is what makes ``max_requests`` a bound instead of a
    description: charging only what a finished stage reported let N concurrent
    stages each pass the check and then overshoot a budget of N by a factor of
    N.  A measurement that reports no request is charged no request, because
    its reservation is given back first.
    """

    fds: int = 0
    ram: int = 0
    requests: int = 0
    bytes: int = 0


class ResourceGate:
    """Admission control for the measurement half, in resource units.

    :meth:`acquire` blocks while a *ceiling* (adaptive concurrency, fds, RAM) is
    full; :meth:`check_totals` ends the run when a *total* (requests, bytes, CPU,
    deadline) is spent.  The two are deliberately different — a run that is
    merely waiting must never be reported as out of budget.
    """

    def __init__(self, budgets: Budgets, clock: PipelineClock, *, limit_provider=None,
                 deadline: float | None = None):
        self.budgets = budgets
        self.clock = clock
        self.deadline = deadline
        self._limit_provider = limit_provider or (lambda: budgets.max_inflight)
        self._cond = asyncio.Condition()
        self._inflight = 0
        self._fds = 0
        self._ram = 0
        self._peak_inflight = 0
        self._peak_fds = 0
        self._peak_ram = 0
        self._requests = 0
        self._bytes = 0
        self._reserved_bytes = 0
        self._active_requests = 0
        self._peak_requests = 0
        self._blocked_waits = 0
        self._cpu_start = clock.cpu()

    # -- totals -------------------------------------------------------------

    @property
    def cpu_s(self) -> float:
        return self.clock.cpu() - self._cpu_start

    @property
    def requests(self) -> int:
        return self._requests

    @property
    def bytes(self) -> int:
        return self._bytes

    def check_totals(self) -> None:
        """Raise :class:`BudgetExhausted` when a total budget is spent.

        The totals include what is *reserved* by stages that are running, so a
        caller that is refused here is refused against the whole run's spending
        and not only against the part that has already finished.
        """
        budgets = self.budgets
        if budgets.max_requests is not None and self._requests >= budgets.max_requests:
            raise BudgetExhausted(E_LIMIT_BUDGET,
                                  f'Лимит запросов исчерпан: {self._requests} из {budgets.max_requests}.')
        if budgets.max_bytes is not None and self._bytes >= budgets.max_bytes:
            raise BudgetExhausted(E_LIMIT_BUDGET,
                                  f'Лимит байтов исчерпан: {self._bytes} из {budgets.max_bytes}.')
        if budgets.max_cpu_seconds is not None and self.cpu_s >= budgets.max_cpu_seconds:
            raise BudgetExhausted(E_LIMIT_BUDGET,
                                  f'Лимит CPU исчерпан: {self.cpu_s:.2f} с из {budgets.max_cpu_seconds:g} с.')
        if self.deadline is not None and self.clock.monotonic() >= self.deadline:
            raise BudgetExhausted(DEADLINE_EXCEEDED, 'Общий срок задания исчерпан.')

    def _check_affordable(self, reservation: Reservation) -> None:
        """Whether a *single* reservation still fits inside the totals.

        A ceiling that does not fit is waited for, because a running stage will
        give it back.  A total that does not fit is not waited for: waiting
        would be waiting for money that will never arrive, so the caller is
        refused now.
        """
        budgets = self.budgets
        if budgets.max_requests is not None and self._requests + reservation.requests > budgets.max_requests:
            raise BudgetExhausted(E_LIMIT_BUDGET,
                                  f'Лимит запросов исчерпан: {self._requests} из {budgets.max_requests}.')
        if budgets.max_bytes is not None and self._bytes + reservation.bytes > budgets.max_bytes:
            raise BudgetExhausted(E_LIMIT_BUDGET,
                                  f'Лимит байтов исчерпан: {self._bytes} из {budgets.max_bytes}.')

    def remaining_requests(self) -> int | None:
        if self.budgets.max_requests is None:
            return None
        return max(0, self.budgets.max_requests - self._requests)

    def remaining_bytes(self) -> int | None:
        if self.budgets.max_bytes is None:
            return None
        return max(0, self.budgets.max_bytes - self._bytes)

    def remaining_s(self) -> float | None:
        if self.deadline is None:
            return None
        return max(0.0, self.deadline - self.clock.monotonic())

    # -- reservations -------------------------------------------------------

    def _limit(self) -> int:
        """The in-flight ceiling right now: the adaptive limit, never above
        the budget's own."""
        return max(1, min(int(self._limit_provider()), self.budgets.max_inflight))

    def _try_reserve(self, reservation: Reservation) -> bool:
        """Claim a free slot without waiting. Call only under the gate condition."""
        if (self._inflight >= self._limit()
                or self._fds + reservation.fds > self.budgets.max_open_fds
                or self._ram + reservation.ram > self.budgets.max_ram_bytes):
            return False
        self._inflight += 1
        self._fds += reservation.fds
        self._ram += reservation.ram
        self._requests += reservation.requests
        self._bytes += reservation.bytes
        self._peak_inflight = max(self._peak_inflight, self._inflight)
        self._peak_fds = max(self._peak_fds, self._fds)
        self._peak_ram = max(self._peak_ram, self._ram)
        return True

    async def acquire(self, *, fds: int = 1, ram: int = 0, requests: int = 0,
                      bytes: int = 0) -> Reservation:
        """Reserve one in-flight slot plus its fds, RAM and request cost.

        Blocks while a *ceiling* is full and refuses outright when a *total* no
        longer has room for one more stage.  The returned :class:`Reservation` is
        what :meth:`release` takes back, so the real cost replaces the estimate.
        """
        self.check_totals()
        reservation = Reservation(max(0, int(fds)), max(0, int(ram)),
                                  max(0, int(requests)), max(0, int(bytes)))
        self._check_affordable(reservation)
        waited = False
        async with self._cond:
            while True:
                self.check_totals()
                self._check_affordable(reservation)
                if self._try_reserve(reservation):
                    break
                if not waited:
                    waited = True
                    self._blocked_waits += 1
                await self._cond.wait()
        return reservation

    async def release(self, reservation: Reservation | None = None, *, fds: int = 1, ram: int = 0,
                      requests: int = 0, bytes: int = 0) -> None:
        """Give the slot back and charge what the measurement actually spent.

        A reservation is settled first and the real cost charged in its place,
        so a stage that reported nothing is charged nothing and a stage that
        reported three requests is charged three and not four.
        """
        async with self._cond:
            if reservation is not None:
                fds, ram = reservation.fds, reservation.ram
                self._requests -= reservation.requests
                self._bytes -= reservation.bytes
            self._inflight = max(0, self._inflight - 1)
            self._fds = max(0, self._fds - fds)
            self._ram = max(0, self._ram - ram)
            self._requests += max(0, int(requests))
            self._bytes += max(0, int(bytes))
            self._cond.notify_all()

    def note_queue(self, size: int, high_water: int) -> int:
        return high_water if size <= high_water else size

    def snapshot(self) -> ResourceSnapshot:
        return ResourceSnapshot(inflight=self._inflight, peak_inflight=self._peak_inflight,
                               peak_fds=self._peak_fds, peak_ram_bytes=self._peak_ram,
                               requests=self._requests, bytes=self._bytes, cpu_s=self.cpu_s,
                               blocked_waits=self._blocked_waits, peak_requests=self._peak_requests,
                               active_requests=self._active_requests)


CURRENT_REQUEST_BUDGET = contextvars.ContextVar('scan_request_budget', default=None)


class RequestBudget:
    """A stage's actual I/O, sharing atomic request/byte reservations with peers.

    Entering replaces the stage's estimate with per-request accounting. Unused
    byte reservations are returned; callers waiting for them are not out of
    budget until the bytes have actually been consumed.
    """

    def __init__(self, gate: ResourceGate, reservation: Reservation, *,
                 target_policy: TargetPolicy | None = None, target_used: dict[str, int] | None = None,
                 hosts: HostLimiter | None = None, host: str | None = None):
        self.gate = gate
        self.hosts = hosts
        self.host = host
        self.reservation = reservation
        self.target_policy = target_policy
        self.target_used = target_used if target_used is not None else {}
        self.active = False
        self.requests = 0
        self.bytes = 0
        self.exhausted: BudgetExhausted | MeasurementDeferred | None = None
        self.before_request: Callable[[], None] | None = None

    def __enter__(self):
        if not self.active:
            self.gate._requests -= self.reservation.requests
            self.active = True
        self._token = CURRENT_REQUEST_BUDGET.set(self)
        return self

    def __exit__(self, *_):
        CURRENT_REQUEST_BUDGET.reset(self._token)

    def check(self):
        if self.exhausted is not None:
            raise self.exhausted

    @contextlib.asynccontextmanager
    async def target_slots(self, count: int, body_limit: int):
        """Borrow idle capacity for a single endpoint's independent targets.

        The parent already holds one slot. Never wait for another one while
        holding it: the rest of the workers could be doing the same thing.
        Actual request and byte charges stay at the transport boundary.
        """
        gate, hosts = self.gate, self.hosts
        if count <= 1 or hosts is None or self.host is None or hosts.min_interval_s:
            yield 1
            return
        extra = Reservation(fds=self.reservation.fds, ram=self.reservation.ram)
        borrowed = 0
        try:
            async with gate._cond:
                available = gate.remaining_requests()
                if available is not None:
                    count = min(count, available)
                remaining = gate.remaining_bytes()
                if remaining is not None:
                    count = min(count, (remaining - gate._reserved_bytes) // max(1, body_limit))
                while borrowed + 1 < count and hosts.free_now(self.host):
                    if not gate._try_reserve(extra):
                        break
                    # No await between testing and taking the host slot.
                    hosts.try_acquire(self.host)
                    borrowed += 1
            yield borrowed + 1
        finally:
            for _ in range(borrowed):
                await gate.release(extra)
                await hosts.release(self.host)

    def check_available(self) -> None:
        """Check total limits without spending a request or reserving any bytes."""
        try:
            self.check()
            if self.before_request is not None:
                self.before_request()
            self.gate.check_totals()
            policy = self.target_policy
            if (policy is not None and self.requests and policy.max_requests is not None
                    and self.target_used.get(policy.target_id, 0) >= policy.max_requests):
                raise TargetBudgetExhausted(E_LIMIT_BUDGET, f'Лимит запросов цели {policy.target_id!r} исчерпан.')
        except (BudgetExhausted, MeasurementDeferred) as exc:
            # Some adapters translate transport errors into a result. Keep
            # the interruption visible to the stage too.
            self.exhausted = exc
            raise

    async def reserve(self, max_bytes: int) -> Reservation:
        gate = self.gate
        async with gate._cond:
            while True:
                # Recheck under the reservation lock after any wait for
                # pacing or for other responses to return unused bytes.
                self.check_available()
                available = gate.remaining_bytes()
                if available is not None:
                    available -= gate._reserved_bytes
                    if available <= 0:
                        await gate._cond.wait()
                        continue
                cap = max(0, int(max_bytes))
                if available is not None:
                    cap = min(cap, available)
                policy = self.target_policy
                if policy is not None and self.requests:
                    used = self.target_used.get(policy.target_id, 0)
                    self.target_used[policy.target_id] = used + 1
                gate._requests += 1
                gate._reserved_bytes += cap
                # Count only actual transport admissions. Worker slots may
                # also be occupied by checks waiting for pacing or bytes.
                gate._active_requests += 1
                gate._peak_requests = max(gate._peak_requests, gate._active_requests)
                self.requests += 1
                return Reservation(requests=1, bytes=cap)

    async def settle(self, reservation: Reservation, consumed: int) -> None:
        async with self.gate._cond:
            self.gate._reserved_bytes -= reservation.bytes
            self.gate._active_requests -= 1
            self.gate._bytes += consumed
            self.bytes += consumed
            self.gate._cond.notify_all()


@dataclass(frozen=True)
class ConcurrencySample:
    limit: int
    window: int
    success_rate: float | None
    mean_latency_s: float | None
    increases: int
    decreases: int

    def to_public(self) -> dict:
        return {'limit': self.limit, 'window': self.window,
                'success_rate': None if self.success_rate is None else round(self.success_rate, 3),
                'mean_latency_s': None if self.mean_latency_s is None else round(self.mean_latency_s, 4),
                'increases': self.increases, 'decreases': self.decreases}


class AdaptiveConcurrency:
    """AIMD on a success-rate window, clamped to its own bounds.

    The value it returns is an upper bound the :class:`ResourceGate` waits on,
    and the fds/RAM budgets are applied on top of it, so raising ``maximum``
    cannot escape the resource budgets.
    """

    def __init__(self, *, minimum: int = 1, maximum: int = 64, target_success: float = 0.8,
                 window: int = 16, increase: int = 2, decrease_factor: float = 0.5):
        for name, value, low in (('minimum', minimum, 1), ('maximum', maximum, 1),
                                 ('window', window, 1), ('increase', increase, 1)):
            if not isinstance(value, int) or isinstance(value, bool) or value < low:
                raise ValidationError(E_VALIDATION_FIELD,
                                      f'AdaptiveConcurrency.{name}: целое >= {low}, получено {value!r}.')
        if maximum < minimum:
            raise ValidationError(E_VALIDATION_FIELD, 'AdaptiveConcurrency.maximum меньше minimum.')
        if not 0.0 < target_success <= 1.0:
            raise ValidationError(E_VALIDATION_FIELD, 'AdaptiveConcurrency.target_success: доля в (0, 1].')
        if not 0.0 < decrease_factor < 1.0:
            raise ValidationError(E_VALIDATION_FIELD, 'AdaptiveConcurrency.decrease_factor: доля в (0, 1).')
        self.minimum = minimum
        self.maximum = maximum
        self.target_success = float(target_success)
        self.window = window
        self.increase = increase
        self.decrease_factor = float(decrease_factor)
        self._limit = max(minimum, min(maximum, window))
        self._results: deque[bool] = deque(maxlen=window)
        self._latencies: deque[float] = deque(maxlen=window)
        self._increases = 0
        self._decreases = 0

    @property
    def limit(self) -> int:
        return self._limit

    def observe(self, ok: bool, latency_s: float | None = None) -> bool:
        """Feed one finished measurement.  Returns True when the limit moved."""
        self._results.append(bool(ok))
        if latency_s is not None:
            self._latencies.append(float(latency_s))
        if len(self._results) < self.window:
            return False
        success = sum(1 for item in self._results if item) / len(self._results)
        before = self._limit
        if success >= self.target_success:
            self._limit = min(self.maximum, self._limit + self.increase)
            if self._limit != before:
                self._increases += 1
        elif success < self.target_success * 0.5:
            self._limit = max(self.minimum, int(self._limit * self.decrease_factor))
            if self._limit != before:
                self._decreases += 1
        return self._limit != before

    def observe_outcome(self, outcome: 'StageOutcome') -> bool:
        """Feed one stage outcome; a subclass decides what counts as overload."""
        return self.observe(outcome.ok, outcome.latency_s)

    def snapshot(self) -> ConcurrencySample:
        success = sum(1 for item in self._results if item) / len(self._results) if self._results else None
        latency = sum(self._latencies) / len(self._latencies) if self._latencies else None
        return ConcurrencySample(limit=self._limit, window=len(self._results), success_rate=success,
                                 mean_latency_s=latency, increases=self._increases, decreases=self._decreases)


class HostLimiter:
    """At most ``max_per_host`` measurements per host address, plus an optional
    minimum interval between two measurements of the same host."""

    def __init__(self, *, max_per_host: int = 1, min_interval_s: float = 0.0,
                 clock: PipelineClock | None = None):
        self.max_per_host = max(1, int(max_per_host))
        #: Further ports of a host allowed beside it once every host had its turn.
        self.more_ports = 0
        self.min_interval_s = float(min_interval_s)
        self.clock = clock or SystemClock()
        self._cond = asyncio.Condition()
        self._busy: dict[str, int] = {}
        self._waiting: dict[str, int] = {}
        self._last: dict[str, float] = {}
        self.waits = 0

    def free_now(self, host: str) -> bool:
        # A nonzero pause starts at completion, so this host cannot overlap
        # with itself even if the caller also allows multiple host slots.
        if self.min_interval_s <= 0:
            return self._busy.get(host, 0) < self.max_per_host + self.more_ports
        last = self._last.get(host)
        return not self.held(host) and (last is None or self.clock.monotonic() >= last + self.min_interval_s)

    def held(self, host: str) -> bool:
        """Whether a measurement of ``host`` is in flight right now."""
        return self._busy.get(host, 0) > 0

    def has_worker(self, host: str) -> bool:
        """A worker measuring this host or waiting out its pause can drain its queue."""
        return self.held(host) or host in self._waiting

    def try_acquire(self, host: str) -> bool:
        """Take a slot without waiting; False when the host is not free now."""
        if not self.free_now(host):
            return False
        self._busy[host] = self._busy.get(host, 0) + 1
        return True

    async def acquire(self, host: str, *, wait_interval: Callable[[float], Awaitable] = asyncio.sleep) -> None:
        if self.try_acquire(host):
            return
        self.waits += 1
        if not self._waiting:
            # Conditions bind to the loop on first wait. Keep host history
            # across restarts, sharing a condition only among live waiters.
            self._cond = asyncio.Condition()
        self._waiting[host] = self._waiting.get(host, 0) + 1
        try:
            while True:
                async with self._cond:
                    if self.try_acquire(host):
                        return
                    if self.held(host):
                        await self._cond.wait()
                        continue
                    # The last release has already happened. No future release
                    # is guaranteed to wake us when the pause expires.
                    delay = self._last[host] + self.min_interval_s - self.clock.monotonic()
                if delay > 0:
                    await wait_interval(delay)
        finally:
            self._waiting[host] -= 1
            if not self._waiting[host]:
                del self._waiting[host]

    async def release(self, host: str) -> None:
        async with self._cond:
            remaining = self._busy.get(host, 0) - 1
            if remaining > 0:
                self._busy[host] = remaining
            else:
                # The default path needs only active hosts, even for long lists.
                self._busy.pop(host, None)
                if self.min_interval_s > 0:
                    self._last[host] = self.clock.monotonic()
            self._cond.notify_all()
