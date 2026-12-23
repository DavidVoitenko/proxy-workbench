"""Watch existing check jobs on one local Workbench API. No submission or job control."""
from __future__ import annotations

import argparse
import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import ExitStack, aclosing, contextmanager, nullcontext
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time
from typing import Literal

import httpx

from proxy_workbench.web.api import v1 as apiv1
from . import store as jobs, watch_digest as watch_jobs_digest
from proxy_workbench.base import maintenance
from ..results.match_union import quota_owners as _quota_owners, unique_matches as _unique_matches
from proxy_workbench.base.route_policy import unique_fields
from ..sources.desk import retry_after_from_response


_KINDS = ('run', 'check', 'recheck', 'quick_test')
_PAGE = 64
_BATCH_PARALLEL = 4
_NEED_LISTS = object()
_BODY = 256 * 1024
_PATH_PAGE_BYTES = 32 * 1024
_PATH_LINE_BYTES = 96 * 1024
_DIGEST_TAG = re.compile(r'"[0-9a-f]{32}"')
_MATCH_TAG = re.compile(r'W/"[0-9a-f]{32}"')
_FILE = 32 * 1024
_SCHEMA = 'workbench-result-cursors/1'
_WAIT_SCHEMA = 'workbench-match-wait/1'
_GROUP_WAIT_SCHEMA = 'workbench-match-group-wait/1'
_UNION_WAIT_SCHEMA = 'workbench-match-union-watch/1'
_CONSUMER_SCHEMA = 'workbench-match-union-consumer/1'


class WatchError(Exception):
    """Only fixed diagnostic codes cross the CLI boundary."""


@dataclass(frozen=True, slots=True)
class MatchItem:
    """A private address and its source measurement. Timestamps are Unix seconds."""

    job_id: str = field(repr=False)
    proxy: str = field(repr=False)
    country: str | None
    checked_at: float
    valid_until: float
    reused: bool
    latency_ms: float | None = None


@dataclass(frozen=True, slots=True)
class MatchUnion:
    """One complete selection or a shortfall with no items, even on a quota conflict."""

    ready: bool
    as_of: float
    found: int
    missing: int
    reused: int
    items: tuple[MatchItem, ...] = field(repr=False)
    etag: str | None = field(repr=False)
    all_terminal: bool = False

    @property
    def final(self) -> bool:
        """A watch ends on success or when no job is still running or queued."""
        return self.ready or self.all_terminal


@dataclass(frozen=True, slots=True)
class CommonItem:
    """One address confirmed by every selected job, valid until the first expiry."""

    proxy: str = field(repr=False)
    country: str | None
    checked_at: float
    valid_until: float
    reused: bool
    latency_ms: float | None = None


@dataclass(frozen=True, slots=True)
class CommonMatches:
    """One exact intersection of the returned prefixes. A shortfall contains no addresses."""

    ready: bool
    as_of: float
    found: int
    missing: int
    reused: int
    at_limit: bool
    items: tuple[CommonItem, ...] = field(repr=False)
    etag: str | None = field(repr=False)
    stable_only: bool = False
    history_until: float | None = None


@dataclass(frozen=True, slots=True)
class NotModified:
    """The authorized conditional GET returned 304 without a new selection."""

    etag: str = field(repr=False)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise WatchError('invalid_arguments')


class _OneService(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            raise WatchError('invalid_arguments')
        setattr(namespace, self.dest, values)


def _parser():
    parser = _Parser(prog='proxy-workbench watch-jobs', description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--job', dest='job_ids', action='append', metavar='ID',
                        help='existing check job ID, repeat up to 50 times')
    source.add_argument('--inspect-matches', metavar='FILE',
                        help='use alone to inspect local wait limits offline, without a key or addresses')
    views = parser.add_mutually_exclusive_group()
    views.add_argument('--eta', action='store_true',
                       help='watch only summary progress and run forecasts, without fetching results')
    views.add_argument('--recovery', action='store_true',
                       help='watch saved interruptions and remaining budgets without resuming jobs')
    views.add_argument('--snapshot-recovery', action='store_true',
                       help='print one recovery report for all selected jobs and exit')
    views.add_argument('--digest', action='store_true',
                       help='watch saved private HTTPS summaries for 1 to 20 jobs until stopped or limited')
    views.add_argument('--snapshot-digest', action='store_true',
                       help='read one group of saved private HTTPS summaries for 1 to 20 jobs and exit')
    parser.add_argument('--recurrence', action='store_true',
                        help='with --digest or --snapshot-digest, trace service failures across comparable jobs')
    views.add_argument('--paths', type=int, action=_OneService, metavar='SERVICE',
                       help='watch interrupted paths of one private HTTPS job for service number 1 to 20')
    views.add_argument('--snapshot-paths', type=int, action=_OneService, metavar='SERVICE',
                       help='read interrupted paths of one private HTTPS job for service number 1 to 20 and exit')
    views.add_argument('--matches', action='store_true',
                       help='also print current private addresses for one private_find job')
    views.add_argument('--batch-matches', action='store_true',
                       help='also print private addresses separately for 2 to 50 private_find jobs')
    views.add_argument('--snapshot-matches', action='store_true',
                       help='print one private snapshot for all selected jobs and exit')
    parser.add_argument('--match-limit', type=int, metavar='N',
                        help='with --snapshot-matches, cap each job at N selections (1 to 1000)')
    parser.add_argument('--stable-only', action='store_true',
                        help='with a matches mode, require a stable rating from visible saved checks')
    parser.add_argument('--sort', choices=('latency',),
                        help='with a matches mode, show lower measured latencies first and unknown timings last')
    parser.add_argument('--max-latency-ms', type=float, metavar='MS',
                        help='with a matches mode, require measured latency at or below MS (0 < MS <= 600000)')
    goals = parser.add_mutually_exclusive_group()
    goals.add_argument('--until-matches', type=int, metavar='N',
                       help='wait for N current matches per job with --matches or --snapshot-matches and exit (1 to 1000)')
    goals.add_argument('--until-unique', type=int, metavar='N',
                       help='with --snapshot-matches, wait for N distinct addresses across all jobs (1 to 1000)')
    goals.add_argument('--intersection-want', type=int, action=_OneService, metavar='N',
                       help='with --snapshot-matches, read N common addresses from 2 to 8 private jobs once')
    parser.add_argument('--min-per-job', type=int, metavar='M',
                        help='with --until-unique, require at least M distinct addresses from each job (1 to 1000)')
    parser.add_argument('--min-valid-seconds', type=int, metavar='S',
                        help='with a matches mode, require more than S seconds left (0 to 86400)')
    parser.add_argument('--api-port', type=int, default=8765, help='local control API port')
    files = parser.add_mutually_exclusive_group()
    files.add_argument('--resume', metavar='FILE', help='private measurement cursor for this set of jobs')
    files.add_argument('--match-checkpoint', metavar='FILE',
                       help='start a match wait with a new private checkpoint')
    files.add_argument('--resume-matches', metavar='FILE',
                       help='continue a match wait with the same key, ordered jobs, options and remaining limits')
    parser.add_argument('--format', choices=('summary', 'jsonl'), default='summary')
    parser.add_argument('--wait-s', type=int, default=12, help='long poll or local digest interval in seconds, 1 to 15')
    parser.add_argument('--max-seconds', type=int, default=300, help='overall timeout, 1 to 3600')
    parser.add_argument('--max-requests', type=int, default=120, help='all attempts, 1 to 1000')
    parser.add_argument('--max-events', type=int, default=1000, help='delivered results, 1 to 10000')
    parser.add_argument('--max-bytes', type=int, default=8 * 1024**2, help='response body budget, up to 64 MiB')
    parser.add_argument('--retries', type=int, default=3, help='total transient retries, 0 to 10')
    return parser


def _require(ok, code='invalid_response'):
    if not ok:
        raise WatchError(code)


def _number(value):
    return type(value) is int and 0 <= value < 2**63


def _decode(raw, error='invalid_response'):
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise WatchError(error) from None
    _require(isinstance(value, dict), error)
    return value


def _sequence(job, cursor):
    if cursor is None:
        return 0
    _require(type(cursor) is str and 0 < len(cursor) <= 512, 'invalid_resume')
    try:
        stream, seq, _ = apiv1.decode_cursor(cursor)
    except (apiv1.ApiError, OverflowError):
        raise WatchError('invalid_resume') from None
    _require(stream == 'results:' + job and 0 < seq < 2**63
             and cursor == apiv1.encode_cursor(stream, seq), 'invalid_resume')
    return seq


def _private(path):
    if not os.path.lexists(path):
        return None
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
             and not getattr(info, 'st_file_attributes', 0) & 0x400
             and (os.name == 'nt' or info.st_uid == os.geteuid()), 'invalid_resume')
    return info


@contextmanager
def _private_file(resume, *, read_only=False):
    """Hold one lock across validation and atomic updates for either file format."""
    raw = os.fspath(resume)
    _require(isinstance(raw, str) and raw and raw != '-' and raw.isprintable()
             and '://' not in raw and not raw.startswith(('//', '\\\\')), 'invalid_resume')
    path = Path(raw).absolute()
    _require(path.name and ':' not in path.name and '..' not in path.parts, 'invalid_resume')
    if sys.platform == 'darwin':
        _require(not path.is_relative_to('/Volumes') and not path.parent.resolve().is_relative_to('/Volumes'),
                 'invalid_resume')
    parent = path.parent.lstat()
    _require(stat.S_ISDIR(parent.st_mode) and not getattr(parent, 'st_file_attributes', 0) & 0x400
             and (os.name == 'nt' or (parent.st_uid == os.geteuid() and not parent.st_mode & 0o022)),
             'invalid_resume')
    lock = path.with_name(path.name + '.lock')
    lock_info = _private(lock)
    # A copied checkpoint may have no companion lock. Inspection must not
    # create one or initialize an empty Windows lock file.
    skip_lock = read_only and (lock_info is None or (os.name == 'nt' and not lock_info.st_size))
    with nullcontext() if skip_lock else maintenance.exclusive_lock(lock):
        saved = None
        stamp = _private(path)
        if stamp is not None:
            _require(stamp.st_size <= _FILE and (os.name == 'nt' or not stamp.st_mode & 0o077), 'invalid_resume')
            fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
            with os.fdopen(fd, 'rb') as handle:
                _require(os.path.samestat(stamp, os.fstat(fd)), 'invalid_resume')
                raw = handle.read(_FILE + 1)
                _require(len(raw) <= _FILE, 'invalid_resume')
                saved = _decode(raw, 'invalid_resume')
        if read_only:
            yield saved, None
            return

        def save(record):
            nonlocal stamp
            content = (json.dumps(record, allow_nan=False) + '\n').encode('ascii')
            _require(len(content) <= _FILE and os.path.samestat(parent, path.parent.lstat()), 'resume_changed')
            tmp = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.watch-', delete=False) as out:
                    tmp = out.name
                    _require(out.write(content) == len(content), 'resume_write_failed')
                    out.flush()
                    os.fsync(out.fileno())
                current = _private(path)
                _require((stamp is None and current is None) or
                         (stamp is not None and current is not None and os.path.samestat(stamp, current)
                          and stamp.st_mtime_ns == current.st_mtime_ns), 'resume_changed')
                os.replace(tmp, path)
                tmp = None
                stamp = _private(path)
            finally:
                if tmp is not None:
                    os.unlink(tmp)

        yield saved, save


