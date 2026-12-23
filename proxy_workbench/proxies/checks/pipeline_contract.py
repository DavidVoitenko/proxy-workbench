"""Pipeline stages, states, outcomes, errors and clock interfaces."""
from __future__ import annotations

import time
from dataclasses import dataclass


# --------------------------------------------------------------------------
# stages, states and codes
# --------------------------------------------------------------------------

STAGE_SOURCE = 'source'
STAGE_PARSE = 'parse'
STAGE_NORMALIZE = 'normalize'
STAGE_DEDUP = 'dedup'
STAGE_CHEAP = 'cheap'
STAGE_BASIC = 'basic'
STAGE_EXPENSIVE = 'expensive'

#: Execution order.  The first four are the front half and run in the feeder;
#: the last three are the measurement half and run in the workers.
STAGES = (STAGE_SOURCE, STAGE_PARSE, STAGE_NORMALIZE, STAGE_DEDUP,
          STAGE_CHEAP, STAGE_BASIC, STAGE_EXPENSIVE)
PIPELINE_STAGES = frozenset(STAGES)
MEASUREMENT_PIPELINE_STAGES = (STAGE_CHEAP, STAGE_BASIC, STAGE_EXPENSIVE)

# The three counts F12 refuses to conflate.
FIND_BY = ('endpoint', 'ip', 'exit')

#: Which counter each find-N mode advances.  ``exit`` is the only unit that
#: needs a confirmed exit address, which is why it is not the same as ``ip``.
COUNT_FIELD = {
    'endpoint': 'passed_endpoints',
    'ip': 'passed_unique_ips',
    'exit': 'passed_exit_ips',
}

EXPENSIVE_NONE = 'none'
EXPENSIVE_ALL_PASSING = 'all_passing'
EXPENSIVE_UNTIL_N = 'until_n'
EXPENSIVE_POLICIES = (EXPENSIVE_NONE, EXPENSIVE_ALL_PASSING, EXPENSIVE_UNTIL_N)

RUN_STATES = ('complete', 'partial', 'want_reached', 'paused', 'cancelled', 'budget')

#: A subset of ``jobs.ITEM_STATES``.  The pipeline emits only
#: the three it can justify, so ``jobs`` maps a result onto its own state
#: machine without a second table.  ``partial`` and ``blocked`` stay reserved.
ITEM_STATES = ('unreachable', 'done', 'failed', 'partial', 'blocked')

#: The subset the pipeline actually produces.  ``jobs`` maps these onto its own
#: state machine; ``partial`` and ``blocked`` are left to it.
EMITTED_ITEM_STATES = ('unreachable', 'done', 'failed')

STOP_REASONS = ('items_exhausted', 'want_reached', 'paused', 'cancelled',
                'budget_exhausted', 'deadline_exceeded', 'stopped')

# Codes come from the LIMIT and VALIDATION domains of the shared contract; the
# pipeline introduces no new domain.  A deadline is a budget, so it carries the
# bare measurement-style reason the run stopped rather than a TIME code that
# belongs to a row.
E_LIMIT_BUDGET = 'E_LIMIT_BUDGET'
E_LIMIT_BODY = 'E_LIMIT_BODY'
E_VALIDATION_FIELD = 'E_VALIDATION_FIELD'
E_VALIDATION_SCHEMA = 'E_VALIDATION_SCHEMA'
DEADLINE_EXCEEDED = 'DEADLINE_EXCEEDED'

#: Agreement with ``proxytool.DEFAULT_SOURCE_MAX_LINE_BYTES``.
DEFAULT_MAX_LINE_BYTES = 64 * 1024


# --------------------------------------------------------------------------
# errors
# --------------------------------------------------------------------------


class PipelineError(Exception):
    """Base error.  ``code`` is a stable ``E_*`` or measurement code."""

    code = E_VALIDATION_SCHEMA

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self):
        return f'{self.code}: {self.message}'


class ValidationError(PipelineError):
    code = E_VALIDATION_FIELD


class MeasurementDeferred(PipelineError):
    """The run stopped admitting requests before the item had a verdict."""


class BudgetExhausted(PipelineError):
    """A *total* budget is spent, which ends the run.

    A *ceiling* (adaptive concurrency, fds, RAM, queue depth) never raises: it
    blocks the caller instead, which is the backpressure the chain needs.
    """

    code = E_LIMIT_BUDGET


class TargetBudgetExhausted(BudgetExhausted):
    """A single target is out of requests; the other targets may still run."""


# --------------------------------------------------------------------------
# clock
# --------------------------------------------------------------------------


class PipelineClock:
    """Time source seam.

    ``remaining_s`` maps a monotonic deadline to a *real* timeout.  A virtual
    clock returns ``None`` and relies on the boundary checks alone, which is
    what makes a virtual benchmark exactly repeatable.
    """

    def monotonic(self) -> float:  # pragma: no cover - interface
        raise NotImplementedError

    def time(self) -> float:  # pragma: no cover - interface
        raise NotImplementedError

    def cpu(self) -> float:  # pragma: no cover - interface
        raise NotImplementedError

    def remaining_s(self, deadline: float) -> float | None:
        return max(0.0, deadline - self.monotonic())


class SystemClock(PipelineClock):
    """Default: ``perf_counter`` for durations, wall clock for timestamps,
    ``process_time`` for the CPU budget."""

    def monotonic(self) -> float:
        return time.perf_counter()

    def time(self) -> float:
        return time.time()

    def cpu(self) -> float:
        return time.process_time()


@dataclass(frozen=True)
class StageOutcome:
    """What one stage measured.

    ``kind`` is the pipeline stage; ``failed_stage`` is the measurement stage
    the failure belongs to, in the same vocabulary as ``probes.STAGES``
    (``tcp``, ``handshake``, ``target``, ``assert``, …), so an F10 funnel can
    count them without a second table.
    """

    kind: str
    ok: bool
    code: str | None = None
    failed_stage: str | None = None
    latency_ms: float | None = None
    bytes: int = 0
    requests: int = 0
    exit_ip: str | None = None
    value: float | None = None
    detail: str | None = None

    def __post_init__(self):
        if self.kind not in PIPELINE_STAGES:
            raise ValidationError(E_VALIDATION_FIELD,
                                  f'StageOutcome.kind={self.kind!r} не является этапом конвейера {STAGES}.')
        for name in ('bytes', 'requests'):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValidationError(E_VALIDATION_FIELD, f'StageOutcome.{name}: целое >= 0.')

    @property
    def latency_s(self) -> float | None:
        return None if self.latency_ms is None else self.latency_ms / 1000.0

    def to_public(self) -> dict:
        return {'kind': self.kind, 'ok': self.ok, 'code': self.code, 'failed_stage': self.failed_stage,
                'latency_ms': self.latency_ms, 'bytes': self.bytes, 'requests': self.requests,
                'exit_ip': self.exit_ip, 'value': self.value, 'detail': self.detail}
