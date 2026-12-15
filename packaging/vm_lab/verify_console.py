"""Verify one finished PWBTEST/1 console log, without starting or contacting a VM.

Continuity here means equality at the three observation points. Sampling cannot
rule out index/PID reuse between them. The host must supply its own run nonce
and ensure a clean VM exit. A console transcript alone cannot attest isolation.
"""
import io
import json
import os
import re
import stat
import sys


MAX_BYTES = 8 * 1024 * 1024
_NONCE = re.compile(r'[0-9a-f]{32}')
_KERNEL = re.compile(rb'[0-9]+\.[0-9]+\.[0-9]+[A-Za-z0-9._+-]*')
_NUMBER = re.compile(rb'[1-9][0-9]{0,9}')
# None denotes a sampled process or interface number. Order is part of the wire format.
_FIELDS = (
    (b'arch', b'aarch64'), (b'kernel', _KERNEL), (b'offline', b'1'), (b'tun_dev', b'1'),
    (b'pid_start', None), (b'if_start', None), (b'auth', b'401'),
    (b'provider_before', b'1'), (b'provider_after', b'1'),
    (b'if_after_provider', None), (b'pid_after_provider', None),
    (b'if_after_reload', None), (b'pid_after_reload', None),
    (b'udp_dns_reject', b'1'), (b'udp_443_reject', b'1'), (b'tcp_dns_reject', b'1'),
    (b'provider_attempts', b'0'), (b'ipv6', b'rejected'),
    (b'delivered', b'3'),
    (b'socks_bad_password', b'rejected'), (b'socks_auth', b'accepted'),
    (b'socks_delivered', b'1'), (b'cleanup', b'1'), (b'done', b'1'),
)


def _error(code):
    return dict(code=code, experiment_complete=False, tun_continuous=None, process_continuous=None)


def verify_console(raw: bytes, nonce: str):
    """Report only fixed codes and conclusions. Never echo guest or host input."""
    if type(nonce) is not str or not _NONCE.fullmatch(nonce):
        return _error('invalid_nonce')
    if type(raw) is not bytes or len(raw) > MAX_BYTES:
        return _error('invalid_capture')
    expected_nonce = nonce.encode('ascii')
    index = 0
    samples = {}
    for line in io.BytesIO(raw):
        # Ignore arbitrary boot noise, but never salvage a protocol record
        # embedded in other output or accept an unterminated final marker.
        if b'PWBTEST' not in line:
            continue
        if not line.endswith(b'\n') or len(line) > 160:
            return _error('invalid_record')
        parts = line[:-1].removesuffix(b'\r').split(b' ')
        if len(parts) != 4 or parts[0] != b'PWBTEST/1':
            return _error('invalid_record')
        _, run, name, value = parts
        if run != expected_nonce:
            return _error('wrong_run')
        if name == b'fail':
            return _error('guest_failure')
        if index >= len(_FIELDS) or name != _FIELDS[index][0]:
            return _error('unexpected_metric')
        _, expected = _FIELDS[index]
        if expected is None:
            if not _NUMBER.fullmatch(value) or int(value) > 2**31 - 1:
                return _error('invalid_sample')
            samples[name] = value
        elif expected is _KERNEL:
            if len(value) > 64 or not expected.fullmatch(value):
                return _error('invalid_release')
        elif value != expected:
            return _error('unexpected_value')
        index += 1
    if index != len(_FIELDS):
        return _error('incomplete')
    tun = samples[b'if_start'] == samples[b'if_after_provider'] == samples[b'if_after_reload']
    process = samples[b'pid_start'] == samples[b'pid_after_provider'] == samples[b'pid_after_reload']
    return dict(code='stable' if tun and process else 'changed', experiment_complete=True,
                tun_continuous=tun, process_continuous=process)


def _read_capture(path):
    """Require a bounded regular file and reject changes detected during reading."""
    path = os.fsdecode(path)
    if path.replace('\\', '/').startswith('//'):
        raise ValueError
    before = os.lstat(path)
    if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_BYTES:
        raise ValueError
    flags = (os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
             | getattr(os, 'O_BINARY', 0))
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        if not os.path.samestat(before, os.fstat(stream.fileno())):
            raise ValueError
        data = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
    if not len(data) == before.st_size == after.st_size or before.st_mtime_ns != after.st_mtime_ns:
        raise ValueError
    return data


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 3 or argv[0] != '--nonce':
        report = _error('invalid_arguments')
    elif not _NONCE.fullmatch(argv[1]):
        report = _error('invalid_nonce')
    else:
        try:
            raw = _read_capture(argv[2])
        except (OSError, ValueError):
            report = _error('unreadable_capture')
        else:
            report = verify_console(raw, argv[1])
    print(json.dumps(report, sort_keys=True))
    if not report['experiment_complete']:
        return 2
    return 0 if report['code'] == 'stable' else 1


if __name__ == '__main__':
    raise SystemExit(main())
