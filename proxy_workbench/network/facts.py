"""Validate and index an operator-supplied local IP facts CSV. No downloads or DNS."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
import csv
from functools import lru_cache
import gzip
import ipaddress
import json
from operator import itemgetter
import os
from pathlib import Path
import re
import stat
import threading
import time
import zlib


ENV_NAME = 'PROXY_WORKBENCH_NETWORK_FACTS'
TYPES = ('mobile', 'hosting', 'residential', 'isp', 'unknown')
_ENDPOINT = re.compile(r'(?:(?:https?|socks4a?|socks5h?)://)?(?:\[([a-f0-9:.]+)\]|([0-9.]+)):(\d{1,5})',
                       re.ASCII | re.IGNORECASE)
MAX_ROWS = 250_000
MAX_BYTES = 64 * 1024 * 1024
MAX_LINE = 16 * 1024
MAX_SECONDS = 8.0
MAX_ITEMS_BYTES = 8 * 1024 * 1024
_LOCK = threading.Lock()
_START = itemgetter(0)


class FactError(ValueError):
    """Only a stable code and optional input line may leave the reader."""

    def __init__(self, code, line=None):
        super().__init__(code)
        self.code, self.line = code, line


def _path(value, *, absolute=False):
    text = os.fspath(value)
    if (not isinstance(text, str) or not text or not text.isprintable()
            or '://' in text or text.startswith(('//', '\\\\'))):
        raise FactError('local_file_required')
    path = Path(text)
    if absolute and not path.is_absolute():
        raise FactError('absolute_path_required')
    return path


def _stamp(path, limit=MAX_BYTES):
    try:
        info = path.lstat()
    except OSError:
        raise FactError('file_unavailable') from None
    if not stat.S_ISREG(info.st_mode):
        raise FactError('local_file_required')
    if info.st_size > limit:
        raise FactError('file_limit')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _lines(stream, deadline):
    size = 0
    while raw := stream.readline(MAX_LINE + 1):
        if time.monotonic() >= deadline:
            raise FactError('time_limit')
        if len(raw) > MAX_LINE or size + len(raw) > MAX_BYTES:
            raise FactError('file_limit')
        if b'\x00' in raw:
            raise FactError('invalid_csv')
        yield raw.decode('utf-8' if size else 'utf-8-sig')
        size += len(raw)


def _flag(text, line):
    value = text.strip().lower()
    if not value:
        return None
    if value in ('true', '1'):
        return True
    if value in ('false', '0'):
        return False
    raise FactError('invalid_flag', line)


def _kind(row, line):
    flags = {kind: _flag(row.get('is_' + kind, ''), line) for kind in ('mobile', 'hosting', 'residential')}
    category = row.get('as_type', '').strip().lower()
    if category and not re.fullmatch('[a-z][a-z0-9_-]{0,31}', category):
        raise FactError('invalid_as_type', line)
    declared = row.get('network_type', '').strip().lower()
    if declared and declared not in TYPES:
        raise FactError('invalid_network_type', line)
    signals = {kind for kind, present in flags.items() if present}
    if declared and declared != 'unknown':
        signals.add(declared)
    # A broad AS category alone is not independent range-level evidence.
    explicit = bool(signals)
    if category == 'hosting':
        signals.add('hosting')
    if len(signals) > 1 or any(flags.get(kind) is False for kind in signals):
        return 'unknown', True, False
    if signals:
        return signals.pop(), False, explicit
    # An ISP can operate several types of networks. No type can be inferred
    # from a missing flag, a negative flag or the name of the organization.
    return ('isp' if category == 'isp' else 'unknown'), False, False


def type_counts(counts):
    """Keep the original four counters for inventories without residential evidence."""
    return {key: counts[key] for key in TYPES if key != 'residential' or counts[key]}


def endpoint_ip(proxy):
    """Parse only a literal endpoint without credentials, path, query or zone."""
    if not isinstance(proxy, str) or len(proxy) > 512:
        return None
    match = _ENDPOINT.fullmatch(proxy)
    if not match or not 1 <= int(match[3]) <= 65535:
        return None
    try:
        if match[1]:
            ip = ipaddress.IPv6Address(match[1])
            return ip.ipv4_mapped or ip
        return ipaddress.IPv4Address(match[2])
    except ValueError:
        return None


def _literal(address):
    if type(address) in (ipaddress.IPv4Address, ipaddress.IPv6Address):
        ip = address
    elif isinstance(address, str) and len(address) <= 64:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return None
    else:
        return None
    if ip.version == 6:
        return None if ip.scope_id else ip.ipv4_mapped or ip
    return ip


def _range(value, line):
    try:
        if '%' in value or not re.fullmatch(r'[0-9a-fA-F.:]+/[0-9]{1,3}', value):
            raise ValueError
        net = ipaddress.ip_network(value, strict=True)
        if net.version == 6 and net.network_address.ipv4_mapped:
            net = ipaddress.ip_network((net.network_address.ipv4_mapped, net.prefixlen - 96))
        return net
    except ValueError:
        raise FactError('invalid_network', line) from None


class NetworkFacts:
    """One validated, non-overlapping interval index for each address family."""

    def __init__(self, reader):
        header = [s.strip().lower() for s in next(reader, [])]
        if (len(header) > 128 or not all(header) or len(set(header)) != len(header)
                or not {'network', 'asn', 'as_name'} <= set(header)):
            raise FactError('invalid_header', 1)
        self._ranges = {4: [], 6: []}
        self.rows = self.conflicts = self.with_asn = 0
        self.types = Counter()
        names = {}
        for record in reader:
            if not record:
                continue
            line = reader.line_num
            if len(record) != len(header):
                raise FactError('invalid_columns', line)
            if self.rows >= MAX_ROWS:
                raise FactError('row_limit', line)
            row = dict(zip(header, record))
            net = _range(row['network'].strip(), line)
            number = row['asn'].strip().upper()
            asn = None
            if number:
                digits = number.removeprefix('AS')
                if not re.fullmatch('[0-9]{1,10}', digits) or not 0 < int(digits) < 2**32:
                    raise FactError('invalid_asn', line)
                asn = int(digits)
                self.with_asn += 1
            org = row['as_name'].strip()
            if len(org) > 200 or not org.isprintable():
                raise FactError('invalid_as_name', line)
            kind, conflict, explicit = _kind(row, line)
            self.conflicts += int(conflict)
            self.types[kind] += 1
            self._ranges[net.version].append((int(net.network_address), int(net.broadcast_address),
                                              asn, names.setdefault(org, org), kind, explicit))
            self.rows += 1
        if not self.rows:
            raise FactError('empty_file')
        for ranges in self._ranges.values():
            ranges.sort(key=_START)
            previous = -1
            for first, last, *_ in ranges:
                if first <= previous:
                    raise FactError('overlapping_networks')
                previous = last

    @classmethod
    def from_file(cls, value):
        path = _path(value)
        before = _stamp(path)
        deadline = time.monotonic() + MAX_SECONDS
        opener = gzip.open if path.suffix.lower() == '.gz' else open
        try:
            with opener(path, 'rb') as stream:
                db = cls(csv.reader(_lines(stream, deadline), strict=True))
        except (csv.Error, UnicodeError, EOFError, zlib.error, gzip.BadGzipFile):
            raise FactError('invalid_csv') from None
        except OSError:
            raise FactError('file_unavailable') from None
        if time.monotonic() >= deadline:
            raise FactError('time_limit')
        if _stamp(path) != before:
            raise FactError('file_changed')
        db.revision = before
        return db

    def _record(self, address):
        # The report passes an already parsed literal. Never let ip_address
        # reinterpret a JSON boolean, number or packed bytes as a host.
        ip = _literal(address)
        if ip is None:
            return None
        ranges, value = self._ranges[ip.version], int(ip)
        index = bisect_right(ranges, value, key=_START) - 1
        if index < 0 or value > ranges[index][1]:
            return None
        return ranges[index]

    def explicit_type(self, address):
        """Only positive per-range evidence can corroborate another local file."""
        record = self._record(address)
        return bool(record and record[5])

    def lookup(self, address):
        record = self._record(address)
        if record is None:
            return None
        _, _, asn, org, kind, _ = record
        return dict(asn=asn, org=org, network_type=kind)


def local_asn(lookup, ip):
    """Read an optional local ASN index. Its guessed hosting flag is not evidence."""
    try:
        value = lookup(str(ip)) if lookup else None
        number = value.get('asn') if isinstance(value, dict) else None
        if type(number) is int and 0 < number < 2**32:
            return number, value.get('org')
    except (OSError, ValueError, TypeError, LookupError, OverflowError, RuntimeError):
        pass
    return None, ''


def _type_for_ip(ip, facts, asn_lookup):
    record = facts.lookup(ip) if facts is not None and ip is not None else None
    if not record:
        return 'unknown'
    if record['asn'] and asn_lookup is not None:
        number, _ = local_asn(asn_lookup, ip)
        if number and number != record['asn']:
            return 'unknown'
    return record['network_type']


def _input_ip(address):
    if isinstance(address, str) and ('://' in address or address.startswith('[')):
        return endpoint_ip(address)
    return _literal(address) or endpoint_ip(address)


def network_type(address, facts, *, asn_lookup=None):
    """Return only the local classification for a literal IP or proxy endpoint."""
    if facts is None:
        return 'unknown'
    return _type_for_ip(_input_ip(address), facts, asn_lookup)


def lookup_types(addresses, facts, *, asn_lookup=None):
    """One result per input in order. Never retain addresses between batches."""
    if facts is None:
        return ['unknown' for _ in addresses]
    cache = {}
    result = []
    for address in addresses:
        ip = _input_ip(address)
        if ip not in cache:
            cache[ip] = _type_for_ip(ip, facts, asn_lookup)
        result.append(cache[ip])
    return result


@lru_cache(maxsize=1)
def _cached(path, stamp):
    # A rejected large file should not be parsed again on every GUI refresh.
    try:
        return NetworkFacts.from_file(path), None
    except FactError as exc:
        return None, exc.code


def configured():
    """Only the process environment can opt in. Never take a path from the GUI."""
    raw = os.environ.get(ENV_NAME)
    with _LOCK:
        if not raw:
            _cached.cache_clear()
            return None, None
        try:
            path = _path(raw, absolute=True)
            return _cached(path, _stamp(path))
        except FactError as exc:
            return None, exc.code


def status(facts, error=None):
    if facts is None:
        return dict(state='error' if error else 'disabled', rows=0, error=error, conflicts=0)
    return dict(state='ready', rows=facts.rows, error=None, conflicts=facts.conflicts)


def _items(value):
    path = _path(value)
    _stamp(path, MAX_ITEMS_BYTES)
    try:
        with path.open('rb') as stream:
            raw = stream.read(MAX_ITEMS_BYTES + 1)
        if len(raw) > MAX_ITEMS_BYTES:
            raise FactError('file_limit')
        data = json.loads(raw.decode('utf-8-sig'))
    except FactError:
        raise
    except (OSError, ValueError, RecursionError):
        raise FactError('invalid_items') from None
    rows = data.get('items') if isinstance(data, dict) else data
    if not isinstance(rows, list) or not all(isinstance(item, dict) for item in rows):
        raise FactError('invalid_items')
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('validate', 'report'):
        command = commands.add_parser(name)
        command.add_argument('file', help='Local UTF-8 CSV or CSV.gz file')
        if name == 'report':
            command.add_argument('--items', required=True, help='Local private inventory JSON')
    args = parser.parse_args(argv)
    try:
        facts = NetworkFacts.from_file(args.file)
        if args.command == 'validate':
            result = dict(status(facts), network_types=type_counts(facts.types))
        else:
            from . import overlap as network_overlap
            result = network_overlap.report(_items(args.items), facts=facts)
    except FactError as exc:
        print(json.dumps(dict(state='error', error=exc.code, line=exc.line)))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
