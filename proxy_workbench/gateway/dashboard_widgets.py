"""Generate local dashboard examples, Markdown tables and badge snippets.

Offline or loopback-only (`127.0.0.1`). Reads the saved anonymized group
budget snapshot via :mod:`proxy_workbench.gateway.group_metrics`, the active
publication summary via :mod:`proxy_workbench.gateway.home_metrics`, and optionally a
running local :class:`proxy_workbench.gateway.group_metrics_http.GroupMetricsServer`
on ``127.0.0.1``.

The live configuration examples include the selected loopback port. Local
updates require confirmation of the previous manifest revision.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time

from . import group_metrics, home_metrics
from proxy_workbench.base import project_sign, route_policy
from proxy_workbench.base.held import patiently


SCHEMA_VERSION = 1
HOST = '127.0.0.1'
OK, UNAVAILABLE = 'ok', 'unavailable'
STATUSES = (OK, UNAVAILABLE)
UNAVAILABLE_REASONS = (
    'server_unreachable',
    'server_unavailable',
    'invalid_server_response',
    'snapshot_corrupt',
    'snapshot_unavailable',
    'key_mismatch',
    'server_stale',
    'invalid_key',
    'invalid_working',
)

DEFAULT_MAX_GROUPS = 32
MAX_GROUPS_LIMIT = 100
MAX_SERVER_GROUPS = 500
DEFAULT_REFRESH_SECONDS = 60
MIN_REFRESH_SECONDS = 10
MAX_REFRESH_SECONDS = 86400
HTTP_TIMEOUT = 3.0
MAX_HTTP_BYTES = 1 * 2**20
SERVER_MAX_AGE = 300
MAX_MANIFEST_BYTES = 64 * 1024

MANIFEST_FILE = 'dashboard-widgets-manifest.json'
OUTPUT_FILES = {
    'json': 'widget-summary.json',
    'homepage': 'homepage-services.yaml',
    'dashy': 'dashy-section.json',
    'endpoints': 'widget-endpoints.json',
    'markdown': 'status-table.md',
    'readme': 'readme-badges.md',
}
FORMATS = tuple(OUTPUT_FILES)

REVISION_RE = re.compile(r'[0-9a-f]{32}')
_SHA256_RE = re.compile(r'[0-9a-f]{64}')
_PUBLIC_PLACEHOLDER = '<URL_ENCODED_PUBLIC_HTTPS_URL>'
_HOMEPAGE_FORMATS = frozenset({'number', 'bytes', 'text'})
_TOTAL_KEYS = (
    'configured',
    'shown',
    'truncated',
    'working_known',
    'working_sum',
    'assigned_known',
    'assigned_sum',
    'exhausted',
    'down',
)


class RevisionError(ValueError):
    """Refusal to overwrite files when revision confirmation or integrity fails."""

    def __init__(self, code, current_revision=None):
        super().__init__(code)
        self.code = code
        self.current_revision = current_revision


def valid_metrics_port(port):
    """Allow only unprivileged TCP ports 1024..65535 on 127.0.0.1."""
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('metrics_port must be an integer in 1024..65535')
    return port


def _nonneg_int(value):
    return type(value) is int and 0 <= value < 2**53


def _opt_nonneg_int(value):
    return value is None or _nonneg_int(value)


def _read_regular_checked(path, limit, *, private_only=False):
    """Read a regular non-symlink file safely without echoing paths or bytes."""
    path = Path(path)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('not a regular file')
    flags = os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    handle = patiently(lambda: os.open(path, flags))
    try:
        st = os.fstat(handle)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError('not a regular file')
        if private_only and os.name != 'nt' and (stat.S_IMODE(st.st_mode) & 0o077) != 0:
            raise ValueError('key permissions too permissive')
        with os.fdopen(handle, 'rb', closefd=False) as stream:
            raw = stream.read(limit + 1)
    finally:
        os.close(handle)
    if len(raw) > limit:
        raise ValueError('file too large')
    return raw


def read_private_key(path):
    """Read an existing private pseudonym key (0600 on POSIX). Never creates one."""
    key = _read_regular_checked(path, 1024, private_only=True)
    if not 16 <= len(key) <= 1024:
        raise ValueError('pseudonym key must hold 16 to 1024 bytes')
    return key


def _validate_live_board(doc):
    if not isinstance(doc, dict) or set(doc) != set(group_metrics.DASHBOARD_KEYS):
        raise ValueError('invalid board keys')
    if type(doc['schema']) is not int or doc['schema'] != group_metrics.BADGE_SCHEMA:
        raise ValueError('invalid board schema')
    if type(doc['generated_at']) is not int or doc['generated_at'] <= 0:
        raise ValueError('invalid generated_at')
    if doc['snapshot'] not in group_metrics.SNAPSHOT_STATES:
        raise ValueError('invalid snapshot state')
    if not _opt_nonneg_int(doc['configured']):
        raise ValueError('invalid configured count')
    if doc['working_source'] not in ('none', 'file', 'publication'):
        raise ValueError('invalid working_source')
    if doc['working_source'] == 'none':
        if doc['working_max_age_seconds'] is not None or doc['working_dropped'] is not None:
            raise ValueError('unexpected working metadata')
    else:
        max_age = doc['working_max_age_seconds']
        dropped = doc['working_dropped']
        if type(max_age) is not int or not 60 <= max_age <= 10**7:
            raise ValueError('invalid working_max_age_seconds')
        if (not isinstance(dropped, dict) or set(dropped) != set(group_metrics.DROP_REASONS)
                or not all(_nonneg_int(v) for v in dropped.values())):
            raise ValueError('invalid working_dropped')
    groups = doc['groups']
    if not isinstance(groups, dict) or len(groups) > MAX_SERVER_GROUPS:
        raise ValueError('invalid groups container')
    if doc['snapshot'] in (group_metrics.OK, group_metrics.ABSENT) and (
            doc['configured'] != len(groups) or (doc['snapshot'] == group_metrics.ABSENT and groups)):
        raise ValueError('inconsistent group count')
    for name, entry in groups.items():
        if not isinstance(name, str) or not group_metrics._PSEUDONYM.fullmatch(name):
            raise ValueError('invalid pseudonym')
        if not isinstance(entry, dict) or set(entry) != set(group_metrics.BADGE_KEYS):
            raise ValueError('invalid group entry')
        if entry['state'] not in group_metrics.BADGE_STATES:
            raise ValueError('invalid group state')
        if entry['period'] not in group_metrics.PERIODS:
            raise ValueError('invalid group period')
        if type(entry['limited']) is not bool or type(entry['reservation_open']) is not bool:
            raise ValueError('invalid group flags')
        if not all(_opt_nonneg_int(entry[k]) for k in (
                'assigned', 'working', 'working_checked_at', 'working_age_seconds',
                'limit_bytes', 'used_bytes', 'used_bytes_lower_bound', 'remaining_bytes', 'reset_at')):
            raise ValueError('invalid group numeric field')
        checked = entry['working_checked_at']
        if entry['working'] is None:
            if checked is not None or entry['working_age_seconds'] is not None:
                raise ValueError('unexpected measurement time')
        elif (doc['working_source'] == 'none' or not checked
              or checked > doc['generated_at'] + group_metrics.CLOCK_SKEW
              or entry['working_age_seconds'] != max(0, doc['generated_at'] - checked)
              or entry['working_age_seconds'] > doc['working_max_age_seconds']
              or (entry['assigned'] is not None and entry['working'] > entry['assigned'])):
            raise ValueError('inconsistent working count')
        limit = entry['limit_bytes']
        used = entry['used_bytes']
        lower = entry['used_bytes_lower_bound']
        remaining = entry['remaining_bytes']
        if (entry['state'] != group_metrics._badge_state(entry)
                or entry['limited'] != (limit is not None)
                or (limit is None and any(x is not None for x in (used, lower, remaining)))
                or (limit is not None and used is None and
                    (not entry['reservation_open'] or lower is None or remaining is not None))
                or (used is not None and (lower is not None or remaining != max(0, limit - used)))):
            raise ValueError('inconsistent budget')
    return doc


def fetch_live_dashboard(port, *, timeout=HTTP_TIMEOUT, max_bytes=MAX_HTTP_BYTES):
    """Fetch ``/group-dashboard.json`` from ``127.0.0.1:port`` strictly without proxies."""
    valid_metrics_port(port)
    timeout = float(timeout)
    if not math.isfinite(timeout) or not 0.0 < timeout <= 30.0:
        raise ValueError('timeout must be within (0, 30]')
    if type(max_bytes) is not int or not 1 <= max_bytes <= 16 * 2**20:
        raise ValueError('max_bytes must be within 1..16MiB')

    meta = dict(reachable=False, http_status=None, snapshot=None, reason=None)
    conn = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        conn.putrequest('GET', '/group-dashboard.json', skip_host=True, skip_accept_encoding=True)
        conn.putheader('Host', f'{HOST}:{port}')
        conn.putheader('Accept', 'application/json')
        conn.endheaders()
        resp = conn.getresponse()
        meta['reachable'] = True
        meta['http_status'] = resp.status
        raw = resp.read(max_bytes + 1)
    except (OSError, http.client.HTTPException, TimeoutError):
        meta['reason'] = 'server_unreachable'
        return None, meta
    finally:
        conn.close()

    if len(raw) > max_bytes:
        meta['reason'] = 'invalid_server_response'
        return None, meta

    if resp.status != 200:
        try:
            err_doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        except Exception:
            err_doc = None
        if isinstance(err_doc, dict) and err_doc.get('snapshot') in (
                group_metrics.CORRUPT, group_metrics.UNAVAILABLE):
            meta['snapshot'] = err_doc['snapshot']
            meta['reason'] = ('snapshot_corrupt' if err_doc['snapshot'] == group_metrics.CORRUPT
                              else 'snapshot_unavailable')
        else:
            meta['reason'] = 'server_unavailable'
        return None, meta

    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        _validate_live_board(doc)
    except (UnicodeDecodeError, ValueError, TypeError, RecursionError):
        meta['reason'] = 'invalid_server_response'
        return None, meta

    meta['snapshot'] = doc['snapshot']
    if doc['snapshot'] == group_metrics.CORRUPT:
        meta['reason'] = 'snapshot_corrupt'
        return None, meta
    if doc['snapshot'] == group_metrics.UNAVAILABLE:
        meta['reason'] = 'snapshot_unavailable'
        return None, meta
    if doc['snapshot'] not in (group_metrics.OK, group_metrics.ABSENT):
        meta['reason'] = 'invalid_server_response'
        return None, meta
    return doc, meta


def _budget_text(entry):
    if entry['remaining_bytes'] == 0:
        return f"limit reached ({entry['period']})"
    if not entry['limited']:
        return 'no limit'
    if entry['remaining_bytes'] is not None:
        return (f"{group_metrics._size(entry['remaining_bytes'])} / "
                f"{group_metrics._size(entry['limit_bytes'])} left ({entry['period']})")
    lower = entry['used_bytes_lower_bound']
    if lower is None:
        return f"usage unknown ({entry['period']})"
    return f"≥{group_metrics._size(lower)} / {group_metrics._size(entry['limit_bytes'])} used ({entry['period']})"


def _publication_block(pub):
    age = pub['age_seconds']
    return {
        'state': pub['state'],
        'available': pub['available'],
        'minimum': pub['minimum'],
        'published_at': pub['published_at'],
        'age_seconds': age,
        'age_text': None if age is None else home_metrics._age(age),
    }


def _utc_text(ts):
    if type(ts) is not int or not 0 < ts < 253402300800:
        return 'unknown'
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')


def _build_group_item(name, entry, *, metrics_port=None):
    age = entry['working_age_seconds']
    item = {
        'group': name,
        'state': entry['state'],
        'working': entry['working'],
        'assigned': entry['assigned'],
        'working_checked_at': entry['working_checked_at'],
        'working_age_seconds': age,
        'working_age_text': None if age is None else home_metrics._age(age),
        'period': entry['period'],
        'limited': entry['limited'],
        'remaining_bytes': entry['remaining_bytes'],
        'limit_bytes': entry['limit_bytes'],
        'used_bytes': entry['used_bytes'],
        'used_bytes_lower_bound': entry['used_bytes_lower_bound'],
        'reservation_open': entry['reservation_open'],
        'reset_at': entry['reset_at'],
        'budget_text': _budget_text(entry),
    }
    if metrics_port is not None:
        item['shield_url'] = f'http://{HOST}:{metrics_port}/shields/{name}.json'
    return item


def build_summary(
    *,
    data_dir=None,
    metrics_port=None,
    key=b'',
    working=None,
    working_from_publication=False,
    working_max_age=group_metrics.WORKING_MAX_AGE,
    pub_min=1,
    pub_max_age=home_metrics.DEFAULT_MAX_AGE,
    max_groups=DEFAULT_MAX_GROUPS,
    now=None,
    timeout=HTTP_TIMEOUT,
    max_bytes=MAX_HTTP_BYTES,
):
    """Build a compact anonymized summary from saved groups and/or GroupMetricsServer.

    Returns ``(summary_dict, verified_board_or_none)``. Fails closed whenever
    the live server or local snapshot is unavailable, corrupt, stale or keyed
    differently.
    """
    if data_dir is None and metrics_port is None:
        raise ValueError('either data_dir or metrics_port is required')
    if metrics_port is not None:
        valid_metrics_port(metrics_port)
    if type(max_groups) is not int or not 1 <= max_groups <= MAX_GROUPS_LIMIT:
        raise ValueError(f'max_groups must be within 1..{MAX_GROUPS_LIMIT}')
    if type(working_max_age) is not int or not 60 <= working_max_age <= 10**7:
        raise ValueError('working_max_age must be within 60..10000000')
    if type(pub_min) is not int or not 1 <= pub_min <= 10**6:
        raise ValueError('pub_min must be >= 1')
    if type(pub_max_age) is not int or not 60 <= pub_max_age <= 10**7:
        raise ValueError('pub_max_age must be within 60..10000000')

    now_int = int(time.time() if now is None else now)
    publication = None
    local_data = None
    local_assigned = None
    local_snapshot = None

    if data_dir is not None:
        data_path = Path(data_dir)
        publication = _publication_block(
            home_metrics.summary(data_path, minimum=pub_min, max_age=pub_max_age, now=now_int)
        )
        local_snapshot = group_metrics.read_snapshot(data_path)
        local_data, local_assigned = group_metrics._collect(
            data_path, now_int, key, snapshot=local_snapshot
        )

    board = None
    status = OK
    reason = None
    snapshot_state = None
    working_source = None
    server_meta = None

    if metrics_port is not None:
        live_board, meta = fetch_live_dashboard(metrics_port, timeout=timeout, max_bytes=max_bytes)
        server_meta = {
            'endpoint': f'http://{HOST}:{metrics_port}/group-dashboard.json',
            'reachable': meta['reachable'],
            'http_status': meta['http_status'],
        }
        if live_board is None:
            status = UNAVAILABLE
            reason = meta['reason']
            snapshot_state = meta['snapshot']
        elif (live_board['generated_at'] > now_int + group_metrics.CLOCK_SKEW
              or now_int - live_board['generated_at'] > SERVER_MAX_AGE
              or any(row['working_checked_at'] is not None and
                     (now_int - row['working_checked_at'] > live_board['working_max_age_seconds']
                      or row['working_checked_at'] > now_int + group_metrics.CLOCK_SKEW)
                     for row in live_board['groups'].values())):
            status = UNAVAILABLE
            reason = 'server_stale'
            snapshot_state = live_board['snapshot']
        elif local_data is not None and local_data['snapshot'] == group_metrics.CORRUPT:
            status = UNAVAILABLE
            reason = 'snapshot_corrupt'
            snapshot_state = group_metrics.CORRUPT
        elif local_data is not None and local_data['snapshot'] == group_metrics.UNAVAILABLE:
            status = UNAVAILABLE
            reason = 'snapshot_unavailable'
            snapshot_state = group_metrics.UNAVAILABLE
        elif local_data is not None and set(local_data['groups']) != set(live_board['groups']):
            status = UNAVAILABLE
            reason = 'key_mismatch'
            snapshot_state = live_board['snapshot']
        else:
            board = live_board
            snapshot_state = live_board['snapshot']
            working_source = live_board['working_source']
    else:
        snapshot_state = local_data['snapshot']
        if snapshot_state == group_metrics.CORRUPT:
            status = UNAVAILABLE
            reason = 'snapshot_corrupt'
        elif snapshot_state == group_metrics.UNAVAILABLE:
            status = UNAVAILABLE
            reason = 'snapshot_unavailable'
        else:
            working_map = working
            dropped = None
            if working_from_publication:
                from . import group_working
                groups_by_pseudo = (
                    {group_metrics.pseudonym(item['id'], key): item for item in local_snapshot[1]}
                    if local_data['groups'] else {}
                )
                working_map, dropped = group_working.read(
                    Path(data_dir), groups_by_pseudo, now_int, working_max_age
                )
            board = group_metrics.dashboard(
                local_data, local_assigned, working_map, max_age=working_max_age
            )
            if working_from_publication:
                board['working_source'] = 'publication'
                if dropped:
                    board['working_dropped'][dropped] += len(local_data['groups'])
            working_source = board['working_source']

    if status == OK and board is not None:
        names = sorted(board['groups'])
        selected_names = names[:max_groups]
        items = [_build_group_item(name, board['groups'][name], metrics_port=metrics_port)
                 for name in selected_names]
        all_entries = list(board['groups'].values())
        working_vals = [e['working'] for e in all_entries if e['working'] is not None]
        assigned_vals = [e['assigned'] for e in all_entries if e['assigned'] is not None]
        totals = {
            'configured': len(all_entries),
            'shown': len(items),
            'truncated': max(0, len(all_entries) - len(items)),
            'working_known': len(working_vals),
            'working_sum': sum(working_vals),
            'assigned_known': len(assigned_vals),
            'assigned_sum': sum(assigned_vals),
            'exhausted': sum(1 for e in all_entries if e['state'] == 'exhausted'),
            'down': sum(1 for e in all_entries if e['state'] == 'down'),
        }
        measured_at = board['generated_at']
        age_seconds = max(0, now_int - measured_at)
    else:
        items = []
        totals = dict.fromkeys(_TOTAL_KEYS)
        measured_at = None
        age_seconds = None

    summary = {
        'schema': SCHEMA_VERSION,
        'status': status,
        'reason': reason,
        'generated_at': now_int,
        'measured_at': measured_at,
        'age_seconds': age_seconds,
        'snapshot': snapshot_state,
        'source': 'live_server' if metrics_port is not None else 'local_snapshot',
        'working_source': working_source,
        'server': server_meta,
        'publication': publication,
        'totals': totals,
        'groups': items,
    }
    return summary, (board if status == OK else None)


def render_json(summary):
    return json.dumps(summary, sort_keys=True, ensure_ascii=False) + '\n'


def widget_endpoints(summary, *, metrics_port):
    """Give dashboard owners local URLs, never a public forwarding address."""
    from .group_metrics_http import WIDGET_ROW_KEYS
    base = f'http://{HOST}:{valid_metrics_port(metrics_port)}'
    groups = {}
    if summary['status'] == OK:
        for item in summary['groups']:
            name = item['group']
            if not isinstance(name, str) or not group_metrics._PSEUDONYM.fullmatch(name) or name in groups:
                raise ValueError('invalid group label')
            groups[name] = dict(json=f'{base}/widgets/{name}.json',
                                shields=f'{base}/shields/{name}.json')
    return dict(schema=1, status=summary['status'], all_groups=base+'/widgets.json',
                fields=list(WIDGET_ROW_KEYS), groups=groups)


def _homepage_overview_mappings():
    return [
        {'field': 'snapshot', 'label': 'Snapshot'},
        {'field': 'configured', 'label': 'Groups', 'format': 'number'},
        {'field': 'working_source', 'label': 'Working Source'},
        {'field': 'generated_at', 'label': 'Measured At', 'format': 'number'},
    ]


def _homepage_group_mappings(name):
    return [
        {'field': f'groups.{name}.state', 'label': 'State'},
        {'field': f'groups.{name}.working', 'label': 'Working', 'format': 'number'},
        {'field': f'groups.{name}.assigned', 'label': 'Assigned', 'format': 'number'},
        {'field': f'groups.{name}.remaining_bytes', 'label': 'Remaining', 'format': 'bytes'},
    ]


def homepage_config(summary, *, metrics_port, refresh_seconds=DEFAULT_REFRESH_SECONDS):
    """Build a Homepage ``services.yaml`` group list using ``customapi`` widgets."""
    valid_metrics_port(metrics_port)
    if type(refresh_seconds) is not int or not MIN_REFRESH_SECONDS <= refresh_seconds <= MAX_REFRESH_SECONDS:
        raise ValueError(f'refresh_seconds must be within {MIN_REFRESH_SECONDS}..{MAX_REFRESH_SECONDS}')

    endpoint = f'http://{HOST}:{metrics_port}/group-dashboard.json'
    refresh_ms = refresh_seconds * 1000

    overview_desc = 'Local anonymized group metrics'
    if summary['status'] != OK:
        overview_desc = f"Local anonymized group metrics (status: unavailable, reason: {summary['reason']})"

    cards = [
        {
            'Group Metrics Overview': {
                'description': overview_desc,
                'widget': {
                    'type': 'customapi',
                    'url': endpoint,
                    'method': 'GET',
                    'refreshInterval': refresh_ms,
                    'display': 'list',
                    'mappings': _homepage_overview_mappings(),
                },
            }
        }
    ]
    if summary['status'] == OK:
        for item in summary['groups']:
            name = item['group']
            cards.append({
                f'Group {name}': {
                    'description': f"Anonymized group {name}",
                    'widget': {
                        'type': 'customapi',
                        'url': endpoint,
                        'method': 'GET',
                        'refreshInterval': refresh_ms,
                        'display': 'list',
                        'mappings': _homepage_group_mappings(name),
                    },
                }
            })
    return [{'Proxy Workbench': cards}]


def _resolve_dot_path(doc, field):
    cur = doc
    for part in field.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return False
        cur = cur[part]
    return True


def verify_homepage_config(config, *, metrics_port, board=None):
    """Verify Homepage ``customapi`` widget schema, loopback URL and optional live fields."""
    valid_metrics_port(metrics_port)
    expected_url = f'http://{HOST}:{metrics_port}/group-dashboard.json'
    if not isinstance(config, list) or len(config) != 1 or not isinstance(config[0], dict):
        raise ValueError('invalid homepage root')
    if set(config[0]) != {'Proxy Workbench'}:
        raise ValueError('invalid homepage section')
    cards = config[0]['Proxy Workbench']
    if not isinstance(cards, list) or not cards:
        raise ValueError('empty homepage cards')

    overview_fields = set(group_metrics.DASHBOARD_KEYS)
    badge_fields = set(group_metrics.BADGE_KEYS)
    for card in cards:
        if not isinstance(card, dict) or len(card) != 1:
            raise ValueError('invalid homepage card')
        title, body = next(iter(card.items()))
        if not isinstance(title, str) or not isinstance(body, dict):
            raise ValueError('invalid homepage card body')
        widget = body.get('widget')
        if not isinstance(widget, dict):
            raise ValueError('missing homepage widget')
        if widget.get('type') != 'customapi':
            raise ValueError('invalid widget type')
        if widget.get('url') != expected_url:
            raise ValueError('invalid widget url')
        if widget.get('method') != 'GET':
            raise ValueError('invalid widget method')
        if widget.get('display') != 'list':
            raise ValueError('invalid widget display')
        ri = widget.get('refreshInterval')
        if type(ri) is not int or not (MIN_REFRESH_SECONDS * 1000) <= ri <= (MAX_REFRESH_SECONDS * 1000):
            raise ValueError('invalid refreshInterval')
        mappings = widget.get('mappings')
        if not isinstance(mappings, list) or not mappings:
            raise ValueError('invalid mappings')
        for mapping in mappings:
            if not isinstance(mapping, dict):
                raise ValueError('invalid mapping entry')
            field = mapping.get('field')
            label = mapping.get('label')
            fmt = mapping.get('format')
            if not isinstance(field, str) or not isinstance(label, str) or not label:
                raise ValueError('invalid mapping field/label')
            if fmt is not None and fmt not in _HOMEPAGE_FORMATS:
                raise ValueError('invalid mapping format')
            parts = field.split('.')
            if len(parts) == 1:
                if parts[0] not in overview_fields:
                    raise ValueError('unknown overview mapping field')
            elif (len(parts) == 3 and parts[0] == 'groups'
                  and group_metrics._PSEUDONYM.fullmatch(parts[1]) and parts[2] in badge_fields):
                pass
            else:
                raise ValueError('unknown mapping field path')
            if board is not None and not _resolve_dot_path(board, field):
                raise ValueError(f'mapping field missing from board: {field}')
    return True


_SAFE_YAML_KEY = re.compile(r'[A-Za-z_][A-Za-z0-9_-]*')


def _yaml_key(key):
    text = str(key)
    return text if _SAFE_YAML_KEY.fullmatch(text) else json.dumps(text, ensure_ascii=False)


def _yaml_scalar(value):
    if value is None:
        return 'null'
    if type(value) is bool:
        return 'true' if value else 'false'
    if type(value) is int:
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def _dump_yaml(value, indent=0):
    prefix = ' ' * indent
    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, dict) and item:
                keys = list(item.keys())
                first_key = keys[0]
                first_val = item[first_key]
                if isinstance(first_val, (dict, list)):
                    lines.append(f'{prefix}- {_yaml_key(first_key)}:')
                    lines.extend(_dump_yaml(first_val, indent + 4))
                else:
                    lines.append(f'{prefix}- {_yaml_key(first_key)}: {_yaml_scalar(first_val)}')
                for key in keys[1:]:
                    val = item[key]
                    if isinstance(val, (dict, list)):
                        lines.append(f'{prefix}  {_yaml_key(key)}:')
                        lines.extend(_dump_yaml(val, indent + 4))
                    else:
                        lines.append(f'{prefix}  {_yaml_key(key)}: {_yaml_scalar(val)}')
            elif isinstance(item, (dict, list)):
                lines.append(f'{prefix}-')
                lines.extend(_dump_yaml(item, indent + 2))
            else:
                lines.append(f'{prefix}- {_yaml_scalar(item)}')
        return lines
    if isinstance(value, dict):
        lines = []
        for key, val in value.items():
            if isinstance(val, (dict, list)):
                lines.append(f'{prefix}{_yaml_key(key)}:')
                lines.extend(_dump_yaml(val, indent + 2))
            else:
                lines.append(f'{prefix}{_yaml_key(key)}: {_yaml_scalar(val)}')
        return lines
    return [f'{prefix}{_yaml_scalar(value)}']


def render_homepage(summary, *, metrics_port, refresh_seconds=DEFAULT_REFRESH_SECONDS, board=None):
    """Render and verify Homepage ``services.yaml`` configuration."""
    config = homepage_config(summary, metrics_port=metrics_port, refresh_seconds=refresh_seconds)
    verify_homepage_config(config, metrics_port=metrics_port, board=board)
    header = (
        '# Generated by proxy_workbench.gateway.dashboard_widgets (Homepage services.yaml customapi)\n'
        '# Loopback-only: requires GroupMetricsServer on 127.0.0.1.\n' + project_sign.comment()
    )
    return header + '\n'.join(_dump_yaml(config)) + '\n'


def dashy_config(summary, *, metrics_port):
    """Build an example Dashy ``sections`` fragment for local review."""
    valid_metrics_port(metrics_port)
    dashboard_url = f'http://{HOST}:{metrics_port}/group-dashboard.json'
    if summary['status'] == OK:
        overview_desc = (
            f"Loopback anonymized group dashboard (configured: {summary['totals']['configured']}, "
            f"snapshot: {summary['snapshot']})"
        )
    else:
        overview_desc = (
            f"Local group metrics unavailable (reason: {summary['reason']})"
        )

    items = [
        {
            'title': 'Group Dashboard JSON',
            'description': overview_desc,
            'url': dashboard_url,
            'target': 'newtab',
        }
    ]
    if summary['status'] == OK:
        for entry in summary['groups']:
            name = entry['group']
            working_part = 'unknown' if entry['working'] is None else str(entry['working'])
            items.append({
                'title': f'Group {name}',
                'description': f"state={entry['state']}, working={working_part}, {entry['budget_text']}",
                'url': f'http://{HOST}:{metrics_port}/shields/{name}.json',
                'target': 'newtab',
            })

    return {
        'schema': SCHEMA_VERSION,
        'note': (
            'Dashy section fragment (valid JSON and YAML 1.2). Links target local 127.0.0.1 '
            'endpoints directly without CORS. For embedded browser widgets or Homarr/static '
            'dashboards, use status-table.md or widget-summary.json.'
        ),
        'sections': [
            {
                'name': 'Proxy Workbench (Local)',
                'items': items,
            }
        ],
    }


def verify_dashy_config(doc, *, metrics_port):
    """Verify Dashy section structure and strict 127.0.0.1 endpoint URLs."""
    valid_metrics_port(metrics_port)
    base = f'http://{HOST}:{metrics_port}'
    if not isinstance(doc, dict) or set(doc) != {'schema', 'note', 'sections'}:
        raise ValueError('invalid dashy root')
    if doc['schema'] != SCHEMA_VERSION or not isinstance(doc['note'], str):
        raise ValueError('invalid dashy metadata')
    sections = doc['sections']
    if not isinstance(sections, list) or len(sections) != 1 or not isinstance(sections[0], dict):
        raise ValueError('invalid dashy sections')
    section = sections[0]
    if set(section) != {'name', 'items'} or not isinstance(section['name'], str):
        raise ValueError('invalid dashy section')
    items = section['items']
    if not isinstance(items, list) or not items:
        raise ValueError('empty dashy items')
    shield_re = re.compile(re.escape(base) + r'/shields/g[0-9a-f]{16}\.json')
    for idx, item in enumerate(items):
        if not isinstance(item, dict) or set(item) != {'title', 'description', 'url', 'target'}:
            raise ValueError('invalid dashy item')
        if item['target'] != 'newtab':
            raise ValueError('invalid dashy target')
        url = item['url']
        if idx == 0:
            if url != f'{base}/group-dashboard.json':
                raise ValueError('invalid dashy overview url')
        elif not shield_re.fullmatch(url):
            raise ValueError('invalid dashy shield url')
    return True


def render_dashy(summary, *, metrics_port):
    doc = dashy_config(summary, metrics_port=metrics_port)
    verify_dashy_config(doc, metrics_port=metrics_port)
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + '\n'


def render_markdown(summary):
    """Render a sanitized Markdown status table for local review.

    Contains zero URLs, zero IP addresses, zero local paths and zero private
    group identifiers.
    """
    lines = [
        '# Proxy Workbench Status',
        '',
        f"- **Status:** `{summary['status']}`"
        + (f" (`{summary['reason']}`)" if summary['reason'] else ''),
        f"- **Generated:** {_utc_text(summary['generated_at'])} (`{summary['generated_at']}`)",
    ]
    if summary['measured_at'] is not None:
        age_text = home_metrics._age(summary['age_seconds'])
        lines.append(
            f"- **Measured:** {_utc_text(summary['measured_at'])} "
            f"(`{summary['measured_at']}`, {age_text})"
        )
    else:
        lines.append('- **Measured:** unknown')

    if summary['working_source'] is not None:
        lines.append(f"- **Working source:** `{summary['working_source']}`")

    totals = summary['totals']
    if totals['configured'] is not None:
        lines.append(
            f"- **Groups:** {totals['configured']} configured, "
            f"{totals['shown']} shown"
            + (f" ({totals['truncated']} omitted)" if totals['truncated'] else '')
        )

    pub = summary['publication']
    if pub is not None and summary['status'] == OK:
        lines.extend([
            '',
            '## Publication',
            '',
            '| State | Available | Minimum | Published | Age |',
            '| --- | --- | --- | --- | --- |',
            '| `{state}` | {available} | {minimum} | {published} | {age} |'.format(
                state=pub['state'],
                available='unknown' if pub['available'] is None else pub['available'],
                minimum=pub['minimum'],
                published=_utc_text(pub['published_at']),
                age='unknown' if pub['age_text'] is None else pub['age_text'],
            ),
        ])

    lines.extend(['', '## Groups', ''])
    if summary['status'] != OK:
        lines.append(f"_Group metrics are currently unavailable (`{summary['reason']}`)._")
        return '\n'.join(lines) + '\n'

    if not summary['groups']:
        lines.append('_No groups configured._')
        return '\n'.join(lines) + '\n'

    lines.extend([
        '| Group | State | Working | Assigned | Budget | Checked | Age |',
        '| --- | --- | --- | --- | --- | --- | --- |',
    ])
    for item in summary['groups']:
        lines.append(
            '| `{group}` | `{state}` | {working} | {assigned} | {budget} | {checked} | {age} |'.format(
                group=item['group'],
                state=item['state'],
                working='unknown' if item['working'] is None else item['working'],
                assigned='unknown' if item['assigned'] is None else item['assigned'],
                budget=item['budget_text'],
                checked=_utc_text(item['working_checked_at']),
                age='unknown' if item['working_age_text'] is None else item['working_age_text'],
            )
        )
    return '\n'.join(lines) + '\n'


def _public_label(value):
    home_metrics._label(value)
    if re.search(r'\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b|\b[a-f0-9]{16}\b|\bpw[kg]_', value, re.I):
        raise ValueError('invalid label')
    return value


def render_readme(summary, *, label='proxies'):
    """Render README shields.io endpoint instructions and validated JSON samples."""
    _public_label(label)
    lines = [
        '# README Endpoint Badges',
        '',
        'These are static examples. No external service has been tested. '
        'Review every public label and value before sharing. The placeholder '
        'below requires your own public endpoint. A loopback URL is local to your device.',
        '',
        '```markdown',
        f'![Proxy Status](https://img.shields.io/endpoint?url={_PUBLIC_PLACEHOLDER})',
        '```',
        '',
        'If you deploy a static site instead of hosting endpoint JSONs, embed '
        '`status-table.md` directly.',
    ]

    pub = summary['publication']
    if pub is not None and summary['status'] == OK:
        pub_doc = {
            'state': pub['state'],
            'available': pub['available'],
            'age_seconds': pub['age_seconds'],
        }
        pub_badge = home_metrics.render_shields(pub_doc, label=label).strip()
        lines.extend([
            '',
            '## Publication Endpoint JSON Sample',
            '',
            '```json',
            pub_badge,
            '```',
        ])

    lines.extend(['', '## Group Endpoint JSON Samples', ''])
    if summary['status'] != OK:
        failed_badge = group_metrics.render_failed_badge(label=label).strip()
        lines.extend([
            f"Status is `unavailable` (`{summary['reason']}`). Example error badge",
            '',
            '```json',
            failed_badge,
            '```',
        ])
        return '\n'.join(lines) + '\n'

    if not summary['groups']:
        lines.append('_No groups configured._')
        return '\n'.join(lines) + '\n'

    for item in summary['groups']:
        badge_input = {
            'state': item['state'],
            'assigned': item['assigned'],
            'working': item['working'],
            'working_age_seconds': item['working_age_seconds'],
            'remaining_bytes': item['remaining_bytes'],
            'limited': item['limited'],
            'used_bytes_lower_bound': item['used_bytes_lower_bound'],
            'limit_bytes': item['limit_bytes'],
        }
        badge_json = group_metrics.render_badge(badge_input, label=label).strip()
        lines.extend([
            f"### `{item['group']}` (`shields/{item['group']}.json`)",
            '',
            '```json',
            badge_json,
            '```',
            '',
        ])
    return '\n'.join(lines).rstrip() + '\n'


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _compute_revision(file_hashes):
    payload = json.dumps({'schema': SCHEMA_VERSION, 'files': dict(sorted(file_hashes.items()))},
                         sort_keys=True).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()[:32]


def read_manifest(out_dir):
    """Read and validate ``dashboard-widgets-manifest.json``, or return ``None`` if absent."""
    path = Path(out_dir) / MANIFEST_FILE
    if path.is_symlink():
        raise RevisionError('manifest_corrupt')
    try:
        raw = _read_regular_checked(path, MAX_MANIFEST_BYTES)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise RevisionError('manifest_corrupt') from None

    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (UnicodeDecodeError, ValueError, TypeError, RecursionError):
        raise RevisionError('manifest_corrupt') from None

    allowed_names = set(OUTPUT_FILES.values())
    if (not isinstance(doc, dict)
            or set(doc) != {'schema', 'revision', 'previous_revision', 'files'}
            or type(doc['schema']) is not int or doc['schema'] != SCHEMA_VERSION
            or not isinstance(doc['revision'], str) or not REVISION_RE.fullmatch(doc['revision'])
            or (doc['previous_revision'] is not None
                and (not isinstance(doc['previous_revision'], str)
                     or not REVISION_RE.fullmatch(doc['previous_revision'])))
            or not isinstance(doc['files'], dict) or not doc['files']):
        raise RevisionError('manifest_corrupt')

    for name, digest in doc['files'].items():
        if name not in allowed_names or not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            raise RevisionError('manifest_corrupt')
    if doc['revision'] != _compute_revision(doc['files']):
        raise RevisionError('manifest_corrupt')
    return doc


def _within(path, parent):
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _validate_out_dir(out_dir, *, data_dir=None, protected_paths=()):
    out_dir = Path(out_dir)
    if out_dir.is_symlink():
        raise RevisionError('invalid_output')
    if data_dir is not None:
        if _within(out_dir.resolve(), Path(data_dir).resolve()):
            raise RevisionError('invalid_output')
        try:
            home_metrics._check_out_dir(out_dir, Path(data_dir))
        except (OSError, ValueError):
            raise RevisionError('invalid_output') from None
    else:
        if not out_dir.exists():
            try:
                out_dir.mkdir(mode=0o755)
            except OSError:
                raise RevisionError('invalid_output') from None
        if not out_dir.is_dir():
            raise RevisionError('invalid_output')

    real_out = out_dir.resolve()
    for protected in protected_paths:
        if protected is None:
            continue
        real_prot = Path(protected).resolve()
        if real_out == real_prot or _within(real_prot, real_out) or _within(real_out, real_prot):
            raise RevisionError('invalid_output')
    return out_dir


def _verify_existing_state(out_dir, documents, expected_revision):
    manifest = read_manifest(out_dir)
    if manifest is None:
        if expected_revision is not None:
            raise RevisionError('revision_mismatch')
        for name in documents:
            target = out_dir / name
            if target.is_symlink() or target.exists():
                raise RevisionError('foreign_file')
        return None, {}

    for name, expected_sha in manifest['files'].items():
        target = out_dir / name
        try:
            raw = _read_regular_checked(target, 16 * 2**20)
        except (OSError, ValueError):
            raise RevisionError('foreign_file', current_revision=manifest['revision']) from None
        if _sha256_bytes(raw) != expected_sha:
            raise RevisionError('foreign_file', current_revision=manifest['revision'])

    for name in documents:
        if name not in manifest['files']:
            target = out_dir / name
            if target.is_symlink() or target.exists():
                raise RevisionError('foreign_file', current_revision=manifest['revision'])

    if expected_revision is None:
        raise RevisionError('revision_required', current_revision=manifest['revision'])
    if expected_revision != manifest['revision']:
        raise RevisionError('revision_mismatch', current_revision=manifest['revision'])
    return manifest['revision'], dict(manifest['files'])


def _stage_file(target, data):
    handle, temporary = tempfile.mkstemp(prefix='.dashboard-widgets-', suffix='.tmp', dir=target.parent)
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        return temporary
    except BaseException:
        try:
            patiently(lambda: os.unlink(temporary))
        except OSError:
            pass
        raise


def write_outputs(out_dir, documents, *, expected_revision=None, data_dir=None, protected_paths=()):
    """Stage a revision-checked update, then publish the manifest last."""
    out_dir = _validate_out_dir(out_dir, data_dir=data_dir, protected_paths=protected_paths)
    allowed = set(OUTPUT_FILES.values())
    if not documents or not set(documents) <= allowed:
        raise ValueError('invalid document names')

    prev_rev, prev_files = _verify_existing_state(out_dir, documents, expected_revision)

    encoded = {name: text.encode('utf-8') for name, text in sorted(documents.items())}
    new_hashes = {name: _sha256_bytes(data) for name, data in encoded.items()}
    new_rev = _compute_revision(new_hashes)
    manifest_doc = {
        'schema': SCHEMA_VERSION,
        'revision': new_rev,
        'previous_revision': prev_rev,
        'files': new_hashes,
    }
    manifest_bytes = (json.dumps(manifest_doc, indent=2, sort_keys=True) + '\n').encode('utf-8')

    # Exclusive directory creation serializes publishers. A crash leaves a
    # visible recovery directory instead of letting the next run guess state.
    work = out_dir / '.dashboard-widgets-writing'
    try:
        work.mkdir(mode=0o700)
    except FileExistsError:
        raise RevisionError('output_busy') from None
    staged, previous, installed = {}, {}, []
    removed = sorted(set(prev_files) - set(encoded))
    try:
        for name, blob in {**encoded, MANIFEST_FILE: manifest_bytes}.items():
            staged[name] = Path(_stage_file(work / name, blob))
        # A filesystem without hard links must fail before we move originals.
        probe = work / 'link-check'
        os.link(staged[MANIFEST_FILE], probe)
        patiently(probe.unlink)
        _verify_existing_state(out_dir, documents, expected_revision)
        if prev_rev is not None:
            # Withdraw the old manifest first. Capture and check the actual
            # old files, including obsolete outputs, before publishing any.
            for name in (MANIFEST_FILE, *prev_files):
                old = work / name
                patiently(lambda src=out_dir / name, dst=old: os.replace(src, dst))
                previous[name] = old
                if name == MANIFEST_FILE:
                    if read_manifest(work)['revision'] != prev_rev:
                        raise RevisionError('revision_mismatch')
                else:
                    try:
                        captured = _read_regular_checked(old, 16 * 2**20)
                    except (OSError, ValueError):
                        raise RevisionError('foreign_file') from None
                    if _sha256_bytes(captured) != prev_files[name]:
                        raise RevisionError('foreign_file')
        # A link publishes a fully written file only if no concurrent writer
        # claimed its name. The manifest is always the last file published.
        for name, staged_file in staged.items():
            try:
                os.link(staged_file, out_dir / name)
            except FileExistsError:
                raise RevisionError('foreign_file') from None
            installed.append(name)
        _verify_existing_state(out_dir, documents, new_rev)
    except BaseException:
        conflict = False
        for name in reversed(installed):
            target = out_dir / name
            try:
                expected = manifest_bytes if name == MANIFEST_FILE else encoded[name]
                if (os.path.samestat(staged[name].lstat(), target.lstat())
                        and _read_regular_checked(target, len(expected)) == expected):
                    def _unlink_same(src=staged[name], dst=target):
                        if not os.path.samestat(src.lstat(), dst.lstat()):
                            raise ValueError('changed')
                        dst.unlink()
                    patiently(_unlink_same)
                else:
                    conflict = True
            except FileNotFoundError:
                pass
            except (OSError, ValueError):
                conflict = True
        for name, old in reversed(previous.items()):
            if conflict and name == MANIFEST_FILE:
                continue
            try:
                # Restore without replacing a file another writer created.
                os.link(old, out_dir / name, follow_symlinks=False)
                patiently(old.unlink)
            except OSError:
                conflict = True
        if conflict:
            raise RevisionError('recovery_required') from None
        raise
    else:
        for old in previous.values():
            patiently(old.unlink)
    finally:
        for path in staged.values():
            patiently(lambda p=path: p.unlink(missing_ok=True))
        try:
            patiently(work.rmdir)
        except OSError:
            # An incomplete rollback retains the original files for recovery.
            pass

    return {
        'revision': new_rev,
        'previous_revision': prev_rev,
        'files': sorted(encoded),
        'removed': removed,
    }


def _log(result, **fields):
    print(json.dumps(dict(result=result, **fields), sort_keys=True), flush=True)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo user paths, keys or tokens.
        self.exit(2, '{"error": "invalid_arguments"}\n')


def _port(value):
    if not value.isascii() or not value.isdigit():
        raise ValueError
    return valid_metrics_port(int(value))


def _bounded_int(low, high):
    def parse(value):
        if not value.lstrip('+-').isascii() or not value.isdigit():
            raise ValueError
        number = int(value)
        if not low <= number <= high:
            raise ValueError
        return number
    return parse


def _revision(value):
    if not REVISION_RE.fullmatch(value):
        raise ValueError
    return value


def _parser():
    parser = _Parser(
        prog='python -m proxy_workbench.dashboard_widgets',
        description=__doc__.split('\n\n')[0],
        allow_abbrev=False,
    )
    parser.add_argument('--data', type=Path, help='existing Workbench data directory')
    parser.add_argument(
        '--metrics-port',
        type=_port,
        metavar='PORT',
        help='loopback port (1024..65535) of an already running GroupMetricsServer',
    )
    parser.add_argument('--key-file', type=Path, help='existing private 0600 pseudonym key file')
    readings = parser.add_mutually_exclusive_group()
    readings.add_argument('--working', type=Path, metavar='FILE',
                          help='local working counts file (offline --data mode only)')
    readings.add_argument('--working-from-publication', action='store_true',
                          help='count fresh verified publication matches (offline --data mode only)')
    parser.add_argument(
        '--working-max-age',
        type=_bounded_int(60, 10**7),
        metavar='SECONDS',
        help=f'drop working counts older than this (default {group_metrics.WORKING_MAX_AGE})',
    )
    parser.add_argument('--pub-min', type=_bounded_int(1, 10**6), metavar='N',
                        help='healthy publication needs at least N unexpired addresses (default 1)')
    parser.add_argument(
        '--pub-max-age',
        type=_bounded_int(60, 10**7),
        metavar='SECONDS',
        help=f'healthy publication max age in seconds (default {home_metrics.DEFAULT_MAX_AGE})',
    )
    parser.add_argument('--label', type=_public_label, help='public sample badge label (default proxies)')
    parser.add_argument(
        '--max-groups',
        type=_bounded_int(1, MAX_GROUPS_LIMIT),
        metavar='N',
        help=f'maximum groups emitted in configs and tables (1..{MAX_GROUPS_LIMIT}, default {DEFAULT_MAX_GROUPS})',
    )
    parser.add_argument(
        '--refresh-seconds',
        type=_bounded_int(MIN_REFRESH_SECONDS, MAX_REFRESH_SECONDS),
        metavar='SECONDS',
        help=f'Homepage customapi refresh interval ({MIN_REFRESH_SECONDS}..{MAX_REFRESH_SECONDS}, default {DEFAULT_REFRESH_SECONDS})',
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--format', choices=FORMATS, help='print one generated document to stdout (default json)')
    output.add_argument('--write', type=Path, metavar='DIR',
                        help='write revision-checked documents and manifest in this dedicated folder')
    parser.add_argument('--expected-revision', type=_revision, metavar='HEX',
                        help='required 32-hex manifest revision when updating existing --write output')
    return parser


def _render_documents(summary, *, metrics_port, refresh_seconds, label, board, selected_format=None):
    builders = {
        'json': lambda: render_json(summary),
        'markdown': lambda: render_markdown(summary),
        'readme': lambda: render_readme(summary, label=label),
    }
    if metrics_port is not None:
        builders['homepage'] = lambda: render_homepage(
            summary, metrics_port=metrics_port, refresh_seconds=refresh_seconds, board=board
        )
        builders['dashy'] = lambda: render_dashy(summary, metrics_port=metrics_port)
        builders['endpoints'] = lambda: render_json(widget_endpoints(summary, metrics_port=metrics_port))
    if selected_format is not None:
        return {OUTPUT_FILES[selected_format]: builders[selected_format]()}
    return {OUTPUT_FILES[kind]: builder() for kind, builder in builders.items()}


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return stop.code
    project_sign.use(args.data)

    has_working = args.working is not None or args.working_from_publication
    if (
        (args.data is None and args.metrics_port is None)
        or (args.data is None and (
            args.key_file is not None or has_working
            or args.pub_min is not None or args.pub_max_age is not None
        ))
        or (args.metrics_port is not None and has_working)
        or (not has_working and args.working_max_age is not None)
        or (args.metrics_port is None and (
            args.refresh_seconds is not None or args.format in ('homepage', 'dashy', 'endpoints')
        ))
        or (args.expected_revision is not None and args.write is None)
    ):
        sys.stderr.write('{"error": "invalid_arguments"}\n')
        return 2

    try:
        key = b''
        invalid = None
        if args.key_file is not None:
            try:
                key = read_private_key(args.key_file)
            except (OSError, ValueError):
                invalid = 'invalid_key'

        working = None
        if args.working is not None and not invalid:
            try:
                if not stat.S_ISREG(args.working.lstat().st_mode):
                    raise ValueError
                working = group_metrics.read_working(args.working)
            except (OSError, ValueError):
                invalid = 'invalid_working'
        if invalid and args.expected_revision is None:
            _log(invalid)
            return 2

        label = args.label or 'proxies'
        max_groups = DEFAULT_MAX_GROUPS if args.max_groups is None else args.max_groups
        refresh_seconds = DEFAULT_REFRESH_SECONDS if args.refresh_seconds is None else args.refresh_seconds
        working_max_age = group_metrics.WORKING_MAX_AGE if args.working_max_age is None else args.working_max_age
        pub_min = 1 if args.pub_min is None else args.pub_min
        pub_max_age = home_metrics.DEFAULT_MAX_AGE if args.pub_max_age is None else args.pub_max_age

        missing_data = args.data is not None and not args.data.is_dir()

        if invalid:
            # Never fall back to unkeyed pseudonyms or stale working counts.
            board = None
            summary = dict(schema=SCHEMA_VERSION, status=UNAVAILABLE, reason=invalid,
                           generated_at=int(time.time()), measured_at=None, age_seconds=None,
                           snapshot=None, source='live_server' if args.metrics_port else 'local_snapshot',
                           working_source=None, server=None, publication=None,
                           totals=dict.fromkeys(_TOTAL_KEYS), groups=[])
        else:
            summary, board = build_summary(
                data_dir=args.data, metrics_port=args.metrics_port, key=key, working=working,
                working_from_publication=args.working_from_publication, working_max_age=working_max_age,
                pub_min=pub_min, pub_max_age=pub_max_age, max_groups=max_groups,
            )

        if args.write is None:
            selected = args.format or 'json'
            docs = _render_documents(
                summary,
                metrics_port=args.metrics_port,
                refresh_seconds=refresh_seconds,
                label=label,
                board=board,
                selected_format=selected,
            )
            sys.stdout.write(next(iter(docs.values())))
            sys.stdout.flush()
            return 2 if missing_data else 0

        docs = _render_documents(
            summary,
            metrics_port=args.metrics_port,
            refresh_seconds=refresh_seconds,
            label=label,
            board=board,
        )
        try:
            written = write_outputs(
                args.write,
                docs,
                expected_revision=args.expected_revision,
                data_dir=args.data,
                protected_paths=(args.key_file, args.working),
            )
        except RevisionError as err:
            fields = {}
            if err.current_revision is not None:
                fields['current_revision'] = err.current_revision
            _log(err.code, **fields)
            return 2
        except OSError:
            _log('write_failed')
            return 1

        _log(
            'written',
            status=summary['status'],
            reason=summary['reason'],
            revision=written['revision'],
            previous_revision=written['previous_revision'],
            files=written['files'],
            removed=written['removed'],
        )
        if invalid:
            return 2
        if missing_data:
            _log('data_unavailable')
            return 2
        return 0
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
