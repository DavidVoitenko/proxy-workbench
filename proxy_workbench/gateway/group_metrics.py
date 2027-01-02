"""Per-group local time series from the saved group-ports.json snapshot.

Offline and optional. Each run reads ``group-ports.json`` once, validates it
with the same rules as the group manager and turns each group's traffic
budget into one timestamped sample. The sample can be printed, written as a
Prometheus textfile and JSON, and appended to a bounded local history file.
No listener is opened, no port is probed and no connection is made through
any proxy, so a record never vouches that a port works.

Integration interface
---------------------
``read_snapshot(data_dir) -> (state, groups, reserved)``
    ``state`` is one of ``SNAPSHOT_STATES``. Fails closed: a damaged file
    yields ``corrupt`` with no groups, as the group manager does.
``sample(data_dir, *, now=None, key=b'') -> dict``
    One sample (``SAMPLE_KEYS``, groups as ``GROUP_KEYS``). Never raises for
    snapshot problems.
``render_prometheus(sample)``, ``render_json(sample)``
    Text of one output document (UTF-8, newline-terminated).
``append_history(path, sample, *, keep=DEFAULT_KEEP)``, ``read_history(path)``,
``series(history, field, group=None)``
    Bounded JSON Lines history and a reader that returns ``(t, value)``
    pairs, ``None`` meaning unknown.
``write_outputs(out_dir, sample, *, keep=DEFAULT_KEEP)``
    Atomically replace the files in ``OUTPUT_FILES`` and append the history.
``pseudonym(group_id, key=b'')``
    The irreversible label used instead of the group's identifier.
``trends(history, *, now=None) -> dict``
    Working address stability, recent usage and a forecast of when the
    limit of the current window runs out, from an already written history.
    Groups are never mixed across pseudonyms. A forecast is ``unknown`` with
    a ``reason`` from ``TREND_REASONS`` when the history cannot support it.
``read_working(path) -> {pseudonym: (working, checked_at)}``
    Strictly parse an owner-supplied working-count file (``WORKING_KEYS``).
    Raises ``ValueError`` or ``OSError``; never guesses.
``dashboard(sample, assigned, working=None, *, max_age=WORKING_MAX_AGE)``
    One home-dashboard document (``DASHBOARD_KEYS``, groups as
    ``BADGE_KEYS``). Readings for unknown pseudonyms, from the future, above
    the assigned count or older than ``max_age`` are dropped and counted.
``render_badge(item, *, label)``, ``render_failed_badge(*, label)``,
``valid_badge(body)``
    shields.io endpoint documents for one group and their checker.
``write_badges(out_dir, board, *, label)``
    Replace the dashboard and one badge per group, then remove the badges of
    groups that are gone.

Trust rules
-----------
* ``used_bytes`` is reported only when it is exact: a metered group with no
  open reservation, or a reservation whose window has already ended. While a
  reservation is open in the current window the true usage is unknown, so
  only ``used_bytes_lower_bound`` (the last checkpoint) is shown. The
  reserved balance is never reported as usage.
* Unlimited groups are not metered by the manager, so their usage is unknown.
* Unknown values are ``null`` in JSON and omitted from Prometheus.
* ``assigned`` counts the addresses explicitly selected for a group.
  ``working`` requires an explicit file or verified local publication. Without a
  fresh reading a badge shows the budget and never claims availability.
* Outputs contain only counts, byte totals, periods, states, Unix timestamps
  and pseudonyms. Never names, tags, pools, ports, addresses, members,
  access rules or identifiers.

Metrics use the prefix ``proxy_workbench_group_``. They complement the
publication (``proxy_workbench_publication_``) and the authenticated gateway
``/metrics`` (``proxy_workbench_gateway_``) and do not overlap them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import time

from . import group_metrics_stability as stability, group_ports, home_metrics
from proxy_workbench.base import route_policy
from proxy_workbench.base.traffic_budget import TrafficBudget, _window


SCHEMA_VERSION = 1
OK, ABSENT, CORRUPT, UNAVAILABLE = 'ok', 'absent', 'corrupt', 'unavailable'
SNAPSHOT_STATES = (OK, ABSENT, CORRUPT, UNAVAILABLE)
PERIODS = ('total', 'day', 'month')
SAMPLE_KEYS = ('schema', 't', 'snapshot', 'configured', 'reservations_open', 'groups')
GROUP_KEYS = ('period', 'limited', 'limit_bytes', 'reservation_open', 'used_bytes',
              'used_bytes_lower_bound', 'remaining_bytes', 'reset_at')
OUTPUT_FILES = {'json': 'group-metrics.json', 'prometheus': 'proxy_workbench_group.prom'}
HISTORY_FILE = 'group-metrics-history.jsonl'
PREFIX = 'proxy_workbench_group_'
DEFAULT_KEEP = 10080  # One week of samples taken every minute.
MAX_CONFIG_BYTES = 16 * 2**20
MAX_HISTORY_BYTES = 64 * 2**20
_DOMAIN = b'proxy-workbench/group-metrics/v1\x00'
_NUMBER_KEYS = ('limit_bytes', 'used_bytes', 'used_bytes_lower_bound', 'remaining_bytes', 'reset_at')


def pseudonym(group_id, key=b''):
    """A stable label that cannot be turned back into the 64-bit random identifier."""
    digest = hashlib.sha256(_DOMAIN + len(key).to_bytes(2, 'big') + key + group_id.encode('ascii'))
    return 'g' + digest.hexdigest()[:16]


def _read_regular(path, limit):
    """Read one file without following a final symbolic link."""
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    handle = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise ValueError('not a regular file')
        with os.fdopen(handle, 'rb', closefd=False) as stream:
            raw = stream.read(limit + 1)
    finally:
        os.close(handle)
    if len(raw) > limit:
        raise ValueError('file too large')
    return raw


def read_snapshot(data_dir):
    """Return ``(state, groups, reserved)`` from one read of group-ports.json."""
    data = Path(data_dir)
    try:
        if not data.is_dir():
            return UNAVAILABLE, [], frozenset()
        path = data / group_ports.CONFIG
        if path.is_symlink():
            return CORRUPT, [], frozenset()
        raw = _read_regular(path, MAX_CONFIG_BYTES)
    except FileNotFoundError:
        # The manager treats a missing file as zero groups.
        return ABSENT, [], frozenset()
    except PermissionError:
        return UNAVAILABLE, [], frozenset()
    except (OSError, ValueError):
        return CORRUPT, [], frozenset()
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if not isinstance(doc, dict) or doc.get('schema') != 1 or not isinstance(doc.get('groups'), list):
            raise ValueError
        reserved = doc.get('reserved', [])
        if not isinstance(reserved, list) or not all(
                isinstance(item, str) and group_ports._ID.fullmatch(item) for item in reserved):
            raise ValueError
        ids, ports = set(), set()
        for group in doc['groups']:
            group_ports._validate(group)
            group_ports._validate_window(group)
            if group['id'] in ids or group['port'] in ports:
                raise ValueError
            ids.add(group['id'])
            ports.add(group['port'])
        if not set(reserved) <= ids:
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError,
            UnicodeDecodeError):
        return CORRUPT, [], frozenset()
    return OK, doc['groups'], frozenset(reserved)


def _group_sample(group, held, now):
    period, limit = group['period'], group['limit_bytes']
    entry = dict.fromkeys(GROUP_KEYS)
    entry.update(period=period, limited=limit is not None, limit_bytes=limit, reservation_open=held)
    if limit is None:
        # The manager does not meter unlimited groups, so usage is unknown.
        return entry
    stored = group['period_start']
    # The same window arithmetic and reset rule as the live budget.
    window = TrafficBudget(limit, used_bytes=group['used_bytes'], period=period, period_start=stored,
                           spent_until=group_ports._spent_until(group), clock=lambda: now).snapshot()
    entry['reset_at'] = window['reset_at']
    _, end = _window(now if stored is None else stored, period)
    expired = end is not None and now >= end
    if held and not expired:
        # A listener is running or a previous process stopped before its
        # final checkpoint. The checkpoint is real usage, the rest of the
        # reservation is not.
        entry['used_bytes_lower_bound'] = window['used_bytes']
        return entry
    # A settled window is exact. So is a new window that no listener has
    # reserved: the manager writes the new period before its first byte.
    entry.update(used_bytes=window['used_bytes'], remaining_bytes=window['remaining_bytes'])
    return entry


def _collect(data_dir, now, key, *, snapshot=None):
    """``(sample, assigned)`` from one read of the snapshot."""
    state, groups, reserved = read_snapshot(data_dir) if snapshot is None else snapshot
    result = dict(schema=SCHEMA_VERSION, t=int(now), snapshot=state, configured=None,
                  reservations_open=None, groups={})
    if state not in (OK, ABSENT):
        return result, {}
    try:
        names = [pseudonym(group['id'], key) for group in groups]
        entries = {name: _group_sample(group, group['id'] in reserved, now)
                   for name, group in zip(names, groups)}
    except (ValueError, TypeError, OverflowError, OSError):
        return dict(result, snapshot=CORRUPT), {}
    if len(entries) != len(groups):
        # Two groups under one pseudonym would merge their counters.
        return dict(result, snapshot=CORRUPT), {}
    result.update(configured=len(groups), reservations_open=len(reserved),
                  groups=dict(sorted(entries.items())))
    # Only an explicit selection is a known set of addresses. Pools, tags
    # and filters are resolved live, so their size is unknown here.
    assigned = {name: None if group['selection'] is None else len(set(group['selection']))
                for name, group in zip(names, groups)}
    return result, assigned


def sample(data_dir, *, now=None, key=b''):
    """One sample of every group's counters. Fails closed."""
    return _collect(data_dir, time.time() if now is None else now, key)[0]