@contextmanager
def _positions(resume, ids, port):
    positions = dict.fromkeys(ids, 0)
    if resume is None:
        yield positions, lambda: None
        return
    with _private_file(resume) as (saved, publish):
        if saved is not None:
            _require(set(saved) == {'schema', 'port', 'cursors'} and saved['schema'] == _SCHEMA
                     and type(saved['port']) is int and saved['port'] == port
                     and isinstance(saved['cursors'], dict) and saved['cursors'].keys() == positions.keys(),
                     'invalid_resume')
            positions.update({job: _sequence(job, token) for job, token in saved['cursors'].items()})

        def save():
            cursors = {job: apiv1.encode_cursor('results:' + job, seq) if seq else None
                       for job, seq in positions.items()}
            publish(dict(schema=_SCHEMA, port=port, cursors=cursors))

        yield positions, save


def _recovery(data, counts):
    """Project fixed codes and bounded numeric evidence only. Never infer readiness from the clock."""
    _require(isinstance(data, dict))
    status = data.get('status')
    state = counts['state']
    _require(status in ('eligible', 'wait', 'rate', 'spent', 'changed', 'history', 'not_recorded'))
    result = dict(status=status, can_resume=None if status == 'not_recorded' else status == 'eligible')
    if 'until' in data:
        _require(status == 'wait' and _timestamp(data['until']) and 0 < data['until'] <= 253402300799)
        result['until'] = data['until']
    if status == 'not_recorded' or status == 'changed' and 'services' not in data:
        _require(not (data.keys() & {'stop_reason', 'remaining', 'finished', 'total', 'services'}))
        return result

    _require(state in ('paused', 'succeeded', 'partial'))
    if status in ('eligible', 'wait'):
        _require(state == 'paused' and counts['unfinished'] > 0)
    if status == 'history':
        _require(state != 'paused')
    reason = data.get('stop_reason')
    _require(reason in ('NETWORK_UNCERTAIN', 'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE',
                        'INCONCLUSIVE', 'RATE_LIMITED', 'complete', 'partial'))
    _require(all(_number(data.get(k)) and data[k] == counts[k] for k in ('finished', 'total')))
    balance = data.get('remaining')
    _require(isinstance(balance, dict))
    remaining = {}
    for key in ('requests', 'bytes', 'seconds'):
        if key in balance:
            _require(_timestamp(balance[key]) if key == 'seconds' else _number(balance[key]))
            remaining[key] = balance[key]
    if status in ('eligible', 'wait'):
        _require(reason != 'RATE_LIMITED' and all(v > 0 for v in remaining.values()))
    if status == 'spent':
        _require(0 in remaining.values() and counts['unfinished'] > 0)

    from ..health import summary as target_health

    services = data.get('services')
    _require(isinstance(services, list) and 1 <= len(services) <= 20)
    history = []
    for service in services:
        _require(isinstance(service, dict))
        windows = service.get('windows')
        _require(isinstance(windows, list) and 1 <= len(windows) <= 20
                 and (not history or len(windows) == len(history[0]['windows'])))
        samples = []
        for window in windows:
            _require(isinstance(window, dict) and 'event' in window)
            finding = window.get('finding')
            _require(finding in ('passed', 'pending', 'unknown', 'transport', 'connection', 'unstable',
                                 'rate_limit', 'http_502', 'http_503', 'http_504'))
            samples.append(dict(finding=finding))
        events = target_health._events(samples, target_health._GATEWAYS | {'connection'}, timed=False)
        _require(all(_number(service.get(k)) and service[k] == v for k, v in events.items())
                 and all(sample['event'] == row['event'] for sample, row in zip(samples, windows)))
        history.append(dict(windows=samples, **events))
    return dict(result, stop_reason=reason, finished=counts['finished'], total=counts['total'],
                remaining=remaining, services=history)


def _progress(raw, ids, *, eta=False, recovery=False):
    page = _decode(raw)
    items = page.get('items')
    _require(isinstance(items, list) and len(items) == len(ids) == page.get('requested'))
    result = {}
    for job, item in zip(ids, items):
        _require(isinstance(item, dict) and item.get('id') == job)
        _require(item.get('status') == 200, 'job_unavailable')
        result[job] = _counts(item)
        if recovery:
            counts = result[job]
            counts['kind'] = item['kind']
            if 'pause_reason' in item:
                _require(counts['state'] == 'paused'
                         and item['pause_reason'] in ('paused_by_user', 'heartbeat_timeout'))
                counts['pause_reason'] = item['pause_reason']
            counts['recovery'] = _recovery(item.get('recovery'), counts)
        if eta and item['kind'] == 'run':
            result[job]['eta'] = _forecast(item.get('eta'), result[job].get('staged'))
    if recovery:
        totals = page.get('totals')
        _require(_number(page.get('requested')) and _number(page.get('visible'))
                 and page['visible'] == len(ids) and isinstance(totals, dict))
        for field in ('finished', 'unfinished', 'total'):
            _require(_number(totals.get(field)) and totals[field] == sum(row[field] for row in result.values()))
    return result


def _counts(item):
    _require(item.get('kind') in _KINDS, 'unsupported_job')
    state, progress = item.get('state'), item.get('progress')
    _require(isinstance(state, str) and state in jobs.JOB_STATES and isinstance(progress, dict))
    counts = {k: progress.get(k) for k in ('total', 'finished', 'unfinished', 'last_seq')}
    by_state = progress.get('by_state')
    _require(all(map(_number, counts.values())) and counts['total'] == counts['finished'] + counts['unfinished']
             and isinstance(by_state, dict) and all(map(_number, by_state.values()))
             and sum(by_state.values()) == counts['total']
             and sum(by_state.get(k, 0) for k in jobs.TERMINAL_ITEM_STATES) == counts['finished'])
    if 'staged' in item:
        _require(item['kind'] == 'run')
        counts['staged'] = _staged_counts(item['staged'])
    return dict(state=state, measured=by_state.get('done', 0) + by_state.get('unreachable', 0), **counts)


def _staged_counts(staged):
    """Project only numeric progress. Do not copy untrusted metadata to the output."""
    def counters(source):
        _require(isinstance(source, dict))
        data = {field: source.get(field) for field in ('bytes_saved', 'bytes_total', 'bytes_remaining')}
        data.update((field, source[field]) for field in
                    ('candidates_saved', 'candidates_total', 'candidates_remaining') if field in source)
        _require(all(map(_number, data.values())) and data['bytes_total'] > 0
                 and data['bytes_saved'] + data['bytes_remaining'] == data['bytes_total'])
        if 'candidates_total' in data and 'candidates_saved' in data:
            _require(data.get('candidates_remaining') == data['candidates_total'] - data['candidates_saved'])
        else:
            _require('candidates_remaining' not in data)
        return data

    data = counters(staged)
    done, total = staged.get('inputs_done'), staged.get('inputs_total')
    _require(_number(done) and _number(total) and done <= total and 1 <= total <= 128)
    data.update(inputs_done=done, inputs_total=total)
    if 'current' in staged:
        current = counters(staged['current'])
        index = staged['current'].get('index')
        _require(_number(index) and 1 <= index <= total and done < total
                 and 0 < current['bytes_saved'] <= data['bytes_saved']
                 and 0 < current['bytes_remaining'] <= data['bytes_remaining'])
        data['current'] = dict(index=index, **current)
    return data


def _forecast(data, staged):
    """Project the aggregate forecast only. Even reason strings come from a fixed vocabulary."""
    def fields(source, counts, measures):
        values = {}
        for name in counts:
            _require(name in source and (source[name] is None or _number(source[name])))
            values[name] = source[name]
        for name in measures:
            _require(name in source)
            value = source[name]
            _require(value is None or type(value) in (float, int) and 0 <= value < float('inf'))
            values[name] = value
        return values

    def reason(source, name, choices):
        key = 'eta_' + name + '_reason'
        _require(key in source)
        value = source[key]
        _require(value in choices if source['eta_' + name + '_s'] is None else value is None)
        return value

    _require(isinstance(data, dict) and data.get('state') in jobs.JOB_STATES
             and 'count_what' in data and data['count_what'] in ('endpoint', 'ip', 'exit', None))
    result = fields(data, ('checked', 'pending', 'requested', 'found', 'remaining', 'new_checks', 'reused_checks'),
                    ('active_s', 'checks_per_s', 'new_share', 'reused_share', 'eta_goal_s', 'eta_queue_s'))
    common = ('paused', 'not_running', 'awaiting_checkpoint', 'insufficient_samples')
    check = common + ('collecting', 'cli_batch_journal')
    result.update(state=data['state'], count_what=data['count_what'],
                  eta_queue_reason=reason(data, 'queue', check),
                  eta_goal_reason=reason(data, 'goal', check + ('no_goal', 'target_unreachable', 'no_matches')))
    if staged is not None or 'staged' in data:
        read = data.get('staged')
        _require(_staged_counts(read) == staged)
        forecast = fields(read, ('budget_bytes_remaining', 'budget_shortfall_bytes'),
                          ('active_s', 'bytes_per_s', 'candidates_per_s', 'eta_read_s'))
        choices = common + ('insufficient_byte_budget', 'budget_exhausted', 'read_stopped')
        result['staged'] = dict(staged, **forecast, eta_read_reason=reason(read, 'read', choices))
    return result


def _timestamp(value):
    return type(value) in (float, int) and 0 <= value < 2**53


def _matches(detail, job, **filters):
    """Validate a private snapshot before emitting any part of it."""
    _require(detail.get('id') == job and detail.get('kind') in ('run', 'recheck'))
    scope = detail.get('scope')
    _require(isinstance(scope, dict) and isinstance(scope.get('filters'), dict))
    flags = scope['filters']
    _require(flags.get('no_sources') is True and isinstance(flags.get('find_request'), str)
             and flags['find_request'], 'unsupported_job')
    _require(all(detail.get(k) and detail[k] == scope.get(k)
                 for k in ('collection_id', 'profile_id', 'profile_revision')))
    return _selection(detail.get('matches'), job, **filters)


