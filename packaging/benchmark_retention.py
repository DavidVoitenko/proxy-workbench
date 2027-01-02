"""Repeatable 52+ week retention & growth experiment for Proxy Workbench offline cleanup."""
from __future__ import annotations

import argparse
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import (
    archive as history_archive, job_selection as history_job_selection, partition as history_partition,
    snapshots as history_snapshots, orphan_compact, orphan_evidence, orphans,
)
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import secrets
from proxy_workbench.proxies.sources import abandoned, catalog as source_catalog
from tests.support.offline_guard import offline_network

DAY = orphans.DAY
WEEK = 7 * DAY
BASE = db.PUBLIC_COLLECTION_ID
ARCHIVE = orphan_evidence.ARCHIVE
SECRET_REF = 'sec_0123456789abcdef0123456789abcdef'
NOTE_MARKER = 'Protected-Note-Marker'

SYNTHETIC_PROFILE_CONFIG = {
    'targets': [
        {
            'name': 'Service A',
            'url': 'https://service.invalid/',
            'method': 'GET',
            'statuses': [200],
            'contains': 'Service',
            'headers': {},
        },
        {
            'name': 'Service B',
            'url': 'https://second.invalid/',
            'method': 'GET',
            'statuses': [200],
            'contains': None,
            'headers': {},
        },
    ],
    'request_profile': 'workbench',
    'attempts': 3,
    'timeout': 8,
    'min_success': 2 / 3,
    'reputation': {'local_enabled': True, 'dnsbl_enabled': False, 'dnsbl_zones': [], 'strict': False},
    'anonymity': None,
}
PROFILE_ID = hashlib.sha256(
    json.dumps(SYNTHETIC_PROFILE_CONFIG, sort_keys=True, ensure_ascii=False).encode('utf-8')
).hexdigest()[:20]

FAIL_SAMPLE = {'target': 0, 'attempt': 1, 'ok': False, 'error_code': 'TCP_REFUSED'}
PASS_SAMPLE = {'target': 0, 'attempt': 1, 'ok': True, 'status': 200, 'elapsed_ms': 42.0}
PASS_SAMPLES = [
    {'target': 0, 'attempt': 1, 'ok': True, 'status': 200, 'elapsed_ms': 42.0},
    {'target': 1, 'attempt': 1, 'ok': True, 'status': 200, 'elapsed_ms': 42.0},
]

BOTTLENECK_GROUPS = {
    'measurement': ('observations', 'results'),
    'job': ('job', 'job_item', 'job_event', 'checkpoint'),
    'source': ('source_generation', 'source_generation_entry', 'source_observation', 'source_state', 'source_identity', 'source_feed'),
    'catalog_and_archive_state': (
        'endpoints', 'membership', 'membership_source', 'accesses',
        'candidates', 'candidate_seen', 'candidate_meta', 'collections',
        'pools', 'pool_member', 'candidate_scope_exclusion',
    ),
    'other_history': ('audit_log', 'export_artifact', 'import_batch', 'schedule_run'),
}
ALL_MEASURED_TABLES = tuple(t for tables in BOTTLENECK_GROUPS.values() for t in tables)

PROTECTED_CLASSES = (
    'marked_annotation',
    'manual_own',
    'private_collection',
    'coresident_private',
    'archived_other_collection',
    'private_access',
    'pool_member',
    'scope_exclusion',
    'import_history',
    'recent_public',
)


