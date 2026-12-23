"""Optional, pinned IP2Proxy PX10 IPv4 snapshot for the Desktop review."""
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
# Public decimal-range sample at ip2location/sample-databases, 9359d9eb.
_SAMPLE = b'720e8e1419b84d6fc1b80c746f6d841b7588746895b0a467558cab6232bb2645'
_index_lock = threading.Lock()
_cached = None


def _build_index(raw):
    # Keep numeric ranges, flags and relative age, never queried IPs or CSV text.
    # Validate the entire file before publishing a new snapshot.
    starts, ends, flags, ages = array('I'), array('I'), bytearray(), bytearray()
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
                age = fields[12]
                # Last Seen is relative to the publisher's snapshot. Zero is
                # our sentinel for unknown. File timestamps have no bearing.
                ages.append(int(age) if (age.isascii() and age.isdecimal()
                                         and len(age) <= 3 and int(age) <= 255) else 0)
    if previous < 0:
        raise ValueError
    return starts, ends, flags, ages


def _matches(raw, ips, digest):
    global _cached
    # A pin alone is insufficient. The caller has just verified the complete
    # file, including on a cache hit. Share at most one parsed vendor table.
    with _index_lock:
        if _cached is None or _cached[0] != digest:
            _cached = digest, _build_index(raw)
        starts, ends, flags, ages = _cached[1]
    result = {}
    sample = digest == _SAMPLE
    for ip in set(ips):
        if ':' in ip:
            result[ip] = dict(signal='ipv6', sample=sample)
            continue
        address = int(ipaddress.IPv4Address(ip))
        index = bisect_left(ends, address)
        if index < len(starts) and starts[index] <= address:
            result[ip] = dict(signal=_SIGNALS[flags[index] & 3], botnet=bool(flags[index] & 4),
                              days=ages[index] or None, sample=sample)
        else:
            result[ip] = dict(signal='none', sample=sample)
    return result


def annotate(data, entries):
    """Return a server-only pin for revalidation. Never send provider text to the tab."""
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
    from proxy_workbench.workspace import transfer as files
    try:
        pin = files._local_path(pin)
        text, pin_info = files._read_regular_file(pin, 128)
        expected = text.strip().lower()
        path = files._local_path(pin.with_suffix('.csv'))
        raw, info = files._read_regular_file(path, 32 * 2**20)
        if hashlib.sha256(raw).hexdigest().encode('ascii') != expected:
            raise ValueError
        matches = _matches(raw, [ip for ip, _ in entries], expected)
        # Parsing can take longer than either read. Bind consent to both
        # original local files, including a replacement with identical bytes.
        def stamp(value):
            return value.st_dev, value.st_ino, value.st_size, value.st_ctime_ns, value.st_mtime_ns

        evidence = expected, stamp(pin_info), stamp(info)
        if evidence[1:] != (stamp(pin.lstat()), stamp(path.lstat())):
            raise ValueError
    except (files.WorkspaceTransferError, OSError, ValueError, csv.Error):
        matches = {}
        evidence = None
    for ip, item in entries:
        item['local'] = matches.get(ip, dict(signal='error'))
    return evidence