def _match_items(rows, at, reused, *, sort=None, max_latency_ms=None):
    from ..checks.engine import normalize_custom

    items, seen = [], set()
    for row in rows:
        _require(isinstance(row, dict))
        address, country = row.get('proxy'), row.get('country')
        checked, until = row.get('checked_at'), row.get('valid_until')
        _require(isinstance(address, str) and address not in seen and '@' not in address
                 and '%' not in address and normalize_custom(address) == address
                 and (country is None or isinstance(country, str) and re.fullmatch('[A-Z]{2}', country))
                 and _timestamp(checked) and _timestamp(until) and checked <= at < until
                 and type(row.get('reused')) is bool)
        seen.add(address)
        item = dict(proxy=address, country=country, checked_at=checked, valid_until=until, reused=row['reused'])
        if sort or max_latency_ms is not None:
            if 'latency_ms' in row:
                ms = row['latency_ms']
                _require(type(ms) in (float, int) and 0 <= ms <= sys.float_info.max)
                item['latency_ms'] = ms
            if max_latency_ms is not None:
                _require(item.get('latency_ms', float('inf')) <= max_latency_ms)
        items.append(item)
    if sort == 'latency':
        from ..own.search.matches import order
        _require(items == sorted(items, key=order(sort)))
    _require(sum(item['reused'] for item in items) == reused)
    return items


def _rating_fields(snapshot, stable_only):
    if not stable_only:
        return {}
    # Never accept an ordinary list from a listener that ignored the filter.
    _require(snapshot.get('stable_only') is True)
    fields = dict(stable_only=True)
    if snapshot['found'] or 'history_until' in snapshot:
        until = snapshot.get('history_until')
        _require(_timestamp(until) and snapshot['as_of'] < until)
        _require(time.time() < until, 'matches_expired')
        fields['history_until'] = until
    return fields


def _selection(snapshot, job, *, sort=None, max_latency_ms=None, min_valid_seconds=0, stable_only=False):
    _require(isinstance(snapshot, dict))
    rows, at = snapshot.get('items'), snapshot.get('as_of')
    found, missing, reused = (snapshot.get(k) for k in ('found', 'missing', 'reused'))
    _require(isinstance(rows, list) and _timestamp(at) and all(map(_number, (found, missing, reused)))
             and len(rows) == found and 1 <= found + missing <= 1000)
    items = _match_items(rows, at, reused, sort=sort, max_latency_ms=max_latency_ms)
    # A reply can outlive a measurement in transit.
    now = time.time()
    _require(at <= now, 'clock_rollback')
    current = [item for item in items if now + min_valid_seconds < item['valid_until']]
    return dict(type='matches', job_id=job, as_of=at, items=current, found=len(current),
                missing=found + missing - len(current), reused=sum(item['reused'] for item in current),
                **_rating_fields(snapshot, stable_only))


def _events(raw, job, after):
    """Validate a whole finite page before delivering any of it. Journal sequences can have gaps."""
    if not raw:
        return []
    _require(raw.endswith(b'\n\n'), 'short_stream')
    _require(raw.count(b'\n\n') <= _PAGE)
    stream = 'results:' + job
    events = []
    for frame in raw[:-2].split(b'\n\n'):
        lines = frame.split(b'\n')
        if b'event: session.closed' in lines:
            raise WatchError('access_denied')
        _require(len(lines) == 3 and lines[1] == b'event: check.result' and lines[2].startswith(b'data: '))
        event = _decode(lines[2][6:])
        seq, data = event.get('seq'), event.get('data')
        _require(_number(seq) and seq > after and event.get('job_id') == job
                 and event.get('stream') == stream and event.get('type') == 'check.result'
                 and lines[0] == b'id: ' + apiv1.encode_cursor(stream, seq).encode('ascii')
                 and isinstance(data, dict) and data.get('state') in ('done', 'unreachable')
                 and type(data.get('reused')) is bool)
        row = dict(type='check.result', job_id=job, seq=seq, state=data['state'], reused=data['reused'])
        for key in ('passed', 'confirmed', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability'):
            if key not in data:
                continue
            value = data[key]
            if key in ('confirmed', 'passed'):
                _require(type(value) is bool and not (key == 'passed' and data['reused']))
            else:
                _require(type(value) in (float, int) and 0 <= value < 2**53)
            row[key] = value
        events.append(row)
        after = seq
    return events


def _digest(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value)


def _wait_header(saved):
    _require(saved is not None, 'checkpoint_missing')
    fields = {'schema', 'deadline', 'updated', 'requests', 'budget', 'retries',
              'retry_at', 'delay', 'scope', 'seq', 'closed', 'mac'}
    schema = saved.get('schema')
    if schema == _GROUP_WAIT_SCHEMA:
        fields.update(('as_of', 'refilled'))
    elif schema in (_UNION_WAIT_SCHEMA, _CONSUMER_SCHEMA):
        fields.update(('as_of', 'found'))
        if schema == _CONSUMER_SCHEMA:
            fields.add('pending')
    else:
        _require(schema == _WAIT_SCHEMA, 'invalid_checkpoint')
    _require(saved.keys() == fields and _digest(saved['mac']), 'invalid_checkpoint')
    return schema


def _inspect_matches(path):
    """Describe local constraints only. No key or caller options are available to verify the MAC."""
    try:
        with _private_file(path, read_only=True) as (saved, _):
            schema = _wait_header(saved)
            group = schema != _WAIT_SCHEMA
    except (OSError, RuntimeError, TypeError, ValueError):
        raise WatchError('resume_unavailable') from None

    # Treat every field as untrusted. Never echo identifiers, journal
    # positions, timestamps, digests or the source path.
    updated, deadline, retry_at = saved['updated'], saved['deadline'], saved['retry_at']
    bound = saved['scope'] is not None
    _require(all(map(_timestamp, (updated, deadline, retry_at))) and deadline - updated <= 3600
             and retry_at <= deadline and type(saved['delay']) is int
             and saved['delay'] in ((2, 4, 8) if retry_at else (1,))
             and type(saved['closed']) is bool and (not bound or _digest(saved['scope'])),
             'invalid_checkpoint')
    for name, cap in (('requests', 1000), ('budget', 64 * 1024**2), ('retries', 10)):
        _require(_number(saved[name]) and saved[name] <= cap, 'invalid_checkpoint')
    seq = saved['seq']
    if group:
        _require(isinstance(seq, list) and len(seq) <= apiv1.BATCH_LIMIT and all(map(_number, seq))
                 and bool(seq) == bound and _timestamp(saved['as_of']) and saved['as_of'] <= updated
                 and (bound or not saved['as_of']), 'invalid_checkpoint')
        if schema in (_UNION_WAIT_SCHEMA, _CONSUMER_SCHEMA):
            found = saved['found']
            _require(found is None or bound and _number(found) and found <= 1000, 'invalid_checkpoint')
            if schema == _CONSUMER_SCHEMA:
                pending = saved['pending']
                _require(pending is None or bound and (
                    pending == 'final' or isinstance(pending, list) and len(pending) == 2
                    and _number(pending[0]) and pending[0] <= 1000
                    and _timestamp(pending[1]) and pending[1] <= saved['as_of']), 'invalid_checkpoint')
        else:
            _require(type(saved['refilled']) is bool and (bound or not saved['refilled']), 'invalid_checkpoint')
    else:
        _require(_number(seq) and (bound or seq == 0), 'invalid_checkpoint')

    now = time.time()
    blockers = []
    if saved['closed']:
        blockers.append('checkpoint_closed')
    if now < updated:
        blockers.append('clock_rollback')
    elif now >= deadline:
        blockers.append('time_limit')
    elif retry_at == deadline:
        blockers.append('retry_at_deadline')
    if not saved['requests']:
        blockers.append('request_limit')
    if not saved['budget']:
        blockers.append('byte_limit')
    report = dict(type='matches.checkpoint', authenticated=False,
                  mode='snapshot-matches' if group else 'matches', job_count=(len(seq) or None) if group else 1,
                  bound=bound, closed=saved['closed'], blockers=blockers,
                  remaining_seconds=None if now < updated else max(0, math.ceil(deadline - now)),
                  retry_after_seconds=None if now < updated else max(0, math.ceil(retry_at - now)),
                  remaining_requests=saved['requests'], remaining_bytes=saved['budget'],
                  remaining_retries=saved['retries'],
                  resume_requires=['same_workspace', 'same_key', 'same_port', 'same_ordered_jobs',
                                   'same_mode', 'same_options_and_limits', 'fresh_authorized_snapshot'])
    if schema == _GROUP_WAIT_SCHEMA:
        report['refilled'] = saved['refilled']
    elif schema == _UNION_WAIT_SCHEMA:
        report['mode'] = 'watch-match-union'
    elif schema == _CONSUMER_SCHEMA:
        report['mode'] = 'consume-match-union'
        report['pending'] = saved['pending'] is not None
    return report


class _MatchWait:
    """Account for a single wait across restarts without persisting its selection."""

    def __init__(self, file, resuming, key, options, max_seconds, requests, budget, retries, *, schema=_WAIT_SCHEMA):
        saved, self.publish = file
        # Only the caller supplies the port, jobs and options. A file cannot
        # redirect the reader or change even one limit.
        self.key = hmac.digest(key.encode('ascii'), self._encode(
            [schema, options, max_seconds, requests, budget, retries]), 'sha256')
        now = time.time()
        self.state = dict(schema=schema, deadline=now + max_seconds, updated=now, requests=requests,
                          budget=budget, retries=retries, retry_at=0, delay=1, scope=None, seq=0, closed=False)
        if schema == _GROUP_WAIT_SCHEMA:
            self.state.update(seq=[], as_of=0, refilled=False)
        elif schema in (_UNION_WAIT_SCHEMA, _CONSUMER_SCHEMA):
            self.state.update(seq=[], as_of=0, found=None)
            if schema == _CONSUMER_SCHEMA:
                self.state.update(pending=None)
        if not resuming:
            _require(saved is None, 'checkpoint_exists')
            return
        _require(_wait_header(saved) == schema, 'invalid_checkpoint')
        signature = saved.pop('mac')
        _require(hmac.compare_digest(signature, self._sign(saved)), 'checkpoint_mismatch')
        _require(not saved['closed'], 'checkpoint_closed')
        _require(now >= saved['updated'], 'clock_rollback')
        self.state = saved

    @staticmethod
    def _encode(value):
        try:
            return json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':')).encode('ascii')
        except (RecursionError, ValueError):
            raise WatchError('invalid_checkpoint') from None

    def _sign(self, value):
        return hmac.digest(self.key, self._encode(value), 'sha256').hex()

    def remaining(self):
        now = time.time()
        _require(now >= self.state['updated'], 'clock_rollback')
        seconds = self.state['deadline'] - now
        _require(seconds > 0, 'time_limit')
        return seconds

    def save(self, **changes):
        now = time.time()
        _require(now >= self.state['updated'], 'clock_rollback')
        self.state.update(updated=now, **changes)
        self.publish(dict(self.state, mac=self._sign(self.state)))

    def bind(self, detail, seq):
        # Bind only immutable job metadata. Never sign or store the result list.
        _require(_timestamp(detail.get('created_at')) and isinstance(detail.get('input_digest'), str))
        scope = self._sign([detail[k] for k in ('id', 'kind', 'created_at', 'input_digest', 'scope')])
        _require(self.state['scope'] in (None, scope), 'checkpoint_mismatch')
        _require(seq >= self.state['seq'], 'cursor_ahead')
        if self.state['scope'] is None or seq != self.state['seq']:
            self.save(scope=scope, seq=seq)

    def bind_group(self, identity, batch, result=None):
        _require(isinstance(identity, str) and re.fullmatch('[0-9a-f]{64}', identity))
        scope = self._sign(identity)
        _require(self.state['scope'] in (None, scope), 'checkpoint_mismatch')
        seq = [item['progress']['last_seq'] for item in batch]
        previous = self.state['seq']
        if previous:
            _require(all(new >= old for new, old in zip(seq, previous, strict=True)), 'cursor_ahead')
        stamp = batch[0]['as_of']
        _require(stamp >= self.state['as_of'], 'clock_rollback')
        changes = {}
        if previous != seq or stamp != self.state['as_of']:
            changes.update(scope=scope, seq=seq, as_of=stamp)
        if self.state['schema'] == _CONSUMER_SCHEMA:
            # Record the observed count alongside the journal positions. An
            # earlier count awaiting acknowledgement must be delivered first.
            pending = self.state['pending']
            if pending == 'final' or pending is None and (result.final or result.found != self.state['found']):
                changes['pending'] = _pending_update(result)
        if changes:
            self.save(**changes)