def _proxy_addr(idx: int) -> str:
    """Deterministic synthetic documentation/benchmark address (11.0.x.y)."""
    octet3 = (idx // 250) + 1
    octet4 = (idx % 250) + 1
    return f'http://11.0.{octet3}.{octet4}:8123'


def _build_verdict(
    proxy: str,
    endpoint_id: str,
    stamp: int,
    *,
    passed: bool,
    job_id: str | None = None,
    pad_bytes: int = 0,
) -> dict:
    """Build a measurement JSON dict valid for both orphan_evidence and history_partition."""
    body = {
        'proxy': proxy,
        'endpoint_id': endpoint_id,
        'collection_id': BASE,
        'profile_id': PROFILE_ID,
        'profile_revision': 1,
        'network_id': 'default',
        'access_id': db.PUBLIC_ACCESS_ID,
        'access_revision': 1,
        'latency_ms': 42.0,
        'jitter_ms': 4.0,
        'score': 70.0 if passed else 0.0,
        'reliability': 1.0 if passed else 0.0,
        'min_target_reliability': 1.0 if passed else 0.0,
        'successes': 2 if passed else 0,
        'requests': 2 if passed else 1,
        'checked_at': stamp,
        'valid_until': stamp + 900.0,
        'check_passed': passed,
        'history': {'checks': 2, 'passes': 2 if passed else 0, 'last_ok': stamp if passed else None},
        'samples': list(PASS_SAMPLES) if passed else [dict(FAIL_SAMPLE)],
    }
    if job_id is not None:
        body['job_id'] = job_id
    if pad_bytes:
        body['pad'] = 'p' * pad_bytes
    return body


def _run_orphans_cli(data_dir: Path, now_ts: int, *args: str, expected: int = 0, leak_markers: tuple[str, ...] = ()) -> dict | None:
    """Invoke the real orphans CLI entrypoint with deterministic clock and zero-leak check."""
    out, err = io.StringIO(), io.StringIO()
    with patch.object(orphans.time, 'time', return_value=now_ts), redirect_stdout(out), redirect_stderr(err):
        try:
            code = orphans.main(['--data', str(data_dir), *args])
        except SystemExit as exc:
            code = exc.code
    combined = out.getvalue() + err.getvalue()
    if code != expected:
        raise RuntimeError(f'orphans CLI failed (expected {expected}, got {code}): {combined}')
    for marker in leak_markers:
        if marker and marker in combined:
            raise RuntimeError(f'orphans CLI leaked protected marker: {marker}')
    return json.loads(out.getvalue()) if code == 0 else None


def _read_db_metrics(db_path: Path) -> dict:
    """Read real SQLite page counters, row counts, and dbstat sizes without mutating the DB."""
    uri = db_path.as_uri() + '?mode=ro&immutable=1'
    with closing(sqlite3.connect(uri, uri=True, timeout=0)) as conn:
        conn.execute('PRAGMA query_only = ON')
        page_size = int(conn.execute('PRAGMA page_size').fetchone()[0])
        page_count = int(conn.execute('PRAGMA page_count').fetchone()[0])
        freelist_pages = int(conn.execute('PRAGMA freelist_count').fetchone()[0])
        integrity = conn.execute('PRAGMA integrity_check').fetchone()[0]
        fk_bad = conn.execute('PRAGMA foreign_key_check').fetchone() is not None
        rows = {
            t: int(conn.execute(f'SELECT count(*) FROM {t}').fetchone()[0])
            for t in ALL_MEASURED_TABLES
        }
        archived_members = int(
            conn.execute('SELECT count(*) FROM membership WHERE collection_id=?', (ARCHIVE,)).fetchone()[0]
        )
        public_members = int(
            conn.execute('SELECT count(*) FROM membership WHERE collection_id=?', (BASE,)).fetchone()[0]
        )
        dbstat_ok, by_table = orphan_compact._dbstat_by_table(conn)
        table_bytes = {t: (by_table.get(t, (0, 0))[0] if dbstat_ok else None) for t in ALL_MEASURED_TABLES}
        group_bytes = {}
        for grp, tbls in BOTTLENECK_GROUPS.items():
            group_bytes[grp] = sum(table_bytes[t] for t in tbls) if dbstat_ok else None
        occupied_pages = max(0, page_count - freelist_pages)
        return {
            'database_bytes': db_path.stat().st_size,
            'page_size': page_size,
            'page_count': page_count,
            'occupied_pages': occupied_pages,
            'freelist_pages': freelist_pages,
            'allocated_bytes': page_count * page_size,
            'live_bytes': occupied_pages * page_size,
            'dbstat_available': dbstat_ok,
            'integrity_ok': integrity == 'ok' and not fk_bad,
            'public_members': public_members,
            'archived_members': archived_members,
            'table_rows': rows,
            'table_bytes': table_bytes,
            'group_bytes': group_bytes,
        }


class _SyntheticWorkload:
    """Deterministic weekly feeder, scanner, and protected-class fixture."""

    def __init__(self, root: Path, *, seed_epoch: int, churn_per_week: int, active_pool: int,
                 unreferenced_obs_per_endpoint: int, payload_pad_bytes: int, include_unreferenced: bool,
                 split_cohorts: bool = False, separate_active: bool = False, repeat_checks: bool = False):
        self.root = root
        self.seed_epoch = seed_epoch
        self.churn_per_week = churn_per_week
        self.active_pool = active_pool
        self.unreferenced_obs_per_endpoint = unreferenced_obs_per_endpoint
        self.payload_pad_bytes = payload_pad_bytes
        self.include_unreferenced = include_unreferenced
        self.split_cohorts = split_cohorts
        self.separate_active = separate_active
        self.repeat_checks = repeat_checks
        self.measured = set()
        self.recheck_jobs = set()
        self.mixed_jobs = set()
        self.active_jobs = set()
        self.protected_observations = set()
        self.total_seeded_jobs = 0

        self.catalog = source_catalog.load_bundled()
        self.plan = proxytool.source_plan_of(self.catalog['sources'][0])
        self.selection = source_catalog.migrate_settings(
            {'use_sources': True, 'sources': [self.plan.legacy_specs[0]]}, self.catalog
        )
        self.next_addr_idx = 1
        self.obs_seq = 0
        self.run_seq = 0
        self.scan_tick = 0
        self.total_seeded_observations = 0

        self.active_proxies: list[str] = []
        self.protected: dict[str, dict] = {}
        self.retiring_cohorts: list[dict] = []  # {week_in, proxies, archived}
        self.ref_protected_obs: dict[str, str] = {}  # reason -> obs_id
        self.marked_entries: dict[str, dict] = {}

    def alloc_proxy(self) -> str:
        proxy = _proxy_addr(self.next_addr_idx)
        self.next_addr_idx += 1
        return proxy

    def week_ts(self, week: int) -> int:
        return self.seed_epoch + week * WEEK

    def init_dir(self, data_dir: Path) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / 'gui-settings.json').write_text(json.dumps(self.selection), encoding='utf-8')
        t0 = self.week_ts(0)
        db_path = data_dir / db.DB_FILENAME
        db.migrate(db_path, now=t0)
        with closing(db.connect(db_path)) as conn:
            conn.execute(
                'INSERT OR IGNORE INTO profiles(id, config, digest, created_at) VALUES (?,?,?,?)',
                (PROFILE_ID, json.dumps(SYNTHETIC_PROFILE_CONFIG), PROFILE_ID, t0),
            )
            self._seed_active_and_protected(conn, t0)
            conn.commit()
        (data_dir / orphans.ANNOTATIONS).write_text(
            json.dumps({'entries': self.marked_entries}), encoding='utf-8'
        )

    def _ensure_anon_access(self, conn: sqlite3.Connection, ep_id: str, stamp: int) -> str:
        """Return the endpoint's real credential-free access_id (creating one if absent)."""
        if self.split_cohorts:
            # Use identical synthetic identities in both arms of the comparison.
            store = secrets.AccessStore(
                conn, None, now=lambda: stamp, commit=False,
                id_factory=lambda: 'acc_' + hashlib.sha256(ep_id.encode()).hexdigest()[:24],
            )
            return proxytool.anonymous_access(conn, ep_id, 'http', store=store).id
        with patch.object(proxytool.time, 'time', return_value=stamp):
            return proxytool.anonymous_access(conn, ep_id, 'http').id

    def _ensure_public_endpoint(self, conn: sqlite3.Connection, proxy: str, stamp: int, *, origin: str = 'public') -> str:
        ep_id = db.upsert_endpoint(conn, proxy)
        db.add_member(conn, BASE, ep_id, origin=origin, now=stamp)
        if origin == 'public':
            conn.execute(
                "INSERT OR IGNORE INTO membership_source(collection_id, endpoint_id, source_id, origin, added_at, last_seen_at) "
                "VALUES (?, ?, ?, 'public', ?, ?)",
                (BASE, ep_id, self.plan.source_id, stamp, stamp),
            )
            conn.execute('INSERT OR IGNORE INTO candidates(proxy, endpoint_id) VALUES (?, ?)', (proxy, ep_id))
            conn.execute(
                'INSERT OR IGNORE INTO candidate_seen(proxy, source, endpoint_id) VALUES (?, ?, ?)',
                (proxy, self.plan.source_id, ep_id),
            )
        self._ensure_anon_access(conn, ep_id, stamp)
        return ep_id

    def _seed_active_and_protected(self, conn: sqlite3.Connection, t0: int) -> None:
        for _ in range(self.active_pool):
            p = self.alloc_proxy()
            self._ensure_public_endpoint(conn, p, t0)
            self.active_proxies.append(p)

        priv_col = db.create_collection(conn, 'User Private Bench', kind='private', now=t0)
        other_arch_col = db.create_collection(conn, 'Prior Archive Bench', kind='private', now=t0)
        db.archive_collection(conn, other_arch_col, now=t0)

        for cls_name in PROTECTED_CLASSES:
            p = self.alloc_proxy()
            if cls_name == 'private_collection':
                ep_id = db.upsert_endpoint(conn, p)
                db.add_member(conn, priv_col, ep_id, origin='manual', now=t0)
                self._ensure_anon_access(conn, ep_id, t0)
            elif cls_name == 'manual_own':
                ep_id = self._ensure_public_endpoint(conn, p, t0, origin='manual')
            else:
                ep_id = self._ensure_public_endpoint(conn, p, t0, origin='public')

            if cls_name == 'marked_annotation':
                self.marked_entries[p] = {'note': NOTE_MARKER}
            elif cls_name == 'coresident_private':
                db.add_member(conn, priv_col, ep_id, origin='manual', now=t0)
            elif cls_name == 'archived_other_collection':
                db.add_member(conn, other_arch_col, ep_id, origin='manual', now=t0)
            elif cls_name == 'private_access':
                conn.execute(
                    "INSERT INTO accesses(id, endpoint_id, mode, secret_ref, access_revision, created_at) "
                    "VALUES ('vault-priv', ?, 'basic', ?, 2, ?)",
                    (ep_id, SECRET_REF, t0),
                )
            elif cls_name == 'pool_member':
                conn.execute(
                    "INSERT OR IGNORE INTO pools(id, collection_id, state) VALUES ('pool-1', ?, 'idle')", (BASE,)
                )
                conn.execute('INSERT INTO pool_member(pool_id, endpoint_id) VALUES (?, ?)', ('pool-1', ep_id))
            elif cls_name == 'scope_exclusion':
                db.add_scope_exclusion(conn, p, now=t0 if self.split_cohorts else None)
            elif cls_name == 'import_history':
                conn.execute(
                    'INSERT INTO import_batch(id, collection_id, created_at, state, report_json, revision) '
                    'VALUES (?, ?, ?, ?, ?, ?)',
                    ('imp-1', BASE, t0, 'applied', json.dumps({'added': [p], 'removed': []}), 1),
                )

            self.protected[cls_name] = {'proxy': p, 'endpoint_id': ep_id}
            # Give every protected endpoint aged unreferenced history too when enabled,
            # proving partition never touches protected endpoints.
            if self.include_unreferenced:
                for i in range(2):
                    self.protected_observations.add(self._insert_unreferenced_obs(conn, p, ep_id, t0 + 10 + i * 60))

        self._write_feed_snapshot(conn, t0, [*self.active_proxies, self.protected['recent_public']['proxy']])

    def _insert_unreferenced_obs(self, conn: sqlite3.Connection, proxy: str, ep_id: str, stamp: int) -> str:
        self.obs_seq += 1
        obs_id = f'unref-obs-{self.obs_seq:07d}'
        access_id = self._ensure_anon_access(conn, ep_id, stamp)
        verdict = _build_verdict(
            proxy, ep_id, stamp, passed=False, job_id=None, pad_bytes=self.payload_pad_bytes
        )
        conn.execute(
            'INSERT INTO observations('
            'id, job_id, endpoint_id, access_id, access_revision, '
            'profile_id, profile_revision, started_at, finished_at, verdict'
            ') VALUES (?,?,?,?,?,?,?,?,?,?)',
            (
                obs_id,
                None,
                ep_id,
                access_id,
                1,
                PROFILE_ID,
                1,
                stamp,
                stamp,
                json.dumps(verdict, ensure_ascii=False),
            ),
        )
        self.total_seeded_observations += 1
        return obs_id

    def _write_feed_snapshot(self, conn: sqlite3.Connection, stamp: int, values: list[str]) -> None:
        self.run_seq += 1
        previous = proxytool._source_state_row(conn, self.plan.source_id) or {}
        # This year measures the database. The small memory of the lists beside it has tests of its own.
        with patch.object(abandoned, 'record_change', new=lambda *args, **kwargs: None):
            proxytool._write_source_provenance(
                conn,
                f'feed-run-{self.run_seq:05d}',
                self.plan,
                self.plan.url,
                started_at=stamp - 2,
                clock=lambda: stamp,
                http_state='http_2xx_nonempty',
                parse_state='complete',
                outcome='delivered',
                status=200,
                attempts=1,
                pages=1,
                nbytes=max(64, len(values) * 24),
                received=len(values),
                recognized=len(values),
                accepted=len(values),
                rejected=0,
                duplicate=0,
                blocked=0,
                new_endpoints=0,
                partial=False,
                error=None,
                body_sha256=None,
                delivered=True,
                values=values,
                previous=previous,
                final_url=self.plan.url,
                not_modified=False,
            )

    def _run_tracked_scan(self, conn: sqlite3.Connection, stamp: int, targets: list[tuple[str, bool]]) -> None:
        """Execute a tracked JobStore scan producing job, job_item, job_event, observations, and results."""
        if not targets:
            return
        clock_now = stamp
        store = jobs.JobStore(conn, clock=lambda: clock_now)
        scope = jobs.Scope(BASE, PROFILE_ID, 1)
        items = [
            jobs.QueueItem(db.endpoint_id(proxy), db.endpoint_id(proxy), db.PUBLIC_ACCESS_ID, 1)
            for proxy, _ in targets
        ]
        kind = 'check'
        if self.repeat_checks and all(proxy in self.measured for proxy, _ in targets):
            kind = 'recheck'
        job = store.submit(kind, scope, items)
        if self.repeat_checks:
            self.measured.update(proxy for proxy, _ in targets)
            if kind == 'recheck':
                self.recheck_jobs.add(job.id)
        store.start(job.id)
        protected = False
        if self.separate_active:
            if targets[0][0] == self.active_proxies[0]:
                self.mixed_jobs.add(job.id)
                protected = True
            elif targets[0][0] in self.active_proxies:
                self.active_jobs.add(job.id)
            elif targets[0][0] in {v['proxy'] for v in self.protected.values()}:
                protected = True
        for offset, (proxy, passed) in enumerate(targets, start=1):
            self.scan_tick += 1
            clock_now = stamp + offset
            obs_ts = clock_now
            ep_id = db.endpoint_id(proxy)
            row = _build_verdict(
                proxy,
                ep_id,
                obs_ts,
                passed=passed,
                job_id=job.id,
                pad_bytes=self.payload_pad_bytes,
            )
            verdict_json = json.dumps(row, ensure_ascii=False)
            with patch.object(proxytool.time, 'time', return_value=obs_ts):
                obs_id = proxytool.record_observation(
                    conn,
                    row,
                    job_id=job.id,
                    endpoint_id=ep_id,
                    access=proxytool.PUBLIC_ACCESS,
                    profile=PROFILE_ID,
                    profile_revision=1,
                    _result_json=verdict_json,
                )
            self.total_seeded_observations += 1
            if protected:
                self.protected_observations.add(obs_id)
            conn.execute(
                proxytool.UPSERT_RESULT,
                (
                    PROFILE_ID,
                    proxy,
                    verdict_json,
                    ep_id,
                    db.PUBLIC_ACCESS_ID,
                    1,
                    PROFILE_ID,
                    1,
                    obs_ts,
                    obs_ts + 900.0,
                    None if passed else 'TCP_REFUSED',
                    None if passed else 'connect',
                    job.id,
                    obs_id,
                ),
            )
            if not proxytool.finish_job_item(store, job.id, ep_id, row, obs_id):
                raise RuntimeError('finish_job_item failed')
        clock_now = stamp + len(targets) + 2
        if self.repeat_checks:
            store.record_execution(job.id, dict(state='complete', checked=len(items), pending=0,
                                                 stop_reason='complete'))
        else:
            store.finish(job.id)
        self.total_seeded_jobs += 1

    def advance_week(
        self,
        data_dir: Path,
        week: int,
        *,
        missed_scan: bool,
        attach_ref_protections: bool = False,
    ) -> int:
        """Advance synthetic workload by one week and return the end-of-week observation timestamp."""
        base_ts = self.week_ts(week)
        db_path = data_dir / db.DB_FILENAME
        cohort_proxies: list[str] = []
        scan_targets: list[tuple[str, bool]] = []
        scan_ts = base_ts + 200

        with closing(db.connect(db_path)) as conn:
            conn.execute('BEGIN IMMEDIATE')
            try:
                # 1. Admit a fresh weekly cohort of public proxies that will retire next week.
                for i in range(self.churn_per_week):
                    p = self.alloc_proxy()
                    ep_id = self._ensure_public_endpoint(conn, p, base_ts)
                    cohort_proxies.append(p)
                    if self.include_unreferenced:
                        created_ids = [
                            self._insert_unreferenced_obs(conn, p, ep_id, base_ts + 10 + j * 60)
                            for j in range(self.unreferenced_obs_per_endpoint)
                        ]
                        if attach_ref_protections and i == 0 and len(created_ids) >= 3:
                            # Attach checkpoint, audit_log, and export_artifact refs to aged observations
                            # on one retiring endpoint to verify reference protection during partitioning.
                            conn.execute(
                                'INSERT INTO checkpoint(job_id, name, at, state_json) VALUES (?, ?, ?, ?)',
                                ('ref-chk-job', 'chk-1', base_ts + 20, json.dumps({'observation_id': created_ids[0]})),
                            )
                            conn.execute(
                                "INSERT INTO audit_log(at, operation, object_kind, object_id) VALUES (?, 'read', 'observation', ?)",
                                (base_ts + 30, created_ids[1]),
                            )
                            conn.execute(
                                "INSERT INTO export_artifact(id, kind, collection_id, manifest_json) VALUES (?, 'csv', ?, ?)",
                                ('ref-export-1', BASE, json.dumps({'observation_id': created_ids[2]})),
                            )
                            self.ref_protected_obs = {
                                'referenced_by_checkpoint': created_ids[0],
                                'referenced_by_audit_log': created_ids[1],
                                'referenced_by_export_artifact': created_ids[2],
                            }
                self.retiring_cohorts.append({'week_in': week, 'proxies': cohort_proxies, 'archived': False})

                # 2. Refresh public source feeds: active pool + current week's cohort + recent_public.
                #    Previous cohorts and other protected entries dropped from feed on week 1 / w_in+1.
                # The active comparison keeps checking successful public addresses
                # after they leave the feed. A still-listed address is a control.
                listed = [] if self.separate_active else self.active_proxies
                feed_values = [*listed, *cohort_proxies, self.protected['recent_public']['proxy']]
                self._write_feed_snapshot(conn, base_ts + 100, feed_values)
                conn.execute(
                    'UPDATE membership_source SET last_seen_at = ? WHERE collection_id = ? AND endpoint_id = ?',
                    (base_ts + 100, BASE, self.protected['recent_public']['endpoint_id']),
                )

                # 3. Tracked scans (skipped entirely during missed-scan outage window).
                if not missed_scan:
                    for p in self.active_proxies:
                        scan_targets.append((p, True))
                    scan_targets.append((self.protected['recent_public']['proxy'], True))
                    # Protected public entries also keep getting checked as failures once dropped from feed.
                    if week >= 3:
                        for cls_name in (
                            'marked_annotation',
                            'manual_own',
                            'coresident_private',
                            'archived_other_collection',
                            'private_access',
                            'pool_member',
                            'scope_exclusion',
                            'import_history',
                        ):
                            scan_targets.append((self.protected[cls_name]['proxy'], False))
                    groups = [scan_targets]
                    if self.separate_active:
                        # Pair one passing address with a protected feed member.
                        # Separate the other protected records and retiring cohorts.
                        n = len(self.active_proxies)
                        groups = [[scan_targets[0], scan_targets[n]], scan_targets[1:n]]
                        if scan_targets[n+1:]:
                            groups.append(scan_targets[n+1:])
                    for cohort in self.retiring_cohorts:
                        if not cohort['archived'] and week - cohort['week_in'] >= 3:
                            targets = [(p, False) for p in cohort['proxies']]
                            if self.split_cohorts:
                                groups.append(targets)
                            else:
                                scan_targets.extend(targets)
                    if self.split_cohorts:
                        # Keep JobStore and record_observation on their normal write paths.
                        # Only their random IDs differ from ordinary scans.
                        def new_id():
                            return 'job-' + hashlib.sha256(str(self.total_seeded_jobs).encode()).hexdigest()[:16]

                        def observation_uuid():
                            return uuid.uuid5(uuid.NAMESPACE_OID, str(self.scan_tick))

                        with patch.object(jobs, 'new_job_id', new_id), patch.object(uuid, 'uuid4', observation_uuid):
                            for group in groups:
                                self._run_tracked_scan(conn, scan_ts, group)
                                scan_ts += len(group) + 3
                    else:
                        self._run_tracked_scan(conn, scan_ts, scan_targets)
                        scan_ts += len(scan_targets)

                conn.execute('COMMIT')
            except BaseException:
                if conn.in_transaction:
                    conn.execute('ROLLBACK')
                raise
        return scan_ts + 5


