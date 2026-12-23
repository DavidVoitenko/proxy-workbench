"""Local Workbench status over MCP. Job submission requires explicit approval."""
from __future__ import annotations

import argparse
from collections import OrderedDict, deque
from http.client import HTTPConnection, HTTPException
import hashlib
import hmac
from inspect import signature
import json
import os
from pathlib import Path
import re
import socket
import stat
import sys
import threading
import time

from . import budget as mcp_budget
from proxy_workbench.base.branding import PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.base.secrets import proxy_authorization, SecretError

# Mirrors jobs.JOB_STATES; a test keeps them equal without importing the engine here.
JOB_STATES = ('created', 'queued', 'running', 'paused', 'succeeded', 'partial',
              'failed', 'cancelled', 'timed_out')
_ISSUES = ('blocked', 'failed', 'partial', 'unreachable')
_FINISHED = ('done', *_ISSUES)
_ITEM_STATES = ('pending', 'prefiltered', 'probing', *_FINISHED)
_CHECK_KINDS = ('check', 'recheck', 'quick_test', 'run', 'scan')
_EVENT_CURSOR = re.compile(r'([1-9][0-9]{0,15})\.([a-z_]{1,16})\.[0-9a-f]{64}')
# Only the API's closed stop codes. Never infer a reason from costs,
# item states or a retry deadline left by an earlier execution.
_PARTIAL_STOPS = (
    'RATE_LIMITED', 'TARGET_UNAVAILABLE', 'LOCAL_NETWORK_UNAVAILABLE',
    'E_LIMIT_BUDGET', 'E_LIMIT_BODY', 'DEADLINE_EXCEEDED', 'budget_exhausted', 'deadline_exceeded',
    'E_PUBLIC_QUARANTINE', 'E_STATE_NO_OBSERVATION', 'E_DATA_WRITE', 'stopped', 'recheck_passing',
)
_SEARCH_STOPS = (
    'complete', 'want_reached', 'want_short_endpoint', 'want_short_ip', 'want_short_exit',
    'want_unreachable_endpoint', 'want_unreachable_ip', 'want_unreachable_exit',
)
_RUN_PATH = '/v1/checks/run'
_RUN_ITEMS = 20
_EXPORT_BYTES = 16 * 1024
_EXPORT_TIMEOUT = 6.0
_RUN_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}')
_RUN_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')
_RUN_JOB = re.compile(r'job-[0-9a-f]{16}')
_ETA_REASONS = ('cli_batch_journal', 'paused', 'not_running', 'collecting', 'awaiting_checkpoint',
                'insufficient_samples', 'no_goal', 'target_unreachable', 'no_matches')
_JOB_ID = re.compile(r'[A-Za-z0-9_-]{1,128}')
_CURSOR = re.compile(r'[A-Za-z0-9_-]{1,512}')
LIST_PAGE = 250
LIST_PAGES = 4
LIST_LIMIT = 50
_INVALID = {'error': 'invalid_response'}
_DASHBOARD_TIMEOUT = 3.0
_HEALTH_SAMPLE = 100
_DASHBOARD_FIELDS = ('state', 'assigned', 'working', 'working_age_seconds', 'period',
                     'limited', 'reservation_open', 'limit_bytes', 'used_bytes',
                     'used_bytes_lower_bound', 'remaining_bytes')


def _abort(sock):
    # A per-read timeout alone cannot bound a peer sending one byte at a time.
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _count(value):
    return type(value) is int and 0 <= value < 2**53


def _queue_counts(progress):
    """Check that the terminal item counts agree with the reported totals."""
    if not isinstance(progress, dict):
        return None
    counts = progress.get('by_state')
    totals = {field: progress.get(field) for field in ('total', 'finished', 'unfinished')}
    if (not isinstance(counts, dict) or counts.keys() != set(_ITEM_STATES)
            or not all(map(_count, counts.values())) or not all(map(_count, totals.values()))
            or sum(counts.values()) != totals['total']
            or sum(counts[k] for k in _FINISHED) != totals['finished']
            or totals['finished'] + totals['unfinished'] != totals['total']):
        return None
    return dict(**totals, by_state=counts)


def _batch_snapshot(value, job_ids):
    """Project one ordered selection. Never forward a missing job's metadata."""
    rows = value.get('items')
    if (not isinstance(rows, list) or len(rows) != len(job_ids)
            or not _count(value.get('requested')) or value['requested'] != len(job_ids)):
        return dict(_INVALID)
    items, visible = [], 0
    totals = dict(total=0, finished=0, unfinished=0)
    for job_id, row in zip(job_ids, rows):
        if not isinstance(row, dict) or row.get('id') != job_id or type(row.get('status')) is not int:
            return dict(_INVALID)
        if row['status'] == 404 and row.get('code') == 'E_STATE_NOT_FOUND':
            items.append(dict(id=job_id, status=404))
            continue
        progress = _queue_counts(row.get('progress'))
        if (row['status'] != 200 or row.get('state') not in JOB_STATES or progress is None
                or not _count(row['progress'].get('last_seq'))):
            return dict(_INVALID)
        visible += 1
        for field in totals:
            totals[field] += progress[field]
        items.append(dict(id=job_id, status=200, state=row['state'], progress=progress))
    reported = value.get('totals')
    if (not _count(value.get('visible')) or value['visible'] != visible or not isinstance(reported, dict)
            or any(not _count(reported.get(k)) or reported[k] != n for k, n in totals.items())):
        return dict(_INVALID)
    return dict(requested=len(items), visible=visible, totals=totals, items=items)


def _timestamp(value):
    return type(value) in (float, int) and 0 < value < 253402300800


def _same_health_scope(row, scope):
    return (type(row) is dict and type(row.get('profile_revision')) is int
            and all(row.get(field) == expected for field, expected in scope.items()))


def _health_rate(job, identifier, scope, age, now):
    """Only a successful, independently pinned check has a useful denominator."""
    if identifier is None:
        return dict(success_rate=None, rate_reason='no_job_selected')
    if (job.get('id') != identifier or not _same_health_scope(job, scope)
            or not _same_health_scope(job.get('scope'), scope)
            or job.get('kind') not in ('check', 'recheck', 'run') or job.get('state') not in JOB_STATES):
        return dict(success_rate=None, rate_reason='job_scope_unverified')
    if job['state'] != 'succeeded':
        return dict(success_rate=None, rate_reason='job_not_succeeded')
    start, end = job.get('started_at'), job.get('finished_at')
    if not _timestamp(start) or not _timestamp(end) or not start <= end <= now or now - start >= age:
        return dict(success_rate=None, rate_reason='job_stale_or_undated')
    checked, passed = job.get('checked'), job.get('passed')
    if not _count(checked) or not checked or not _count(passed) or passed > checked:
        return dict(success_rate=None, rate_reason='job_totals_unavailable')
    return dict(success_rate=passed / checked, checked=checked, passed=passed, rate_reason=None)


def _health_results(page, scope, minimum, age, now):
    """Use the scoped aggregate. The bounded sample supplies only a conservative review deadline."""
    state = page.get('state')
    if state in (None, 'error', 'stale', 'empty') or not page.get('generation'):
        reason = 'stale_publication' if state == 'stale' else 'no_current_publication'
        return dict(state='unavailable', reason=reason)
    total, rows, cursor = page.get('total'), page.get('items'), page.get('next_cursor')
    limit = min(minimum, _HEALTH_SAMPLE)
    if (state not in ('complete', 'partial') or type(page['generation']) is not str
            or not _count(total) or type(rows) is not list or len(rows) != min(total, limit)
            or (total > limit) != (cursor is not None)
            or cursor is not None and (type(cursor) is not str or not _CURSOR.fullmatch(cursor))):
        return dict(state='unavailable', reason='invalid_response')
    if not total:
        # A filtered empty page cannot prove that the profile was checked.
        return dict(state='unavailable', reason='no_matching_results')
    deadline = page.get('expires_at')
    if not _timestamp(deadline) or deadline <= now:
        return dict(state='unavailable', reason='stale_publication')
    seen = set()
    for row in rows:
        if not _same_health_scope(row, scope):
            return dict(state='unavailable', reason='scope_mismatch')
        checked, until = row.get('checked_at'), row.get('valid_until')
        endpoint = row.get('proxy')
        if (row.get('freshness') != 'fresh' or row.get('time_state') is not None
                or row.get('ttl_backfilled') is not False or row.get('admission_reason') not in (None, 'OK')
                or not _timestamp(checked) or not _timestamp(until) or not checked <= now < until
                or now - checked >= age or type(endpoint) is not str or not 1 <= len(endpoint) <= 512
                or endpoint in seen):
            return dict(state='unavailable', reason='unverified_results')
        seen.add(endpoint)
        deadline = min(deadline, checked + age, until)
    enough = total >= minimum
    if not enough:
        delay, basis = 0, 'below_minimum'
    elif len(rows) < minimum:
        delay, basis = None, 'sample_limit'
    else:
        delay, basis = int(deadline - now), 'freshness_deadline'
    return dict(state='meets_minimum' if enough else 'below_minimum', publication=state,
                available=total, enough=enough, shortfall=max(0, minimum - total),
                next_check_in_seconds=delay, next_check_basis=basis)