def _pending_update(result):
    # Private selections can only be obtained from a fresh authorized GET.
    return 'final' if result.final else [result.found, result.as_of]


class _LegacyMatches(Exception):
    """The listener explicitly rejected the new selection parameters."""


def _union_error(body, params):
    error = _decode(body).get('error')
    _require(isinstance(error, dict) and isinstance(error.get('details'), dict), 'request_refused')
    details = error['details']
    fields = details.get('fields')
    if (error.get('code') == 'E_VALIDATION_UNKNOWN_FIELD' and details.get('where') == 'query'
            and isinstance(fields, list) and fields
            and all(name in ('until_unique', 'min_per_job') and name in params for name in fields)):
        raise _LegacyMatches
    if error.get('code') == 'E_VALIDATION_FIELD' and details.get('field') in ('until_unique', 'min_per_job'):
        raise WatchError('invalid_limit')
    raise WatchError('request_refused')


class _Reader:
    def __init__(self, client, requests, budget, retries, checkpoint=None, *, events=1000, active=1, key=None):
        self.key = key
        self.events, self.active = events, active
        self.slots = asyncio.Semaphore(_BATCH_PARALLEL) if active > 1 else None
        self.client, self.checkpoint = client, checkpoint
        if checkpoint:
            state = checkpoint.state
            requests, budget, retries = state['requests'], state['budget'], state['retries']
        self.requests, self.budget, self.retries = requests, budget, retries

    async def get(self, path, params, *, stream=None, etag=None):
        media = 'text/event-stream' if stream else 'application/json'
        headers = {'Accept': media}
        if etag:
            headers['If-None-Match'] = etag
        checkpoint = self.checkpoint
        delay = checkpoint.state['delay'] if checkpoint else 1
        while True:
            if checkpoint:
                _require(self.requests > 0, 'request_limit')
                _require(self.budget > 0, 'byte_limit')
                checkpoint.remaining()
                pause = checkpoint.state['retry_at'] - time.time()
                if pause > 0:
                    await asyncio.sleep(pause)
                    checkpoint.remaining()
            if self.key is not None:
                _require(_api_key() == self.key, 'access_denied')
            if checkpoint:
                # A hard stop during I/O must not restore the attempt or its
                # possible body. Refund the unused bytes on an orderly exit.
                checkpoint.save(requests=self.requests - 1, budget=max(0, self.budget - _BODY),
                                retry_at=0, delay=1)
                checkpoint.remaining()
            if self.slots:
                await self.slots.acquire()
            wait = delay
            try:
                # Charge after admission, with no suspension before the debit.
                _require(self.requests > 0, 'request_limit')
                _require(self.budget > 0, 'byte_limit')
                self.requests -= 1
                async with asyncio.timeout(params.get('wait_s', 0) + 5):
                    async with self.client.stream('GET', path, params=params, headers=headers) as reply:
                        code = reply.status_code
                        if code in (401, 403, 407):
                            raise WatchError('access_denied')
                        if code == 404:
                            raise WatchError('job_unavailable')
                        if code == 409 and 'path_cursor' in params:
                            raise WatchError('stale_snapshot')
                        if code == 409 and stream and 'cursor' in params:
                            raise WatchError('expired_cursor')
                        if code == 304 and etag and reply.headers.get('etag') == etag:
                            return None, etag
                        if code in (429, 502, 503, 504):
                            if 'retry-after' in reply.headers:
                                now = time.time()
                                until = retry_after_from_response(reply.headers, now=now)
                                _require(until is not None, 'invalid_retry_after')
                                wait = max(delay, until - now)
                        elif code == 200 or (code == 400 and 'until_unique' in params):
                            _require(reply.headers.get('content-type', '').partition(';')[0].strip().lower() == media
                                     and reply.headers.get('content-encoding', 'identity').lower() == 'identity')
                            if stream:
                                _require(reply.headers.get('x-workbench-stream') == stream)
                            body = bytearray()
                            limit = _PATH_PAGE_BYTES if 'path_service' in params else _BODY
                            async for chunk in reply.aiter_raw():
                                self.budget -= len(chunk)
                                _require(self.budget >= 0 and len(body) + len(chunk) <= limit, 'byte_limit')
                                body.extend(chunk)
                            if code == 400:
                                _union_error(body, params)
                            if stream:
                                if not body or body.endswith(b'\n\n'):
                                    return bytes(body), None
                            elif params.get('digest'):
                                # This strong validator also covers the principal's grants.
                                tag = reply.headers.get('etag', '')
                                _require(_DIGEST_TAG.fullmatch(tag))
                                return bytes(body), tag
                            elif params.get('matches'):
                                tag = reply.headers.get('etag')
                                _require(tag is None or _MATCH_TAG.fullmatch(tag))
                                return bytes(body), tag
                            else:
                                tag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
                                _require(reply.headers.get('etag') == tag)
                                return bytes(body), tag
                        else:
                            raise WatchError('request_refused')
            except (TimeoutError, httpx.TransportError):
                pass
            finally:
                if self.slots:
                    self.slots.release()
                if checkpoint:
                    checkpoint.save(budget=max(0, self.budget))
            if checkpoint and self.retries == 0:
                checkpoint.save(closed=True)
            _require(self.retries > 0, 'retry_limit')
            self.retries -= 1
            delay = min(delay * 2, 8)
            if checkpoint:
                checkpoint.save(retries=self.retries, retry_at=min(checkpoint.state['deadline'], time.time() + wait),
                                delay=delay)
            else:
                await asyncio.sleep(wait)


def _line(item):
    return json.dumps(item, allow_nan=False, separators=(',', ':')) + '\n'


def _write(output, line):
    try:
        _require(output.write(line) == len(line), 'output_failed')
        output.flush()
    except (OSError, ValueError):
        raise WatchError('output_failed') from None


def _emit(output, item):
    _write(output, _line(item))


def _private_snapshot(raw, job, position, checkpoint=None, **filters):
    detail = _decode(raw)
    info = _counts(detail)
    _require(info['last_seq'] >= position, 'cursor_ahead')
    selection = _matches(detail, job, **filters)
    if checkpoint:
        checkpoint.bind(detail, info['last_seq'])
    return info, selection


def _private_progress(raw, job, position, output, previous, *, deadline=None, min_valid_seconds=0, **filters):
    info, selection = _private_snapshot(raw, job, position, min_valid_seconds=min_valid_seconds, **filters)
    # A fresh read can change as_of alone. Retain no addresses between polls.
    while True:
        items = selection['items']
        digest = apiv1.digest_of((items, selection['missing'], selection.get('history_until')))
        line = _line(selection) if digest != previous else None
        expires = min((item['valid_until'] - min_valid_seconds for item in items), default=float('inf'))
        if deadline is not None:
            # A busy batch can cross the cutoff during validation or encoding.
            _require(asyncio.get_running_loop().time() < deadline, 'time_limit')
            now = time.time()
            _require(selection['as_of'] <= now, 'clock_rollback')
            if expires <= now:
                live = [item for item in items if item['valid_until'] - min_valid_seconds > now]
                selection.update(items=live, found=len(live), missing=selection['missing'] + len(items) - len(live),
                                 reused=sum(item['reused'] for item in live))
                continue
        if 'history_until' in selection:
            _require(time.time() < selection['history_until'], 'matches_expired')
            expires = min(expires, selection['history_until'])
        if line is not None:
            _write(output, line)
        return {job: info}, digest, expires


def _deliver_matches(raw, job, position, output, target, minimum, deadline, checkpoint=None, **filters):
    """Deliver exactly one complete selection, never a union of earlier snapshots."""
    info, selection = _private_snapshot(raw, job, position, checkpoint, **filters)
    _require(target <= selection['found'] + selection['missing'], 'invalid_limit')

    def cutoff():
        if checkpoint:
            checkpoint.remaining()
        _require(asyncio.get_running_loop().time() < deadline, 'time_limit')
        now = time.time()
        _require(selection['as_of'] <= now, 'clock_rollback')
        _require(now < selection.get('history_until', math.inf), 'matches_expired')
        return now + minimum

    items = selection['items']
    threshold = cutoff()
    while True:
        items = [item for item in items if item['valid_until'] > threshold]
        if len(items) < target:
            if info['state'] in jobs.TERMINAL_JOB_STATES:
                if checkpoint:
                    checkpoint.save(closed=True)
                raise WatchError('match_shortfall')
            return None
        chosen = items[:target]
        expires = min(item['valid_until'] for item in chosen)
        result = dict(selection, items=chosen, found=target, missing=0,
                      reused=sum(item['reused'] for item in chosen))
        line = _line(result)
        # Serialization can cross a validity boundary. Try the remaining
        # candidates in the same authorized snapshot before polling again.
        threshold = cutoff()
        if expires > threshold:
            _write(output, line)
            _require(expires > cutoff(), 'matches_expired')
            if checkpoint:
                checkpoint.save(closed=True)
                _require(expires > cutoff(), 'matches_expired')
            return result


