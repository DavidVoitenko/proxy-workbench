"""Desktop access to the existing weekly archive policy for this workspace only."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import time

from proxy_workbench.base.storage import db
from . import orphan_evidence, orphan_retention, orphan_weekly, orphans


_SESSION = secrets.token_bytes(32)
_LIFETIME = 600
_TICKET = re.compile(r'([0-9]{1,12})\.([0-9a-f]{64})\.([0-9a-f]{64})')
_ACTIONS = {
    'status': {'action'},
    'preview': {'action', 'limit'},
    'enable': {'action', 'limit', 'token', 'confirm'},
    'once': {'action', 'limit', 'token', 'confirm'},
    'disable': {'action', 'token', 'confirm'},
    'undo': {'action', 'token', 'confirm'},
}
_EVENTS = {'enable', 'disable', 'suspended', 'archive', 'undo', 'blocked', 'empty'}
for _action, _fields in tuple(_ACTIONS.items()):
    _ACTIONS['history-' + _action] = _fields | ({'retention_days'} if 'limit' in _fields else set())
_REASONS = {
    'source_selection_unverified', 'sources_disabled_or_paused', 'manual_sources_present',
    'source_paused_or_stale', 'source_history_incomplete', 'private_or_unverified_sidecar',
    'unfinished_jobs', 'public_base_unavailable', 'archive_identity_unknown',
    'archive_membership_changed', 'archive_limit', 'import_history_unverified',
    'no_verified_scan_in_last_30_days', 'no_new_verified_scan', 'policy_inputs_changed',
    'no_eligible_history', 'batch_too_small', 'job_history_unverified', 'unsupported_database_structure',
    'incomplete_job_selection', 'plaintext_credentials_present', 'sqlite_version_unsupported',
}


def _ticket(action, digest, issued):
    if not digest:
        return None
    content = f'{issued}.{digest}'
    signature = hmac.new(_SESSION, f'{action}.{content}'.encode('ascii'), hashlib.sha256).hexdigest()
    return f'{content}.{signature}'


def _approved(action, value):
    match = _TICKET.fullmatch(value) if type(value) is str else None
    if match:
        stamp, digest, _ = match.groups()
        if (0 <= time.time() - int(stamp) < _LIFETIME
                and hmac.compare_digest(value, _ticket(action, digest, stamp))):
            return digest
    return None


def _reasons(values):
    if not isinstance(values, list) or not all(type(v) is str and v in _REASONS for v in values):
        return ['unavailable']
    return values


def _stamp(value):
    return value if type(value) in (float, int) and 0 < value <= 253402300799 else None


def _response(action, result):
    now = int(time.time())
    prefix = 'history-' if action.startswith('history-') else ''
    view = dict(ok=True, action=action, deleted=0, moved=result['moved'], limit=result['limit'],
                next_run_at=_stamp(result['next_run_at']))
    if prefix:
        view.update(retention_days=result['retention_days'], database_bytes=result['database_bytes'],
                    compacted=result.get('compacted'), reclaimed_bytes=result.get('reclaimed_bytes', 0))
    if action == prefix + 'preview':
        if prefix:
            view.update(total=result['total'], jobs=result['jobs'])
        else:
            view.update(public=result['public'], archived=result['archived'],
                        verified_sources=result['verified_sources'])
        return dict(view, eligible=result['eligible'], projected=result['projected'], blockers=_reasons(result['blockers']),
                    latest_verified_scan_at=_stamp(result['latest_verified_scan_at']),
                    once_token=_ticket(prefix + 'once', result.get('once_preview'), now),
                    enable_token=_ticket(prefix + 'enable', result['enable_preview'], now))
    history = []
    for row in result['history']:
        event, count = row['action'], row['moved']
        if (type(event) is not str or event not in _EVENTS or type(count) is not int
                or not 0 <= count <= orphan_evidence.MAX_MOVES or _stamp(row['at']) is None):
            raise ValueError('invalid_journal')
        history.append(dict(at=row['at'], action=event, moved=count, blockers=_reasons(row['blockers'])))
    return dict(view, enabled=result['enabled'], due=result['due'], history=history,
                undo_count=result.get('undo_count', 0), undo_token=_ticket(prefix + 'undo', result['undo_preview'], now),
                disable_token=_ticket(prefix + 'disable', result.get('disable_preview'), now))


def handler(app, payload):
    """Return fixed codes and aggregate evidence only. No path, batch or journal row inputs."""
    action = payload.get('action') if type(payload) is dict else None
    if type(action) is not str or action not in _ACTIONS or payload.keys() != _ACTIONS[action]:
        return dict(ok=False, code='invalid_request')
    limit = payload.get('limit')
    if 'limit' in payload and (type(limit) is not int or not 1 <= limit <= orphan_evidence.MAX_MOVES):
        return dict(ok=False, code='invalid_limit')
    days = payload.get('retention_days')
    if 'retention_days' in payload and (type(days) is not int or not 90 <= days <= orphan_retention._MAX_DAYS):
        return dict(ok=False, code='invalid_days')
    token = None
    if 'confirm' in payload:
        if payload['confirm'] is not True:
            return dict(ok=False, code='confirmation_required')
        token = _approved(action, payload['token'])
        if token is None:
            return dict(ok=False, code='stale')
    try:
        if not (app.data / db.DB_FILENAME).exists():
            return dict(ok=False, code='missing')
        if action.startswith('history-'):
            result = orphan_retention.command(app.data, action.removeprefix('history-'), days, limit, token)
        else:
            result = orphan_weekly.command(app.data, action, limit=limit, confirmation=token, desktop=True)
        return _response(action, result)
    except orphans.ReportError as exc:
        reason = str(exc)
        if reason == orphan_weekly._CHANGED or reason.startswith('No weekly archive policy'):
            code = 'stale'
        elif reason.startswith(('Workbench is busy', 'Weekly archive deferred')):
            code = 'busy'
        elif reason.startswith('Clock rollback'):
            code = 'clock'
        elif reason.startswith('The last batch is no longer'):
            code = 'undo_blocked'
        else:
            code = 'unavailable'
    except sqlite3.Error as exc:
        code = 'busy' if getattr(exc, 'sqlite_errorcode', 0) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) else 'unavailable'
    except (OSError, ValueError, RecursionError, OverflowError, TypeError, KeyError):
        code = 'unavailable'
    return dict(ok=False, code=code)
