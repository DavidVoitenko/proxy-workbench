"""Verify one finished PWBTEST/1 console log, without starting or contacting a VM.

Continuity here means equality at the observation points. Sampling cannot
rule out index/PID reuse between them. The host must supply its own run nonce
and ensure a clean VM exit. A console transcript alone cannot attest isolation.
"""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import stat
import sys


# This verifier runs as a standalone file under -I -S as well as by file import.
# Resolve only its own siblings, independently of the caller's search path.
_spec = importlib.util.spec_from_file_location(
    'console_receipts', Path(__file__).resolve().with_name('console_receipts.py'))
receipts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(receipts)
schema = receipts.schema


MAX_BYTES = 8 * 1024 * 1024
_NONCE = re.compile(r'[0-9a-f]{32}')


def verify_console(raw: bytes, nonce: str, *, firewall=False, firewall_ipv4_legacy=False,
                   firewall_tcp_legacy=False, tun_legacy=False, recovery=False, udp_check=False,
                   transfer_check=False, lifecycle_check=False, auth_check=False, dns_check=False, pool_check=False,
                   https_check=False, socks_check=False, link_check=False, link_supervisor=False, policy_check=False,
                   policy_reload=False, country_check=False, pool_loss=False, process_check=False, service_check=False,
                   service_disconnect=False, service_apply=False, service_interactive=False, home_check=False, dot_check=False,
                   dot6_check=False):
    """Return redacted conclusions and, only on success, guest interface deltas."""
    def fail(code, *, phase=None, reason=None):
        if recovery:
            return receipts._recovery_error(code, phase=phase or schema._recovery_phase(index), reason=reason)
        if udp_check:
            return receipts._udp_check_error(code)
        if transfer_check:
            return receipts._transfer_check_error(code)
        if lifecycle_check:
            return receipts._lifecycle_check_error(code, phase=phase or schema._lifecycle_phase(index), reason=reason)
        if auth_check:
            return receipts._auth_check_error(code, phase=phase or schema._auth_phase(index), reason=reason)
        if dns_check:
            return receipts._dns_check_error(code, phase=phase or schema._dns_phase(index), reason=reason)
        if link_supervisor:
            return receipts._supervisor_error(code)
        if link_check:
            return receipts._link_error(code)
        if home_check:
            return receipts._home_error(code)
        if service_interactive:
            return receipts._interactive_error(code)
        if service_apply:
            return receipts._apply_error(code)
        if service_disconnect:
            return receipts._disconnect_error(code)
        if service_check:
            return receipts._service_error(code)
        if process_check:
            return receipts._process_error(code)
        if pool_loss:
            return receipts._pool_loss_error(code)
        if country_check:
            return receipts._country_error(code)
        if policy_reload:
            return receipts._policy_reload_error(code)
        if policy_check:
            return receipts._policy_check_error(code)
        if socks_check:
            return receipts._socks_check_error(code)
        if dot_check or dot6_check:
            return receipts._dot_error(code)
        if https_check:
            return receipts._https_check_error(code)
        if pool_check:
            return receipts._pool_check_error(code)
        return receipts._error(code)

    if type(nonce) is not str or not _NONCE.fullmatch(nonce):
        if recovery is True:
            return receipts._recovery_error('invalid_nonce', phase='capture')
        if udp_check is True:
            return receipts._udp_check_error('invalid_nonce')
        if transfer_check is True:
            return receipts._transfer_check_error('invalid_nonce')
        if lifecycle_check is True:
            return receipts._lifecycle_check_error('invalid_nonce', phase='capture')
        if auth_check is True:
            return receipts._auth_check_error('invalid_nonce', phase='capture')
        if dns_check is True:
            return receipts._dns_check_error('invalid_nonce', phase='capture')
        if pool_check is True:
            return receipts._pool_check_error('invalid_nonce')
        if dot_check is True or dot6_check is True:
            return receipts._dot_error('invalid_nonce')
        if https_check is True:
            return receipts._https_check_error('invalid_nonce')
        if socks_check is True:
            return receipts._socks_check_error('invalid_nonce')
        if link_check is True:
            return receipts._link_error('invalid_nonce')
        if link_supervisor is True:
            return receipts._supervisor_error('invalid_nonce')
        if policy_check is True:
            return receipts._policy_check_error('invalid_nonce')
        if policy_reload is True:
            return receipts._policy_reload_error('invalid_nonce')
        if country_check is True:
            return receipts._country_error('invalid_nonce')
        if pool_loss is True:
            return receipts._pool_loss_error('invalid_nonce')
        if process_check is True:
            return receipts._process_error('invalid_nonce')
        if service_check is True:
            return receipts._service_error('invalid_nonce')
        if service_disconnect is True:
            return receipts._disconnect_error('invalid_nonce')
        if service_apply is True:
            return receipts._apply_error('invalid_nonce')
        if service_interactive is True:
            return receipts._interactive_error('invalid_nonce')
        if home_check is True:
            return receipts._home_error('invalid_nonce')
        return receipts._error('invalid_nonce')
    modes = (
        firewall, firewall_ipv4_legacy, firewall_tcp_legacy, tun_legacy, link_check, link_supervisor, policy_check, policy_reload,
        country_check, pool_loss, process_check, service_check, service_disconnect, service_apply, service_interactive, home_check,
        recovery, udp_check, transfer_check, lifecycle_check, auth_check, dns_check, dot_check, dot6_check, pool_check, https_check, socks_check,
    )
    if (any(type(value) is not bool for value in modes) or sum(modes) > 1
            or type(raw) is not bytes or len(raw) > MAX_BYTES):
        if recovery is True:
            return receipts._recovery_error('invalid_capture', phase='capture')
        if udp_check is True:
            return receipts._udp_check_error('invalid_capture')
        if transfer_check is True:
            return receipts._transfer_check_error('invalid_capture')
        if lifecycle_check is True:
            return receipts._lifecycle_check_error('invalid_capture', phase='capture')
        if auth_check is True:
            return receipts._auth_check_error('invalid_capture', phase='capture')
        if dns_check is True:
            return receipts._dns_check_error('invalid_capture', phase='capture')
        if pool_check is True:
            return receipts._pool_check_error('invalid_capture')
        if dot_check is True or dot6_check is True:
            return receipts._dot_error('invalid_capture')
        if https_check is True:
            return receipts._https_check_error('invalid_capture')
        if socks_check is True:
            return receipts._socks_check_error('invalid_capture')
        if link_check is True:
            return receipts._link_error('invalid_capture')
        if link_supervisor is True:
            return receipts._supervisor_error('invalid_capture')
        if policy_check is True:
            return receipts._policy_check_error('invalid_capture')
        if policy_reload is True:
            return receipts._policy_reload_error('invalid_capture')
        if country_check is True:
            return receipts._country_error('invalid_capture')
        if pool_loss is True:
            return receipts._pool_loss_error('invalid_capture')
        if process_check is True:
            return receipts._process_error('invalid_capture')
        if service_check is True:
            return receipts._service_error('invalid_capture')
        if service_disconnect is True:
            return receipts._disconnect_error('invalid_capture')
        if service_apply is True:
            return receipts._apply_error('invalid_capture')
        if service_interactive is True:
            return receipts._interactive_error('invalid_capture')
        if home_check is True:
            return receipts._home_error('invalid_capture')
        return receipts._error('invalid_capture')
    expected_nonce = nonce.encode('ascii')
    fields = schema._FIELDS
    if firewall:
        fields = schema._FIREWALL
    elif firewall_ipv4_legacy:
        fields = schema._FIREWALL_IPV4_LEGACY
    elif firewall_tcp_legacy:
        fields = schema._FIREWALL_TCP_LEGACY
    elif tun_legacy:
        fields = schema._TUN_LEGACY
    elif recovery:
        fields = schema._RECOVERY
    elif link_check:
        fields = schema._LINK_CHECK
    elif link_supervisor:
        fields = schema._LINK_SUPERVISOR
    elif udp_check:
        fields = schema._UDP_CHECK
    elif transfer_check:
        fields = schema._TRANSFER_CHECK
    elif lifecycle_check:
        fields = schema._LIFECYCLE_CHECK
    elif auth_check:
        fields = schema._AUTH_CHECK
    elif dns_check:
        fields = schema._DNS_CHECK
    elif pool_check:
        fields = schema._POOL_CHECK
    elif pool_loss:
        fields = schema._POOL_LOSS
    elif process_check:
        fields = schema._PROCESS_CHECK
    elif service_check:
        fields = schema._SERVICE_CHECK
    elif service_disconnect:
        fields = schema._SERVICE_DISCONNECT
    elif service_apply:
        fields = schema._SERVICE_APPLY
    elif home_check:
        fields = schema._HOME_CHECK
    elif service_interactive:
        trace = schema._interactive_trace(raw, expected_nonce)
        if trace is None:
            return receipts._interactive_error('invalid_control_trace')
        fields, commands = trace
    elif dot_check or dot6_check:
        fields = schema._dot_fields(dot6_check)
    elif https_check:
        fields = schema._HTTPS_CHECK
    elif socks_check:
        fields = schema._SOCKS_CHECK
    elif policy_check:
        fields = schema._POLICY_CHECK
    elif policy_reload:
        fields = schema._POLICY_RELOAD
    elif country_check:
        fields = schema._COUNTRY_CHECK
    drops = {}
    index = 0
    samples = {}
    counters = {}
    stage_bytes = {}
    exit_metrics = {}
    udp_metrics = {}
    transfer_metrics = {}
    transfer_digests = {}
    lifecycle_metrics = {}
    lifecycle_fds = {}
    auth_metrics = {}
    auth_fds = {}
    dns_metrics = {}
    dns_fds = {}
    for line in io.BytesIO(raw):
        # Ignore arbitrary boot noise, but never salvage a protocol record
        # embedded in other output or accept an unterminated final marker.
        if b'PWBTEST' not in line:
            continue
        if not line.endswith(b'\n') or len(line) > 160:
            return fail('invalid_record', phase='capture')
        parts = line[:-1].removesuffix(b'\r').split(b' ')
        if len(parts) != 4 or parts[0] != b'PWBTEST/1':
            return fail('invalid_record', phase='capture')
        _, run, name, value = parts
        if run != expected_nonce:
            return fail('wrong_run', phase='capture')
        if name == b'fail':
            if recovery:
                return fail('guest_failure', phase=schema._recovery_phase(min(index, len(schema._RECOVERY) - 1)),
                            reason=schema._recovery_guest_reason(value))
            if lifecycle_check:
                return fail('guest_failure', phase=schema._lifecycle_phase(min(index, len(schema._LIFECYCLE_CHECK) - 1)),
                            reason=schema._lifecycle_guest_reason(value))
            if auth_check:
                return fail('guest_failure', phase=schema._auth_phase(min(index, len(schema._AUTH_CHECK) - 1)),
                            reason=schema._auth_guest_reason(value))
            if dns_check:
                return fail('guest_failure', phase=schema._dns_phase(min(index, len(schema._DNS_CHECK) - 1)),
                            reason=schema._dns_guest_reason(value))
            return fail('guest_failure')
        if index >= len(fields) or name != fields[index][0]:
            return fail('unexpected_metric')
        _, expected = fields[index]
        if expected is None:
            if not schema._NUMBER.fullmatch(value) or int(value) > 2**31 - 1:
                return fail('invalid_sample')
            samples[name] = value
        elif name == b'refused_http':
            if value not in expected:
                return fail('invalid_apply_refusal')
            samples[name] = value
        elif name == b'dot6_route':
            if value not in expected:
                return fail('invalid_dot6_route')
            samples[name] = value
        elif name == b'route_recovery':
            if value not in expected:
                return fail('invalid_route_recovery')
            samples[name] = value
        elif expected is schema._DROPS:
            channel, stage = name.rsplit(b'_', 1)
            previous = drops.get(channel, -1)
            if (not schema._DROPS.fullmatch(value) or (stage == b'start' and value != b'0')
                    or int(value) <= previous
                    or (channel.startswith(b'drops_udp_') and int(value) != previous + 1)):
                return fail('invalid_drop_count')
            drops[channel] = int(value)
        elif expected is schema._BYTES:
            if not schema._BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_counter')
            direction, stage = name.split(b'_', 1)
            current = int(value)
            if stage in (
                b'start', b'recovery_start', b'udp_disabled_start', b'transfer_full_start',
                b'cycle_1_start', b'cycle_2_start', b'cycle_3_start', b'auth_before_start',
                b'dns_before_start', b'deny_beta_start', b'original_start', b'pending_start', b'refused_start',
            ):
                counters[direction] = current
                stage_bytes[(direction, stage)] = current
                samples[name] = current
            else:
                previous = counters[direction]
                if current < previous:
                    return fail('counter_decreased')
                # A request with a marker must move both directions. Rejected
                # probes must transmit but need not have incoming data.
                if current == previous and (
                        stage in (
                            b'a', b'b', b'c', b'socks_good_end', b'recovery_after', b'udp_ok_end',
                            b'transfer_full_end', b'transfer_cutoff_end', b'transfer_corrupt_end',
                            b'transfer_recovery_end', b'cycle_1_end', b'cycle_2_end', b'cycle_3_end',
                            b'auth_before_end', b'auth_restore_end',
                            b'dns_before_end', b'dns_wrong_end', b'dns_restore_end',
                        )
                        or direction == b'tx' and stage in (
                            b'probes', b'socks_bad_end', b'udp_disabled_end', b'udp_refuse_end',
                            b'auth_deny_end', b'dns_down_end')):
                    return fail('counter_stalled')
                counters[direction] = current
                stage_bytes[(direction, stage)] = current
        elif expected is schema._UDP_METRIC:
            if not schema._BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_udp_metric')
            current = int(value)
            metric_name = name.decode('ascii')
            if not schema._valid_udp_metric(metric_name, current):
                return fail('unexpected_udp_metric')
            udp_metrics[metric_name] = current
        elif expected is schema._TRANSFER_METRIC:
            if not schema._BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_transfer_metric')
            transfer_metrics[name.decode('ascii')] = int(value)
        elif expected is schema._TRANSFER_SHA256:
            if not schema._SHA256.fullmatch(value):
                return fail('invalid_transfer_sha256')
            transfer_digests[name.decode('ascii')] = value.decode('ascii')
        elif expected is schema._LIFECYCLE_FDS:
            if not schema._NUMBER.fullmatch(value) or int(value) > schema._LIFECYCLE_MAX_FDS:
                return fail('invalid_fd_count')
            lifecycle_fds[name.decode('ascii')] = int(value)
        elif expected is schema._LIFECYCLE_METRIC:
            if not schema._BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_lifecycle_metric')
            current = int(value)
            _, cycle_num, metric_name = name.decode('ascii').split('_', 2)
            if not schema._valid_lifecycle_metric(metric_name, current):
                return fail('unexpected_lifecycle_metric')
            lifecycle_metrics.setdefault(int(cycle_num), {})[metric_name] = current
        elif expected is schema._AUTH_FDS:
            if not schema._NUMBER.fullmatch(value) or int(value) > schema._AUTH_MAX_FDS:
                return fail('invalid_fd_count')
            auth_fds[name.decode('ascii')] = int(value)
        elif expected is schema._AUTH_METRIC:
            if not schema._BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_auth_metric')
            current = int(value)
            _, stage_name, metric_name = name.decode('ascii').split('_', 2)
            if not schema._valid_auth_metric(stage_name, metric_name, current):
                return fail('unexpected_auth_metric')
            auth_metrics.setdefault(stage_name, {})[metric_name] = current
        elif expected is schema._DNS_FDS:
            if not schema._NUMBER.fullmatch(value) or int(value) > schema._DNS_MAX_FDS:
                return fail('invalid_fd_count')
            dns_fds[name.decode('ascii')] = int(value)
        elif expected is schema._DNS_METRIC:
            if not schema._BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_dns_metric')
            current = int(value)
            _, stage_name, side, metric_name = name.decode('ascii').split('_', 3)
            if not schema._valid_dns_metric(stage_name, side, metric_name, current):
                return fail('unexpected_dns_metric')
            dns_metrics.setdefault(stage_name, {}).setdefault(side, {})[metric_name] = current
        elif expected is schema._EXIT_METRIC:
            if not schema._BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_exit_bytes')
            current = int(value)
            body = name.removeprefix(b'exit_')
            for suffix in schema._EXIT_METRICS:
                token = b'_' + suffix
                if body.endswith(token):
                    exit_id = body[:-len(token)].decode('ascii')
                    metric = suffix.decode('ascii')
                    break
            else:
                return fail('unexpected_metric')
            if not schema._valid_exit_metric(exit_id, metric, current):
                return fail('unexpected_exit_bytes')
            exit_metrics.setdefault(exit_id, {})[metric] = current
        elif expected is schema._KERNEL:
            if len(value) > 64 or not expected.fullmatch(value):
                return fail('invalid_release')
        elif value != expected:
            return fail('unexpected_value')
        index += 1
    if index != len(fields):
        return fail('incomplete')
    if link_check or link_supervisor:
        return receipts._verify_link_check(samples, stage_bytes, exit_metrics, drops, supervised=link_supervisor)
    if country_check:
        return receipts._verify_country(samples, stage_bytes, auth_fds)
    if socks_check or policy_check or policy_reload:
        return receipts._verify_socks_check(samples, stage_bytes, auth_fds, policy=policy_check or policy_reload,
                                            reload=policy_reload)
    if dot_check or dot6_check:
        return receipts._verify_dot(samples, stage_bytes, auth_fds, dot6_check)
    if https_check:
        return receipts._verify_https_check(samples, stage_bytes, auth_fds)
    if home_check:
        return receipts._verify_home(samples, stage_bytes, auth_fds, drops)
    if service_interactive:
        return receipts._verify_interactive(commands, samples, stage_bytes, auth_fds)
    if service_apply:
        return receipts._verify_apply_faults(samples, stage_bytes, auth_fds)
    if service_disconnect:
        return receipts._verify_disconnect(samples, stage_bytes, auth_fds)
    if service_check:
        return receipts._verify_service(samples, stage_bytes, auth_fds)
    if process_check:
        return receipts._verify_process(samples, stage_bytes, auth_fds)
    if pool_loss:
        return receipts._verify_pool_loss(samples, stage_bytes, auth_fds)
    if pool_check:
        return receipts._verify_pool_check(samples, stage_bytes, auth_fds)
    if lifecycle_check:
        return receipts._verify_lifecycle_check(samples, stage_bytes, lifecycle_metrics, lifecycle_fds)
    if auth_check:
        return receipts._verify_auth_check(samples, counters, stage_bytes, auth_metrics, auth_fds)
    if dns_check:
        return receipts._verify_dns_check(samples, counters, stage_bytes, dns_metrics, dns_fds)
    if transfer_check:
        return receipts._verify_transfer_check(samples, counters, stage_bytes, transfer_metrics, transfer_digests)
    if udp_check:
        return receipts._verify_udp_check(samples, counters, stage_bytes, udp_metrics)
    if recovery:
        return receipts._verify_recovery(samples, stage_bytes, exit_metrics)
    if firewall or firewall_tcp_legacy or firewall_ipv4_legacy:
        return receipts._firewall_receipt(firewall=firewall, firewall_tcp_legacy=firewall_tcp_legacy,
                                          firewall_ipv4_legacy=firewall_ipv4_legacy)
    return receipts._verify_tun(samples, counters, stage_bytes, exit_metrics, tun_legacy=tun_legacy)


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


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    for flag in (
        '--firewall', '--firewall-ipv4-legacy', '--firewall-tcp-legacy',
        '--tun-legacy', '--recovery', '--link-check', '--link-supervisor', '--udp-check', '--transfer-check', '--lifecycle-check',
        '--auth-check', '--dns-check', '--pool-check', '--https-check', '--socks-check', '--policy-check', '--policy-reload', '--country-check', '--pool-loss', '--process-check', '--service-check', '--service-disconnect', '--service-apply', '--service-interactive', '--home-check',
    ):
        modes.add_argument(flag, action='store_true')
    parser.add_argument('--nonce', required=True)
    parser.add_argument('capture')
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    firewall = bool(argv) and argv[0] == '--firewall'
    legacy = bool(argv) and argv[0] == '--firewall-ipv4-legacy'
    tcp_legacy = bool(argv) and argv[0] == '--firewall-tcp-legacy'
    tun_legacy = bool(argv) and argv[0] == '--tun-legacy'
    recovery = bool(argv) and argv[0] == '--recovery'
    link_check = bool(argv) and argv[0] == '--link-check'
    link_supervisor = bool(argv) and argv[0] == '--link-supervisor'
    udp_check = bool(argv) and argv[0] == '--udp-check'
    transfer_check = bool(argv) and argv[0] == '--transfer-check'
    lifecycle_check = bool(argv) and argv[0] == '--lifecycle-check'
    auth_check = bool(argv) and argv[0] == '--auth-check'
    dns_check = bool(argv) and argv[0] == '--dns-check'
    pool_check = bool(argv) and argv[0] == '--pool-check'
    dot_check = bool(argv) and argv[0] == '--dot-check'
    dot6_check = bool(argv) and argv[0] == '--dot6-check'
    https_check = bool(argv) and argv[0] == '--https-check'
    socks_check = bool(argv) and argv[0] == '--socks-check'
    policy_check = bool(argv) and argv[0] == '--policy-check'
    policy_reload = bool(argv) and argv[0] == '--policy-reload'
    country_check = bool(argv) and argv[0] == '--country-check'
    pool_loss = bool(argv) and argv[0] == '--pool-loss'
    process_check = bool(argv) and argv[0] == '--process-check'
    service_check = bool(argv) and argv[0] == '--service-check'
    service_disconnect = bool(argv) and argv[0] == '--service-disconnect'
    service_apply = bool(argv) and argv[0] == '--service-apply'
    service_interactive = bool(argv) and argv[0] == '--service-interactive'
    home_check = bool(argv) and argv[0] == '--home-check'
    if (firewall or legacy or tcp_legacy or tun_legacy or recovery or link_check or link_supervisor or udp_check
            or transfer_check or lifecycle_check or auth_check or dns_check or dot_check or dot6_check or pool_check or https_check or socks_check
            or policy_check or policy_reload or country_check or pool_loss or process_check or service_check
            or service_disconnect or service_apply or service_interactive or home_check):
        argv = argv[1:]
    err = ((lambda code: receipts._recovery_error(code, phase='capture')) if recovery
           else receipts._udp_check_error if udp_check
           else receipts._transfer_check_error if transfer_check
           else (lambda code: receipts._lifecycle_check_error(code, phase='capture')) if lifecycle_check
           else (lambda code: receipts._auth_check_error(code, phase='capture')) if auth_check
           else (lambda code: receipts._dns_check_error(code, phase='capture')) if dns_check
           else receipts._pool_check_error if pool_check
           else receipts._dot_error if dot_check or dot6_check
           else receipts._https_check_error if https_check
           else receipts._socks_check_error if socks_check
           else receipts._link_error if link_check
           else receipts._supervisor_error if link_supervisor
           else receipts._policy_check_error if policy_check
           else receipts._policy_reload_error if policy_reload
           else receipts._country_error if country_check
           else receipts._pool_loss_error if pool_loss
           else receipts._process_error if process_check
           else receipts._service_error if service_check
           else receipts._disconnect_error if service_disconnect
           else receipts._apply_error if service_apply
           else receipts._interactive_error if service_interactive
           else receipts._home_error if home_check
           else receipts._error)
    if len(argv) != 3 or argv[0] != '--nonce':
        report = err('invalid_arguments')
    elif not _NONCE.fullmatch(argv[1]):
        report = err('invalid_nonce')
    else:
        try:
            raw = _read_capture(argv[2])
        except (OSError, ValueError):
            report = err('unreadable_capture')
        else:
            report = verify_console(raw, argv[1], firewall=firewall, firewall_ipv4_legacy=legacy,
                                    firewall_tcp_legacy=tcp_legacy, tun_legacy=tun_legacy,
                                    recovery=recovery, udp_check=udp_check,
                                    transfer_check=transfer_check,
                                    lifecycle_check=lifecycle_check, auth_check=auth_check,
                                    dns_check=dns_check, pool_check=pool_check, https_check=https_check,
                                    socks_check=socks_check, link_check=link_check, link_supervisor=link_supervisor,
                                    policy_check=policy_check, policy_reload=policy_reload, country_check=country_check, pool_loss=pool_loss,
                                    process_check=process_check, service_check=service_check, service_disconnect=service_disconnect,
                                    service_apply=service_apply, service_interactive=service_interactive,
                                    home_check=home_check, dot_check=dot_check, dot6_check=dot6_check)
    print(json.dumps(report, sort_keys=True))
    if not report['experiment_complete']:
        return 2
    return 0 if report['code'] in (
        'stable', 'firewall_verified', 'recovery_verified', 'link_check_verified', 'link_supervisor_verified', 'udp_check_verified',
        'transfer_check_verified', 'lifecycle_check_verified', 'auth_check_verified',
        'dns_check_verified', 'dot_check_verified', 'pool_check_verified', 'https_check_verified', 'socks_check_verified', 'policy_check_verified',
        'policy_reload_verified', 'country_check_verified', 'pool_loss_verified', 'process_check_verified',
        'service_check_verified', 'service_disconnect_verified', 'service_apply_verified', 'service_interactive_verified', 'home_check_verified',
    ) else 1


if __name__ == '__main__':
    raise SystemExit(main())