def _digest_page(raw, ids, *, recurrence=False):
    page = _decode(raw)
    items = page.get('items')
    _require(_number(page.get('requested')) and isinstance(items, list) and len(items) == len(ids) == page['requested'])
    rows = []
    totals = dict(total=0, finished=0, unfinished=0)
    visible = 0
    for job, item in zip(ids, items):
        _require(isinstance(item, dict) and item.get('id') == job and _number(item.get('status')))
        if item['status'] == 404:
            _require(item == dict(id=job, status=404, code='E_STATE_NOT_FOUND'))
            rows.append(dict(job_id=job, status=404, code='E_STATE_NOT_FOUND'))
            continue
        _require(item['status'] == 200 and item.get('kind') in ('check', 'recheck', 'run')
                 and item.get('state') in ('paused', 'succeeded', 'partial') and 'staged' not in item)
        counts = _counts(item)
        _require(item['progress']['by_state'].keys() <= set(jobs.ITEM_STATES))
        try:
            digest = watch_jobs_digest.project(item.get('digest'), counts, item['kind'], recurrence=recurrence)
        except ValueError:
            raise WatchError('invalid_response') from None
        rows.append(dict(job_id=job, status=200, kind=item['kind'], digest=digest, **counts))
        visible += 1
        for counter in totals:
            totals[counter] += counts[counter]
    supplied = page.get('totals')
    _require(_number(page.get('visible')) and page['visible'] == visible and isinstance(supplied, dict)
             and all(_number(supplied.get(k)) and supplied[k] == v for k, v in totals.items()))
    return dict(type='digest.snapshot', requested=len(ids), visible=visible, totals=totals, jobs=rows)


async def _watch_digest(reader, ids, output, once, interval, deadline, *, recurrence=False):
    # Expiry and visibility can change after a job ends. The digest endpoint
    # accepts no long-poll options, so wait locally even after a changed read.
    query = {'ids': ','.join(ids), 'digest': 'true'}
    if recurrence:
        query['recurrence'] = 'true'
    previous = tag = None
    clock = asyncio.get_running_loop().time
    while True:
        raw, tag = await reader.get('jobs/progress', query, etag=tag)
        report = _digest_page(raw, ids, recurrence=recurrence) if raw is not None else previous
        line = _line(report) if report != previous else None
        _require(_api_key() == reader.key, 'access_denied')
        _require(clock() < deadline, 'time_limit')
        if line is not None:
            _write(output, line)
            _require(clock() < deadline, 'time_limit')
            if once:
                return report
            previous = report
        _require(reader.requests > 0, 'request_limit')
        _require(reader.budget > 0, 'byte_limit')
        await asyncio.sleep(interval)


async def _read_paths(reader, job, service, tag, deadline):
    query = {'digest': 'true', 'path_service': service}
    items = []
    header = None
    while True:
        _require(asyncio.get_running_loop().time() < deadline, 'time_limit')
        raw, current = await reader.get('jobs/' + job, query, etag=tag if not items else None)
        if raw is None:
            _require(not items and tag and tag == current)
            return None, tag
        _require(type(current) is str and _DIGEST_TAG.fullmatch(current))
        try:
            summary, source, limit, rows, cursor = watch_jobs_digest.path_page(
                _decode(raw), job, service, len(items), items[-1]['item'] if items else 0)
        except ValueError:
            raise WatchError('invalid_response') from None
        if not items:
            _require(current != tag)
            header, tag = (summary, source, limit), current
            _require(summary['total'] <= reader.events, 'event_limit')
        else:
            _require(header == (summary, source, limit))
        items.extend(rows)
        if cursor is None:
            break
        query['path_cursor'] = cursor
    for group, count in summary['counts'].items():
        _require(sum(row['outcome'] == group for row in items) == count)
    return dict(type='paths.snapshot', job_id=job, path_recovery=dict(summary, items=items)), tag


async def _watch_paths(reader, job, service, output, once, interval, deadline):
    # Validate the entire selection before writing one line. The first page's
    # validator covers the tail, so an unchanged watch needs just one GET.
    clock = asyncio.get_running_loop().time
    output_left = reader.budget
    previous = tag = None
    while True:
        report, tag = await _read_paths(reader, job, service, tag, deadline)
        _require(_api_key() == reader.key, 'access_denied')
        _require(clock() < deadline, 'time_limit')
        if report is not None and report != previous:
            line = _line(report)
            output_left -= len(line)
            _require(output_left >= 0 and len(line) <= _PATH_LINE_BYTES, 'byte_limit')
            reader.events -= max(1, len(report['path_recovery']['items']))
            _require(clock() < deadline, 'time_limit')
            _write(output, line)
            _require(clock() < deadline, 'time_limit')
            if once:
                return report
            previous = report
        _require(reader.events > 0, 'event_limit')
        _require(reader.requests > 0, 'request_limit')
        _require(reader.budget > 0, 'byte_limit')
        await asyncio.sleep(interval)


async def _watch(reader, ids, positions, save, output, mode, wait_s, matches=False,
                 until_matches=None, min_valid_seconds=0, deadline=None, *, eta=False, recovery=False,
                 snapshot_recovery=False, **filters):
    previous, tag = {}, None
    last_selection = None
    expires = float('inf')
    while True:
        started = asyncio.get_running_loop().time()
        if matches:
            query = {'progress': 'true', 'matches': 'true', **filters}
            # Let the server replace short-lived winners before it truncates
            # each queue. Still recheck the deadline at delivery on this host.
            if min_valid_seconds:
                query['min_valid_seconds'] = min_valid_seconds
            # Never park all slots in long polls while other jobs are queued.
            # Also force a fresh snapshot if the local cutoff passed on a 304.
            wait = wait_s
            if (reader.slots or filters.get('stable_only')) and tag:
                wait = min(wait, expires - time.time())
                if wait <= 0:
                    tag = None
            if tag and reader.active <= _BATCH_PARALLEL:
                query['wait_s'] = wait
            raw, tag = await reader.get('jobs/' + ids[0], query, etag=tag)
        else:
            query = {'ids': ','.join(ids), 'wait_s': wait_s if tag else 0}
            if eta:
                query['eta'] = 'true'
            if recovery:
                query['recovery'] = 'true'
            raw, tag = await reader.get('jobs/progress', query, etag=tag)
            if recovery:
                _require(_api_key() == reader.key, 'access_denied')
        unchanged = raw is None
        if raw is not None and until_matches is not None:
            result = _deliver_matches(raw, ids[0], positions[ids[0]], output,
                                      until_matches, min_valid_seconds, deadline, reader.checkpoint, **filters)
            del raw
            if result is not None:
                return result
        elif raw is not None:
            if matches:
                progress, last_selection, expires = _private_progress(
                    raw, ids[0], positions[ids[0]], output, last_selection,
                    deadline=deadline if reader.slots else None, min_valid_seconds=min_valid_seconds, **filters)
                del raw
            else:
                progress = _progress(raw, ids, eta=eta, recovery=recovery)
                if snapshot_recovery:
                    _emit(output, dict(type='recovery.snapshot',
                                       jobs=[dict(job_id=job, **info) for job, info in progress.items()]))
                    return
            # Later CLI batches can still be active after the first job finished.
            terminal = all(row.get('eta', row)['state'] in jobs.TERMINAL_JOB_STATES for row in progress.values())
            pending = {}
            for job, info in progress.items():
                _require(info['last_seq'] >= positions[job], 'cursor_ahead')
                old = previous.get(job)
                if mode == 'summary' and old != info:
                    _emit(output, dict(type='progress', job_id=job, **info))
                if not (eta or recovery) and info['measured'] and (not old or info['measured'] != old['measured']):
                    pending[job] = positions[job]
            replayed = set()
            # One page per job per round keeps a large backlog from starving its peers.
            while pending:
                for job, after in list(pending.items()):
                    stream = 'results:' + job
                    query = {'limit': _PAGE, 'wait_s': 0}
                    if after:
                        query['cursor'] = apiv1.encode_cursor(stream, after)
                    try:
                        page, _ = await reader.get('jobs/' + job + '/results', query, stream=stream)
                    except WatchError as exc:
                        if str(exc) != 'expired_cursor' or job in replayed:
                            raise
                        snapshot, _ = await reader.get('jobs/progress', {'ids': job, 'wait_s': 0})
                        latest = _progress(snapshot, [job])[job]
                        _require(latest['last_seq'] >= positions[job], 'cursor_ahead')
                        replayed.add(job)
                        pending[job] = 0
                        continue
                    events = _events(page, job, after)
                    if len(events) == _PAGE:
                        pending[job] = events[-1]['seq']
                    else:
                        del pending[job]
                    undelivered = [row for row in events if row['seq'] > positions[job]]
                    fresh = undelivered[:reader.events]
                    if not fresh:
                        continue
                    if mode == 'summary':
                        _emit(output, dict(type='results', job_id=job, count=len(fresh),
                                           first_seq=fresh[0]['seq'], last_seq=fresh[-1]['seq'],
                                           passed=sum(row.get('passed') is True for row in fresh),
                                           failed=sum(row.get('passed') is False for row in fresh),
                                           reused=sum(row['reused'] for row in fresh)))
                        positions[job] = fresh[-1]['seq']
                        save()
                    else:
                        for row in fresh:
                            _emit(output, row)
                            positions[job] = row['seq']
                            save()
                    reader.events -= len(fresh)
                    _require(reader.events > 0 or (reader.active == 1 and terminal and not pending
                                                   and len(undelivered) == len(fresh)), 'event_limit')
            if terminal:
                return
            previous = progress
        # Untagged reads and immediate 304s on single-slot servers need a
        # polling floor. Otherwise renew a conditional wait without an added gap.
        if not tag:
            await asyncio.sleep(.5)
        elif unchanged:
            delay = .5 - (asyncio.get_running_loop().time() - started)
            if reader.slots:
                delay = min(delay, expires - time.time())
            if delay > 0:
                await asyncio.sleep(delay)


def _group_progress(page, ids):
    rows = page.get('items')
    _require(type(rows) is list and _number(page.get('requested')) and len(ids) == page['requested'] == len(rows))
    batch = []
    for job, row in zip(ids, rows, strict=True):
        _require(type(row) is dict and row.get('id') == job)
        _require(_number(row.get('status')) and row['status'] == 200, 'job_unavailable')
        _require(row.get('kind') in ('run', 'recheck'), 'unsupported_job')
        batch.append(dict(job_id=job, progress=_counts(row)))
    return batch


def _compact_group(page, batch):
    _require(_digest(page.get('match_scope')) and all('matches' not in row for row in page['items']))
    _require(_number(page.get('visible')) and page['visible'] == len(batch), 'job_unavailable')
    totals = page.get('totals')
    _require(isinstance(totals, dict) and all(
        _number(totals.get(k)) and totals[k] == sum(entry['progress'][k] for entry in batch)
        for k in ('total', 'finished', 'unfinished')))


