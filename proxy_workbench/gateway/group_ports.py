"""Explicit, loopback-only gateways over groups of published results."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import threading
import time

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from . import server as gateway, quarantine as gateway_quarantine, group_targets
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import route_policy
from proxy_workbench.base.storage.backup_guard import contains_credential
from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit, _window, usage_after_edit


HOST = '127.0.0.1'
CONFIG = 'group-ports.json'
_FIELDS = {'name', 'port', 'protocol', 'country', 'max_latency', 'tag', 'pool_id',
           'limit_bytes', 'period'}
_ID = re.compile(r'[a-f0-9]{16}')
_CONNECTION_ID = re.compile(r'[a-f0-9]{32}')
_LIVE_FIELDS = ('transport', 'host', 'port', 'duration_ms', 'bytes_up', 'bytes_down')
_READ_ERRORS = (OSError, sqlite3.Error, db.DbError, ValueError, TypeError, KeyError, RecursionError,
                AttributeError, OverflowError)


class GroupPortError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ListenerBinding:
    group_id: str
    group_name: str
    host: str
    port: int
    route_binding: str
    listener: object
    config_stamp: object


def _label(value, limit=80):
    return (isinstance(value, str) and 0 < len(value) <= limit and value == value.strip()
            and re.fullmatch(r'[\w .()+-]+', value) and not contains_credential(value))


def _validate(group):
    if (not isinstance(group, dict)
            or set(group) - {'route_policy', 'spent_until', 'target_id'}
            != _FIELDS | {'id', 'selection', 'used_bytes', 'period_start'}
            or not isinstance(group['id'], str) or not _ID.fullmatch(group['id'])
            or not _label(group['name'])
            or (group['pool_id'] != '' and not _label(group['pool_id'], 128))
            or (group['tag'] != '' and not _label(group['tag'], 40))
            or type(group['port']) is not int or not 1 <= group['port'] <= 65535
            or group['protocol'] not in proxytool.PROTOCOLS
            or not isinstance(group['country'], str)
            or (group['country'] and not geoip.COUNTRY_CODE.fullmatch(group['country']))
            or type(group['max_latency']) is not int or not 0 <= group['max_latency'] < 2**53
            or group['period'] not in ('total', 'day', 'month')):
        raise GroupPortError('invalid_group')
    if group.get('target_id', '') != '' and (type(group['target_id']) is not str
                                            or not group_targets.TARGET_ID.fullmatch(group['target_id'])):
        raise GroupPortError('invalid_target')
    for field in ('limit_bytes', 'used_bytes', 'period_start'):
        number = group[field]
        if number is None and field != 'used_bytes':
            continue
        if type(number) is not int or not 0 <= number < 2**53:
            raise GroupPortError('invalid_group')
    if group['period_start'] is not None and group['period_start'] >= 253_399_622_400:
        # Keep calendar arithmetic inside Python's datetime range.
        raise GroupPortError('invalid_group')
    if 'spent_until' in group:
        floor = group['spent_until']
        if type(floor) is not int or not 0 <= floor < 253_399_622_400 or floor % 86400:
            raise GroupPortError('invalid_group')
    if 'route_policy' in group:
        if not isinstance(group['route_policy'], dict):
            raise GroupPortError('invalid_policy')
        route_policy.Policy(group['route_policy'])
    ids = group['selection']
    if ids is not None and (not isinstance(ids, list) or not ids or
                            any(not isinstance(item, str) or not _ID.fullmatch(item) for item in ids)):
        raise GroupPortError('invalid_selection')


def _spent_until(group):
    # Older files do not say which earlier windows were charged. Never lend
    # their saved balance to a date before the only window we can verify.
    return group.get('spent_until', group['period_start'] or 0)


def _validate_window(group):
    start = group['period_start']
    if start is not None:
        actual, reset = _window(start, group['period'])
        if actual != start or _spent_until(group) >= reset:
            raise GroupPortError('invalid_group')
    elif group['period'] != 'total' and group.get('spent_until'):
        raise GroupPortError('invalid_group')


def _active_members(data, pool_id, scope):
    # A gateway binding name alone does not enforce pool membership.
    with closing(db.connect(data / db.DB_FILENAME, read_only=True)) as conn:
        return {row[0] for row in conn.execute(
            "SELECT e.canonical FROM pools p JOIN pool_member pm ON pm.pool_id=p.id "
            "JOIN collections c ON c.id=p.collection_id AND c.archived_at IS NULL "
            "JOIN membership m ON m.collection_id=c.id AND m.endpoint_id=pm.endpoint_id "
            "JOIN endpoints e ON e.id=m.endpoint_id "
            "WHERE p.id=? AND p.collection_id=? AND p.profile_id=? AND p.profile_revision=? "
            "AND pm.state='active' AND pm.released_at IS NULL", (pool_id, *scope))}


def _scope(status):
    return (status.get('collection_id'), status.get('profile') or status.get('profile_id'),
            status.get('profile_revision'))


def _tagged(data, tag):
    entries = json.loads((data / 'gui-annotations.json').read_text(encoding='utf-8'))['entries']
    if not isinstance(entries, dict):
        return set()
    return {proxy for proxy, item in entries.items() if isinstance(item, dict)
            and isinstance(item.get('tags'), list)
            and any(isinstance(value, str) and value.strip().casefold() == tag.casefold()
                    for value in item['tags'])}


class _ServiceHolds:
    """Forget reports on Desktop exit. Only group ports in this manager share them."""

    def __init__(self):
        self._lock = threading.Lock()
        self._until = {}
        self._key = secrets.token_bytes(32)

    def _pair(self, endpoint, host):
        name = str(host).lower().removesuffix('.')
        return hmac.digest(self._key, (endpoint + '\0' + name).encode('utf-8'), 'sha256')

    def pause(self, endpoint, host, seconds):
        key = self._pair(endpoint, host)
        with self._lock:
            now = time.monotonic()
            live = {k: end for k, end in self._until.items() if end > now}
            if len(live) >= 32 and key not in live:
                raise GroupPortError('busy')
            live[key] = max(live.get(key, 0), now + seconds)
            self._until = live

    def blocked(self, endpoint, host, port):
        if port != 443 or not self._until:
            return False
        key = self._pair(endpoint, host)
        with self._lock:
            end = self._until.get(key)
            if end is None:
                return False
            if end > time.monotonic():
                return True
            self._until.pop(key)
            return False


class _GroupPool(gateway.Pool):
    """Filter before installing rows so neither client options nor retries can broaden the group."""

    def __init__(self, *args, group, exports, scope, reserved_ports, quarantine_cache=None,
                 target_index=None, service_holds=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.service_holds = service_holds
        self.exports = exports
        self.group = group
        self.route_policy = route_policy.Policy(group['route_policy']) if 'route_policy' in group else None
        self.scope = scope
        self._reserved_ports = reserved_ports
        self._selection = set(group['selection'] or ())
        # Offline publication badges only describe published measurements.
        self._quarantine_cache = quarantine_cache
        self._target_index = target_index
        self._stamp = None

    def _local_loop(self, host, port, reserved):
        if port not in reserved:
            return False
        ip = proxytool._source_ip_literal(host.strip('[]').rstrip('.'))
        if ip is None:
            # Do not resolve a name that could alias a local listener at dial time.
            return True
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return ip.is_unspecified or ip.is_loopback or ip.is_private or ip.is_link_local

    def available(self, request=None, now=None, binding=None):
        # A sibling listener may have started since the last refresh. Sample
        # its ports once per selection rather than once per candidate.
        with self.lock:
            choices = super().available(request, now, binding)
            reserved = self._reserved_ports()
            if self._stamp and self._stamp[-1] == reserved:
                return choices
            return [proxy for proxy in choices
                    if not self._local_loop(self.index[proxy]['host'], self.index[proxy]['port'], reserved)]

    def refresh(self):
        # /status and the gateway's refresh task may run at the same time.
        with self._refresh_lock:
            self._screen.snapshot()
            rules = proxytool.load_local_denylist(self.data)
            rows, status, stamp = [], {}, None
            snapshot = (frozenset(), 'not_applicable', None)
            try:
                view, now = self.exports._timed_view()
                status = view.status
                if _scope(status) == self.scope and not rules.error:
                    pool_id, tag = self.group['pool_id'], self.group['tag']
                    members = _active_members(self.data, pool_id, self.scope) if pool_id else None
                    tagged = _tagged(self.data, tag) if tag else None
                    reserved = self._reserved_ports()
                    if self._quarantine_cache is not None:
                        snapshot = self._quarantine_cache.snapshot(status)
                    target = None
                    if self.group.get('target_id'):
                        if self._target_index is None:
                            raise GroupPortError('invalid_target')
                        target = self._target_index.matches(view, now, self.group['target_id'])
                        if target is None:
                            raise GroupPortError('invalid_target')
                    stamp = (view, members, tagged, rules.digest, target, reserved)
                    if self._stamp == stamp:
                        with self.lock:
                            self._deferred, self._quarantine_state, self._quarantine_checked_at = snapshot
                            self._apply_denylist()
                            return self.matching(binding=self.default_binding)
                    # Ports share the publication's country index. Avoid a full
                    # geography pass per group, but keep the normal selection,
                    # scope checks and denylist authoritative on the subset.
                    candidates = view.by_country(view.fresh, self.filters.get('countries'))
                    filtered = api.select(candidates, self.filters, now=now)
                    for row in filtered:
                        proxy = row['proxy']
                        if target is not None:
                            evidence, bit = target
                            key = (proxy, row.get('checked_at'), row.get('valid_until'))
                            if not evidence.get(key, 0) & bit:
                                continue
                        # An exported address can itself be a local proxy.
                        # Reject direct loops and chains through sibling ports.
                        if self._local_loop(row['host'], row['port'], reserved):
                            continue
                        if members is not None:
                            if proxy not in members:
                                continue
                            # Some legacy rows omit identity, but an explicit
                            # claim cannot contradict the published scope.
                            if any(value is not None and value != expected
                                   for value, expected in zip(_scope(row), self.scope)):
                                continue
                        if tagged is not None and proxy not in tagged:
                            continue
                        if self._selection and db.endpoint_id(proxy) not in self._selection:
                            continue
                        if (proxy.partition('://')[0] in gateway.SUPPORTED
                                and proxytool.normalize_custom(proxy) == proxy):
                            rows.append(row)
            except _READ_ERRORS:
                # Missing or damaged input revokes the old choices, even for
                # a previously populated port. Never fall back to the export.
                rows, status, stamp = [], {}, None
            with self.lock:
                self._stamp = stamp
                self.status = dict(status, profile=_scope(status)[1])
                self.generation = status.get('generation')
                self._deferred, self._quarantine_state, self._quarantine_checked_at = snapshot
                self.source_rows = rows
                self.rows_stamp = None
                self.set_denylist(rules)
                return self.matching(binding=self.default_binding)

    def _resting_fallback(self, request, now, binding, exclude):
        # Zero available must also mean zero choices in the relay.
        return []


def _config_stamp(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class GroupPorts:
    """One manager per GUI data folder. Only a start action opens a socket."""

    def __init__(self, data, *, other_ports=None, clock=time.time):
        self.data = Path(data).resolve()
        self.path = self.data / CONFIG
        self._lock = threading.RLock()
        # A relay may reserve a new window while the manager waits in close().
        # Never acquire _lock or a budget lock while holding this file lock.
        self._storage_lock = threading.RLock()
        # Leaf lock for in-process binding snapshots and external hooks.
        # Never acquire _lock, _storage_lock, or invoke callbacks while holding it.
        self._binding_lock = threading.Lock()
        self._clock = clock
        self._exports = api.Exports(self.data / 'exports')
        self._quarantine_cache = gateway_quarantine.for_folder(self.data)
        self._service_holds = _ServiceHolds()
        self._target_index = group_targets.TargetIndex(self.data)
        self._groups = {}
        self._listeners = {}
        self._archive_leases = {}
        self._active_bindings = {}
        self._router = None
        self._port_reservations = []
        self._lifecycle_hooks = []
        # Last private view per listener. Never retain destinations or persist handles.
        self._connection_ids = {}
        self._other_ports = other_ports or (lambda: ())
        self._held = set()
        self._closed = False
        self._damaged = False
        try:
            self._config_stamp = _config_stamp(self.path)
            if self.path.is_symlink():
                raise ValueError
            doc = json.loads(self.path.read_text(encoding='utf-8'), object_pairs_hook=route_policy.unique_fields)
            if (not isinstance(doc, dict) or doc.get('schema') != 1
                    or not isinstance(doc.get('groups'), list)):
                raise ValueError
            held = doc.get('reserved', [])
            if not isinstance(held, list) or not all(isinstance(k, str) and _ID.fullmatch(k) for k in held):
                raise ValueError
            ports = set()
            for group in doc['groups']:
                _validate(group)
                _validate_window(group)
                if group['id'] in self._groups or group['port'] in ports:
                    raise ValueError
                self._groups[group['id']] = group
                ports.add(group['port'])
            if not set(held).issubset(self._groups):
                raise ValueError
            self._held = set(held)
        except FileNotFoundError:
            pass
        except _READ_ERRORS:
            self._groups.clear()
            self._damaged = True

    def _check_config(self):
        # A stale manager must neither start with the old rules nor
        # overwrite a policy changed or damaged outside this process.
        with self._storage_lock:
            try:
                if self._config_stamp != _config_stamp(self.path):
                    raise GroupPortError('invalid_config')
            except OSError:
                raise GroupPortError('invalid_config') from None

    def _write(self, identifier, group, *, reserved=None):
        # Merge a single change with the latest reservations of all ports.
        # Publish counters and holds together, only after atomic replacement.
        with self._storage_lock:
            self._check_config()
            groups, held = self._groups.copy(), self._held.copy()
            if group is None:
                del groups[identifier]
                held.discard(identifier)
            else:
                _validate_window(group)
                groups[identifier] = group
                if reserved is True:
                    held.add(identifier)
                elif reserved is False:
                    held.discard(identifier)
            try:
                desktop._write_json(self.path, {'schema': 1, 'groups': list(groups.values()),
                                                'reserved': sorted(held)})
                self._config_stamp = _config_stamp(self.path)
            except OSError:
                raise GroupPortError('storage_failed') from None
            self._groups, self._held = groups, held

    def _targets(self):
        try:
            return self._target_index.choices(*self._exports._timed_view())
        except _READ_ERRORS:
            return []

    def _save(self, payload):
        if set(payload) - _FIELDS - {'action', 'id', 'members', 'target_id'}:
            raise GroupPortError('invalid_group')
        identifier = payload.get('id')
        if 'id' in payload:
            if not isinstance(identifier, str) or identifier not in self._groups:
                raise GroupPortError('unknown_group')
            if identifier in self._listeners:
                raise GroupPortError('stop_first')
            group = self._groups[identifier].copy()
        else:
            identifier = secrets.token_hex(8)
            group = dict(id=identifier, protocol='all', country='', max_latency=0, pool_id='', tag='',
                         selection=None, limit_bytes=None, period='total', used_bytes=0, period_start=None)
        group.update({key: payload[key] for key in _FIELDS if key in payload})
        if 'target_id' in payload:
            target = payload['target_id']
            if target == '':
                group.pop('target_id', None)
            elif (type(target) is not str or not group_targets.TARGET_ID.fullmatch(target)
                  or target != group.get('target_id') and not any(item['id'] == target for item in self._targets())):
                raise GroupPortError('invalid_target')
            else:
                group['target_id'] = target
        if isinstance(group['country'], str):
            group['country'] = group['country'].strip().upper()
        if 'members' in payload:
            members = payload['members']
            if members is None:
                group['selection'] = None
            elif (isinstance(members, list) and members and all(
                    isinstance(proxy, str) and proxytool.normalize_custom(proxy) == proxy for proxy in members)):
                group['selection'] = sorted({db.endpoint_id(proxy) for proxy in members})
            else:
                raise GroupPortError('invalid_selection')
        _validate(group)
        if (self._router and group['port'] == self._router.port
                or any(other['port'] == group['port'] and key != identifier for key, other in self._groups.items())):
            raise GroupPortError('duplicate_port')
        previous = self._groups.get(identifier)
        if previous and any(group[key] != previous[key] for key in ('period', 'limit_bytes')):
            # Resolve the original allowance before applying new settings.
            # An interrupted listener could have spent its entire old limit.
            charged = self._charged(previous)
            now = self._clock()
            floor = _spent_until(previous)
            old_start = previous['period_start']
            if old_start is not None and charged:
                _, reset = _window(old_start, previous['period'])
                if now >= reset:
                    floor = max(floor, reset)
                elif previous['period'] != group['period']:
                    # Preserve the anchor even through a switch to total.
                    floor = max(floor, old_start)
            used, start = usage_after_edit(charged, previous['period'], old_start,
                                           group['period'], max(now, floor))
            group.update(used_bytes=used, period_start=start, spent_until=floor)
            self._write(identifier, group, reserved=False)
        else:
            self._write(identifier, group)

    def _reserve_period(self, identifier, start, spent_until):
        with self._storage_lock:
            group = self._groups[identifier]
            if group['period_start'] != start:
                try:
                    self._write(identifier, dict(group, used_bytes=0, period_start=start,
                                                 spent_until=spent_until), reserved=True)
                except GroupPortError:
                    # A storage fault is a local refusal, not an upstream failure.
                    raise TrafficLimit from None

    def _charged(self, group):
        # A previous process may have stopped before its final checkpoint.
        # Never offer the balance of an unresolved session a second time.
        used = group['used_bytes']
        return max(used, group['limit_bytes'] or 0) if group['id'] in self._held else used

    def _budget(self, group):
        if group['limit_bytes'] is None:
            return None
        identifier = group['id']
        return TrafficBudget(group['limit_bytes'], used_bytes=self._charged(group), clock=self._clock,
                             period=group['period'], period_start=group['period_start'],
                             spent_until=_spent_until(group),
                             reserve_window=lambda start, floor: self._reserve_period(identifier, start, floor))

    def _pool(self, group):
        try:
            scope = _scope(self._exports._view().status)
        except _READ_ERRORS:
            scope = (None, None, None)
        filters = dict(protocol=group['protocol'], countries=geoip.parse_countries(group['country']),
                       max_latency=group['max_latency'])
        binding = gateway.Binding(pool_id=group['pool_id'] or group['id'], profile_id=scope[1],
                                  profile_revision=scope[2])
        return _GroupPool(self.data, filters=filters, default_binding=binding, group=group,
                          exports=self._exports, scope=scope, reserved_ports=self._reserved_ports,
                          quarantine_cache=self._quarantine_cache, target_index=self._target_index,
                          service_holds=self._service_holds)

    def _reserved_ports(self):
        # Edits replace the dictionary as a whole. A gateway refresh must
        # never wait behind close(), which waits for the gateway thread.
        with self._binding_lock:
            providers = list(self._port_reservations)
        router = self._router
        extra = {router.port} if router and router.port else set()
        for provider in providers:
            try:
                ports = provider()
            except Exception:
                continue
            for port in ports:
                if type(port) is int and 1 <= port <= 65535:
                    extra.add(port)
        return frozenset(group['port'] for group in self._groups.values()).union(self._other_ports(), extra)

    def register_port_reservation(self, provider):
        """Register a callable returning active loopback ports to exclude from upstream dials."""
        with self._binding_lock:
            if provider not in self._port_reservations:
                self._port_reservations.append(provider)

    def unregister_port_reservation(self, provider):
        """Remove a previously registered port reservation callable."""
        with self._binding_lock:
            self._port_reservations = [item for item in self._port_reservations if item is not provider]

    def register_lifecycle_hook(self, hook):
        """Register a callback(event, group_id) invoked outside GroupPorts._lock."""
        with self._binding_lock:
            if hook not in self._lifecycle_hooks:
                self._lifecycle_hooks.append(hook)

    def unregister_lifecycle_hook(self, hook):
        """Remove a previously registered lifecycle callback."""
        with self._binding_lock:
            self._lifecycle_hooks = [item for item in self._lifecycle_hooks if item is not hook]

    def _notify_lifecycle(self, event, group_id=None):
        with self._binding_lock:
            hooks = list(self._lifecycle_hooks)
        for hook in hooks:
            try:
                hook(event, group_id)
            except Exception:
                continue

    def get_listener_binding(self, group_id):
        """Return a verified in-process ListenerBinding for a live group port, or None."""
        binding = self._current_binding(group_id)
        try:
            # A running group cannot be edited here. Our own writes for other groups and for
            # the traffic counters change the file, but not the rules of this listener.
            self._check_config()
        except GroupPortError:
            return None
        return binding

    def _current_binding(self, group_id):
        """Check listener identity. The caller must also check its configuration revision."""
        if self._closed or self._damaged or type(group_id) is not str or not _ID.fullmatch(group_id):
            return None
        with self._binding_lock:
            binding = self._active_bindings.get(group_id)
        if binding is None:
            return None
        listener = binding.listener
        try:
            if (binding.host != HOST or listener.listen_host != HOST or listener.lan
                    or listener.port != binding.port or not listener.thread.is_alive()
                    or not listener.server.is_serving()
                    or getattr(listener.gateway.pool, 'route_binding', None) != binding.route_binding):
                return None
        except (OSError, AttributeError, RuntimeError):
            return None
        return binding

    def verify_listener_binding(self, expected):
        """Confirm that expected still matches the live in-process listener and config."""
        if not isinstance(expected, ListenerBinding):
            return False
        return self.get_listener_binding(expected.group_id) == expected

    def fetch_binding(self, group_id, *, country=None) -> ListenerBinding:
        """Snapshot an existing local listener. The caller must reverify it at handoff.

        Country constrains the group's configured endpoint filter only. This
        never starts a listener, selects an upstream or checks a destination.
        """
        with self._lock, self._storage_lock:
            if self._closed:
                raise GroupPortError('closed')
            if self._damaged:
                raise GroupPortError('invalid_config')
            self._check_config()
            if type(group_id) is not str or not _ID.fullmatch(group_id) or group_id not in self._groups:
                raise GroupPortError('unknown_group')
            group = self._groups[group_id]
            if country is not None:
                if type(country) is not str or not geoip.COUNTRY_CODE.fullmatch(country):
                    raise GroupPortError('invalid_country')
                if country != group['country']:
                    raise GroupPortError('country_mismatch')
            listener = self._listeners.get(group_id)
            if listener is None:
                raise GroupPortError('group_not_running')
            binding = self.get_listener_binding(group_id)
            if (binding is None or binding.group_id != group_id or binding.listener is not listener
                    or binding.port != group['port'] or not self.verify_listener_binding(binding)):
                raise GroupPortError('binding_mismatch')
            return binding

    def pause_delivery(self, binding, endpoint, host, seconds):
        # Only the signed delivery handler can supply this in-process binding.
        with self._lock:
            if not self.verify_listener_binding(binding):
                raise GroupPortError('binding_mismatch')
            self._service_holds.pause(endpoint, host, seconds)

    def resolve_group(self, selector):
        """Resolve a configured group by 16-hex id or exact unique name."""
        with self._lock:
            if self._closed:
                raise GroupPortError('closed')
            if self._damaged:
                raise GroupPortError('invalid_config')
            self._check_config()
            if not isinstance(selector, str) or not selector:
                raise GroupPortError('unknown_group')
            if _ID.fullmatch(selector) and selector in self._groups:
                return self._groups[selector].copy()
            matches = [group.copy() for group in self._groups.values() if group['name'] == selector]
            if len(matches) > 1:
                raise GroupPortError('ambiguous_group')
            if len(matches) == 1:
                return matches[0]
            raise GroupPortError('unknown_group')

    def _start(self, group):
        identifier = group['id']
        if identifier in self._listeners:
            if self._listeners[identifier].thread.is_alive():
                return
            # The listener closed but its last settlement failed.
            self._stop(identifier)
            group = self._groups[identifier]
        pool = self._pool(group)
        if not pool.refresh():
            raise GroupPortError('empty_group')
        # A restarted group can have the same ID and port but different rules.
        pool.route_binding = secrets.token_hex(16)
        budget = self._budget(group)
        self._checkpoint(identifier, budget, reserved=True)
        try:
            listener = gateway.Background(self.data, host=HOST, port=group['port'], lan=False,
                                          pool_factory=lambda *args, **kwargs: pool, traffic_budget=budget)
        except (OSError, ValueError, RuntimeError):
            if budget is not None:
                self._checkpoint(identifier, budget, reserved=False)
            raise GroupPortError('port_unavailable') from None
        self._listeners[identifier] = listener
        with self._binding_lock:
            self._active_bindings[identifier] = ListenerBinding(
                group_id=identifier,
                group_name=group['name'],
                host=HOST,
                port=getattr(listener, 'port', group['port']),
                route_binding=pool.route_binding,
                listener=listener,
                config_stamp=self._config_stamp,
            )
        if (os.environ.get('PROXY_WORKBENCH_LOCAL_ARCHIVE') == '1'
                and (os.name == 'posix' or (os.name == 'nt' and sys.version_info >= (3, 13)))):
            from proxy_workbench.proxies.export.events_live import ListenerLease
            try:
                self._archive_leases[identifier] = ListenerLease(self, group, listener)
            except (OSError, ValueError, RuntimeError):
                # The optional observer cannot prevent the selected port from
                # running. The CLI refuses to archive without a live lease.
                pass

    def _stop_router(self):
        if self._router:
            self._router.close()
            self._router = None

    def _stop(self, identifier):
        lease = self._archive_leases.pop(identifier, None)
        if lease is not None:
            lease.close()
        if self._router and identifier in self._router.ports:
            self._stop_router()
        with self._binding_lock:
            self._active_bindings.pop(identifier, None)
        self._connection_ids.pop(identifier, None)
        listener = self._listeners.get(identifier)
        if listener is None:
            return
        budget = listener.gateway.traffic_budget
        try:
            listener.close()
            if listener.thread.is_alive():
                raise GroupPortError('stop_failed')
        except (RuntimeError, OSError, GroupPortError):
            self._checkpoint(identifier, budget)
            raise GroupPortError('stop_failed') from None
        # Keep the handle until settlement succeeds so stop can retry a
        # failed write with the exact final counters.
        self._checkpoint(identifier, budget, reserved=False)
        del self._listeners[identifier]

    def _checkpoint(self, identifier, budget, *, reserved=None):
        if budget is None:
            return None
        if reserved is not None:
            try:
                state = budget.checkpoint(opening=reserved)
            except TrafficLimit:
                raise GroupPortError('budget_exhausted') from None
            with self._storage_lock:
                self._write(identifier, dict(self._groups[identifier], **state), reserved=reserved)
            return
        snapshot = budget.snapshot()
        used, start = snapshot['used_bytes'], snapshot['period_start']
        with self._storage_lock:
            group = self._groups[identifier]
            # Only a relay write can move a live reservation forward. A
            # status snapshot can be idle or already stale at midnight.
            if start != group['period_start']:
                return snapshot
            if used != group['used_bytes']:
                self._write(identifier, dict(group, used_bytes=used))
        return snapshot

    def _pool_ids(self):
        try:
            with closing(db.connect(self.data / db.DB_FILENAME, read_only=True)) as conn:
                return [name for (name,) in conn.execute('SELECT id FROM pools ORDER BY id')
                        if _label(name, 128)]
        except _READ_ERRORS:
            return []

    def _connection_listener(self, group_id):
        if (self._closed or self._damaged or type(group_id) is not str
                or not _ID.fullmatch(group_id) or group_id not in self._groups):
            return None
        listener = self._listeners.get(group_id)
        if listener is None or not listener.thread.is_alive():
            return None
        try:
            self._check_config()
        except GroupPortError:
            return None
        return listener

    def active_groups(self, *, include_binding=False):
        """Menu for the private GUI, without refreshing pools or checkpointing traffic."""
        with self._lock:
            result = []
            for key, group in self._groups.items():
                listener = self._connection_listener(key)
                if listener is None:
                    continue
                entry = dict(id=key, name=group['name'], port=group['port'])
                if include_binding:
                    if not listener.server.is_serving():
                        continue
                    entry['binding'] = listener.gateway.pool.route_binding
                result.append(entry)
            return result

    def route_binding(self, group_id):
        with self._lock:
            listener = self._connection_listener(group_id)
            if listener is not None and listener.server.is_serving():
                return listener.gateway.pool.route_binding
            return None

    def preview_route(self, group_id, binding, target):
        """Evaluate the policy installed on this listener, never a draft or an upstream."""
        with self._lock:
            if binding != self.route_binding(group_id) or not binding:
                return None
            policy = self._listeners[group_id].gateway.pool.route_policy
            decision = route_policy.dry_run(policy, target, public_gateway=True)
            # Withhold the normalized host and the matching pattern as well.
            number = decision['rule']
            kind = None
            if number is not None:
                pattern = policy.rules[number - 1][0]
                if isinstance(pattern, (ipaddress.IPv4Network, ipaddress.IPv6Network)):
                    kind = 'cidr'
                elif isinstance(pattern, str) and pattern.startswith('*.'):
                    kind = 'suffix'
                else:
                    kind = 'exact'
            return dict(action=decision['action'], reason=decision['reason'], rule=number, kind=kind)

    def live_connections(self, group_id, *, applications=False):
        """Private GUI view only. A stopped or replaced port has no current rows."""
        with self._lock:
            listener = self._connection_listener(group_id)
        if listener is None:
            return []
        try:
            rows = (listener.live_connections(applications=True) if applications
                    else listener.live_connections())
        except TimeoutError:
            raise TimeoutError from None
        except (RuntimeError, OSError):
            return []
        with self._lock:
            # Do not let an old snapshot repopulate a restarted port.
            if self._connection_listener(group_id) is not listener:
                return []
            previous, handles = self._connection_ids.get(group_id, (None, {}))
            known = {raw: token for token, raw in handles.items()} if previous is listener else {}
            current, result = {}, []
            optional = ('rule', 'exit', 'application') if applications else ('rule', 'exit')
            for row in rows:
                raw = row['id']
                if type(raw) is not str or not _CONNECTION_ID.fullmatch(raw):
                    continue
                token = known.get(raw) or secrets.token_hex(16)
                current[token] = raw
                result.append(dict(id=token, **{key: row[key] for key in _LIVE_FIELDS},
                                   **{key: row[key] for key in optional if key in row}))
            self._connection_ids[group_id] = listener, current
            return result

    def close_connection(self, group_id, connection_id):
        """Consume a handle issued for this group and this exact listener."""
        if type(connection_id) is not str or not _CONNECTION_ID.fullmatch(connection_id):
            return False
        with self._lock:
            listener = self._connection_listener(group_id)
            if listener is None:
                return False
            previous, handles = self._connection_ids.get(group_id, (None, {}))
            if previous is not listener:
                return False
            raw = handles.pop(connection_id, None)
            if raw is None:
                return False
        # The old listener owns the handle even if this port is replaced.
        # Let the relay complete its traffic settlement without our lock.
        try:
            return listener.close_connection(raw)
        except TimeoutError:
            raise TimeoutError from None
        except (RuntimeError, OSError):
            return False

    def status(self, *, include_dns=False):
        notifications = []
        try:
            with self._lock:
                if self._closed:
                    raise GroupPortError('closed')
                if self._damaged:
                    raise GroupPortError('invalid_config')
                groups = []
                for identifier, group in self._groups.items():
                    listener = self._listeners.get(identifier)
                    if listener and not listener.thread.is_alive():
                        notifications.append(('stop', identifier))
                        self._stop(identifier)
                        group, listener = self._groups[identifier], None
                    if listener:
                        pool = listener.gateway.pool
                        counters = self._checkpoint(identifier, listener.gateway.traffic_budget)
                    else:
                        pool = self._pool(group)
                        budget = self._budget(group)
                        counters = budget.snapshot() if budget else None
                        if counters and identifier in self._held and counters['exhausted']:
                            counters['unconfirmed'] = True
                    pool.refresh()
                    with pool.lock:
                        available = len(pool.available(binding=pool.default_binding))
                        quarantine = dict(quarantined=pool.quarantined, quarantine_state=pool._quarantine_state,
                                          quarantine_checked_at=pool._quarantine_checked_at)
                    groups.append(dict({key: group[key] for key in _FIELDS},
                                       id=identifier, host=HOST, running=listener is not None,
                                       target_id=group.get('target_id', ''),
                                       member_count=len(group['selection'] or ()), available=available,
                                       **quarantine,
                                       rule_count=len(pool.route_policy.rules) if pool.route_policy is not None else None,
                                       budget=counters))
                    # Read under the lifecycle lock so even a restart on the
                    # same port cannot attach an old listener's totals.
                    if (include_dns and listener and self._connection_listener(identifier) is listener
                            and listener.server.is_serving()):
                        groups[-1]['dns_diagnostics'] = listener.gateway._traffic.target_counts()
                result = dict(groups=groups, pools=self._pool_ids(), protocols=list(proxytool.PROTOCOLS),
                              targets=self._targets())
                if self._router and self._router.stopped():
                    self._stop_router()
                if self._router:
                    result['router'] = self._router.status()
                return result
        finally:
            for event, group_id in notifications:
                self._notify_lifecycle(event, group_id)

    def _policy_action(self, payload, *, include_dns):
        identifier = payload.get('id')
        if not isinstance(identifier, str) or identifier not in self._groups:
            raise GroupPortError('unknown_group')
        group = self._groups[identifier]
        operation = payload['action']
        fields = set(payload) - {'action', 'id'}
        if operation in ('corp-pac-preview', 'corp-pac-import', 'corp-pac-restore'):
            from proxy_workbench.network.corporate.pac_desktop import action
            if identifier in self._listeners:
                raise GroupPortError('stop_first')
            return action(self, payload, include_dns=include_dns)
        if operation in ('pac-validate', 'pac-preview', 'pac-export', 'router-preview', 'router-start'):
            from proxy_workbench.network import route_pac
            try:
                result = route_pac.desktop(self, payload)
                try:
                    self._check_config()
                except GroupPortError:
                    if operation == 'router-start':
                        self._stop_router()
                    raise
                return result
            except GroupPortError:
                raise
            except ValueError as exc:
                code = str(exc)
                if code in ('group_not_running_or_mismatch', 'confirmation_mismatch', 'group_port_mismatch',
                            'discard_port_conflict', 'group_approval_required', 'direct_approval_required',
                            'local_approval_required', 'invalid_target', 'address_approval_required',
                            'owner_approval_required', 'router_active'):
                    raise GroupPortError(code) from None
                raise GroupPortError('invalid_client_policy') from None
        if operation == 'policy-get' and not fields:
            policy = route_policy.Policy(group['route_policy']) if 'route_policy' in group else None
            return dict(policy=policy.document() if policy is not None else None)
        if operation == 'policy-test' and fields in ({'target'}, {'target', 'policy'}):
            if 'policy' in payload:
                policy = route_policy.Policy(payload['policy'])
            else:
                policy = route_policy.Policy(group['route_policy']) if 'route_policy' in group else None
            return route_policy.dry_run(policy, payload['target'], public_gateway=True)
        if identifier in self._listeners:
            raise GroupPortError('stop_first')
        updated = group.copy()
        if operation == 'policy-set' and fields == {'policy'}:
            updated['route_policy'] = route_policy.Policy(payload['policy']).document()
        elif operation == 'policy-clear' and not fields:
            updated.pop('route_policy', None)
        else:
            raise GroupPortError('invalid_policy')
        self._write(identifier, updated)
        return self.status(include_dns=include_dns)

    def action(self, payload, *, include_dns=False):
        notifications = []
        try:
            with self._lock:
                if self._closed:
                    raise GroupPortError('closed')
                if self._damaged:
                    raise GroupPortError('invalid_config')
                if not isinstance(payload, dict):
                    raise GroupPortError('invalid_group')
                action = payload.get('action')
                if action == 'router-stop':
                    if (set(payload) != {'action', 'session'} or not self._router
                            or self._router.session != payload['session']):
                        raise GroupPortError('confirmation_mismatch')
                    self._stop_router()
                    return dict(stopped=True)
                if action != 'stop':
                    self._check_config()
                if action in ('policy-get', 'policy-test', 'policy-set', 'policy-clear',
                              'corp-pac-preview', 'corp-pac-import', 'corp-pac-restore',
                              'pac-validate', 'pac-preview', 'pac-export', 'router-preview', 'router-start'):
                    try:
                        return self._policy_action(payload, include_dns=include_dns)
                    except GroupPortError:
                        raise
                    except ValueError as exc:
                        raise GroupPortError('invalid_target' if str(exc) == 'invalid_target' else 'invalid_policy') from None
                if action == 'save':
                    self._save(payload)
                    if isinstance(payload.get('id'), str):
                        notifications.append(('save', payload['id']))
                else:
                    if set(payload) != {'action', 'id'} or action not in ('start', 'stop', 'delete'):
                        raise GroupPortError('invalid_group')
                    identifier = payload['id']
                    if not isinstance(identifier, str) or identifier not in self._groups:
                        raise GroupPortError('unknown_group')
                    if action == 'start':
                        self._start(self._groups[identifier])
                    elif action == 'stop':
                        notifications.append(('stop', identifier))
                        self._stop(identifier)
                    elif identifier in self._listeners:
                        raise GroupPortError('stop_first')
                    else:
                        self._write(identifier, None)
                        notifications.append(('delete', identifier))
                return self.status(include_dns=include_dns)
        finally:
            for event, group_id in notifications:
                self._notify_lifecycle(event, group_id)

    def close(self):
        with self._binding_lock:
            self._active_bindings.clear()
        with self._lock:
            self._closed = True
            self._stop_router()
            for identifier in list(self._listeners):
                try:
                    self._stop(identifier)
                except GroupPortError:
                    # Do not let one failed checkpoint keep other ports open.
                    continue
        self._notify_lifecycle('close', None)
