"""Pinned exports and the bounded publication cache."""
from __future__ import annotations

import copy
import dataclasses
import json
import math
import os
import re
import time
from bisect import bisect_right
from pathlib import Path

from proxy_workbench.base import admission
from .documents import read_json


_PROTOCOL_EXPORT_FILES = ('http.txt', 'https.txt', 'socks4.txt', 'socks5.txt')
DOWNLOADS = ('proxies.txt', 'ranked.csv', 'ranked.json', *_PROTOCOL_EXPORT_FILES, 'hostport.txt', 'proxychains.txt',
             'proxy.pac', 'clash.yaml', 'singbox.json')
# An empty/stale generation may still be inspected as plain text, but a
# ready-made client configuration must not be presented as usable.
EMPTY_SAFE_DOWNLOADS = {'proxies.txt', 'ranked.csv', 'ranked.json', *_PROTOCOL_EXPORT_FILES,
                        'hostport.txt', 'proxychains.txt'}


SNAPSHOT_OK = 'ok'
SNAPSHOT_LEGACY = 'legacy'
SNAPSHOT_BROKEN = 'broken'
SNAPSHOT_MISSING = 'missing'


class Snapshot:
    """One pinned published generation, read without any writer lock.

    Defect 5: the table, the details and the download must answer while a scan
    or a watch hold ``workbench.lock``.  A generation directory is immutable and
    is published by an atomic rename, so a read-only path can simply resolve the
    pointer once and open the files.  Defect 3: the snapshot keeps per-row
    freshness, so one expired member never empties the set.
    """

    def __init__(self, state, *, generation=None, rows=(), status=None, directory=None, detail=None):
        self.state = state
        self.generation = generation
        self.rows = list(rows)
        self.status = dict(status or {})
        self.directory = Path(directory) if directory else None
        self.detail = detail

    @property
    def usable(self):
        """A snapshot the interface may describe as "the current export"."""
        return self.state in (SNAPSHOT_OK, SNAPSHOT_LEGACY) and bool(self.status)


@dataclasses.dataclass(frozen=True)
class _Publication:
    """A single-generation index. No row payloads or access details are needed."""

    state: str
    generation: str | None
    status: dict
    evaluated_at: float
    visible: frozenset[str] = frozenset()
    deadlines: tuple[float, ...] = ()
    next_change: float = math.inf
    admitted: frozenset[str] = frozenset()

    def report(self, now):
        report = copy.deepcopy(self.status)
        if report.get('published'):
            times = self.deadlines
            # At the deadline the measurement has already expired.
            report['freshness'] = dict(
                current=len(times),
                after_5m=len(times) - bisect_right(times, now + 300),
                after_15m=len(times) - bisect_right(times, now + 900),
                after_60m=len(times) - bisect_right(times, now + 3600),
                next_expiry=times[0] if times else None,
                last_expiry=times[-1] if times else None)
        return report


def _snapshot_country_filter(status):
    """Older snapshots record an endpoint-only include list in their scope."""
    if 'country_filter' not in status:
        return None
    rule = status['country_filter']
    if (not isinstance(rule, dict) or rule.keys() != {'basis', 'unknown', 'exclude'}
            or not isinstance(rule['exclude'], list)
            or not isinstance(status.get('scope'), dict)
            or not isinstance(status['scope'].get('countries'), list)):
        raise ValueError('Некорректный фильтр стран в снимке.')
    included = status['scope']['countries']
    if any(not isinstance(code, str) or not re.fullmatch('[A-Z]{2}', code)
           for code in included + rule['exclude']):
        raise ValueError('Некорректный код страны в снимке.')
    from proxy_workbench.proxies.checks import engine as core
    return core.country_criterion(included, rule['exclude'], rule['basis'], rule['unknown'])