def _union_rows(page, batch, filters, minimum, limit, target, min_per_job):
    """Validate the compact page, group rows for the watcher and return items in wire order."""
    _compact_group(page, batch)
    _require('intersection' not in page)
    union = page.get('union')
    _require(isinstance(union, dict) and union.get('type') == 'matches.union')
    ready, rows, stamp = union.get('ready'), union.get('items'), union.get('as_of')
    found, missing, reused = (union.get(k) for k in ('found', 'missing', 'reused'))
    _require(type(ready) is bool and type(rows) is list and _timestamp(stamp)
             and all(map(_number, (found, missing, reused))) and found + missing == target)
    _require(stamp <= time.time(), 'clock_rollback')
    rating = _rating_fields(union, filters.get('stable_only'))
    groups = {entry['job_id']: entry for entry in batch}
    for entry in batch:
        entry.update(as_of=stamp, items=[], found=0, missing=0, **rating)
    if not ready:
        # A quota conflict alone can prevent selection even with N distinct candidates.
        _require(not rows and not reused and (missing or min_per_job))
        return []
    _require(not missing and len(rows) == target)
    items = _match_items(rows, stamp, reused, sort=filters.get('sort'), max_latency_ms=filters.get('max_latency_ms'))
    for row, item in zip(rows, items, strict=True):
        job = row.get('job_id')
        _require(type(job) is str and job in groups and 'country' in row
                 and item['valid_until'] > stamp + minimum)
        item['job_id'] = job
        groups[job]['items'].append(item)
    for entry in batch:
        entry['found'] = len(entry['items'])
        _require(min_per_job <= entry['found'] <= limit)
    if not filters.get('sort'):
        from ..own.search.matches import order
        _require(items == [item for entry in batch for item in sorted(entry['items'], key=order(None))])
    return items


def _intersection_query(ids, filters, minimum, limit, target):
    _require(2 <= len(ids) <= apiv1.MATCH_GROUP_LIMIT, 'invalid_jobs')
    _require(type(target) is int and 1 <= target and target * len(ids) <= apiv1.MATCH_TOTAL_LIMIT
             and (limit is None or type(limit) is int and target <= limit <= apiv1.MATCH_TOTAL_LIMIT), 'invalid_limit')
    query = _snapshot_query(ids, filters, minimum, limit)
    query['intersection_want'] = target
    return query


async def _intersection(reader, ids, query, filters, *, etag=None, wait_s=0):
    """Read one bounded snapshot. Never join ordinary responses or different polls locally."""
    from ..own.search.matches import order

    params = dict(query, wait_s=wait_s) if etag and wait_s else query
    raw, tag = await reader.get('jobs/progress', params, etag=etag)
    if raw is None:
        return NotModified(tag)
    page = _decode(raw)
    _compact_group(page, _group_progress(page, ids))
    common = page.get('intersection')
    _require('union' not in page and isinstance(common, dict) and common.get('type') == 'matches.intersection')
    ready, rows, at = (common.get(k) for k in ('ready', 'items', 'as_of'))
    found, missing, reused = (common.get(k) for k in ('found', 'missing', 'reused'))
    _require(type(ready) is bool and type(common.get('at_limit')) is bool
             and _timestamp(at) and all(map(_number, (found, missing, reused)))
             and found + missing == query['intersection_want'] and ready == (missing == 0)
             and type(rows) is list and len(rows) == (found if ready else 0))
    _require(all(type(row) is dict and 'country' in row and 'job_id' not in row for row in rows))
    items = _match_items(rows, at, reused, sort=filters.get('sort'), max_latency_ms=filters.get('max_latency_ms'))
    if not filters.get('sort'):
        _require(items == sorted(items, key=order(None)))
    _require(at <= time.time(), 'clock_rollback')
    rating = _rating_fields(common, filters.get('stable_only'))
    return CommonMatches(ready, at, found, missing, reused, common['at_limit'],
                         tuple(CommonItem(**item) for item in items), tag, **rating)


def _snapshot_rows(raw, ids, filters, minimum, limit, *, unique=False, union_target=None, min_per_job=0):
    """Validate every address in the batch before exposing any."""
    page = _decode(raw)
    batch = _group_progress(page, ids)
    if union_target is not None:
        _union_rows(page, batch, filters, minimum, limit, union_target, min_per_job)
        return batch, False, False, page['match_scope']
    if unique:
        _require(_number(page.get('visible')) and page['visible'] == len(ids), 'job_unavailable')
    _require('union' not in page and 'intersection' not in page)
    rows = page['items']
    terminal_shortfall = aged = False
    for entry, row in zip(batch, rows, strict=True):
        selection = _selection(row.get('matches'), entry['job_id'], min_valid_seconds=minimum, **filters)
        _require(selection['found'] + selection['missing'] <= (limit or 1000))
        if selection['found'] < row['matches']['found']:
            aged = True
        if entry['progress']['state'] in jobs.TERMINAL_JOB_STATES and row['matches']['missing']:
            terminal_shortfall = True
        entry.update(selection)
    stamp = batch[0]['as_of']
    _require(all(item['as_of'] == stamp for item in batch))
    _require(sum(row['matches']['found'] for row in rows) <= 1000)
    return batch, terminal_shortfall, aged, page.get('match_scope')


def _deliver_snapshot(batch, sink, minimum, deadline, target, *, refill=False, checkpoint=None,
                      unique=False, sort=None, aged=False, min_per_job=0, compact=False):
    stamp = batch[0]['as_of']
    history_until = min(item.get('history_until', math.inf) for item in batch)

    def checked_time():
        if checkpoint:
            checkpoint.remaining()
        _require(asyncio.get_running_loop().time() < deadline, 'time_limit')
        now = time.time()
        _require(now >= stamp, 'clock_rollback')
        _require(now < history_until, 'matches_expired')
        return now

    while True:
        if unique:
            record = _unique_matches(batch, target, sort, min_per_job)
            if record and batch[0].get('stable_only'):
                record.update(stable_only=True, history_until=history_until)
        elif not target or all(item['found'] == target for item in batch):
            record = dict(type='matches.snapshot', as_of=stamp, jobs=batch)
        else:
            record = None
        line = _line(record) if record else None
        now = checked_time()
        expired = False
        expires = history_until
        for item in batch:
            live = [row for row in item['items'] if row['valid_until'] > now + minimum]
            if len(live) != item['found']:
                expired = True
                item.update(items=live, found=len(live), missing=item['missing'] + item['found'] - len(live),
                            reused=sum(row['reused'] for row in live))
            for row in live:
                expires = min(expires, row['valid_until'] - minimum)
        if expired:
            if compact and refill:
                return False, None
            aged = True
            continue
        if not record:
            terminal = [item for item in batch if item['progress']['state'] in jobs.TERMINAL_JOB_STATES]
            short = len(terminal) == len(batch) if unique else any(item['found'] < target for item in terminal)
            if min_per_job and not short:
                # A compact shortfall hides which jobs conflict. Only the
                # full group can distinguish a live deficit from a terminal one.
                if compact and terminal:
                    return False, _NEED_LISTS
                # Live jobs cannot make up a deficit shared by finished jobs.
                short = _quota_owners(terminal, min_per_job) is None
            if not short:
                return False, expires
            # A terminal job can still have a replacement behind the server cap.
            if refill and (aged or not unique):
                return False, None
            if checkpoint:
                checkpoint.save(closed=True)
            raise WatchError('match_shortfall')
        if unique:
            expires = min(row['valid_until'] - minimum for row in record['items'])
        _write(sink, line)
        if target:
            _require(checked_time() < expires, 'matches_expired')
            if checkpoint:
                checkpoint.save(closed=True)
                _require(checked_time() < expires, 'matches_expired')
        return True, expires


def _snapshot_query(ids, filters, minimum, limit, *, target=None, min_per_job=0):
    query = dict(filters, ids=','.join(ids), matches='true')
    if minimum:
        query['min_valid_seconds'] = minimum
    if limit is not None:
        query['match_limit'] = limit
    if target is not None:
        query['until_unique'] = target
        if min_per_job:
            query['min_per_job'] = min_per_job
    return query


async def _snapshot_matches(reader, ids, sink, filters, minimum, limit, deadline, *, target=None, unique=False,
                            wait_s=12, min_per_job=0):
    """A single group validator, one snapshot per read, no cross-poll merging."""
    tag, stamp, expires = None, None, float('inf')
    checkpoint = reader.checkpoint
    refilled = checkpoint.state['refilled'] if checkpoint else False
    # A single permitted read must also supply alternatives if a winner
    # expires locally, and resolve any conflict among finished jobs.
    compact = unique and reader.requests > 1 and not refilled
    full_query = _snapshot_query(ids, filters, minimum, limit)
    query = (_snapshot_query(ids, filters, minimum, limit, target=target, min_per_job=min_per_job)
             if compact else full_query)
    loop = asyncio.get_running_loop()
    while True:
        start = loop.time()
        now = time.time()
        if stamp is not None:
            _require(stamp <= now, 'clock_rollback')
        if now >= expires:
            tag = None
        params = dict(query, wait_s=min(wait_s, expires - now)) if tag else query
        try:
            raw, tag = await reader.get('jobs/progress', params, etag=tag)
        except _LegacyMatches:
            _require(compact and stamp is None, 'request_refused')
            compact, query, tag = False, full_query, None
            continue
        unchanged = raw is None
        if not unchanged:
            batch, terminal_shortfall, aged, identity = _snapshot_rows(
                raw, ids, filters, minimum, limit, unique=unique, union_target=target if compact else None,
                min_per_job=min_per_job)
            del raw
            if unique and not compact:
                caps = [item['found'] + item['missing'] for item in batch]
                _require(sum(caps) >= target and min(caps) >= min_per_job, 'invalid_limit')
            elif target and not unique:
                _require(all(item['found'] + item['missing'] == target for item in batch), 'invalid_limit')
            if checkpoint:
                checkpoint.bind_group(identity, batch)
            stamp = batch[0]['as_of']
            refill = target and not refilled and (unique or not terminal_shortfall)
            delivered, expires = _deliver_snapshot(batch, sink, minimum, deadline, target,
                                                    refill=refill, checkpoint=checkpoint, unique=unique,
                                                    sort=filters.get('sort'), aged=aged, min_per_job=min_per_job,
                                                    compact=compact)
            del batch
            if delivered:
                return
            if expires is _NEED_LISTS:
                compact, query, tag, expires = False, full_query, None, float('inf')
                continue
            if expires is None:
                refilled = True
                if checkpoint:
                    checkpoint.save(refilled=True)
                compact, query = False, full_query
                tag, expires = None, float('inf')
                continue
        _require(reader.requests > 0, 'request_limit')
        if not tag or unchanged:
            pause = min(.5 - (loop.time() - start), expires - time.time())
            if pause > 0:
                await asyncio.sleep(pause)


async def _batch_watch(reader, ids, positions, save, output, mode, wait_s, minimum, deadline, filters):
    # Each job owns its validator, selection digest and replay state. Output and
    # cursor updates never suspend, so one completed page cannot interleave
    # with another job's writes on the same event loop.
    async def follow(job):
        try:
            await _watch(reader, (job,), positions, save, output, mode, wait_s, matches=True,
                         min_valid_seconds=minimum, deadline=deadline, **filters)
        except WatchError as exc:
            if str(exc) != 'request_limit':
                raise
            # Allow other requests already charged to deliver their replies.
            return False
        reader.active -= 1
        return True

    tasks = [asyncio.create_task(follow(job)) for job in ids]
    try:
        _require(all(await asyncio.gather(*tasks)), 'request_limit')
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def _job_ids(job_ids):
    _require(isinstance(job_ids, (list, tuple)) and 1 <= len(job_ids) <= apiv1.BATCH_LIMIT
             and all(type(job) is str and apiv1.ID_PATTERN.fullmatch(job) and job not in ('.', '..')
                     and not job.startswith(('pwk_', 'pwg_')) for job in job_ids)
             and len(set(job_ids)) == len(job_ids), 'invalid_jobs')
    return tuple(job_ids)