def render_json(data):
    return json.dumps({key: data[key] for key in SAMPLE_KEYS}, sort_keys=True) + '\n'


def render_prometheus(data):
    """Prometheus text format 0.0.4 for the node_exporter textfile collector."""
    lines = []

    def metric(name, help_text, samples):
        samples = [(labels, value) for labels, value in samples if value is not None]
        if not samples:
            return
        lines.extend((f'# HELP {PREFIX}{name} {help_text}', f'# TYPE {PREFIX}{name} gauge'))
        lines.extend(f'{PREFIX}{name}{labels} {int(value)}' for labels, value in samples)

    groups = data['groups'].items()
    metric('snapshot_state', 'State of the saved group-ports.json snapshot, 1 for the current state.',
           [(f'{{state="{state}"}}', int(state == data['snapshot'])) for state in SNAPSHOT_STATES])
    metric('generated_timestamp_seconds', 'When this sample was taken.', [('', data['t'])])
    metric('configured', 'Configured groups in the snapshot.', [('', data['configured'])])
    metric('reservations_open', 'Groups whose traffic reservation is still open.',
           [('', data['reservations_open'])])
    metric('period', 'Budget period of the group, 1 for the current period.',
           [(f'{{group="{name}",period="{period}"}}', int(entry['period'] == period))
            for name, entry in groups for period in PERIODS])
    metric('limited', '1 if the group has a byte limit.',
           [(f'{{group="{name}"}}', int(entry['limited'])) for name, entry in groups])
    metric('reservation_open', '1 while a reservation is open. Usage is then a lower bound only.',
           [(f'{{group="{name}"}}', int(entry['reservation_open'])) for name, entry in groups])
    for field, help_text in (
            ('limit_bytes', 'Byte limit of the current window.'),
            ('used_bytes', 'Exact bytes relayed in the current window.'),
            ('used_bytes_lower_bound', 'Bytes at the last checkpoint while a reservation is open.'),
            ('remaining_bytes', 'Exact bytes left in the current window.'),
            ('reset_timestamp_seconds', 'When the current day or month window ends.')):
        source = 'reset_at' if field == 'reset_timestamp_seconds' else field
        metric(field, help_text, [(f'{{group="{name}"}}', entry[source]) for name, entry in groups])
    return '\n'.join(lines) + '\n'


