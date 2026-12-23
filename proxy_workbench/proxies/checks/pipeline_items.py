"""Prior measurements, pipeline items, find progress and run results."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable

from .pipeline_contract import (
    FIND_BY, COUNT_FIELD, RUN_STATES, ITEM_STATES, E_VALIDATION_FIELD, ValidationError,
    StageOutcome,
)
from .pipeline_limits import ResourceSnapshot, RequestBudget


# --------------------------------------------------------------------------
# prior known-good, corrected for age
# --------------------------------------------------------------------------

AGE_HALFLIFE_S = 900.0


def decay_weight(value: float, age_s: float, *, halflife_s: float = AGE_HALFLIFE_S) -> float:
    """Half-life decay of a prior value.

    Age is clamped at zero, so a prior stamped in the future (a clock anomaly,
    the case ``core.time_state_of`` reports as ``time_future``) is ordered as
    brand new rather than promoted above a fresh one.
    """
    if not isinstance(halflife_s, (int, float)) or isinstance(halflife_s, bool) or halflife_s <= 0:
        raise ValidationError(E_VALIDATION_FIELD, 'halflife_s: конечное число > 0.')
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise ValidationError(E_VALIDATION_FIELD, f'decay_weight.value: конечное число, получено {value!r}.')
    if not isinstance(age_s, (int, float)) or isinstance(age_s, bool) or not math.isfinite(age_s):
        raise ValidationError(E_VALIDATION_FIELD, f'decay_weight.age_s: конечное число, получено {age_s!r}.')
    return float(value) * 2.0 ** (-max(0.0, float(age_s)) / float(halflife_s))


@dataclass(frozen=True)
class PriorItem:
    """One previously measured endpoint, with the time it was measured."""

    endpoint: str
    checked_at: float
    value: float = 1.0
    exit_ip: str | None = None
    valid_until: float | None = None

    def age(self, now: float) -> float:
        return float(now) - float(self.checked_at)

    def weight(self, now: float, *, halflife_s: float = AGE_HALFLIFE_S) -> float:
        return decay_weight(self.value, self.age(now), halflife_s=halflife_s)


class PriorIndex:
    """Known-good endpoints ordered by their age-corrected weight.

    A prior is *carried* while it is fresh (``age <= max_age_s``) and re-probed
    the moment it is not.  Carry is a decision about the queue, never about
    freshness: a carried result still carries its ``checked_at`` and
    ``age_seconds`` so ``core.admit`` can judge it, and a decayed value is
    reported as decayed.
    """

    def __init__(self, entries: Iterable[PriorItem] = (), *, now: float, max_age_s: float,
                 halflife_s: float = AGE_HALFLIFE_S):
        for name, value in (('now', now), ('max_age_s', max_age_s), ('halflife_s', halflife_s)):
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                raise ValidationError(E_VALIDATION_FIELD, f'PriorIndex.{name}: конечное число.')
        if max_age_s < 0 or halflife_s <= 0:
            raise ValidationError(E_VALIDATION_FIELD, 'PriorIndex.max_age_s >= 0 и halflife_s > 0.')
        self.now = float(now)
        self.max_age_s = float(max_age_s)
        self.halflife_s = float(halflife_s)
        self._by_endpoint: dict[str, PriorItem] = {}
        self._future: set[str] = set()
        for entry in entries:
            known = self._by_endpoint.get(entry.endpoint)
            if known is not None and float(entry.checked_at) < float(known.checked_at):
                # A stale copy of a known-good endpoint must not demote it.
                continue
            self._by_endpoint[entry.endpoint] = entry
            if float(entry.checked_at) > self.now:
                self._future.add(entry.endpoint)

    def __len__(self) -> int:
        return len(self._by_endpoint)

    def __contains__(self, endpoint: str) -> bool:
        return endpoint in self._by_endpoint

    def get(self, endpoint: str) -> PriorItem | None:
        return self._by_endpoint.get(endpoint)

    def age(self, endpoint: str) -> float | None:
        entry = self._by_endpoint.get(endpoint)
        return None if entry is None else entry.age(self.now)

    def weight(self, endpoint: str) -> float:
        entry = self._by_endpoint.get(endpoint)
        return 0.0 if entry is None else entry.weight(self.now, halflife_s=self.halflife_s)

    def is_fresh(self, endpoint: str, *, now: float | None = None) -> bool:
        entry = self._by_endpoint.get(endpoint)
        at = self.now if now is None else now
        return (entry is not None and endpoint not in self._future
                and 0 <= entry.age(at) <= self.max_age_s
                and (entry.valid_until is None or at < entry.valid_until))

    @property
    def future_endpoints(self) -> tuple[str, ...]:
        """Priors stamped in the future — a clock anomaly, not a fresh result."""
        return tuple(sorted(self._future))

    def ranked(self) -> tuple[tuple[str, float], ...]:
        """Endpoint and decayed weight, best first, ties broken by name so the
        order is reproducible instead of dependent on dict order."""
        pairs = ((endpoint, self.weight(endpoint)) for endpoint in self._by_endpoint)
        return tuple(sorted(pairs, key=lambda pair: (-pair[1], pair[0])))

    def ranked_endpoints(self) -> tuple[str, ...]:
        return tuple(sorted(self._by_endpoint, key=lambda name: (-self.weight(name), name)))


# --------------------------------------------------------------------------
# items, stages and results
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Item:
    """One canonical endpoint on its way through the chain.

    ``address`` is what the pipeline can count as an IP only when it really is
    one: a hostname endpoint has an address but no IP, and the counters say so
    instead of guessing.
    """

    endpoint: str
    scheme: str
    host: str
    port: int
    address: str
    ip: str | None = None
    source_id: str | None = None
    prior: PriorItem | None = None

    @property
    def key(self) -> str:
        return self.endpoint

    def with_prior(self, prior: PriorItem | None) -> 'Item':
        if prior is None or prior == self.prior:
            return self
        return Item(self.endpoint, self.scheme, self.host, self.port, self.address, self.ip,
                    self.source_id, prior)

    def to_public(self) -> dict:
        return {'endpoint': self.endpoint, 'scheme': self.scheme, 'host': self.host, 'port': self.port,
                'address': self.address, 'ip': self.ip, 'source_id': self.source_id,
                'prior': None if self.prior is None else
                {'checked_at': self.prior.checked_at, 'value': self.prior.value, 'exit_ip': self.prior.exit_ip}}


@dataclass(frozen=True)
class StageLimit:
    """The hard cap handed to a runner.

    The budget is enforced by the thing that spends it, not only observed
    afterwards, so ``max_requests`` and ``remaining_bytes`` are what the runner
    must respect and ``remaining_s`` is the time left before the job's own
    deadline.
    """

    stage: str
    target_id: str | None = None
    max_requests: int = 1
    max_bytes: int = 0
    remaining_requests: int | None = None
    remaining_bytes: int | None = None
    remaining_s: float | None = None
    deadline_s: float | None = None
    budget: RequestBudget | None = field(default=None, repr=False, compare=False)

    def to_public(self) -> dict:
        return {'stage': self.stage, 'target_id': self.target_id, 'max_requests': self.max_requests,
                'max_bytes': self.max_bytes, 'remaining_requests': self.remaining_requests,
                'remaining_bytes': self.remaining_bytes, 'remaining_s': self.remaining_s,
                'deadline_s': self.deadline_s}


@dataclass(frozen=True)
class ItemResult:
    """One endpoint's terminal outcome, delivered the moment it is decided."""

    endpoint: str
    state: str
    ok: bool
    stages: tuple[StageOutcome, ...] = ()
    reason_code: str | None = None
    exit_ip: str | None = None
    address: str | None = None
    carried: bool = False
    age_seconds: float | None = None
    checked_at: float | None = None
    value: float | None = None
    started_at: float = 0.0
    finished_at: float = 0.0
    requests: int = 0
    bytes: int = 0

    def __post_init__(self):
        if self.state not in ITEM_STATES:
            raise ValidationError(E_VALIDATION_FIELD, f'ItemResult.state={self.state!r} не в {ITEM_STATES}.')

    @property
    def duration_s(self) -> float:
        return max(0.0, self.finished_at - self.started_at)

    @property
    def last_latency_s(self) -> float | None:
        for outcome in reversed(self.stages):
            if outcome.latency_s is not None:
                return outcome.latency_s
        return None

    def to_public(self) -> dict:
        return {'endpoint': self.endpoint, 'state': self.state, 'ok': self.ok,
                'reason_code': self.reason_code, 'exit_ip': self.exit_ip, 'address': self.address,
                'carried': self.carried, 'age_seconds': self.age_seconds, 'checked_at': self.checked_at,
                'value': self.value, 'duration_s': round(self.duration_s, 4), 'requests': self.requests,
                'bytes': self.bytes, 'stages': [item.to_public() for item in self.stages]}