def _match_filters(sort, max_latency_ms, min_valid_seconds):
    filters = {}
    if sort is not None:
        _require(type(sort) is str and sort == 'latency', 'invalid_arguments')
        filters['sort'] = sort
    if max_latency_ms is not None:
        _require(type(max_latency_ms) in (int, float) and 0 < max_latency_ms <= 600000, 'invalid_limit')
        filters['max_latency_ms'] = max_latency_ms
    _require(type(min_valid_seconds) is int and 0 <= min_valid_seconds <= 86400, 'invalid_limit')
    return filters


def _union_limit(ids, until_unique, match_limit, min_per_job):
    _require(type(until_unique) is int and 1 <= until_unique <= 1000, 'invalid_limit')
    if match_limit is None:
        match_limit = until_unique
    _require(type(match_limit) is int and 1 <= match_limit <= 1000
             and until_unique <= len(ids) * match_limit, 'invalid_limit')
    if min_per_job is not None:
        _require(type(min_per_job) is int and 1 <= min_per_job <= match_limit
                 and min_per_job * len(ids) <= until_unique, 'invalid_limit')
    return match_limit


def _api_key():
    key = os.environ.get('PROXY_WORKBENCH_KEY', '')
    _require(re.fullmatch(r'[!-~]{1,4096}', key), 'key_required')
    return key


def _api_client(api_port, key, wait_s):
    return httpx.AsyncClient(base_url=f'http://127.0.0.1:{api_port}/v1/', trust_env=False,
                             follow_redirects=False, timeout=wait_s + 5,
                             headers={'Authorization': 'Bearer ' + key, 'Accept-Encoding': 'identity'})


def _union_query(ids, until_unique, match_limit, min_per_job, sort, max_latency_ms, min_valid_seconds,
                 api_port, wait_s):
    limit = _union_limit(ids, until_unique, match_limit, min_per_job)
    filters = _match_filters(sort, max_latency_ms, min_valid_seconds)
    _require(type(api_port) is int and 1 <= api_port <= 65535, 'invalid_limit')
    _require(type(wait_s) in (int, float) and 0 <= wait_s <= 15, 'invalid_limit')
    query = _snapshot_query(ids, filters, min_valid_seconds, limit, target=until_unique, min_per_job=min_per_job)
    return filters, query


def _check_match_time(result, minimum):
    now = time.time()
    _require(now >= result.as_of, 'clock_rollback')
    _require(all(item.valid_until > now + minimum for item in result.items), 'matches_expired')


def _check_common(result, minimum, key):
    _require(_api_key() == key, 'access_denied')
    if isinstance(result, CommonMatches):
        _check_match_time(result, minimum)
        _require(result.history_until is None or time.time() < result.history_until, 'matches_expired')


async def read_match_intersection(job_ids: list[str] | tuple[str, ...], *, intersection_want: int,
                                  match_limit: int | None = None, min_valid_seconds: int = 0,
                                  max_latency_ms: float | None = None, sort: Literal['latency'] | None = None,
                                  stable_only: bool = False, etag: str | None = None,
                                  wait_s: float = 0, api_port: int = 8765) -> CommonMatches | NotModified:
    """Read one common selection from one collection. Use ETags only with the identical request."""
    ids = _job_ids(job_ids)
    filters = _match_filters(sort, max_latency_ms, min_valid_seconds)
    _require(type(stable_only) is bool, 'invalid_arguments')
    if stable_only:
        filters['stable_only'] = True
    query = _intersection_query(ids, filters, min_valid_seconds, match_limit, intersection_want)
    _require(type(api_port) is int and 1 <= api_port <= 65535, 'invalid_limit')
    _require(type(wait_s) in (int, float) and 0 <= wait_s <= 15, 'invalid_limit')
    _require(etag is None or type(etag) is str and _MATCH_TAG.fullmatch(etag), 'invalid_etag')
    key = _api_key()
    async with _api_client(api_port, key, wait_s) as client:
        reader = _Reader(client, requests=1, budget=_BODY, retries=0, key=key)
        result = await _intersection(reader, ids, query, filters, etag=etag, wait_s=wait_s)
    _check_common(result, min_valid_seconds, key)
    return result


async def _print_intersection(reader, ids, query, filters, sink, deadline):
    from dataclasses import asdict

    result = await _intersection(reader, ids, query, filters)
    data = asdict(result)
    del data['etag']
    if not result.stable_only:
        del data['stable_only']
    if result.history_until is None:
        del data['history_until']
    for row in data['items']:
        if row['latency_ms'] is None:
            del row['latency_ms']
    line = _line(dict(type='matches.intersection', **data))
    _require(asyncio.get_running_loop().time() < deadline, 'time_limit')
    _check_common(result, query.get('min_valid_seconds', 0), reader.key)
    _write(sink, line)
    _require(result.ready, 'match_shortfall')


async def _read_union(reader, ids, filters, query, etag, wait_s):
    params = dict(query, wait_s=wait_s) if etag and wait_s else query
    try:
        raw, tag = await reader.get('jobs/progress', params, etag=etag)
    except _LegacyMatches:
        raise WatchError('request_refused') from None
    if raw is None:
        return NotModified(tag)
    page = _decode(raw)
    batch = _group_progress(page, ids)
    minimum = query.get('min_valid_seconds', 0)
    rows = _union_rows(page, batch, filters, minimum, query['match_limit'], query['until_unique'],
                       query.get('min_per_job', 0))
    union = page['union']
    items = tuple(MatchItem(**row) for row in rows)
    terminal = all(entry['progress']['state'] in jobs.TERMINAL_JOB_STATES for entry in batch)
    result = MatchUnion(union['ready'], union['as_of'], union['found'], union['missing'], union['reused'], items, tag,
                        all_terminal=terminal)
    if reader.checkpoint:
        _check_match_time(result, minimum)
        reader.checkpoint.bind_group(page['match_scope'], batch, result)
    return result


async def read_match_union(job_ids: list[str] | tuple[str, ...], *, until_unique: int,
                           min_per_job: int | None = None, match_limit: int | None = None,
                           min_valid_seconds: int = 0, max_latency_ms: float | None = None,
                           sort: Literal['latency'] | None = None, etag: str | None = None,
                           wait_s: float = 0, api_port: int = 8765) -> MatchUnion | NotModified:
    """Read one compact private selection without printing, retrying or caching addresses.

    A shortfall returns ready=False and no items. Only pass an ETag from
    the same query. A matching 304 returns NotModified. Errors raise WatchError.
    """
    ids = _job_ids(job_ids)
    filters, query = _union_query(ids, until_unique, match_limit, min_per_job, sort, max_latency_ms,
                                  min_valid_seconds, api_port, wait_s)
    _require(etag is None or type(etag) is str and _MATCH_TAG.fullmatch(etag), 'invalid_etag')
    async with _api_client(api_port, _api_key(), wait_s) as client:
        reader = _Reader(client, requests=1, budget=_BODY, retries=0)
        result = await _read_union(reader, ids, filters, query, etag, wait_s)
    if isinstance(result, MatchUnion):
        _check_match_time(result, min_valid_seconds)
    return result


async def watch_match_union(job_ids: list[str] | tuple[str, ...], *, until_unique: int,
                            min_per_job: int | None = None, match_limit: int | None = None,
                            min_valid_seconds: int = 0, max_latency_ms: float | None = None,
                            sort: Literal['latency'] | None = None, wait_s: float = 12,
                            max_seconds: float = 300, max_requests: int = 120,
                            api_port: int = 8765, match_checkpoint: str | os.PathLike[str] | None = None,
                            resume_matches: str | os.PathLike[str] | None = None,
                            max_bytes: int | None = None, retries: int | None = None) -> AsyncGenerator[MatchUnion, None]:
    """Yield the first snapshot, changes in distinct count and one final snapshot.

    Use match_checkpoint for a new private file or resume_matches for a fresh
    authorized read with the same options and remaining limits. Close the
    iterator before restarting. No task or request runs between yields.
    Use consume_match_union to acknowledge updates after processing.
    """
    stream = _union_updates(job_ids, acknowledge=False, until_unique=until_unique, min_per_job=min_per_job,
                            match_limit=match_limit, min_valid_seconds=min_valid_seconds, max_latency_ms=max_latency_ms,
                            sort=sort, wait_s=wait_s, max_seconds=max_seconds, max_requests=max_requests,
                            api_port=api_port, match_checkpoint=match_checkpoint, resume_matches=resume_matches,
                            max_bytes=max_bytes, retries=retries)
    async with aclosing(stream):
        async for result in stream:
            yield result


async def consume_match_union(job_ids: list[str] | tuple[str, ...], handler: Callable[[MatchUnion], Awaitable[bool]],
                              *, until_unique: int, **options) -> None:
    """Await handler(update) serially and commit each update only on True.

    Pass watch_match_union options including match_checkpoint or resume_matches.
    Resume replays an unacknowledged count after a fresh authorized read.
    A final selection always comes from a fresh read. Make the handler idempotent.
    """
    _require(callable(handler), 'invalid_arguments')
    stream = _union_updates(job_ids, acknowledge=True, until_unique=until_unique, **options)
    async with aclosing(stream):
        async for result in stream:
            # Run outside the reader's error translation. On failure aclose()
            # injects GeneratorExit at yield, skipping the acknowledgement.
            _require(await handler(result) is True, 'ack_required')


