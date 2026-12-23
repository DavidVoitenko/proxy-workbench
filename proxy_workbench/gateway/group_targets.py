"""Index verified HTTP target evidence once per active group publication."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import stat
import threading
from types import SimpleNamespace
from urllib.parse import urlsplit

from proxy_workbench.base import admission as core, route_policy
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import events as export_events, service as exportsvc
from . import quarantine as gateway_quarantine
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import summary as target_health


TARGET_ID = re.compile('[a-f0-9]{64}')
_ERRORS = (OSError, sqlite3.Error, ValueError, TypeError, KeyError, AttributeError,
           RecursionError, OverflowError, exportsvc.ExportError)


def _stamp(path):
    if path.is_symlink():
        raise ValueError
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _profile(path, scope, live):
    _, _, profile, revision, network = scope
    uri = path.as_uri() + '?mode=ro' + ('' if live else '&immutable=1')
    with closing(sqlite3.connect(uri, uri=True, timeout=.1)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise ValueError
        row = conn.execute(
            "SELECT config, id FROM profiles WHERE id IN (?,?) AND revision=? ORDER BY id DESC LIMIT 1",
            (profile, f'{profile}@{revision}', revision)).fetchone()
        if not row:
            raise ValueError
        config = json.loads(row[0], object_pairs_hook=route_policy.unique_fields)
    if row[1] != profile:
        config, _, _ = jobrunner._scan_config(SimpleNamespace(data=path.parent), config)
    elif re.fullmatch('[a-f0-9]{20}', profile):
        # URL profiles are content-addressed. A path change can leave the
        # redacted host in status.json unchanged, so verify the full digest.
        if not any(hashlib.sha256(json.dumps(config, sort_keys=True, ensure_ascii=ascii_only).encode())
                   .hexdigest()[:20] == profile for ascii_only in (True, False)):
            raise ValueError
    target_health._check_targets(config['targets'])
    if (not target_health.checks_transfer(config) or proxytool.snapshot_network(config) != network
            or type(config.get('attempts')) is not int or not 1 <= config['attempts'] <= 100
            or type(config.get('confirm_passed', False)) is not bool):
        raise ValueError
    return config


def _choices(scope, config, published):
    targets = config['targets']
    if not isinstance(published, list) or len(targets) != len(published):
        raise ValueError
    # Keep the identifier stable across publications, never across a change
    # of profile, revision, network, target position or measurement settings.
    seed = json.dumps([scope[1:], config], sort_keys=True, allow_nan=False).encode()
    choices = {}
    for index, target in enumerate(targets):
        url = target['url']
        if published[index].get('url') != proxytool.public_url(url):
            raise ValueError
        host = urlsplit(url).hostname
        if not re.fullmatch(r'[a-z0-9.:-]{1,253}', host):
            raise ValueError
        token = hashlib.sha256(b'group-target-v1\0' + seed + bytes([index])).hexdigest()
        choices[token] = f'{host} · #{index + 1}'
    return choices


def _passes(row, config):
    """Bit per target. Every planned round, including confirmation, must pass."""
    if (row.get('last_observation_state', 'measured') != 'measured'
            or any(row.get(flag) for flag in ('aborted', 'interrupted', 'cancelled', 'partial', 'error', 'error_code'))
            or row.get('admitted', True) is not True or row.get('admission_reason') not in (None, 'OK')
            or row.get('is_working', True) is not True or row.get('check_passed', True) is not True
            or row.get('evidence', 'transfer_ok') != 'transfer_ok'
            or row.get('confirmed', not config.get('confirm_passed')) is not True):
        return 0
    targets = config['targets']
    reported = row.get('probe_targets')
    if reported is not None and (not isinstance(reported, list) or len(reported) != len(targets)):
        return 0
    rounds = config['attempts'] + int(config.get('confirm_passed', False))
    counts = [0] * len(targets)
    passed = 0
    for sample in target_health.valid_attempts(row, config):
        if sample is None or 'attempt' not in sample or sample['attempt'] > rounds:
            return 0
        index = sample['target']
        target = targets[index]
        status = sample.get('status')
        if (sample['ok'] and type(status) is int and 200 <= status < 400
                and status in target.get('statuses', range(200, 300))
                and sample.get('url', target['url']) == target['url']
                and not sample.get('error') and not sample.get('error_code') and not sample.get('budget_limited')
                and sample.get('proxy_status') is None and sample.get('outcome', 'passed') == 'passed'
                and sample.get('confirmation', False) is (sample['attempt'] > config['attempts'])):
            counts[index] += 1
    for index, count in enumerate(counts):
        if count != rounds:
            continue
        if reported is not None:
            result = reported[index]
            if (not isinstance(result, dict) or result.get('url') != targets[index]['url']
                    or result.get('ok') is not True or result.get('skipped')
                    or result.get('attempts') != rounds or result.get('successes', count) != count):
                continue
        passed |= 1 << index
    return passed


def _published_rows(path, entry, count):
    """Stream Workbench's ranked blocks. The caller publishes no index until the final digest matches."""
    before = _stamp(path)
    if (before is None or not stat.S_ISREG(path.lstat().st_mode) or before[2] != entry['bytes']
            or type(count) is not int or count < 0):
        raise ValueError
    digest = hashlib.sha256()
    decode = json.JSONDecoder(object_pairs_hook=route_policy.unique_fields).decode
    with path.open('rb') as stream:
        if stream.peek(3)[:3] != b'[\n{':
            # Older exports can use different whitespace and array framing.
            raw = stream.read()
            digest.update(raw)
            rows = decode(raw.decode('utf-8'))
            if not isinstance(rows, list) or len(rows) != count:
                raise ValueError
            yield from rows
        else:
            digest.update(stream.read(2))
            for i in range(count):
                line = stream.readline()
                suffix = b',\n' if i + 1 < count else b'\n'
                if not line.startswith(b'{') or not line.endswith(b'}' + suffix):
                    raise ValueError
                digest.update(line)
                yield decode(line[:-len(suffix)].decode('utf-8'))
            end = stream.read(3)
            if end != b']\n':
                raise ValueError
            digest.update(end)
    if digest.hexdigest() != entry['sha256'] or _stamp(path) != before:
        raise ValueError