def _rank_bottlenecks(q2_metrics: dict, final_metrics: dict) -> list[dict]:
    """Quantify Q2 -> final growth across table groups from real row counts and dbstat bytes."""
    total_live_delta = final_metrics['live_bytes'] - q2_metrics['live_bytes']
    total_dbstat_delta = 0
    if q2_metrics['dbstat_available'] and final_metrics['dbstat_available']:
        total_dbstat_delta = sum(
            final_metrics['group_bytes'][g] - q2_metrics['group_bytes'][g]
            for g in BOTTLENECK_GROUPS
        )
    denom = total_dbstat_delta if total_dbstat_delta > 0 else total_live_delta

    ranked = []
    for grp, tbls in BOTTLENECK_GROUPS.items():
        rows_q2 = sum(q2_metrics['table_rows'][t] for t in tbls)
        rows_end = sum(final_metrics['table_rows'][t] for t in tbls)
        rows_delta = rows_end - rows_q2
        bytes_q2 = q2_metrics['group_bytes'][grp]
        bytes_end = final_metrics['group_bytes'][grp]
        bytes_delta = (bytes_end - bytes_q2) if (bytes_q2 is not None and bytes_end is not None) else None
        share = round((bytes_delta / denom) * 100.0, 2) if (bytes_delta is not None and denom > 0) else None
        ranked.append({
            'group': grp,
            'tables': list(tbls),
            'rows_q2': rows_q2,
            'rows_end': rows_end,
            'rows_delta': rows_delta,
            'bytes_q2': bytes_q2,
            'bytes_end': bytes_end,
            'bytes_delta': bytes_delta,
            'share_of_dbstat_growth_pct': share,
        })
    ranked.sort(key=lambda item: (item['bytes_delta'] or 0, item['rows_delta']), reverse=True)
    return ranked


def _account_rows(main: Path, partitions: list[Path]) -> dict:
    """Compare logical rows across runs, without joining snapshots on reusable SQLite rowids."""
    digests = {table: [] for table in ALL_MEASURED_TABLES}
    files = [main, *(part / history_partition.COLD_DB_FILENAME for part in partitions)]
    for path in files:
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
            tables = db.tables(conn)
            for table, rows in digests.items():
                source = table if path == main else 'cold_' + table
                if source not in tables:
                    continue
                for row in conn.execute(f'SELECT * FROM {source}'):
                    digest = hashlib.sha256()
                    # Cold tables prepend source_rowid to the original columns.
                    history_partition._hash_row(digest, row if path == main else row[1:])
                    rows.append(digest.digest())
    return {
        table: {'rows': len(rows), 'sha256': hashlib.sha256(b''.join(sorted(rows))).hexdigest()}
        for table, rows in digests.items()
    }