def read_snapshot(data, *, now=None):
    """Read the current generation once; never take the exclusive data lock."""
    exports = Path(data)/'exports'
    if not exports.is_dir():
        return Snapshot(SNAPSHOT_MISSING, directory=exports)
    from proxy_workbench.proxies.export.files import current_generation_name, export_file
    generation = current_generation_name(exports)
    if generation:
        rows_path = export_file(exports, 'ranked.json', generation=generation)
        status_path = export_file(exports, 'status.json', generation=generation)
        try:
            rows = json.loads(rows_path.read_text(encoding='utf-8'))
            status = json.loads(status_path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            # A published generation never changes; a generation that cannot be
            # read is a broken publication, not a licence to serve database
            # rows the reader itself would reject.
            return Snapshot(SNAPSHOT_BROKEN, generation=generation, directory=exports,
                            detail='generation_unreadable')
        if (not isinstance(rows, list) or not isinstance(status, dict) or not status
                or not isinstance(status.get('profile'), str) or not status['profile'].strip()):
            return Snapshot(SNAPSHOT_BROKEN, generation=generation, directory=exports,
                            detail='generation_malformed')
        if status.get('generation') not in (None, generation):
            return Snapshot(SNAPSHOT_BROKEN, generation=generation, directory=exports,
                            detail='generation_mismatch')
        try:
            _snapshot_country_filter(status)
        except ValueError:
            return Snapshot(SNAPSHOT_BROKEN, generation=generation, directory=exports,
                            detail='generation_malformed')
        return Snapshot(SNAPSHOT_OK, generation=generation, rows=rows, status=status, directory=exports)
    if (exports/'current.json').exists():
        # A broken pointer must not expose legacy files or unrelated DB rows.
        return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='pointer_unreadable')
    if not (exports/'generations').is_dir() and (exports/'ranked.json').is_file():
        # Pre-generation installation: the mutable root files are the snapshot.
        try:
            rows = json.loads((exports/'ranked.json').read_text(encoding='utf-8'))
            status = read_json(exports/'status.json', {})
        except (OSError, UnicodeError, ValueError):
            return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='legacy_unreadable')
        if not isinstance(rows, list) or not isinstance(status, dict):
            return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='legacy_malformed')
        try:
            _snapshot_country_filter(status)
        except ValueError:
            return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='legacy_malformed')
        return Snapshot(SNAPSHOT_LEGACY, rows=rows, status=status, directory=exports)
    if (exports/'generations').is_dir():
        # Generations exist but the pointer does not resolve: the publication is
        # broken, and falling back to arbitrary database rows is forbidden.
        return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='pointer_unreadable')
    return Snapshot(SNAPSHOT_MISSING, directory=exports)


