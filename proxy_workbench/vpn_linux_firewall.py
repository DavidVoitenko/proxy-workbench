"""Read-only check of the reviewed Linux guard. Also runs standalone under python3 -I -S."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time


_BASE = Path('/etc/proxy-workbench')
_RECEIPT = Path('/run/proxy-workbench-firewall.json')
_MAX_AGE_NS = 30_000_000_000


def _trusted(path):
    for directory in reversed(path.parents):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o6022
            or info.st_nlink != 1 or info.st_size > 4096):
        raise ValueError
    return info


def _read(path):
    info = _trusted(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        raw = stream.read(4097)
        after = _trusted(path)
        if (len(raw) != info.st_size or not os.path.samestat(info, os.fstat(stream.fileno()))
                or not os.path.samestat(info, after) or after.st_ctime_ns != info.st_ctime_ns):
            raise ValueError
        return raw.decode('ascii')


def _query(*command):
    process = subprocess.run(command, env={'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'},
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=3, check=True)
    if process.stderr or len(process.stdout) > 65536:
        raise ValueError
    return process.stdout.decode('ascii')


def _binding():
    # The operator can stat the private pair but need not read it or the profile.
    invocation = _query('/usr/bin/systemctl', '--system', '--no-pager', '--no-ask-password',
                        'show', '--property=InvocationID', '--value', 'proxy-workbench-guard.service').strip()
    if not re.fullmatch('[a-f0-9]{32}', invocation) or int(invocation, 16) == 0:
        raise ValueError
    parts = [Path('/proc/sys/kernel/random/boot_id').read_text('ascii'), invocation]
    for namespace in ('net', 'user'):
        info = os.stat('/proc/self/ns/' + namespace)
        parts.append((info.st_dev, info.st_ino))
    for name in ('guard.sha256', 'enable.nft', 'remove.nft'):
        info = _trusted(_BASE / name)
        parts.append((info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size))
    return hashlib.sha256(json.dumps(parts).encode('ascii')).hexdigest()


def _approved():
    """Only the exact reviewed pair from vpn_linux_guard.plan, including both pins."""
    enable, remove = (_read(_BASE / name) for name in ('enable.nft', 'remove.nft'))
    pins = ''.join(f"{hashlib.sha256(data.encode('ascii')).hexdigest()}  {_BASE / name}\n"
                   for name, data in (('enable.nft', enable), ('remove.nft', remove)))
    if _read(_BASE / 'guard.sha256') != pins:
        raise ValueError
    match = re.search(r' meta skuid ([1-9][0-9]{0,9}) ip daddr ([0-9.]{7,15}) tcp dport ([1-9][0-9]{0,4}) ', enable)
    if not match:
        raise ValueError
    uid, host, port = match.groups()
    address = ipaddress.IPv4Address(host)
    if (int(uid) >= 2**32 - 1 or int(uid) == 65534 or int(port) > 65535
            or not address.is_global or address.is_multicast or address.is_reserved
            or host == '168.63.129.16' or host.startswith(('192.0.0.', '192.88.99.'))):
        raise ValueError
    tag = hashlib.sha256(f'{uid}/{host}:{port}'.encode('ascii')).hexdigest()[:20]
    table = 'pwb_' + tag
    chain = 'type filter hook output priority 0; policy drop;'
    rules = ['oifname "lo" counter accept', 'oifname "pwbtun0" counter accept',
             f'meta skuid {uid} ip daddr {host} tcp dport {port} counter accept', 'counter drop']
    expected = (f'create table inet {table}\nadd chain inet {table} output {{ {chain} }}\n'
                + ''.join(f'add rule inet {table} output {rule}\n' for rule in rules))
    if enable != expected or remove != f'delete table inet {table}\n':
        raise ValueError
    return table, [f'table inet {table} {{', 'chain output {', chain, *rules, '}', '}']


def _check_table():
    table, expected = _approved()
    # Full numeric rendering includes table flags (notably dormant). Ignore only
    # indentation, blank lines and the two volatile numbers on each counter.
    raw = _query('/usr/sbin/nft', '-n', 'list', 'table', 'inet', table)
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    return [re.sub(r'counter packets [0-9]+ bytes [0-9]+ ', 'counter ', line) for line in lines] == expected


def _now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _capture():
    if len(sys.argv) != 1 or sys.platform != 'linux' or os.getuid() != 0 or os.geteuid() != 0:
        return 2
    try:
        binding = _binding()
        started = _now()
        verified = _check_table()
        if binding != _binding() or not 0 <= _now() - started <= _MAX_AGE_NS:
            return 2
    except (OSError, ValueError, subprocess.SubprocessError):
        return 2
    print(json.dumps(dict(version=1, binding=binding, started=started, verified=verified)))
    return 0 if verified else 1


def snapshot():
    """Validate an administrator's snapshot, never a user-selected file."""
    try:
        raw = _read(_RECEIPT)
        receipt = json.loads(raw)
        if (not isinstance(receipt, dict) or set(receipt) != {'version', 'binding', 'started', 'verified'}
                or raw != json.dumps(receipt) + '\n' or type(receipt['version']) is not int
                or receipt['version'] != 1 or type(receipt['started']) is not int
                or type(receipt['verified']) is not bool):
            return 'unknown', None
        if receipt['binding'] != _binding() or raw != _read(_RECEIPT):
            return 'stale', None
        age = _now() - receipt['started']
        if not 0 <= age <= _MAX_AGE_NS:
            return 'stale', None
        return ('matched' if receipt['verified'] else 'mismatch'), age // 1_000_000
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        return 'unknown', None


if __name__ == '__main__':
    raise SystemExit(_capture())
