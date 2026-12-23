"""Read Fresh exports and revision-pinned collections with their recorded evidence."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
import re
from types import SimpleNamespace
from typing import NamedTuple
from urllib.parse import urlsplit

from proxy_workbench.base import admission as core
from proxy_workbench.proxies.checks.geography import geo
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base.storage.backup_guard import contains_credential
from .selection import BrokerError, _HTTP_LEVELS, _TYPES, _number, _valid_metadata
from proxy_workbench.base.route_policy import unique_fields


_FIELDS = {'proxy', 'country', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability'}


class _Evidence(NamedTuple):
    protocols: tuple[str, ...] = ()
    working: bool = False
    counts: tuple[int, int] | None = None
    events: tuple[tuple[bool, float], ...] = ()
    tls_routes: tuple[str, ...] = ()
    judge: tuple[str, str] | tuple[str, str, str] | None = None


def _valid_scope(identifier, revision):
    return (type(identifier) is str and re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', identifier)
            and not contains_credential(identifier) and type(revision) is int and 1 <= revision < 2**31)


@dataclass(frozen=True, slots=True, repr=False)
class PrivateCollection:
    """One explicit, revision-pinned source of saved Workbench results."""

    data: str | os.PathLike
    collection: str
    collection_revision: int
    profile: str
    profile_revision: int

    def __post_init__(self):
        if (not _valid_scope(self.collection, self.collection_revision)
                or not _valid_scope(self.profile, self.profile_revision) or self.profile == 'unprofiled'):
            raise BrokerError('invalid_scope')
        # A trusted legacy program may change its working directory before find().
        from proxy_workbench.base.local_arguments import Refusal, _local
        try:
            object.__setattr__(self, 'data', _local(os.fspath(self.data)))
        except (OSError, ValueError, TypeError, AttributeError, Refusal):
            raise BrokerError('invalid_database') from None


def _check_source(file, source, confirm_owner):
    if (file is None) == (source is None) or source is not None and type(source) is not PrivateCollection:
        raise BrokerError('invalid_source')
    if source is not None and confirm_owner is not True:
        raise BrokerError('owner_confirmation_required')


def _check_post(post, source, verify_ssl, *, cli=False):
    if (type(post) is not bool or post and (type(source) is not PrivateCollection or type(verify_ssl) is not bool
                                          or not re.fullmatch('[0-9a-f]{20}', source.profile))):
        raise BrokerError('invalid_arguments' if cli else 'unsupported_mode')


def _saved_post(conn, identity, config, at, scheme='http'):
    from .post import PostEvidence
    try:
        return PostEvidence(conn, identity, config, at, secure=scheme == 'https')
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise BrokerError('invalid_arguments' if scheme == 'https' else 'unsupported_mode') from None


def _profile_matches(profile, config):
    """A CLI scan identifies the whole immutable configuration by its content digest."""
    if not re.fullmatch('[0-9a-f]{20}', profile):
        return True
    return profile == hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:20]


def _saved_judge(profile, config, level_db=None):
    config_anon = config.get('anonymity')
    if type(config_anon) is not dict or type(config_anon.get('judge_url')) is not str:
        return None
    if not _profile_matches(profile, config):
        return None
    url = config_anon['judge_url']
    if level_db is not None:
        from .history import scan_profile
        # Only the content-addressed scan profile binds the stored echo to
        # this URL. A CONNECT echo says nothing about a plain HTTP request.
        if not url.lower().startswith('http://') or not scan_profile(level_db, profile, config):
            return None
    return hashlib.sha256(url.encode()).hexdigest(), level_db


def _judge_evidence(row, judge):
    """Retain only opaque bindings and an explicitly requested HTTP classification."""
    from proxy_workbench.proxies.checks import anonymity
    from proxy_workbench.reports import check_evidence, check_explanation
    from .queue import time

    judge, level_db = judge
    echo = row.get('anonymity')
    if (type(echo) is not dict or row.get('check_passed') is not True or row.get('aborted', False) is not False
            or echo.get('level') not in anonymity.LEVELS or echo.get('judge_verified', True) is not True
            or echo.get('confirmed', True) is not True or echo.get('error_code') is not None
            or not _number(echo.get('checked_at'))
            or not row['checked_at'] <= echo['checked_at'] <= time.time() < row['valid_until']):
        return None
    obs = echo.get('observation')
    if (type(obs) is not dict or obs.get('baseline') is not True
            or type(obs.get('status')) is not int or not 200 <= obs['status'] < 300
            or type(obs.get('bytes')) is not int or not 0 < obs['bytes'] <= anonymity.MAX_JUDGE_BYTES):
        return None
    verdict = check_evidence._analyze_anonymity(row, 'result_row', check_explanation._known_codes(), 'en', set())
    if not verdict['confirmed']:
        return None
    if level_db is not None:
        from .history import observation_digest
        # The real scanner saves baseline, signals and exit_ip, not a
        # separate confirmed flag. A flag alone cannot substitute for an IP.
        if (echo.keys() - {'level', 'signals', 'exit_ip', 'checked_at', 'ms', 'observation',
                           'judge_verified', 'confirmed', 'code', 'error', 'error_code'}
                or not verdict['exit_ip_recorded'] or row.get('exit_ip', echo['exit_ip']) != echo['exit_ip']
                or obs.keys() != {'baseline', 'bytes', 'status'}
                or echo['level'] == 'transparent' and echo['signals'] != ['real_ip']):
            return None
        digest = observation_digest(level_db, row, measured_at=echo['checked_at'], now=time.time())
        return (judge, digest, _HTTP_LEVELS[echo['level']]) if digest else None
    # Bind the launch snapshot and every page to the observation as well as the URL.
    return judge, hashlib.sha256(json.dumps(echo, sort_keys=True).encode()).hexdigest()


def _checked_types(row, targets):
    """Project one admitted GET measurement to legacy protocol names, never endpoint aliases."""
    from proxy_workbench.proxies.checks import wire_report

    scheme = row['proxy'].partition(':')[0]
    samples, outcomes = row.get('samples'), row.get('probe_targets')
    if (scheme not in ('http', 'socks5') or type(samples) is not list
            or type(outcomes) is not list or len(outcomes) != len(targets)):
        return ()
    found = set()
    for sample in samples:
        if (type(sample) is not dict or sample.get('ok') is not True
                or sample.get('method') != 'GET' or sample.get('headers_sent') is not True
                or type(sample.get('status')) is not int or sample['status'] != 200
                or sample.get('error') or sample.get('error_code') or sample.get('proxy_status') is not None
                or sample.get('budget_limited')):
            continue
        index = sample.get('target')
        if type(index) is not int or not 0 <= index < len(targets):
            continue
        target, outcome = targets[index], outcomes[index]
        if (type(target) is not dict or target.get('method', 'GET') != 'GET'
                or type(outcome) is not dict or outcome.get('ok') is not True
                or type(outcome.get('url')) is not str or outcome['url'] != target.get('url')):
            continue
        try:
            url = urlsplit(outcome['url'])
            if not url.hostname or url.username is not None or url.port == 0:
                continue
        except ValueError:
            continue
        if url.scheme not in ('http', 'https'):
            continue
        wire = wire_report.clean(sample.get('wire'), scheme, url.scheme)
        if scheme == 'socks5':
            if wire.get('selection') == [5, 0] and wire.get('reply') == [5, 0]:
                found.add('SOCKS5')
        elif url.scheme == 'http' and 'wire' not in sample:
            found.add('HTTP')
        elif wire.get('status') == 200:
            found.add('HTTPS')
    return tuple(sorted(found))


def _tls_routes(row, targets, samples):
    """Require the actual verified service session for every HTTPS attempt."""
    from proxy_workbench.proxies.checks import wire_report

    def safe(item):
        return (item.get('tls_verified', True) is True and item.get('verify_ssl', True) is True
                and item.get('insecure', False) is False and item.get('budget_limited', False) is False
                and all(item.get(k) is None for k in ('error', 'error_code', 'code', 'error_stage',
                                                     'proxy_status', 'socks5_rep')))

    if not safe(row) or row.get('check_passed') is not True or row.get('aborted', False) is not False:
        return ()
    scheme = row['proxy'].partition(':')[0]
    groups = [[] for _ in targets]
    for sample in samples:
        index = sample.get('target')
        if type(index) is not int or not 0 <= index < len(targets):
            return ()
        groups[index].append(sample)
    routes = []
    for target, outcome, attempts in zip(targets, row['probe_targets'], groups):
        if type(target) is not dict or type(target.get('url')) is not str:
            return ()
        url = target['url']
        if url.lower().startswith('http://'):
            continue
        if not url.lower().startswith('https://'):
            return ()
        if (not attempts or target.get('method', 'GET') != 'GET' or not safe(target)
                or type(outcome) is not dict or outcome.get('url') != url or not safe(outcome)
                or outcome.get('ok') is not True or outcome.get('skipped') is not False
                or type(outcome.get('status')) is not int or outcome['status'] != 200
                or any(type(outcome.get(k)) is not int or outcome[k] != len(attempts)
                       for k in ('attempts', 'successes', 'http_responses'))):
            return ()
        binding = wire_report.tls_binding(row['proxy'], url)
        for number, sample in enumerate(attempts, 1):
            if (not safe(sample) or sample.get('tls_verified') is not True or sample.get('tls_binding') != binding
                    or type(sample.get('attempt')) is not int or sample['attempt'] != number
                    or sample.get('method') != 'GET' or sample.get('headers_sent') is not True
                    or sample.get('ok') is not True or sample.get('outcome') != 'passed'
                    or type(sample.get('status')) is not int or sample['status'] != 200):
                return ()
            wire = wire_report.clean(sample.get('wire'), scheme, 'https')
            if wire != sample.get('wire'):
                return ()
            if scheme == 'http' and wire.get('status') != 200:
                return ()
            if scheme == 'socks5' and (wire.get('selection') != [5, 0] or wire.get('reply') != [5, 0]):
                return ()
        routes.append(binding)
    return tuple(routes)


def _evidence(row, targets, judge=None, screen=None, post=None):
    """Project only protocols, counts, timings and route bindings from this admitted row."""
    from proxy_workbench.proxies.checks import profiles

    working = row.get('is_working') is True and row.get('evidence') == 'transfer_ok' and not row.get('aborted')
    post_digest = None
    if post is not None:
        post_digest = post.bind(row) if working else None
        if not post_digest:
            return _Evidence()
        # An HTTP proxy with a verified CONNECT to the service proves
        # HTTPS for this exact POST, independently of any GET.
        scheme = row['proxy'].partition(':')[0]
        protocols = ('HTTPS' if post.secure and scheme == 'http' else scheme.upper(),)
    else:
        protocols = _checked_types(row, targets) if working else ()
    requests, successes = row.get('requests'), row.get('successes')
    if (type(requests) is not int or type(successes) is not int
            or not 0 < successes <= requests <= profiles.MAX_TARGETS * profiles.MAX_ATTEMPTS):
        return _Evidence(protocols, working)
    samples = row.get('samples')
    counts = requests, requests - successes
    if samples is None:
        return _Evidence(protocols, working, counts)
    if (type(samples) is not list or len(samples) != requests
            or any(type(s) is not dict or type(s.get('ok')) is not bool for s in samples)
            or sum(s['ok'] for s in samples) != successes):
        return _Evidence(protocols, working)
    events = tuple((s['ok'], s['ms'] / 1000) for s in samples if _number(s.get('ms')))
    if post_digest:
        routes = (samples[0]['tls_binding'],) if post.secure else ()
    else:
        routes = _tls_routes(row, targets, samples) if 'HTTPS' in protocols or 'SOCKS5' in protocols else ()
    echo = _judge_evidence(row, judge) if judge and protocols else None
    evidence = _Evidence(protocols, working, counts, events, routes, echo)
    # Preserve the six-field fingerprint of existing q1 cursors without this filter.
    if post_digest or screen is not None and protocols:
        extra = (*evidence, screen.bind(row) if screen is not None else None)
        return (*extra, post_digest) if post_digest else extra
    return evidence


def _proxy(uri, country, checked, until, latency=None, evidence=_Evidence()):
    from .queue import Geo, Proxy

    if (type(uri) is not str or not uri.isascii() or '@' in uri or '%' in uri or contains_credential(uri)
            or not _valid_metadata(country, checked, until, latency)):
        raise ValueError
    entry = personal.parse_entry(uri)
    endpoint = entry.endpoint
    if (entry.username is not None or entry.password is not None or uri != endpoint.canonical
            or endpoint.scheme.upper() not in _TYPES):
        raise ValueError
    info = geo.country(country)
    return Proxy(endpoint.host, endpoint.port, endpoint.scheme, Geo(country, info.name_en if info else None),
                 None if latency is None else latency / 1000, checked,
                 min(until, checked + core.DEFAULT_MAX_AGE_SECONDS), *evidence)


def _read(file):
    from .queue import _read_bytes

    raw = _read_bytes(file)
    try:
        rows = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if type(rows) is not list or len(rows) > personal.MAX_ROWS:
            raise ValueError
        result = []
        for row in rows:
            if type(row) is not dict or row.keys() != _FIELDS:
                raise ValueError
            proxy = _proxy(row['proxy'], row['country'], row['checked_at'], row['valid_until'], row['latency_ms'])
            quality = row['min_target_reliability']
            if quality is not None and (not _number(quality) or quality > 1):
                raise ValueError
            if quality:
                result.append(proxy)
        return raw, result
    except (ValueError, TypeError, RecursionError, personal.PersonalError):
        raise BrokerError('invalid_results') from None


@contextmanager
def _database(directory):
    from proxy_workbench.base.storage import db
    from proxy_workbench.proxies.checks import engine as proxytool
    from proxy_workbench.base.local_arguments import _local
    try:
        data = _local(os.fspath(directory)).resolve()
        path = data / db.DB_FILENAME
        if path.is_symlink() or not path.is_file():
            raise BrokerError('invalid_database')
        with closing(db.connect(path, read_only=True)) as conn:
            yield proxytool.Workbench(data, conn=conn)
    except BrokerError:
        raise
    except Exception:
        # Even a profile validation error can include private targets or paths.
        raise BrokerError('invalid_database') from None


def _scopes(data):
    with _database(data) as wb:
        wb.conn.execute('BEGIN')
        collections = wb.conn.execute("SELECT id, revision FROM collections WHERE kind='private' "
                                      "AND archived_at IS NULL ORDER BY id")
        profiles = wb.conn.execute("SELECT id, revision FROM profiles WHERE archived_at IS NULL ORDER BY id")
        choices = [(key.removesuffix(f'@{rev}'), rev) for key, rev in profiles]
        return dict(collections=[dict(id=key, revision=rev) for key, rev in collections if _valid_scope(key, rev)],
                    profiles=[dict(id=key, revision=rev) for key, rev in choices
                              if key != 'unprofiled' and _valid_scope(key, rev)])


class _RevisionGuard:
    """Use quick-find's poll hook inside its read transaction, before candidate lookup."""

    def __init__(self, revision, *, require_judge=False, dnsbl=None, levels=None, post=False):
        self.revision = revision
        self.require_judge = require_judge
        self.levels = levels
        self.judge = None
        self.dnsbl = dnsbl
        self.screen = None
        self.require_post = post
        self.post = None

    def unchanged(self, wb, identity, policy=None, minimum=None, geo=None, denylist=None, *_):
        row = wb.conn.execute('SELECT revision FROM collections WHERE id=?', (identity.collection_id,)).fetchone()
        if not row or row[0] != self.revision:
            raise BrokerError('collection_revision_changed')
        if self.require_judge or self.dnsbl or self.require_post:
            # Resolve the saved filters in the same read transaction.
            from proxy_workbench.proxies.jobs import runner as jobrunner
            profile, _, config = jobrunner.resolve_profile(wb, identity.profile_id, identity.profile_revision,
                                                           active=True)
            if self.require_judge:
                self.judge = _saved_judge(profile, config, wb.conn if self.levels else None)
            if self.require_post:
                self.post = _saved_post(wb.conn, identity, config, wb.clock(), self.require_post)
            if self.dnsbl and _profile_matches(profile, config):
                from .dnsbl import Screen
                self.screen = Screen(wb.conn, config.get('reputation'), self.dnsbl, denylist)
        return False  # Always re-evaluate membership, policy, access and freshness.