class PublicationMixin:
    def _publication_stamp(self):
        """Read the pointer each time. Cache only a bounded named generation."""
        exports = self.data/'exports'
        if not exports.is_dir():
            return None
        from proxy_workbench.proxies.export.files import current_generation_name
        generation = current_generation_name(exports)
        if not generation:
            return None
        base = exports/'generations'/generation
        marks = []
        for name, limit in (('ranked.json', 192 * 1024 * 1024), ('status.json', 2 * 1024 * 1024)):
            try:
                # A permission change must also make a cached export unavailable.
                with (base/name).open('rb') as handle:
                    info = os.fstat(handle.fileno())
            except (OSError, ValueError):
                return None
            if info.st_size > limit:
                return None
            marks.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
        return generation, tuple(marks)

    def _publication(self, now=None):
        """One coherent read for the table, status and download routes.

        Never retain the rows or their samples. A publication's membership is
        immutable, but the effective status changes at individual deadlines.
        The lock coordinates readers only and never waits on the worker.
        """
        from .app import MAX_INDEXED_ADDRESS_CHARS, MAX_INDEXED_RESULTS
        with self._publication_lock:
            stamp = self._publication_stamp()
            moment = time.time() if now is None else now
            saved_stamp, saved = self._publication_cache
            if (stamp is not None and stamp == saved_stamp and saved is not None
                    and saved.evaluated_at <= moment < saved.next_change):
                return saved, saved.report(moment)
            self._publication_cache = (None, None)
            snapshot = self.snapshot(now=moment)
            moment = time.time() if now is None else now
            current = self._summarize_publication(snapshot, moment)
            if (stamp is not None and snapshot.state == SNAPSHOT_OK and stamp[0] == snapshot.generation
                    and len(snapshot.rows) <= MAX_INDEXED_RESULTS
                    and sum(map(len, current.visible)) <= MAX_INDEXED_ADDRESS_CHARS
                    and self._publication_stamp() == stamp):
                self._publication_cache = (stamp, current)
            return current, current.report(moment)

    def export_status(self, snapshot=None, now=None):
        """A caller with a pinned snapshot always gets that snapshot's verdict."""
        if snapshot is None:
            return self._publication(now)[1]
        moment = time.time() if now is None else now
        return self._summarize_publication(snapshot, moment).report(moment)

    def _summarize_publication(self, snapshot, now):
        status = dict(snapshot.status)
        if not status:
            if snapshot.state in (SNAPSHOT_BROKEN, SNAPSHOT_MISSING):
                status = dict(state='error', state_detail=snapshot.detail or 'no_snapshot',
                              published=False, reader_state=snapshot.state, available=0,
                              expired_count=0, stale=False, empty_export=False)
            return _Publication(snapshot.state, snapshot.generation, status, now)
        policy = self.snapshot_policy(status)
        scope, access = self.snapshot_scope(status), self.snapshot_access()
        context = dict(published_at=status.get('generated_at'), generation=snapshot.generation)
        # Keep publication totals separate from today's freshness verdict.
        for key in ('state', 'checked', 'passed'):
            status['published_' + key] = status.get(key)
        compact = admission.current_publication(snapshot.rows, scope, access, policy, now, **context)
        if compact is not None:
            summary, deadlines = compact
            status.update(summary)
            admitted_rows = snapshot.rows
            next_change = min(deadlines)
        else:
            selection = admission.select(snapshot.rows, scope, access, policy, now, **context)
            status.update(selection.as_status())
            admitted_rows = selection.admitted
            deadlines = []
            next_change = math.inf
            for item in selection.admissions:
                if item.admitted:
                    deadlines.append(item.valid_until)
                # Rejected rows can change their reason at a time boundary too.
                if item.valid_until is not None and item.valid_until > now:
                    next_change = min(next_change, item.valid_until)
                if item.time_state == admission.TIME_FUTURE:
                    next_change = min(next_change, item.checked_at - policy.future_tolerance_seconds)
        status['available'] = status['admitted']
        status['expired_count'] = sum(n for reason, n in status['admission_counts'].items()
                                      if reason in admission.TIME_REASONS)
        status['rows_total'] = len(snapshot.rows)
        status['stale'] = status['state'] == admission.SELECTION_STALE or (
            status['state'] == admission.SELECTION_EMPTY and status['state_detail'] == admission.DETAIL_ALL_FAILED)
        status['empty_export'] = status['state'] == admission.SELECTION_EMPTY
        status['reader_state'] = snapshot.state
        status['published'] = snapshot.state in (SNAPSHOT_OK, SNAPSHOT_LEGACY)
        if not status['published']:
            status['state'] = 'error'
            status['state_detail'] = snapshot.detail or 'pointer_unreadable'
            status['stale'] = False
        visible = frozenset(row['proxy'] for row in snapshot.rows
                            if isinstance(row, dict) and isinstance(row.get('proxy'), str) and row['proxy'])
        admitted = visible if not status['rejected'] else frozenset(
            row['proxy'] for row in admitted_rows if isinstance(row.get('proxy'), str))
        return _Publication(snapshot.state, snapshot.generation, status, now,
                            visible, tuple(sorted(deadlines)), next_change, admitted)

    def snapshot_scope(self, status):
        profile = status.get('profile') if isinstance(status, dict) else None
        return admission.Scope(collection_id=str((status or {}).get('collection_id') or 'default'),
                               profile_id=str(profile or ''), profile_revision=1,
                               network_id=str((status or {}).get('request_profile_digest') or 'default'))

    def snapshot_access(self):
        return admission.Access(access_id='default', access_revision=1)

    def snapshot_policy(self, status):
        """Admission policy of a published snapshot, from its own status."""
        max_age = (status or {}).get('max_age_seconds')
        try:
            max_age = float(max_age)
        except (TypeError, ValueError):
            max_age = admission.DEFAULT_MAX_AGE_SECONDS
        if not math.isfinite(max_age) or max_age <= 0:
            max_age = admission.DEFAULT_MAX_AGE_SECONDS
        scope = (status or {}).get('scope') or {}
        countries = frozenset(code for code in (scope.get('countries') or []) if isinstance(code, str))
        protocol = scope.get('protocol')
        from proxy_workbench.proxies.checks import engine as core
        return admission.Policy(max_age_seconds=max_age,
                                min_success=float((status or {}).get('min_success') or 2/3),
                                min_anonymity=str((status or {}).get('min_anonymity') or 'any'),
                                strict=bool(((status or {}).get('reputation') or {}).get('strict')),
                                protocol=protocol if protocol in core.PROTOCOLS else None,
                                # Rows name their protocol in the address only. Without a filter
                                # nothing needs it, and the compact check stays available.
                                protocol_of=core.proxy_protocol if protocol in core.PROTOCOLS and protocol != 'all' else None,
                                countries=countries,
                                country_criterion=_snapshot_country_filter(status or {}),
                                exclude_hosting=bool(scope.get('exclude_hosting')),
                                max_latency_ms=(float(scope['max_latency'])
                                                if isinstance(scope.get('max_latency'), (int, float)) else None),
                                allow_missing_identity=True)

    def program_export(self, fmt, snapshot=None):
        """Render only admitted rows from one pinned publication, in ranking order."""
        from proxy_workbench.proxies.export import programs

        if programs.resolve_program(fmt) is None:
            return None, (404, dict(error='Неизвестный формат экспорта.'))
        if snapshot is None:
            snapshot = self.snapshot()
        pub = self._summarize_publication(snapshot, time.time())
        status = pub.status
        if not status.get('published') or snapshot.status.get('published') is False:
            return None, (409, dict(error='Нет опубликованного снимка экспорта.'))
        if status.get('state') == 'error' or status.get('published_state') == 'error':
            return None, (409, dict(error='Снимок экспорта завершился ошибкой.'))
        empty = status.get('exported') == 0 or (not snapshot.rows and status.get('empty_export'))
        if (status.get('stale') or snapshot.status.get('stale')) and not empty:
            return None, (410, dict(error='Снимок экспорта устарел. Выполните перепроверку.'))
        rows = () if empty else (row for row in snapshot.rows
                                 if isinstance(row, dict) and row.get('proxy') in pub.admitted)
        return programs.render_program(fmt, rows), None

    def export_downloads(self, status=None):
        """Advertise files only for a coherent, non-stale published snapshot."""
        status = self.export_status() if status is None else status
        if not status or not status.get('published') or status.get('state') == 'error' or status.get('stale'):
            return []
        exports = self.data/'exports'
        if not exports.is_dir():
            return []
        from proxy_workbench.proxies.export.files import export_file
        return [name for name in DOWNLOADS
                if export_file(exports, name, generation=status.get('generation')).is_file()]
