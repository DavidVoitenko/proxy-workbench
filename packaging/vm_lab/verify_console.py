"""Verify one finished PWBTEST/1 console log, without starting or contacting a VM.

Continuity here means equality at the observation points. Sampling cannot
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
_BYTES = re.compile(rb'0|[1-9][0-9]{0,19}')
_DROPS = re.compile(rb'0|[1-9][0-9]{0,8}')


def _pair(stage):
    return ((b'rx_' + stage, _BYTES), (b'tx_' + stage, _BYTES))


# None denotes a sampled process or interface number. Order is part of the wire format.
_BOOT = (
    (b'arch', b'aarch64'), (b'kernel', _KERNEL), (b'offline', b'1'), (b'tun_dev', b'1'),
)
_FIRST = (
    (b'pid_start', None), (b'if_start', None), (b'controller_start', b'verified'), (b'auth', b'401'),
    *_pair(b'start'), *_pair(b'a'), (b'provider_before', b'1'),
)
_FIREWALL_IPV4_LEGACY = (
    *_BOOT, (b'experiment', b'firewall'), (b'local_before', b'received'), (b'guard', b'armed'),
    *_FIRST, (b'core_exit', b'killed'), (b'fallback', b'loopback'), (b'drops_start', _DROPS),
    (b'drops_first', _DROPS), (b'drops_second', _DROPS), (b'guard_removed', b'1'),
    (b'local_after', b'received'), (b'cleanup', b'1'), (b'done', b'1'),
)
_FIREWALL_TCP_LEGACY = (
    *_BOOT, (b'experiment', b'firewall_dual'),
    (b'local_ip_before', b'received'), (b'local_ip6_before', b'received'), (b'guard', b'armed'),
    *_FIRST, (b'core_exit', b'killed'), (b'fallback_ip', b'loopback'), (b'fallback_ip6', b'loopback'),
    (b'drops_ip_start', _DROPS), (b'drops_ip6_start', _DROPS),
    (b'drops_ip_first', _DROPS), (b'drops_ip6_first', _DROPS),
    (b'drops_ip_second', _DROPS), (b'drops_ip6_second', _DROPS),
    (b'guard_removed', b'1'), (b'local_ip_after', b'received'), (b'local_ip6_after', b'received'),
    (b'cleanup', b'1'), (b'done', b'1'),
)
_FIREWALL = (
    *_BOOT, (b'experiment', b'firewall_tcp_udp'),
    (b'local_ip_before', b'received'), (b'local_udp_ip_before', b'received'),
    (b'local_ip6_before', b'received'), (b'local_udp_ip6_before', b'received'), (b'guard', b'armed'),
    *_FIRST, (b'core_exit', b'killed'), (b'fallback_ip', b'loopback'), (b'fallback_ip6', b'loopback'),
    *((b'drops_' + channel + b'_' + stage, _DROPS)
      for stage in (b'start', b'first', b'second') for channel in (b'ip', b'ip6', b'udp_ip', b'udp_ip6')),
    (b'guard_removed', b'1'),
    (b'local_ip_after', b'received'), (b'local_udp_ip_after', b'received'),
    (b'local_ip6_after', b'received'), (b'local_udp_ip6_after', b'received'),
    (b'cleanup', b'1'), (b'done', b'1'),
)
_FIELDS = (
    *_BOOT, *_FIRST,
    *_pair(b'provider'), *_pair(b'b'), (b'provider_after', b'1'),
    (b'if_after_provider', None), (b'pid_after_provider', None),
    (b'controller_provider', b'verified'),
    *_pair(b'reload'), *_pair(b'probes'), *_pair(b'c'),
    (b'if_after_reload', None), (b'pid_after_reload', None),
    (b'controller_reload', b'verified'),
    (b'udp_dns_reject', b'1'), (b'udp_443_reject', b'1'), (b'tcp_dns_reject', b'1'),
    (b'provider_attempts', b'0'), (b'ipv6', b'rejected'),
    (b'delivered', b'3'),
    *_pair(b'socks_bad_start'), *_pair(b'socks_bad_end'), (b'socks_bad_password', b'rejected'),
    *_pair(b'socks_good_start'), *_pair(b'socks_good_end'), (b'socks_auth', b'accepted'),
    (b'socks_delivered', b'1'), (b'if_after_socks', None), (b'pid_after_socks', None),
    (b'controller_socks', b'verified'),
    (b'cleanup', b'1'), (b'done', b'1'),
)


def _error(code):
    return dict(code=code, experiment_complete=False, tun_continuous=None, process_continuous=None)


def verify_console(raw: bytes, nonce: str, *, firewall=False, firewall_ipv4_legacy=False, firewall_tcp_legacy=False):
    """Return redacted conclusions and, only on success, guest interface deltas."""
    if type(nonce) is not str or not _NONCE.fullmatch(nonce):
        return _error('invalid_nonce')
    modes = (firewall, firewall_ipv4_legacy, firewall_tcp_legacy)
    if (any(type(value) is not bool for value in modes) or sum(modes) > 1
            or type(raw) is not bytes or len(raw) > MAX_BYTES):
        return _error('invalid_capture')
    expected_nonce = nonce.encode('ascii')
    fields = _FIELDS
    if firewall:
        fields = _FIREWALL
    elif firewall_ipv4_legacy:
        fields = _FIREWALL_IPV4_LEGACY
    elif firewall_tcp_legacy:
        fields = _FIREWALL_TCP_LEGACY
    drops = {}
    index = 0
    samples = {}
    counters = {}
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
        if index >= len(fields) or name != fields[index][0]:
            return _error('unexpected_metric')
        _, expected = fields[index]
        if expected is None:
            if not _NUMBER.fullmatch(value) or int(value) > 2**31 - 1:
                return _error('invalid_sample')
            samples[name] = value
        elif expected is _DROPS:
            channel, stage = name.rsplit(b'_', 1)
            previous = drops.get(channel, -1)
            if (not _DROPS.fullmatch(value) or (stage == b'start' and value != b'0')
                    or int(value) <= previous
                    or (channel.startswith(b'drops_udp_') and int(value) != previous + 1)):
                return _error('invalid_drop_count')
            drops[channel] = int(value)
        elif expected is _BYTES:
            if not _BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return _error('invalid_counter')
            direction, stage = name.split(b'_', 1)
            current = int(value)
            previous = counters.get(direction, 0)
            if current < previous:
                return _error('counter_decreased')
            # A request with a marker must move both directions. Rejected
            # probes must transmit but need not have incoming data.
            if current == previous and (stage in (b'a', b'b', b'c', b'socks_good_end')
                                        or direction == b'tx' and stage in (b'probes', b'socks_bad_end')):
                return _error('counter_stalled')
            counters[direction] = current
            if stage == b'start':
                samples[name] = current
        elif expected is _KERNEL:
            if len(value) > 64 or not expected.fullmatch(value):
                return _error('invalid_release')
        elif value != expected:
            return _error('unexpected_value')
        index += 1
    if index != len(fields):
        return _error('incomplete')
    if firewall:
        return dict(code='firewall_verified', experiment_complete=True,
                    guest_firewall_verified=True, families=['ipv4', 'ipv6'], transports=['tcp', 'udp'],
                    blocked_probes=8, local_deliveries=8, cleanup_confirmed=True)
    if firewall_tcp_legacy:
        return dict(code='firewall_verified', experiment_complete=True,
                    guest_firewall_verified=True, families=['ipv4', 'ipv6'],
                    blocked_probes=4, local_deliveries=4, cleanup_confirmed=True)
    if firewall_ipv4_legacy:
        return dict(code='firewall_verified', experiment_complete=True,
                    guest_firewall_verified=True, blocked_probes=2, local_deliveries=2, cleanup_confirmed=True)
    tun = len({v for k, v in samples.items() if k.startswith(b'if_')}) == 1
    process = len({v for k, v in samples.items() if k.startswith(b'pid_')}) == 1
    result = dict(code='stable' if tun and process else 'changed', experiment_complete=True,
                  tun_continuous=tun, process_continuous=process)
    if tun and process:
        result.update(guest_controller_verified=True,
                      guest_tun_rx_bytes=counters[b'rx'] - samples[b'rx_start'],
                      guest_tun_tx_bytes=counters[b'tx'] - samples[b'tx_start'])
    return result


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
    firewall = bool(argv) and argv[0] == '--firewall'
    legacy = bool(argv) and argv[0] == '--firewall-ipv4-legacy'
    tcp_legacy = bool(argv) and argv[0] == '--firewall-tcp-legacy'
    if firewall or legacy or tcp_legacy:
        argv = argv[1:]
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
            report = verify_console(raw, argv[1], firewall=firewall, firewall_ipv4_legacy=legacy,
                                    firewall_tcp_legacy=tcp_legacy)
    print(json.dumps(report, sort_keys=True))
    if not report['experiment_complete']:
        return 2
    return 0 if report['code'] in ('stable', 'firewall_verified') else 1


if __name__ == '__main__':
    raise SystemExit(main())
