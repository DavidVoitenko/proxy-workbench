"""Traffic classes, budget reservations, counters and calendar resets."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Mapping, Optional

from .schedule_messages import REASON_STAGE_NOT_ALLOWED, ScheduleError, message
from .schedule_windows import _tz, dst_gap_transition, local_instants

#: Workbench-side payload classes. They share one budget and never mix with relay traffic.
PROBE = 'probe'
SOURCE = 'source'
RETRY = 'retry'
JUDGE = 'judge'
SPEEDTEST = 'speedtest'
#: Client traffic through the gateway. Counted apart, never charged to a workbench budget.
RELAY = 'relay'

WORKBENCH_CLASSES = (PROBE, SOURCE, RETRY, JUDGE, SPEEDTEST)
CHEAP_CLASSES = (PROBE, SOURCE, RETRY)
ALL_CLASSES = WORKBENCH_CLASSES + (RELAY,)

MIB = 1024 * 1024

RESET_NONE = 'none'
RESET_HOURLY = 'hourly'
RESET_DAILY = 'daily'
RESET_MONTHLY = 'monthly'
RESET_RULES = (RESET_NONE, RESET_HOURLY, RESET_DAILY, RESET_MONTHLY)


@dataclass(frozen=True)
class Budgets:
    """Hard limits for workbench traffic. `None` means no limit on that axis."""

    requests: Optional[int] = None
    bytes: Optional[int] = None
    seconds: Optional[float] = None
    concurrency: Optional[int] = None
    reset: str = RESET_DAILY
    timezone: str = 'UTC'
    #: What already-started work may still add after the limit is reached. Zero means a hard stop.
    inflight_reserve_requests: int = 1
    inflight_reserve_bytes: int = MIB
    inflight_reserve_seconds: float = 0.0
    inflight_reserve_concurrency: int = 0

    def __post_init__(self):
        for name in ('requests', 'bytes'):
            value = getattr(self, name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                raise ScheduleError('E_VALIDATION_FIELD', f'budgets.{name}',
                                    f'ожидалось целое >= 0, получено {value!r}',
                                    f'expected an integer >= 0, got {value!r}')
        if self.seconds is not None and (isinstance(self.seconds, bool)
                                         or not isinstance(self.seconds, (int, float))
                                         or not self.seconds >= 0):
            raise ScheduleError('E_VALIDATION_FIELD', 'budgets.seconds',
                                f'ожидалось число >= 0, получено {self.seconds!r}',
                                f'expected a number >= 0, got {self.seconds!r}')
        for name in ('inflight_reserve_requests', 'inflight_reserve_bytes',
                     'inflight_reserve_concurrency'):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ScheduleError('E_VALIDATION_FIELD', f'budgets.{name}',
                                    f'ожидалось целое >= 0, получено {value!r}',
                                    f'expected an integer >= 0, got {value!r}')
        if self.concurrency is not None and (isinstance(self.concurrency, bool)
                                              or not isinstance(self.concurrency, int)
                                              or self.concurrency < 1):
            raise ScheduleError('E_VALIDATION_FIELD', 'budgets.concurrency',
                                f'ожидалось целое >= 1, получено {self.concurrency!r}',
                                f'expected an integer >= 1, got {self.concurrency!r}')
        if isinstance(self.inflight_reserve_seconds, bool) or self.inflight_reserve_seconds < 0:
            raise ScheduleError('E_VALIDATION_FIELD', 'budgets.inflight_reserve_seconds',
                                f'ожидалось число >= 0, получено {self.inflight_reserve_seconds!r}',
                                f'expected a number >= 0, got {self.inflight_reserve_seconds!r}')
        if self.reset not in RESET_RULES:
            raise ScheduleError('E_VALIDATION_FIELD', 'budgets.reset',
                                f'неизвестное правило сброса {self.reset!r}', f'unknown reset rule {self.reset!r}')

    @property
    def limited(self) -> bool:
        return any(value is not None for value in (self.requests, self.bytes, self.seconds, self.concurrency))

    def to_dict(self) -> dict:
        return {'requests': self.requests, 'bytes': self.bytes, 'seconds': self.seconds,
                'concurrency': self.concurrency, 'reset': self.reset, 'timezone': self.timezone,
                'inflight_reserve_requests': self.inflight_reserve_requests,
                'inflight_reserve_bytes': self.inflight_reserve_bytes,
                'inflight_reserve_seconds': self.inflight_reserve_seconds,
                'inflight_reserve_concurrency': self.inflight_reserve_concurrency}

    @classmethod
    def from_dict(cls, data: object, field_name: str = 'budgets') -> 'Budgets':
        if data is None:
            return cls()
        if not isinstance(data, Mapping):
            raise ScheduleError('E_VALIDATION_SCHEMA', field_name,
                                f'ожидался объект бюджета, получено {type(data).__name__}',
                                f'expected a budgets object, got {type(data).__name__}')
        known = {key: data[key] for key in
                 ('requests', 'bytes', 'seconds', 'concurrency', 'reset', 'timezone',
                  'inflight_reserve_requests', 'inflight_reserve_bytes',
                  'inflight_reserve_seconds', 'inflight_reserve_concurrency') if key in data}
        return cls(**known)


@dataclass
class BudgetCounters:
    """Persisted usage. Relay counters are cumulative and belong to the gateway."""

    requests: int = 0
    bytes: int = 0
    seconds: float = 0.0
    reserved_requests: int = 0
    reserved_bytes: int = 0
    reserved_seconds: float = 0.0
    active: int = 0
    relay_requests: int = 0
    relay_bytes: int = 0
    reset_key: str = ''
    reset_at: Optional[float] = None

    def to_dict(self) -> dict:
        return {'requests': self.requests, 'bytes': self.bytes, 'seconds': self.seconds,
                'reserved_requests': self.reserved_requests, 'reserved_bytes': self.reserved_bytes,
                'reserved_seconds': self.reserved_seconds, 'active': self.active,
                'relay_requests': self.relay_requests, 'relay_bytes': self.relay_bytes,
                'reset_key': self.reset_key, 'reset_at': self.reset_at}

    @classmethod
    def from_dict(cls, data: object) -> 'BudgetCounters':
        if not isinstance(data, Mapping):
            return cls()
        known = {key: data[key] for key in cls().to_dict() if key in data}
        return cls(**known)


@dataclass(frozen=True)
class LimitView:
    """One budget axis, including what is already promised but not yet committed."""

    limit: Optional[float]
    used: float
    reserved: float
    allowance: float

    @property
    def remaining(self) -> float:
        if self.limit is None:
            return float('inf')
        return max(0.0, self.limit - self.used - self.reserved)

    @property
    def in_flight(self) -> float:
        """How much of the outstanding work may still land past the limit.

        Bounded by the in-flight reserve by construction, and zero while the
        limit is untouched.
        """
        if self.limit is None:
            return 0.0
        return max(0.0, min(self.used + self.reserved, self.limit + self.allowance) - self.limit)

    @property
    def over_limit(self) -> bool:
        return self.limit is not None and self.used > self.limit

    @property
    def exhausted(self) -> bool:
        """Nothing more can be reserved, not even with the in-flight reserve."""
        return self.limit is not None and self.limit + self.allowance - self.used - self.reserved <= 0

    def to_dict(self) -> dict:
        return {'limit': self.limit, 'used': self.used, 'reserved': self.reserved,
                'remaining': None if self.limit is None else self.remaining,
                'allowance': self.allowance, 'over_limit': self.over_limit, 'exhausted': self.exhausted}


@dataclass(frozen=True)
class BudgetSnapshot:
    """Everything a UI needs to explain the budget state without guessing."""

    reset: str
    reset_at: Optional[float]
    requests: LimitView
    bytes: LimitView
    seconds: LimitView
    active: int
    concurrency: Optional[int]
    relay_requests: int
    relay_bytes: int
    stages: tuple[str, ...]
    exhausted: tuple[str, ...]

    def to_dict(self) -> dict:
        return {'reset': self.reset, 'reset_at': self.reset_at,
                'requests': self.requests.to_dict(), 'bytes': self.bytes.to_dict(),
                'seconds': self.seconds.to_dict(), 'active': self.active, 'concurrency': self.concurrency,
                'relay_requests': self.relay_requests, 'relay_bytes': self.relay_bytes,
                'stages': list(self.stages), 'exhausted': list(self.exhausted)}


@dataclass(frozen=True)
class BudgetDenial:
    """Why a reservation was refused, with the numbers that explain it."""

    code: str
    reason: str
    axis: str
    limit: Optional[float]
    used: float
    reserved: float
    requested: float
    remaining: float
    in_flight: float
    allowance: float
    stages: tuple[str, ...]

    def to_dict(self) -> dict:
        return {'code': self.code, 'reason': self.reason, 'axis': self.axis, 'limit': self.limit,
                'used': self.used, 'reserved': self.reserved, 'requested': self.requested,
                'remaining': self.remaining, 'in_flight': self.in_flight, 'allowance': self.allowance,
                'stages': list(self.stages)}

    def text(self) -> str:
        return message(self.code, self.axis, self.reason)


@dataclass(frozen=True)
class Reservation:
    """A promise to spend. Settle it with commit() or give it back with release()."""

    token: int
    traffic_class: str
    requests: int
    bytes: int
    seconds: float
    active: bool
    allowed: bool
    denial: Optional[BudgetDenial] = None

    @property
    def ok(self) -> bool:
        return self.allowed

    def to_dict(self) -> dict:
        return {'traffic_class': self.traffic_class, 'requests': self.requests, 'bytes': self.bytes,
                'seconds': self.seconds, 'allowed': self.allowed,
                'denial': self.denial.to_dict() if self.denial else None}


def reset_key(budgets: Budgets, at: float) -> str:
    """Bucket id of the period `at` belongs to, in the budget timezone."""
    if budgets.reset == RESET_NONE:
        return 'none'
    tz = _tz(budgets.timezone)
    moment = datetime.fromtimestamp(at, tz)
    if budgets.reset == RESET_HOURLY:
        return f'hourly:{moment.year:04d}-{moment.month:02d}-{moment.day:02d}T{moment.hour:02d}'
    if budgets.reset == RESET_DAILY:
        return f'daily:{moment.year:04d}-{moment.month:02d}-{moment.day:02d}'
    return f'monthly:{moment.year:04d}-{moment.month:02d}'


def next_reset_at(budgets: Budgets, at: float) -> Optional[float]:
    """Next moment the counters restart. A local midnight inside a DST gap shifts to the transition."""
    if budgets.reset == RESET_NONE:
        return None
    tz = _tz(budgets.timezone)
    moment = datetime.fromtimestamp(at, tz)
    if budgets.reset == RESET_HOURLY:
        start = moment.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    elif budgets.reset == RESET_DAILY:
        start = moment.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    else:
        start = moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        start = (start.replace(year=start.year + 1) if start.month == 12 else start.replace(month=start.month + 1))
    naive = datetime(start.year, start.month, start.day, start.hour)
    found = local_instants(tz, naive)
    instant = found[0] if found else dst_gap_transition(tz, naive)
    return instant.timestamp()


class BudgetLedger:
    """Hard limits with a bounded in-flight reserve.

    A reservation that is already open may settle even after the limit is
    reached, but only inside the reserve. Everything beyond it is refused with
    the numbers that explain the refusal, so the overrun is finite and visible.
    """

    def __init__(self, budgets: Budgets, counters: Optional[BudgetCounters] = None, now: float = 0.0,
                 allowed_classes: Optional[Iterable[str]] = None):
        self.budgets = budgets
        self.counters = counters if counters is not None else BudgetCounters()
        self.stages = tuple(allowed_classes) if allowed_classes is not None else WORKBENCH_CLASSES
        self._open: dict[int, Reservation] = {}
        self._sequence = 0
        self.maybe_reset(now)

    def maybe_reset(self, now: float) -> bool:
        """Restart the counters when the period changed. Returns True when they were reset."""
        key = reset_key(self.budgets, now)
        if self.counters.reset_key == key:
            self.counters.reset_at = next_reset_at(self.budgets, now)
            return False
        relay_requests, relay_bytes = self.counters.relay_requests, self.counters.relay_bytes
        self.counters = BudgetCounters(relay_requests=relay_requests, relay_bytes=relay_bytes,
                                       reset_key=key, reset_at=next_reset_at(self.budgets, now))
        return True

    def _limits(self) -> list[tuple[str, Optional[float], float, float, float]]:
        """(axis, limit, used, reserved, allowance) for every finite axis."""
        return [
            ('requests', self.budgets.requests, self.counters.requests, self.counters.reserved_requests,
             float(self.budgets.inflight_reserve_requests)),
            ('bytes', self.budgets.bytes, self.counters.bytes, self.counters.reserved_bytes,
             float(self.budgets.inflight_reserve_bytes)),
            ('seconds', self.budgets.seconds, self.counters.seconds, self.counters.reserved_seconds,
             float(self.budgets.inflight_reserve_seconds)),
            ('concurrency', self.budgets.concurrency, float(self.counters.active), 0.0,
             float(self.budgets.inflight_reserve_concurrency)),
        ]

    def try_reserve(self, traffic_class: str, *, requests: int = 0, bytes: int = 0, seconds: float = 0.0,
                    active: bool = True) -> Reservation:
        """Reserve budget, or explain why it is not available."""
        self._sequence += 1
        token = self._sequence
        if traffic_class not in ALL_CLASSES:
            return self._deny(token, traffic_class, 'E_VALIDATION_FIELD', 'unknown_traffic_class',
                              'traffic_class', None, 0.0, 0.0, 0.0, 0.0, 0.0)
        if traffic_class != RELAY and traffic_class not in self.stages:
            return self._deny(token, traffic_class, 'E_LIMIT_BUDGET', REASON_STAGE_NOT_ALLOWED,
                              'stages', None, 0.0, 0.0, 0.0, 0.0, 0.0)
        asked = {'requests': float(requests), 'bytes': float(bytes), 'seconds': float(seconds),
                 'concurrency': 1.0 if active else 0.0}
        # Relay traffic has its own accounting and never touches a workbench limit.
        axes = self._limits() if traffic_class != RELAY else [self._limits()[3]]
        for axis, limit, used, reserved, allowance in axes:
            if limit is None or asked[axis] <= 0:
                continue
            remaining = max(0.0, limit - used - reserved)
            if used + reserved + asked[axis] > limit + allowance:
                return self._deny(token, traffic_class, 'E_LIMIT_BUDGET', f'{axis}_exhausted', axis,
                                  limit, used, reserved, asked[axis], remaining, allowance)
        if traffic_class == RELAY:
            self.counters.relay_requests += requests
            self.counters.relay_bytes += bytes
        else:
            self.counters.reserved_requests += requests
            self.counters.reserved_bytes += bytes
            self.counters.reserved_seconds += seconds
            if active:
                self.counters.active += 1
        reservation = Reservation(token=token, traffic_class=traffic_class, requests=requests,
                                  bytes=bytes, seconds=seconds, active=active, allowed=True)
        self._open[token] = reservation
        return reservation

    def _deny(self, token: int, traffic_class: str, code: str, reason: str, axis: str,
              limit: Optional[float], used: float, reserved: float, requested: float,
              remaining: float, allowance: float) -> Reservation:
        view = LimitView(limit=limit, used=used, reserved=reserved, allowance=allowance)
        denial = BudgetDenial(code=code, reason=reason, axis=axis, limit=limit, used=used,
                              reserved=reserved, requested=requested, remaining=remaining,
                              in_flight=view.in_flight, allowance=allowance, stages=self.stages)
        return Reservation(token=token, traffic_class=traffic_class, requests=0, bytes=0, seconds=0.0,
                           active=False, allowed=False, denial=denial)

    def commit(self, reservation: Reservation, *, requests: Optional[int] = None,
               bytes: Optional[int] = None, seconds: Optional[float] = None) -> None:
        """Settle a reservation with the real cost. Overshoot above the reserve is recorded, not hidden."""
        if reservation.token not in self._open:
            raise ValueError('reservation already settled')
        if reservation.traffic_class == RELAY:
            # Relay was counted at reserve time; correct the delta only.
            self.counters.relay_requests += (requests or 0) - reservation.requests
            self.counters.relay_bytes += (bytes or 0) - reservation.bytes
        else:
            self.counters.reserved_requests -= reservation.requests
            self.counters.reserved_bytes -= reservation.bytes
            self.counters.reserved_seconds -= reservation.seconds
            self.counters.requests += reservation.requests if requests is None else requests
            self.counters.bytes += reservation.bytes if bytes is None else bytes
            self.counters.seconds += reservation.seconds if seconds is None else seconds
            if reservation.active:
                self.counters.active = max(0, self.counters.active - 1)
        del self._open[reservation.token]

    def release(self, reservation: Reservation) -> None:
        """Give back an unused reservation without spending anything."""
        if reservation.token not in self._open:
            return
        if reservation.traffic_class != RELAY:
            self.counters.reserved_requests -= reservation.requests
            self.counters.reserved_bytes -= reservation.bytes
            self.counters.reserved_seconds -= reservation.seconds
            if reservation.active:
                self.counters.active = max(0, self.counters.active - 1)
        else:
            self.counters.relay_requests -= reservation.requests
            self.counters.relay_bytes -= reservation.bytes
        del self._open[reservation.token]

    def stage_allowed(self, traffic_class: str) -> bool:
        return traffic_class == RELAY or traffic_class in self.stages

    def snapshot(self, now: Optional[float] = None) -> BudgetSnapshot:
        views = {}
        exhausted = []
        for axis, limit, used, reserved, allowance in self._limits():
            view = LimitView(limit=limit, used=used, reserved=reserved, allowance=allowance)
            views[axis] = view
            if view.exhausted:
                exhausted.append(axis)
        return BudgetSnapshot(
            reset=self.budgets.reset, reset_at=self.counters.reset_at,
            requests=views['requests'], bytes=views['bytes'], seconds=views['seconds'],
            active=self.counters.active, concurrency=self.budgets.concurrency,
            relay_requests=self.counters.relay_requests, relay_bytes=self.counters.relay_bytes,
            stages=self.stages, exhausted=tuple(exhausted))
