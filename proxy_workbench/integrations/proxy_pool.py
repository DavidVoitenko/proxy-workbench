"""Loopback compatibility view of one owner's published HTTP collection."""

from __future__ import annotations

import argparse
from collections import Counter
import ipaddress
import json
import math
import os
from pathlib import Path
import random
import re
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qsl, urlencode

from proxy_workbench.web.api import server as api, v1 as apiv1, keys as apikeys
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.base.local_network import BoundedLocalHTTPServer
from proxy_workbench.base.route_policy import unique_fields

_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}')
_MAX = 1000
_PERMISSIONS = {'collections.read', 'read.results'}
_RANDOM = random.SystemRandom()


class Refused(ValueError):
    """Fixed status, without source data or caller input."""


def _check(condition):
    if not condition:
        raise Refused('unavailable')


class _Keys(apiv1.ApiKeyStore):
    """Only accept the operator's single-collection reader, never a global key."""

    def __init__(self, manager, collection):
        super().__init__(manager)
        self.collection = collection
        self.reader = None

    def verify(self, secret):
        principal = super().verify(secret)
        if (
            principal is None
            or principal.kind != 'api_key'
            or principal.collections != (self.collection,)
            or principal.pools
            or principal.permissions != _PERMISSIONS
        ):
            return None
        self.reader = principal
        return principal


def _address(value):
    if not isinstance(value, str) or len(value) > 21:
        return None
    host, _, port = value.partition(':')
    if not re.fullmatch('[1-9][0-9]{0,4}', port) or int(port) > 65535:
        return None
    try:
        if str(ipaddress.IPv4Address(host)) == host:
            return value
    except ValueError:
        pass
    return None


def _https_targets(config):
    targets = config.get('targets', [])
    return {
        i
        for i, t in enumerate(targets)
        if isinstance(t, dict) and str(t.get('url', '')).startswith('https://')
    }


def _entry(item, record, scope, policy, https_targets, now):
    # A previous export is not proof of current membership or of the latest verdict.
    proxy = record['proxy']
    address = _address(proxy.removeprefix('http://'))
    if not address or proxy != 'http://' + address or item.get('proxy') != proxy:
        return None
    if (
        item.get('collection_id') != scope.collection_id
        or item.get('profile_id') != scope.profile_id
        or item.get('profile_revision') != scope.profile_revision
        or item.get('admission_reason') != 'OK'
        or item.get('freshness') != 'fresh'
        or item.get('time_state', 'unknown') is not None
        or item.get('ttl_backfilled') is not False
    ):
        return None
    checked, expiry = record['checked_at'], record['valid_until']
    if (
        not all(type(v) in (float, int) and math.isfinite(v) for v in (checked, expiry))
        or now - checked >= policy.max_age_seconds
        or not 0 < checked <= now < expiry
        or item.get('checked_at') != checked
        or item.get('valid_until') != expiry
    ):
        return None
    payload = json.loads(record['payload'], object_pairs_hook=unique_fields)
    if (
        not isinstance(payload, dict)
        or payload.get('proxy') != proxy
        or payload.get('checked_at') != checked
        or payload.get('valid_until') != expiry
        or payload.get('endpoint_id', record['endpoint_id']) != record['endpoint_id']
    ):
        return None
    decision = core.admit(
        payload, scope, core.Access(db.PUBLIC_ACCESS_ID, 1, record['endpoint_id']), policy, now
    )
    if not decision.admitted or decision.ttl_backfilled:
        return None
    # An HTTP listener's address does not itself establish CONNECT support.
    secure = any(
        isinstance(sample, dict)
        and sample.get('ok') is True
        and type(sample.get('target')) is int
        and sample['target'] in https_targets
        and type(sample.get('status')) is int
        and 100 <= sample['status'] <= 599
        for sample in payload.get('samples') or ()
    )
    country = item.get('country')
    return dict(
        proxy=address,
        https=secure,
        source='workbench',
        anonymous='',
        region=country if isinstance(country, str) and re.fullmatch('[A-Z]{2}', country) else '',
        check_count=1,
        fail_count=0,
        last_status=1,
        last_time=time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(checked)),
    )