def _read_source(file, source, *, evidence=False, require_judge=False, dnsbl=None, levels=None, post=False):
    if source is None:
        return _read(file)
    from proxy_workbench.proxies.jobs import store as jobs
    from proxy_workbench.proxies.results import quick_find
    args = SimpleNamespace(collection=source.collection, profile=source.profile,
                           profile_revision=source.profile_revision, protocol='all', want=personal.MAX_ROWS)
    with _database(source.data) as wb:
        try:
            guard = _RevisionGuard(source.collection_revision, require_judge=require_judge,
                                   dnsbl=dnsbl, levels=levels, post=post)
            result = quick_find.cached(wb, args, (), cap=5000, poll=guard, include_latency=True,
                                       type_evidence=(lambda row, targets: _evidence(
                                           row, targets, guard.judge, guard.screen, guard.post))
                                       if evidence else None)
        except (quick_find.Refusal, jobs.Validation):
            raise BrokerError('scope_unavailable') from None
        items = [item for item in result['items'] if item['proxy'].partition(':')[0].upper() in _TYPES]
        rows = [_proxy(item['proxy'], item['country'], item['checked_at'], item['valid_until'],
                       item.get('latency_ms'), item.get('checked_types', _Evidence())) for item in items]
        # Bind pages to this database and the entire ordered selection, even outside the page.
        info = wb.db_path.stat()
        scope = [str(wb.db_path), info.st_dev, info.st_ino, source.collection, source.collection_revision,
                 source.profile, source.profile_revision, items]
        return json.dumps(scope, sort_keys=True, allow_nan=False).encode(), rows