@dataclass
class Counters:
    """Every number the run reports, including the three different N.

    ``unique_endpoints`` counts canonical addresses, ``unique_ips`` counts
    distinct IP literals among them, and ``confirmed_exit_ips`` counts exit
    addresses a target actually reported.  The last two are strictly smaller
    than the first, and the pipeline never reports one number for all three.
    """

    # front half
    source_bytes: int = 0
    sources_read: int = 0
    sources_truncated: int = 0
    parsed: int = 0
    normalized: int = 0
    rejected: int = 0
    duplicates: int = 0
    resume_skips: int = 0
    # measurements
    cheap_checked: int = 0
    cheap_passed: int = 0
    basic_checked: int = 0
    basic_passed: int = 0
    expensive_checked: int = 0
    expensive_passed: int = 0
    carried: int = 0
    # the three N
    unique_endpoints: int = 0
    unique_ips: int = 0
    unique_addresses: int = 0
    confirmed_exit_ips: int = 0
    passed_endpoints: int = 0
    passed_unique_ips: int = 0
    passed_exit_ips: int = 0
    # resources
    requests: int = 0
    bytes: int = 0
    cpu_s: float = 0.0
    stage_failures: dict = field(default_factory=dict)

    def to_public(self) -> dict:
        data = {name: getattr(self, name) for name in
                ('source_bytes', 'sources_read', 'sources_truncated', 'parsed', 'normalized', 'rejected',
                 'duplicates', 'resume_skips', 'cheap_checked', 'cheap_passed', 'basic_checked',
                 'basic_passed', 'expensive_checked', 'expensive_passed', 'carried', 'unique_endpoints',
                 'unique_ips', 'unique_addresses', 'confirmed_exit_ips', 'passed_endpoints',
                 'passed_unique_ips', 'passed_exit_ips', 'requests', 'bytes')}
        data['cpu_s'] = round(self.cpu_s, 3)
        data['stage_failures'] = dict(sorted(self.stage_failures.items()))
        return data