class Pool:
    """One local view. Popping never changes Workbench measurements or memberships."""

    def __init__(self, data, collection, profile, revision):
        _check(
            all(isinstance(v, str) and _ID.fullmatch(v) for v in (collection, profile))
            and collection != db.PUBLIC_COLLECTION_ID
            and profile != 'unprofiled'
            and type(revision) is int
            and 1 <= revision < 2**31
        )
        self.scope = core.Scope(collection, profile, revision)
        self.service = api.WorkbenchService(data)
        path = self.service.db_path
        _check(path.is_file() and not path.is_symlink())
        self.identity = path.stat()
        # Open an existing database only. A mistyped path must not initialize a workspace.
        self.conn = sqlite3.connect(
            path.resolve().as_uri() + '?mode=rw',
            uri=True,
            isolation_level=None,
            check_same_thread=False,
            timeout=2,
        )
        try:
            self.conn.row_factory = sqlite3.Row
            _check(api._is_migrated(self.conn))
            self.keys = _Keys(apikeys.ApiKeyManager(self.conn), collection)
            self.control = apiv1.ApiV1(self.service, self.keys)
        except BaseException:
            self.conn.close()
            raise
        self.lock = threading.Lock()
        self._removed = set()
        self._generation = None

    def close(self):
        with self.lock:
            self.conn.close()

    def _snapshot(self):
        from proxy_workbench.proxies.checks.engine import load_local_denylist, snapshot_network

        scope = self.scope
        _check(os.path.samestat(self.identity, self.service.db_path.lstat()))
        key = os.environ.get('PROXY_WORKBENCH_POOL_KEY')
        _check(key and key.isascii() and key.isprintable())
        self.keys.reader = None
        query = urlencode(
            dict(
                collection_id=scope.collection_id,
                profile_id=scope.profile_id,
                profile_revision=scope.profile_revision,
                protocol='http',
                limit=_MAX,
            )
        )
        response = self.control.handle(
            apiv1.Request(
                'GET',
                '/v1/results',
                query=query,
                headers={'Host': '127.0.0.1', 'Authorization': 'Bearer ' + key},
            )
        )
        _check(response.status_code == 200 and self.keys.reader is not None)
        page = response.json()
        generation = page.get('generation')
        items = page['items']
        _check(generation and len(items) == page['total'] <= _MAX and not page.get('next_cursor'))
        deny = load_local_denylist(self.service.data)
        _check(not deny.error)
        policy = core.Policy(backfill_legacy_ttl=False, deny_match=deny.match)
        now = time.time()
        self.conn.execute('BEGIN')
        try:
            reader = self.keys.reader
            info = self.keys.manager.get_key(reader.key_id)
            _check(
                info.active
                and tuple(info.scope.collections) == (scope.collection_id,)
                and set(info.permissions) == _PERMISSIONS
                and not info.scope.pools
            )
            _check(
                self.conn.execute(
                    "SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                    (scope.collection_id,),
                ).fetchone()
            )
            name, rev = scope.profile_id, scope.profile_revision
            config = self.conn.execute(
                'SELECT config FROM profiles WHERE id IN (?,?) AND archived_at IS NULL '
                'AND coalesce(revision,1)=? ORDER BY id DESC LIMIT 1',
                (name, f'{name}@{rev}', rev),
            ).fetchone()
            _check(config)
            config = json.loads(config[0], object_pairs_hook=unique_fields)
            secure = _https_targets(config)
            # Workbench records the request profile digest as the network.
            # Use the same identity as the worker and the published selection.
            scope = core.Scope(scope.collection_id, name, rev, snapshot_network(config))
            status = self.service.exports._view().status
            _check(
                status.get('reader_state') == 'ok'
                and status.get('generation') == generation
                and self.service.scope_of(status) == scope
            )
            selected = {row['endpoint_id']: row for row in items if isinstance(row.get('endpoint_id'), str)}
            _check(len(selected) == len(items))
            result = {}
            expiry = min(now + 900, info.expires_at or now + 900)
            ids = list(selected)
            for i in range(0, len(ids), 200):
                batch = ids[i : i + 200]
                marks = ','.join('?' for _ in batch)
                rows = self.conn.execute(
                    f"""
                    SELECT r.proxy,r.endpoint_id,r.payload,r.checked_at,r.valid_until
                    FROM results r JOIN membership m ON m.endpoint_id=r.endpoint_id
                    JOIN endpoints e ON e.id=m.endpoint_id AND e.canonical=r.proxy
                    WHERE m.collection_id=? AND r.profile_id=? AND r.profile_revision=?
                    AND r.access_id=? AND r.access_revision=1 AND r.endpoint_id IN ({marks})
                    AND r.error_code IS NULL AND r.checked_at>=m.added_at
                    AND length(CAST(r.payload AS BLOB)) <= 1048576""",
                    (scope.collection_id, name, rev, db.PUBLIC_ACCESS_ID, *batch),
                )
                for row in rows:
                    item = selected[row['endpoint_id']]
                    value = _entry(item, row, scope, policy, secure, now)
                    if value:
                        result[value['proxy']] = value
                        expiry = min(expiry, row['valid_until'], row['checked_at'] + policy.max_age_seconds)
        finally:
            self.conn.rollback()
        _check(os.path.samestat(self.identity, self.service.db_path.lstat()))
        _check(not result or time.time() < expiry)
        _check(self.service.exports._view().status.get('generation') == generation)
        if generation != self._generation:
            self._removed.clear()
            self._generation = generation
        return {key: val for key, val in result.items() if key not in self._removed}, expiry

    def sync(self, path, name, interval):
        from proxy_workbench.gateway.rotation.pool_redis import push

        with self.lock:
            try:
                rows, expiry = self._snapshot()
            except Exception:
                # A reader can lose its grant while the scheduler is running.
                # Never leave our previous image live if it can be safely retired.
                push(path, name, [], ttl=0)
                raise
            ttl = min(interval * 2, int(expiry - time.time()))
            return push(path, name, list(rows.values()) if ttl > 0 else [], ttl=max(0, ttl))

    def request(self, verb, args):
        with self.lock:
            rows, _ = self._snapshot()
            if args.get('type', '').lower() == 'https':
                rows = {k: v for k, v in rows.items() if v['https']}
            if verb == 'count':
                counts = Counter('https' if row['https'] else 'http' for row in rows.values())
                return dict(
                    http_type=dict(counts), source={'workbench': len(rows)} if rows else {}, count=len(rows)
                )
            if verb == 'all':
                return list(rows.values())
            if verb == 'delete':
                found = args['proxy'] in rows
                if found:
                    self._removed.add(args['proxy'])
                return dict(code=0, src=int(found))
            if verb == 'random':
                return '\n'.join(_RANDOM.sample(list(rows), min(len(rows), int(args.get('count', 1)))))
            if not rows:
                return dict(code=0, src='no proxy')
            address = _RANDOM.choice(tuple(rows))
            if verb == 'pop':
                self._removed.add(address)
            return rows[address]