async def _union_updates(job_ids, *, acknowledge, until_unique, min_per_job=None, match_limit=None,
                         min_valid_seconds=0, max_latency_ms=None, sort=None, wait_s=12, max_seconds=300,
                         max_requests=120, api_port=8765, match_checkpoint=None, resume_matches=None,
                         max_bytes=None, retries=None):
    ids = _job_ids(job_ids)
    filters, query = _union_query(ids, until_unique, match_limit, min_per_job, sort, max_latency_ms,
                                  min_valid_seconds, api_port, wait_s)
    _require(type(max_seconds) in (int, float) and 0 < max_seconds <= 3600, 'invalid_limit')
    _require(type(max_requests) is int and 1 <= max_requests <= 1000, 'invalid_limit')
    _require(match_checkpoint is None or resume_matches is None, 'invalid_arguments')
    path = resume_matches if resume_matches is not None else match_checkpoint
    _require(not acknowledge or path is not None, 'invalid_arguments')
    # Without a file or explicit limits keep the original per-response budget
    # and propagate the first transport failure.
    if max_bytes is None:
        max_bytes = 8 * 1024**2 if path is not None else max_requests * _BODY
    else:
        _require(type(max_bytes) is int and 1 <= max_bytes <= 64 * 1024**2, 'invalid_limit')
    if retries is None:
        retries = 3 if path is not None else 0
    _require(type(retries) is int and 0 <= retries <= 10, 'invalid_limit')
    key = _api_key()
    loop = asyncio.get_running_loop()
    try:
        with (_private_file(path) if path is not None else nullcontext()) as file:
            checkpoint = None
            if file is not None:
                options = [api_port, float(wait_s), query]
                schema = _CONSUMER_SCHEMA if acknowledge else _UNION_WAIT_SCHEMA
                checkpoint = _MatchWait(file, resume_matches is not None, key, options,
                                        float(max_seconds), max_requests, max_bytes, retries, schema=schema)
            deadline = loop.time() + (checkpoint.remaining() if checkpoint else max_seconds)
            found = checkpoint.state['found'] if checkpoint else None
            next_read, tag = 0, None
            async with _api_client(api_port, key, wait_s) as client:
                reader = _Reader(client, max_requests, max_bytes, retries, checkpoint, key=key)
                while True:
                    _require(reader.requests > 0, 'request_limit')
                    _require(reader.budget > 0, 'byte_limit')
                    # Never leave a timeout armed while the caller handles a yield.
                    async with asyncio.timeout_at(deadline):
                        if next_read > loop.time():
                            await asyncio.sleep(next_read - loop.time())
                        start = loop.time()
                        _require(start < deadline, 'time_limit')
                        result = await _read_union(reader, ids, filters, query, tag, wait_s)
                        _require(loop.time() < deadline, 'time_limit')
                        _require(_api_key() == key, 'access_denied')
                        if checkpoint:
                            checkpoint.remaining()
                    tag = result.etag
                    next_read = start + .5
                    if isinstance(result, NotModified):
                        continue
                    if acknowledge:
                        pending = checkpoint.state['pending']
                        if pending is None:
                            continue
                        if tag:
                            next_read = 0
                        if isinstance(pending, list) and pending != _pending_update(result):
                            # The authorized read may already show a different count
                            # or a final result. Commit the replay and stage its
                            # successor in the same atomic replacement.
                            count, stamp = pending
                            yield MatchUnion(False, stamp, count, until_unique - count, 0, (), None)
                            changed = result.final or count != result.found
                            checkpoint.save(found=count, pending=_pending_update(result) if changed else None)
                            if not changed:
                                continue
                        _require(loop.time() < deadline, 'time_limit')
                        _require(_api_key() == key, 'access_denied')
                        checkpoint.remaining()
                        _check_match_time(result, min_valid_seconds)
                        yield result
                        checkpoint.save(found=result.found, pending=None, closed=result.final)
                        if result.final:
                            return
                        continue
                    if result.final:
                        break
                    if found != result.found:
                        found = result.found
                        if tag:
                            next_read = 0
                        if checkpoint:
                            checkpoint.save(found=found)
                            checkpoint.remaining()
                        yield result
            # Close the file before handing out the final result, even if the
            # caller returns from the loop immediately without another anext().
            _require(loop.time() < deadline, 'time_limit')
            _require(_api_key() == key, 'access_denied')
            _check_match_time(result, min_valid_seconds)
            if checkpoint:
                checkpoint.remaining()
                checkpoint.save(closed=True)
                checkpoint.remaining()
                _check_match_time(result, min_valid_seconds)
    except TimeoutError:
        raise WatchError('time_limit') from None
    except (OSError, RuntimeError, TypeError, ValueError):
        raise WatchError('resume_unavailable') from None
    yield result


async def watch_jobs(job_ids, *, api_port=8765, resume=None, matches=False, format='summary', wait_s=12, max_seconds=300,
                     max_requests=120, max_events=1000, max_bytes=8 * 1024**2, retries=3, output=None,
                     until_matches=None, min_valid_seconds=None, sort=None, max_latency_ms=None,
                     match_checkpoint=None, resume_matches=None, batch_matches=False,
                     snapshot_matches=False, match_limit=None, until_unique=None, min_per_job=None, eta=False,
                     stable_only=False, recovery=False, snapshot_recovery=False, digest=False, snapshot_digest=False,
                     paths=None, snapshot_paths=None, recurrence=False, intersection_want=None):
    """Read saved summaries or forecasts, stream events or explicitly select private addresses."""
    ids = _job_ids(job_ids)
    views = (eta, recovery, snapshot_recovery, digest, snapshot_digest, paths is not None, snapshot_paths is not None)
    _require(all(type(flag) is bool for flag in views) and sum(views) <= 1, 'invalid_arguments')
    recovery = recovery or snapshot_recovery
    digest = digest or snapshot_digest
    _require(type(recurrence) is bool and (not recurrence or digest), 'invalid_arguments')
    _require(not digest or len(ids) <= apiv1.DIGEST_LIMIT, 'invalid_jobs')
    service = paths if paths is not None else snapshot_paths
    if service is not None:
        _require(len(ids) == 1, 'invalid_jobs')
        _require(type(service) is int and 1 <= service <= 20, 'invalid_limit')
    if eta or recovery or digest or service is not None:
        _require(format == 'summary' and resume is None and not (matches or batch_matches or snapshot_matches),
                 'invalid_arguments')
    _require(type(matches) is bool and (not matches or len(ids) == 1), 'invalid_jobs')
    _require(type(batch_matches) is bool and (not batch_matches or len(ids) >= 2), 'invalid_jobs')
    _require(type(snapshot_matches) is bool and not (snapshot_matches and (batch_matches or matches or resume is not None)),
             'invalid_arguments')
    if match_limit is not None:
        _require(snapshot_matches and type(match_limit) is int and 1 <= match_limit <= 1000, 'invalid_limit')
    _require(type(stable_only) is bool, 'invalid_arguments')
    if not (matches or batch_matches or snapshot_matches):
        _require(sort is None and max_latency_ms is None and min_valid_seconds is None and not stable_only,
                 'invalid_arguments')
    filters = _match_filters(sort, max_latency_ms, 0 if min_valid_seconds is None else min_valid_seconds)
    if stable_only:
        filters['stable_only'] = True
    common = None
    if intersection_want is not None:
        _require(snapshot_matches and until_matches is None and until_unique is None, 'invalid_arguments')
        common = _intersection_query(ids, filters, min_valid_seconds or 0, match_limit, intersection_want)
    if until_unique is not None:
        _require(snapshot_matches and until_matches is None, 'invalid_arguments')
        match_limit = _union_limit(ids, until_unique, match_limit, min_per_job)
    else:
        _require(min_per_job is None, 'invalid_arguments')
    if until_matches is not None:
        _require(matches or snapshot_matches, 'invalid_arguments')
        _require(type(until_matches) is int and 1 <= until_matches <= 1000, 'invalid_limit')
        if snapshot_matches:
            _require(match_limit is None or match_limit == until_matches, 'invalid_limit')
            _require(until_matches * len(ids) <= 1000, 'invalid_limit')
            match_limit = until_matches
    for value, lower, upper in ((api_port, 1, 65535), (wait_s, 1, 15), (max_seconds, 1, 3600),
                                (max_requests, 1, 1000), (max_events, 1, 10000),
                                (max_bytes, 1, 64 * 1024**2), (retries, 0, 10)):
        _require(type(value) is int and lower <= value <= upper, 'invalid_limit')
    _require(format in ('summary', 'jsonl'), 'invalid_format')
    path = resume_matches if resume_matches is not None else match_checkpoint
    if path is not None:
        _require((until_matches is not None or until_unique is not None) and resume is None
                 and (match_checkpoint is None or resume_matches is None), 'invalid_arguments')
    key = _api_key()
    try:
        with ExitStack() as stack:
            positions, save = stack.enter_context(_positions(resume, ids, api_port))
            checkpoint = None
            if path is not None:
                file = stack.enter_context(_private_file(path))
                options = [ids, api_port, format, wait_s, max_events, until_matches, min_valid_seconds or 0,
                           sort, float(max_latency_ms) if max_latency_ms is not None else None]
                if stable_only:
                    options.append('stable-only')
                if until_unique is not None:
                    options.extend(['until-unique', until_unique, match_limit])
                if min_per_job is not None:
                    options.extend(['min-per-job', min_per_job])
                checkpoint = _MatchWait(file, resume_matches is not None, key, options, max_seconds,
                                        max_requests, max_bytes, retries,
                                        schema=_GROUP_WAIT_SCHEMA if snapshot_matches else _WAIT_SCHEMA)
            async with asyncio.timeout(checkpoint.remaining() if checkpoint else max_seconds) as timer:
                async with _api_client(api_port, key, wait_s) as client:
                    reader = _Reader(client, max_requests, max_bytes, retries, checkpoint,
                                     events=max_events, active=len(ids) if batch_matches else 1,
                                     key=key if recovery or digest or service is not None or common else None)
                    sink = output if output is not None else sys.stdout
                    if common:
                        return await _print_intersection(reader, ids, common, filters, sink, timer.when())
                    if service is not None:
                        return await _watch_paths(reader, ids[0], service, sink, snapshot_paths is not None,
                                                  wait_s, timer.when())
                    if digest:
                        return await _watch_digest(reader, ids, sink, snapshot_digest, wait_s, timer.when(),
                                                   recurrence=recurrence)
                    if snapshot_matches:
                        return await _snapshot_matches(reader, ids, sink, filters, min_valid_seconds or 0,
                                                       match_limit, timer.when(), target=until_matches or until_unique,
                                                       unique=until_unique is not None, wait_s=wait_s,
                                                       min_per_job=min_per_job or 0)
                    if batch_matches:
                        return await _batch_watch(reader, ids, positions, save, sink, format, wait_s,
                                                  min_valid_seconds or 0, timer.when(), filters)
                    return await _watch(reader, ids, positions, save, sink,
                                        format, wait_s, matches, until_matches, min_valid_seconds or 0,
                                        timer.when(), eta=eta, recovery=recovery,
                                        snapshot_recovery=snapshot_recovery, **filters)
    except TimeoutError:
        raise WatchError('time_limit') from None
    except (OSError, RuntimeError, TypeError, ValueError):
        raise WatchError('resume_unavailable') from None


def main(argv=None):
    try:
        argv = list(sys.argv[1:] if argv is None else argv)
        options = vars(_parser().parse_args(argv))
        inspect = options.pop('inspect_matches')
        if inspect is not None:
            _require(argv in (['--inspect-matches', inspect], ['--inspect-matches=' + inspect]), 'invalid_arguments')
            _emit(sys.stdout, _inspect_matches(inspect))
        else:
            asyncio.run(watch_jobs(**options))
        return 0
    except KeyboardInterrupt:
        return 130
    except WatchError as exc:
        code = str(exc)
        print(json.dumps({'error': code}), file=sys.stderr)
        if code == 'match_shortfall':
            return 4
        return 3 if code in ('request_limit', 'byte_limit', 'time_limit', 'event_limit') else 2


if __name__ == '__main__':
    raise SystemExit(main())
