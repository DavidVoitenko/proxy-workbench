"""Read-only selection of whole, self-contained public checks for cold storage."""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass, field

from proxy_workbench.base.storage import db
from . import partition as history, orphan_evidence
from ..jobs import store as jobs

# Both kinds use an immutable queue and the same complete-item journal.
# A retry has extra state transitions and control references, so is excluded.
PUBLIC_CHECK_KINDS = ('check', 'recheck')
_TABLES = ('job', 'job_item', 'job_event', 'checkpoint', 'observations')
_CONTROL = frozenset({
    'interactive_recheck', 'retry_of', 'batch_of', 'schedule_run_id', 'schedule_id', 'cli_run', 'cli_resume',
    'idempotency_key', 'action', 'paused', 'suspend', 'interrupt', 'batches', 'failed_cost',
})


def _reject_constant(_value):
    raise ValueError('non-finite JSON number')


class _References:
    """Check links in both directions, including links from jobs that failed earlier tests."""

    def __init__(self, conn):
        self.held = set()
        self.owner = {}
        for identifier, owner in conn.execute(
            'SELECT id, id FROM job UNION ALL SELECT id, job_id FROM observations'
        ):
            if not isinstance(identifier, str) or not identifier.strip() or identifier in self.owner:
                raise ValueError('ambiguous history identity')
            if owner is not None and not isinstance(owner, str):
                raise ValueError('invalid history owner')
            self.owner[identifier] = owner

    def link(self, value, source=None):
        if value is not None and not isinstance(value, str):
            raise ValueError('invalid history reference')
        if value in self.owner:
            target = self.owner[value]
            if target is None:
                target = value  # A standalone observation is its own unit of retention.
            if target != source:
                self.held.update((source, target))

    def read(self, raw, source=None):
        if not isinstance(raw, str) or len(raw.encode('utf-8')) > history.JSON_FIELD_MAX_BYTES:
            raise ValueError('invalid history field')
        doc = json.loads(raw, object_pairs_hook=orphan_evidence.unique_fields, parse_constant=_reject_constant)
        if not isinstance(doc, dict):
            raise ValueError('expected a history object')
        stack = [doc]
        while stack:
            part = stack.pop()
            if isinstance(part, dict):
                if source is not None and _CONTROL.intersection(part):
                    self.held.add(source)
                for key in part:
                    self.link(key, source)
                stack.extend(part.values())
            elif isinstance(part, list):
                stack.extend(part)
            elif isinstance(part, str):
                self.link(part, source)
            elif ((type(part) is float and not math.isfinite(part))
                  or (type(part) is int and not -(2**63) <= part < 2**63)):
                raise ValueError('out-of-range history field')
        return doc

    def external(self, conn):
        for job, obs, raw in conn.execute('SELECT job_id, observation_id, payload FROM results'):
            self.link(job)
            self.link(obs)
            self.read(raw)
        for (obj,) in conn.execute('SELECT object_id FROM audit_log'):
            self.link(obj)
        for table, field_name in (
            ('audit_log', 'scope_json'), ('export_artifact', 'manifest_json'),
            ('schedule_run', 'counters_json'), ('schedules', 'counters_json'),
        ):
            for (raw,) in conn.execute(f'SELECT {field_name} FROM {table} WHERE {field_name} IS NOT NULL'):
                self.read(raw)
        for (raw,) in conn.execute('SELECT report_json FROM import_batch'):
            report = self.read(raw)
            for name in ('added', 'removed'):
                values = report.get(name, [])
                if not isinstance(values, list) or not all(isinstance(s, str) and s.strip() for s in values):
                    raise ValueError('ambiguous import references')