def _parse(target):
    _check(len(target) <= 256 and '#' not in target)
    path, _, query = target.partition('?')
    match = re.fullmatch('/(get|all|pop|delete|count|random)/?', path)
    _check(match)
    verb = match[1]
    pairs = parse_qsl(query, strict_parsing=True, keep_blank_values=True, max_num_fields=2)
    args = dict(pairs)
    _check(len(pairs) == len(args))
    if verb == 'delete':
        _check(set(args) == {'proxy'} and _address(args['proxy']))
    elif verb == 'random':
        _check(not args or set(args) == {'count'} and re.fullmatch('[1-9][0-9]?|100', args['count']))
    else:
        _check(not args or set(args) == {'type'} and args['type'].lower() in ('http', 'https', ''))
    return verb, args


class Handler(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *args):
        pass

    def _reply(self, status, value):
        plain = isinstance(value, str)
        raw = (value if plain else json.dumps(value, separators=(',', ':'))).encode()
        self.send_response_only(status)
        self.send_header('Content-Type', 'text/plain' if plain else 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Connection', 'close')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(raw)
        self.close_connection = True

    def send_error(self, code, message=None, explain=None):
        self._reply(405 if code == 501 else 400, {'error': 'invalid_request'})

    def do_GET(self):
        if (
            self.client_address[0] != '127.0.0.1'
            or self.headers.get_all('Host') != [f'127.0.0.1:{self.server.server_port}']
            or any(
                name in self.headers
                for name in (
                    'Origin',
                    'Referer',
                    'Authorization',
                    'Cookie',
                    'Sec-Fetch-Site',
                    'Transfer-Encoding',
                    'Content-Length',
                    'Proxy-Authorization',
                )
            )
        ):
            return self._reply(403, {'error': 'local_only'})
        try:
            target = self.raw_requestline.split()[1].decode('ascii')
            verb, args = _parse(target)
        except (ValueError, IndexError):
            return self._reply(400, {'error': 'invalid_request'})
        try:
            value = self.server.pool.request(verb, args)
        except Exception:
            return self._reply(503, {'error': 'pool_unavailable'})
        return self._reply(404 if value == '' else 200, value)


def _parser():
    parser = argparse.ArgumentParser(
        prog='proxy-workbench proxy-pool', description=__doc__, allow_abbrev=False
    )
    parser.add_argument('--data', required=True, type=Path)
    parser.add_argument('--collection', required=True)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--revision', type=int, required=True)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--confirm-local-access', action='store_true')
    parser.add_argument('--redis-socket', type=Path)
    parser.add_argument('--redis-name')
    parser.add_argument('--redis-every', type=int, metavar='SECONDS')
    parser.add_argument('--redis-once', action='store_true')
    return parser