def _dashboard(value, now):
    """Validate schema 1 and project only pseudonyms, closed enums and counters."""
    from proxy_workbench.gateway import group_metrics as gm
    if (value.keys() != set(gm.DASHBOARD_KEYS) or type(value['schema']) is not int
            or value['schema'] != gm.BADGE_SCHEMA or value['snapshot'] not in (gm.OK, gm.ABSENT)
            or not _count(value['configured']) or not isinstance(value['groups'], dict)
            or value['configured'] != len(value['groups']) or value['configured'] > 256
            or value['snapshot'] == gm.ABSENT and value['configured'] != 0):
        return dict(_INVALID)
    generated = value['generated_at']
    if not _count(generated):
        return dict(_INVALID)
    if not 0 <= now - generated <= 6:
        return {'error': 'stale_response'}
    source, age, dropped = value['working_source'], value['working_max_age_seconds'], value['working_dropped']
    if source == 'none':
        if age is not None or dropped is not None:
            return dict(_INVALID)
    elif (source not in ('file', 'publication') or not _count(age) or not 60 <= age <= 10**7
          or not isinstance(dropped, dict) or dropped.keys() != set(gm.DROP_REASONS)
          or not all(map(_count, dropped.values()))):
        return dict(_INVALID)
    groups = {}
    for name, row in value['groups'].items():
        if (not gm._PSEUDONYM.fullmatch(name) or not isinstance(row, dict) or row.keys() != set(gm.BADGE_KEYS)
                or not gm._valid_entry({k: row[k] for k in gm.GROUP_KEYS})
                or any(row[k] is not None and not _count(row[k]) for k in (
                    'assigned', 'working', 'working_checked_at', 'working_age_seconds', *gm._NUMBER_KEYS))
                or row['state'] != gm._badge_state(row)):
            return dict(_INVALID)
        limit, used, left = row['limit_bytes'], row['used_bytes'], row['remaining_bytes']
        lower, reset = row['used_bytes_lower_bound'], row['reset_at']
        if (row['limited'] != (limit is not None)
                or (reset is not None) != (row['limited'] and row['period'] != 'total')
                or limit is None and (used is not None or lower is not None or left is not None)
                or limit is not None and used is None and (
                    not row['reservation_open'] or lower is None or left is not None)
                or limit is not None and used is not None and (
                    lower is not None or left not in (0, max(0, limit - used))
                    or row['reservation_open'] and (reset is None or used != 0))):
            return dict(_INVALID)
        if reset is not None and reset <= now:
            return {'error': 'stale_response'}
        public = {key: row[key] for key in _DASHBOARD_FIELDS}
        count, checked = row['working'], row['working_checked_at']
        if count is None:
            if checked is not None or row['working_age_seconds'] is not None:
                return dict(_INVALID)
        elif (age is None or not checked or row['working_age_seconds'] != max(0, generated - checked)
              or row['assigned'] is not None and count > row['assigned']):
            return dict(_INVALID)
        elif not 0 <= now - checked <= age:
            public.update(working=None, working_age_seconds=None)
            public['state'] = gm._badge_state(public)
        else:
            public['working_age_seconds'] = now - checked
        groups[name] = public
    return dict(snapshot=value['snapshot'], configured=len(groups), working_source=source, groups=groups)


def _event_page(payload, job_id, after, state, limit):
    """Validate the API's finite SSE page before publishing any aggregates."""
    from proxy_workbench.web.api.v1 import encode_cursor
    from proxy_workbench.proxies.jobs.store import JOB_TRANSITIONS
    from proxy_workbench.base.route_policy import unique_fields

    stream = 'job:' + job_id
    if not payload:
        return ([], after, state) if after else None
    if not payload.endswith(b'\n\n') or payload.count(b'\n\n') > limit:
        return None
    stages = []
    for frame in payload[:-2].decode('utf-8').split('\n\n'):
        after += 1
        lines = frame.split('\n')
        if (len(lines) != 3 or lines[0] != 'id: ' + encode_cursor(stream, after)
                or not lines[2].startswith('data: ')):
            return None
        event = json.loads(lines[2][6:], object_pairs_hook=unique_fields)
        if (not isinstance(event, dict) or event.get('stream') != stream or event.get('job_id') != job_id
                or not _count(event.get('seq')) or event['seq'] != after):
            return None
        kind, data, at = event.get('type'), event.get('data'), event.get('at')
        if (not isinstance(kind, str) or lines[1] != 'event: ' + kind or not isinstance(data, dict)
                or type(at) not in (int, float) or not 0 < at < 253402300800):
            return None
        if after == 1 and (kind != 'job.state' or data.get('kind') not in _CHECK_KINDS):
            return None
        if kind == 'job.state':
            target = data.get('to')
            allowed = JOB_TRANSITIONS[state] if state else ('created',)
            if ('from' not in data or data['from'] != state or target not in JOB_STATES or target not in allowed
                    or data.get('action') not in (None, 'pause', 'resume', 'cancel', 'recover', 'retry')):
                return None
            state = target
            stages.append(dict(at=int(at), state=state, counts={}))
            continue
        if kind == 'item.verdict':
            counter = data.get('state')
            if counter not in _FINISHED:
                return None
        elif kind == 'item.observation':
            counter = 'observations'
        elif kind == 'item.state' and event.get('code') == 'OBSOLETE_MEMBERSHIP':
            counter = 'membership_changes'
        elif kind == 'job.checkpoint':
            counter = 'checkpoints'
        elif kind == 'job.progress':
            counter = 'progress'
        else:
            return None
        if not stages:
            stages.append(dict(at=int(at), state=state, counts={}))
        counts = stages[-1]['counts']
        counts[counter] = counts.get(counter, 0) + 1
    return stages, after, state