def _gzip_partition(source, plain, now, flags, markers, *, destination=None):
    """Build both formats from the same frozen files, with separate confirmations."""
    packed = destination or plain.with_name(plain.name + '-gzip')
    options = (*flags, '--compress-cold')
    preview = _run_orphans_cli(source, now, '--dry-run', *options, leak_markers=markers)
    result = _run_orphans_cli(source, now, '--offline-copy', *options, '--partition-into', str(packed),
                              '--confirm', preview['partition_preview'], leak_markers=markers)
    metadata = json.loads((packed / history_partition.MANIFEST_FILENAME).read_text())['cold']
    cold = plain / history_partition.COLD_DB_FILENAME
    if (not result['verified'] or result['deleted'] or metadata['compression'] != 'gzip'
            or db.sha256_file(cold) != metadata['uncompressed_sha256']
            or cold.stat().st_size != metadata['uncompressed_bytes']
            or db.sha256_file(plain / db.DB_FILENAME) != db.sha256_file(packed / db.DB_FILENAME)):
        raise RuntimeError('Compression changed the working or cold database')
    return packed


def _check_gzip_restore(part, expected, now, markers, *, damage=False):
    """Never modify either archive. Corrupt only a fresh disposable copy."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / 'restored.sqlite3'
        if damage:
            part = shutil.copytree(part, Path(tmp) / 'damaged')
            with (part / history_partition.COMPRESSED_COLD).open('r+b') as handle:
                handle.seek(-1, 2)
                byte = handle.read(1)[0]
                handle.seek(-1, 2)
                handle.write(bytes([byte ^ 1]))
        result = _run_orphans_cli(part, now, '--offline-copy', '--restore-partition-into', str(target),
                                   expected=2 if damage else 0, leak_markers=markers)
        if damage:
            if target.exists():
                raise RuntimeError('Damaged cold archive published a restored database')
            return
        with closing(sqlite3.connect(target.as_uri() + '?mode=ro&immutable=1', uri=True)) as restored:
            if (not result['verified'] or result['source_snapshot_sha256'] != expected
                    or history_partition._full_snapshot_digest(restored) != expected):
                raise RuntimeError('Compressed archive failed full snapshot recovery')


def _gzip_comparison(archives, weekly, markers):
    """Reopen earlier partitions at year end, after subsequent jobs reused rowids."""
    end = weekly[-1]['now']
    raw_cold = packed_cold = raw_manifests = packed_manifests = 0
    checkpoints = []
    for week, plain, packed, expected in archives:
        _check_gzip_restore(packed, expected, end, markers, damage=True)
        _check_gzip_restore(packed, expected, end, markers)
        row = weekly[week]
        raw_cold += (plain / history_partition.COLD_DB_FILENAME).stat().st_size
        packed_cold += (packed / history_partition.COMPRESSED_COLD).stat().st_size
        raw_manifests += (plain / history_partition.MANIFEST_FILENAME).stat().st_size
        packed_manifests += (packed / history_partition.MANIFEST_FILENAME).stat().st_size
        if raw_cold != row['cumulative_cold_bytes'] or raw_manifests != row['cumulative_manifest_bytes']:
            raise RuntimeError('Cold storage changed during the year')
        snapshots = row['cumulative_partition_dirs_bytes'] - raw_cold - raw_manifests
        saved = raw_cold + raw_manifests - packed_cold - packed_manifests
        checkpoints.append(dict(
            week=week, working_bytes=row['database_bytes'], original_bytes=row['cumulative_original_bytes'],
            compact_snapshot_bytes=snapshots, plain_cold_bytes=raw_cold, gzip_cold_bytes=packed_cold,
            plain_manifest_bytes=raw_manifests, gzip_manifest_bytes=packed_manifests,
            plain_total_bytes=row['total_with_originals_bytes'],
            gzip_total_bytes=row['total_with_originals_bytes'] - saved, saved_bytes=saved,
        ))
    return dict(checkpoints=checkpoints, initial_restores=len(archives), year_end_restores=len(archives),
                damaged_archives_rejected=len(archives))


def _retention_probe(source, week, now, keep, protected, *, protect_history=False):
    """Apply the product policy only to an independent throwaway synthetic copy."""
    digest = db.sha256_file(source)
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / db.DB_FILENAME
        shutil.copyfile(source, clone)
        if protect_history:
            # Include annotations and selection metadata in the synthetic copy.
            for name in orphans.SIDECARS:
                sidecar = source.parent / name
                if sidecar.exists():
                    shutil.copyfile(sidecar, clone.parent / name)
        with closing(db.connect(clone)) as conn:
            policy = db.RetentionPolicy(expired_only=False, keep_newest=keep, protect_history=protect_history)
            before = {row[0] for row in conn.execute('SELECT id FROM observations')}
            preview = db.retention_preview(conn, policy, now=now)
            deleted = {}
            if preview.runnable():
                result = db.apply_retention(conn, policy, now=now, vacuum=True)
                deleted = dict(result.deleted)
                for table in policy.include:
                    if deleted.get(table, 0) != preview.rows_for(table):
                        raise RuntimeError('Retention preview and applied counts disagree')
            remaining = {row[0] for row in conn.execute('SELECT id FROM observations')}
            results = conn.execute('SELECT count(*) FROM results').fetchone()[0]
            attached = {row[0] for row in conn.execute(
                'SELECT observation_id FROM job_item WHERE observation_id IS NOT NULL')}
            if protect_history and (before - remaining) & protected:
                raise RuntimeError('Protected cleanup lost a control observation')
            if (not attached <= remaining or not remaining <= before
                    or len(before - remaining) != deleted.get('observations', 0)
                    or conn.execute('PRAGMA foreign_key_check').fetchone()
                    or conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok'):
                raise RuntimeError('Retention lost a job link or failed database verification')
        size = clone.stat().st_size
    if db.sha256_file(source) != digest:
        raise RuntimeError('Retention altered the control database')
    return dict(week=week, applied=preview.runnable(), blocked_rows=preview.blocked_rows(),
                working_bytes=size, deleted=deleted, observations=len(remaining), results=results,
                job_linked_observations=len(attached), protected_observations_lost=len((before - remaining) & protected),
                within_row_limit=max(results, len(remaining)) <= keep)


def _retention_bounds(probes, weekly, checkpoints, keep, budget):
    """Each point is a separate trial. Charge all rollback copies, including the unpruned working file."""
    savings = {point['week']: point['saved_bytes'] for point in checkpoints}
    saved = 0
    for point in probes:
        week = point['week']
        saved = savings.get(week, saved)
        row = weekly[week]
        history = row['cumulative_cold_bytes'] + row['cumulative_manifest_bytes'] - saved
        snapshots = row['cumulative_partition_dirs_bytes'] - history - saved
        settings = row['total_with_originals_bytes'] - row['database_bytes'] - row['cumulative_original_bytes'] \
            - row['cumulative_partition_dirs_bytes']
        copies = row['cumulative_original_bytes'] + snapshots + row['database_bytes']
        total = point['working_bytes'] + settings + copies + history
        point.update(settings_bytes=settings, retained_copies_bytes=copies, gzip_history_bytes=history,
                     total_bytes=total, within_byte_limit=total <= budget)
    return dict(keep_newest=keep, byte_limit=budget, peak_bytes=max(p['total_bytes'] for p in probes),
                first_over_bytes=next((p['week'] for p in probes if not p['within_byte_limit']), None),
                first_over_rows=next((p['week'] for p in probes if not p['within_row_limit']), None),
                within_limits=all(p['applied'] and p['within_byte_limit'] and p['within_row_limit'] for p in probes),
                lossless=all(not any(p['deleted'].values()) for p in probes), weekly=probes)


def _rotate_synthetic_originals(root, points, keep, week):
    """Only invoked with this run's generated folders inside TemporaryDirectory."""
    redundant = history_snapshots.review(points, keep_latest=keep, scratch_parent=root)
    removed = 0
    for original in redundant:
        if (original.name != db.DB_FILENAME or original.parent.parent != root
                or original.parent.is_symlink() or not original.parent.name.startswith('work-w')
                or original.is_symlink() or original.stat().st_nlink != 1):
            raise RuntimeError('Unexpected path in disposable retention benchmark')
        removed += original.stat().st_size
        original.unlink()
    for i, point in enumerate(points):
        if point.original_dir / db.DB_FILENAME in redundant:
            points[i] = replace(point, retired=True)
    return dict(week=week, verified_points=len(points), retired_now=len(redundant),
                retired_bytes=removed, kept_originals=sum(not p.retired for p in points),
                original_files_bytes=sum(f.stat().st_size for p in points for f in p.original_dir.iterdir()),
                partition_bytes=sum(f.stat().st_size for p in points for f in p.partition_dir.iterdir()))


def _retained_files(folder):
    """Count regular files once. Allocated blocks are not a free-space estimate."""
    sizes = [item.stat() for item in folder.rglob('*') if item.is_file()]
    return dict(files=len(sizes), bytes=sum(info.st_size for info in sizes),
                allocated_bytes=sum(info.st_blocks * 512 for info in sizes))


def _archive_step(source, digest, *options):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = history_archive.main(['--partition', str(source), '--source-sha256', digest, *options])
    if code or err.getvalue():
        raise RuntimeError('Synthetic history-archive stage refused')
    return json.loads(out.getvalue())


