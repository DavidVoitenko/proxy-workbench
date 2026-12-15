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

Trust rules
-----------
* ``used_bytes`` is reported only when it is exact: a metered group with no
  open reservation, or a reservation whose window has already ended. While a
  reservation is open in the current window the true usage is unknown, so
  only ``used_bytes_lower_bound`` (the last checkpoint) is shown. The
  reserved balance is never reported as usage.
* Unlimited groups are not metered by the manager, so their usage is unknown.
* Unknown values are ``null`` in JSON and omitted from Prometheus.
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
import secrets
import stat
import sys
import tempfile
import time

from . import group_ports, home_metrics, route_policy
from .traffic_budget import TrafficBudget, _window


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
                           clock=lambda: now).snapshot()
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


def sample(data_dir, *, now=None, key=b''):
    """One sample of every group's counters. Fails closed."""
    now = time.time() if now is None else now
    state, groups, reserved = read_snapshot(data_dir)
    result = dict(schema=SCHEMA_VERSION, t=int(now), snapshot=state, configured=None,
                  reservations_open=None, groups={})
    if state not in (OK, ABSENT):
        return result
    try:
        entries = {pseudonym(group['id'], key): _group_sample(group, group['id'] in reserved, now)
                   for group in groups}
    except (ValueError, TypeError, OverflowError, OSError):
        return dict(result, snapshot=CORRUPT)
    if len(entries) != len(groups):
        return dict(result, snapshot=CORRUPT)
    result.update(configured=len(groups), reservations_open=len(reserved),
                  groups=dict(sorted(entries.items())))
    return result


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
    return (isinstance(item, dict) and set(item) == set(SAMPLE_KEYS) and item['schema'] == SCHEMA_VERSION
            and type(item['t']) is int and item['snapshot'] in SNAPSHOT_STATES
            and all(item[key] is None or (type(item[key]) is int and item[key] >= 0)
                    for key in ('configured', 'reservations_open'))
            and isinstance(item['groups'], dict)
            and all(isinstance(name, str) and len(name) == 17 and name[0] == 'g' for name in item['groups'])
            and all(map(_valid_entry, item['groups'].values())))


def read_history(path):
    """Return the valid samples in time order. Damaged lines are skipped."""
    try:
        raw = _read_regular(path, MAX_HISTORY_BYTES)
    except FileNotFoundError:
        return []
    history = []
    for line in raw.decode('utf-8', 'replace').splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if _valid_sample(item):
            history.append(item)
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
    lines.append(render_json(data).rstrip('\n'))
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


def load_key(path):
    """Read a pseudonym key, creating a private random one if it does not exist."""
    path = Path(path)
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    except FileExistsError:
        key = _read_regular(path, 1024)
    else:
        key = secrets.token_bytes(32)
        with os.fdopen(handle, 'wb') as stream:
            stream.write(key)
    if not 16 <= len(key) <= 1024:
        raise ValueError('pseudonym key must hold 16 to 1024 bytes')
    return key


def _log(result, **fields):
    print(json.dumps(dict(result=result, **fields)), flush=True)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo values that could be paths or keys.
        self.exit(2, '{"error": "invalid_arguments"}\n')


def _keep(value):
    number = int(value)
    if not 1 <= number <= 10**6:
        raise ValueError
    return number


def _parser():
    parser = _Parser(prog='python -m proxy_workbench.group_metrics', description=__doc__.split('\n\n')[0],
                     allow_abbrev=False)
    parser.add_argument('--data', type=Path, required=True, help='existing Workbench data directory')
    parser.add_argument('--key-file', type=Path,
                        help='private pseudonym key, created with 32 random bytes if missing')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--format', choices=tuple(OUTPUT_FILES), default='json',
                        help='print one document to stdout (default json)')
    output.add_argument('--write', type=Path, metavar='DIR',
                        help='replace both files and append the history in this dedicated folder')
    parser.add_argument('--keep', type=_keep, default=DEFAULT_KEEP,
                        help=f'samples kept in the history (default {DEFAULT_KEEP})')
    return parser


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return stop.code
    try:
        try:
            key = b'' if args.key_file is None else load_key(args.key_file)
        except (OSError, ValueError):
            _log('invalid_key')
            return 2
        data = sample(args.data, key=key)
        missing = data['snapshot'] == UNAVAILABLE and not args.data.is_dir()
        if args.write is None:
            sys.stdout.write(render_json(data) if args.format == 'json' else render_prometheus(data))
            sys.stdout.flush()
        else:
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
        return 2 if missing else 0
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