@dataclass
class _Check:
    created: float
    started: float
    finished: float
    profile: str
    revision: int
    digest: str
    kind: str
    rows: dict = field(default_factory=lambda: {name: [] for name in _TABLES})
    items: dict = field(default_factory=dict)
    observed: set = field(default_factory=set)
    judged: set = field(default_factory=set)
    checkpoints: set = field(default_factory=set)

    def event(self, seq, at, kind, code, data, cutoff):
        # Only the normal JobStore path. A repeated transition, gap, unknown
        # event or a partial pair of item events keeps the entire check.
        if (type(seq) is not int or seq != len(self.rows['job_event']) + 1
                or not history._is_finite_ts(at) or not self.created <= at < cutoff):
            return False
        end = 4 + 2 * len(self.items)
        if kind != 'item.verdict' and code != jobs.CODE_OK and not (seq == end and code == 'complete'):
            return False
        if seq == 1:
            return (kind == 'job.state' and at == self.created and type(data.get('queued')) is int
                    and data == {'kind': self.kind, 'queued': len(self.items), 'input_digest': self.digest,
                                 'from': None, 'to': 'created'})
        if seq == 2:
            return kind == 'job.state' and at <= self.started and data == {'from': 'created', 'to': 'queued'}
        if seq == 3:
            return kind == 'job.state' and at == self.started and data == {'from': 'queued', 'to': 'running'}
        if seq == end:
            return kind == 'job.state' and at == self.finished and data == {'from': 'running', 'to': 'succeeded'}
        if seq > end:
            return (seq == end + 1 and 'execution' in self.checkpoints and kind == 'job.checkpoint'
                    and at >= self.finished and data.get('name') == 'execution')
        endpoint = data.get('item_id')
        if (not self.started <= at <= self.finished or not isinstance(endpoint, str)
                or endpoint not in self.items or data.get('observation_id') != self.items[endpoint]):
            return False
        if (kind == 'item.observation' and set(data) == {'item_id', 'observation_id'}
                and endpoint not in self.observed):
            self.observed.add(endpoint)
            return True
        if (kind == 'item.verdict' and data.get('state') == 'done' and isinstance(data.get('verdict'), dict)
                and endpoint in self.observed and endpoint not in self.judged):
            self.judged.add(endpoint)
            return True
        return False

    def complete(self):
        size = len(self.items)
        return (size > 0 and size == len(self.rows['observations']) == len(self.judged)
                and 'heartbeat' in self.checkpoints
                and len(self.rows['job_event']) == 4 + 2 * size + ('execution' in self.checkpoints))


def _queues(conn, refs, safe, cutoff):
    checks = {}
    for rid, jid, created, start, finish, profile, revision, digest, kind in conn.execute(
        """SELECT _rowid_, id, created_at, started_at, finished_at, profile_id, profile_revision, input_digest, kind
           FROM job WHERE kind IN (SELECT value FROM json_each(?))
           AND state='succeeded' AND idempotency_key IS NULL AND collection_id=?
           AND id NOT IN (SELECT job_id FROM job_event ORDER BY _rowid_ DESC LIMIT 1)""",
        (json.dumps(PUBLIC_CHECK_KINDS), db.PUBLIC_COLLECTION_ID),
    ):
        if (all(map(history._is_finite_ts, (created, start, finish))) and created <= start <= finish < cutoff
                and isinstance(profile, str) and profile.strip() and type(revision) is int and revision > 0):
            check = _Check(created, start, finish, profile, revision, digest, kind)
            check.rows['job'].append(rid)
            checks[jid] = check

    for rid, jid, item, ep, access, revision, state, obs in conn.execute(
        'SELECT _rowid_, job_id, item_id, endpoint_id, access_id, access_revision, state, observation_id '
        'FROM job_item ORDER BY _rowid_'
    ):
        refs.link(obs, jid)
        check = checks.get(jid)
        if check is None:
            continue
        if (item != ep or ep not in safe or access != db.PUBLIC_ACCESS_ID or revision != 1
                or state != 'done' or refs.owner.get(obs) != jid):
            checks.pop(jid)
            continue
        check.items[ep] = obs
        check.rows['job_item'].append(rid)

    # Reconstruct the submitted queue in insertion order. A deleted item
    # cannot make a formerly mixed job look like a smaller complete one.
    for jid, raw in conn.execute('SELECT id, scope_json FROM job'):
        scope = refs.read(raw, jid)
        check = checks.get(jid)
        if check is None:
            continue
        if (not check.items or set(scope) != {'collection_id', 'profile_id', 'profile_revision',
                                             'profile_digest', 'filters', 'budgets'}
                or not isinstance(scope.get('profile_digest'), str)
                or scope.get('collection_id') != db.PUBLIC_COLLECTION_ID
                or scope.get('profile_id') != check.profile or type(scope.get('profile_revision')) is not int
                or scope['profile_revision'] != check.revision or not isinstance(scope.get('filters'), dict)
                or not isinstance(scope.get('budgets'), dict)):
            checks.pop(jid)
            continue
        queue = ((ep, ep, db.PUBLIC_ACCESS_ID, 1) for ep in check.items)
        if jobs._digest_rows(check.kind, jobs.Scope.from_json(raw), queue)[0] != check.digest:
            checks.pop(jid)
    return checks


