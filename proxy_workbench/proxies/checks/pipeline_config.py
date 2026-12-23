"""Input streams, parsers, injected stage runners and run configuration."""
from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, AsyncIterator, Awaitable, Callable, Iterable, Iterator, Mapping

from .pipeline_contract import (
    MEASUREMENT_PIPELINE_STAGES, EXPENSIVE_NONE, EXPENSIVE_UNTIL_N, EXPENSIVE_POLICIES,
    E_VALIDATION_FIELD, ValidationError, StageOutcome,
)
from .pipeline_limits import Budgets, Limits
from .pipeline_items import PriorIndex, ItemResult, FindPolicy


# --------------------------------------------------------------------------
# sources, parsers, normalisation
# --------------------------------------------------------------------------


def _line_token(raw: str) -> str:
    return raw.partition('#')[0].strip()


def parse_lines(data: bytes) -> Iterator[str]:
    """Line parser for the built-in text list format.

    One address per line, like the existing collector (``collect`` in
    ``proxytool.py`` feeds a whole line to the normaliser), with blank lines and
    ``#`` comments skipped and everything from an inline ``#`` dropped.  The
    pipeline deliberately does not invent a second address grammar: a line that
    does not normalise is rejected and counted, not guessed at.
    """
    if not data:
        return
    for raw in bytes(data).decode('utf-8', 'replace').replace('\r\n', '\n').split('\n'):
        line = _line_token(raw)
        if line:
            yield line


def parse_delimited(data: bytes, *, sep: str = ',') -> Iterator[str]:
    """Delimited parser for CSV-ish lists; the first column is the address."""
    if not data:
        return
    for raw in bytes(data).decode('utf-8', 'replace').replace('\r\n', '\n').split('\n'):
        line = raw.strip()
        if not line or line[0] in '#;':
            continue
        first = line.split(sep, 1)[0].strip()
        if first:
            yield first


def normalize_default(value: str) -> str | None:
    """The project's single normaliser, imported lazily.

    The pipeline deliberately has no second proxy normaliser: it
    calls ``proxytool.normalize`` for public addresses.  A caller that needs a
    different scope passes its own callable as ``config.normalize`` — for
    instance ``proxytool.normalize_custom`` for a user's own hostnames.
    """
    from . import engine as proxytool  # late import: proxytool pulls in httpx and the package root
    return proxytool.normalize(value)


@dataclass(frozen=True)
class SourceSpec:
    """A source as the pipeline consumes it: a *factory* of a byte stream.

    A factory (not a live stream) is what makes a resumed run correct: a pause
    stops the chain, and resuming reopens an incomplete stream. A fully read
    source needs only its unfinished queue entries. Use a new configuration
    if the inputs or admission rules change between calls.
    """

    source_id: str
    fetch: Callable[[], Any]
    max_bytes: int | None = None

    def __post_init__(self):
        if not isinstance(self.source_id, str) or not self.source_id:
            raise ValidationError(E_VALIDATION_FIELD, 'SourceSpec.source_id: непустая строка.')
        if not callable(self.fetch):
            raise ValidationError(E_VALIDATION_FIELD, 'SourceSpec.fetch: нужен вызываемый объект.')
        if self.max_bytes is not None and (not isinstance(self.max_bytes, int)
                                           or isinstance(self.max_bytes, bool) or self.max_bytes < 1):
            raise ValidationError(E_VALIDATION_FIELD, 'SourceSpec.max_bytes: целое >= 1 или None.')

    async def open(self) -> AsyncIterator[bytes]:
        """Call the factory and return the byte stream.

        ``fetch`` is a zero-argument callable that returns either an async
        iterator of chunks (an ``async def`` generator) or an awaitable that
        resolves to one, which is what an ``httpx`` streaming response gives.
        """
        stream = self.fetch()
        if inspect.isawaitable(stream):
            stream = await stream
        return stream


# --------------------------------------------------------------------------
# runners
# --------------------------------------------------------------------------

