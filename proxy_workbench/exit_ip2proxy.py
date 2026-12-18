"""Optional, informational IP2Proxy PX10 IPv4 snapshot for the Desktop review."""
from __future__ import annotations

from array import array
from bisect import bisect_left
import csv
import hashlib
import io
import ipaddress
from pathlib import Path
import threading


_SIGNALS = ('RES', 'WEB', 'PUB', 'TOR')
_index_lock = threading.Lock()
_cached = None


def _build_index(raw):
    # Keep only numeric ranges and a flag byte, never queried IPs or CSV text.
    # Validate the entire file before publishing a new snapshot.
    starts, ends, flags = array('I'), array('I'), bytearray()
    previous = -1
    with io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8-sig', newline='') as stream:
        for fields in csv.reader(stream, strict=True):
            if len(fields) != 14 or not all(
                    value.isascii() and value.isdecimal() and len(value) <= 10 for value in fields[:2]):
                raise ValueError
            start, end = map(int, fields[:2])
            kind = fields[2]
            if not previous < start <= end < 2**32 or kind not in (
                    'RES', 'WEB', 'PUB', 'TOR', 'DCH', 'SES', 'VPN', 'CPN', 'EPN', 'AIC'):
                raise ValueError
            previous = end
            if kind in _SIGNALS:
                starts.append(start)
                ends.append(end)
                flags.append(_SIGNALS.index(kind) + (4 if 'BOTNET' in fields[13].split('/') else 0))
    if previous < 0:
        raise ValueError
    return starts, ends, flags


def _matches(raw, ips, digest):
    global _cached
    # A pin alone is insufficient. The caller has just verified the complete
    # file, including on a cache hit. Share at most one parsed vendor table.
    with _index_lock:
        if _cached is None or _cached[0] != digest:
            _cached = digest, _build_index(raw)
        starts, ends, flags = _cached[1]
    result = {}
    for ip in set(ips):
        if ':' in ip:
            result[ip] = dict(signal='ipv6')
            continue
        address = int(ipaddress.IPv4Address(ip))
        index = bisect_left(ends, address)
        if index < len(starts) and starts[index] <= address:
            result[ip] = dict(signal=_SIGNALS[flags[index] & 3], botnet=bool(flags[index] & 4))
        else:
            result[ip] = dict(signal='none')
    return result


def annotate(data, entries):
    """Attach only fixed codes. No paths, provider text or IPs go to the tab."""
    if not entries:
        return
    pin = Path(data) / 'ip2proxy-px10.sha256'
    try:
        pin.lstat()
    except FileNotFoundError:
        return
    except OSError:
        for _, item in entries:
            item['local'] = dict(signal='error')
        return
    from . import workspace_transfer as files
    try:
        expected = files._read_regular_file(files._local_path(pin), 128)[0].strip().lower()
        path = files._local_path(pin.with_suffix('.csv'))
        raw = files._read_regular_file(path, 32 * 2**20)[0]
        if hashlib.sha256(raw).hexdigest().encode('ascii') != expected:
            raise ValueError
        matches = _matches(raw, [ip for ip, _ in entries], expected)
    except (files.WorkspaceTransferError, OSError, ValueError, csv.Error):
        matches = {}
    for ip, item in entries:
        item['local'] = matches.get(ip, dict(signal='error'))
