"""Offline robots.txt approval for fixed runs, private searches and exports."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

import httpx

from proxy_workbench.base.paths import snapshot_time_ns
from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base import branding, route_policy
from proxy_workbench.sites import web_bot_auth
from proxy_workbench.base.local_files import local_path


_LIMIT = 128 * 1024
# A full disk must not let the next queued job retry a refused site.
_UNSAVED_STOPS = set()
_PATH = re.compile(r'/[A-Za-z0-9._~/-]*')
_PATTERN = re.compile(r'/[A-Za-z0-9._~/*-]*\$?')
_INVALID_TEXT = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]')


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_nlink, info.st_size, info.st_mtime_ns, snapshot_time_ns(info)


def _policy(data):
    path = local_path(Path(data) / 'mcp-robots.json')
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
            or getattr(before, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not 0 < before.st_size <= _LIMIT or not 0 <= time.time() - before.st_mtime <= 86400):
        raise ValueError
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        if not os.path.samestat(before, os.fstat(stream.fileno())):
            raise ValueError
        raw = stream.read(_LIMIT + 1)
        if (len(raw) != before.st_size or _stamp(path.lstat()) != _stamp(before)
                or _stamp(os.fstat(stream.fileno())) != _stamp(before)):
            raise ValueError
    policy = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    scope = {'collection_id', 'profile_id', 'profile_revision'}
    if type(policy) is not dict or set(policy) not in (scope | {'origin', 'robots_txt'}, scope | {'origins'}):
        raise ValueError
    return policy, hashlib.sha256(raw).hexdigest()


def _rules(text):
    """Reject unsupported policy even in a group for a different agent."""
    if type(text) is not str or _INVALID_TEXT.search(text):
        raise ValueError
    agent = branding.PRODUCT_ID.lower()
    groups = {agent: [], '*': []}
    agents = set()
    started = False
    for line in text.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        line = line.partition('#')[0].strip(' \t')
        if not line:
            continue
        name, sep, value = line.partition(':')
        name, value = name.rstrip(' \t').lower(), value.strip(' \t')
        if not sep or not line.isascii():
            raise ValueError
        if name == 'user-agent':
            if not re.fullmatch(r'[A-Za-z_-]+|\*', value):
                raise ValueError
            if started:
                agents.clear()
                started = False
            agents.add(value.lower())
        elif agents and name in ('allow', 'disallow'):
            if not (name == 'disallow' and not value) and ('**' in value or not _PATTERN.fullmatch(value)):
                raise ValueError
            started = True
            for key in groups:
                if key in agents:
                    groups[key].append((value, name == 'allow'))
        else:
            raise ValueError
    selected = groups[agent] or groups['*']
    if not started or not selected:
        raise ValueError
    return selected


def _matches(path, pattern):
    """Match literal pieces in order without backtracking across wildcards."""
    exact = pattern.endswith('$')
    body = pattern.removesuffix('$')
    if '*' not in body:
        return path == body if exact else path.startswith(body)
    first, *pieces = body.split('*')
    if not path.startswith(first):
        return False
    start, end = len(first), len(path)
    if exact:
        # Reserve the final occurrence, even when the suffix occurs earlier too.
        last = pieces.pop()
        end -= len(last)
        if end < start or not path.endswith(last):
            return False
    for piece in pieces:
        index = path.find(piece, start, end)
        if index < 0:
            return False
        start = index + len(piece)
    return True


def _permitted(path, rules, *, require_allow=False):
    matches = [(pattern, allow) for pattern, allow in rules if pattern and _matches(path, pattern)]
    if not matches:
        return not require_allow
    # Never let counting or ignoring operators turn a denial into approval.
    # Preserve the old Allow tie only for identical literal prefixes.
    for length in (len, lambda p: len(p) - p.count('*') - p.count('$')):
        longest = max(length(pattern) for pattern, _ in matches)
        winners = [(pattern, allow) for pattern, allow in matches if length(pattern) == longest]
        if all(allow for _, allow in winners):
            continue
        if not any(allow for _, allow in winners) or any('*' in p or '$' in p for p, _ in winners):
            return False
    return True


def _check_targets(config, origin, rules):
    # The original single-origin policy permits paths without a matching rule.
    _check_sites(config, {origin: rules}, require_allow=False)


def _check_sites(config, sites, *, require_allow):
    from proxy_workbench.proxies.checks.engine import SAFE_TARGET_HEADERS

    if (type(config) is not dict or type(config.get('targets')) is not list or not 1 <= len(config['targets']) <= 40
            or config.get('speedtest') or config.get('anonymity')
            or type(config.get('reputation', {})) is not dict or config.get('reputation', {}).get('dnsbl_enabled')):
        raise ValueError
    profile = config.get('request_profile', branding.DEFAULT_REQUEST_PROFILE)
    used = set()
    for target in config['targets']:
        if type(target) is not dict or type(target.get('headers')) is not dict:
            raise ValueError
        if any(name.lower() not in SAFE_TARGET_HEADERS for name in target['headers']):
            raise ValueError
        headers = branding.merge_headers(profile, target['headers'])
        if headers.get('User-Agent') != f'{branding.PRODUCT_ID}/{branding.PRODUCT_VERSION}':
            raise ValueError
        origin = 'https://' + web_bot_auth._parts(target.get('url')).netloc
        if origin not in sites:
            raise ValueError
        url = web_bot_auth._target(target.get('method'), target['url'], origin)
        path = url[len(origin):]
        if not _PATH.fullmatch(path) or str(httpx.URL(url)) != url:
            raise ValueError
        if not _permitted(path, sites[origin], require_allow=require_allow):
            raise ValueError
        used.add(origin)
    if used != sites.keys():
        raise ValueError


def require(data, collection, profile_id, revision, config):
    """Validate every URL. Only the new origins format adds a digest to job scope."""
    try:
        policy, digest = _policy(data)
        if (policy['collection_id'] != collection or policy['profile_id'] != profile_id
                or type(policy['profile_revision']) is not int or policy['profile_revision'] != revision):
            raise ValueError
        if 'origins' not in policy:
            origin = web_bot_auth._origin(policy['origin'])
            _check_targets(config, origin, _rules(policy['robots_txt']))
            return None
        origins = policy['origins']
        if type(origins) is not dict or not 1 <= len(origins) <= 40:
            raise ValueError
        sites = {}
        for origin, text in origins.items():
            if web_bot_auth._origin(origin) != origin:
                raise ValueError
            sites[origin] = _rules(text)
        _check_sites(config, sites, require_allow=True)
        return digest
    except (OSError, ValueError, TypeError, RecursionError, httpx.InvalidURL):
        raise apiv1.ApiError('E_VALIDATION_FIELD', status=412,
                             details={'field': 'require_robots', 'reason': 'robots_refused'}) from None


def permits_export(data, snapshot):
    """Check current explicit allows against the same saved profile as the authorized API read."""
    from contextlib import closing
    import sqlite3
    from proxy_workbench.base.storage import db
    from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
    from proxy_workbench.proxies.checks import engine as proxytool

    try:
        path = local_path(data / db.DB_FILENAME)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return False
        # The public profile endpoint omits targets. Never open a writable Workbench
        # or use the database to retrieve addresses in place of an authorized API read.
        with closing(db.connect(path, read_only=True)) as conn:
            conn.execute('BEGIN')
            wb = proxytool.Workbench(data, conn=conn)
            job = wb.jobs().job(snapshot['id'])
            if (job.profile_id in ('', 'unprofiled') or job.state != 'succeeded'
                    or any(snapshot.get(k) != v for k, v in job.to_json().items())):
                return False
            profile, revision, config = jobrunner.resolve_profile(wb, job.profile_id, job.profile_revision, active=True)
            if ((profile, revision) != (job.profile_id, job.profile_revision)
                    or jobrunner._sample_profile_digest(config) != job.scope.profile_digest):
                return False
        # Only the multi-origin format requires an explicit Allow for every path.
        return require(data, job.collection_id, profile, revision, config) is not None
    except (OSError, sqlite3.Error, db.DbError, jobs.JobError, apiv1.ApiError,
            ValueError, TypeError, RecursionError, AttributeError, KeyError, OverflowError):
        return False


def require_search(data, collection, profile, revision, config, *, expected=None):
    """One HTTP measurement plus a confirmation, with a current explicit Allow."""
    digest = require(data, collection, profile, revision, config)
    try:
        # A site refusal applies across jobs, restarts and agent identities.
        # Only the owner can clear this stop after reviewing permission.
        if Path(data).resolve() in _UNSAVED_STOPS:
            raise ValueError
        try:
            (Path(data) / 'mcp-robots.blocked').lstat()
        except FileNotFoundError:
            pass
        else:
            raise ValueError
        statuses = config['targets'][0]['statuses']
        if (not digest or expected is not None and digest != expected
                or config.get('confirm_passed') is not True
                or type(config.get('attempts')) is not int or config['attempts'] != 1
                or len(config['targets']) != 1 or type(statuses) is not list or not statuses
                or not all(type(n) is int and 200 <= n < 300 for n in statuses)):
            raise ValueError
        return digest
    except (OSError, ValueError, TypeError, KeyError):
        raise apiv1.ApiError('E_VALIDATION_FIELD', status=412,
                             details={'field': 'require_robots', 'reason': 'robots_refused'}) from None


class SearchGuard:
    """Check policy after pacing, immediately before each HTTP attempt."""

    def __init__(self, data, job, config):
        self.data, self.job, self.config = data, job, config
        self.refused = False

    def before_request(self, rate):
        job = self.job
        try:
            require_search(self.data, job.collection_id, job.profile_id, job.profile_revision, self.config,
                           expected=job.scope.filters['robots_digest'])
        except apiv1.ApiError:
            self.stop(rate)

    def stop(self, rate, *, site=False):
        self.refused = True
        try:
            if site:
                # Create only a marker, never follow or replace an existing entry.
                path = Path(self.data) / 'mcp-robots.blocked'
                os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except OSError:
            _UNSAVED_STOPS.add(Path(self.data).resolve())
        rate.backoff = dict(stop_reason='stopped')
        rate.control.pause()
        rate.check()