def _migrate_synthetic_year(root, work_dir, archives, points, keep):
    """Measure all three states of one closed synthetic year, without a second workload."""
    if not archives or len(archives) != len(points):
        raise RuntimeError('No complete migration comparison')
    destination = root.parent / 'archive'
    destination.mkdir(mode=0o700)

    def state():
        working = _retained_files(root)
        stored = _retained_files(destination)
        return dict(active_profile=_retained_files(work_dir), working_folder=working, archive=stored,
                    combined={key: working[key] + stored[key] for key in working})

    def retained_hashes():
        return {file.relative_to(root): db.sha256_file(file) for folder in root.glob('work-w*')
                for file in folder.rglob('*') if file.is_file()}

    baseline = state()
    untouched = retained_hashes()
    transfers, relocated = [], []
    for (week, plain, local, digest), point in zip(archives, points, strict=True):
        if (local != root / f'gzip-w{week:02d}' or point.partition_dir != local
                or point.source_digest != digest or local.is_symlink()):
            raise RuntimeError('Unexpected recovery folder in synthetic year')
        target = destination / local.name
        copy = ('--archive-into', str(target))
        plan = _archive_step(local, digest, *copy)
        saved = _archive_step(local, digest, *copy, '--confirm', plan['archive_preview'])
        if not saved['verified'] or saved['deleted'] or saved['copied_bytes'] != plan['archive_bytes']:
            raise RuntimeError('Archive copy did not match its preview')
        transfers.append(dict(week=week, bytes=saved['copied_bytes'], same_filesystem=saved['same_filesystem'],
                              copy_required_free_bytes=plan['required_free_bytes']))
        relocated.append((week, plain, target, digest))

    copied = state()
    if copied['working_folder'] != baseline['working_folder']:
        raise RuntimeError('Archive copy changed the working folder')
    for index, (_, _, local, digest) in enumerate(archives):
        target = relocated[index][2]
        move = ('--migrate-to', str(target))
        preview = _archive_step(local, digest, *move)
        result = _archive_step(local, digest, *move, '--confirm', preview['migration_preview'])
        if (not preview['verified'] or not result['verified'] or result['deleted'] != 3
                or result['removed_bytes'] != transfers[index]['bytes'] or local.exists()):
            raise RuntimeError('Unexpected migration outcome')
        check = _archive_step(target, digest, '--verify')
        if not check['verified']:
            raise RuntimeError('Published archive could not restore its original snapshot')
        transfers[index].update(
            removed_bytes=result['removed_bytes'], allocated_bytes=result['allocated_bytes'],
            migration_required_free_bytes=preview['required_free_bytes'],
            restored_jobs=check['restored_jobs'], restored_observations=check['restored_observations'],
        )
        points[index] = replace(points[index], partition_dir=target)

    if history_snapshots.review(points, keep_latest=keep, scratch_parent=root.parent):
        raise RuntimeError('Migrated recovery sets changed the rotation decision')
    after = state()
    removed = sum(item['removed_bytes'] for item in transfers)
    if (retained_hashes() != untouched or copied['archive'] != after['archive']
            or baseline['working_folder']['bytes'] - after['working_folder']['bytes'] != removed
            or removed != after['archive']['bytes']
            or baseline['combined']['bytes'] != after['combined']['bytes']
            or after['active_profile'] != baseline['active_profile']):
        raise RuntimeError('Migration lost retained files or changed the active profile')
    # Copy all points before retiring any. Include the CLI's per-step
    # restoration allowance on top of bytes already copied at that step.
    required = copied_bytes = 0
    for row in transfers:
        required = max(required, copied_bytes + row['copy_required_free_bytes'])
        copied_bytes += row['bytes']
    required = max(required, copied_bytes + max(row['migration_required_free_bytes'] for row in transfers))
    return relocated, dict(
        local_only=baseline, both_copies=copied, migrated=after, transfers=transfers,
        local_bytes_released=removed, planned_free_bytes_for_transfer=required,
        combined_bytes_saved_vs_local_only=baseline['combined']['bytes'] - after['combined']['bytes'],
        unchanged_working_files=len(untouched), verified_recovery_points=len(points),
    )