def _events(conn, refs, checks, cutoff):
    for rid, jid, name, at, raw in conn.execute('SELECT _rowid_, job_id, name, at, state_json FROM checkpoint'):
        data = refs.read(raw, jid)
        check = checks.get(jid)
        if check is None:
            continue
        heartbeat = (name == 'heartbeat' and data.get('owner', jid) == jid
                     and history._is_finite_ts(data.get('at')) and check.started <= data['at'] <= check.finished)
        execution = (name == 'execution' and data.get('state') == 'complete'
                     and type(data.get('pending', 0)) is int and data.get('pending', 0) == 0
                     and type(data.get('checked')) is int and data['checked'] == len(check.items))
        if (not history._is_finite_ts(at) or not check.started <= at < cutoff
                or not (heartbeat and at <= check.finished or execution and at >= check.finished)):
            checks.pop(jid)
            continue
        check.checkpoints.add(name)
        check.rows['checkpoint'].append(rid)

    for rid, jid, seq, at, kind, code, raw in conn.execute(
        'SELECT _rowid_, job_id, seq, at, type, code, data_json FROM job_event ORDER BY job_id, seq'
    ):
        data = refs.read(raw, jid)
        check = checks.get(jid)
        if check is not None:
            if check.event(seq, at, kind, code, data, cutoff):
                check.rows['job_event'].append(rid)
            else:
                checks.pop(jid)


def _observations(conn, refs, checks, safe, now):
    # Both maxima are independent. If even one timestamp is ambiguous,
    # no earlier member of that exact measurement identity can be retired.
    latest = {}
    for ep, access, rev, profile, version, start, finish in conn.execute(
        """SELECT endpoint_id, access_id, access_revision, profile_id, profile_revision,
                  max(started_at), max(finished_at)
           FROM observations GROUP BY endpoint_id, access_id, access_revision, profile_id, profile_revision
           HAVING min(CASE WHEN typeof(started_at) IN ('integer','real') AND started_at>0
                            AND typeof(finished_at) IN ('integer','real')
                            AND started_at<=finished_at AND finished_at<=? THEN 1 ELSE 0 END)=1""", (now,)
    ):
        if ep in safe:
            latest[ep, access, rev, profile, version] = start, finish
    anonymous = set(tuple(row) for row in conn.execute(
        "SELECT id, endpoint_id, access_revision FROM accesses WHERE mode='none' AND secret_ref IS NULL"
    ))
    for rid, obs, jid, ep, access, rev, profile, version, start, finish, raw in conn.execute(
        'SELECT _rowid_, id, job_id, endpoint_id, access_id, access_revision, profile_id, '
        'profile_revision, started_at, finished_at, verdict FROM observations'
    ):
        unit = obs if jid is None else jid
        refs.read(raw, unit)
        newest = latest.get((ep, access, rev, profile, version))
        if (not newest or start == newest[0] or finish == newest[1]
                or not isinstance(access, str) or not access.strip()
                or (access, ep, rev) not in anonymous or type(rev) is not int or rev < 1
                or not isinstance(profile, str) or not profile.strip() or type(version) is not int or version < 1):
            refs.held.add(unit)
            continue
        check = checks.get(jid)
        if check is None or jid in refs.held:
            continue
        if (not check.started <= start <= finish <= check.finished or check.items.get(ep) != obs
                or profile != check.profile or version != check.revision
                or not history._validate_observation_verdict(
                    raw, canonical=safe[ep], endpoint_id=ep, profile_id=profile,
                    profile_revision=version, started_at=start, job_id=jid)):
            checks.pop(jid)
            continue
        check.rows['observations'].append(rid)


def select(conn, safe_endpoints, cutoff, now, *, protected=None, counts=None) -> dict[str, tuple[int, ...]]:
    """Select whole jobs from a validated v20 snapshot without writing even temporary tables.

    Add protected standalone observation IDs to the optional set. The caller
    still applies the ordinary age and verdict checks to standalone observations.
    """
    try:
        if (not history._is_finite_ts(now) or not history._is_finite_ts(cutoff)
                or cutoff > now - history.MIN_RETENTION_DAYS * history.DAY):
            raise ValueError('unsafe retention window')
        refs = _References(conn)
        refs.external(conn)
        checks = _queues(conn, refs, safe_endpoints, cutoff)
        _events(conn, refs, checks, cutoff)
        _observations(conn, refs, checks, safe_endpoints, now)
    except (sqlite3.Error, RecursionError, OverflowError, jobs.Validation, ValueError) as exc:
        raise ValueError('unverified job history') from exc
    if protected is not None:
        protected.update(key for key in refs.held if key in refs.owner and refs.owner[key] is None)
    selected = [check for jid, check in checks.items() if jid not in refs.held and check.complete()]
    if counts is not None:
        counts['eligible_rechecks'] = sum(check.kind == 'recheck' for check in selected)
    return {name: tuple(sorted(rid for check in selected for rid in check.rows[name])) for name in _TABLES}