@dataclass(frozen=True)
class FindPolicy:
    """When to stop.  ``what`` decides which of the three N is counted."""

    n: int = 0
    what: str = 'exit'

    def __post_init__(self):
        if not isinstance(self.n, int) or isinstance(self.n, bool) or self.n < 0:
            raise ValidationError(E_VALIDATION_FIELD, f'FindPolicy.n: целое >= 0, получено {self.n!r}.')
        if self.what not in FIND_BY:
            raise ValidationError(E_VALIDATION_FIELD,
                                  f'FindPolicy.what={self.what!r}; допустимо {FIND_BY} — N endpoint, '
                                  'N уникальных IP и N подтверждённых exit-IP это разные числа.')

    @property
    def enabled(self) -> bool:
        return self.n > 0

    def to_public(self) -> dict:
        return {'n': self.n, 'what': self.what, 'counted': COUNT_FIELD[self.what] if self.enabled else None}


@dataclass(frozen=True)
class FindProgress:
    """How the N is being satisfied, with all three counts side by side."""

    target: int
    what: str
    met: int
    unique_endpoints: int
    unique_ips: int
    confirmed_exit_ips: int
    satisfied: bool
    complete: bool = True

    @property
    def remaining(self) -> int:
        return max(0, self.target - self.met)

    def to_public(self) -> dict:
        return {'target': self.target, 'what': self.what, 'met': self.met, 'remaining': self.remaining,
                'unique_endpoints': self.unique_endpoints, 'unique_ips': self.unique_ips,
                'confirmed_exit_ips': self.confirmed_exit_ips, 'satisfied': self.satisfied,
                'complete': self.complete}