class _CollectionView:
    """One read transaction. Use quick-find admission on short canonical ranges."""

    def __init__(self, wb, source):
        from proxy_workbench.proxies.jobs import store as jobs
        from proxy_workbench.proxies.checks import engine as proxytool
        from proxy_workbench.proxies.results import quick_find

        self.wb = wb
        self.args = SimpleNamespace(collection=source.collection, profile=source.profile,
                                    profile_revision=source.profile_revision, protocol='all')
        wb.conn.execute('BEGIN')
        try:
            _, _, config, _, self.minimum = quick_find._search_profile(wb, self.args)
            self.identity = core.Scope(source.collection, source.profile, source.profile_revision,
                                       proxytool.snapshot_network(config))
            _RevisionGuard(source.collection_revision).unchanged(wb, self.identity)
            self.policy, self.denylist = quick_find._policy(wb, config, self.minimum)
        except (quick_find.Refusal, jobs.Validation):
            raise BrokerError('scope_unavailable') from None
        self.at = wb.clock()
        self.targets = config['targets']
        self.config = config
        self.post = None

    def require_post(self, scheme):
        if self.post is None:
            self.post = _saved_post(self.wb.conn, self.identity, self.config, self.at, scheme)
        elif self.post.secure != (scheme == 'https'):
            raise BrokerError('unsupported_mode')
        return self.post

    def read(self, size, after=None, bounds=None, dnsbl=None, levels=None, post=False):
        from proxy_workbench.proxies.results import quick_find

        proof = self.require_post(post) if post else None
        members, selected = quick_find._cached_candidates(
            self.wb.conn, self.args, (), None, size, after=after, added_by=self.at, bounds=bounds)
        if not members:
            return {}, []
        window = (','.join('?' * len(members)), tuple(members))
        judge = _saved_judge(self.identity.profile_id, self.config, self.wb.conn if levels else None)
        screen = None
        if dnsbl and _profile_matches(self.identity.profile_id, self.config):
            from .dnsbl import Screen
            screen = Screen(self.wb.conn, self.config.get('reputation'), dnsbl, self.denylist)
        # The scoped reader also resolves older databases with multiple jobs per endpoint.
        items = quick_find._matches(
            self.wb, self.identity, selected, self.policy, self.denylist, self.minimum, self.at, window,
            include_latency=True, type_evidence=lambda row: _evidence(row, self.targets, judge, screen, proof))
        rows = [_proxy(item['proxy'], item['country'], item['checked_at'], item['valid_until'],
                       item.get('latency_ms'), item['checked_types'])
                for item in items if item['proxy'].partition(':')[0].upper() in _TYPES]
        return members, rows