def _result_rows(payload, job_id):
    """Project only complete, strictly ordered events belonging to this job."""
    from proxy_workbench.web.api.v1 import encode_cursor
    from proxy_workbench.proxies.checks.engine import normalize_custom
    from proxy_workbench.base.route_policy import unique_fields

    stream = 'results:' + job_id
    if not payload:
        return []
    if not payload.endswith(b'\n\n') or payload.count(b'\n\n') > _RUN_ITEMS:
        raise ValueError
    results, seen, previous = [], set(), 0
    for frame in payload[:-2].decode('utf-8').split('\n\n'):
        lines = frame.split('\n')
        if len(lines) != 3 or lines[1] != 'event: check.result' or not lines[2].startswith('data: '):
            raise ValueError
        event = json.loads(lines[2][6:], object_pairs_hook=unique_fields)
        if (not isinstance(event, dict) or event.get('stream') != stream or event.get('job_id') != job_id
                or event.get('type') != 'check.result' or not _count(event.get('seq')) or event['seq'] <= previous
                or lines[0] != 'id: ' + encode_cursor(stream, event['seq'])):
            raise ValueError
        previous = event['seq']
        data = event.get('data')
        if (not isinstance(data, dict) or data.get('state') not in ('done', 'unreachable')
                or type(data.get('reused')) is not bool):
            raise ValueError
        address = data.get('proxy')
        if (not isinstance(address, str) or not address or len(address) > 512 or '@' in address
                or normalize_custom(address) != address or address in seen):
            raise ValueError
        seen.add(address)
        row = dict(proxy=address, state=data['state'], reused=data['reused'])
        for key in ('passed', 'confirmed', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability'):
            if key not in data:
                continue
            n = data[key]
            if key in ('passed', 'confirmed'):
                if type(n) is not bool or (key == 'passed' and data['reused']):
                    raise ValueError
            elif type(n) not in (int, float) or not 0 <= n < 2**53:
                raise ValueError
            row[key] = n
        results.append(row)
    return results


def _export_destination(path):
    """Pin the operator's existing directory. Never create or follow the final entry."""
    try:
        raw = os.fspath(path)
        if not isinstance(raw, str) or raw.startswith(('//', '\\\\')) or '\0' in raw:
            raise ValueError
        target = Path(raw)
        if (not target.is_absolute() or '..' in target.parts or not target.name or ':' in target.name
                or os.path.lexists(target) or os.name == 'nt' and (
                    os.path.isreserved(target) if hasattr(os.path, 'isreserved') else target.is_reserved())):
            raise ValueError
        parent = target.parent.lstat()
        if not stat.S_ISDIR(parent.st_mode) or getattr(parent, 'st_file_attributes', 0) & 0x400:
            raise ValueError
        return target, parent
    except (OSError, ValueError, TypeError):
        raise ValueError('export requires a new absolute file in an existing local directory') from None


def _write_export(destination, content):
    path, original = destination
    from proxy_workbench.base.local_files import publish_private_file
    publish_private_file(path, content, expected_parent=original)


def _save_report(destination, report, records, deadline):
    content = (json.dumps(report, allow_nan=False, separators=(',', ':')) + '\n').encode('ascii')
    if len(content) > _EXPORT_BYTES:
        return {'error': 'export_limit'}
    if time.monotonic() >= deadline:
        return {'error': 'unavailable'}
    try:
        _write_export(destination, content)
    except FileExistsError:
        return {'error': 'export_exists'}
    except (OSError, ValueError, NotImplementedError):
        return {'error': 'export_unavailable'}
    return dict(records=records, bytes=len(content))


class Monitor:
    """Bounded access to fixed loopback listeners. No URL or port is a tool argument."""

    def __init__(self, *, api_port=8765, gateway_port=8899, group_metrics_port=None, queue_status=False,
                 job_summary=False, job_events=False, job_batch=False, country_status=False,
                 allow_private_search=False, allow_matches=False, match_job=None, match_collection=None,
                 match_countries=None, match_export_file=None, match_robots_data=None,
                 collection_health=False, health_collection=None, health_profile=None, health_revision=None,
                 health_minimum=None, health_max_age=None, health_job=None,
                 allow_run=False, run_collection=None, run_profile=None, run_revision=None, run_id=None, run_robots=False,
                 allow_cancel=False, allow_export=False, export_file=None,
                 per_minute=None, max_bytes=None, now=None, budget_file=None, budget_tool=False):
        if (not all(type(n) is int and 1 <= n <= 65535 for n in (api_port, gateway_port))
                or gateway_port == api_port):
            raise ValueError('invalid monitor limits or ports')
        self.api_port = api_port
        self.gateway_port = gateway_port
        if group_metrics_port is not None and (
                type(group_metrics_port) is not int or not 1024 <= group_metrics_port <= 65535
                or group_metrics_port in (api_port, gateway_port)):
            raise ValueError('invalid group metrics port')
        self.group_metrics_port = group_metrics_port
        if type(queue_status) is not bool:
            raise ValueError('invalid queue monitor setting')
        self.queue_status = queue_status
        if type(country_status) is not bool:
            raise ValueError('invalid country monitor setting')
        self.country_status = country_status
        self.export_matches = match_export_file is not None
        self.allow_private_search = allow_private_search
        self._searches = {}
        if type(allow_private_search) is not bool or type(allow_matches) is not bool:
            raise ValueError('invalid private search setting')
        if allow_private_search:
            if (allow_run or match_job is not None or match_collection is not None or match_robots_data is not None
                    or not (allow_matches or self.export_matches) or budget_file is None):
                raise ValueError('private search requires a shared budget and an output, without a fixed run or job')
            match_collection = run_collection
        elif (allow_matches and self.export_matches or self.export_matches != (match_robots_data is not None)):
            raise ValueError('use --allow-matches or both --match-export-file and --match-robots-data')
        if not (allow_matches or self.export_matches) and any(
                x is not None for x in (match_job, match_collection, match_countries)):
            raise ValueError('match settings require --allow-matches or --match-export-file')
        self.allow_matches = allow_matches
        if self.export_matches and not allow_private_search:
            if not isinstance(match_robots_data, (str, Path)) or not Path(match_robots_data).is_absolute():
                raise ValueError('match robots data requires an absolute local directory')
            self._match_data = Path(match_robots_data)
        if self.export_matches:
            self._match_export = _export_destination(match_export_file)
        if allow_matches or self.export_matches:
            from proxy_workbench.proxies.checks.geography.geoip import parse_countries
            if (not allow_private_search and (type(match_job) is not str or not _RUN_JOB.fullmatch(match_job))
                    or type(match_collection) is not str or not _RUN_NAME.fullmatch(match_collection)
                    or match_collection == 'public-base' or type(match_countries) is not str
                    or not re.fullmatch('[A-Za-z]{2}(,[A-Za-z]{2})*', match_countries)):
                raise ValueError('specify a private search job, private collection and allowed countries')
            self._match_countries = parse_countries(match_countries)
            if 'ZZ' in self._match_countries:
                raise ValueError('unknown country is not allowed')
            self._match_job, self._match_collection = match_job, match_collection
        health_options = (health_collection, health_profile, health_revision, health_minimum, health_max_age, health_job)
        if type(collection_health) is not bool or not collection_health and any(x is not None for x in health_options):
            raise ValueError('health settings require --collection-health')
        self.collection_health = collection_health
        if collection_health:
            if (not all(type(x) is str and _RUN_NAME.fullmatch(x) for x in (health_collection, health_profile))
                    or health_collection == 'public-base' or health_profile == 'unprofiled'
                    or not _count(health_revision) or not health_revision
                    or not _count(health_minimum) or not health_minimum
                    or type(health_max_age) is not int or not 1 <= health_max_age <= 30 * 86400
                    or health_job is not None and (type(health_job) is not str or not _JOB_ID.fullmatch(health_job))):
                raise ValueError('specify a private collection, profile, revision, minimum and freshness in seconds')
            self._health_scope = dict(collection_id=health_collection, profile_id=health_profile,
                                      profile_revision=health_revision)
            self._health_minimum, self._health_age, self._health_job = health_minimum, health_max_age, health_job
        if type(job_summary) is not bool:
            raise ValueError('invalid job summary setting')
        self.job_summary = job_summary
        if type(job_events) is not bool:
            raise ValueError('invalid job events setting')
        self.job_events = job_events
        if type(job_batch) is not bool:
            raise ValueError('invalid job batch setting')
        self.job_batch = job_batch
        self._batch_tags = OrderedDict()
        if type(allow_run) is not bool or (not (allow_run or allow_private_search) and any(
                x is not None for x in (run_collection, run_profile, run_revision, run_id))):
            raise ValueError('run settings require --allow-run or --allow-private-search')
        if type(run_robots) is not bool or run_robots and not allow_run:
            raise ValueError('--run-robots requires --allow-run')
        self.allow_run = allow_run
        self.run_robots = run_robots or allow_private_search
        self._run_job = None
        self._run_binding = None
        if type(allow_cancel) is not bool or allow_cancel and not allow_run:
            raise ValueError('--allow-cancel requires --allow-run')
        self.allow_cancel = allow_cancel
        self._run_identity = None
        if allow_run or allow_private_search:
            if (not all(type(x) is str and _RUN_NAME.fullmatch(x) for x in (run_collection, run_profile))
                    or run_profile == 'unprofiled' or type(run_revision) is not int or not 1 <= run_revision < 2**53
                    or type(run_id) is not str or not _RUN_ID.fullmatch(run_id)):
                raise ValueError('specify --run-collection, --run-profile, --run-revision and --run-id')
            self._run_key = ('mcp-search:' if allow_private_search else 'mcp-run:') + run_id
            self._run_scope = dict(collection_id=run_collection, profile_id=run_profile, profile_revision=run_revision)
        if allow_run:
            self._run_body = json.dumps(dict(
                **self._run_scope, **({'require_robots': True} if run_robots else {}),
                no_sources=True, want=1, cancel_on_goal=True, reuse_fresh=True,
                max_seconds=30, workers=2, rate=2, max_per_host=1,
                budget=dict(max_items=_RUN_ITEMS, max_requests=40, max_bytes=1048576)),
                separators=(',', ':'), sort_keys=True).encode('ascii')
        if (type(allow_export) is not bool or allow_export != (export_file is not None)
                or allow_export and not allow_run):
            raise ValueError('export requires --allow-run, --allow-export and --export-file')
        self.allow_export = allow_export
        self._export = _export_destination(export_file) if allow_export else None
        self._cursor_key = os.urandom(32) if job_events or job_batch or allow_cancel or allow_private_search else None
        if type(budget_tool) is not bool:
            raise ValueError('invalid budget tool setting')
        self.budget_tool = budget_tool
        self._budget = mcp_budget.Budget(budget_file, per_minute, max_bytes, now)
        self._lock = threading.Lock()

    def _read(self, path, *, gateway=False, key=False, dashboard=False, strict=False, stream=None, submit=False,
              until=None, batch=None, cancel=False, run_read=False, search=None):
        if search is not None and not (submit and self.allow_private_search):
            return {'error': 'disabled'}
        if submit and not ((self.allow_run or search is not None) and path == _RUN_PATH and key and strict
                           and not gateway and not dashboard and stream is None):
            return {'error': 'disabled'}
        if cancel and not (self.allow_cancel and self._run_job and path == f'/v1/jobs/{self._run_job}/cancel'
                           and key and strict and not submit and not gateway and not dashboard
                           and stream is None and batch is None):
            return {'error': 'disabled'}
        strict = strict or dashboard or path == '/v1/queue' or stream is not None
        wait_s = 0
        if batch is not None:
            job_ids, cursor, wait_s = batch
        deadline = time.monotonic() + _DASHBOARD_TIMEOUT + wait_s if strict else None
        if until is not None:
            deadline = min(deadline, until)
        if not self._lock.acquire(timeout=max(0, deadline - time.monotonic()) if strict else -1):
            return {'error': 'unavailable'}
        try:
            reserved = search['budget'] if search is not None else {}
            if not self._budget.request(check_only=batch is not None,
                                        worker_requests=reserved.get('max_requests', 0),
                                        worker_bytes=reserved.get('max_bytes', 0)):
                return {'error': 'monitor_limit'}
            media = 'text/event-stream' if stream is not None else 'application/json'
            headers = {'Accept': media, 'Accept-Encoding': 'identity'}
            if key and not dashboard:
                token = os.environ.get('PROXY_WORKBENCH_MCP_KEY', '')
                if not re.fullmatch(r'[!-~]{1,4096}', token):
                    return {'error': 'job_key_required'}
                if (self.allow_cancel or self.allow_private_search) and (submit or cancel or run_read):
                    # Pin the credential used on the actual submission, including a lost 202.
                    identity = hmac.digest(self._cursor_key, token.encode(), 'sha256')
                    if submit and self._run_identity is None:
                        self._run_identity = identity
                    if self._run_identity != identity:
                        return {'error': 'access_denied'}
                headers['Authorization'] = 'Bearer ' + token
            if batch is not None:
                # Bind each validator to the credential and ordered IDs. Never cache either.
                scope = hmac.digest(self._cursor_key, (headers['Authorization'] + '\0' + path).encode(), 'sha256')
                if cursor is not None:
                    saved = self._batch_tags.get(cursor)
                    if saved is None or saved[0] != scope:
                        return {'error': 'invalid_cursor'}
                    headers['If-None-Match'] = saved[1]
                    path += f'&wait_s={wait_s}'
                if not self._budget.request():
                    return {'error': 'monitor_limit'}
            port = self.gateway_port if gateway else self.api_port
            if dashboard:
                port = self.group_metrics_port
            timeout = deadline - time.monotonic() if strict else 3
            if timeout <= 0:
                return {'error': 'unavailable'}
            conn = HTTPConnection('127.0.0.1', port, timeout=timeout)
            watchdog = None
            try:
                if strict:
                    conn.connect()
                    watchdog = threading.Timer(max(0, deadline - time.monotonic()), _abort, args=(conn.sock,))
                    watchdog.daemon = True
                    watchdog.start()
                if gateway and not dashboard:
                    secret = os.environ.get('PROXY_WORKBENCH_MCP_GATEWAY_TOKEN')
                    if secret:
                        headers['Proxy-Authorization'] = proxy_authorization('workbench', secret)
                if submit:
                    if search is None:
                        operation, body = self._run_key, self._run_body
                    else:
                        operation = self._run_key + ':' + search['countries']
                        body = json.dumps(search, sort_keys=True, separators=(',', ':')).encode('ascii')
                    headers.update({'Content-Type': 'application/json', 'Idempotency-Key': operation})
                    conn.request('POST', _RUN_PATH, body=body, headers=headers)
                elif cancel:
                    headers.update({'Content-Type': 'application/json',
                                    'Idempotency-Key': 'mcp-cancel:' + self._run_job})
                    conn.request('POST', path, body=b'{}', headers=headers)
                else:
                    conn.request('GET', path, headers=headers)
                with conn.getresponse() as response:
                    if response.status in (401, 403, 407):
                        return {'error': 'access_denied'}
                    if response.status == 429:
                        return {'error': 'service_limit'}
                    if stream is not None and response.status == 409:
                        return {'error': 'invalid_cursor'}
                    if (submit or run_read) and self.run_robots and response.status == 412:
                        return {'error': 'robots_refused'}
                    if (submit or cancel) and response.status == 409:
                        return {'error': 'run_conflict'}
                    if submit and response.status in (400, 404, 422):
                        return {'error': 'run_refused'}
                    if batch is not None and response.status in (200, 304):
                        if time.monotonic() >= deadline:
                            return {'error': 'unavailable'}
                        tag = response.getheader('ETag', '')
                        if not re.fullmatch('"[a-f0-9]{32}"', tag):
                            return dict(_INVALID)
                        if response.status == 304:
                            if (tag != headers.get('If-None-Match')
                                    or response.getheader('Content-Length') not in (None, '0')
                                    or response.getheader('Transfer-Encoding') is not None):
                                return dict(_INVALID)
                            self._batch_tags.move_to_end(cursor)
                            return dict(changed=False, next_cursor=cursor)
                    if response.status != (202 if submit else 200):
                        return {'error': 'service_unavailable'}
                    if strict and (response.headers.get_content_type() != media
                                      or response.getheader('Transfer-Encoding') is not None
                                      or response.getheader('Content-Encoding', 'identity').lower() != 'identity'):
                        return dict(_INVALID)
                    length = response.getheader('Content-Length')
                    if stream is not None:
                        # The local API ends finite SSE pages by closing the connection.
                        if (length is not None or not response.will_close
                                or response.getheader('X-Workbench-Stream') != stream):
                            return dict(_INVALID)
                        cap = self._budget.reserve()
                        if not cap:
                            return {'error': 'response_limit'}
                        payload = response.read(cap)
                        # The watchdog can end a stalled read with a short return like EOF.
                        if time.monotonic() >= deadline:
                            return {'error': 'unavailable'}
                        self._budget.refund(cap - len(payload))
                        if time.monotonic() >= deadline:
                            return {'error': 'unavailable'}
                        if len(payload) == cap:
                            return {'error': 'response_limit'}
                        return payload
                    if length is None or not length.isdecimal() or not self._budget.reserve(int(length)):
                        return {'error': 'response_limit'}
                    payload = response.read(int(length))
                    if len(payload) != int(length):
                        return {'error': 'invalid_response'}
                    if strict:
                        from proxy_workbench.base.route_policy import unique_fields
                        if time.monotonic() >= deadline:
                            return {'error': 'unavailable'}
                        try:
                            value = json.loads(payload.decode('utf-8'), object_pairs_hook=unique_fields)
                        except (ValueError, RecursionError):
                            return dict(_INVALID)
                        if not isinstance(value, dict) or 'error' in value:
                            return dict(_INVALID)
                    else:
                        value = json.loads(payload)
                    if batch is not None:
                        snapshot = _batch_snapshot(value, job_ids)
                        if 'error' in snapshot:
                            return snapshot
                        next_cursor = os.urandom(16).hex()
                        self._batch_tags[next_cursor] = scope, tag
                        if len(self._batch_tags) > 64:
                            self._batch_tags.popitem(last=False)
                        return dict(changed=True, next_cursor=next_cursor, **snapshot)
                    return value if isinstance(value, dict) else {'error': 'invalid_response'}
            except (OSError, ValueError, RecursionError, HTTPException, SecretError):
                return {'error': 'unavailable'}
            finally:
                if watchdog is not None:
                    watchdog.cancel()
                conn.close()
        except mcp_budget.BudgetUnavailable:
            return {'error': 'unavailable'}
        finally:
            self._lock.release()

    @staticmethod
    def _project(value, fields):
        if 'error' in value:
            # Even a successful HTTP response can contain untrusted content.
            code = value['error']
            allowed = ('monitor_limit', 'access_denied', 'service_limit', 'service_unavailable',
                       'response_limit', 'invalid_response', 'unavailable', 'job_key_required', 'robots_refused')
            return {'error': code if code in allowed else 'invalid_response'}
        return {k:value[k] for k in fields if type(value.get(k)) is int and 0 <= value[k] <= 2**63 - 1}

    def budget_status(self):
        if not self.budget_tool:
            return {'error': 'disabled'}
        try:
            return self._budget.status(details=True)
        except mcp_budget.BudgetUnavailable:
            return {'error': 'unavailable'}

    def pool(self):
        value = self._read('/v1/health')
        result = self._project(value, ('available',))
        if 'error' not in result:
            if value.get('state') not in ('ok', 'error') or 'available' not in result:
                return {'error': 'invalid_response'}
            result['state'] = value['state']
        return result

    def group_dashboard(self):
        if self.group_metrics_port is None:
            return {'error': 'disabled'}
        value = self._read('/group-dashboard.json', dashboard=True)
        if 'error' in value:
            return self._project(value, ())
        return _dashboard(value, int(time.time()))

    def country(self, country, minimum=1):
        """Check scoped fresh availability using the API's filtered total from one page."""
        if not self.country_status:
            return {'error': 'disabled'}
        if not isinstance(country, str) or not re.fullmatch('[a-zA-Z]{2}', country):
            return {'error': 'invalid_country'}
        if not _count(minimum) or minimum == 0:
            return {'error': 'invalid_minimum'}
        code = country.upper()
        value = self._read(f'/v1/results?country={code}&limit=1', key=True, strict=True)
        if 'error' in value:
            return self._project(value, ())
        state = value.get('state')
        if state in (None, 'error'):
            return {'error': 'unavailable'}
        items, total, cursor = value.get('items'), value.get('total'), value.get('next_cursor')
        if (state not in ('complete', 'partial', 'empty', 'stale') or not _count(total)
                or not isinstance(items, list) or len(items) != min(total, 1)
                or (total and state in ('empty', 'stale'))
                or (total > 1) != (cursor is not None)
                or cursor is not None and (not isinstance(cursor, str) or not _CURSOR.fullmatch(cursor))):
            return dict(_INVALID)
        if items:
            first = items[0]
            if (not isinstance(first, dict) or first.get('freshness') != 'fresh'
                    or first.get('country') != code):
                return dict(_INVALID)
        return dict(available=total, enough=total >= minimum, shortfall=max(0, minimum - total))

    def private_matches(self, country, limit=1):
        """Read a single current verdict page for the operator's private search."""
        if not self.allow_matches:
            return {'error': 'disabled'}
        return self._select_matches(country, limit)

    def export_private_matches(self, country, limit=1):
        """Publish only a complete selection, without sharing any addresses with the client."""
        if not self.export_matches:
            return {'error': 'disabled'}
        deadline = time.monotonic() + _EXPORT_TIMEOUT
        selected = self._select_matches(country, limit)
        if 'error' in selected:
            return selected
        if selected['shortfall']:
            return dict(records=0, found=selected['found'], shortfall=selected['shortfall'])
        return _save_report(self._match_export, selected, limit, deadline)

    def _selection_error(self, country, limit):
        if (type(country) is not str or not re.fullmatch('[A-Za-z]{2}', country)
                or country.upper() not in self._match_countries):
            return {'error': 'invalid_country'}
        if not _count(limit) or not 1 <= limit <= _RUN_ITEMS:
            return {'error': 'invalid_limit'}

    def start_private_search(self, country, limit=1):
        if not self.allow_private_search:
            return {'error': 'disabled'}
        if error := self._selection_error(country, limit):
            return error
        code = country.upper()
        # The engine marks reaching a ceiling (even on the last response)
        # partial. Charge one spare slot so a fully confirmed queue can finish.
        cap = dict(max_items=limit, max_requests=2 * limit + 1, max_bytes=1048576)
        body = dict(**self._run_scope, private_find=True, no_sources=True, require_robots=True,
                    countries=code, want=limit, workers=1, rate=2, max_seconds=30, budget=cap)
        receipt = self._read(_RUN_PATH, key=True, strict=True, submit=True, search=body)
        if 'error' in receipt:
            if receipt['error'] in ('run_conflict', 'run_refused'):
                return {'error': receipt['error']}
            return self._project(receipt, ())
        job_id = receipt.get('job_id')
        if (type(job_id) is not str or not _RUN_JOB.fullmatch(job_id)
                or receipt.get('kind') != 'run' or receipt.get('state') not in JOB_STATES
                or receipt.get('no_sources') is not True or receipt.get('private_find') is not True
                or any(receipt.get(k) != v for k, v in self._run_scope.items())
                or receipt.get('countries') != [code] or not _count(receipt.get('want')) or receipt['want'] != limit
                or not _count(receipt.get('items')) or receipt['items'] > limit
                or receipt.get('budget') != dict(cap, workers=1, rate=2, max_seconds=30)):
            return dict(_INVALID)
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        with self._lock:
            self._searches[code] = (job_id, digest, limit)
        # Replayed receipts have the original state. Ask job_status for current progress.
        return dict(job_id=job_id, accepted=True)

    def _select_matches(self, country, limit):
        if error := self._selection_error(country, limit):
            return error
        code = country.upper()
        job_id = self._match_job
        if self.allow_private_search:
            with self._lock:
                search = self._searches.get(code)
            if not search:
                return {'error': 'search_required'}
            job_id, digest, requested = search
        job = self._read(f'/v1/jobs/{job_id}?matches=true', key=True, strict=True,
                         run_read=self.allow_private_search)
        if 'error' in job:
            return self._project(job, ())
        scope, matches = job.get('scope'), job.get('matches')
        if (job.get('id') != job_id or job.get('kind') != 'run'
                or job.get('collection_id') != self._match_collection or type(scope) is not dict
                or scope.get('collection_id') != self._match_collection or type(matches) is not dict
                or job.get('no_sources') is not True or job.get('state') not in JOB_STATES):
            return dict(_INVALID)
        if (job['state'] != 'succeeded' or job.get('stop_reason') not in (None, *_SEARCH_STOPS)
                or 'target_status' in job):
            return {'error': 'job_not_succeeded'}
        flags = scope.get('filters')
        if (type(flags) is not dict or flags.get('no_sources') is not True
                or type(flags.get('find_request')) is not str
                or not re.fullmatch('[0-9a-f]{64}', flags['find_request'])):
            return dict(_INVALID)
        countries, want = flags.get('countries'), flags.get('want')
        if (type(countries) is not list or code not in countries
                or not all(type(c) is str and re.fullmatch('[A-Z]{2}', c) for c in countries)):
            return {'error': 'invalid_country'}
        rows, stamp = matches.get('items'), matches.get('as_of')
        if (not _timestamp(stamp) or not 0 <= time.time() - stamp <= _DASHBOARD_TIMEOUT
                or not _count(want) or not 1 <= want <= 5000 or type(rows) is not list
                or not _count(matches.get('found')) or matches['found'] != len(rows) or len(rows) > want):
            return dict(_INVALID)
        if self.allow_private_search:
            if (flags.get('require_robots') is not True or flags.get('reuse_fresh') is not False
                    or countries != [code] or want != requested or flags['find_request'] != digest
                    or not re.fullmatch('[a-f0-9]{64}', str(flags.get('robots_digest')))
                    or any(scope.get(k) != v for k, v in self._run_scope.items())):
                return dict(_INVALID)
        elif self.export_matches:
            from . import robots as mcp_robots
            if not mcp_robots.permits_export(self._match_data, job):
                return {'error': 'robots_refused'}
        from proxy_workbench.proxies.checks.engine import normalize_custom
        items, seen = [], set()
        for row in rows:
            if (type(row) is not dict or row.get('country') not in countries
                    or self.allow_private_search and row.get('reused') is not False
                    or row.get('passed', True) is not True or row.get('confirmed', True) is not True):
                return dict(_INVALID)
            address, checked, until = row.get('proxy'), row.get('checked_at'), row.get('valid_until')
            if (type(address) is not str or not 1 <= len(address) <= 512 or '@' in address
                    or address in seen or normalize_custom(address) != address
                    or not _timestamp(checked) or not _timestamp(until) or not checked <= stamp < until):
                return dict(_INVALID)
            seen.add(address)
            if row['country'] == code:
                items.append(dict(proxy=address, country=code, checked_at=checked, valid_until=until))
        now = time.time()
        if not 0 <= now - stamp <= _DASHBOARD_TIMEOUT:
            return dict(_INVALID)
        items = [row for row in items if row['valid_until'] > now][:limit]
        return dict(items=items, found=len(items), shortfall=limit - len(items))

    def health(self):
        """One fixed private collection and profile. Never start, resume or schedule a check."""
        if not self.collection_health:
            return {'error': 'disabled'}
        from urllib.parse import urlencode
        scope, minimum, age = self._health_scope, self._health_minimum, self._health_age
        result = dict(state='unavailable', minimum=minimum, max_age_seconds=age,
                      available=None, enough=None, shortfall=None, next_check_in_seconds=None,
                      next_check_basis='unavailable', success_rate=None, rate_reason='unavailable')
        until = time.monotonic() + 6
        collection = self._read('/v1/collections/' + scope['collection_id'], key=True, strict=True, until=until)
        if 'error' in collection:
            return dict(result, reason=self._project(collection, ())['error'])
        if (collection.get('id') != scope['collection_id'] or collection.get('kind') != 'private'
                or 'archived_at' not in collection or collection['archived_at'] is not None):
            return dict(result, reason='private_collection_required')
        job = None
        if self._health_job is not None:
            job = self._read('/v1/jobs/' + self._health_job + '?progress=true', key=True, strict=True, until=until)
        query = urlencode(dict(scope, max_age_seconds=age, include_age='false', limit=min(minimum, _HEALTH_SAMPLE)))
        page = self._read('/v1/results?' + query, key=True, strict=True, until=until)
        now = time.time()
        if job is not None and 'error' in job:
            result['rate_reason'] = self._project(job, ())['error']
        else:
            result.update(_health_rate(job, self._health_job, scope, age, now))
        if 'error' in page:
            return dict(result, reason=self._project(page, ())['error'])
        result.update(_health_results(page, scope, minimum, age, now))
        return result

    def queue(self):
        if not self.queue_status:
            return {'error': 'disabled'}
        value = self._read('/v1/queue', key=True)
        if 'error' in value:
            return self._project(value, ())
        depth, capacity = value.get('depth'), value.get('capacity')
        if not _count(depth) or not _count(capacity) or capacity == 0:
            return dict(_INVALID)
        result = dict(depth=depth, capacity=capacity, full=depth >= capacity)
        # Older services reported every occupied slot as "running".
        # Never pass this number off as a measured worker count.
        if 'queued' not in value and 'paused' not in value:
            return dict(result, breakdown=False)
        parts = {field: value.get(field) for field in ('queued', 'running', 'paused')}
        if not all(map(_count, parts.values())) or sum(parts.values()) != depth:
            return dict(_INVALID)
        return dict(result, breakdown=True, **parts)

    def gateway(self):
        result = self._project(self._read('/status', gateway=True),
                               ('connections', 'failed', 'retries', 'active', 'proxies', 'available', 'resting',
                                'quarantined'))
        return result if 'available' in result or 'error' in result else {'error': 'invalid_response'}

    def job(self, job_id):
        if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id):
            return {'error': 'invalid_job'}
        if job_id == self._run_job:
            return self._run_progress(job_id)
        value = self._read('/v1/jobs/' + job_id + '?progress=true', key=True)
        source_fields = ('sources_total', 'sources_done', 'sources_reused')
        counters = self._project(value, ('checked', 'pending', 'passed', 'requests', 'bytes', 'active_requests',
                                         'quarantine_skipped', 'quarantine_before_queue', 'quarantine_in_queue',
                                         *source_fields))
        if 'error' not in counters:
            state = value.get('state')
            if state not in JOB_STATES:
                return {'error': 'invalid_response'}
            counters['state'] = state
            if value.get('phase') in ('collect', 'check') and isinstance(value.get('collect'), dict):
                phase = self._project(value['collect'], (*source_fields, 'requests', 'bytes', 'added'))
                if 'error' not in phase:
                    counters['phase'] = value['phase']
                    counters['collect'] = phase
            if value.get('stop_reason') in ('E_PUBLIC_QUARANTINE', 'E_STATE_NO_OBSERVATION'):
                counters['stop_reason'] = value['stop_reason']
            if state == 'partial' and value.get('stop_reason') in ('RATE_LIMITED', 'TARGET_UNAVAILABLE'):
                from proxy_workbench.base.http_outcomes import service_stop
                stop = service_stop(value)
                counters['stop_reason'] = stop['stop_reason']
                if 'target_status' in stop:
                    counters['target_status'] = stop['target_status']
                if stop['next_attempt_at'] is not None:
                    counters['next_attempt_at'] = stop['next_attempt_at']
        return counters

    def _run_progress(self, job_id, *, until=None, bind=False):
        # A replayed 202 can be older than the job, including its access scope.
        value = self._read(f'/v1/jobs/{job_id}?progress=true&eta=true', key=True, strict=True,
                           until=until, run_read=True)
        if 'error' in value:
            return self._project(value, ())
        state, eta = value.get('state'), value.get('eta')
        if (value.get('id') != job_id or value.get('kind') != 'run' or state not in JOB_STATES
                or value.get('no_sources') is not True or type(value.get('profile_revision')) is not int
                or any(value.get(k) != v for k, v in self._run_scope.items())
                or not isinstance(eta, dict) or eta.get('state') != state):
            return dict(_INVALID)
        progress = value.get('progress')
        if not isinstance(progress, dict):
            return dict(_INVALID)
        counts = {k: progress.get(k) for k in ('total', 'finished', 'unfinished')}
        if (not all(map(_count, counts.values()))
                or counts['finished'] + counts['unfinished'] != counts['total']):
            return dict(_INVALID)
        result = self._project(value, ('checked', 'pending', 'passed', 'requests', 'bytes'))
        result.update(job_id=job_id, state=state, progress=counts)
        if value.get('phase') in ('collect', 'check'):
            result['phase'] = value['phase']
        estimate = {}
        for field in ('requested', 'found', 'remaining', 'new_checks', 'reused_checks'):
            n = eta.get(field)
            if n is not None and not _count(n):
                return dict(_INVALID)
            estimate[field] = n
        for kind in ('eta_goal', 'eta_queue'):
            seconds, reason = eta.get(kind + '_s'), eta.get(kind + '_reason')
            if seconds is None:
                if reason not in _ETA_REASONS:
                    return dict(_INVALID)
            elif type(seconds) not in (int, float) or not 0 <= seconds < 2**53 or reason is not None:
                return dict(_INVALID)
            estimate[kind + '_s'] = seconds
            estimate[kind + '_reason'] = reason
        if self.allow_export or self.allow_cancel:
            binding = self._binding(value)
            if binding is None:
                return dict(_INVALID)
            with self._lock:
                if bind and self._run_binding is None:
                    self._run_binding = binding
                if binding != self._run_binding:
                    return dict(_INVALID)
        result['eta'] = estimate
        return result

    def _binding(self, value):
        digest, scope = value.get('input_digest'), value.get('scope')
        if (not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest)
                or not isinstance(scope, dict) or type(scope.get('profile_revision')) is not int
                or any(scope.get(k) != v for k, v in self._run_scope.items())):
            return None
        if self.allow_cancel:
            filters = scope.get('filters')
            if not isinstance(filters, dict) or filters.get('no_sources') is not True:
                return None
        return value.get('id'), digest

    def start_run(self):
        """One operator-approved operation. Never retry a submission or follow a redirect."""
        if not self.allow_run:
            return {'error': 'disabled'}
        # A submit-only key must not enqueue work the caller cannot monitor.
        probe = self._read('/v1/jobs?compact=true&limit=1', key=True, strict=True)
        if 'error' in probe:
            return self._project(probe, ())
        if (probe.get('stream_id') != 'jobs' or not _count(probe.get('total'))
                or not isinstance(probe.get('items'), list) or len(probe['items']) != min(1, probe['total'])):
            return dict(_INVALID)
        reply = self._read(_RUN_PATH, key=True, strict=True, submit=True)
        if 'error' in reply:
            if reply['error'] in ('run_conflict', 'run_refused', 'robots_refused'):
                return {'error': reply['error']}
            return self._project(reply, ())
        job_id = reply.get('job_id')
        if (not isinstance(job_id, str) or not _RUN_JOB.fullmatch(job_id)
                or reply.get('kind') != 'run' or reply.get('state') not in JOB_STATES
                or reply.get('collection_id') != self._run_scope['collection_id']
                or reply.get('no_sources') is not True):
            return dict(_INVALID)
        report = self._run_progress(job_id, bind=True)
        if 'error' in report:
            return dict(report, accepted=True)
        self._run_job = job_id
        return report

    def cancel_run(self):
        """Cancel only the verified run returned by start_run in this process."""
        if not self.allow_cancel:
            return {'error': 'disabled'}
        job_id = self._run_job
        if job_id is None:
            return {'error': 'run_required'}
        current = self._run_progress(job_id)
        if 'error' in current:
            return current
        if current['state'] == 'cancelled':
            return {'state': 'cancelled'}
        if current['state'] not in ('created', 'queued', 'running', 'paused'):
            return {'error': 'run_finished'}
        reply = self._read(f'/v1/jobs/{job_id}/cancel', key=True, strict=True, cancel=True)
        if 'error' in reply:
            if reply['error'] == 'run_conflict':
                return {'error': 'run_conflict'}
            return self._project(reply, ())
        if (reply.get('state') != 'cancelled' or reply.get('kind') != 'run'
                or type(reply.get('profile_revision')) is not int
                or any(reply.get(k) != v for k, v in self._run_scope.items())
                or self._binding(reply) != self._run_binding):
            return dict(_INVALID)
        return {'state': 'cancelled'}

    def export_run(self):
        """Write one bounded report from this process's approved, successful run."""
        if not self.allow_export:
            return {'error': 'disabled'}
        job_id = self._run_job
        if job_id is None:
            return {'error': 'run_required'}
        until = time.monotonic() + _EXPORT_TIMEOUT
        first = self._run_progress(job_id, until=until)
        if 'error' in first:
            return first
        if first['state'] != 'succeeded':
            return {'error': 'run_not_succeeded'}
        if not _count(first.get('checked')) or not first['checked'] <= first['progress']['total'] <= _RUN_ITEMS:
            return dict(_INVALID)
        payload = self._read(f'/v1/jobs/{job_id}/results?wait_s=0&limit={_RUN_ITEMS + 1}',
                             key=True, stream='results:' + job_id, until=until)
        if isinstance(payload, dict):
            return self._project(payload, ())
        try:
            rows = _result_rows(payload, job_id)
        except (ValueError, RecursionError, OverflowError):
            return dict(_INVALID)
        if len(rows) != first['checked']:
            return {'error': 'incomplete_results'}
        # A closed SSE connection alone cannot prove the last frame arrived.
        # Recheck the approved job, profile revision and access before writing.
        current = self._run_progress(job_id, until=until)
        if 'error' in current:
            return current
        if current != first or job_id != self._run_job:
            return dict(_INVALID)
        report = dict(job_id=job_id, **self._run_scope, results=rows)
        return _save_report(self._export, report, len(rows), until)

    def summary(self, job_id):
        """Report one check queue from a single scoped snapshot, even without a checkpoint."""
        if not self.job_summary:
            return {'error': 'disabled'}
        if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id):
            return {'error': 'invalid_job'}
        value = self._read('/v1/jobs/' + job_id + '?progress=true', key=True, strict=True)
        if 'error' in value:
            return self._project(value, ())
        state, progress = value.get('state'), _queue_counts(value.get('progress'))
        if (value.get('id') != job_id or state not in JOB_STATES or progress is None
                or value.get('kind') not in _CHECK_KINDS):
            return dict(_INVALID)
        counts = progress.pop('by_state')
        issues = [dict(state=k, count=counts[k]) for k in _ISSUES if counts[k]]
        issues.sort(key=lambda row: -row['count'])
        result = dict(state=state, paused=state == 'paused', **progress, issues=issues)
        if 'pause_reason' in value:
            if state != 'paused' or value['pause_reason'] not in ('paused_by_user', 'heartbeat_timeout'):
                return dict(_INVALID)
            result['pause_reason'] = value['pause_reason']
        reason = value.get('stop_reason')
        if 'stop_reason' in value:
            if not (state == 'partial' and reason in _PARTIAL_STOPS
                    or state in ('partial', 'succeeded') and reason in _SEARCH_STOPS):
                return dict(_INVALID)
            result['stop_reason'] = reason
        status = value.get('target_status')
        if status is not None:
            from proxy_workbench.base.http_outcomes import TRANSIENT_TARGET_STATUSES
            if type(status) is not int or not (
                    reason == 'RATE_LIMITED' and status == 429
                    or reason == 'TARGET_UNAVAILABLE' and status in TRANSIENT_TARGET_STATUSES):
                return dict(_INVALID)
            result['target_status'] = status
        return result

    def batch(self, job_ids, cursor=None, wait_s=0):
        """One conditional GET for all selected jobs. The first call never waits."""
        if not self.job_batch:
            return {'error': 'disabled'}
        if (type(job_ids) is not list or not 1 <= len(job_ids) <= LIST_LIMIT
                or any(type(job) is not str or not _JOB_ID.fullmatch(job) for job in job_ids)
                or len(set(job_ids)) != len(job_ids)):
            return {'error': 'invalid_jobs'}
        if type(wait_s) not in (int, float) or not 0 <= wait_s <= 15:
            return {'error': 'invalid_wait'}
        if cursor is not None and (type(cursor) is not str or not re.fullmatch('[a-f0-9]{32}', cursor)):
            return {'error': 'invalid_cursor'}
        path = '/v1/jobs/progress?ids=' + ','.join(job_ids)
        return self._read(path, key=True, strict=True, batch=(job_ids, cursor, wait_s if cursor else 0))

    def _event_cursor(self, job_id, seq, state):
        # Bind the verified check kind and current state to this process and job.
        position = f'{seq}.{state}'
        tag = hmac.digest(self._cursor_key, f'{job_id}:{position}'.encode(), 'sha256')
        return position + '.' + tag.hex()

    def events(self, job_id, cursor=None, limit=25):
        if not self.job_events:
            return {'error': 'disabled'}
        if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id):
            return {'error': 'invalid_job'}
        if type(limit) is not int or not 1 <= limit <= 50:
            return {'error': 'invalid_limit'}
        after, state = 0, None
        stream = 'job:' + job_id
        path = f'/v1/jobs/{job_id}/events?limit={limit}'
        if cursor is not None:
            from proxy_workbench.web.api.v1 import encode_cursor
            match = isinstance(cursor, str) and _EVENT_CURSOR.fullmatch(cursor)
            if not match:
                return {'error': 'invalid_cursor'}
            after, state = int(match[1]), match[2]
            if not hmac.compare_digest(cursor, self._event_cursor(job_id, after, state)):
                return {'error': 'invalid_cursor'}
            path += '&cursor=' + encode_cursor(stream, after)
        payload = self._read(path, key=True, stream=stream)
        if isinstance(payload, dict):
            return payload
        try:
            page = _event_page(payload, job_id, after, state, limit)
        except (ValueError, RecursionError):
            return dict(_INVALID)
        if page is None:
            return dict(_INVALID)
        stages, seq, state = page
        return dict(stages=stages, count=seq - after, next_cursor=self._event_cursor(job_id, seq, state))

    def jobs(self, state=None, limit=20):
        """Newest visible job IDs and states from the compact listing, with per-state counts.

        The API lists oldest first and at most LIST_PAGES pages of LIST_PAGE rows are
        read, so ``complete`` is false when newer rows were left unread. Every row is validated, and only
        its ID and state are kept: kinds, profiles, collections, filters, times and
        stream names are dropped. Filtering happens here because the API has none.
        """
        if state is not None and state not in JOB_STATES:
            return {'error': 'invalid_state'}
        if type(limit) is not int or not 1 <= limit <= LIST_LIMIT:
            return {'error': 'invalid_limit'}
        matched = deque(maxlen=limit)
        counts = {}
        seen = set()
        cursor = total = None
        for _ in range(LIST_PAGES):
            path = f'/v1/jobs?compact=true&limit={LIST_PAGE}'
            if cursor is not None:
                path += '&cursor=' + cursor
            value = self._read(path, key=True)
            if 'error' in value:
                return self._project(value, ())
            items, total, cursor = value.get('items'), value.get('total'), value.get('next_cursor')
            if (not isinstance(items, list) or len(items) > LIST_PAGE
                    or type(total) is not int or not 0 <= total <= 2**63 - 1
                    or not (cursor is None or isinstance(cursor, str) and _CURSOR.fullmatch(cursor))
                    or (cursor is not None and not items)):
                return dict(_INVALID)
            for item in items:
                if not isinstance(item, dict):
                    return dict(_INVALID)
                job_id, job_state = item.get('id'), item.get('state')
                if (not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id)
                        or job_state not in JOB_STATES or job_id in seen):
                    return dict(_INVALID)
                seen.add(job_id)
                counts[job_state] = counts.get(job_state, 0) + 1
                if state is None or state == job_state:
                    matched.append({'id': job_id, 'state': job_state})
            if cursor is None:
                break
        # The API lists oldest first; the newest matches come first here.
        return {'items': list(reversed(matched)), 'total': total, 'scanned': len(seen),
                'complete': cursor is None, 'states': counts}