#: A runner is ``async def runner(item, *, stage, limit) -> ...`` and may return
#: a :class:`StageOutcome`, a mapping with the same field names, or a plain
#: boolean (``True`` = the stage passed).  Anything else fails that item rather
#: than being silently treated as a pass.
Runner = Callable[..., Awaitable[Any]]


@dataclass(frozen=True)
class Runners:
    """The measurement half, injected.

    The pipeline owns budgets, limits, ordering and accounting; a runner owns
    one socket conversation and nothing else.  Integration wires
    ``probes.run_plan``-shaped coroutines here (F01 modes are their business)
    and reports what it actually spent in ``StageOutcome.bytes`` / ``.requests``.
    """

    cheap: Runner | None = None
    basic: Runner | None = None
    expensive: Runner | None = None

    def for_stage(self, stage: str) -> Runner | None:
        return getattr(self, stage, None)

    def enabled(self) -> tuple[str, ...]:
        return tuple(stage for stage in MEASUREMENT_PIPELINE_STAGES if self.for_stage(stage) is not None)


def _coerce_outcome(value: Any, stage: str) -> StageOutcome:
    if isinstance(value, StageOutcome):
        if value.kind == stage:
            return value
        return StageOutcome(stage, value.ok, value.code, value.failed_stage, value.latency_ms,
                            value.bytes, value.requests, value.exit_ip, value.value, value.detail)
    if isinstance(value, Mapping):
        fields = {name: value[name] for name in
                  ('code', 'failed_stage', 'latency_ms', 'bytes', 'requests', 'exit_ip', 'value', 'detail')
                  if name in value}
        fields['ok'] = bool(value.get('ok', False))
        return StageOutcome(stage, **fields)
    if isinstance(value, bool):
        return StageOutcome(stage, value)
    raise ValidationError(E_VALIDATION_FIELD,
                          f'runner этапа {stage!r} вернул {type(value).__name__}; допустимы StageOutcome, '
                          'словарь с теми же полями или bool.')