class _CollectionReader:
    """Keep the launch snapshot and its SQLite connection on one worker."""

    def __init__(self, source):
        self.source = source
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='broker-read')
        self.stack = ExitStack()
        self.view = None

    def pin(self, post=False):
        if self.view is None:
            wb = self.stack.enter_context(_database(self.source.data))
            try:
                self.view = _CollectionView(wb, self.source)
                if post:
                    self.view.require_post(post)
            except BrokerError:
                raise
            except Exception:
                raise BrokerError('invalid_database') from None

    def close(self):
        # Serialize closure after an in-flight batch even if its awaiter was cancelled.
        closed = self.worker.submit(self.stack.close)
        self.worker.shutdown(wait=False)
        return closed

    def _batch(self, after, size, dnsbl, levels, post):
        try:
            self.pin()
            members, rows = self.view.read(size, after, dnsbl=dnsbl, levels=levels, post=post)
            # Launch approval is an upper bound. Recheck the same range against
            # current membership, access, revision, policy and observed evidence.
            with _database(self.source.data) as wb:
                current = _CollectionView(wb, self.source)
                if not members:
                    return None, []
                first, last = next(iter(members)), next(reversed(members))
                _, fresh = current.read(size, bounds=(first, last), dnsbl=dnsbl, levels=levels, post=post)
            allowed = set(fresh)
            rows = [row for row in rows if row in allowed]
            rows.sort(key=lambda row: (-row.valid_until, row.uri))
            return members[last] if len(members) == size else None, rows
        except BrokerError:
            raise
        except Exception:
            raise BrokerError('invalid_database') from None

    async def batches(self, dnsbl=None, levels=None, post=False):
        after, remaining = None, 5000
        while remaining:
            size = min(64, remaining)
            after, rows = await asyncio.wrap_future(self.worker.submit(self._batch, after, size, dnsbl, levels, post))
            yield rows
            if after is None:
                break
            remaining -= size