def build_server(monitor):
    from mcp.server import MCPServer
    from mcp.types import ToolAnnotations
    # The SDK normally drops unknown argument names. Reject them before
    # a write so a mistaken request cannot start or cancel the configured run.
    class RunServer(MCPServer):
        async def call_tool(self, name, arguments, context=None):
            if name == 'job_batch' and (not isinstance(arguments, dict)
                    or arguments.keys() - {'job_ids', 'cursor', 'wait_s'}
                    or type(arguments.get('job_ids')) is not list
                    or any(type(job) is not str for job in arguments['job_ids'])
                    or type(arguments.get('wait_s', 0)) not in (int, float)
                    or arguments.get('cursor') is not None and type(arguments['cursor']) is not str):
                from mcp.server.mcpserver.exceptions import ToolError
                raise ToolError('job_batch requires a job_ids list, optional cursor and numeric wait_s')
            if name in ('start_private_search', 'private_matches', 'export_private_matches') and (
                    not isinstance(arguments, dict)
                    or arguments.keys() - {'country', 'limit'} or type(arguments.get('country')) is not str
                    or type(arguments.get('limit', 1)) is not int):
                from mcp.server.mcpserver.exceptions import ToolError
                raise ToolError(name + ' requires country and an optional integer limit')
            if name in ('start_run', 'cancel_run', 'export_run', 'collection_health', 'budget_status') and arguments:
                from mcp.server.mcpserver.exceptions import ToolError
                raise ToolError(name + ' accepts no arguments')
            return await super().call_tool(name, arguments, context)

    server_type = RunServer if (getattr(monitor, 'allow_run', False)
                                or getattr(monitor, 'budget_tool', False)
                                or getattr(monitor, 'job_batch', False)
                                or getattr(monitor, 'allow_matches', False)
                                or getattr(monitor, 'export_matches', False)
                                or getattr(monitor, 'collection_health', False)) else MCPServer
    # Clients show the address next to the name of the server. An older SDK has no place for it.
    about = {'website_url': PROJECT_URL} if 'website_url' in signature(server_type.__init__).parameters else {}
    server = server_type('Proxy Workbench status', version=PRODUCT_VERSION, **about)
    policy = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

    @server.tool(annotations=policy)
    def pool_status() -> dict:
        """Return the number of available matches in the local publication."""
        return monitor.pool()

    @server.tool(annotations=policy)
    def gateway_status() -> dict:
        """Return aggregate local gateway counters without client or proxy addresses."""
        return monitor.gateway()

    @server.tool(annotations=policy)
    def job_status(job_id: str) -> dict:
        """Read counters for a known job using the operator's scoped jobs.read key."""
        return monitor.job(job_id)

    @server.tool(annotations=policy)
    def job_list(state: str | None = None, limit: int = 20) -> dict:
        """List up to 50 newest visible job IDs and states, optionally one state, with per-state counts.

        Uses the operator's scoped jobs.read key. States: created, queued, running, paused,
        succeeded, partial, failed, cancelled, timed_out. No job parameters are returned.
        """
        return monitor.jobs(state, limit)

    if getattr(monitor, 'budget_tool', False):
        @server.tool(annotations=policy)
        def budget_status() -> dict:
            """Read remaining monitor requests and body bytes, next slot release and limits blocking reads.
            No API call or quota charge. Outstanding reservations are already deducted.
            """
            return monitor.budget_status()

    if getattr(monitor, 'allow_run', False):
        @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                                idempotentHint=True, openWorldHint=True))
        def start_run() -> dict:
            """Submit the fixed operator-approved run. Uses existing members only. May start network checks.
            Calling again reuses the same operation ID. Use job_status for subsequent progress and ETA.
            """
            return monitor.start_run()

    if getattr(monitor, 'allow_cancel', False):
        @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                                                idempotentHint=True, openWorldHint=False))
        def cancel_run() -> dict:
            """Cancel only the approved run previously returned by start_run. Keeps existing observations."""
            return monitor.cancel_run()

    if getattr(monitor, 'allow_export', False):
        @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                                idempotentHint=False, openWorldHint=False))
        def export_run() -> dict:
            """Save the approved successful run to the operator's new local file. Return counts only."""
            return monitor.export_run()

    if getattr(monitor, 'job_summary', False):
        @server.tool(annotations=policy)
        def job_summary(job_id: str) -> dict:
            """Read one check queue's progress, ranked item issues and reported stop reason, when known."""
            return monitor.summary(job_id)

    if getattr(monitor, 'job_batch', False):
        @server.tool(annotations=policy)
        def job_batch(job_ids: list[str], cursor: str | None = None, wait_s: float = 0) -> dict:
            """Read queue progress for 1–50 distinct job IDs. Pass next_cursor with the same ordered IDs
            and wait_s up to 15 to wait for changes. Keep your prior snapshot when changed is false.
            """
            return monitor.batch(job_ids, cursor, wait_s)

    if getattr(monitor, 'job_events', False):
        @server.tool(annotations=policy)
        def job_events(job_id: str, cursor: str | None = None, limit: int = 25) -> dict:
            """Read up to 50 committed check events grouped by job state. Resume with next_cursor."""
            return monitor.events(job_id, cursor, limit)

    if getattr(monitor, 'allow_private_search', False):
        @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                                idempotentHint=True, openWorldHint=True))
        def start_private_search(country: str, limit: int = 1) -> dict:
            """Check and confirm 1–20 owned members in one approved country. Reserves quota per call.
            Poll job_status with the returned ID. Use private_matches or export_private_matches on success.
            """
            return monitor.start_private_search(country, limit)

    if getattr(monitor, 'allow_matches', False):
        @server.tool(annotations=policy)
        def private_matches(country: str, limit: int = 1) -> dict:
            """Read fresh owned proxies by endpoint country (e.g. DE) from one approved search. Limit 1–20."""
            return monitor.private_matches(country, limit)

    if getattr(monitor, 'export_matches', False):
        @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                                idempotentHint=False, openWorldHint=False))
        def export_private_matches(country: str, limit: int = 1) -> dict:
            """Save exactly 1–20 fresh owned proxies from one approved search by endpoint country.
            Enforces local robots rules before export. Returns counts only. No file on shortfall.
            """
            return monitor.export_private_matches(country, limit)

    if getattr(monitor, 'country_status', False):
        @server.tool(annotations=policy)
        def country_status(country: str, minimum: int = 1) -> dict:
            """Count fresh matches for one two-letter endpoint country and report any shortfall. No addresses."""
            return monitor.country(country, minimum)

    if getattr(monitor, 'collection_health', False):
        @server.tool(annotations=policy)
        def collection_health() -> dict:
            """Read the fixed private collection's published shortfall and recommended review deadline.

            Optional success rate refers to the independently selected completed job only.
            No identifiers, addresses, settings or automatic checks.
            """
            return monitor.health()

    if getattr(monitor, 'queue_status', False):
        @server.tool(annotations=policy)
        def queue_status() -> dict:
            """Read service-wide queue occupancy. Paused jobs occupy slots. No IDs are returned."""
            return monitor.queue()

    if getattr(monitor, 'group_metrics_port', None) is not None:
        @server.tool(annotations=policy)
        def group_dashboard() -> dict:
            """Read pseudonymous group counts and byte budgets. Null readings are unknown."""
            return monitor.group_dashboard()

    return server