# --------------------------------------------------------------------------
# configuration
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PipelineConfig:
    """The whole configuration of a run, in one immutable value."""

    sources: tuple[SourceSpec, ...] = ()
    budgets: Budgets = Budgets()
    limits: Limits = Limits()
    find: FindPolicy = FindPolicy()
    #: Units of the requested kind the caller has *already* confirmed — a store
    #: of earlier results, for instance.  The chain starts counting from there,
    #: so a run whose N is already satisfied does not sweep the corpus again to
    #: rediscover a number the caller has in hand.  It is the caller's own count,
    #: in the unit ``find.what`` names: a stored verdict nobody re-measured cannot
    #: be recounted by the chain, so it cannot be double counted either.
    initial_met: int = 0
    initial_ips: frozenset[str] = frozenset()
    initial_exit_ips: frozenset[str] = frozenset()
    priors: PriorIndex | None = None
    runners: Runners = Runners()
    normalize: Callable[[str], str | None] = normalize_default
    parse: Callable[[bytes], Iterable[str]] = parse_lines
    #: ``True`` feeds a line-oriented parser chunk by chunk; ``False`` buffers a
    #: whole (already byte-bounded) document, which is what a JSON or HTML
    #: parser needs.
    parse_streaming: bool = True
    run_cheap: bool = True
    run_basic: bool = True
    run_expensive: bool = True
    expensive_policy: str = EXPENSIVE_UNTIL_N
    carry_fresh_prior: bool = True
    on_result: Callable[[ItemResult], Any] | None = None
    on_want_reached: Callable[[], Any] | None = None
    #: Scheduling estimate for a complete measurement after the cheap stage.
    #: Only actual transport calls consume the run's request budget.
    requests_per_item: int = 1
    #: End unfinished measurements when the requested number has passed.
    cancel_on_goal: bool = False

    def __post_init__(self):
        if not isinstance(self.cancel_on_goal, bool) or (self.cancel_on_goal and not self.find.enabled):
            raise ValidationError(E_VALIDATION_FIELD, 'cancel_on_goal requires a boolean and an active search goal.')
        if type(self.requests_per_item) is not int or self.requests_per_item < 1:
            raise ValidationError(E_VALIDATION_FIELD, 'config.requests_per_item: целое >= 1.')
        if self.expensive_policy not in EXPENSIVE_POLICIES:
            raise ValidationError(E_VALIDATION_FIELD,
                                  f'expensive_policy={self.expensive_policy!r} не в {EXPENSIVE_POLICIES}.')
        if not isinstance(self.initial_met, int) or isinstance(self.initial_met, bool) or self.initial_met < 0:
            raise ValidationError(E_VALIDATION_FIELD,
                                  f'config.initial_met: целое >= 0, получено {self.initial_met!r}.')
        if not callable(self.normalize):
            raise ValidationError(E_VALIDATION_FIELD, 'config.normalize: нужен вызываемый объект.')
        if not callable(self.parse):
            raise ValidationError(E_VALIDATION_FIELD, 'config.parse: нужен вызываемый объект.')
        if not isinstance(self.parse_streaming, bool):
            raise ValidationError(E_VALIDATION_FIELD, 'config.parse_streaming: bool.')
        if self.run_cheap and self.runners.cheap is None:
            raise ValidationError(E_VALIDATION_FIELD,
                                  'run_cheap=True, но runners.cheap не задан: дешёвая проба не может быть '
                                  'пропущена молча.')
        if self.run_basic and self.runners.basic is None:
            raise ValidationError(E_VALIDATION_FIELD, 'run_basic=True, но runners.basic не задан.')
        if (self.run_expensive and self.expensive_policy != EXPENSIVE_NONE
                and self.runners.expensive is None):
            raise ValidationError(E_VALIDATION_FIELD, 'run_expensive=True, но runners.expensive не задан.')
        if (self.run_expensive and self.expensive_policy != EXPENSIVE_NONE
                and self.runners.expensive is not None and not self.basic_required):
            # The chain is cheap -> basic -> expensive: a verdict the basic probe
            # has not produced is the only thing the expensive probe may refine.
            # Configuring it without the basic stage would drop it silently.
            raise ValidationError(E_VALIDATION_FIELD,
                                  'Дорогая проба идёт после базовой: задайте runners.basic, '
                                  'иначе этап не будет выполнен вовсе.')
        if self.priors is not None and not isinstance(self.priors, PriorIndex):
            raise ValidationError(E_VALIDATION_FIELD, 'config.priors: PriorIndex или None.')
        if self.on_result is not None and not callable(self.on_result):
            raise ValidationError(E_VALIDATION_FIELD, 'config.on_result: нужен вызываемый объект.')
        if self.on_want_reached is not None and not callable(self.on_want_reached):
            raise ValidationError(E_VALIDATION_FIELD, 'config.on_want_reached: нужен вызываемый объект.')

    @property
    def cheap_required(self) -> bool:
        return self.run_cheap and self.runners.cheap is not None

    @property
    def basic_required(self) -> bool:
        return self.run_basic and self.runners.basic is not None

    @property
    def expensive_required(self) -> bool:
        return (self.run_expensive and self.expensive_policy != EXPENSIVE_NONE
                and self.runners.expensive is not None)

    def to_public(self) -> dict:
        return {'sources': [item.source_id for item in self.sources], 'budgets': self.budgets.to_public(),
                'limits': self.limits.to_public(), 'find': self.find.to_public(),
                'initial_met': self.initial_met,
                'cancel_on_goal': self.cancel_on_goal,
                'run_cheap': self.cheap_required, 'run_basic': self.basic_required,
                'run_expensive': self.expensive_required, 'expensive_policy': self.expensive_policy,
                'carry_fresh_prior': self.carry_fresh_prior, 'parse_streaming': self.parse_streaming,
                'stages': list(self.runners.enabled())}