# --------------------------------------------------------------------------
# metrics and run result
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RunMetrics:
    """Timing and resource facts of one run.

    ``items_per_s`` describes *this run against whatever its runners talk to*.
    It is not a claim about the speed of live public proxies; only the
    :func:`benchmark` helper produces a number with its fixture attached.
    """

    wall_s: float
    time_to_first_s: float | None = None
    time_to_first_pass_s: float | None = None
    time_to_n_s: float | None = None
    measured: int = 0
    workers: int = 0
    peak_inflight: int = 0
    peak_fds: int = 0
    peak_ram_reserved_bytes: int = 0
    queue_high_water: int = 0
    blocked_waits: int = 0
    cpu_s: float = 0.0
    host_waits: int = 0
    concurrency: dict = field(default_factory=dict)

    @property
    def items_per_s(self) -> float:
        return self.measured / self.wall_s if self.wall_s > 0 else 0.0

    def to_public(self) -> dict:
        return {
            'wall_s': round(self.wall_s, 4),
            'time_to_first_s': None if self.time_to_first_s is None else round(self.time_to_first_s, 4),
            'time_to_first_pass_s': (None if self.time_to_first_pass_s is None
                                     else round(self.time_to_first_pass_s, 4)),
            'time_to_n_s': None if self.time_to_n_s is None else round(self.time_to_n_s, 4),
            'measured': self.measured, 'items_per_s': round(self.items_per_s, 3), 'workers': self.workers,
            'peak_inflight': self.peak_inflight, 'peak_fds': self.peak_fds,
            'peak_ram_reserved_bytes': self.peak_ram_reserved_bytes,
            'queue_high_water': self.queue_high_water, 'blocked_waits': self.blocked_waits,
            'cpu_s': round(self.cpu_s, 3), 'host_waits': self.host_waits,
            'concurrency': dict(self.concurrency),
        }


@dataclass(frozen=True)
class RunResult:
    """Everything one call to :meth:`Pipeline.run` decided.

    ``remaining`` is the endpoints this run *committed to but did not measure* —
    admitted to the ledger and never finished.  It is not a work list: a run that
    stopped early never read the rest of the source, so those endpoints are not in
    it. A resume restores unfinished entries from fully read sources and
    rereads incomplete sources. Already measured endpoints encountered during
    rereading are reported as ``resume_skips``.
    """

    state: str
    reason: str
    counters: Counters
    find: FindProgress
    metrics: RunMetrics
    results: tuple[ItemResult, ...] = ()
    #: A bounded sample of the results that passed, at most
    #: ``budgets.max_stored_results`` of them.  How many passed is
    #: ``counters.passed_endpoints``, and how many of the unit the caller asked
    #: for is ``find.met``; neither is a length of a list.
    passed: tuple[ItemResult, ...] = ()
    remaining: tuple[str, ...] = ()
    feed_complete: bool = False
    resources: ResourceSnapshot | None = None

    def __post_init__(self):
        if self.state not in RUN_STATES:
            raise ValidationError(E_VALIDATION_FIELD, f'RunResult.state={self.state!r} не в {RUN_STATES}.')

    @property
    def stopped_early(self) -> bool:
        return self.state in ('want_reached', 'cancelled', 'paused', 'partial')

    def to_public(self) -> dict:
        return {'state': self.state, 'reason': self.reason, 'feed_complete': self.feed_complete,
                'counters': self.counters.to_public(), 'find': self.find.to_public(),
                'metrics': self.metrics.to_public(),
                'resources': None if self.resources is None else self.resources.to_public(),
                'passed': [item.to_public() for item in self.passed],
                'remaining': list(self.remaining)}


# --------------------------------------------------------------------------
# ledger
# --------------------------------------------------------------------------


class Ledger:
    """One canonical endpoint enters the chain once.

    An endpoint is admitted when it is *queued*, not when it is parsed, so an
    item that was not handed to the queue (a paused run, a stopped run) is
    still pending and is measured on the next run.  Because the ledger lives on
    the :class:`Pipeline`, no endpoint is measured twice across pause/resume.
    """

    def __init__(self):
        self.admitted: set[str] = set()
        self.finished: set[str] = set()
        self.released: set[str] = set()
        self.reason_codes: dict[str, str] = {}

    def admit(self, endpoint: str) -> bool:
        if endpoint in self.admitted:
            return False
        self.admitted.add(endpoint)
        self.released.discard(endpoint)
        return True

    def release(self, endpoint: str) -> None:
        """Give an endpoint back: it was dequeued and then skipped because the
        run was stopping, so it was never measured and a resumed run must pick it
        up again."""
        if endpoint in self.admitted:
            self.admitted.discard(endpoint)
            self.released.add(endpoint)

    def finish(self, endpoint: str, reason_code: str | None = None) -> None:
        self.finished.add(endpoint)
        if reason_code:
            self.reason_codes[endpoint] = reason_code

    @property
    def pending(self) -> set[str]:
        """What a resumed run still has to measure."""
        return (self.admitted - self.finished) | (self.released - self.finished)

    def to_public(self) -> dict:
        return {'admitted': len(self.admitted), 'finished': len(self.finished),
                'released': len(self.released), 'pending': len(self.pending)}
