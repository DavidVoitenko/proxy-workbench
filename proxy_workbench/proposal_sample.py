"""Owner-only sampling of the most recent bounded source preview.

The browser receives counters and an opaque short-lived handle. Only addresses already
in the selected private collection can become job items; the preview cannot add members.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import secrets
import threading
import time

from . import db, jobrunner, jobs, proxytool, source_assessment, source_sample


class Unavailable(ValueError):
    """Fixed refusal, without the list location, raw responses or endpoint names."""


class Review(dict):
    """Mark owner-generated controls while keeping preview_source JSON-compatible."""


@dataclass
class _Draft:
    expires: float
    kind: str
    unique: int
    sample: tuple
    selection: tuple | None = None
    approval: str | None = None
    job_id: str | None = None


def _options(conn):
    collections = [dict(id=key, name=name) for key, name in conn.execute(
        "SELECT id, name FROM collections WHERE archived_at IS NULL AND kind='private' ORDER BY name,id")]
    profiles = []
    for key, revision in conn.execute(
            "SELECT id,revision FROM profiles WHERE archived_at IS NULL ORDER BY id,revision DESC"):
        if type(key) is not str or type(revision) is not int:
            continue
        name = key.removesuffix('@' + str(revision))
        if not name or '@' in name or name == 'unprofiled':
            continue
        profiles.append(dict(id=name, revision=revision))
    return collections, profiles


def _scope(conn, draft, collection, profile, revision):
    if (type(collection) is not str or type(profile) is not str or '@' in profile or profile == 'unprofiled'
            or type(revision) is not int or not 1 <= revision < 2**31):
        raise Unavailable
    if not conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                        (collection,)).fetchone():
        raise Unavailable
    scope, _ = source_assessment._scope(conn, collection, profile, revision)
    key = f'{profile}@{revision}'
    saved = conn.execute('SELECT config,archived_at,revision FROM profiles WHERE id IN (?,?) '
                         'ORDER BY id=? DESC LIMIT 1', (key, profile, key)).fetchone()
    if not saved or saved[1] is not None or saved[2] != revision:
        raise Unavailable
    config = json.loads(saved[0])
    if not config.get('targets'):
        raise Unavailable
    marks = ','.join('?' for _ in draft.sample)
    matches = conn.execute(f"""
        SELECT m.endpoint_id,e.canonical,m.added_at FROM membership m
        JOIN endpoints e ON e.id=m.endpoint_id
        WHERE m.collection_id=? AND m.endpoint_id IN ({marks}) ORDER BY m.endpoint_id
    """, (collection, *draft.sample))
    members = tuple((endpoint, added) for endpoint,address,added in matches
                    if db.endpoint_id(address) == endpoint and proxytool.normalize(address) == address)
    return (scope.collection_id, scope.profile_id, scope.profile_revision,
            jobrunner._sample_profile_digest(config), members)


def _results(conn, store, job, draft):
    """Only observations committed by this job are eligible for the public draft."""
    progress = store.progress(job.id)
    result = dict(state=job.state, done=progress.finished, total=progress.total)
    if not job.terminal and job.state != 'paused':
        return result
    collection, profile, revision, digest, members = draft.selection
    if (job.kind != 'check' or job.scope.filters.get('source_sample') is not True
            or job.collection_id != collection or job.profile_id != profile
            or job.profile_revision != revision or job.scope.profile_digest != digest):
        raise Unavailable
    scope, policy = source_assessment._scope(conn, collection, profile, revision)
    now = time.time()
    known = dict(members)
    verdicts = {}
    for item in conn.execute("""
        SELECT j.endpoint_id, m.added_at, o.verdict, e.canonical
        FROM job_item j JOIN observations o ON o.id=j.observation_id AND o.job_id=j.job_id
        AND o.endpoint_id=j.endpoint_id AND o.profile_id=? AND o.profile_revision=?
        JOIN membership m ON m.endpoint_id=j.endpoint_id AND m.collection_id=?
        JOIN endpoints e ON e.id=j.endpoint_id WHERE j.job_id=? AND length(o.verdict)<=1048576
    """, (profile, revision, collection, job.id)):
        endpoint, added, raw, address = item
        if endpoint not in known or known[endpoint] != added or db.endpoint_id(address) != endpoint:
            continue
        try:
            row = json.loads(raw)
            if (isinstance(row, dict) and row.get('job_id',job.id)==job.id and row.get('proxy')==address
                    and row.get('collection_id')==collection and row.get('profile_id')==profile
                    and row.get('profile_revision')==revision):
                verdicts[endpoint] = source_assessment._verdict(row, endpoint, scope, policy, now)
        except (ValueError,TypeError,RecursionError):
            continue
    counts = source_assessment._summarize(draft.sample, known, verdicts)
    result['sample'] = dict(schema_version=1, mode='saved_sample', source_format=draft.kind,
                            method='sha256-bottom-k-v1', requested=source_sample.MAX_SAMPLE,
                            unique=draft.unique, sampled=len(draft.sample), **counts,
                            unchecked=counts['no_result']+counts['inconclusive'])
    return result


class Proposals:
    def __init__(self):
        self._lock = threading.Lock()
        self._items = {}

    def _expire(self):
        now=time.monotonic()
        self._items={key:value for key,value in self._items.items() if now<value.expires}

    def offer(self, app, kind, addresses):
        if not addresses or not getattr(app, '_job_runner', None):
            return None
        conn = app.read_connection()
        if conn is None:
            return None
        with closing(conn):
            collections, profiles = _options(conn)
        if not collections or not profiles:
            return None
        unique = set(addresses)
        sample = source_sample._sample(unique, source_sample.MAX_SAMPLE, secrets.randbits(32))
        key = secrets.token_urlsafe(24)
        with self._lock:
            self._expire()
            if len(self._items) >= 16:
                self._items.pop(next(iter(self._items)))
            self._items[key] = _Draft(time.monotonic()+600,kind,len(unique),
                                      tuple(db.endpoint_id(a) for a in sample))
        return Review(ticket=key, collections=collections, profiles=profiles, sampled=len(sample))

    def action(self, app, payload):
        if type(payload) is not dict or type(payload.get('ticket')) is not str:
            raise Unavailable
        key = payload['ticket']
        with self._lock:
            self._expire()
            draft = self._items.get(key)
            if not draft:
                raise Unavailable
            operation = payload.get('action')
            if operation == 'review' and set(payload)=={'action','ticket','collection','profile','revision'}:
                if draft.job_id:
                    raise Unavailable
                # A failed change of scope must not leave the previous approval usable.
                draft.approval = draft.selection = None
                conn = app.read_connection()
                if conn is None:
                    raise Unavailable
                with closing(conn):
                    draft.selection = _scope(conn, draft, payload['collection'], payload['profile'], payload['revision'])
                draft.approval = secrets.token_hex(24)
                return dict(approval=draft.approval, count=len(draft.sample), eligible=len(draft.selection[-1]))
            if operation == 'start' and set(payload)=={'action','ticket','approval','confirm'}:
                if (payload['confirm'] is not True or not draft.approval or type(payload['approval']) is not str
                        or not secrets.compare_digest(payload['approval'],draft.approval)
                        or not draft.selection[-1] or not app._job_runner):
                    raise Unavailable
                if draft.job_id is None:
                    with proxytool.Workbench(app.data) as wb:
                        store=wb.jobs()
                        with store._write() as conn:
                            if _scope(conn,draft,*draft.selection[:3]) != draft.selection:
                                raise Unavailable
                            collection, profile, revision, digest, members = draft.selection
                            items=[jobs.QueueItem(endpoint,access_id=proxytool.PUBLIC_ACCESS_ID,access_revision=1)
                                   for endpoint,_ in members]
                            scope=jobs.Scope(collection,profile,revision,profile_digest=digest,
                                filters=dict(source_sample=True,reuse_fresh=False,max_per_host=1),
                                budgets=dict(max_items=len(items),workers=2,rate=2,max_requests=100,
                                             max_seconds=60,max_bytes=2*1024*1024))
                            idem='proposal:'+hashlib.sha256(key.encode('ascii')).hexdigest()
                            job=store.submit('check',scope,items,idempotency_key=idem)
                        draft.job_id=job.id
                        draft.expires=time.monotonic()+3600
                        jobrunner.notify_queued(wb.db_path,job)
            elif operation != 'progress' or set(payload) != {'action','ticket'}:
                raise Unavailable
            if draft.job_id is None:
                raise Unavailable
            conn=app.read_connection()
            if conn is None:
                raise Unavailable
            with closing(conn):
                store=jobs.JobStore(conn)
                return _results(conn,store,store.job(draft.job_id),draft)