def _run_scenario(
    name: str,
    *,
    include_unreferenced: bool,
    weeks: int,
    churn_per_week: int,
    active_pool: int,
    unreferenced_obs_per_endpoint: int,
    payload_pad_bytes: int,
    missed_scan_start: int,
    missed_scan_weeks: int,
    partition_every_weeks: int,
    seed_epoch: int,
    split_cohorts: bool = False,
    include_completed_jobs: bool = False,
    separate_active: bool = False,
    include_superseded_checks: bool = False,
    compress_cold: bool = False,
    retention_keep: int | None = None,
    retention_budget_bytes: int | None = None,
    protect_history: bool = False,
    keep_originals: int | None = None,
    repeat_checks: bool = False,
    migrate_archives: bool = False,
) -> dict:
    """Execute one 52+ week controlled-clock experiment using only the real orphans CLI."""
    if migrate_archives and (not compress_cold or keep_originals is None):
        raise ValueError('Migration requires gzip partitions and original rotation')
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base
        if migrate_archives:
            root = base / 'working'
            root.mkdir(mode=0o700)
        work_dir = root / 'work-w00'
        # Plain comparison files and temporary restores are outside the measured workspace.
        partitions_root = base / 'partitions'
        partitions_root.mkdir()

        workload = _SyntheticWorkload(
            root,
            seed_epoch=seed_epoch,
            churn_per_week=churn_per_week,
            active_pool=active_pool,
            unreferenced_obs_per_endpoint=unreferenced_obs_per_endpoint,
            payload_pad_bytes=payload_pad_bytes,
            include_unreferenced=include_unreferenced,
            split_cohorts=split_cohorts, separate_active=separate_active, repeat_checks=repeat_checks,
        )
        workload.init_dir(work_dir)
        leak_markers = (
            NOTE_MARKER,
            SECRET_REF,
            workload.plan.url,
            str(root),
            *(p['proxy'] for p in workload.protected.values()),
        )

        partition_flags = ('--include-completed-jobs',) if include_completed_jobs else ()
        if include_superseded_checks:
            partition_flags += ('--include-superseded-checks',)
        original_bytes = 0
        superseded_total = 0
        sidecars = {p.name: p.read_bytes() for p in work_dir.iterdir() if p.name != db.DB_FILENAME}
        sidecar_bytes = sum(map(len, sidecars.values()))
        # Baseline week 0 report
        w0_now = workload.week_ts(0) + 200
        w0_rep = _run_orphans_cli(work_dir, w0_now, '--dry-run', *partition_flags, leak_markers=leak_markers)
        w0_db = _read_db_metrics(work_dir / db.DB_FILENAME)
        weekly = [{
            'week': 0,
            'now': w0_now,
            'missed_scan': False,
            **w0_db,
            'eligible': w0_rep['eligible'],
            'archived_reported': w0_rep['archived'],
            'archive_blockers': list(w0_rep['blockers']),
            'partition_eligible_obs': w0_rep['partition']['eligible_observations'],
            'partition_blockers': list(w0_rep['partition_blockers']),
            'compact_blockers': list(w0_rep['compact_blockers']),
            'cumulative_cold_bytes': 0,
            'cumulative_manifest_bytes': 0,
            'cumulative_partition_dirs_bytes': 0,
            'total_footprint_bytes': w0_db['database_bytes'],
            'total_restorable_footprint_bytes': w0_db['database_bytes'],
            'cumulative_original_bytes': 0,
            'total_with_originals_bytes': w0_db['database_bytes'] + sidecar_bytes,
        }]

        archive_runs = 0
        total_archived_moved = 0
        partition_runs = 0
        partition_moved_total = 0
        partition_jobs_moved_total = 0
        rechecks_moved = 0
        reclaimed_main_bytes_total = 0
        partition_restores_verified = 0
        cumulative_cold_bytes = 0
        cumulative_manifest_bytes = 0
        cumulative_partition_dirs_bytes = 0
        total_cold_observations = 0
        missed_scan_blocker_observed = False
        partition_dirs: list[Path] = []
        gzip_archives = []
        recovery_points, rotation = [], []
        probes = []
        retained_reasons_history: list[dict] = []

        for week in range(1, weeks + 1):
            missed = missed_scan_start <= week < missed_scan_start + missed_scan_weeks
            now_w = workload.advance_week(
                work_dir,
                week,
                missed_scan=missed,
                attach_ref_protections=(include_unreferenced and week == 2),
            )
            inspect_week = (
                week % partition_every_weeks == 0
                or week in (13, 26, 39, 52, weeks)
                or week == missed_scan_start + missed_scan_weeks - 1
            )
            rep = None
            if inspect_week:
                rep = _run_orphans_cli(work_dir, now_w, '--dry-run', *partition_flags, leak_markers=leak_markers)
                if missed and 'no_verified_scan_in_last_30_days' in rep['blockers']:
                    missed_scan_blocker_observed = True
                    # Verify CLI refuses archive during missed-scan outage without mutating DB.
                    _run_orphans_cli(
                        work_dir,
                        now_w,
                        '--offline-copy',
                        '--archive',
                        '--confirm',
                        '0' * 64,
                        expected=2,
                        leak_markers=leak_markers,
                    )

                if rep['archive_preview'] is not None and rep['eligible'] > 0:
                    res = _run_orphans_cli(
                        work_dir,
                        now_w,
                        '--offline-copy',
                        '--archive',
                        '--confirm',
                        rep['archive_preview'],
                        leak_markers=leak_markers,
                    )
                    if res['deleted'] != 0 or res['moved'] != rep['eligible']:
                        raise RuntimeError(f'Unexpected archive result at week {week}: {res}')
                    archive_runs += 1
                    total_archived_moved += res['moved']
                    with closing(sqlite3.connect((work_dir / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1', uri=True)) as ro:
                        archived_set = {
                            r[0] for r in ro.execute('SELECT endpoint_id FROM membership WHERE collection_id=?', (ARCHIVE,))
                        }
                    for cohort in workload.retiring_cohorts:
                        if not cohort['archived'] and all(db.endpoint_id(p) in archived_set for p in cohort['proxies']):
                            cohort['archived'] = True
                    if include_unreferenced and (week % partition_every_weeks == 0 or week == weeks):
                        rep = _run_orphans_cli(work_dir, now_w, '--dry-run', *partition_flags, leak_markers=leak_markers)

                should_partition = (
                    include_unreferenced
                    and rep['partition_preview'] is not None
                    and (week % partition_every_weeks == 0 or week == weeks)
                )
                if should_partition:
                    part_dir = partitions_root / f'part-w{week:02d}'
                    with closing(sqlite3.connect((work_dir / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1', uri=True)) as pre_conn:
                        pre_digest = history_partition._full_snapshot_digest(pre_conn)
                        if repeat_checks:
                            cursor = pre_conn.execute('SELECT rowid, * FROM job_event ORDER BY rowid DESC LIMIT 1').fetchone()

                    part_res = _run_orphans_cli(
                        work_dir,
                        now_w,
                        '--offline-copy',
                        *partition_flags,
                        '--partition-into',
                        str(part_dir),
                        '--confirm',
                        rep['partition_preview'],
                        leak_markers=leak_markers,
                    )
                    if repeat_checks:
                        if part_res['moved_rechecks'] != rep['partition']['eligible_rechecks']:
                            raise RuntimeError('Recheck count differs from the approved partition')
                        rechecks_moved += part_res['moved_rechecks']
                        uri = (part_dir / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1'
                        with closing(sqlite3.connect(uri, uri=True)) as compact:
                            last = compact.execute('SELECT rowid, * FROM job_event ORDER BY rowid DESC LIMIT 1').fetchone()
                            if last != cursor:
                                raise RuntimeError('Partition changed the system event cursor')
                    if not part_res['verified'] or part_res['deleted'] != 0:
                        raise RuntimeError(f'Partition verification failed at week {week}: {part_res}')
                    if part_res['moved'] != rep['partition']['eligible_observations']:
                        raise RuntimeError(f'Observation preview mismatch at week {week}')
                    if include_completed_jobs:
                        if part_res['moved_jobs'] != rep['partition']['eligible_jobs']:
                            raise RuntimeError(f'Job preview mismatch at week {week}')
                        partition_jobs_moved_total += part_res['moved_jobs']
                    if part_res['source_snapshot_sha256'] != pre_digest:
                        raise RuntimeError(f'Partition snapshot digest mismatch at week {week}')

                    # Verify full lossless restore from the untouched partition directory.
                    restored_file = root / f'restored-w{week:02d}.sqlite3'
                    restore_part_res = _run_orphans_cli(
                        part_dir,
                        now_w,
                        '--offline-copy',
                        '--restore-partition-into',
                        str(restored_file),
                        leak_markers=leak_markers,
                    )
                    if not restore_part_res['verified'] or restore_part_res['source_snapshot_sha256'] != pre_digest:
                        raise RuntimeError(f'Partition restore failed at week {week}: {restore_part_res}')
                    with (
                        closing(sqlite3.connect((work_dir / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1', uri=True)) as pre_conn,
                        closing(sqlite3.connect(restored_file.as_uri() + '?mode=ro&immutable=1', uri=True)) as res_conn,
                    ):
                        if not db._matching_snapshot(pre_conn, res_conn):
                            raise RuntimeError(f'Restored DB snapshot differs from pre-partition DB at week {week}')
                        if split_cohorts and history_partition._full_snapshot_digest(res_conn) != pre_digest:
                            raise RuntimeError(f'Restored rowids or content differ at week {week}')
                    restored_file.unlink()

                    if compress_cold:
                        packed = _gzip_partition(work_dir, part_dir, now_w, partition_flags, leak_markers,
                                                 destination=root / f'gzip-w{week:02d}' if migrate_archives else None)
                        _check_gzip_restore(packed, pre_digest, now_w, leak_markers)
                        gzip_archives.append((week, part_dir, packed, pre_digest))

                    original_bytes += sum(p.stat().st_size for p in work_dir.iterdir() if p.is_file())
                    superseded_total += rep['partition'].get('superseded_public_observations', 0)
                    partition_runs += 1
                    partition_moved_total += part_res['moved']
                    reclaimed_main_bytes_total += part_res['reclaimed_main_bytes']
                    total_cold_observations += part_res['moved']
                    partition_restores_verified += 1
                    cold_sz = (part_dir / history_partition.COLD_DB_FILENAME).stat().st_size
                    man_sz = (part_dir / history_partition.MANIFEST_FILENAME).stat().st_size
                    cmp_sz = (part_dir / db.DB_FILENAME).stat().st_size
                    cumulative_cold_bytes += cold_sz
                    cumulative_manifest_bytes += man_sz
                    cumulative_partition_dirs_bytes += cold_sz + man_sz + cmp_sz
                    partition_dirs.append(part_dir)
                    retained_reasons_history.append({'week': week, 'reasons': dict(rep['partition']['retained_reasons'])})

                    # Continue operating on a clean complete working copy per docs/development/orphans.md.
                    next_work_dir = root / f'work-w{week:02d}'
                    shutil.copytree(work_dir, next_work_dir, ignore=shutil.ignore_patterns(db.DB_FILENAME))
                    shutil.copy2(part_dir / db.DB_FILENAME, next_work_dir / db.DB_FILENAME)
                    if keep_originals is not None:
                        recovery_points.append(history_snapshots.RecoveryPoint(
                            work_dir, packed, source_digest=pre_digest))
                        rotation.append(_rotate_synthetic_originals(root, recovery_points, keep_originals, week))
                    work_dir = next_work_dir
                    rep = _run_orphans_cli(work_dir, now_w, '--dry-run', *partition_flags, leak_markers=leak_markers)

            if retention_keep is not None:
                protected = workload.protected_observations | set(workload.ref_protected_obs.values())
                probes.append(_retention_probe(work_dir / db.DB_FILENAME, week, now_w, retention_keep,
                                               protected, protect_history=protect_history))
            db_m = _read_db_metrics(work_dir / db.DB_FILENAME)
            if not db_m['integrity_ok']:
                raise RuntimeError(f'Database integrity/FK failure at week {week}')
            weekly.append({
                'week': week,
                'now': now_w,
                'missed_scan': missed,
                **db_m,
                'eligible': rep['eligible'] if rep is not None else None,
                'archived_reported': rep['archived'] if rep is not None else db_m['archived_members'],
                'archive_blockers': list(rep['blockers']) if rep is not None else None,
                'partition_eligible_obs': rep['partition']['eligible_observations'] if rep is not None else None,
                'partition_blockers': list(rep['partition_blockers']) if rep is not None else None,
                'compact_blockers': list(rep['compact_blockers']) if rep is not None else None,
                'cumulative_cold_bytes': cumulative_cold_bytes,
                'cumulative_manifest_bytes': cumulative_manifest_bytes,
                'cumulative_partition_dirs_bytes': cumulative_partition_dirs_bytes,
                'total_footprint_bytes': db_m['database_bytes'] + cumulative_cold_bytes + cumulative_manifest_bytes,
                'total_restorable_footprint_bytes': db_m['database_bytes'] + cumulative_partition_dirs_bytes,
                'cumulative_original_bytes': original_bytes,
                'total_with_originals_bytes': db_m['database_bytes'] + sidecar_bytes
                                              + cumulative_partition_dirs_bytes + original_bytes,
            })

            if migrate_archives:
                weekly[-1]['retained_working_folder'] = _retained_files(root)

        # End-of-year verification:
        # 1. All protected endpoint classes remain outside orphan-archive-v1 and keep their data.
        # 2. All reference-protected observations remain in main proxies.sqlite3.
        # 3. Sum of observations across main + cold archives == total seeded observations (0 loss).
        # 4. Reversible archive --restore works on a copy of the final working DB.
        final_now = weekly[-1]['now']
        with closing(sqlite3.connect((work_dir / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1', uri=True)) as fin_conn:
            for cls_name, info in workload.protected.items():
                ep_id = info['endpoint_id']
                in_arch = fin_conn.execute(
                    'SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?', (ARCHIVE, ep_id)
                ).fetchone()
                if in_arch is not None:
                    raise RuntimeError(f'Protected class {cls_name} was unexpectedly archived')
                if cls_name == 'private_collection':
                    cnt = fin_conn.execute('SELECT count(*) FROM membership WHERE endpoint_id=?', (ep_id,)).fetchone()[0]
                    if cnt != 1:
                        raise RuntimeError('private_collection membership lost')
                else:
                    in_pub = fin_conn.execute(
                        'SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?', (BASE, ep_id)
                    ).fetchone()
                    if in_pub is None:
                        raise RuntimeError(f'Protected class {cls_name} missing from public-base')
            if separate_active:
                kept = {row[0] for row in fin_conn.execute("SELECT id FROM job WHERE state='succeeded'")}
                observed = {row[0] for row in fin_conn.execute('SELECT id FROM observations')}
                if (not workload.mixed_jobs <= kept or not workload.protected_observations <= observed
                        or any((work_dir / name).read_bytes() != content for name, content in sidecars.items())):
                    raise RuntimeError('Mixed jobs, protected history or user settings changed')
                active_moved = len(workload.active_jobs - kept)
                if not include_superseded_checks and active_moved:
                    raise RuntimeError('Ordinary v2 unexpectedly moved an active job')
            for reason, obs_id in workload.ref_protected_obs.items():
                present = fin_conn.execute('SELECT 1 FROM observations WHERE id=?', (obs_id,)).fetchone()
                if present is None:
                    raise RuntimeError(f'Reference-protected observation ({reason}) missing from main DB')

        total_obs_accounted = weekly[-1]['table_rows']['observations'] + total_cold_observations
        if total_obs_accounted != workload.total_seeded_observations:
            raise RuntimeError(
                f'Observation count mismatch: {total_obs_accounted} != {workload.total_seeded_observations}'
            )

        # Verify archive --restore reversibility on a disposable copy of the final working dir.
        restore_test_dir = base / 'restore-archive-copy'
        shutil.copytree(work_dir, restore_test_dir)
        pre_restore_rep = _run_orphans_cli(restore_test_dir, final_now, '--dry-run', leak_markers=leak_markers)
        restorable_count = pre_restore_rep['restorable']
        if restorable_count <= 0 or pre_restore_rep['restore_preview'] is None:
            raise RuntimeError(f'Expected restorable archived members at end of year: {pre_restore_rep}')
        restore_res = _run_orphans_cli(
            restore_test_dir,
            final_now,
            '--offline-copy',
            '--restore',
            '--confirm',
            pre_restore_rep['restore_preview'],
            leak_markers=leak_markers,
        )
        if restore_res['moved'] != restorable_count or restore_res['deleted'] != 0:
            raise RuntimeError(f'Archive restore failed: {restore_res}')
        post_restore_rep = _run_orphans_cli(restore_test_dir, final_now, '--dry-run', leak_markers=leak_markers)
        if post_restore_rep['restorable'] != 0:
            raise RuntimeError('Expected 0 restorable entries after archive restore')

        q2_idx = min(26, len(weekly) - 1)
        q2_m = weekly[q2_idx]
        fin_m = weekly[-1]
        bottlenecks = _rank_bottlenecks(q2_m, fin_m)
        milestones = {w: weekly[w] for w in (0, 13, 26, 39, 52, weeks) if w < len(weekly)}

        working_grows = (
            fin_m['database_bytes'] > q2_m['database_bytes']
            and fin_m['occupied_pages'] > q2_m['occupied_pages']
            and sum(fin_m['table_rows'].values()) > sum(q2_m['table_rows'].values())
        )
        total_grows = fin_m['total_footprint_bytes'] > q2_m['total_footprint_bytes']
        public_bounded = (
            fin_m['public_members'] <= active_pool + len(PROTECTED_CLASSES) + 7 * churn_per_week
        )

        comparison_metrics = {}
        if split_cohorts:
            accounted = _account_rows(work_dir / db.DB_FILENAME, partition_dirs)
            if (accounted['job']['rows'] != workload.total_seeded_jobs
                    or fin_m['table_rows']['job'] + partition_jobs_moved_total != workload.total_seeded_jobs
                    or accounted['observations']['rows'] != workload.total_seeded_observations):
                raise RuntimeError('Working and cold rows differ from seeded job or observation totals')
            comparison_metrics = {
                'include_completed_jobs': include_completed_jobs,
                'partition_jobs_moved_total': partition_jobs_moved_total,
                'total_seeded_jobs': workload.total_seeded_jobs,
                'total_accounted_jobs': accounted['job']['rows'],
                'accounted_tables': accounted,
            }

        if separate_active:
            comparison_metrics.update(
                include_superseded_checks=include_superseded_checks,
                superseded_public_observations=superseded_total,
                active_jobs_moved=active_moved,
                active_jobs_seeded=len(workload.active_jobs),
                mixed_jobs_kept=len(workload.mixed_jobs),
                protected_observations_kept=len(workload.protected_observations),
            )
        if repeat_checks:
            if rechecks_moved != len(workload.recheck_jobs - kept):
                raise RuntimeError('Archived rechecks differ from the remaining job queue')
            comparison_metrics.update(rechecks_seeded=len(workload.recheck_jobs),
                                      rechecks_moved=len(workload.recheck_jobs - kept),
                                      event_cursors_verified=partition_runs)
        if compress_cold:
            if migrate_archives:
                gzip_archives, migration = _migrate_synthetic_year(
                    root, work_dir, gzip_archives, recovery_points, keep_originals)
                comparison_metrics['archive_migration'] = migration
            # Reopen only the relocated recovery points after migration.
            comparison_metrics['gzip_comparison'] = _gzip_comparison(gzip_archives, weekly, leak_markers)
            if keep_originals is not None:
                saved = 0
                for point, full in zip(rotation, comparison_metrics['gzip_comparison']['checkpoints'], strict=True):
                    saved += point['retired_bytes']
                    actual = (point['original_files_bytes'] + point['partition_bytes']
                              + full['working_bytes'] + sidecar_bytes)
                    if actual + saved != full['gzip_total_bytes']:
                        raise RuntimeError('Measured retained files do not match the recovery plan')
                    point.update(total_bytes=actual, saved_bytes=saved)
                if migrate_archives and rotation[-1]['total_bytes'] != migration['migrated']['combined']['bytes']:
                    raise RuntimeError('Rotation and measured complete year disagree')
                comparison_metrics['snapshot_rotation'] = dict(
                    keep_originals=keep_originals, checkpoints=rotation,
                    year_end_restores=len(recovery_points),
                )
            if probes:
                comparison_metrics['retention_probe'] = _retention_bounds(
                    probes, weekly, comparison_metrics['gzip_comparison']['checkpoints'],
                    retention_keep, retention_budget_bytes,
                )
        return {
            **comparison_metrics,
            'name': name,
            'include_unreferenced': include_unreferenced,
            'archive_runs': archive_runs,
            'total_archived_moved': total_archived_moved,
            'final_archived_count': fin_m['archived_members'],
            'final_public_count': fin_m['public_members'],
            'partition_runs': partition_runs,
            'partition_moved_total': partition_moved_total,
            'reclaimed_main_bytes_total': reclaimed_main_bytes_total,
            'partition_restores_verified': partition_restores_verified,
            'missed_scan_blocker_observed': missed_scan_blocker_observed,
            'protected_classes_verified': list(PROTECTED_CLASSES),
            'reference_protected_verified': sorted(workload.ref_protected_obs.keys()),
            'archive_restore_verified': True,
            'archive_restored_count': restore_res['moved'],
            'total_seeded_observations': workload.total_seeded_observations,
            'total_accounted_observations': total_obs_accounted,
            'working_db_bounded_over_year': not working_grows,
            'total_disk_footprint_bounded_over_year': not total_grows,
            'active_public_collection_bounded': public_bounded,
            'q2_to_end_deltas': {
                'from_week': q2_m['week'],
                'to_week': fin_m['week'],
                'working_db_bytes_delta': fin_m['database_bytes'] - q2_m['database_bytes'],
                'occupied_pages_delta': fin_m['occupied_pages'] - q2_m['occupied_pages'],
                'live_bytes_delta': fin_m['live_bytes'] - q2_m['live_bytes'],
                'total_rows_delta': sum(fin_m['table_rows'].values()) - sum(q2_m['table_rows'].values()),
                'observations_rows_delta': fin_m['table_rows']['observations'] - q2_m['table_rows']['observations'],
                'total_footprint_bytes_delta': fin_m['total_footprint_bytes'] - q2_m['total_footprint_bytes'],
                'total_restorable_footprint_bytes_delta': (
                    fin_m['total_restorable_footprint_bytes'] - q2_m['total_restorable_footprint_bytes']
                ),
            },
            'bottlenecks_q2_to_end': bottlenecks,
            'retained_reasons_at_partitions': retained_reasons_history,
            'milestones': milestones,
            'weekly': weekly,
        }


def _compare_cohorts(v1: dict, v2: dict) -> dict:
    """Positive savings mean that v2 uses less space than v1."""
    different_tables = [
        table for table in ALL_MEASURED_TABLES
        if v1['accounted_tables'][table] != v2['accounted_tables'][table]
    ]
    baseline = v1['weekly'][-1]
    candidate = v2['weekly'][-1]
    savings = {
        key: baseline[key] - candidate[key] for key in (
            'database_bytes', 'occupied_pages', 'live_bytes', 'cumulative_cold_bytes',
            'cumulative_manifest_bytes', 'cumulative_partition_dirs_bytes',
            'total_footprint_bytes', 'total_restorable_footprint_bytes',
            'cumulative_original_bytes', 'total_with_originals_bytes',
        )
    }
    return {
        'different_tables': different_tables,
        'same_accounted_rows': not different_tables,
        'same_membership_counts_by_week': [
            (w['week'], w['public_members'], w['archived_members']) for w in v1['weekly']
        ] == [
            (w['week'], w['public_members'], w['archived_members']) for w in v2['weekly']
        ],
        'final_savings_v1_minus_v2': savings,
        'smaller_working_database': savings['database_bytes'] > 0 and savings['occupied_pages'] > 0,
    }


def benchmark(
    *,
    weeks: int = 56,
    churn_per_week: int = 4,
    active_pool: int = 12,
    unreferenced_obs_per_endpoint: int = 6,
    payload_pad_bytes: int = 1536,
    missed_scan_start: int = 20,
    missed_scan_weeks: int = 5,
    partition_every_weeks: int = 4,
    seed_epoch: int = 1_700_000_000,
    compare_completed_jobs: bool = False,
    include_superseded_checks: bool = False,
    compress_cold: bool = False,
    retention_keep: int | None = None,
    retention_budget_bytes: int | None = None,
    protect_history: bool = False,
    keep_originals: int | None = None,
    compare_rechecks: bool = False,
    migrate_archives: bool = False,
) -> dict:
    """Run the repeatable 52+ week retention benchmark and return measured conclusions."""
    config = dict(
        weeks=weeks,
        churn_per_week=churn_per_week,
        active_pool=active_pool,
        unreferenced_obs_per_endpoint=unreferenced_obs_per_endpoint,
        payload_pad_bytes=payload_pad_bytes,
        missed_scan_start=missed_scan_start,
        missed_scan_weeks=missed_scan_weeks,
        partition_every_weeks=partition_every_weeks,
        seed_epoch=seed_epoch,
    )
    if migrate_archives and (keep_originals is None or not compress_cold):
        raise ValueError('--migrate-archives requires --keep-originals and --compress-cold')
    if migrate_archives and not (sys.platform == 'darwin' or sys.platform.startswith('linux')):
        raise ValueError('--migrate-archives requires macOS or Linux')
    if keep_originals is not None:
        if type(keep_originals) is not int or keep_originals < 1 or not compress_cold or retention_keep is not None:
            raise ValueError('--keep-originals needs a positive count and --compress-cold without retention trials')
        config['keep_originals'] = keep_originals
    if type(compare_rechecks) is not bool or (compare_rechecks and any(
            (compare_completed_jobs, include_superseded_checks, compress_cold))):
        raise ValueError('--compare-rechecks is a separate whole-job comparison')
    if type(protect_history) is not bool or (protect_history and retention_keep is None):
        raise ValueError('--protect-history requires --retention-keep and --retention-budget-bytes')
    if retention_keep is not None or retention_budget_bytes is not None:
        if not compress_cold or any(type(n) is not int or n <= 0 for n in (retention_keep, retention_budget_bytes)):
            raise ValueError('Specify positive --retention-keep and --retention-budget-bytes with --compress-cold')
        config.update(retention_keep=retention_keep, retention_budget_bytes=retention_budget_bytes)
    if type(compress_cold) is not bool or (compress_cold and not include_superseded_checks):
        raise ValueError('--compress-cold requires --include-superseded-checks')
    if type(compare_completed_jobs) is not bool:
        raise ValueError('compare_completed_jobs must be a boolean')
    if type(include_superseded_checks) is not bool or (include_superseded_checks and not compare_completed_jobs):
        raise ValueError('--include-superseded-checks requires --compare-completed-jobs')
    if any(type(v) is not int for v in config.values()):
        raise ValueError('All benchmark parameters must be integers.')
    if not 52 <= weeks <= 104:
        raise ValueError('weeks must be in 52..104')
    if not 1 <= churn_per_week <= 20:
        raise ValueError('churn_per_week must be in 1..20')
    if not 2 <= active_pool <= 50:
        raise ValueError('active_pool must be in 2..50')
    if not 1 <= unreferenced_obs_per_endpoint <= 20:
        raise ValueError('unreferenced_obs_per_endpoint must be in 1..20')
    if not 0 <= payload_pad_bytes <= 8192:
        raise ValueError('payload_pad_bytes must be in 0..8192')
    if not 5 <= missed_scan_weeks <= 10:
        raise ValueError('missed_scan_weeks must be in 5..10')
    if not 10 <= missed_scan_start <= weeks - 10:
        raise ValueError('missed_scan_start must leave at least 10 weeks before and after')
    if not 1 <= partition_every_weeks <= 13:
        raise ValueError('partition_every_weeks must be in 1..13')
    if not 1_600_000_000 <= seed_epoch <= 2_000_000_000:
        raise ValueError('seed_epoch out of range')

    t0 = time.perf_counter()
    with offline_network() as attempts:
        if compare_rechecks:
            common = dict(include_unreferenced=True, split_cohorts=True, separate_active=True,
                          include_completed_jobs=True, include_superseded_checks=True, repeat_checks=True, **config)
            # Identical submitted jobs and recovery logic. Change only the
            # original eligibility rule in this synthetic control arm.
            with patch.object(history_job_selection, 'PUBLIC_CHECK_KINDS', ('check',)):
                baseline = _run_scenario('checks_only', **common)
            candidate = _run_scenario('checks_and_rechecks', **common)
        elif include_superseded_checks:
            common = dict(include_unreferenced=True, split_cohorts=True, separate_active=True,
                          include_completed_jobs=True, **config)
            if not compress_cold:
                baseline = _run_scenario('active_v2', **common)
            candidate = _run_scenario('active_extended', include_superseded_checks=True,
                                      compress_cold=compress_cold, protect_history=protect_history,
                                      migrate_archives=migrate_archives, **common)
        elif compare_completed_jobs:
            baseline = _run_scenario('cohorts_v1', include_unreferenced=True, split_cohorts=True, **config)
            candidate = _run_scenario(
                'cohorts_v2', include_unreferenced=True, split_cohorts=True, include_completed_jobs=True, **config
            )
        else:
            baseline = _run_scenario('tracked_only', include_unreferenced=False, **config)
            candidate = _run_scenario('with_unreferenced_history', include_unreferenced=True, **config)
        attempts.collect_children()

    elapsed_s = round(time.perf_counter() - t0, 3)
    if compress_cold:
        # A paired measurement has one working timeline. The compressed
        # and plain partitions reproduce the same SQLite files byte-for-byte.
        if protect_history:
            config['protect_history'] = True
        if migrate_archives:
            config['migrate_archives'] = True
        comparison = candidate.pop('gzip_comparison')
        count = candidate['partition_runs']
        ok = (not attempts and count > 0 and candidate['missed_scan_blocker_observed']
              and candidate['archive_restore_verified'] and candidate['active_jobs_moved'] > 0
              and candidate['partition_restores_verified'] == comparison['initial_restores']
              == comparison['year_end_restores'] == comparison['damaged_archives_rejected'] == count)
        config.update(compare_completed_jobs=True, include_superseded_checks=True, compress_cold=True)
        return dict(ok=ok, config=config, external_attempts=len(attempts), elapsed_s=elapsed_s,
                    verdict='refuted' if not candidate['working_db_bounded_over_year'] else 'inconclusive',
                    scenarios={candidate['name']: candidate}, comparison=comparison)
    # A finite experiment can show continued growth, but a plateau in
    # either scenario alone does not establish a general storage bound.
    growth_detected = any(
        not scenario[key]
        for scenario in (baseline, candidate)
        for key in ('working_db_bounded_over_year', 'total_disk_footprint_bounded_over_year')
    )
    verdict = 'refuted' if growth_detected else 'inconclusive'
    ok = not attempts and candidate['partition_runs'] > 0 and all(
        scenario['archive_runs'] > 0
        and scenario['missed_scan_blocker_observed']
        and scenario['archive_restore_verified']
        and scenario['partition_restores_verified'] == scenario['partition_runs']
        for scenario in (baseline, candidate)
    )
    extra = {}
    if compare_rechecks:
        comparison = _compare_cohorts(baseline, candidate)
        comparison['final_savings_checks_minus_rechecks'] = comparison.pop('final_savings_v1_minus_v2')
        extra['comparison'] = comparison
        config['compare_rechecks'] = True
        ok = (ok and baseline['rechecks_moved'] == 0 < candidate['rechecks_moved']
              and baseline['mixed_jobs_kept'] == candidate['mixed_jobs_kept'] > 0
              and comparison['same_accounted_rows'] and comparison['same_membership_counts_by_week'])
    elif compare_completed_jobs:
        comparison = _compare_cohorts(baseline, candidate)
        extra['comparison'] = comparison
        config['compare_completed_jobs'] = True
        if include_superseded_checks:
            config['include_superseded_checks'] = True
            comparison['final_savings_v2_minus_extended'] = comparison.pop('final_savings_v1_minus_v2')
            ok = (ok and baseline['active_jobs_moved'] == 0 < candidate['active_jobs_moved']
                  and candidate['mixed_jobs_kept'] == baseline['mixed_jobs_kept'] > 0)
        ok = (
            ok and baseline['partition_runs'] > 0
            and (include_superseded_checks or baseline['partition_jobs_moved_total'] == 0)
            and candidate['partition_jobs_moved_total'] > 0
            and comparison['same_accounted_rows']
            and comparison['same_membership_counts_by_week']
        )

    return {
        **extra,
        'ok': ok,
        'verdict': verdict,
        'working_db_bounded_over_year': (
            baseline['working_db_bounded_over_year'] and candidate['working_db_bounded_over_year']
        ),
        'total_disk_footprint_bounded_over_year': (
            baseline['total_disk_footprint_bounded_over_year'] and candidate['total_disk_footprint_bounded_over_year']
        ),
        'active_public_collection_bounded': (
            baseline['active_public_collection_bounded'] and candidate['active_public_collection_bounded']
        ),
        'archive_max_moves_cap': orphan_evidence.MAX_MOVES,
        'partition_retention_days': history_partition.RETENTION_DAYS,
        'external_attempts': len(attempts),
        'elapsed_s': elapsed_s,
        'config': config,
        'scenarios': {baseline['name']: baseline, candidate['name']: candidate},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--weeks', type=int, default=56)
    parser.add_argument('--churn-per-week', type=int, default=4)
    parser.add_argument('--active-pool', type=int, default=12)
    parser.add_argument('--unreferenced-obs-per-endpoint', type=int, default=6)
    parser.add_argument('--payload-pad-bytes', type=int, default=1536)
    parser.add_argument('--missed-scan-start', type=int, default=20)
    parser.add_argument('--missed-scan-weeks', type=int, default=5)
    parser.add_argument('--partition-every-weeks', type=int, default=4)
    parser.add_argument('--seed-epoch', type=int, default=1_700_000_000)
    parser.add_argument(
        '--compare-completed-jobs', action='store_true',
        help='Compare v1 and v2 on identical scans with one check job per retiring cohort.',
    )
    parser.add_argument('--include-superseded-checks', action='store_true',
                        help='With --compare-completed-jobs, compare v2 with and without superseded public checks.')
    parser.add_argument('--compress-cold', action='store_true',
                        help='Pair plain and gzip archives on the same extended v2 timeline.')
    parser.add_argument('--retention-keep', type=int,
                        help='Probe keep_newest on a separate disposable clone at each week end.')
    parser.add_argument('--retention-budget-bytes', type=int,
                        help='Fail if retained files exceed this budget during the isolated retention probe.')
    parser.add_argument('--protect-history', action='store_true',
                        help='Limit trial cleanup to verified standalone observations on archived public entries.')
    parser.add_argument('--keep-originals', type=int,
                        help='Keep this many recent synthetic source databases after full archive restoration checks.')
    parser.add_argument('--migrate-archives', action='store_true',
                        help='Measure the year-end copy and verified migration of synthetic gzip recovery sets.')
    parser.add_argument('--compare-rechecks', action='store_true',
                        help='Compare whole-job partitioning before and after including independent rechecks.')
    args = parser.parse_args(argv)
    try:
        result = benchmark(**vars(args))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    if args.retention_keep is not None and not result['scenarios']['active_extended']['retention_probe']['within_limits']:
        return 1
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