def _schedule(pool, args, stop):
    while not stop.is_set():
        try:
            pool.sync(args.redis_socket, args.redis_name, args.redis_every)
        except Exception:
            print('proxy_pool: sync unavailable', file=sys.stderr, flush=True)
        stop.wait(args.redis_every)


def main(argv=None):
    args = _parser().parse_args(argv)
    pool = worker = None
    stop = threading.Event()
    try:
        if args.redis_every is not None and not args.redis_socket:
            raise Refused
        if args.redis_every is None:
            args.redis_every = 60
        if (
            bool(args.redis_socket) != bool(args.redis_name)
            or not 5 <= args.redis_every <= 450
            or (args.redis_name and not re.fullmatch(r'pwb:[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', args.redis_name))
            or (args.redis_socket and (not args.redis_socket.is_absolute() or os.name != 'posix'))
            or not 0 <= args.port <= 65535
            or (args.redis_once and (not args.redis_socket or args.port))
            or (not args.redis_once and not args.confirm_local_access)
        ):
            raise Refused
        pool = Pool(args.data, args.collection, args.profile, args.revision)
        if args.redis_once:
            count = pool.sync(args.redis_socket, args.redis_name, args.redis_every)
            print(json.dumps({'records': count}))
            return 0
        pool.request('count', {})
        with BoundedLocalHTTPServer(('127.0.0.1', args.port), Handler) as server:
            server.pool = pool
            if args.redis_socket:
                worker = threading.Thread(target=_schedule, args=(pool, args, stop), daemon=True)
                worker.start()
            print(json.dumps({'host': '127.0.0.1', 'port': server.server_port}), flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except Exception:
        print('{"error":"pool_unavailable"}', file=sys.stderr)
        return 2
    finally:
        stop.set()
        if worker:
            worker.join(timeout=5)
        if pool:
            pool.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
