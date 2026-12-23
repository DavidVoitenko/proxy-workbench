"""Local IP/CIDR denylist overlap review for saved purchase entry endpoints.

No network, DNS resolution, credential access, exit-IP claim or reputation verdict.
"""
from __future__ import annotations

from bisect import bisect_right
import errno
import ipaddress
import os
from pathlib import Path
import re
import sqlite3
import stat
import time

from proxy_workbench.base.paths import snapshot_time_ns
from proxy_workbench.network import facts as network_facts
from ..checks import reputation


ENV_NAME = 'PROXY_WORKBENCH_PURCHASE_DENYLIST'
DEFAULT_FILENAME = 'denylist.txt'
SCOPE = 'local_entry_ip_cidr'
MAX_BYTES = 8 * 1024 * 1024
MAX_LINE_BYTES = 4096
MAX_RULES = 250_000
MAX_SECONDS = 4.0
_CHUNK_BYTES = 256 * 1024
_CIDR_RE = re.compile(r'[0-9a-fA-F.:]+/[0-9]{1,3}', re.ASCII)
ITEM_STATES = ('matched', 'not_listed', 'unknown_ip', 'incomplete', 'no_data')
LIST_STATES = ('ready', 'missing', 'empty', 'corrupt')


def _validate_path(raw, *, absolute):
    try:
        text = os.fspath(raw)
    except TypeError:
        return None, 'invalid_path'
    if (not isinstance(text, str) or not text or not text.isprintable()
            or '\x00' in text or '://' in text or text.startswith(('//', '\\\\'))):
        return None, 'invalid_path'
    path = Path(text)
    if absolute and not path.is_absolute():
        return None, 'invalid_path'
    return path, None


def _resolve_source(connections, *, denylist_path=None):
    if denylist_path is not None:
        return _validate_path(denylist_path, absolute=False)
    raw = os.environ.get(ENV_NAME)
    if raw:
        return _validate_path(raw, absolute=True)
    dirs = set()
    for conn in connections:
        try:
            rows = conn.execute('PRAGMA database_list').fetchall()
        except sqlite3.Error:
            continue
        for row in rows:
            if len(row) >= 3 and row[1] == 'main' and isinstance(row[2], str):
                db_path = row[2]
                if db_path and db_path != ':memory:':
                    dirs.add(Path(db_path).parent)
    if len(dirs) == 1:
        return _validate_path(next(iter(dirs)) / DEFAULT_FILENAME, absolute=False)
    return None, None


def _lstat_stamp(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None, 'missing', None
    except OSError:
        return None, 'corrupt', 'read_error'
    if not stat.S_ISREG(info.st_mode):
        return None, 'corrupt', 'invalid_file'
    if info.st_size > MAX_BYTES:
        return None, 'corrupt', 'file_limit'
    stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, snapshot_time_ns(info))
    return stamp, 'ok', None


def _read_file(path, deadline):
    before, state, error = _lstat_stamp(path)
    if state != 'ok':
        return None, None, state, error
    flags = (os.O_RDONLY | getattr(os, 'O_BINARY', 0)
             | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.EISDIR):
            return None, None, 'corrupt', 'invalid_file'
        if exc.errno == errno.ENOENT:
            return None, None, 'corrupt', 'file_changed'
        return None, None, 'corrupt', 'read_error'
    try:
        stream = os.fdopen(fd, 'rb')
    except OSError:
        os.close(fd)
        return None, None, 'corrupt', 'read_error'
    chunks = []
    total = 0
    with stream:
        try:
            finfo = os.fstat(stream.fileno())
        except OSError:
            return None, None, 'corrupt', 'read_error'
        if not stat.S_ISREG(finfo.st_mode):
            return None, None, 'corrupt', 'invalid_file'
        if finfo.st_size > MAX_BYTES:
            return None, None, 'corrupt', 'file_limit'
        fstamp = (finfo.st_dev, finfo.st_ino, finfo.st_size, finfo.st_mtime_ns, snapshot_time_ns(finfo))
        if fstamp[:2] != before[:2]:
            return None, None, 'corrupt', 'file_changed'
        while True:
            if time.monotonic() >= deadline:
                return None, None, 'corrupt', 'time_limit'
            limit = min(_CHUNK_BYTES, MAX_BYTES - total + 1)
            try:
                chunk = stream.read(limit)
            except OSError:
                return None, None, 'corrupt', 'read_error'
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_BYTES:
                return None, None, 'corrupt', 'file_limit'
            if b'\x00' in chunk:
                return None, None, 'corrupt', 'invalid_encoding'
            chunks.append(chunk)
    if time.monotonic() >= deadline:
        return None, None, 'corrupt', 'time_limit'
    after, after_state, after_error = _lstat_stamp(path)
    if after_state != 'ok':
        code = 'file_changed' if after_state == 'missing' else after_error
        return None, None, 'corrupt', code
    if after != before or after != fstamp:
        return None, None, 'corrupt', 'file_changed'
    try:
        text = b''.join(chunks).decode('utf-8-sig')
    except UnicodeDecodeError:
        return None, None, 'corrupt', 'invalid_encoding'
    return text, before, 'ok', None


