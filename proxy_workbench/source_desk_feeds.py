"""Feed lifecycle, refresh and rotation plans, quota and retry evidence."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, replace
from email.utils import parsedate_to_datetime
from typing import Mapping

from .source_desk_sources import SourceDeskError, is_ref


# --------------------------------------------------------------------------
# Feed lifecycle: refresh, delta, merge/replace, last-good, expiry
# --------------------------------------------------------------------------

SUPPORTED_OUTCOMES = (
    'ok', 'partial', 'empty', 'not_modified',
    'rate_limited', 'quota_exhausted', 'token_expired',
    'invalid', 'too_large', 'unavailable',
)
#: An outcome that proves nothing about the content of the feed.  None of them
#: may remove a membership or move the last-good pointer.
FAILURE_OUTCOMES = ('rate_limited', 'quota_exhausted', 'token_expired', 'invalid', 'too_large', 'unavailable')
MERGE_MODES = ('merge', 'replace')

REASON_CODES = {
    'ok': 'applied',
    'partial': 'applied_partial',
    'empty': 'empty_no_removal',
    'not_modified': 'not_modified',
    'rate_limited': 'rate_limited',
    'quota_exhausted': 'quota_exhausted',
    'token_expired': 'token_expired',
    'invalid': 'invalid_payload',
    'too_large': 'limit_exceeded',
    'unavailable': 'unavailable',
}

DIAGNOSTIC_CODES = (
    'E_SOURCE_QUOTA_EXHAUSTED', 'E_SOURCE_QUOTA_LOW', 'E_SOURCE_QUOTA_UNKNOWN',
    'E_SOURCE_TOKEN_EXPIRED', 'E_SOURCE_TOKEN_EXPIRING', 'E_SOURCE_STALE',
    'E_SOURCE_EXPIRED', 'E_SOURCE_QUARANTINED', 'E_SOURCE_RETRY_AFTER',
    'E_SOURCE_EMPTY_FEED', 'E_SOURCE_UNAVAILABLE', 'E_SOURCE_ACCESS_REVISION_CHANGED',
    'E_IMPORT_FORMAT', 'E_LIMIT_BODY',
)

DEFAULT_TTL_SECONDS = 6 * 3600
DEFAULT_STALE_AFTER_SECONDS = 24 * 3600
DEFAULT_DROP_AFTER_SECONDS = 7 * 24 * 3600
DEFAULT_QUOTA_LOW_THRESHOLD = 0.1
DEFAULT_TOKEN_EXPIRY_SLACK = 3600
BACKOFF_SECONDS = (60, 300, 1800, 7200, 21600)
QUARANTINE_AFTER_FAILURES = 3


@dataclass(frozen=True)
class QuotaInfo:
    """Quota and token evidence as declared by the provider."""

    limit: int | None = None
    remaining: int | None = None
    reset_at: float | None = None
    token_expires_at: float | None = None
    origin: str = 'header'
    #: Absolute Unix time requested by the provider, if supplied.
    retry_after: float | None = None

    @property
    def exhausted(self):
        return self.remaining is not None and self.remaining <= 0


@dataclass(frozen=True)
class FeedState:
    """Everything the desk persists per (source, collection)."""

    source_id: str
    collection_id: str
    mode: str = 'merge'
    active: tuple = ()
    last_good: tuple = ()
    last_attempt_at: float | None = None
    last_success_at: float | None = None
    last_good_at: float | None = None
    expires_at: float | None = None
    next_attempt_at: float | None = None
    retry_after: float | None = None
    quarantine_until: float | None = None
    consecutive_failures: int = 0
    etag: str | None = None
    last_modified: str | None = None
    body_sha256: str | None = None
    access_id: str | None = None
    access_ref: str | None = None
    access_revision: int = 1
    last_outcome: str | None = None
    last_error: str | None = None
    last_validated_at: float | None = None

    def __post_init__(self):
        if self.mode not in MERGE_MODES:
            raise SourceDeskError('E_VALIDATION_FIELD', f'Неизвестный режим слияния: {self.mode!r}.')
        if not isinstance(self.consecutive_failures, int) or self.consecutive_failures < 0:
            raise SourceDeskError('E_VALIDATION_FIELD', 'consecutive_failures должен быть неотрицательным целым.')


@dataclass(frozen=True)
class FeedResult:
    """What the network layer observed.  This module never performs the fetch."""

    outcome: str
    fetched_at: float
    entries: tuple = ()
    status: int | None = None
    etag: str | None = None
    last_modified: str | None = None
    body_sha256: str | None = None
    retry_after: float | None = None
    quota: QuotaInfo | None = None
    error: str | None = None

    def __post_init__(self):
        if self.outcome not in SUPPORTED_OUTCOMES:
            raise SourceDeskError('E_VALIDATION_FIELD', f'Неизвестный результат обновления: {self.outcome!r}.')
        if not isinstance(self.fetched_at, (int, float)) or isinstance(self.fetched_at, bool):
            raise SourceDeskError('E_VALIDATION_FIELD', 'fetched_at должен быть числом (unix seconds).')
        if self.outcome not in ('ok', 'partial') and self.entries:
            raise SourceDeskError('E_VALIDATION_FIELD',
                                  f'Результат {self.outcome!r} не может содержать записи.')


@dataclass(frozen=True)
class FeedPolicy:
    mode: str = 'merge'
    ttl_seconds: float = DEFAULT_TTL_SECONDS
    stale_after_seconds: float = DEFAULT_STALE_AFTER_SECONDS
    drop_after_seconds: float | None = DEFAULT_DROP_AFTER_SECONDS
    quota_low_threshold: float = DEFAULT_QUOTA_LOW_THRESHOLD
    token_expiry_slack_seconds: float = DEFAULT_TOKEN_EXPIRY_SLACK

    def __post_init__(self):
        if self.mode not in MERGE_MODES:
            raise SourceDeskError('E_VALIDATION_FIELD', f'Неизвестный режим слияния: {self.mode!r}.')
        for name in ('ttl_seconds', 'stale_after_seconds', 'token_expiry_slack_seconds'):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
                raise SourceDeskError('E_VALIDATION_FIELD', f'{name} должен быть положительным числом.')
        if not isinstance(self.quota_low_threshold, (int, float)) or not 0 <= self.quota_low_threshold <= 1:
            raise SourceDeskError('E_VALIDATION_FIELD', 'quota_low_threshold должен быть долей от 0 до 1.')
        if self.drop_after_seconds is not None and self.drop_after_seconds <= 0:
            raise SourceDeskError('E_VALIDATION_FIELD', 'drop_after_seconds должен быть положительным или None.')


@dataclass(frozen=True)
class Diagnostic:
    code: str
    detail: str = ''
    at: float = 0.0
    retry_after: float | None = None

    def __post_init__(self):
        if self.code not in DIAGNOSTIC_CODES:
            raise SourceDeskError('E_VALIDATION_FIELD', f'Неизвестный код диагностики: {self.code!r}.')


@dataclass(frozen=True)
class RefreshPlan:
    """The decision, not the write.  ``apply_plan`` is what touches the store."""

    source_id: str
    collection_id: str
    mode: str
    outcome: str
    reason_code: str
    at: float
    applied: bool
    applied_removals: bool
    promote_last_good: bool
    serve_from_last_good: bool
    added: tuple = ()
    removed: tuple = ()
    kept: tuple = ()
    retained_shared: tuple = ()
    expires_at: float | None = None
    next_attempt_at: float | None = None
    diagnostics: tuple = ()
    next_state: object = None

    @property
    def delta(self):
        """What actually changes in the collection if this plan is applied."""
        return frozenset(self.added) | frozenset(self.removed)

    @property
    def blocked(self):
        return not self.applied

    def summary(self):
        return {
            'source_id': self.source_id,
            'collection_id': self.collection_id,
            'mode': self.mode,
            'outcome': self.outcome,
            'reason_code': self.reason_code,
            'applied': self.applied,
            'applied_removals': self.applied_removals,
            'promote_last_good': self.promote_last_good,
            'served_from_last_good': self.serve_from_last_good,
            'added': list(self.added),
            'removed': list(self.removed),
            'kept': list(self.kept),
            'retained_shared': list(self.retained_shared),
            'delta': sorted(self.delta),
            'expires_at': self.expires_at,
            'next_attempt_at': self.next_attempt_at,
            'diagnostics': [item.code for item in self.diagnostics],
        }


def _backoff_seconds(failures):
    index = min(max(failures - 1, 0), len(BACKOFF_SECONDS) - 1)
    return BACKOFF_SECONDS[index]


def _quota_diagnostics(quota, state, now, policy):
    found = []
    if quota is None:
        if state.access_ref:
            # A feed that needs a token and reports no quota is unknown, not empty.
            found.append(Diagnostic('E_SOURCE_QUOTA_UNKNOWN', 'Квота источника не объявлена.', now))
        return found
    if quota.exhausted:
        found.append(Diagnostic('E_SOURCE_QUOTA_EXHAUSTED', 'Провайдер сообщил об исчерпании квоты.',
                                now, quota.reset_at))
    elif quota.remaining is not None and quota.limit:
        left = quota.remaining / quota.limit
        if left <= policy.quota_low_threshold:
            found.append(Diagnostic('E_SOURCE_QUOTA_LOW',
                                    f'Остаток квоты {quota.remaining} из {quota.limit}.', now, quota.reset_at))
    if quota.token_expires_at is not None:
        if quota.token_expires_at <= now:
            found.append(Diagnostic('E_SOURCE_TOKEN_EXPIRED', 'Срок действия токена истёк.', now))
        elif quota.token_expires_at <= now + policy.token_expiry_slack_seconds:
            found.append(Diagnostic('E_SOURCE_TOKEN_EXPIRING', 'Срок действия токена скоро истечёт.',
                                    now, quota.token_expires_at))
    if quota.retry_after is not None and quota.retry_after > now:
        # The provider named a moment; repeating it earlier is the one thing a
        # Retry-After is there to prevent.
        found.append(Diagnostic('E_SOURCE_RETRY_AFTER',
                                'Провайдер попросил не повторять запрос до указанного времени.',
                                now, quota.retry_after))
    return found


def feed_diagnostics(state, *, now, policy=None, quota=None):
    """Explain the state of a feed: expiry, quarantine, quota, token.

    ``unknown`` stays unknown.  A feed that never reported a quota is not
    called exhausted, and a feed with no known expiry is not called fresh.
    """
    policy = policy or FeedPolicy(mode=state.mode)
    found = list(_quota_diagnostics(quota, state, now, policy))
    if state.quarantine_until and state.quarantine_until > now:
        found.append(Diagnostic('E_SOURCE_QUARANTINED', 'Источник в карантине после повторных отказов.',
                                now, state.quarantine_until))
    if state.retry_after and state.retry_after > now:
        found.append(Diagnostic('E_SOURCE_RETRY_AFTER', 'Следующая попытка не раньше ответа провайдера.',
                                now, state.retry_after))
    if state.last_outcome == 'empty' and state.last_good:
        found.append(Diagnostic('E_SOURCE_EMPTY_FEED', 'Источник вернул пустой ответ; показаны последние данные.',
                                now))
    if state.expires_at is not None and state.expires_at <= now:
        dropped = policy.drop_after_seconds is None or now > state.expires_at + policy.drop_after_seconds
        found.append(Diagnostic('E_SOURCE_EXPIRED' if dropped else 'E_SOURCE_STALE',
                                'Данные источника устарели.', now, state.expires_at))
    return tuple(found)


def plan_refresh(state, result, *, policy=None, now=None, foreign=()):
    """Decide what a fetch result does to a collection.

    Invariants, in order of importance:

    1. a failure never removes a membership and never moves last-good;
    2. an empty body never removes a membership either -- a working collection
       survives an empty update;
    3. a truncated (``partial``) fetch never removes a membership, because a
       truncated document cannot prove that an endpoint is gone;
    4. a removal only ever drops the rows *this* source owns, so an endpoint
       another source also contributes keeps its foreign membership (F27
       acceptance: intersections do not delete foreign membership).  Such
       endpoints are reported in ``retained_shared`` instead of vanishing
       from the collection;
    5. ``304`` validates transport only: no membership change, no expiry
       extension;
    6. expiry is written once, from a complete success, and never by a
       re-export or a failure.
    """
    policy = policy or FeedPolicy(mode=state.mode)
    if not isinstance(state, FeedState) or not isinstance(result, FeedResult):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидались FeedState и FeedResult.')
    if policy.mode not in MERGE_MODES:
        raise SourceDeskError('E_VALIDATION_FIELD', 'Неизвестный режим слияния.')
    at = float(now if now is not None else result.fetched_at)
    mode = policy.mode if policy.mode in MERGE_MODES else state.mode
    reason = REASON_CODES[result.outcome]
    active = tuple(dict.fromkeys(state.active))
    diagnostics = list(feed_diagnostics(state, now=at, policy=policy, quota=result.quota))
    # An import or late transport validation can arrive during an active
    # server wait. Updating the collection does not cancel that wait.
    pending = state.retry_after
    if type(pending) not in (int, float) or not at < pending <= 253402300799:
        pending = None
    next_attempt_at = max(pending, state.next_attempt_at or 0) if pending is not None else None
    expires_at = state.expires_at

    if result.outcome in FAILURE_OUTCOMES:
        failures = state.consecutive_failures + 1
        backoff = at + _backoff_seconds(failures)
        # A shorter or absent header must not cancel an active provider hold.
        deadlines = (result.retry_after, result.quota.retry_after if result.quota else None, pending)
        server_retry = max((t for t in deadlines if type(t) in (int, float) and 0 <= t <= 253402300799),
                           default=None)
        next_attempt_at = max(backoff, server_retry or 0, state.next_attempt_at or 0)
        quarantine = at + _backoff_seconds(failures) if failures >= QUARANTINE_AFTER_FAILURES else None
        return RefreshPlan(
            source_id=state.source_id, collection_id=state.collection_id, mode=mode,
            outcome=result.outcome, reason_code=reason, at=at, applied=False, applied_removals=False,
            promote_last_good=False, serve_from_last_good=bool(state.last_good),
            expires_at=state.expires_at, next_attempt_at=next_attempt_at,
            diagnostics=tuple(diagnostics) + (Diagnostic(_code_for_outcome(result.outcome),
                                                         result.error or reason, at, server_retry),),
            next_state=replace(state, last_attempt_at=at, consecutive_failures=failures,
                               next_attempt_at=next_attempt_at, quarantine_until=quarantine,
                               retry_after=server_retry, last_outcome=result.outcome,
                               last_error=result.error),
        )

    if result.outcome == 'not_modified':
        # Transport proof only: no membership, no generation, no expiry.
        return RefreshPlan(
            source_id=state.source_id, collection_id=state.collection_id, mode=mode,
            outcome=result.outcome, reason_code=reason, at=at, applied=False, applied_removals=False,
            promote_last_good=False, serve_from_last_good=bool(state.last_good or active),
            expires_at=state.expires_at, next_attempt_at=next_attempt_at,
            diagnostics=tuple(diagnostics),
            next_state=replace(state, last_attempt_at=at, last_validated_at=at,
                               consecutive_failures=0, next_attempt_at=next_attempt_at, quarantine_until=None,
                               retry_after=pending, last_outcome=result.outcome, last_error=None,
                               etag=result.etag or state.etag,
                               last_modified=result.last_modified or state.last_modified),
        )

    endpoints = tuple(dict.fromkeys(getattr(entry, 'endpoint', entry) for entry in result.entries))
    incoming = set(endpoints)
    previous = set(active)
    added = tuple(sorted(incoming - previous))
    kept = tuple(sorted(incoming & previous))
    gone = previous - incoming
    # Only a complete fetch in replace mode may claim that a row is gone.
    may_remove = mode == 'replace' and result.outcome == 'ok'
    removed = tuple(sorted(gone)) if may_remove else ()
    retained_shared = tuple(sorted(gone & set(foreign))) if gone and foreign else ()
    # Whatever this fetch could not prove is simply kept: the active set may
    # only shrink on a complete fetch in replace mode.
    new_active = tuple(sorted(incoming)) if may_remove else tuple(sorted(previous | incoming))
    promote = result.outcome == 'ok'

    if promote:
        last_good, last_good_at, expires_at = new_active, at, at + policy.ttl_seconds
    else:
        last_good, last_good_at = state.last_good, state.last_good_at
    if result.outcome == 'empty':
        diagnostics.append(Diagnostic('E_SOURCE_EMPTY_FEED',
                                      'Пустой ответ не изменил коллекцию; показаны последние данные.', at))

    return RefreshPlan(
        source_id=state.source_id, collection_id=state.collection_id, mode=mode,
        outcome=result.outcome, reason_code=reason, at=at,
        applied=bool(added or removed or new_active != previous),
        applied_removals=bool(removed), promote_last_good=promote,
        serve_from_last_good=not promote and bool(state.last_good),
        added=added, removed=removed, kept=kept, retained_shared=retained_shared,
        expires_at=expires_at, next_attempt_at=next_attempt_at, diagnostics=tuple(diagnostics),
        next_state=replace(state, active=new_active, last_good=last_good, last_good_at=last_good_at,
                           last_attempt_at=at,
                           last_success_at=at if promote else state.last_success_at,
                           last_validated_at=at, expires_at=expires_at, next_attempt_at=next_attempt_at,
                           quarantine_until=None, retry_after=pending, consecutive_failures=0,
                           etag=result.etag or state.etag,
                           last_modified=result.last_modified or state.last_modified,
                           body_sha256=result.body_sha256 or state.body_sha256,
                           last_outcome=result.outcome, last_error=result.error),
    )


def _code_for_outcome(outcome):
    return {
        'rate_limited': 'E_SOURCE_RETRY_AFTER',
        'quota_exhausted': 'E_SOURCE_QUOTA_EXHAUSTED',
        'token_expired': 'E_SOURCE_TOKEN_EXPIRED',
        'invalid': 'E_IMPORT_FORMAT',
        'too_large': 'E_LIMIT_BODY',
        'unavailable': 'E_SOURCE_UNAVAILABLE',
    }[outcome]


@dataclass(frozen=True)
class RotationPlan:
    """A credential change.  The new revision invalidates exactly the proofs
    that were made with the old one."""

    source_id: str
    collection_id: str
    access_id: str
    previous_revision: int
    revision: int
    invalidates: tuple
    at: float
    reason: str = 'credentials_changed'

    def summary(self):
        return {
            'source_id': self.source_id,
            'collection_id': self.collection_id,
            'access_id': self.access_id,
            'previous_revision': self.previous_revision,
            'revision': self.revision,
            'invalidates': [list(item) for item in self.invalidates],
            'reason': self.reason,
        }


def plan_rotation(state, *, access_id, new_access_ref, now=None, reason='credentials_changed'):
    """Bump ``access_revision`` and name the admissions that stop being valid."""
    if not isinstance(state, FeedState):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидался FeedState.')
    if not isinstance(access_id, str) or not access_id:
        raise SourceDeskError('E_VALIDATION_FIELD', 'Нужен access_id.')
    if not is_ref(new_access_ref) or not new_access_ref.startswith('auth-'):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидалась ссылка вида auth-<16 hex> на учётные данные.')
    at = float(now if now is not None else time.time())
    if state.access_id is not None and state.access_id != access_id:
        raise SourceDeskError('E_CONFLICT_REVISION',
                              'access_id источника не совпадает с сохранённым; нужен явный rebind.')
    revision = state.access_revision + 1
    invalidates = ()
    if state.access_id is not None:
        # Every observation taken with the previous revision loses its proof.
        invalidates = ((state.access_id, state.access_revision),)
    diagnostics = (Diagnostic('E_SOURCE_ACCESS_REVISION_CHANGED',
                              f'Учётные данные изменены: ревизия {state.access_revision} → {revision}.', at),)
    return RotationPlan(source_id=state.source_id, collection_id=state.collection_id,
                        access_id=access_id, previous_revision=state.access_revision,
                        revision=revision, invalidates=invalidates, at=at, reason=reason), \
        replace(state, access_id=access_id, access_revision=revision), diagnostics


# --------------------------------------------------------------------------
# Quota and token evidence
# --------------------------------------------------------------------------

RETRY_AFTER_RE = re.compile(r"\A\s*(\d+)\s*\Z")
QUOTA_HEADERS = {
    'x-ratelimit-limit': 'limit',
    'x-ratelimit-remaining': 'remaining',
    'x-ratelimit-reset': 'reset',
    'x-quota-limit': 'limit',
    'x-quota-remaining': 'remaining',
    'x-plan-limit': 'limit',
    'x-plan-remaining': 'remaining',
}
RESET_HEADERS = ('x-ratelimit-reset', 'x-quota-reset', 'ratelimit-reset', 'x-ratelimit-reset-after')


def _parse_retry_after(value, now):
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    match = RETRY_AFTER_RE.match(value)
    if match:
        return now + int(match.group(1))
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if moment is None:
        return None
    return moment.timestamp()


RETRY_AFTER_HEADERS = ('retry-after', 'x-retry-after', 'x-ratelimit-retry-after')


def retry_after_from_response(headers, *, now=0.0):
    """Return the latest absolute Retry-After time or None without a local fallback.

    Zero delays and past dates remain observable. Callers apply their own
    minimum pause independently of the server's time.
    """
    if not isinstance(headers, Mapping):
        return None
    latest = None
    fields = getattr(headers, 'multi_items', headers.items)
    for name, raw in fields():
        if str(name).lower() not in RETRY_AFTER_HEADERS:
            continue
        if type(raw) is int and 0 <= raw <= 253402300799:
            raw = str(raw)
        if not isinstance(raw, str):
            continue
        # A proxy can join fields with commas. Keep the weekday comma when
        # it introduces a day and month in IMF-fixdate or RFC 850 format.
        for value in re.split(r'(?<![A-Za-z]{3}),|,(?![ \t]*[0-9]{1,2}[- ][A-Za-z]{3}[- ])', raw):
            value = value.strip(' \t')
            if not value or len(value) > 128:
                continue
            # The obsolete asctime form omits the zone but always means UTC.
            if re.fullmatch(r'[A-Za-z]{3} [A-Za-z]{3} [ 0-9][0-9] [0-9]{2}:[0-9]{2}:[0-9]{2} [0-9]{4}', value):
                value += ' GMT'
            elif not (value.isascii() and value.isdigit() or re.search(r' (?:GMT|UTC|[+-][0-9]{4})$', value, re.I)):
                continue
            try:
                until = _parse_retry_after(value, now)
            except (OverflowError, OSError, ValueError):
                continue
            if until is not None and until <= 253402300799 and (latest is None or until > latest):
                latest = until
    return latest


def quota_from_response(headers, *, now=0.0, token_expires_at=None):
    """Read quota, retry and token evidence from response headers.

    A header that is absent yields ``None``, never a zero: an unknown quota is
    unknown, and a fake ``remaining=0`` would switch a working feed off.
    """
    if not isinstance(headers, Mapping):
        raise SourceDeskError('E_VALIDATION_FIELD', 'Ожидался словарь заголовков ответа.')
    found = {}
    reset_at = None
    token_expires = None
    for name, value in headers.items():
        key = str(name).lower()
        text = str(value).strip()
        if key in QUOTA_HEADERS:
            field = QUOTA_HEADERS[key]
            number = int(text) if text.lstrip('-').isdigit() else None
            if field in ('limit', 'remaining'):
                found[field] = number
            else:
                reset_at = _parse_retry_after(text, now)
        if key in RESET_HEADERS:
            reset_at = _parse_retry_after(text, now) or reset_at
        if key in ('x-token-expires-at', 'x-access-token-expires', 'token-expires-at'):
            seconds = _parse_retry_after(text, now)
            if seconds is not None:
                token_expires = seconds
    if token_expires_at is not None:
        token_expires = float(token_expires_at)
    retry_after = retry_after_from_response(headers, now=now)
    if not found and reset_at is None and token_expires is None and retry_after is None:
        return None
    return QuotaInfo(limit=found.get('limit'), remaining=found.get('remaining'),
                     reset_at=reset_at, token_expires_at=token_expires, retry_after=retry_after)