def _evidence(folder, status, scope, config):
    # The API's compact view intentionally drops samples. Read the actual
    # published attempts, never a later result for the same proxy.
    rows = _published_rows(folder / 'ranked.json', status['manifest']['ranked.json'], status['exported'])
    generation, collection, profile, revision, network = scope
    identity = dict(collection_id=collection, profile_id=profile, profile_revision=revision, network_id=network)
    index = {}
    for row in rows:
        proxy = row['proxy']
        checked, until = core._number(row.get('checked_at')), core._number(row.get('valid_until'))
        if (not checked or checked > status['published_at'] or not until or until <= checked
                or row.get('ttl_backfilled') or row.get('generation', generation) != generation
                or row.get('access_ref') or row.get('credentials_state') == 'reference'
                or row.get('access_id', db.PUBLIC_ACCESS_ID) != db.PUBLIC_ACCESS_ID
                or row.get('access_revision', 1) != 1
                or row.get('endpoint_id') != db.endpoint_id(proxy)
                or any(type(row.get(k)) is not type(v) or row[k] != v for k, v in identity.items())):
            continue
        key = (proxy, checked, until)
        index[key] = 0 if key in index else _passes(row, config)
    return index


class TargetIndex:
    """One generation per manager. No sockets, per-row SQL or persisted URLs."""

    def __init__(self, data):
        self.data = Path(data).absolute()
        self.lock = threading.Lock()
        self._profile_key = self._evidence_key = None
        self._choices = {}
        self._index = {}

    def _load(self, view, now, *, evidence):
        status = view.status
        scope = gateway_quarantine._scope(status)
        if not scope or not status.get('targets'):
            raise ValueError
        root = self.data / 'exports'
        path = self.data / db.DB_FILENAME
        wal, shm, journal = (_stamp(Path(str(path) + suffix)) for suffix in ('-wal', '-shm', '-journal'))
        if journal or bool(wal) != bool(shm) or not path.is_file():
            raise ValueError
        if not exportsvc.valid_generation_name(scope[0]):
            raise ValueError
        generation = root / 'generations' / scope[0]
        stamp = (_stamp(root / exportsvc.POINTER_NAME), _stamp(generation / 'status.json'),
                 _stamp(generation / 'ranked.json'), _stamp(path), wal, scope)
        if stamp != self._profile_key:
            pointer = export_events._pointer(root)
            if not pointer or pointer['generation'] != scope[0]:
                raise ValueError
            folder, saved = export_events._status(root, pointer)
            if (any(saved[key] != status[key] for key in ('targets', 'manifest', 'collection_id',
                                                         'profile_id', 'profile_revision', 'scope_digest'))
                    or any(pointer[key] != saved[key] for key in
                           ('collection_id', 'profile_id', 'profile_revision', 'scope_digest'))):
                raise ValueError
            config = _profile(path, scope, bool(wal))
            choices = _choices(scope, config, saved['targets'])
            self._profile_key = stamp
            self._choices, self._config = choices, config
            self._folder, self._saved = folder, saved
        if not 0 < self._saved['published_at'] <= now < self._saved['expires_at']:
            raise ValueError
        if evidence:
            key = (scope, stamp[2], tuple(self._choices), self._saved['manifest']['ranked.json']['sha256'],
                   self._saved['published_at'])
            if key != self._evidence_key:
                index = _evidence(self._folder, self._saved, scope, self._config)
                self._index, self._evidence_key = index, key

    def choices(self, view, now):
        with self.lock:
            try:
                self._load(view, now, evidence=False)
            except _ERRORS:
                return []
            return [dict(id=key, label=label) for key, label in self._choices.items()]

    def matches(self, view, now, token):
        with self.lock:
            try:
                self._load(view, now, evidence=True)
                bit = 1 << tuple(self._choices).index(token)
            except _ERRORS:
                return None
            return self._index, bit