class IpDenylist:
    """Validated local IPv4/IPv6 IP and CIDR matcher without filesystem or network I/O."""

    def __init__(self, ips=(), networks=()):
        self.ips = frozenset(ips)
        self._bounds = reputation._network_boundaries(networks) if networks else None

    def contains(self, ip):
        if ip in self.ips:
            return True
        if self._bounds is not None and bisect_right(self._bounds[ip.version], int(ip)) % 2:
            return True
        return False


def _parse_text(text, deadline):
    from ..checks.engine import normalize_custom

    ips = set()
    networks = []
    rules = 0
    for idx, raw_line in enumerate(text.splitlines()):
        if idx % 256 == 0 and time.monotonic() >= deadline:
            return None, 'corrupt', 'time_limit'
        if len(raw_line.encode('utf-8')) > MAX_LINE_BYTES:
            return None, 'corrupt', 'file_limit'
        value = raw_line.strip()
        if not value or value.startswith('#'):
            continue
        if rules >= MAX_RULES:
            return None, 'corrupt', 'rule_limit'
        if '%' in value:
            return None, 'corrupt', 'invalid_rules'
        if '://' not in value and '/' in value:
            if not _CIDR_RE.fullmatch(value):
                return None, 'corrupt', 'invalid_rules'
            try:
                net = ipaddress.ip_network(value, strict=False)
            except ValueError:
                return None, 'corrupt', 'invalid_rules'
            if net.version == 6 and net.prefixlen >= 96 and net.network_address.ipv4_mapped is not None:
                net = ipaddress.IPv4Network((net.network_address.ipv4_mapped, net.prefixlen - 96), strict=False)
            networks.append(net)
            rules += 1
            continue
        if '://' not in value:
            try:
                ip = ipaddress.ip_address(value)
            except ValueError:
                ip = None
            if ip is not None:
                if ip.version == 6 and ip.ipv4_mapped is not None:
                    ip = ip.ipv4_mapped
                ips.add(ip)
                rules += 1
                continue
        if normalize_custom(value) is not None:
            rules += 1
            continue
        return None, 'corrupt', 'invalid_rules'
    if not ips and not networks:
        return None, 'empty', None
    return IpDenylist(ips, networks), 'ready', None


def _result(state, error, counts, families, unique_ips):
    return dict(
        state=state,
        error=error,
        scope=SCOPE,
        matched=counts['matched'],
        not_listed=counts['not_listed'],
        unknown_ip=counts['unknown_ip'],
        incomplete=counts['incomplete'],
        no_data=counts['no_data'],
        families=dict(
            ipv4=dict(matched=families[4]['matched'], not_listed=families[4]['not_listed']),
            ipv6=dict(matched=families[6]['matched'], not_listed=families[6]['not_listed']),
        ),
        unique_ips=dict(matched=len(unique_ips['matched']), not_listed=len(unique_ips['not_listed'])),
    )


def _uniform(items, *, list_state, item_state, error=None):
    for item in items:
        item['blacklist_overlap'] = item_state
    counts = {key: 0 for key in ITEM_STATES}
    counts[item_state] = len(items)
    families = {4: dict(matched=0, not_listed=0), 6: dict(matched=0, not_listed=0)}
    unique_ips = dict(matched=set(), not_listed=set())
    return _result(list_state, error, counts, families, unique_ips)


def evaluate(items, endpoints, connections, *, denylist_path=None):
    """Compare saved literal entry IPs against an explicit local IP/CIDR denylist."""
    path, path_error = _resolve_source(connections, denylist_path=denylist_path)
    if path_error is not None:
        return _uniform(items, list_state='corrupt', item_state='incomplete', error=path_error)
    if path is None:
        return _uniform(items, list_state='missing', item_state='no_data')

    deadline = time.monotonic() + MAX_SECONDS
    text, stamp, read_state, read_error = _read_file(path, deadline)
    if read_state == 'missing':
        return _uniform(items, list_state='missing', item_state='no_data')
    if read_state != 'ok':
        return _uniform(items, list_state='corrupt', item_state='incomplete', error=read_error)

    rules, parse_state, parse_error = _parse_text(text, deadline)
    if parse_state == 'empty':
        return _uniform(items, list_state='empty', item_state='no_data')
    if parse_state != 'ready':
        return _uniform(items, list_state='corrupt', item_state='incomplete', error=parse_error)

    counts = {key: 0 for key in ITEM_STATES}
    families = {4: dict(matched=0, not_listed=0), 6: dict(matched=0, not_listed=0)}
    unique_ips = dict(matched=set(), not_listed=set())
    cache = {}
    statuses = []
    for _, endpoint in zip(items, endpoints, strict=True):
        if endpoint is None:
            status = 'incomplete'
        else:
            ip = network_facts.endpoint_ip(endpoint)
            if ip is None:
                status = 'unknown_ip'
            else:
                hit = cache.get(ip)
                if hit is None:
                    hit = cache[ip] = rules.contains(ip)
                status = 'matched' if hit else 'not_listed'
                families[ip.version][status] += 1
                unique_ips[status].add(ip)
        counts[status] += 1
        statuses.append(status)

    after, after_state, after_error = _lstat_stamp(path)
    if after_state != 'ok' or after != stamp:
        code = 'file_changed' if after_state in ('ok', 'missing') else after_error
        return _uniform(items, list_state='corrupt', item_state='incomplete', error=code)

    for item, status in zip(items, statuses, strict=True):
        item['blacklist_overlap'] = status
    return _result('ready', None, counts, families, unique_ips)