def _valid_entry(entry):
    return (isinstance(entry, dict) and set(entry) == set(GROUP_KEYS) and entry['period'] in PERIODS
            and all(type(entry[key]) is bool for key in ('limited', 'reservation_open'))
            and all(entry[key] is None or (type(entry[key]) is int and entry[key] >= 0)
                    for key in _NUMBER_KEYS))


def _valid_sample(item):
    return (isinstance(item, dict) and set(item) - {'observations'} == set(SAMPLE_KEYS)
            and type(item['schema']) is int and item['schema'] == SCHEMA_VERSION
            and type(item['t']) is int and item['snapshot'] in SNAPSHOT_STATES
            and all(item[key] is None or (type(item[key]) is int and item[key] >= 0)
                    for key in ('configured', 'reservations_open'))
            and isinstance(item['groups'], dict)
            and all(isinstance(name, str) and _PSEUDONYM.fullmatch(name) for name in item['groups'])
            and all(map(_valid_entry, item['groups'].values())))


def read_history(path):
    """Return the valid samples in time order. Damaged lines are skipped."""
    try:
        raw = _read_regular(path, MAX_HISTORY_BYTES)
    except FileNotFoundError:
        return []
    history = []
    damaged = False
    for line in raw.splitlines():
        try:
            item = json.loads(line.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        except (ValueError, RecursionError):
            item = None
        if not _valid_sample(item):
            damaged = True
            continue
        if 'observations' in item:
            if not stability.valid_observations(item):
                del item['observations']
            elif damaged:
                # An unreadable line may hide a change. Keep the next check
                # for its own state but never join it across the damage.
                item['observations']['break_before'] = True
        damaged = False
        history.append(item)
    if damaged and history and 'observations' in history[-1]:
        # A truncated tail cannot provide a timestamp. Preserve the last
        # valid observation but prevent reuse as current or across the break.
        history[-1]['observations']['break_after'] = True
    return sorted(history, key=lambda item: item['t'])


def series(history, field, group=None):
    """``(t, value)`` pairs for one field, ``None`` where it is unknown.

    Without ``group`` the field is a sample-level count such as
    ``configured``. A group missing from a sample is unknown there.
    """
    if group is None:
        if field not in ('configured', 'reservations_open'):
            raise KeyError(field)
        return [(item['t'], item[field]) for item in history]
    if field not in GROUP_KEYS:
        raise KeyError(field)
    return [(item['t'], item['groups'].get(group, {}).get(field)) for item in history]


# Trends over the written history. Only exact, settled counters of one
# pseudonym under unchanged conditions in one fixed window are compared.
TREND_SCHEMA = 1
TREND_WINDOW = 86400       # Usage is measured over at most the last day.
TREND_MIN_POINTS = 3       # Exact samples needed for a rate.
TREND_MIN_SPAN = 1800      # Seconds the exact samples must cover.
TREND_GAP_FLOOR = 300      # A pause is a gap above 3 typical intervals, at least this long.
TREND_MIN_COVERAGE = 50    # Percent of the span that must be free of gaps.
TREND_KEYS = ('period', 'limited', 'limit_bytes', 'remaining_bytes', 'reset_at', 'points',
              'span_seconds', 'used_bytes_in_span', 'rate_bytes_per_hour', 'gaps', 'coverage_percent',
              'segment_start', 'forecast', 'reason', 'exhaust_at', 'stability')
# Why the counted samples start where they do.
SEGMENT_STARTS = ('history_start', 'window_start', 'group_absent', 'conditions_changed',
                  'period_reset', 'counter_reset', 'reservation')
FORECASTS = ('exhaust_at', 'not_before_reset', 'no_usage', 'exhausted', 'unlimited', 'unknown')
TREND_REASONS = ('latest_unusable', 'reservation_open', 'stale', 'too_few_points', 'too_short', 'gaps')


def _gap_limit(history):
    times = sorted({item['t'] for item in history})
    steps = sorted(later - earlier for earlier, later in zip(times, times[1:]))
    typical = steps[len(steps) // 2] if steps else 0
    return max(TREND_GAP_FLOOR, 3 * typical)


def _segment(usable, name, entry, as_of, gap):
    """Exact ``(t, used)`` points, newest first, comparable with the latest one."""
    points, start = [], 'history_start'
    for item in reversed(usable):
        if item['t'] < as_of - TREND_WINDOW:
            start = 'window_start'
            break
        other = item['groups'].get(name)
        if other is None:
            start = 'group_absent'
            break
        if any(other[key] != entry[key] for key in ('period', 'limited', 'limit_bytes')):
            start = 'conditions_changed'
            break
        if other['reset_at'] != entry['reset_at']:
            start = 'period_reset'
            break
        if other['reservation_open'] or other['used_bytes'] is None:
            # A held balance may be charged in full later, so a rise across
            # a reservation is not proven traffic.
            start = 'reservation'
            break
        if points and other['used_bytes'] > points[-1][1]:
            start = 'counter_reset'
            break
        points.append((item['t'], other['used_bytes']))
    gaps = [newer - older for (newer, _), (older, _) in zip(points, points[1:]) if newer - older > gap]
    return points, start, len(gaps), sum(gaps)


def _group_trend(usable, name, as_of, gap, latest_ok, now):
    entry = usable[-1]['groups'][name]
    result = dict.fromkeys(TREND_KEYS)
    result.update({key: entry[key] for key in ('period', 'limited', 'limit_bytes', 'remaining_bytes',
                                               'reset_at')})
    result['forecast'] = 'unknown'
    if not entry['limited']:
        result['forecast'] = 'unlimited'
        return result
    if entry['reservation_open'] or entry['used_bytes'] is None:
        result['reason'] = 'reservation_open'
        return result
    points, start, gaps, gap_seconds = _segment(usable, name, entry, as_of, gap)
    span = points[0][0] - points[-1][0]
    used = points[0][1] - points[-1][1]
    result.update(points=len(points), span_seconds=span, gaps=gaps, segment_start=start)
    if span > 0:
        result.update(used_bytes_in_span=used, rate_bytes_per_hour=used * 3600 // span,
                      coverage_percent=100 * (span - gap_seconds) // span)
    if not latest_ok:
        result['reason'] = 'latest_unusable'
    elif now - as_of > gap:
        # The window may have reset or the group changed since.
        result['reason'] = 'stale'
    elif entry['remaining_bytes'] == 0:
        result['forecast'] = 'exhausted'
    elif len(points) < TREND_MIN_POINTS:
        result['reason'] = 'too_few_points'
    elif span < TREND_MIN_SPAN:
        result['reason'] = 'too_short'
    elif result['coverage_percent'] < TREND_MIN_COVERAGE:
        result['reason'] = 'gaps'
    if result['reason'] is not None or result['forecast'] == 'exhausted':
        return result
    if used == 0:
        result['forecast'] = 'no_usage' if entry['reset_at'] is None else 'not_before_reset'
        return result
    # Ceiling division: the limit is reached no earlier than this second.
    eta = as_of + -(-entry['remaining_bytes'] * span // used)
    if entry['reset_at'] is not None and eta >= entry['reset_at']:
        result['forecast'] = 'not_before_reset'
    else:
        result.update(forecast='exhaust_at', exhaust_at=eta)
    return result


def trends(history, *, now=None):
    """Usage rate and limit forecast for each group of the latest usable sample."""
    now = int(time.time() if now is None else now)
    usable = [item for item in history if item['snapshot'] in (OK, ABSENT)]
    result = dict(schema=TREND_SCHEMA, generated=now, as_of=None, window_seconds=TREND_WINDOW,
                  gap_seconds=_gap_limit(history), samples=len(history), unusable_samples=None,
                  other_pseudonyms=None, groups={})
    if not usable:
        return result
    as_of = usable[-1]['t']
    recent = [item for item in history if item['t'] >= as_of - TREND_WINDOW]
    current = usable[-1]['groups']
    # Samples taken after the latest usable one could not be read.
    latest_ok = history[-1]['t'] <= as_of
    result.update(as_of=as_of, unusable_samples=sum(item['snapshot'] not in (OK, ABSENT) for item in recent),
                  other_pseudonyms=len({name for item in recent for name in item['groups']} - set(current)),
                  groups={name: _group_trend(usable, name, as_of, result['gap_seconds'], latest_ok, now)
                          for name in sorted(current)})
    # Include unusable trailing samples in the unknown time, even though
    # budget forecasts end at the last usable snapshot.
    start = max(history[0]['t'], history[-1]['t'] - TREND_WINDOW)
    samples = [item for item in recent if item['t'] >= start]
    for name, trend in result['groups'].items():
        trend['stability'] = stability.report(samples, name, start, result['gap_seconds'], now)
    return result


def render_trends(data):
    return json.dumps(data, sort_keys=True) + '\n'


def _replace(target, data):
    handle, temporary = tempfile.mkstemp(prefix='.group-metrics-', suffix='.tmp', dir=target.parent)
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        return temporary
    except BaseException:
        os.unlink(temporary)
        raise


def append_history(path, data, *, keep=DEFAULT_KEEP):
    """Keep the newest ``keep`` samples, replacing the file in one step."""
    path = Path(path)
    if path.is_symlink():
        raise OSError('history is a symbolic link')
    # A sample from the same second replaces the earlier one. A clock that
    # moved backwards keeps both; readers sort by time.
    older = [json.dumps(item, sort_keys=True) for item in read_history(path) if item['t'] != data['t']]
    lines = older[-(keep - 1):] if keep > 1 else []
    sample = {key: data[key] for key in SAMPLE_KEYS}
    if 'observations' in data:
        if not stability.valid_observations(data):
            raise ValueError('invalid observations')
        sample['observations'] = data['observations']
    lines.append(json.dumps(sample, sort_keys=True))
    # Never produce a history larger than the reader accepts. JSON here
    # escapes non-ASCII text, so each character is one byte.
    size = 0
    for i, line in enumerate(reversed(lines)):
        size += len(line) + 1
        if size > MAX_HISTORY_BYTES:
            if not i:
                raise ValueError('sample too large')
            lines = lines[-i:]
            break
    temporary = _replace(path, ('\n'.join(lines) + '\n').encode('utf-8'))
    try:
        # History holds a long record of usage; keep it private.
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise
    return len(lines)


def write_outputs(out_dir, data, *, keep=DEFAULT_KEEP):
    """Stage every file first, replace each one atomically, then extend the history."""
    out_dir = Path(out_dir)
    staged = []
    try:
        for kind, text in (('json', render_json(data)), ('prometheus', render_prometheus(data))):
            # The temporary name never ends in .prom, so the collector skips it.
            staged.append((_replace(out_dir / OUTPUT_FILES[kind], text.encode('utf-8')),
                           out_dir / OUTPUT_FILES[kind]))
            os.chmod(staged[-1][0], 0o644)
        while staged:
            os.replace(*staged[0])
            staged.pop(0)
    finally:
        for temporary, _ in staged:
            try:
                os.unlink(temporary)
            except OSError:
                pass
    return append_history(out_dir / HISTORY_FILE, data, keep=keep)


# Badges and home dashboards. One sample, the explicitly assigned addresses
# and optionally local working counts.
BADGE_SCHEMA = 1
DASHBOARD_FILE = 'group-dashboard.json'
SHIELDS_DIR = 'shields'
BADGE_STATES = ('working', 'down', 'exhausted', 'reserved', 'metered', 'unlimited')
DASHBOARD_KEYS = ('schema', 'generated_at', 'snapshot', 'configured', 'working_source',
                  'working_max_age_seconds', 'working_dropped', 'groups')
BADGE_KEYS = ('state', 'assigned', 'working', 'working_checked_at', 'working_age_seconds', *GROUP_KEYS)
WORKING_KEYS = ('working', 'checked_at')
DROP_REASONS = ('unmatched', 'rejected', 'stale')
WORKING_MAX_AGE = 3600
MAX_WORKING_BYTES = 2**20
CLOCK_SKEW = 300
_PSEUDONYM = re.compile(r'g[0-9a-f]{16}')
_BADGE_FILE = re.compile(r'g[0-9a-f]{16}\.json')
_BADGE_COLORS = dict(working='brightgreen', down='red', exhausted='red', reserved='lightgrey',
                     metered='blue', unlimited='lightgrey')
_BADGE_FIELDS = {'schemaVersion', 'label', 'message', 'color', 'cacheSeconds', 'isError'}


def read_working(path):
    """Parse ``{"schema": 1, "groups": {pseudonym: {"working", "checked_at"}}}``."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError('symbolic link')
    raw = _read_regular(path, MAX_WORKING_BYTES)
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (UnicodeDecodeError, RecursionError) as error:
        raise ValueError('not JSON') from error
    if (not isinstance(doc, dict) or set(doc) != {'schema', 'groups'} or type(doc['schema']) is not int
            or doc['schema'] != 1 or not isinstance(doc['groups'], dict)):
        raise ValueError('invalid document')
    result = {}
    for name, item in doc['groups'].items():
        if not (_PSEUDONYM.fullmatch(name) and isinstance(item, dict) and set(item) == set(WORKING_KEYS)
                and all(type(item[key]) is int and 0 <= item[key] < 2**53 for key in WORKING_KEYS)
                and item['checked_at'] > 0):
            raise ValueError('invalid entry')
        result[name] = (item['working'], item['checked_at'])
    return result


def _badge_state(item):
    if item['remaining_bytes'] == 0:
        return 'exhausted'
    if item['working'] is not None:
        return 'working' if item['working'] else 'down'
    if not item['limited']:
        return 'unlimited'
    # An open reservation hides the exact balance; a settled one does not.
    return 'metered' if item['remaining_bytes'] is not None else 'reserved'


def dashboard(data, assigned, working=None, *, max_age=WORKING_MAX_AGE):
    """Join one sample with assigned counts and the fresh, consistent readings."""
    now = data['t']
    dropped = None if working is None else dict.fromkeys(DROP_REASONS, 0)
    readings = {}
    for name, (count, checked) in sorted((working or {}).items()):
        if name not in data['groups']:
            # Another key file, a removed group or a typo. Never guess.
            reason = 'unmatched'
        elif checked > now + CLOCK_SKEW or (assigned.get(name) is not None and count > assigned[name]):
            reason = 'rejected'
        elif now - checked > max_age:
            reason = 'stale'
        else:
            readings[name] = (count, checked)
            continue
        dropped[reason] += 1
    groups = {}
    for name, entry in data['groups'].items():
        item = dict.fromkeys(BADGE_KEYS)
        item.update({key: entry[key] for key in GROUP_KEYS}, assigned=assigned.get(name))
        if name in readings:
            count, checked = readings[name]
            item.update(working=count, working_checked_at=checked, working_age_seconds=max(0, now - checked))
        item['state'] = _badge_state(item)
        groups[name] = item
    return dict(schema=BADGE_SCHEMA, generated_at=now, snapshot=data['snapshot'], configured=data['configured'],
                working_source='none' if working is None else 'file',
                working_max_age_seconds=None if working is None else max_age,
                working_dropped=dropped, groups=dict(sorted(groups.items())))


def render_dashboard(board):
    return json.dumps({key: board[key] for key in DASHBOARD_KEYS}, sort_keys=True) + '\n'


def _size(value):
    """Decimal units, rounded down so a balance is never overstated."""
    for unit, size in (('TB', 10**12), ('GB', 10**9), ('MB', 10**6), ('kB', 10**3)):
        if value >= size:
            whole, tenth = divmod(value * 10 // size, 10)
            return f'{whole}.{tenth} {unit}' if tenth else f'{whole} {unit}'
    return f'{value} B'


def _badge(label, message, color, error=False):
    body = dict(schemaVersion=1, label=label, message=message, color=color,
                cacheSeconds=home_metrics.SHIELDS_CACHE_SECONDS)
    if error:
        body['isError'] = True
    if not valid_badge(body):
        raise ValueError('invalid badge')
    return json.dumps(body, sort_keys=True, ensure_ascii=False) + '\n'


def render_badge(item, *, label='proxies'):
    """A shields.io endpoint document for one group. Its age text is fixed when written."""
    state, assigned = item['state'], item['assigned']
    if state in ('working', 'down'):
        message = f"{item['working']} working"
        if assigned is not None:
            message += f' of {assigned} assigned'
        message += ' · ' + home_metrics._age(item['working_age_seconds'])
    else:
        parts = [] if assigned is None else [f'{assigned} assigned']
        if state == 'exhausted':
            parts.append('limit reached')
        elif state == 'reserved':
            lower = item['used_bytes_lower_bound']
            parts.append('usage unknown' if lower is None
                         else f"≥{_size(lower)} of {_size(item['limit_bytes'])} used")
        elif state == 'metered':
            parts.append(f"{_size(item['remaining_bytes'])} of {_size(item['limit_bytes'])} left")
        else:
            parts.append('no limit')
        message = ' · '.join(parts)
    return _badge(label, message, _BADGE_COLORS[state])


def render_failed_badge(*, label='proxies'):
    return _badge(label, 'check failed', 'red', error=True)


def valid_badge(body):
    """The subset of the shields.io endpoint schema these badges use."""
    return (isinstance(body, dict) and _BADGE_FIELDS >= set(body) >= _BADGE_FIELDS - {'isError'}
            and body['schemaVersion'] == 1 and type(body['schemaVersion']) is int
            and isinstance(body['label'], str) and bool(home_metrics._LABEL.fullmatch(body['label']))
            and isinstance(body['message'], str) and 0 < len(body['message']) <= 80
            and body['color'] in {*_BADGE_COLORS.values(), 'red'}
            and type(body['cacheSeconds']) is int and body['cacheSeconds'] >= 300
            and body.get('isError', True) is True)


def write_badges(out_dir, board, *, label='proxies'):
    """Replace the dashboard and the badges, then drop badges of vanished groups.

    Returns ``(badges, removed)``. With a damaged or unavailable snapshot
    every existing badge is replaced by ``check failed`` and none is removed,
    so a stale green badge never survives.
    """
    out_dir = Path(out_dir)
    folder = out_dir / SHIELDS_DIR
    if folder.is_symlink():
        raise OSError('badge folder is a symbolic link')
    if not folder.exists():
        folder.mkdir(mode=0o755)
    if not folder.is_dir():
        raise OSError('badge folder is not a folder')
    existing = {entry.name for entry in os.scandir(folder) if _BADGE_FILE.fullmatch(entry.name)}
    if board['snapshot'] in (OK, ABSENT):
        files = {f'{name}.json': render_badge(item, label=label) for name, item in board['groups'].items()}
        if len(files) != len(board['groups']):
            raise ValueError('badge name collision')
        stale = sorted(existing - set(files))
    else:
        files, stale = dict.fromkeys(sorted(existing), render_failed_badge(label=label)), []
    targets = [(out_dir / DASHBOARD_FILE, render_dashboard(board))]
    targets += [(folder / name, text) for name, text in sorted(files.items())]
    staged = []
    try:
        for target, text in targets:
            staged.append((_replace(target, text.encode('utf-8')), target))
            os.chmod(staged[-1][0], 0o644)
        while staged:
            os.replace(*staged[0])
            staged.pop(0)
    finally:
        for temporary, _ in staged:
            try:
                os.unlink(temporary)
            except OSError:
                pass
    removed = 0
    for name in stale:
        target = folder / name
        # Only regular files this command wrote; links and folders stay.
        if stat.S_ISREG(os.lstat(target).st_mode):
            os.unlink(target)
            removed += 1
    return len(files), removed


def load_key(path):
    """Read a pseudonym key, creating a private random one if it does not exist."""
    path = Path(path)
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    except FileExistsError:
        key = _read_regular(path, 1024)
    else:
        key = secrets.token_bytes(32)
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(key)
        except OSError:
            path.unlink()   # An empty key file would stop every later run.
            raise
    if not 16 <= len(key) <= 1024:
        raise ValueError('pseudonym key must hold 16 to 1024 bytes')
    return key


def _log(result, **fields):
    print(json.dumps(dict(result=result, **fields)), flush=True)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo values that could be paths or keys.
        self.exit(2, '{"error": "invalid_arguments"}\n')


def _max_age(value):
    number = int(value)
    if not 60 <= number <= 10**7:
        raise ValueError
    return number


def _keep(value):
    number = int(value)
    if not 1 <= number <= 10**6:
        raise ValueError
    return number


def _serve_port(value):
    if not value.isascii() or not value.isdigit():
        raise ValueError
    number = int(value)
    if number != 0 and not 1024 <= number <= 65535:
        raise ValueError
    return number


def _parser():
    parser = _Parser(prog='python -m proxy_workbench.group_metrics', description=__doc__.split('\n\n')[0],
                     allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--data', type=Path, help='existing Workbench data directory')
    source.add_argument('--history', type=Path, metavar='PATH',
                        help='print stability, usage and forecasts as JSON or use --format prometheus for stability gauges')
    parser.add_argument('--key-file', type=Path,
                        help='private pseudonym key, created with 32 random bytes if missing')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--format', choices=(*OUTPUT_FILES, 'dashboard'),
                        help='print one document to stdout (default json)')
    output.add_argument('--write', type=Path, metavar='DIR',
                        help='replace both files and append the history in this dedicated folder')
    parser.add_argument('--keep', type=_keep,
                        help=f'samples kept in the history (default {DEFAULT_KEEP})')
    parser.add_argument('--badges', type=Path, metavar='DIR',
                        help=f'replace {DASHBOARD_FILE} and {SHIELDS_DIR}/<group>.json in this dedicated folder')
    readings = parser.add_mutually_exclusive_group()
    readings.add_argument('--working', type=Path, metavar='FILE',
                          help='use local working counts for history, badges or dashboard')
    readings.add_argument('--working-from-publication', action='store_true',
                          help='count verified publication matches for history, badges or dashboard')
    parser.add_argument('--working-max-age', type=_max_age, metavar='SECONDS',
                        help=f'drop working counts older than this (default {WORKING_MAX_AGE})')
    parser.add_argument('--label', type=home_metrics._label,
                        help='badge label (default proxies)')
    parser.add_argument('--serve-port', type=_serve_port, metavar='PORT',
                        help='serve dashboard and shields badges on 127.0.0.1:PORT (0 for an automatic port)')
    return parser


def _print_trends(path, fmt):
    # The history is only read. Errors never echo the path.
    if path.is_symlink() or not path.is_file():
        _log('history_unavailable')
        return 2
    try:
        history = read_history(path)
    except (OSError, ValueError):
        _log('history_unavailable')
        return 2
    report = trends(history)
    sys.stdout.write(stability.prometheus(report, PREFIX) if fmt == 'prometheus' else render_trends(report))
    sys.stdout.flush()
    return 0


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return stop.code
    if args.history is not None:
        if args.working_from_publication or args.format not in (None, 'prometheus') or any(
                value is not None for value in (args.key_file, args.write, args.keep, args.badges,
                                                args.working, args.working_max_age, args.label, args.serve_port)):
            sys.stderr.write('{"error": "invalid_arguments"}\n')
            return 2
        try:
            return _print_trends(args.history, args.format)
        except KeyboardInterrupt:
            return 130
    serving = args.serve_port is not None
    board_wanted = serving or args.badges is not None or args.format == 'dashboard'
    has_readings = args.working is not None or args.working_from_publication
    if ((args.badges is not None and args.format is not None)
            or (serving and any(value is not None for value in (
                args.format, args.write, args.keep, args.badges)))
            or (not board_wanted and args.label is not None)
            or (not board_wanted and has_readings and args.write is None)
            or (not has_readings and args.working_max_age is not None)):
        sys.stderr.write('{"error": "invalid_arguments"}\n')
        return 2
    printing = not serving and args.write is None and (args.badges is None or args.format is not None)
    args.format = args.format or 'json'
    args.keep = DEFAULT_KEEP if args.keep is None else args.keep
    label = args.label or 'proxies'
    try:
        try:
            key = b'' if args.key_file is None else load_key(args.key_file)
        except (OSError, ValueError):
            _log('invalid_key')
            return 2
        working = None
        if args.working is not None:
            # Read before anything is written or served, so a bad file changes nothing.
            try:
                working = read_working(args.working)
            except (OSError, ValueError):
                _log('invalid_working')
                return 2
        if serving:
            if not args.data.is_dir():
                _log('data_unavailable')
                return 2
            from . import group_metrics_http
            try:
                server = group_metrics_http.GroupMetricsServer(
                    args.data,
                    port=args.serve_port,
                    key=key,
                    working_path=args.working,
                    working_from_publication=args.working_from_publication,
                    max_age=args.working_max_age or WORKING_MAX_AGE,
                    label=label,
                )
            except OSError:
                _log('serve_failed')
                return 1
            _log('serving', base_url=server.base_url, dashboard=server.dashboard_url, port=server.port)
            server.serve_forever()
            return 0
        now = time.time()
        snapshot = read_snapshot(args.data)
        data, assigned = _collect(args.data, now, key, snapshot=snapshot)
        board = None
        if board_wanted or has_readings:
            groups = {pseudonym(group['id'], key): group for group in snapshot[1]} if data['groups'] else {}
            max_age = args.working_max_age or WORKING_MAX_AGE
            if args.working_from_publication:
                from . import group_working
                working, dropped = group_working.read(args.data, groups, now, max_age)
            board = dashboard(data, assigned, working, max_age=max_age)
            if args.working_from_publication:
                board['working_source'] = 'publication'
                if dropped:
                    board['working_dropped'][dropped] += len(data['groups'])
            if args.write is not None and has_readings:
                data['observations'] = stability.observations(board, groups, key)
        missing = data['snapshot'] == UNAVAILABLE and not args.data.is_dir()
        badge_dir = None
        if args.badges is not None:
            try:
                badge_dir = home_metrics._check_out_dir(args.badges, args.data)
            except (OSError, ValueError):
                _log('invalid_output')
                return 2
        if printing:
            text = {'json': render_json, 'prometheus': render_prometheus, 'dashboard': render_dashboard}
            sys.stdout.write(text[args.format](board if args.format == 'dashboard' else data))
            sys.stdout.flush()
        if args.write is not None:
            try:
                out_dir = home_metrics._check_out_dir(args.write, args.data)
            except (OSError, ValueError):
                _log('invalid_output')
                return 2
            try:
                kept = write_outputs(out_dir, data, keep=args.keep)
            except (OSError, ValueError):
                _log('write_failed')
                return 1
            _log('written', snapshot=data['snapshot'], configured=data['configured'], history=kept)
        if badge_dir is not None:
            try:
                written, removed = write_badges(badge_dir, board, label=label)
            except (OSError, ValueError):
                _log('write_failed')
                return 1
            _log('badges_written', snapshot=data['snapshot'], badges=written, removed=removed,
                 working=sum(item['working'] is not None for item in board['groups'].values()),
                 dropped=board['working_dropped'])
        return 2 if missing else 0
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