def _parser():
    parser = argparse.ArgumentParser(prog='proxy-workbench mcp-status', description=__doc__, allow_abbrev=False)
    parser.add_argument('--api-port', type=int, default=8765)
    parser.add_argument('--gateway-port', type=int, default=8899)
    parser.add_argument('--group-metrics-port', type=int, help='enable group_dashboard for this local metrics port')
    parser.add_argument('--job-summary', action='store_true',
                        help='enable job_summary for a scoped local API key with jobs.read')
    parser.add_argument('--job-events', action='store_true',
                        help='enable job_events for a scoped local API key with jobs.read')
    parser.add_argument('--job-batch', action='store_true',
                        help='enable job_batch for a scoped local API key with jobs.read')
    parser.add_argument('--queue-status', action='store_true',
                        help='enable queue_status for a local API key with read.status')
    parser.add_argument('--country-status', action='store_true',
                        help='enable country_status for a scoped local API key with read.results')
    parser.add_argument('--allow-private-search', action='store_true',
                        help='check and confirm private members by country under a shared budget and site policy')
    parser.add_argument('--allow-matches', action='store_true', help='enable read-only private_matches')
    parser.add_argument('--match-job', help='approved private_find job ID')
    parser.add_argument('--match-collection', help='approved private collection ID')
    parser.add_argument('--match-countries', help='allowed endpoint countries, e.g. DE,NL')
    parser.add_argument('--match-export-file', help='enable export_private_matches to one new absolute JSON file')
    parser.add_argument('--match-robots-data', help='absolute local API data directory for export policy checks')
    parser.add_argument('--collection-health', action='store_true', help='enable fixed read-only collection_health')
    parser.add_argument('--health-collection', help='approved private collection ID')
    parser.add_argument('--health-profile', help='approved saved profile ID')
    parser.add_argument('--health-revision', type=int, help='approved positive profile revision')
    parser.add_argument('--health-minimum', type=int, help='minimum fresh published results')
    parser.add_argument('--health-max-age', type=int, help='maximum age in seconds, 1 through 2592000')
    parser.add_argument('--health-job', help='optional approved job ID for success rate (jobs.read)')
    parser.add_argument('--allow-run', action='store_true', help='enable one fixed start_run operation')
    parser.add_argument('--run-collection', help='existing collection ID for a run or private search')
    parser.add_argument('--run-profile', help='saved profile ID for a run or private search')
    parser.add_argument('--run-revision', type=int, help='approved positive profile revision')
    parser.add_argument('--run-id', help='nonsecret operation label, reused for identical submissions')
    parser.add_argument('--run-robots', action='store_true',
                        help='require local API approval against mcp-robots.json before queuing the fixed run')
    parser.add_argument('--allow-cancel', action='store_true',
                        help='enable cancel_run only for this approved run with jobs.control')
    parser.add_argument('--allow-export', action='store_true', help='enable export_run for this approved run')
    parser.add_argument('--export-file', help='new local JSON file for export_run, absolute path')
    parser.add_argument('--per-minute', type=int, help='requests per rolling minute (default 30)')
    parser.add_argument('--max-bytes', type=int, help='total response body bytes (default 8000000)')
    parser.add_argument('--budget-tool', action='store_true',
                        help='enable read-only budget_status for this monitor without using quota')
    budget = parser.add_mutually_exclusive_group()
    budget.add_argument('--init-budget', metavar='FILE', help='create a new local agent budget and exit')
    budget.add_argument('--budget-file', help='share limits and usage through an existing absolute file')
    budget.add_argument('--budget-status', metavar='FILE', help='show the current shared limits and remaining quota')
    return parser


def main(argv=None):
    parser = _parser()
    options = vars(parser.parse_args(argv))
    initial = options.pop('init_budget')
    status = options.pop('budget_status')
    try:
        if status is not None:
            current = mcp_budget.Budget(status, options['per_minute'], options['max_bytes'])
            print(json.dumps(current.status()))
            return 0
        if initial is not None:
            mcp_budget.initialize(initial, options['per_minute'], options['max_bytes'])
            return 0
        monitor = Monitor(**options)
    except mcp_budget.BudgetUnavailable:
        parser.error('cannot read the current monitor budget')
    except ValueError as exc:
        parser.error(str(exc))
    try:
        server = build_server(monitor)
    except ImportError:
        print('Install the optional proxy-workbench[mcp] dependencies first.', file=sys.stderr)
        return 2
    server.run(transport='stdio')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
