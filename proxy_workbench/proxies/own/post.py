"""One owner-approved empty POST, bound to the latest verified personal HTTPS check."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import time

from proxy_workbench.base import branding, admission as core
from . import (
    desk as personal, check as personal_check, history as personal_history, recovery as personal_recovery,
    tls as personal_tls,
)
from ..checks import engine as proxytool, wire_report
from ..health import history as target_health_history
from proxy_workbench.integrations.proxybroker import serve
from proxy_workbench.base.storage.backup_guard import contains_credential
from proxy_workbench.network.corporate.pac_status import _run
from ..health.local_failures import LocalFailureError

_WINDOW = min(300, core.DEFAULT_MAX_AGE_SECONDS)
_LIMIT = 4096
_TABLE = """CREATE TABLE IF NOT EXISTS private_service_post(
    id TEXT PRIMARY KEY REFERENCES personal_history(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, observed REAL NOT NULL, proof TEXT NOT NULL,
    started REAL NOT NULL, outcome TEXT NOT NULL, latency REAL, binding TEXT NOT NULL)"""
_STATES = ('unconfirmed', 'passed', 'failed', 'service_pause')


def _digest(*fields):
    return hashlib.sha256(json.dumps(fields, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def _bind(item, proof, started, outcome, latency):
    return _digest('private-post-v1', item['id'], item['revision'], float(item['checked_at']),
                   proof, float(started), outcome, latency)


def _read(conn, item, proof):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='private_service_post' AND type='table'").fetchone():
        return None
    row = conn.execute('''SELECT revision,observed,proof,started,outcome,latency,binding
                          FROM private_service_post WHERE id=?''', (item['id'],)).fetchone()
    if row is None:
        return None
    revision, checked, recorded, started, state, ms, binding = row
    if (revision < item['revision'] or revision == item['revision'] and checked < item['checked_at']):
        return None
    if (revision != item['revision'] or checked != item['checked_at'] or proof != recorded
            or not checked <= started < checked + _WINDOW or state not in _STATES
            or (state == 'passed') != (ms is not None) or ms is not None and not 0 <= ms < 2**53
            or binding != _bind(item, proof, started, state, ms)):
        raise serve.ServeError('post_check_changed')
    return {'state': state, 'started': started, 'latency_ms': ms}


def matches(desk, item, ceiling=None):
    """The port never issues a POST or consults a different account's evidence."""
    try:
        if not serve._fresh(item):
            return False
        evidence = personal_tls.evidence(desk, item)
        if not evidence:
            return False
        row = _read(desk._db['file'], item, evidence[1])
        return (row is not None and row['state'] == 'passed' and row['started'] <= time.time()
                < item['checked_at'] + core.DEFAULT_MAX_AGE_SECONDS
                and (ceiling is None or row['latency_ms'] / 1000 <= ceiling))
    except (ValueError, KeyError, TypeError, sqlite3.Error, OverflowError):
        return False


def _check_destination(url, expected_task):
    try:
        profile = personal_check.check_config(url, status=200)
        name = profile.setdefault('request_profile', branding.DEFAULT_REQUEST_PROFILE)
        profile.setdefault('request_profile_digest', branding.profile_digest(name))
        if (target_health_history.checked_url(profile, 0) != url or contains_credential(url)
                or personal_check.content_reference(profile) is not None):
            raise ValueError
        # The previous check may have selected 200 explicitly or accepted
        # the ordinary successful status range. Match its full profile ID.
        if expected_task not in {personal_history.profile_id(config['targets'][0]) for config in (
                profile, personal_check.check_config(url))}:
            raise ValueError
        return profile
    except (ValueError, KeyError, TypeError, LocalFailureError):
        raise serve.ServeError('post_target_mismatch') from None


def _prepare(desk, item, url):
    if not serve._fresh(item):
        raise serve.ServeError('check_first')
    evidence = personal_tls.evidence(desk, item)
    if not evidence:
        raise serve.ServeError('verified_get_required')
    task, proof = evidence
    original = _check_destination(url, task)
    saved = _read(desk._db['file'], item, proof)
    if saved is not None:
        return dict(saved, attempted_now=False)
    deadline = item['checked_at'] + _WINDOW
    if not time.time() < deadline:
        raise serve.ServeError('verified_get_required')
    store = desk._store('file')
    access = desk._access(store, item)
    if not store.usable(access):
        raise serve.ServeError('check_first')
    desk._admission_limits([item])
    personal_recovery.check_delay(desk, [item], original)
    rules = proxytool.load_local_denylist(desk.path.parent)
    if rules.error or rules.invalid or rules.match(url) or rules.match(item['proxy']):
        raise serve.ServeError('blocked')
    digest = _digest('one-empty-post-v1', str(desk._file.path), desk._file.stamp, item['id'],
                     item['revision'], proof, url, rules.digest, _LIMIT)
    return original, rules, access, proof, deadline, digest


def _reserve(desk, item, proof, started, state='unconfirmed', latency=None):
    conn = desk._db['file']
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute(_TABLE)
        old = _read(conn, item, proof)
        if state == 'unconfirmed':
            if old is not None:
                raise serve.ServeError('post_check_changed')
        elif old is None or old['state'] != 'unconfirmed' or old['started'] != started:
            raise serve.ServeError('post_check_changed')
        conn.execute("""INSERT INTO private_service_post VALUES(?,?,?,?,?,?,?,?)
                        ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,observed=excluded.observed,
                        proof=excluded.proof,started=excluded.started,outcome=excluded.outcome,
                        latency=excluded.latency,binding=excluded.binding""",
                     (item['id'], item['revision'], item['checked_at'], proof, started, state, latency,
                      _bind(item, proof, started, state, latency)))
    # On a lost response an unconfirmed record remains in the same encrypted vault.
    desk._save_file()


def _compare(desk, item, url, confirm):
    prepared = _prepare(desk, item, url)
    if isinstance(prepared, dict):
        return prepared
    original, rules, access, proof, deadline, digest = prepared
    if confirm is None:
        return {'state': 'preview', 'confirm_post': digest, 'expires_at': deadline, 'max_response_bytes': _LIMIT,
                'attempted_now': False, 'warning': 'One empty POST can change server state. Use an owned test URL only.'}
    if confirm != digest:
        raise serve.ServeError('post_check_changed')
    started = time.time()
    clock = time.monotonic()
    target = dict(original['targets'][0], method='POST', own=True, scope='trusted')
    config = dict(original, targets=[target], max_bytes=_LIMIT, exit_lookup=False)
    endpoint = personal.parse_entry(item['proxy']).endpoint
    vault, unlock = desk._file, desk._file.unlock_id

    class Run(personal._PrivateCheckRun):
        def check(self):
            super().check()
            now = time.time()
            if now < started or max(now, started + (time.monotonic() - clock)) >= deadline:
                raise serve.ServeError('post_check_expired')
            vault.require_current(unlock)
            current = proxytool.load_local_denylist(desk.path.parent)
            if current.error or current.invalid or current.digest != rules.digest:
                raise serve.ServeError('blocked')

    limiter = Run(1, config, desk.stop, [item])
    salt = os.urandom(16)
    limiter.on_delay = lambda when: personal_recovery.record_delay(desk, 'file', salt, original, when)
    limiter.check()
    _reserve(desk, item, proof, started)
    limiter.check()
    result = _run(personal_check.check_one(desk._store('file'), access, endpoint, config, limiter, rules))
    vault.require_current(unlock)
    elapsed = result[1]
    passed = (result[0] == 'passed' and not limiter.backoff
              and getattr(result, 'service_tls', None) == wire_report.post_tls_binding(item['proxy'], url)
              and personal_tls.verified_reply(getattr(result, 'lesson', None), item['proxy'], 'POST')
              and type(elapsed) in (float, int) and math.isfinite(elapsed) and 0 <= elapsed < 2**53)
    state = 'passed' if passed else 'service_pause' if limiter.backoff else 'failed'
    latency = float(elapsed) if passed else None
    _reserve(desk, item, proof, started, state, latency)
    return {'state': state, 'latency_ms': latency, 'started': started, 'attempted_now': True}


def run(args):
    groups = (args.data, args.account, args.revision, args.target)
    if (any(len(group) != 1 for group in groups) or len(args.confirm_post or ()) > 1
            or args.confirm_owner != 1 or not re.fullmatch('acc_[a-f0-9]{24}', args.account[0])
            or not 1 <= args.revision[0] < 2**53
            or args.confirm_post and not re.fullmatch('[a-f0-9]{64}', args.confirm_post[0])):
        raise serve.ServeError('invalid_arguments')
    with serve._file_desk(args.data[0], args.passphrase_stdin) as desk, desk.lock:
        item, = desk._selected({'ids': args.account, 'expected_accesses': [['file', args.revision[0]]]})
        result = _compare(desk, item, args.target[0], args.confirm_post[0] if args.confirm_post else None)
        print(json.dumps(result))
        return 0 if result['state'] in ('preview', 'passed') else 1
