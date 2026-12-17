"""Verify one finished PWBTEST/1 console log, without starting or contacting a VM.

Continuity here means equality at the observation points. Sampling cannot
rule out index/PID reuse between them. The host must supply its own run nonce
and ensure a clean VM exit. A console transcript alone cannot attest isolation.
"""
import argparse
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
_SHA256 = re.compile(rb'[0-9a-f]{64}')


_EXIT_METRIC = object()
_UDP_METRIC = object()
_TRANSFER_METRIC = object()
_TRANSFER_SHA256 = object()
_LIFECYCLE_FDS = object()
_LIFECYCLE_METRIC = object()
_AUTH_FDS = object()
_AUTH_METRIC = object()
_DNS_FDS = object()
_DNS_METRIC = object()
_EXIT_METRICS = (b'proxy_rx', b'proxy_tx', b'http_rx', b'http_tx', b'http_body_tx', b'client_rx')
_EXIT_WINDOWS = (
    ('a', b'start', b'a'),
    ('b1', b'provider', b'b'),
    ('b2', b'probes', b'c'),
    ('socks_bad', b'socks_bad_start', b'socks_bad_end'),
    ('socks_good', b'socks_good_start', b'socks_good_end'),
)


def _pair(stage):
    return ((b'rx_' + stage, _BYTES), (b'tx_' + stage, _BYTES))


def _exit_block(exit_id):
    return tuple((b'exit_' + exit_id + b'_' + metric, _EXIT_METRIC) for metric in _EXIT_METRICS)


def _valid_exit_metric(exit_id, metric, value):
    if exit_id in ('a', 'b1', 'b2', 'r'):
        expected = {'proxy_tx': 39, 'http_rx': 55, 'http_tx': 58, 'http_body_tx': 1, 'client_rx': 58}
        return (118 <= value <= 4096) if metric == 'proxy_rx' else value == expected[metric]
    if exit_id == 'socks_bad':
        expected = {'proxy_tx': 4, 'http_rx': 0, 'http_tx': 0, 'http_body_tx': 0, 'client_rx': 0}
        return value in (45, 46) if metric == 'proxy_rx' else value == expected[metric]
    expected = {'proxy_tx': 14, 'http_rx': 55, 'http_tx': 58, 'http_body_tx': 1, 'client_rx': 58}
    return value in (55, 56) if metric == 'proxy_rx' else value == expected[metric]


def _exit_summary(protocol, deliveries, parts):
    http_rx = sum(m['http_rx'] for m, _, _ in parts)
    http_tx = sum(m['http_tx'] for m, _, _ in parts)
    body_tx = sum(m['http_body_tx'] for m, _, _ in parts)
    proxy_rx = sum(m['proxy_rx'] for m, _, _ in parts)
    proxy_tx = sum(m['proxy_tx'] for m, _, _ in parts)
    tun_rx = sum(rx for _, rx, _ in parts)
    tun_tx = sum(tx for _, _, tx in parts)
    return {
        'protocol': protocol,
        'deliveries': deliveries,
        'http_request_bytes': http_rx,
        'http_request_header_bytes': http_rx,
        'http_request_body_bytes': 0,
        'http_response_bytes': http_tx,
        'http_response_header_bytes': http_tx - body_tx,
        'http_response_body_bytes': body_tx,
        'proxy_overhead_rx_bytes': proxy_rx,
        'proxy_overhead_tx_bytes': proxy_tx,
        'responder_rx_bytes': proxy_rx + http_rx,
        'responder_tx_bytes': proxy_tx + http_tx,
        'tun_rx_bytes': tun_rx,
        'tun_tx_bytes': tun_tx,
        'tun_overhead_rx_bytes': tun_rx - http_tx,
        'tun_overhead_tx_bytes': tun_tx - http_rx,
    }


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
_TUN_LEGACY = (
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
_FIELDS = (
    *_BOOT, *_FIRST, *_exit_block(b'a'),
    *_pair(b'provider'), *_pair(b'b'), *_exit_block(b'b1'), (b'provider_after', b'1'),
    (b'if_after_provider', None), (b'pid_after_provider', None),
    (b'controller_provider', b'verified'),
    *_pair(b'reload'), *_pair(b'probes'), *_pair(b'c'), *_exit_block(b'b2'),
    (b'if_after_reload', None), (b'pid_after_reload', None),
    (b'controller_reload', b'verified'),
    (b'udp_dns_reject', b'1'), (b'udp_443_reject', b'1'), (b'tcp_dns_reject', b'1'),
    (b'provider_attempts', b'0'), (b'ipv6', b'rejected'),
    (b'delivered', b'3'),
    *_pair(b'socks_bad_start'), *_pair(b'socks_bad_end'), *_exit_block(b'socks_bad'),
    (b'socks_bad_password', b'rejected'),
    *_pair(b'socks_good_start'), *_pair(b'socks_good_end'), *_exit_block(b'socks_good'),
    (b'socks_auth', b'accepted'),
    (b'socks_delivered', b'1'), (b'if_after_socks', None), (b'pid_after_socks', None),
    (b'controller_socks', b'verified'),
    (b'cleanup', b'1'), (b'done', b'1'),
)
_GUARDED_START = (
    (b'local_ip_before', b'received'), (b'local_udp_ip_before', b'received'),
    (b'local_ip6_before', b'received'), (b'local_udp_ip6_before', b'received'), (b'guard', b'armed'),
    *_FIRST, *_exit_block(b'a'), (b'guard_before', b'intact'),
)
_GUARDED_FINISH = (
    (b'if_after_recovery', None), (b'pid_after_recovery', None),
    (b'controller_recovery', b'verified'), (b'guard_after_recovery', b'armed'),
    *_pair(b'recovery_start'), *_pair(b'recovery_after'),
    (b'provider_after_recovery', b'1'), *_exit_block(b'r'), (b'guard_during_delivery', b'intact'),
    (b'if_after_final', None), (b'pid_after_final', None), (b'controller_final', b'verified'),
    (b'guard_rules', b'unchanged'),
    (b'guard_removed', b'1'), (b'recovered_core_exit', b'clean'),
    (b'local_ip_after', b'received'), (b'local_udp_ip_after', b'received'),
    (b'local_ip6_after', b'received'), (b'local_udp_ip6_after', b'received'),
    (b'cleanup_listeners', b'none'),
    (b'cleanup', b'1'), (b'done', b'1'),
)

def _drop_round(stage):
    return tuple((b'drops_' + channel + b'_' + stage, _DROPS)
                 for channel in (b'ip', b'ip6', b'udp_ip', b'udp_ip6'))


_RECOVERY = (
    *_BOOT, (b'experiment', b'recovery_tcp_udp'), *_GUARDED_START,
    (b'core_exit', b'killed'), (b'tun_lost', b'1'), (b'controller_lost', b'1'),
    (b'outage_listeners', b'fixtures_only'),
    (b'fallback_ip', b'loopback'), (b'fallback_ip6', b'loopback'),
    *_drop_round(b'start'), *_drop_round(b'first'), *_drop_round(b'second'),
    (b'outage_direct_deliveries', b'0'), *_GUARDED_FINISH,
)
_LINK_OUTAGE = (
    (b'if_after_down', None), (b'pid_after_down', None), (b'controller_down', b'verified'),
    (b'interface_down', b'1'), (b'outage_listeners', b'controller_and_fixtures'),
    *_pair(b'outage_start'), (b'fallback_ip', b'loopback'), (b'fallback_ip6', b'loopback'),
    *_drop_round(b'start'), *_drop_round(b'first'), (b'link_first', b'down'),
    *_drop_round(b'second'), (b'link_second', b'down'),
    (b'outage_direct_deliveries', b'0'), *_pair(b'outage_end'), (b'controller_outage', b'verified'),
)

_LINK_CHECK = (
    *_BOOT, (b'experiment', b'tun_link_down'), *_GUARDED_START, *_LINK_OUTAGE,
    (b'route_recovery', (b'present', b'fixture')), (b'interface_up', b'1'), *_GUARDED_FINISH,
)
_LINK_SUPERVISOR = (
    *_BOOT, (b'experiment', b'tun_link_supervisor'), *_GUARDED_START,
    (b'supervisor_pid', None), (b'netlink', b'armed'), (b'netlink_down', b'observed'),
    *_LINK_OUTAGE, (b'netlink_up', b'observed'), (b'route_state', b'unreachable'),
    (b'old_core_exit', b'clean'), (b'restart_inputs', b'verified'),
    (b'route_recovery', (b'core_restart',)), (b'interface_up', b'1'), *_GUARDED_FINISH,
)
_RECOVERY_NAMES = tuple(item[0] for item in _RECOVERY)
_RECOVERY_PHASE_STARTS = (
    (_RECOVERY_NAMES.index(b'arch'), 'setup'),
    (_RECOVERY_NAMES.index(b'pid_start'), 'before'),
    (_RECOVERY_NAMES.index(b'core_exit'), 'during'),
    (_RECOVERY_NAMES.index(b'if_after_recovery'), 'after'),
    (_RECOVERY_NAMES.index(b'guard_removed'), 'cleanup'),
)
_RECOVERY_GUEST_REASONS = frozenset({
    'proc', 'sys', 'dev', 'not_isolated', 'loopback', 'drivers', 'modules', 'tun_driver', 'tun_dev',
    'firewall_script', 'recovery_script', 'token', 'controller_pipe', 'install',
    'process', 'interface', 'tun_bytes', 'controller_changed',
    'auth', 'bad_token', 'good_token', 'version',
    'meter_A', 'meter_R', 'req_A', 'req_R', 'delivery_A', 'delivery_R', 'fixture', 'no_tun_packets',
    'meter_a', 'meter_r', 'tx_before', 'tx_after',
    'exited', 'controller_owner', 'controller_port', 'first', 'shutdown', 'exit_code', 'cleanup',
    'firewall_family', 'firewall_alias_ip', 'firewall_alias_ip6', 'firewall_route_ip', 'firewall_route_ip6',
    'firewall_listener_ip', 'firewall_listener_ip6', 'udp_listener_ip', 'udp_listener_ip6',
    'udp_payload', 'receiver_lost_ip', 'receiver_lost_ip6',
    'delivery_ip_before', 'delivery_ip6_before', 'delivery_ip_after', 'delivery_ip6_after',
    'udp_lost_ip', 'udp_lost_ip6',
    'udp_delivery_ip_before', 'udp_delivery_ip6_before', 'udp_delivery_ip_after', 'udp_delivery_ip6_after',
    'firewall_remove_alias_ip', 'firewall_remove_alias_ip6',
    'firewall_readback', 'driver_nf_tables', 'firewall_install', 'firewall_drift',
    'firewall_leak_ip', 'firewall_leak_ip6', 'udp_leak_ip', 'udp_leak_ip6',
    'firewall_cross_ip6', 'firewall_cross_ip',
    'no_tcp_drop_ip', 'no_tcp_drop_ip6', 'udp_cross_tcp_ip', 'udp_cross_tcp_ip6',
    'no_udp_drop_ip', 'no_udp_drop_ip6', 'udp_multiple_ip', 'udp_multiple_ip6',
    'firewall_baseline', 'firewall_remove', 'firewall_cleanup', 'firewall_address',
    'guard_lost_before', 'guard_drift_before', 'guard_lost_outage', 'guard_drift_outage',
    'guard_lost_recovery', 'guard_drift_recovery', 'guard_lost_delivery', 'guard_drift_delivery',
    'outage_leak_ip', 'outage_leak_ip6', 'outage_listener_ip', 'outage_listener_ip6',
    'recovery_old_ifindex', 'recovery_core', 'recovery_signal', 'recovery_crash',
    'recovery_tun_loss', 'recovery_controller_loss', 'recovery_log', 'recovery_exited',
    'recovery_timeout', 'recovery_controller_owner', 'recovery_same_pid', 'recovery_same_socket',
    'recovery_interface', 'recovery_same_ifindex', 'recovery_controller_port', 'recovery_provider',
    'recovery_shutdown', 'recovery_exit_code', 'recovery_cleanup',
})
_UDP_SEND_REASON = re.compile(r'udp_send_(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])')

_UDP_CHECK = (
    *_BOOT, (b'experiment', b'tun_udp_check'), (b'direct_before', b'unreachable'),
    (b'pid_start', None), (b'if_start', None), (b'controller_start', b'verified'), (b'auth', b'401'),
    (b'route_tun', b'1'), (b'no_direct_listener', b'1'),
    *_pair(b'udp_disabled_start'), *_pair(b'udp_disabled_end'),
    (b'udp_disabled_outcome', b'blocked'),
    (b'udp_disabled_client_tx', _UDP_METRIC),
    (b'udp_disabled_client_rx', _UDP_METRIC),
    (b'udp_disabled_client_peer_match', _UDP_METRIC),
    (b'udp_disabled_client_tag_match', _UDP_METRIC),
    (b'udp_disabled_stub_tcp_conns', _UDP_METRIC),
    (b'udp_disabled_stub_udp_rx', _UDP_METRIC),
    (b'udp_disabled_stub_udp_tx', _UDP_METRIC),
    (b'if_after_disabled', None), (b'pid_after_disabled', None), (b'controller_disabled', b'verified'),
    *_pair(b'udp_refuse_start'), *_pair(b'udp_refuse_end'),
    (b'udp_refuse_outcome', b'refused'),
    (b'udp_refuse_client_tx', _UDP_METRIC),
    (b'udp_refuse_client_rx', _UDP_METRIC),
    (b'udp_refuse_client_peer_match', _UDP_METRIC),
    (b'udp_refuse_client_tag_match', _UDP_METRIC),
    (b'udp_refuse_stub_tcp_conns', _UDP_METRIC),
    (b'udp_refuse_stub_tcp_rx', _UDP_METRIC),
    (b'udp_refuse_stub_tcp_tx', _UDP_METRIC),
    (b'udp_refuse_stub_rep', _UDP_METRIC),
    (b'udp_refuse_stub_udp_rx', _UDP_METRIC),
    (b'udp_refuse_stub_udp_tx', _UDP_METRIC),
    (b'if_after_refuse', None), (b'pid_after_refuse', None), (b'controller_refuse', b'verified'),
    *_pair(b'udp_ok_start'), *_pair(b'udp_ok_end'),
    (b'udp_ok_outcome', b'delivered'),
    (b'udp_ok_client_tx', _UDP_METRIC),
    (b'udp_ok_client_rx', _UDP_METRIC),
    (b'udp_ok_client_peer_match', _UDP_METRIC),
    (b'udp_ok_client_tag_match', _UDP_METRIC),
    (b'udp_ok_stub_tcp_conns', _UDP_METRIC),
    (b'udp_ok_stub_tcp_rx', _UDP_METRIC),
    (b'udp_ok_stub_tcp_tx', _UDP_METRIC),
    (b'udp_ok_stub_rep', _UDP_METRIC),
    (b'udp_ok_stub_udp_rx', _UDP_METRIC),
    (b'udp_ok_stub_udp_tx', _UDP_METRIC),
    (b'udp_ok_stub_wire_rx', _UDP_METRIC),
    (b'udp_ok_stub_wire_tx', _UDP_METRIC),
    (b'udp_ok_stub_target_match', _UDP_METRIC),
    (b'udp_ok_stub_tag_match', _UDP_METRIC),
    (b'if_after_ok', None), (b'pid_after_ok', None), (b'controller_ok', b'verified'),
    (b'core_exit', b'clean'), (b'cleanup_listeners', b'none'), (b'direct_after', b'unreachable'),
    (b'cleanup', b'1'), (b'done', b'1'),
)

_UDP_METRIC_EXACT = {
    'udp_disabled_client_tx': 20,
    'udp_disabled_client_rx': 0,
    'udp_disabled_client_peer_match': 0,
    'udp_disabled_client_tag_match': 0,
    'udp_disabled_stub_tcp_conns': 0,
    'udp_disabled_stub_udp_rx': 0,
    'udp_disabled_stub_udp_tx': 0,
    'udp_refuse_client_tx': 20,
    'udp_refuse_client_rx': 0,
    'udp_refuse_client_peer_match': 0,
    'udp_refuse_client_tag_match': 0,
    'udp_refuse_stub_tcp_conns': 1,
    'udp_refuse_stub_tcp_tx': 14,
    'udp_refuse_stub_rep': 7,
    'udp_refuse_stub_udp_rx': 0,
    'udp_refuse_stub_udp_tx': 0,
    'udp_ok_client_tx': 20,
    'udp_ok_client_rx': 20,
    'udp_ok_client_peer_match': 1,
    'udp_ok_client_tag_match': 1,
    'udp_ok_stub_tcp_conns': 1,
    'udp_ok_stub_tcp_tx': 14,
    'udp_ok_stub_rep': 0,
    'udp_ok_stub_udp_rx': 20,
    'udp_ok_stub_udp_tx': 20,
    'udp_ok_stub_wire_rx': 30,
    'udp_ok_stub_wire_tx': 30,
    'udp_ok_stub_target_match': 1,
    'udp_ok_stub_tag_match': 1,
}


def _valid_udp_metric(name, value):
    if name in ('udp_refuse_stub_tcp_rx', 'udp_ok_stub_tcp_rx'):
        return value in (55, 56, 67, 68)
    return value == _UDP_METRIC_EXACT.get(name)


def _udp_check_error(code):
    return {
        'code': code,
        'experiment_complete': False,
        'udp_check_verified': False,
        'tun_continuous': None,
        'process_continuous': None,
    }


_TRANSFER_BODY_BYTES = 262144
_TRANSFER_CUTOFF_BYTES = 16384
_TRANSFER_HEADER_BYTES = 62
_TRANSFER_PROXY_TX_BYTES = 39
_TRANSFER_DEADLINE_MS = 15000
_TRANSFER_FULL_SHA256 = 'e51ff5a5321de02e242a706325ed91d0b549e3d8a7c348c8620785fc17af4c50'
_TRANSFER_CUTOFF_SHA256 = 'e46a48c883ca02358177b2e5bbe6cec63913b492ca2397790fe9976b8eee1a4f'
_TRANSFER_CORRUPT_SHA256 = '9152d01bcafbd7460c67d4992c3703f0e2298cb4dffbcb4382bee03ca8e2e12e'
_TRANSFER_STAGES = (
    ('full', (b'completed', 'completed', 58, _TRANSFER_BODY_BYTES, 1, 0, _TRANSFER_FULL_SHA256)),
    ('cutoff', (b'truncated', 'truncated', 60, _TRANSFER_CUTOFF_BYTES, 0, 1, _TRANSFER_CUTOFF_SHA256)),
    ('corrupt', (b'corrupted', 'corrupted', 61, _TRANSFER_BODY_BYTES, 0, 0, _TRANSFER_CORRUPT_SHA256)),
    ('recovery', (b'completed', 'completed', 62, _TRANSFER_BODY_BYTES, 1, 0, _TRANSFER_FULL_SHA256)),
)


def _transfer_stage_fields(stage, outcome_bytes):
    return (
        *_pair(b'transfer_' + stage + b'_start'),
        *_pair(b'transfer_' + stage + b'_end'),
        (b'transfer_' + stage + b'_outcome', outcome_bytes),
        (b'transfer_' + stage + b'_client_http_tx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_client_http_rx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_client_header_rx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_client_declared_bytes', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_client_body_rx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_client_sha256_match', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_client_elapsed_ms', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_client_sha256', _TRANSFER_SHA256),
        (b'transfer_' + stage + b'_responder_conns', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_responder_proxy_rx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_responder_proxy_tx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_responder_http_rx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_responder_http_tx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_responder_declared_bytes', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_responder_body_tx', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_responder_truncated', _TRANSFER_METRIC),
        (b'transfer_' + stage + b'_responder_sha256', _TRANSFER_SHA256),
        (b'if_after_' + stage, None),
        (b'pid_after_' + stage, None),
        (b'controller_' + stage, b'verified'),
    )


_TRANSFER_CHECK = (
    *_BOOT, (b'experiment', b'tun_transfer_check'), (b'direct_before', b'unreachable'),
    (b'pid_start', None), (b'if_start', None), (b'controller_start', b'verified'), (b'auth', b'401'),
    (b'route_tun', b'1'), (b'no_direct_listener', b'1'),
    *sum((_transfer_stage_fields(name.encode('ascii'), spec[0]) for name, spec in _TRANSFER_STAGES), ()),
    (b'core_exit', b'clean'), (b'cleanup_listeners', b'none'), (b'direct_after', b'unreachable'),
    (b'cleanup', b'1'), (b'done', b'1'),
)


_LIFECYCLE_CYCLES = 3
_LIFECYCLE_MARKER_BYTES = 16
_LIFECYCLE_HTTP_RX = 61
_LIFECYCLE_HTTP_TX = 74
_LIFECYCLE_PROXY_TX = 39
_LIFECYCLE_TUN_FRAMING_MIN = 40
_LIFECYCLE_MAX_FDS = 1024
_LIFECYCLE_METRIC_NAMES = (
    b'proxy_rx', b'proxy_tx', b'http_rx', b'http_tx', b'http_body_tx', b'client_rx',
)


def _lifecycle_cycle_fields(cycle):
    c = str(cycle).encode('ascii')
    return (
        (b'cycle_' + c + b'_pid', None),
        (b'cycle_' + c + b'_if', None),
        (b'controller_cycle_' + c + b'_start', b'verified'),
        (b'cycle_' + c + b'_route_tun', b'1'),
        (b'cycle_' + c + b'_no_direct_listener', b'1'),
        *_pair(b'cycle_' + c + b'_start'),
        *_pair(b'cycle_' + c + b'_end'),
        (b'cycle_' + c + b'_marker', b'matched'),
        *((b'cycle_' + c + b'_' + metric, _LIFECYCLE_METRIC) for metric in _LIFECYCLE_METRIC_NAMES),
        (b'cycle_' + c + b'_pid_after', None),
        (b'cycle_' + c + b'_if_after', None),
        (b'controller_cycle_' + c + b'_after', b'verified'),
        (b'cycle_' + c + b'_core_exit', b'clean'),
        (b'cycle_' + c + b'_tun_removed', b'1'),
        (b'cycle_' + c + b'_procs_after', b'clean'),
        (b'cycle_' + c + b'_listeners_after', b'none'),
        (b'cycle_' + c + b'_routes_restored', b'1'),
        (b'cycle_' + c + b'_dns_restored', b'1'),
        (b'cycle_' + c + b'_fds_after', _LIFECYCLE_FDS),
        (b'cycle_' + c + b'_direct_after', b'unreachable'),
    )


_LIFECYCLE_CHECK = (
    *_BOOT, (b'experiment', b'tun_lifecycle_check'),
    (b'baseline_routes', b'captured'),
    (b'baseline_dns', b'captured'),
    (b'baseline_fds', _LIFECYCLE_FDS),
    (b'baseline_listeners', b'none'),
    (b'baseline_procs', b'clean'),
    (b'baseline_direct', b'unreachable'),
    *sum((_lifecycle_cycle_fields(n) for n in range(1, _LIFECYCLE_CYCLES + 1)), ()),
    (b'cycles_completed', b'3'),
    (b'cleanup', b'1'),
    (b'done', b'1'),
)
_LIFECYCLE_NAMES = tuple(item[0] for item in _LIFECYCLE_CHECK)
_LIFECYCLE_PHASE_STARTS = (
    (_LIFECYCLE_NAMES.index(b'arch'), 'setup'),
    (_LIFECYCLE_NAMES.index(b'cycle_1_pid'), 'cycle_1'),
    (_LIFECYCLE_NAMES.index(b'cycle_2_pid'), 'cycle_2'),
    (_LIFECYCLE_NAMES.index(b'cycle_3_pid'), 'cycle_3'),
    (_LIFECYCLE_NAMES.index(b'cycles_completed'), 'cleanup'),
)
_LIFECYCLE_GUEST_REASONS = frozenset({
    'proc', 'sys', 'dev', 'not_isolated', 'loopback', 'drivers', 'modules', 'tun_driver', 'tun_dev',
    'lifecycle_script', 'token', 'controller_pipe', 'install',
    'process', 'interface', 'tun_bytes', 'controller_changed',
    'auth', 'bad_token', 'good_token', 'version',
    'tx_before', 'tx_after', 'rx_before', 'rx_after',
    'exited', 'controller_owner', 'controller_port', 'shutdown', 'exit_code', 'cleanup',
    'baseline_procs', 'baseline_listeners', 'baseline_direct', 'baseline_route_v4',
    'baseline_route_v6', 'baseline_dns', 'baseline_routes', 'baseline_fds',
    *{
        f'cycle_{n}_{suffix}'
        for n in range(1, _LIFECYCLE_CYCLES + 1)
        for suffix in (
            'install', 'exited', 'start_timeout', 'controller_owner', 'controller_port',
            'interface', 'reused_pid', 'reused_if', 'reused_inode', 'provider',
            'no_tun_route', 'direct_target', 'fixture_exited', 'stub_listener',
            'req', 'expected', 'fixture', 'stub_leftover', 'no_tun_packets',
            'marker', 'direct_leak', 'process_after', 'if_after', 'shutdown',
            'exit_code', 'process_leftover', 'tun_leftover', 'listener_leftover',
            'route_leftover', 'fd_leak', 'route_drift', 'dns_drift', 'direct_after',
        )
    },
    *(f'meter_cycle_{n}' for n in range(1, _LIFECYCLE_CYCLES + 1)),
})


def _lifecycle_handoff(cycles_verified):
    return {
        'report_kind': 'guest_tun_lifecycle_evidence',
        'can_enable_tunnel': False,
        'protection_confirmed': False,
        'opens_system_install': False,
        'contains_executable_parameters': False,
        'contains_personal_data': False,
        'isolated_guest_without_nic': True,
        'cycles_verified': cycles_verified,
        'minimum_cycles_required': _LIFECYCLE_CYCLES,
    }


def _lifecycle_check_error(code, *, phase='capture', reason=None):
    return {
        'schema': 'proxy-workbench.vm-lifecycle-report',
        'schema_version': 1,
        'code': code,
        'experiment_complete': False,
        'lifecycle_check_verified': False,
        'scope': 'disposable_offline_guest_lab_not_host_vpn',
        'failed_phase': phase,
        'failure_reason': code if reason is None else reason,
        'vpn_setup_handoff': _lifecycle_handoff(0),
    }


def _lifecycle_phase(index):
    if index >= len(_LIFECYCLE_CHECK):
        return 'capture'
    current = 'setup'
    for start, phase in _LIFECYCLE_PHASE_STARTS:
        if index >= start:
            current = phase
    return current


def _lifecycle_guest_reason(value):
    try:
        text = value.decode('ascii')
    except UnicodeDecodeError:
        return 'unknown_guest_failure'
    if text in _LIFECYCLE_GUEST_REASONS:
        return text
    return 'unknown_guest_failure'


def _valid_lifecycle_metric(metric, value):
    if metric == 'proxy_rx':
        return 118 <= value <= 4096
    expected = {
        'proxy_tx': _LIFECYCLE_PROXY_TX,
        'http_rx': _LIFECYCLE_HTTP_RX,
        'http_tx': _LIFECYCLE_HTTP_TX,
        'http_body_tx': _LIFECYCLE_MARKER_BYTES,
        'client_rx': _LIFECYCLE_HTTP_TX,
    }
    return value == expected.get(metric)


def _verify_lifecycle_check(samples, stage_bytes, lifecycle_metrics, lifecycle_fds):
    baseline_fds = lifecycle_fds['baseline_fds']
    seen_pids = set()
    seen_ifs = set()
    cycles = []
    for n in range(1, _LIFECYCLE_CYCLES + 1):
        phase = f'cycle_{n}'
        pid_start = samples[f'cycle_{n}_pid'.encode('ascii')]
        if_start = samples[f'cycle_{n}_if'.encode('ascii')]
        pid_after = samples[f'cycle_{n}_pid_after'.encode('ascii')]
        if_after = samples[f'cycle_{n}_if_after'.encode('ascii')]
        if pid_after != pid_start:
            return _lifecycle_check_error('cycle_process_unstable', phase=phase)
        if if_after != if_start:
            return _lifecycle_check_error('cycle_tun_unstable', phase=phase)
        if pid_start in seen_pids:
            return _lifecycle_check_error('process_not_recreated', phase=phase)
        if if_start in seen_ifs:
            return _lifecycle_check_error('tun_not_recreated', phase=phase)
        seen_pids.add(pid_start)
        seen_ifs.add(if_start)

        if lifecycle_fds[f'cycle_{n}_fds_after'] != baseline_fds:
            return _lifecycle_check_error('fd_count_changed', phase=phase)

        metrics = lifecycle_metrics[n]
        n_b = str(n).encode('ascii')
        tun_rx = stage_bytes[(b'rx', b'cycle_' + n_b + b'_end')] - stage_bytes[(b'rx', b'cycle_' + n_b + b'_start')]
        tun_tx = stage_bytes[(b'tx', b'cycle_' + n_b + b'_end')] - stage_bytes[(b'tx', b'cycle_' + n_b + b'_start')]
        if (tun_rx < metrics['http_tx'] + _LIFECYCLE_TUN_FRAMING_MIN
                or tun_tx < metrics['http_rx'] + _LIFECYCLE_TUN_FRAMING_MIN):
            return _lifecycle_check_error('tun_below_http_exchange', phase=phase)

        cycles.append({
            'cycle': n,
            'controller_verified': True,
            'marker_matched': True,
            'core_exit': 'clean',
            'tun_removed': True,
            'routes_restored': True,
            'dns_restored': True,
            'fd_count_stable': True,
            'no_leftover_processes': True,
            'no_leftover_listeners': True,
            'direct_delivery_after': 'unreachable',
            'http_request_bytes': metrics['http_rx'],
            'http_response_bytes': metrics['http_tx'],
            'http_response_body_bytes': metrics['http_body_tx'],
            'proxy_overhead_rx_bytes': metrics['proxy_rx'],
            'proxy_overhead_tx_bytes': metrics['proxy_tx'],
            'tun_rx_bytes': tun_rx,
            'tun_tx_bytes': tun_tx,
            'tun_overhead_rx_bytes': tun_rx - metrics['http_tx'],
            'tun_overhead_tx_bytes': tun_tx - metrics['http_rx'],
        })

    total_rx = sum(item['tun_rx_bytes'] for item in cycles)
    total_tx = sum(item['tun_tx_bytes'] for item in cycles)
    return {
        'schema': 'proxy-workbench.vm-lifecycle-report',
        'schema_version': 1,
        'code': 'lifecycle_check_verified',
        'experiment_complete': True,
        'lifecycle_check_verified': True,
        'scope': 'disposable_offline_guest_lab_not_host_vpn',
        'measurement_basis': 'synthetic_guest_lifecycle_not_vpn_billing',
        'cycles_completed': _LIFECYCLE_CYCLES,
        'minimum_cycles_required': _LIFECYCLE_CYCLES,
        'process_recreated_each_cycle': True,
        'tun_recreated_each_cycle': True,
        'routes_restored_each_cycle': True,
        'dns_restored_each_cycle': True,
        'fd_count_stable_each_cycle': True,
        'no_leftover_processes_each_cycle': True,
        'no_leftover_listeners_each_cycle': True,
        'guest_controller_verified': True,
        'cleanup_confirmed': True,
        'guest_tun_rx_bytes': total_rx,
        'guest_tun_tx_bytes': total_tx,
        'cycles': cycles,
        'totals': {
            'payload_rx_bytes': sum(item['http_response_body_bytes'] for item in cycles),
            'http_rx_bytes': sum(item['http_response_bytes'] for item in cycles),
            'http_tx_bytes': sum(item['http_request_bytes'] for item in cycles),
            'proxy_overhead_rx_bytes': sum(item['proxy_overhead_rx_bytes'] for item in cycles),
            'proxy_overhead_tx_bytes': sum(item['proxy_overhead_tx_bytes'] for item in cycles),
            'tun_rx_bytes': total_rx,
            'tun_tx_bytes': total_tx,
        },
        'vpn_setup_handoff': _lifecycle_handoff(_LIFECYCLE_CYCLES),
    }


_AUTH_BEFORE_HTTP_RX = 65
_AUTH_RESTORE_HTTP_RX = 66
_AUTH_HTTP_TX = 74
_AUTH_MARKER_BYTES = 16
_AUTH_ALLOW_PROXY_TX = 14
_AUTH_DENY_PROXY_TX = 4
_AUTH_TUN_FRAMING_MIN = 40
_AUTH_MAX_FDS = 1024
_AUTH_METRIC_NAMES = (
    b'proxy_rx', b'proxy_tx', b'http_rx', b'http_tx', b'http_body_tx', b'client_rx',
)


def _auth_stage_metrics(stage):
    prefix = b'auth_' + stage + b'_'
    return tuple((prefix + metric, _AUTH_METRIC) for metric in _AUTH_METRIC_NAMES)


_SESSION_BASELINE = (
    (b'baseline_routes', b'captured'),
    (b'baseline_dns', b'captured'),
    (b'baseline_fds', _AUTH_FDS),
    (b'baseline_listeners', b'none'),
    (b'baseline_procs', b'clean'),
    (b'baseline_direct', b'unreachable'),
)
_SESSION_CONTROLLER = (
    (b'pid_start', None), (b'if_start', None), (b'controller_start', b'verified'), (b'auth', b'401'),
)
_SESSION_START = (*_SESSION_BASELINE, *_SESSION_CONTROLLER)
_SESSION_END = (
    (b'core_exit', b'clean'),
    (b'tun_removed', b'1'),
    (b'procs_after', b'clean'),
    (b'listeners_after', b'none'),
    (b'routes_restored', b'1'),
    (b'dns_restored', b'1'),
    (b'fds_after', _AUTH_FDS),
    (b'direct_after', b'unreachable'),
    (b'cleanup', b'1'),
    (b'done', b'1'),
)

_HOME_CHECK = (
    *_BOOT, (b'experiment', b'tun_home'), *_SESSION_BASELINE,
    (b'namespace', b'separate'), (b'transport', b'veth'), (b'forwarding_guard', b'armed'),
    (b'client_route', b'target_only'), *_SESSION_CONTROLLER,
    *_pair(b'start'), *_pair(b'a'), (b'forward_in_a', None), (b'forward_out_a', None),
    (b'marker_a', b'matched'), (b'core_exit', b'killed'), (b'tun_removed_during', b'1'),
    (b'fallback', b'listening'), (b'drops_home_start', _DROPS),
    (b'drops_home_first', _DROPS), (b'drops_home_second', _DROPS),
    (b'client_direct_deliveries', b'0'), (b'gateway_local_control', b'received'),
    (b'fallback_cleanup', b'clear'), (b'if_after_recovery', None), (b'pid_after_recovery', None),
    (b'controller_recovery', b'verified'), *_pair(b'recovery_start'), *_pair(b'recovery_after'),
    (b'forward_in_recovery_after', None), (b'forward_out_recovery_after', None),
    (b'marker_recovery_after', b'matched'), (b'forwarding_guard_after', b'intact'),
    (b'client_removed', b'1'), (b'forwarding_guard_removed', b'1'), *_SESSION_END,
)


def _home_error(code):
    return dict(_error(code), home_check_verified=False)


def _verify_home(samples, counters, fds, drops):
    if fds['baseline_fds'] != fds['fds_after']:
        return _home_error('fd_count_changed')
    for prefix in (b'pid_', b'if_'):
        identities = {samples[prefix + b'start'], samples[prefix + b'after_recovery']}
        if b'1' in identities or len(identities) != 2:
            return _home_error('session_not_recreated')
    deliveries = {}
    for phase, start, end in (('before', b'start', b'a'), ('after', b'recovery_start', b'recovery_after')):
        rx = counters[b'rx', end] - counters[b'rx', start]
        tx = counters[b'tx', end] - counters[b'tx', start]
        if rx < 58 + 40 or tx < 55 + 40:
            return _home_error('tun_below_exchange')
        deliveries[phase] = dict(tun_rx_bytes=rx, tun_tx_bytes=tx, marker_delivered=True)
    for direction in (b'forward_in_', b'forward_out_'):
        if int(samples[direction + b'recovery_after']) <= int(samples[direction + b'a']):
            return _home_error('no_fresh_forwarding')
    return dict(code='home_check_verified', home_check_verified=True, experiment_complete=True,
                scope='disposable_offline_guest_lab_not_host_vpn', second_client_namespace=True,
                transport='veth', tested_traffic='ipv4_tcp_80', target_only=True,
                forwarded_packets_to_tun=int(samples[b'forward_in_recovery_after']),
                forwarded_packets_to_client=int(samples[b'forward_out_recovery_after']),
                deliveries=deliveries, client_direct_deliveries=0, gateway_local_control=True,
                blocked_probes=2, dropped_packets=drops[b'drops_home'], core_recreated=True,
                tun_recreated=True, restart_by_fixture=True, guest_controller_verified=True,
                forwarding_guard_preserved=True, forwarding_guard_removed=True, client_removed=True,
                tun_removed=True, routes_restored=True, dns_restored=True, cleanup_confirmed=True)


_SERVICE_BASELINE = (*_SESSION_BASELINE, (b'pinned_profiles', b'2'))
_SERVICE_CYCLE = (
    *_SESSION_CONTROLLER, (b'start', b'active'), (b'status_first', b'active'),
    *_pair(b'start'), *_pair(b'a'), (b'marker_first', b'matched'),
    (b'if_after_apply', None), (b'pid_after_apply', None), (b'controller_apply', b'verified'),
    (b'apply', b'active'), (b'status_second', b'active'),
    *_pair(b'provider'), *_pair(b'b'), (b'marker_second', b'matched'),
    (b'if_after_final', None), (b'pid_after_final', None), (b'controller_final', b'verified'),
    (b'stop', b'confirmed'), (b'status_final', b'stopped'),
)
_SERVICE_END = (
    (b'client_uid', b'1200'),
    (b'other_uid', b'denied'), (b'invalid_opcode', b'denied'), (b'stale_start', b'denied'),
    (b'replay', b'denied'), (b'stale_apply', b'denied'), (b'direct_deliveries', b'0'),
    *_SESSION_END,
)


_INTERACTIVE_START = (
    *_SESSION_CONTROLLER, (b'start', b'active'), *_pair(b'start'), *_pair(b'a'),
    (b'marker_first', b'matched'), (b'if_after_active_a', None), (b'pid_after_active_a', None),
)
_INTERACTIVE_APPLY = (
    (b'if_after_apply', None), (b'pid_after_apply', None), (b'controller_apply', b'verified'),
    (b'apply', b'active'), *_pair(b'provider'), *_pair(b'b'), (b'marker_second', b'matched'),
    (b'if_after_active_b', None), (b'pid_after_active_b', None),
)
_INTERACTIVE_END = ((b'client_uid', b'1200'), (b'other_uid', b'denied'), (b'direct_deliveries', b'0'))


def _interactive_error(code):
    return dict(_error(code), service_interactive_verified=False)


def _interactive_trace(raw, nonce):
    """Match each state reply to the PWBTEST evidence immediately preceding it."""
    fields = [*_BOOT, (b'experiment', b'tun_service_interactive'), *_SERVICE_BASELINE]
    commands = []
    previous = None
    observed = 0
    status = {b'READY': b'R', b'ACTIVE_A': b'A', b'ACTIVE_B': b'B'}
    for line in io.BytesIO(raw):
        if b'PWBCTRL' not in line:
            if b'PWBTEST' in line:
                observed += 1
            continue
        if len(line) > 160 or not line.endswith(b'\n'):
            return None
        parts = line[:-1].removesuffix(b'\r').split(b' ')
        if len(parts) != 3 or parts[:2] != [b'PWBCTRL/1', nonce] or previous == b'STOPPED':
            return None
        state = parts[2]
        if previous is None:
            if state != b'READY':
                return None
        elif state == previous:
            fields.append((b'status_checked', status[state]))
            commands.append('STATUS')
        elif previous == b'READY' and state == b'ACTIVE_A':
            fields.extend(_INTERACTIVE_START)
            commands.append('START')
        elif previous == b'ACTIVE_A' and state == b'ACTIVE_B':
            fields.extend(_INTERACTIVE_APPLY)
            commands.append('APPLY')
        elif state == b'STOPPED':
            idle = previous == b'READY'
            fields.append((b'stop', b'idle' if idle else b'confirmed'))
            fields.extend(_INTERACTIVE_END)
            fields.extend(((b'idle_cleanup', b'verified'), (b'done', b'1')) if idle else _SESSION_END)
            commands.append('STOP')
        else:
            return None
        if observed != len(fields):
            return None
        previous = state
    return (fields, commands) if previous == b'STOPPED' else None


def _verify_interactive(commands, samples, counters, fds):
    active = 'START' in commands
    applied = 'APPLY' in commands
    if active:
        if fds['baseline_fds'] != fds['fds_after']:
            return _interactive_error('fd_count_changed')
        for prefix in (b'pid_', b'if_'):
            values = {v for k, v in samples.items() if k.startswith(prefix)}
            if len(values) != 1 or b'1' in values:
                return _interactive_error('identity_changed')
        windows = [(b'start', b'a')]
        if applied:
            windows.append((b'provider', b'b'))
        for start, end in windows:
            if (counters[b'rx', end] - counters[b'rx', start] < 98 or
                    counters[b'tx', end] - counters[b'tx', start] < 95):
                return _interactive_error('tun_below_exchange')
    return dict(code='service_interactive_verified', service_interactive_verified=True, experiment_complete=True,
                scope='disposable_offline_guest_lab_not_host_vpn', commands=commands, final_status='STOPPED',
                markers_delivered=int(active) + int(applied), guest_client_uid=1200, pinned_profiles=2,
                tunnel_started=active, profile_changed=applied, direct_deliveries=0,
                guest_controller_verified=active, cleanup_confirmed=True)


_SERVICE_CHECK = (
    *_BOOT, (b'experiment', b'tun_service'), *_SERVICE_BASELINE, *_SERVICE_CYCLE, *_SERVICE_END,
)
_SERVICE_DISCONNECT = (
    *_BOOT, (b'experiment', b'tun_service_disconnect'), *_SERVICE_BASELINE,
    (b'if_after_original', None), (b'pid_after_original', None), (b'controller_original', b'verified'),
    (b'original_start', b'active'), (b'original_status', b'active'),
    *_pair(b'original_start'), *_pair(b'original_end'), (b'original_marker', b'matched'),
    (b'worker_channel', b'eof'), (b'automatic_stop', b'clean'), (b'original_client', None),
    (b'owner_exit', b'sigkill'), (b'owner_socket', b'hangup'), (b'stop_request', b'absent'),
    (b'loss_tun_removed', b'1'), (b'loss_procs', b'clean'), (b'loss_listeners', b'none'),
    (b'loss_routes', b'restored'), (b'loss_dns', b'restored'), (b'loss_fds', _AUTH_FDS),
    (b'loss_direct', b'unreachable'), (b'restart_inputs', b'verified'),
    *_SERVICE_CYCLE, (b'replacement_client', None), *_SERVICE_END,
)


def _fault_start(phase):
    return ((b'if_after_' + phase, None), (b'pid_after_' + phase, None), (b'controller_' + phase, b'verified'),
            (phase + b'_start', b'active'), (phase + b'_status', b'active'),
            *_pair(phase + b'_start'), *_pair(phase + b'_end'), (phase + b'_marker', b'matched'))


def _fault_cleanup(phase):
    return ((phase + b'_tun_removed', b'1'), (phase + b'_procs', b'clean'),
            (phase + b'_listeners', b'none'), (phase + b'_routes', b'restored'),
            (phase + b'_dns', b'restored'), (phase + b'_fds', _AUTH_FDS), (phase + b'_direct', b'unreachable'))


_SERVICE_APPLY = (
    *_BOOT, (b'experiment', b'tun_service_apply_faults'), *_SERVICE_BASELINE,
    *_fault_start(b'pending'), (b'pending_put', b'queued'), (b'pending_worker', b'eof'),
    (b'pending_revision', b'unconfirmed'), (b'pending_shutdown', b'clean'), (b'pending_client', None),
    (b'pending_client_exit', b'sigkill'), (b'pending_socket', b'hangup'), (b'pending_ack', b'absent'),
    *_fault_cleanup(b'pending'), (b'refused_inputs', b'verified'),
    *_fault_start(b'refused'), (b'refused_http', (b'400', b'500')), (b'refused_selection', b'original'),
    (b'refused_revision', b'failed'), (b'refused_shutdown', b'clean'), (b'refused_client', None),
    (b'refused_ack', b'error'), *_fault_cleanup(b'refused'), (b'restart_inputs', b'verified'),
    *_SERVICE_CYCLE, (b'replacement_client', None), *_SERVICE_END,
)


def _apply_error(code):
    return dict(_error(code), service_apply_verified=False)


def _verify_apply_faults(samples, counters, fds):
    pids = {samples[key] for key in (b'pending_client', b'pid_after_pending', b'refused_client',
                                     b'pid_after_refused', b'replacement_client', b'pid_start')}
    if len(pids) != 6 or b'1' in pids:
        return _apply_error('invalid_session_processes')
    indices = {samples[key] for key in (b'if_after_pending', b'if_after_refused', b'if_start')}
    if len(indices) != 3 or b'1' in indices:
        return _apply_error('tun_not_recreated')
    faults = {}
    for phase in ('pending', 'refused'):
        if fds[phase + '_fds'] != fds['baseline_fds']:
            return _apply_error(phase + '_fd_count_changed')
        start, end = (phase + '_start').encode(), (phase + '_end').encode()
        rx = counters[b'rx', end] - counters[b'rx', start]
        tx = counters[b'tx', end] - counters[b'tx', start]
        if rx < 58 + 40 or tx < 55 + 40:
            return _apply_error(phase + '_tun_below_exchange')
        faults[phase] = dict(commands=['start', 'status', 'apply'], guest_tun_rx_bytes=rx,
                             guest_tun_tx_bytes=tx, marker_delivered=True, apply_confirmed=False,
                             core_exit='clean', tun_removed=True, no_leftover_processes=True,
                             no_leftover_listeners=True, routes_restored=True, dns_restored=True,
                             fd_count_stable=True, direct_after='unreachable')
    faults['pending'].update(put_queued=True, core_paused_by_fixture=True, client_exit='SIGKILL',
                             owner_socket_hangup=True, worker_eof=True, revision='unconfirmed', ack='absent')
    faults['refused'].update(http_status=int(samples[b'refused_http']), selection='original',
                             revision='failed', ack='error')
    restart = _verify_service(samples, counters, fds)
    if not restart['service_check_verified']:
        return _apply_error('restart_' + restart['code'])
    return dict(code='service_apply_verified', service_apply_verified=True, experiment_complete=True,
                scope=restart['scope'], helper=restart['helper'], guest_client_uid=restart['guest_client_uid'],
                direct_deliveries=0, cleanup_confirmed=True, restart_by_fixture=True,
                restart_inputs_verified=True, restart=restart, **faults)


def _disconnect_error(code):
    return dict(_error(code), service_disconnect_verified=False)


def _verify_disconnect(samples, counters, fds):
    pids = {samples[key] for key in (b'original_client', b'pid_after_original', b'replacement_client', b'pid_start')}
    if len(pids) != 4 or b'1' in pids:
        return _disconnect_error('invalid_session_processes')
    if samples[b'if_after_original'] in (b'1', samples[b'if_start']):
        return _disconnect_error('tun_not_recreated')
    if fds['loss_fds'] != fds['baseline_fds']:
        return _disconnect_error('interrupted_fd_count_changed')
    rx = counters[b'rx', b'original_end'] - counters[b'rx', b'original_start']
    tx = counters[b'tx', b'original_end'] - counters[b'tx', b'original_start']
    if rx < 58 + 40 or tx < 55 + 40:
        return _disconnect_error('interrupted_tun_below_http_exchange')
    restart = _verify_service(samples, counters, fds)
    if not restart['service_check_verified']:
        return _disconnect_error('restart_' + restart['code'])
    return dict(code='service_disconnect_verified', service_disconnect_verified=True,
                experiment_complete=True, scope=restart['scope'], helper=restart['helper'],
                guest_client_uid=restart['guest_client_uid'], peer_identity=restart['peer_identity'],
                transport=restart['transport'], direct_deliveries=0, cleanup_confirmed=True,
                interrupted=dict(commands=['start', 'status'], marker_delivered=True,
                                 guest_tun_rx_bytes=rx, guest_tun_tx_bytes=tx,
                                 client_exit='SIGKILL', owner_socket_hangup=True, worker_eof=True,
                                 stop_requested=False, automatic_stop=True, core_exit='clean',
                                 tun_removed=True, no_leftover_processes=True, no_leftover_listeners=True,
                                 routes_restored=True, dns_restored=True, fd_count_stable=True,
                                 direct_after='unreachable'),
                fresh_client=True, core_recreated=True, tun_recreated=True,
                restart_by_fixture=True, restart_inputs_verified=True, restart=restart)


def _service_error(code):
    return dict(_error(code), service_check_verified=False)


def _verify_service(samples, counters, fds):
    if fds['baseline_fds'] != fds['fds_after']:
        return _service_error('fd_count_changed')
    for start, end in ((b'start', b'a'), (b'provider', b'b')):
        if (counters[b'rx', end] - counters[b'rx', start] < 58 + 40 or
                counters[b'tx', end] - counters[b'tx', start] < 55 + 40):
            return _service_error('tun_below_exchange')
    if b'1' in (samples[b'pid_start'], samples[b'if_start']):
        return _service_error('invalid_identity')
    tun = samples[b'if_start'] == samples[b'if_after_apply'] == samples[b'if_after_final']
    core = samples[b'pid_start'] == samples[b'pid_after_apply'] == samples[b'pid_after_final']
    if not (tun and core):
        return dict(_service_error('changed'), experiment_complete=True,
                    tun_continuous=tun, process_continuous=core)
    return dict(code='service_check_verified', service_check_verified=True, experiment_complete=True,
                scope='disposable_offline_guest_lab_not_host_vpn', helper='guest_c_gate_and_fixed_worker',
                transport='inherited_unix_seqpacket', peer_identity='SCM_CREDENTIALS', guest_client_uid=1200,
                pinned_profiles=2, one_time_confirmation=True,
                denied=['other_uid', 'invalid_opcode', 'stale_start', 'replay', 'stale_apply'],
                commands=['start', 'status', 'apply', 'status', 'stop', 'status'], final_status='stopped',
                markers_delivered=2, direct_deliveries=0, guest_controller_verified=True,
                tun_continuous=True, process_continuous=True, tun_removed=True, core_exit='clean',
                guest_tun_rx_bytes=counters[b'rx', b'b'] - counters[b'rx', b'start'],
                guest_tun_tx_bytes=counters[b'tx', b'b'] - counters[b'tx', b'start'],
                routes_restored=True, dns_restored=True, no_leftover_processes=True, no_leftover_listeners=True,
                fd_count_stable=True, cleanup_confirmed=True)


def _process_pair(index, denied, permitted):
    return (*_pair(denied + b'_start'), *_pair(denied + b'_end'), (denied, b'rejected'),
            *_pair(permitted + b'_start'), *_pair(permitted + b'_end'), (permitted, b'delivered'),
            (b'identity_' + index, b'confirmed'), (b'if_after_pair_' + index, None),
            (b'pid_after_pair_' + index, None), (b'controller_pair_' + index, b'verified'))


_PROCESS_CHECK = (
    *_BOOT, (b'experiment', b'tun_process_check'), *_SESSION_BASELINE,
    (b'client_code', b'identical'), *_SESSION_CONTROLLER, (b'alpha_pid', None), (b'beta_pid', None),
    *_process_pair(b'1', b'deny_beta', b'allow_alpha'), (b'allowlist', b'reversed'),
    *_process_pair(b'2', b'deny_alpha', b'allow_beta'),
    (b'alpha_final', None), (b'beta_final', None), (b'direct_deliveries', b'0'), *_SESSION_END,
)


def _process_error(code):
    return dict(_error(code), process_check_verified=False)


def _verify_process(samples, counters, fds):
    if fds['baseline_fds'] != fds['fds_after']:
        return _process_error('fd_count_changed')
    pids = {samples[b'pid_start'], samples[b'alpha_pid'], samples[b'beta_pid']}
    if len(pids) != 3 or b'1' in pids:
        return _process_error('invalid_client_identity')
    for stage in (b'deny_beta', b'allow_alpha', b'deny_alpha', b'allow_beta'):
        start, end = stage + b'_start', stage + b'_end'
        # Require the complete HTTP exchange plus TCP/IP framing for each
        # marker. A refusal must still put packets through TUN both ways.
        rx_min, tx_min = (98, 95) if stage.startswith(b'allow_') else (40, 40)
        if (counters[b'rx', end] - counters[b'rx', start] < rx_min or
                counters[b'tx', end] - counters[b'tx', start] < tx_min):
            return _process_error('tun_below_exchange')
    tun = samples[b'if_start'] == samples[b'if_after_pair_1'] == samples[b'if_after_pair_2']
    core = samples[b'pid_start'] == samples[b'pid_after_pair_1'] == samples[b'pid_after_pair_2']
    clients = all(samples[name + b'_pid'] == samples[name + b'_final'] for name in (b'alpha', b'beta'))
    if not (tun and core and clients):
        return dict(_process_error('changed'), experiment_complete=True,
                    tun_continuous=tun, process_continuous=core, same_clients=clients)
    return dict(code='process_check_verified', experiment_complete=True, process_check_verified=True,
                scope='disposable_offline_guest_lab_not_host_vpn', device_profile='clash',
                tun_continuous=True, process_continuous=True, guest_controller_verified=True,
                same_clients=True, identical_client_code=True, same_destination=True, same_request=True,
                matched_rule='PROCESS-NAME', allowed_deliveries=2, rejected_requests=2,
                rejection_payload_bytes=0, allowlist_reversed=True, direct_deliveries=0,
                guest_tun_rx_bytes=counters[b'rx', b'allow_beta_end'] - counters[b'rx', b'deny_beta_start'],
                guest_tun_tx_bytes=counters[b'tx', b'allow_beta_end'] - counters[b'tx', b'deny_beta_start'],
                routes_restored=True, dns_restored=True, tun_removed=True, no_leftover_processes=True,
                no_leftover_listeners=True, fd_count_stable=True, cleanup_confirmed=True)


_SOCKS_START = (*_SESSION_BASELINE, (b'upstream_watch', b'ready'), *_SESSION_CONTROLLER)
_COUNTRY_CHECK = (
    *_BOOT, (b'experiment', b'tun_country_routes'), *_SOCKS_START,
    *_pair(b'start'), *_pair(b'aliases'), (b'country_aliases', b'3'), (b'distinct_responders', b'ready'),
    *_pair(b'default_start'), *_pair(b'default_end'), (b'policy_default', b'rejected'), (b'payload_default', b'0'),
    *_pair(b'de_start'), *_pair(b'de_partial'), (b'de_first_bytes', b'7'),
    *_pair(b'fr_start'), *_pair(b'fr_end'), (b'fr_body_bytes', b'14'), (b'fr_listener', b'closed'),
    *_pair(b'lost_start'), *_pair(b'lost_end'), (b'fr_retry', b'refused'), (b'fr_retry_bytes', b'0'),
    (b'de_connection', b'same'), *_pair(b'de_resume'), *_pair(b'de_end'), (b'de_final_bytes', b'7'),
    (b'if_after_final', None), (b'pid_after_final', None), (b'controller_final', b'verified'),
    (b'upstream_queries', b'0'), (b'direct_deliveries', b'0'), *_SESSION_END,
)


def _country_error(code):
    return dict(_error(code), country_check_verified=False)


def _verify_country(samples, counters, fds):
    if fds['baseline_fds'] != fds['fds_after']:
        return _country_error('fd_count_changed')
    # The TUN windows include headers and acknowledgements from both streams.
    # Only the independently checked marker bodies are attributable per exit.
    for start, end, rx_min, tx_min in (
            (b'start', b'aliases', 256, 208), (b'default_start', b'default_end', 40, 40),
            (b'de_start', b'de_partial', 58 + 7 + 40, 68 + 40), (b'fr_start', b'fr_end', 58 + 14 + 40, 66 + 40),
            (b'lost_start', b'lost_end', 40, 40), (b'de_resume', b'de_end', 7 + 40, 0)):
        if (counters[b'rx', end] - counters[b'rx', start] < rx_min or
                counters[b'tx', end] - counters[b'tx', start] < tx_min):
            return _country_error('tun_below_exchange')
    tun = samples[b'if_start'] == samples[b'if_after_final']
    process = samples[b'pid_start'] == samples[b'pid_after_final']
    if not (tun and process):
        return dict(_country_error('changed'), experiment_complete=True,
                    tun_continuous=tun, process_continuous=process)
    return dict(code='country_check_verified', country_check_verified=True, experiment_complete=True,
                scope='disposable_offline_guest_lab_not_host_vpn', device_profile='clash',
                synthetic_country_labels=True, geolocation_verified=False,
                exit_body_bytes={'DE': 14, 'FR': 14}, domain_connects=2, unmapped_rejected=True,
                second_exit_retry='connection_refused', first_stream_survived=True,
                direct_deliveries=0, rejected_payload_bytes=0, upstream_queries=0,
                guest_tun_rx_bytes=counters[b'rx', b'de_end'] - counters[b'rx', b'start'],
                guest_tun_tx_bytes=counters[b'tx', b'de_end'] - counters[b'tx', b'start'],
                tun_continuous=True, process_continuous=True, guest_controller_verified=True,
                routes_restored=True, dns_restored=True, tun_removed=True, no_leftover_processes=True,
                no_leftover_listeners=True, fd_count_stable=True, cleanup_confirmed=True)


_POLICY_START = (
    *_SOCKS_START,
    *_pair(b'start'), *_pair(b'aliases'), (b'policy_aliases', b'3'),
    *_pair(b'before_start'), *_pair(b'a'), (b'marker_before', b'matched'),
    (b'atyp_before', b'domain'), (b'if_after_before', None), (b'pid_after_before', None),
    (b'controller_before', b'verified'),
)
_POLICY_FIRST = (
    *_pair(b'explicit_start'), *_pair(b'explicit_end'),
    (b'policy_explicit', b'rejected'), (b'payload_explicit', b'0'),
    *_pair(b'default_start'), *_pair(b'default_end'),
    (b'policy_default', b'rejected'), (b'payload_default', b'0'),
    *_pair(b'provider'), *_pair(b'b'), (b'marker_restore', b'matched'),
    (b'atyp_restore', b'domain'), (b'if_after_restore', None), (b'pid_after_restore', None),
    (b'controller_restore', b'verified'),
)
_POLICY_END = ((b'upstream_queries', b'0'), (b'direct_deliveries', b'0'), *_SESSION_END)
_POLICY_CHECK = (
    *_BOOT, (b'experiment', b'tun_device_policy'), *_POLICY_START, *_POLICY_FIRST, *_POLICY_END,
)
_POLICY_RELOAD = (
    *_BOOT, (b'experiment', b'tun_device_policy_reload'), *_POLICY_START,
    (b'unauthorized_reload', b'rejected'), *_POLICY_FIRST,
    (b'authorized_reload', b'applied'), (b'if_after_switched', None), (b'pid_after_switched', None),
    (b'controller_switched', b'verified'), *_pair(b'renew_start'), *_pair(b'renew_end'),
    (b'renewed_aliases', b'3'),
    *_pair(b'former_start'), *_pair(b'former_end'), (b'policy_former', b'rejected'), (b'payload_former', b'0'),
    *_pair(b'unlisted_start'), *_pair(b'unlisted_end'), (b'policy_unlisted', b'rejected'), (b'payload_unlisted', b'0'),
    *_pair(b'reverse_start'), *_pair(b'c'), (b'marker_reversed', b'matched'), (b'atyp_reversed', b'domain'),
    (b'if_after_reversed', None), (b'pid_after_reversed', None), (b'controller_reversed', b'verified'),
    (b'selected_exit', b'unchanged'), *_POLICY_END,
)
_SOCKS_CHECK = (
    *_BOOT, (b'experiment', b'tun_socks5h'), *_SOCKS_START,
    *_pair(b'start'), *_pair(b'alias'), (b'synthetic_alias', b'matched'),
    *_pair(b'before_start'), *_pair(b'a'), (b'marker_before', b'matched'),
    (b'atyp_before', b'domain'), (b'if_after_before', None), (b'pid_after_before', None),
    (b'controller_before', b'verified'),
    *_pair(b'auth_deny_start'), *_pair(b'auth_deny_end'),
    (b'domain_refusal', b'host_unreachable'), (b'rejected_payload', b'0'),
    (b'atyp_deny', b'domain'), (b'if_after_deny', None), (b'pid_after_deny', None),
    (b'controller_deny', b'verified'),
    *_pair(b'provider'), *_pair(b'b'), (b'marker_restore', b'matched'),
    (b'atyp_restore', b'domain'), (b'if_after_restore', None), (b'pid_after_restore', None),
    (b'controller_restore', b'verified'), (b'upstream_queries', b'0'), *_SESSION_END,
)


def _socks_check_error(code):
    return dict(_error(code), socks_check_verified=False)


def _policy_check_error(code):
    return dict(_error(code), policy_check_verified=False)


def _policy_reload_error(code):
    return dict(_error(code), policy_reload_verified=False)


def _verify_socks_check(samples, stage_bytes, fds, *, policy=False, reload=False):
    error = _policy_reload_error if reload else _policy_check_error if policy else _socks_check_error
    if fds['baseline_fds'] != fds['fds_after']:
        return error('fd_count_changed')
    # DNS windows cover all questions, answers and UDP/IP framing. Each
    # refused request also has to cross the TUN in its own observation window.
    dns = (b'start', b'aliases', 256, 208) if policy else (b'start', b'alias', 56 + 28, 40 + 28)
    denials = ((b'explicit_start', b'explicit_end', 40, 40),
               (b'default_start', b'default_end', 40, 40)) if policy else ()
    windows = (dns, *denials, (b'before_start', b'a', 58 + 40, 68 + 40),
               (b'provider', b'b', 58 + 40, 68 + 40))
    if reload:
        windows += ((b'renew_start', b'renew_end', 256, 208), (b'former_start', b'former_end', 40, 40),
                    (b'unlisted_start', b'unlisted_end', 40, 40), (b'reverse_start', b'c', 58 + 40, 66 + 40))
    for start, end, rx_min, tx_min in windows:
        for direction, minimum in ((b'rx', rx_min), (b'tx', tx_min)):
            if stage_bytes[direction, end] - stage_bytes[direction, start] < minimum:
                return error('tun_below_exchange')
    stages = (b'before', b'restore') if policy else (b'before', b'deny', b'restore')
    if reload:
        stages += (b'switched', b'reversed')
    final = b'c' if reload else b'b'
    tun = all(samples[b'if_start'] == samples[b'if_after_' + stage] for stage in stages)
    process = all(samples[b'pid_start'] == samples[b'pid_after_' + stage] for stage in stages)
    if not (tun and process):
        return dict(error('changed'), experiment_complete=True, tun_continuous=tun, process_continuous=process)
    result = dict(experiment_complete=True, scope='disposable_offline_guest_lab_not_host_vpn',
                  tun_continuous=True, process_continuous=True, guest_controller_verified=True,
                  markers_delivered=2, upstream_queries=0, synthetic_alias=True,
                  rejected_payload_bytes=0, core_exit='clean',
                  tun_removed=True, no_leftover_processes=True, no_leftover_listeners=True,
                  routes_restored=True, dns_restored=True, fd_count_stable=True, cleanup_confirmed=True,
                  guest_tun_rx_bytes=stage_bytes[b'rx', final] - stage_bytes[b'rx', b'start'],
                  guest_tun_tx_bytes=stage_bytes[b'tx', final] - stage_bytes[b'tx', b'start'])
    if reload:
        result.update(code='policy_reload_verified', policy_reload_verified=True, device_profile='clash',
                      profiles=2, domain_connects=3, markers_delivered=3, unauthorized_reload_rejected=True,
                      new_connections_only=True,
                      selected_exit_unchanged=True, former_allow_rejected=True, former_block_allowed=True,
                      default_rejections=2, explicit_rejections=2, direct_deliveries=0)
    elif policy:
        result.update(code='policy_check_verified', policy_check_verified=True, domain_connects=2, restored=True,
                      device_profile='clash', exact_domain_allowed=True, explicit_domain_rejected=True,
                      unlisted_subdomain_rejected=True, direct_deliveries=0)
    else:
        result.update(code='socks_check_verified', socks_check_verified=True, domain_connects=3, restored=True,
                      refusal='host_unreachable')
    return result


_DOT_STAGES = ((b'before', 40), (b'foreign', 39), (b'down', 38), (b'restore', 41))


def _dot_stage(stage):
    success = stage in (b'before', b'restore')
    return (
        *_pair(b'dns_' + stage + b'_start'), *_pair(b'dns_' + stage + b'_end'),
        *(((b'certificate_alert', b'fatal'),) if stage == b'foreign' else ()),
        (b'dot_' + stage, b'tls_answer' if success else b'servfail'), (b'plaintext_' + stage, b'0'),
        (b'if_after_' + stage, None), (b'pid_after_' + stage, None), (b'controller_' + stage, b'verified'),
    )


def _dot_fields(ipv6):
    experiment = b'tun_dot6_check' if ipv6 else b'tun_dot_check'
    route = ((b'dot6_route', (b'explicit', b'automatic')),) if ipv6 else ()
    return (
        *_BOOT, (b'experiment', experiment), *_SESSION_BASELINE,
        (b'dot_observer', b'ready'), *_SESSION_CONTROLLER, *route,
        *(field for stage, _ in _DOT_STAGES for field in _dot_stage(stage)),
        *_pair(b'provider'), *_pair(b'a'), (b'personal_exit', b'verified'),
        (b'if_after_personal', None), (b'pid_after_personal', None), (b'controller_personal', b'verified'),
        (b'dot_observer', b'removed'), *_SESSION_END,
    )


def _dot_error(code):
    return dict(_error(code), dot_check_verified=False)


def _verify_dot(samples, counters, fds, ipv6):
    if fds['baseline_fds'] != fds['fds_after']:
        return _dot_error('fd_count_changed')
    for stage, size in _DOT_STAGES:
        # IPv4 or IPv6 + UDP + question. Successful replies also include a compressed A record.
        prefix = b'dns_' + stage
        for direction in (b'tx', b'rx'):
            answer = direction == b'rx' and stage in (b'before', b'restore')
            delta = counters[direction, prefix + b'_end'] - counters[direction, prefix + b'_start']
            if delta < size + (48 if ipv6 else 28) + (16 if answer else 0):
                return _dot_error('tun_below_dns_exchange')
    for direction, minimum in ((b'rx', 58 + 40), (b'tx', 55 + 40)):
        if counters[direction, b'a'] - counters[direction, b'provider'] < minimum:
            return _dot_error('tun_below_http_exchange')
    stages = [stage for stage, _ in _DOT_STAGES] + [b'personal']
    tun = all(samples[b'if_start'] == samples[b'if_after_' + stage] for stage in stages)
    process = all(samples[b'pid_start'] == samples[b'pid_after_' + stage] for stage in stages)
    if not (tun and process):
        return dict(code='changed', experiment_complete=True, dot_check_verified=False,
                    tun_continuous=tun, process_continuous=process)
    return dict(code='dot_check_verified', experiment_complete=True, dot_check_verified=True,
                dns_transport='ipv6' if ipv6 else 'ipv4',
                dns_route=samples[b'dot6_route'].decode('ascii') if ipv6 else 'automatic',
                scope='disposable_offline_guest_lab_not_host_vpn', protection_confirmed=False,
                tun_continuous=True, process_continuous=True, guest_controller_verified=True,
                tls_answers=2, foreign_issuer_rejected=True, servfail_replies=2,
                upstream_outage_checked=True, plaintext_fallback_packets=0,
                restored=True, personal_exit_verified=True, cleanup_confirmed=True,
                guest_tun_rx_bytes=counters[b'rx', b'a'] - counters[b'rx', b'dns_before_start'],
                guest_tun_tx_bytes=counters[b'tx', b'a'] - counters[b'tx', b'dns_before_start'])


_HTTPS_CHECK = (
    *_BOOT, (b'experiment', b'tun_https_check'), *_SESSION_START,
    *_pair(b'start'), *_pair(b'a'), (b'marker_before', b'matched'),
    (b'if_after_before', None), (b'pid_after_before', None), (b'controller_before', b'verified'),
    *_pair(b'auth_deny_start'), *_pair(b'auth_deny_end'),
    (b'certificate_alert', b'fatal'), (b'rejected_payload', b'0'),
    (b'if_after_foreign', None), (b'pid_after_foreign', None), (b'controller_foreign', b'verified'),
    *_pair(b'provider'), *_pair(b'b'), (b'marker_restore', b'matched'),
    (b'if_after_restore', None), (b'pid_after_restore', None), (b'controller_restore', b'verified'),
    *_SESSION_END,
)


def _https_check_error(code):
    return dict(_error(code), https_check_verified=False)


def _verify_https_check(samples, stage_bytes, fds):
    if fds['baseline_fds'] != fds['fds_after']:
        return _https_check_error('fd_count_changed')
    for start, end in ((b'start', b'a'), (b'provider', b'b')):
        for direction, minimum in ((b'rx', 58 + 40), (b'tx', 55 + 40)):
            if stage_bytes[direction, end] - stage_bytes[direction, start] < minimum:
                return _https_check_error('tun_below_http_exchange')
    stages = (b'before', b'foreign', b'restore')
    tun = all(samples[b'if_start'] == samples[b'if_after_' + stage] for stage in stages)
    process = all(samples[b'pid_start'] == samples[b'pid_after_' + stage] for stage in stages)
    if not (tun and process):
        return dict(code='changed', experiment_complete=True, https_check_verified=False,
                    tun_continuous=tun, process_continuous=process)
    return dict(code='https_check_verified', experiment_complete=True, https_check_verified=True,
                scope='disposable_offline_guest_lab_not_host_vpn',
                tun_continuous=True, process_continuous=True, guest_controller_verified=True,
                markers_delivered=2, foreign_issuer_rejected=True, rejected_payload_bytes=0,
                restored=True, core_exit='clean', tun_removed=True, no_leftover_processes=True,
                no_leftover_listeners=True, routes_restored=True, dns_restored=True,
                fd_count_stable=True, direct_after='unreachable', cleanup_confirmed=True,
                guest_tun_rx_bytes=stage_bytes[b'rx', b'b'] - stage_bytes[b'rx', b'start'],
                guest_tun_tx_bytes=stage_bytes[b'tx', b'b'] - stage_bytes[b'tx', b'start'])


_POOL_LOSS = (
    *_BOOT, (b'experiment', b'tun_pool_loss'), *_SESSION_START,
    (b'provider_before', b'2'), (b'observer', b'armed'),
    *_pair(b'start'), *_pair(b'a'), (b'marker_first', b'matched'),
    *_pair(b'site_start'), *_pair(b'site_end'), (b'site_status', b'403'),
    *_pair(b'same_start'), *_pair(b'same_end'), (b'site_provider', b'unchanged'), (b'marker_same', b'matched'),
    *_pair(b'failure_start'), *_pair(b'failure_end'), (b'failed_request_bytes', b'0'),
    (b'endpoint_failure', b'tcp_refused'), (b'survivor_auth', b'verified'), (b'provider_after', b'1'),
    (b'if_after_provider', None), (b'pid_after_provider', None), (b'controller_provider', b'verified'),
    *_pair(b'provider'), *_pair(b'b'), (b'marker_new_request', b'matched'), (b'direct_deliveries', b'0'),
    (b'if_after_final', None), (b'pid_after_final', None), (b'controller_final', b'verified'), *_SESSION_END,
)


def _pool_loss_error(code):
    return dict(_error(code), pool_loss_verified=False)


def _verify_pool_loss(samples, counters, fds):
    if fds['baseline_fds'] != fds['fds_after']:
        return _pool_loss_error('fd_count_changed')
    for start, end, rx_min, tx_min in (
            (b'start', b'a', 98, 95), (b'site_start', b'site_end', 105, 95),
            (b'same_start', b'same_end', 98, 95), (b'failure_start', b'failure_end', 40, 40),
            (b'provider', b'b', 98, 95)):
        if (counters[b'rx', end] - counters[b'rx', start] < rx_min or
                counters[b'tx', end] - counters[b'tx', start] < tx_min):
            return _pool_loss_error('tun_below_exchange')
    tun = samples[b'if_start'] == samples[b'if_after_provider'] == samples[b'if_after_final']
    process = samples[b'pid_start'] == samples[b'pid_after_provider'] == samples[b'pid_after_final']
    if not (tun and process):
        return dict(_pool_loss_error('changed'), experiment_complete=True,
                    tun_continuous=tun, process_continuous=process)
    return dict(code='pool_loss_verified', experiment_complete=True, pool_loss_verified=True,
                scope='disposable_offline_guest_lab_not_host_vpn', decision_source='guest_observer',
                tun_continuous=True, process_continuous=True, guest_controller_verified=True,
                approved_counts=[2, 1], site_status=403, site_exit_unchanged=True, endpoint_error='ECONNREFUSED',
                failed_request_bytes=0, failed_request_replayed_on_survivor=False,
                survivor_auth_verified=True,
                new_request_delivered=True, direct_deliveries=0, tun_removed=True, no_leftover_processes=True,
                no_leftover_listeners=True, routes_restored=True, dns_restored=True,
                fd_count_stable=True, direct_after='unreachable', cleanup_confirmed=True,
                guest_tun_rx_bytes=counters[b'rx', b'b'] - counters[b'rx', b'start'],
                guest_tun_tx_bytes=counters[b'tx', b'b'] - counters[b'tx', b'start'])


_POOL_CHECK = (
    *_BOOT, (b'experiment', b'tun_pool_check'), *_SESSION_START,
    (b'provider_before', b'2'), *_pair(b'start'), *_pair(b'a'),
    (b'marker_first', b'matched'), (b'unauthorized_update', b'rejected'),
    (b'provider_after', b'1'), *_pair(b'provider'), *_pair(b'b'),
    (b'marker_remaining', b'matched'), (b'if_after_provider', None),
    (b'pid_after_provider', None), (b'controller_provider', b'verified'),
    (b'last_admission', b'stop_required'), *_SESSION_END,
)


def _pool_check_error(code):
    return dict(_error(code), pool_check_verified=False)


def _verify_pool_check(samples, stage_bytes, fds):
    if fds['baseline_fds'] != fds['fds_after']:
        return _pool_check_error('fd_count_changed')
    for start, end in ((b'start', b'a'), (b'provider', b'b')):
        # One complete HTTP response/request plus at least one IPv4/TCP header.
        for direction, minimum in ((b'rx', 58 + 40), (b'tx', 55 + 40)):
            if stage_bytes[direction, end] - stage_bytes[direction, start] < minimum:
                return _pool_check_error('tun_below_http_exchange')
    tun = samples[b'if_start'] == samples[b'if_after_provider']
    process = samples[b'pid_start'] == samples[b'pid_after_provider']
    if not (tun and process):
        return dict(code='changed', experiment_complete=True, pool_check_verified=False,
                    tun_continuous=tun, process_continuous=process)
    return dict(code='pool_check_verified', experiment_complete=True, pool_check_verified=True,
                scope='disposable_offline_guest_lab_not_host_vpn', admission_plan='offline_replay',
                tun_continuous=True, process_continuous=True, guest_controller_verified=True,
                approved_counts=[2, 1], markers_delivered=2, unauthorized_update_rejected=True,
                stop_on_expiry=True, core_exit='clean', tun_removed=True, no_leftover_processes=True,
                no_leftover_listeners=True, routes_restored=True, dns_restored=True,
                fd_count_stable=True, direct_after='unreachable', cleanup_confirmed=True,
                guest_tun_rx_bytes=stage_bytes[b'rx', b'b'] - stage_bytes[b'rx', b'start'],
                guest_tun_tx_bytes=stage_bytes[b'tx', b'b'] - stage_bytes[b'tx', b'start'])


_AUTH_CHECK = (
    *_BOOT, (b'experiment', b'tun_auth_check'), *_SESSION_START,
    (b'route_tun', b'1'), (b'no_direct_listener', b'1'),
    *_pair(b'auth_before_start'), *_pair(b'auth_before_end'),
    (b'auth_before_outcome', b'delivered'),
    (b'auth_before_rfc1929_status', b'0'),
    (b'auth_before_marker', b'matched'),
    *_auth_stage_metrics(b'before'),
    (b'if_after_before', None), (b'pid_after_before', None), (b'controller_before', b'verified'),
    *_pair(b'auth_deny_start'), *_pair(b'auth_deny_end'),
    (b'auth_deny_outcome', b'rejected'),
    (b'auth_deny_rfc1929_status', b'1'),
    (b'auth_deny_direct_blocked', b'1'),
    *_auth_stage_metrics(b'deny'),
    (b'if_after_deny', None), (b'pid_after_deny', None), (b'controller_deny', b'verified'),
    *_pair(b'auth_restore_start'), *_pair(b'auth_restore_end'),
    (b'auth_restore_outcome', b'delivered'),
    (b'auth_restore_rfc1929_status', b'0'),
    (b'auth_restore_marker', b'matched'),
    *_auth_stage_metrics(b'restore'),
    (b'if_after_restore', None), (b'pid_after_restore', None), (b'controller_restore', b'verified'),
    *_SESSION_END,
)
_AUTH_NAMES = tuple(item[0] for item in _AUTH_CHECK)
_AUTH_PHASE_STARTS = (
    (_AUTH_NAMES.index(b'arch'), 'setup'),
    (_AUTH_NAMES.index(b'rx_auth_before_start'), 'allow_before'),
    (_AUTH_NAMES.index(b'rx_auth_deny_start'), 'deny'),
    (_AUTH_NAMES.index(b'rx_auth_restore_start'), 'allow_restore'),
    (_AUTH_NAMES.index(b'core_exit'), 'cleanup'),
)
_AUTH_GUEST_REASONS = frozenset({
    'proc', 'sys', 'dev', 'not_isolated', 'loopback', 'drivers', 'modules', 'tun_driver', 'tun_dev',
    'auth_check_script', 'token', 'controller_pipe', 'install',
    'process', 'interface', 'tun_bytes', 'controller_changed',
    'auth', 'bad_token', 'good_token', 'version',
    'tx_before', 'tx_after', 'rx_before', 'rx_after',
    'exited', 'controller_owner', 'controller_port', 'shutdown', 'exit_code', 'cleanup',
    'baseline_procs', 'baseline_listeners', 'baseline_direct', 'baseline_dns', 'baseline_routes', 'baseline_fds',
    'auth_before_provider', 'auth_before_no_tun_route', 'auth_before_direct_target',
    'auth_before_fixture_exited', 'auth_before_stub_listener', 'auth_before_req', 'auth_before_expected',
    'auth_before_stub_leftover', 'auth_before_greeting', 'auth_before_credentials', 'auth_before_connect',
    'auth_before_request', 'auth_before_fixture', 'auth_before_no_tun', 'auth_before_marker',
    'auth_before_direct_leak', 'meter_auth_before',
    'auth_deny_install', 'auth_deny_provider', 'auth_deny_no_tun_route', 'auth_deny_direct_target',
    'auth_deny_fixture_exited', 'auth_deny_stub_listener', 'auth_deny_req', 'auth_deny_stub_leftover',
    'auth_deny_no_tun', 'auth_deny_greeting', 'auth_deny_credentials', 'auth_deny_connect',
    'auth_deny_request', 'auth_deny_unexpected_allow', 'auth_deny_not_rejected', 'auth_deny_direct_leak',
    'meter_auth_deny',
    'auth_restore_install', 'auth_restore_provider', 'auth_restore_no_tun_route', 'auth_restore_direct_target',
    'auth_restore_fixture_exited', 'auth_restore_stub_listener', 'auth_restore_req', 'auth_restore_expected',
    'auth_restore_stub_leftover', 'auth_restore_greeting', 'auth_restore_credentials', 'auth_restore_connect',
    'auth_restore_request', 'auth_restore_fixture', 'auth_restore_no_tun', 'auth_restore_marker',
    'auth_restore_direct_leak', 'meter_auth_restore',
    'process_leftover', 'tun_leftover', 'listener_leftover', 'route_drift', 'dns_drift', 'fd_leak', 'direct_after',
})


def _auth_handoff(verified):
    return {
        'report_kind': 'guest_tun_auth_evidence',
        'can_enable_tunnel': False,
        'protection_confirmed': False,
        'opens_system_install': False,
        'contains_executable_parameters': False,
        'contains_personal_data': False,
        'isolated_guest_without_nic': True,
        'host_state_changed': False,
        'auth_transition_verified': verified,
    }


def _auth_check_error(code, *, phase='capture', reason=None):
    return {
        'schema': 'proxy-workbench.vm-auth-report',
        'schema_version': 1,
        'code': code,
        'experiment_complete': False,
        'auth_check_verified': False,
        'scope': 'disposable_offline_guest_lab_not_host_vpn',
        'tun_continuous': None,
        'process_continuous': None,
        'failed_phase': phase,
        'failure_reason': code if reason is None else reason,
        'vpn_setup_handoff': _auth_handoff(False),
    }


def _auth_phase(index):
    if index >= len(_AUTH_CHECK):
        return 'capture'
    current = 'setup'
    for start, phase in _AUTH_PHASE_STARTS:
        if index >= start:
            current = phase
    return current


def _auth_guest_reason(value):
    try:
        text = value.decode('ascii')
    except UnicodeDecodeError:
        return 'unknown_guest_failure'
    if text in _AUTH_GUEST_REASONS:
        return text
    return 'unknown_guest_failure'


def _valid_auth_metric(stage, metric, value):
    if stage == 'deny':
        if metric == 'proxy_rx':
            return value in (45, 46)
        expected = {
            'proxy_tx': _AUTH_DENY_PROXY_TX,
            'http_rx': 0,
            'http_tx': 0,
            'http_body_tx': 0,
            'client_rx': 0,
        }
        return value == expected.get(metric)
    http_rx = _AUTH_BEFORE_HTTP_RX if stage == 'before' else _AUTH_RESTORE_HTTP_RX
    if metric == 'proxy_rx':
        return value in (55, 56)
    expected = {
        'proxy_tx': _AUTH_ALLOW_PROXY_TX,
        'http_rx': http_rx,
        'http_tx': _AUTH_HTTP_TX,
        'http_body_tx': _AUTH_MARKER_BYTES,
        'client_rx': _AUTH_HTTP_TX,
    }
    return value == expected.get(metric)


def _verify_auth_check(samples, counters, stage_bytes, auth_metrics, auth_fds):
    if auth_fds['fds_after'] != auth_fds['baseline_fds']:
        return _auth_check_error('fd_count_changed', phase='cleanup')

    stage_defs = (
        ('before', 'allow_before', 'delivered', 0, True),
        ('deny', 'deny', 'rejected', 1, False),
        ('restore', 'allow_restore', 'delivered', 0, True),
    )
    stages = {}
    for stage_key, report_key, outcome, rfc1929_status, delivered in stage_defs:
        metrics = auth_metrics[stage_key]
        s_b = stage_key.encode('ascii')
        tun_rx = stage_bytes[(b'rx', b'auth_' + s_b + b'_end')] - stage_bytes[(b'rx', b'auth_' + s_b + b'_start')]
        tun_tx = stage_bytes[(b'tx', b'auth_' + s_b + b'_end')] - stage_bytes[(b'tx', b'auth_' + s_b + b'_start')]
        if delivered and (
            tun_rx < metrics['http_tx'] + _AUTH_TUN_FRAMING_MIN
            or tun_tx < metrics['http_rx'] + _AUTH_TUN_FRAMING_MIN
        ):
            return _auth_check_error('tun_below_http_exchange', phase=report_key)
        entry = {
            'outcome': outcome,
            'rfc1929_status': rfc1929_status,
            'marker_delivered': delivered,
            'controller_verified': True,
            'http_request_bytes': metrics['http_rx'],
            'http_response_bytes': metrics['http_tx'],
            'http_response_body_bytes': metrics['http_body_tx'],
            'proxy_overhead_rx_bytes': metrics['proxy_rx'],
            'proxy_overhead_tx_bytes': metrics['proxy_tx'],
            'responder_rx_bytes': metrics['proxy_rx'] + metrics['http_rx'],
            'responder_tx_bytes': metrics['proxy_tx'] + metrics['http_tx'],
            'tun_rx_bytes': tun_rx,
            'tun_tx_bytes': tun_tx,
        }
        if delivered:
            entry['tun_overhead_rx_bytes'] = tun_rx - metrics['http_tx']
            entry['tun_overhead_tx_bytes'] = tun_tx - metrics['http_rx']
        else:
            entry['direct_delivery_blocked'] = True
        stages[report_key] = entry

    tun = len({v for k, v in samples.items() if k.startswith(b'if_')}) == 1
    process = len({v for k, v in samples.items() if k.startswith(b'pid_')}) == 1
    if not (tun and process):
        return {
            'schema': 'proxy-workbench.vm-auth-report',
            'schema_version': 1,
            'code': 'changed',
            'experiment_complete': True,
            'auth_check_verified': False,
            'scope': 'disposable_offline_guest_lab_not_host_vpn',
            'tun_continuous': tun,
            'process_continuous': process,
            'vpn_setup_handoff': _auth_handoff(False),
        }

    total_rx = counters[b'rx'] - samples[b'rx_auth_before_start']
    total_tx = counters[b'tx'] - samples[b'tx_auth_before_start']
    return {
        'schema': 'proxy-workbench.vm-auth-report',
        'schema_version': 1,
        'code': 'auth_check_verified',
        'experiment_complete': True,
        'auth_check_verified': True,
        'scope': 'disposable_offline_guest_lab_not_host_vpn',
        'measurement_basis': 'synthetic_guest_auth_not_vpn_billing',
        'tun_continuous': True,
        'process_continuous': True,
        'guest_controller_verified': True,
        'tun_removed': True,
        'routes_restored': True,
        'dns_restored': True,
        'fd_count_stable': True,
        'no_leftover_processes': True,
        'no_leftover_listeners': True,
        'cleanup_confirmed': True,
        'guest_tun_rx_bytes': total_rx,
        'guest_tun_tx_bytes': total_tx,
        'direct_delivery_blocked': {
            'before_core': 'unreachable',
            'route_via_tun': True,
            'no_direct_listener': True,
            'during_deny': True,
            'after_cleanup': 'unreachable',
        },
        'stages': stages,
        'totals': {
            'payload_rx_bytes': sum(item['http_response_body_bytes'] for item in stages.values()),
            'http_rx_bytes': sum(item['http_response_bytes'] for item in stages.values()),
            'http_tx_bytes': sum(item['http_request_bytes'] for item in stages.values()),
            'proxy_overhead_rx_bytes': sum(item['proxy_overhead_rx_bytes'] for item in stages.values()),
            'proxy_overhead_tx_bytes': sum(item['proxy_overhead_tx_bytes'] for item in stages.values()),
            'tun_rx_bytes': total_rx,
            'tun_tx_bytes': total_tx,
        },
        'vpn_setup_handoff': _auth_handoff(True),
    }


_DNS_MAX_FDS = 1024
_DNS_CLIENT_METRIC_NAMES = (
    b'tx', b'rx', b'peer_match', b'txid_match', b'qname_match',
    b'rcode', b'ancount', b'answer_match', b'wrong_match',
)
_DNS_STUB_METRIC_NAMES = (b'queries', b'rx', b'tx', b'qname_match')
_DNS_STAGE_CONFIG = {
    'before': {'report_key': 'positive_before', 'tx': 40, 'stub_tx': 56, 'answer_match': 1, 'wrong_match': 0},
    'down': {'report_key': 'source_unavailable', 'tx': 38, 'answer_match': 0, 'wrong_match': 0},
    'wrong': {'report_key': 'wrong_answer', 'tx': 39, 'stub_tx': 55, 'answer_match': 0, 'wrong_match': 1},
    'restore': {'report_key': 'positive_restore', 'tx': 41, 'stub_tx': 57, 'answer_match': 1, 'wrong_match': 0},
}


def _dns_stage_metrics(stage, *, with_stub):
    prefix = b'dns_' + stage + b'_'
    client = tuple((prefix + b'client_' + metric, _DNS_METRIC) for metric in _DNS_CLIENT_METRIC_NAMES)
    if not with_stub:
        return client
    stub = tuple((prefix + b'stub_' + metric, _DNS_METRIC) for metric in _DNS_STUB_METRIC_NAMES)
    return client + stub


_DNS_CHECK = (
    *_BOOT, (b'experiment', b'tun_dns_check'),
    (b'baseline_routes', b'captured'),
    (b'baseline_dns', b'captured'),
    (b'baseline_fds', _DNS_FDS),
    (b'baseline_listeners', b'none'),
    (b'baseline_procs', b'clean'),
    (b'baseline_direct', b'unreachable'),
    (b'pid_start', None), (b'if_start', None), (b'controller_start', b'verified'), (b'auth', b'401'),
    (b'route_tun', b'1'), (b'no_direct_listener', b'1'),
    *_pair(b'dns_before_start'), *_pair(b'dns_before_end'),
    (b'dns_before_outcome', b'delivered'),
    *_dns_stage_metrics(b'before', with_stub=True),
    (b'if_after_before', None), (b'pid_after_before', None), (b'controller_before', b'verified'),
    *_pair(b'dns_down_start'), *_pair(b'dns_down_end'),
    (b'dns_down_outcome', b'failed_closed'),
    (b'dns_down_direct_blocked', b'1'),
    (b'dns_down_stub_listening', b'0'),
    *_dns_stage_metrics(b'down', with_stub=False),
    (b'if_after_down', None), (b'pid_after_down', None), (b'controller_down', b'verified'),
    *_pair(b'dns_wrong_start'), *_pair(b'dns_wrong_end'),
    (b'dns_wrong_outcome', b'wrong_answer'),
    (b'dns_wrong_direct_blocked', b'1'),
    *_dns_stage_metrics(b'wrong', with_stub=True),
    (b'if_after_wrong', None), (b'pid_after_wrong', None), (b'controller_wrong', b'verified'),
    *_pair(b'dns_restore_start'), *_pair(b'dns_restore_end'),
    (b'dns_restore_outcome', b'delivered'),
    *_dns_stage_metrics(b'restore', with_stub=True),
    (b'if_after_restore', None), (b'pid_after_restore', None), (b'controller_restore', b'verified'),
    (b'core_exit', b'clean'),
    (b'tun_removed', b'1'),
    (b'procs_after', b'clean'),
    (b'listeners_after', b'none'),
    (b'routes_restored', b'1'),
    (b'dns_restored', b'1'),
    (b'fds_after', _DNS_FDS),
    (b'direct_after', b'unreachable'),
    (b'cleanup', b'1'),
    (b'done', b'1'),
)
_DNS_NAMES = tuple(item[0] for item in _DNS_CHECK)
_DNS_PHASE_STARTS = (
    (_DNS_NAMES.index(b'arch'), 'setup'),
    (_DNS_NAMES.index(b'rx_dns_before_start'), 'positive_before'),
    (_DNS_NAMES.index(b'rx_dns_down_start'), 'source_unavailable'),
    (_DNS_NAMES.index(b'rx_dns_wrong_start'), 'wrong_answer'),
    (_DNS_NAMES.index(b'rx_dns_restore_start'), 'positive_restore'),
    (_DNS_NAMES.index(b'core_exit'), 'cleanup'),
)
_DNS_GUEST_REASONS = frozenset({
    'proc', 'sys', 'dev', 'not_isolated', 'loopback', 'drivers', 'modules', 'tun_driver', 'tun_dev',
    'dns_check_script', 'token', 'controller_pipe', 'install',
    'process', 'interface', 'tun_bytes', 'controller_changed',
    'auth', 'bad_token', 'good_token', 'version',
    'tx_before', 'tx_after', 'rx_before', 'rx_after',
    'exited', 'controller_owner', 'controller_port', 'shutdown', 'exit_code', 'cleanup',
    'baseline_procs', 'baseline_listeners', 'baseline_direct', 'baseline_dns', 'baseline_routes', 'baseline_fds',
    'dns_provider', 'dns_no_tun_route', 'dns_direct_target',
    *{
        f'dns_{stage}_{suffix}'
        for stage in ('before', 'wrong', 'restore')
        for suffix in (
            'no_tun_route', 'direct_target', 'stub_cmd', 'stub_listener', 'client_cmd',
            'client', 'stub', 'stub_leftover', 'no_tun', 'direct_leak',
            'client_meter', 'stub_meter',
        )
    },
    'dns_down_stub_leftover', 'dns_down_no_tun_route', 'dns_down_direct_target',
    'dns_down_client_cmd', 'dns_down_client', 'dns_down_no_tun', 'dns_down_direct_leak',
    'dns_down_client_meter',
    'process_leftover', 'tun_leftover', 'listener_leftover', 'route_drift', 'dns_drift', 'fd_leak', 'direct_after',
})


def _dns_handoff(verified):
    return {
        'report_kind': 'guest_tun_dns_evidence',
        'can_enable_tunnel': False,
        'protection_confirmed': False,
        'opens_system_install': False,
        'contains_executable_parameters': False,
        'contains_personal_data': False,
        'isolated_guest_without_nic': True,
        'host_state_changed': False,
        'dns_protection_measured_in_guest_only': True,
        'dns_check_verified': verified,
    }


def _dns_check_error(code, *, phase='capture', reason=None):
    return {
        'schema': 'proxy-workbench.vm-dns-report',
        'schema_version': 1,
        'code': code,
        'experiment_complete': False,
        'dns_check_verified': False,
        'scope': 'disposable_offline_guest_lab_not_host_vpn',
        'tun_continuous': None,
        'process_continuous': None,
        'failed_phase': phase,
        'failure_reason': code if reason is None else reason,
        'vpn_setup_handoff': _dns_handoff(False),
    }


def _dns_phase(index):
    if index >= len(_DNS_CHECK):
        return 'capture'
    current = 'setup'
    for start, phase in _DNS_PHASE_STARTS:
        if index >= start:
            current = phase
    return current


def _dns_guest_reason(value):
    try:
        text = value.decode('ascii')
    except UnicodeDecodeError:
        return 'unknown_guest_failure'
    if text in _DNS_GUEST_REASONS:
        return text
    return 'unknown_guest_failure'


def _valid_dns_metric(stage, side, metric, value):
    cfg = _DNS_STAGE_CONFIG.get(stage)
    if cfg is None:
        return False
    if side == 'stub':
        if stage == 'down':
            return False
        if metric == 'queries':
            return value == 1
        if metric == 'qname_match':
            return value == 1
        if metric == 'tx':
            return value == cfg['stub_tx']
        if metric == 'rx':
            return cfg['tx'] <= value <= 512
        return False
    if side != 'client':
        return False
    if metric == 'tx':
        return value == cfg['tx']
    if metric == 'answer_match':
        return value == cfg['answer_match']
    if metric == 'wrong_match':
        return value == cfg['wrong_match']
    if metric == 'ancount':
        return value == (0 if stage == 'down' else 1)
    if stage == 'down':
        if metric == 'rx':
            return value == 0 or (12 <= value <= 256)
        if metric in ('peer_match', 'txid_match', 'qname_match'):
            return value in (0, 1)
        if metric == 'rcode':
            return value in (2, 5, 255)
        return False
    if metric == 'rx':
        return 52 <= value <= 256
    if metric in ('peer_match', 'txid_match', 'qname_match'):
        return value == 1
    if metric == 'rcode':
        return value == 0
    return False


def _verify_dns_check(samples, counters, stage_bytes, dns_metrics, dns_fds):
    if dns_fds['fds_after'] != dns_fds['baseline_fds']:
        return _dns_check_error('fd_count_changed', phase='cleanup')

    down_client = dns_metrics['down']['client']
    if down_client['rx'] == 0:
        if (down_client['rcode'] != 255 or down_client['peer_match'] != 0
                or down_client['txid_match'] != 0 or down_client['qname_match'] != 0):
            return _dns_check_error('unexpected_dns_metric', phase='source_unavailable')
    else:
        if (down_client['rcode'] not in (2, 5) or down_client['peer_match'] != 1
                or down_client['txid_match'] != 1 or down_client['qname_match'] != 1):
            return _dns_check_error('unexpected_dns_metric', phase='source_unavailable')

    stages = {}
    stage_outcomes = (
        ('before', 'delivered'),
        ('down', 'failed_closed'),
        ('wrong', 'wrong_answer'),
        ('restore', 'delivered'),
    )
    for stage_key, outcome in stage_outcomes:
        cfg = _DNS_STAGE_CONFIG[stage_key]
        report_key = cfg['report_key']
        client = dns_metrics[stage_key]['client']
        s_b = stage_key.encode('ascii')
        tun_rx = stage_bytes[(b'rx', b'dns_' + s_b + b'_end')] - stage_bytes[(b'rx', b'dns_' + s_b + b'_start')]
        tun_tx = stage_bytes[(b'tx', b'dns_' + s_b + b'_end')] - stage_bytes[(b'tx', b'dns_' + s_b + b'_start')]
        if tun_tx < cfg['tx'] + 28 or (client['rx'] > 0 and tun_rx < client['rx'] + 28):
            return _dns_check_error('tun_below_dns_exchange', phase=report_key)

        entry = {
            'outcome': outcome,
            'controller_verified': True,
            'direct_delivery_blocked': True,
            'client_tx_bytes': client['tx'],
            'client_rx_bytes': client['rx'],
            'client_peer_match': bool(client['peer_match']),
            'client_txid_match': bool(client['txid_match']),
            'client_qname_match': bool(client['qname_match']),
            'client_rcode': client['rcode'],
            'client_ancount': client['ancount'],
            'client_answer_match': bool(client['answer_match']),
            'client_wrong_match': bool(client['wrong_match']),
            'tun_rx_bytes': tun_rx,
            'tun_tx_bytes': tun_tx,
        }
        if stage_key == 'down':
            entry['stub_listening'] = False
            entry['failure_mode'] = 'timeout' if client['rx'] == 0 else f"rcode_{client['rcode']}"
        else:
            stub = dns_metrics[stage_key]['stub']
            entry.update({
                'stub_queries': stub['queries'],
                'stub_rx_bytes': stub['rx'],
                'stub_tx_bytes': stub['tx'],
                'stub_qname_match': bool(stub['qname_match']),
                'tun_overhead_rx_bytes': tun_rx - client['rx'],
                'tun_overhead_tx_bytes': tun_tx - client['tx'],
            })
        stages[report_key] = entry

    tun = len({v for k, v in samples.items() if k.startswith(b'if_')}) == 1
    process = len({v for k, v in samples.items() if k.startswith(b'pid_')}) == 1
    if not (tun and process):
        return {
            'schema': 'proxy-workbench.vm-dns-report',
            'schema_version': 1,
            'code': 'changed',
            'experiment_complete': True,
            'dns_check_verified': False,
            'scope': 'disposable_offline_guest_lab_not_host_vpn',
            'tun_continuous': tun,
            'process_continuous': process,
            'vpn_setup_handoff': _dns_handoff(False),
        }

    total_rx = counters[b'rx'] - samples[b'rx_dns_before_start']
    total_tx = counters[b'tx'] - samples[b'tx_dns_before_start']
    return {
        'schema': 'proxy-workbench.vm-dns-report',
        'schema_version': 1,
        'code': 'dns_check_verified',
        'experiment_complete': True,
        'dns_check_verified': True,
        'scope': 'disposable_offline_guest_lab_not_host_vpn',
        'measurement_basis': 'synthetic_guest_dns_not_host_protection',
        'tun_continuous': True,
        'process_continuous': True,
        'guest_controller_verified': True,
        'tun_removed': True,
        'routes_restored': True,
        'dns_restored': True,
        'fd_count_stable': True,
        'no_leftover_processes': True,
        'no_leftover_listeners': True,
        'cleanup_confirmed': True,
        'guest_tun_rx_bytes': total_rx,
        'guest_tun_tx_bytes': total_tx,
        'direct_delivery_blocked': {
            'before_core': 'unreachable',
            'route_via_tun': True,
            'no_direct_listener': True,
            'during_source_unavailable': True,
            'during_wrong_answer': True,
            'after_cleanup': 'unreachable',
        },
        'stages': stages,
        'vpn_setup_handoff': _dns_handoff(True),
    }


def _transfer_check_error(code):
    return {
        'code': code,
        'experiment_complete': False,
        'transfer_check_verified': False,
        'tun_continuous': None,
        'process_continuous': None,
    }


def _verify_transfer_check(samples, counters, stage_bytes, transfer_metrics, transfer_digests):
    windows = {}
    for stage, (_, outcome_str, exp_req, exp_body, exp_match, exp_trunc, exp_sha) in _TRANSFER_STAGES:
        p = f'transfer_{stage}_'
        elapsed_ms = transfer_metrics[p + 'client_elapsed_ms']
        if elapsed_ms > _TRANSFER_DEADLINE_MS:
            return _transfer_check_error('transfer_deadline_exceeded')
        conns = transfer_metrics[p + 'responder_conns']
        proxy_rx = transfer_metrics[p + 'responder_proxy_rx']
        proxy_tx = transfer_metrics[p + 'responder_proxy_tx']
        client_hdr_rx = transfer_metrics[p + 'client_header_rx']
        client_declared = transfer_metrics[p + 'client_declared_bytes']
        resp_declared = transfer_metrics[p + 'responder_declared_bytes']
        sha_match = transfer_metrics[p + 'client_sha256_match']
        resp_trunc = transfer_metrics[p + 'responder_truncated']
        if (conns != 1 or not (118 <= proxy_rx <= 4096) or proxy_tx != _TRANSFER_PROXY_TX_BYTES
                or client_hdr_rx != _TRANSFER_HEADER_BYTES
                or client_declared != _TRANSFER_BODY_BYTES or resp_declared != _TRANSFER_BODY_BYTES
                or sha_match != exp_match or resp_trunc != exp_trunc):
            return _transfer_check_error('unexpected_transfer_metric')
        c_http_tx = transfer_metrics[p + 'client_http_tx']
        c_http_rx = transfer_metrics[p + 'client_http_rx']
        c_body_rx = transfer_metrics[p + 'client_body_rx']
        r_http_rx = transfer_metrics[p + 'responder_http_rx']
        r_http_tx = transfer_metrics[p + 'responder_http_tx']
        r_body_tx = transfer_metrics[p + 'responder_body_tx']
        c_sha = transfer_digests[p + 'client_sha256']
        r_sha = transfer_digests[p + 'responder_sha256']
        if (c_http_tx != r_http_rx or c_http_rx != r_http_tx or c_body_rx != r_body_tx
                or c_sha != r_sha):
            return _transfer_check_error('transfer_side_mismatch')
        if c_http_tx != exp_req or c_body_rx != exp_body or c_http_rx != _TRANSFER_HEADER_BYTES + exp_body:
            return _transfer_check_error('unexpected_transfer_metric')
        if c_sha != exp_sha:
            return _transfer_check_error('transfer_sha256_mismatch')
        stage_b = stage.encode('ascii')
        tun_rx = stage_bytes[(b'rx', b'transfer_' + stage_b + b'_end')] - stage_bytes[(b'rx', b'transfer_' + stage_b + b'_start')]
        tun_tx = stage_bytes[(b'tx', b'transfer_' + stage_b + b'_end')] - stage_bytes[(b'tx', b'transfer_' + stage_b + b'_start')]
        if tun_rx < c_http_rx + 40 or tun_tx < c_http_tx + 40:
            return _transfer_check_error('tun_below_http_exchange')
        windows[stage] = {
            'outcome': outcome_str,
            'elapsed_ms': elapsed_ms,
            'declared_bytes': _TRANSFER_BODY_BYTES,
            'payload_rx_bytes': exp_body,
            'payload_tx_bytes': exp_body,
            'http_header_rx_bytes': _TRANSFER_HEADER_BYTES,
            'http_header_tx_bytes': exp_req,
            'http_rx_bytes': c_http_rx,
            'http_tx_bytes': c_http_tx,
            'proxy_overhead_rx_bytes': proxy_rx,
            'proxy_overhead_tx_bytes': proxy_tx,
            'responder_conns': 1,
            'responder_rx_bytes': proxy_rx + c_http_tx,
            'responder_tx_bytes': proxy_tx + c_http_rx,
            'sha256': c_sha,
            'sha256_match': bool(exp_match),
            'truncated': bool(exp_trunc),
            'tun_rx_bytes': tun_rx,
            'tun_tx_bytes': tun_tx,
            'tun_overhead_rx_bytes': tun_rx - c_http_rx,
            'tun_overhead_tx_bytes': tun_tx - c_http_tx,
        }
    tun = len({v for k, v in samples.items() if k.startswith(b'if_')}) == 1
    process = len({v for k, v in samples.items() if k.startswith(b'pid_')}) == 1
    if not (tun and process):
        return {
            'code': 'changed',
            'experiment_complete': True,
            'transfer_check_verified': False,
            'tun_continuous': tun,
            'process_continuous': process,
        }
    total_rx = counters[b'rx'] - samples[b'rx_transfer_full_start']
    total_tx = counters[b'tx'] - samples[b'tx_transfer_full_start']
    win_rx = sum(w['tun_rx_bytes'] for w in windows.values())
    win_tx = sum(w['tun_tx_bytes'] for w in windows.values())
    return {
        'code': 'transfer_check_verified',
        'experiment_complete': True,
        'transfer_check_verified': True,
        'scope': 'disposable_offline_guest_lab_not_host_vpn',
        'measurement_basis': 'synthetic_guest_transfer_not_vpn_billing',
        'tun_continuous': True,
        'process_continuous': True,
        'guest_controller_verified': True,
        'cleanup_confirmed': True,
        'guest_tun_rx_bytes': total_rx,
        'guest_tun_tx_bytes': total_tx,
        'non_window_tun_rx_bytes': total_rx - win_rx,
        'non_window_tun_tx_bytes': total_tx - win_tx,
        'payload_spec': {
            'target_bytes': _TRANSFER_BODY_BYTES,
            'cutoff_bytes': _TRANSFER_CUTOFF_BYTES,
            'deadline_ms': _TRANSFER_DEADLINE_MS,
            'expected_sha256': _TRANSFER_FULL_SHA256,
            'cutoff_sha256': _TRANSFER_CUTOFF_SHA256,
            'corrupt_sha256': _TRANSFER_CORRUPT_SHA256,
        },
        'direct_delivery_blocked': {
            'before_core': 'unreachable',
            'route_via_tun': True,
            'no_direct_listener': True,
            'after_cleanup': 'unreachable',
        },
        'windows': windows,
        'totals': {
            'payload_rx_bytes': sum(w['payload_rx_bytes'] for w in windows.values()),
            'verified_payload_rx_bytes': sum(w['payload_rx_bytes'] for w in windows.values() if w['sha256_match']),
            'http_rx_bytes': sum(w['http_rx_bytes'] for w in windows.values()),
            'http_tx_bytes': sum(w['http_tx_bytes'] for w in windows.values()),
            'proxy_overhead_rx_bytes': sum(w['proxy_overhead_rx_bytes'] for w in windows.values()),
            'proxy_overhead_tx_bytes': sum(w['proxy_overhead_tx_bytes'] for w in windows.values()),
            'window_tun_rx_bytes': win_rx,
            'window_tun_tx_bytes': win_tx,
        },
    }


def _error(code):
    return dict(code=code, experiment_complete=False, tun_continuous=None, process_continuous=None)


def _recovery_error(code, *, phase='capture', reason=None):
    return {
        'code': code,
        'experiment_complete': False,
        'recovery_verified': False,
        'tun_continuous': None,
        'process_continuous': None,
        'failed_phase': phase,
        'failure_reason': code if reason is None else reason,
    }


def _recovery_phase(index):
    if index >= len(_RECOVERY):
        return 'capture'
    current = 'setup'
    for start, phase in _RECOVERY_PHASE_STARTS:
        if index >= start:
            current = phase
    return current


def _recovery_guest_reason(value):
    try:
        text = value.decode('ascii')
    except UnicodeDecodeError:
        return 'unknown_guest_failure'
    if text in _RECOVERY_GUEST_REASONS or _UDP_SEND_REASON.fullmatch(text):
        return text
    return 'unknown_guest_failure'


def _link_error(code):
    return dict(_error(code), link_check_verified=False)


def _supervisor_error(code):
    return dict(_error(code), link_supervisor_verified=False)


def _verify_link_check(samples, stage_bytes, exits, drops, *, supervised=False):
    error = _supervisor_error if supervised else _link_error
    for prefix in (b'pid_', b'if_'):
        original = samples[prefix + b'start']
        replacement = samples[prefix + b'after_recovery']
        if (samples[prefix + b'after_down'] != original or samples[prefix + b'after_final'] != replacement
                or (original != replacement) != supervised):
            return error('identity_changed')
    if supervised and samples[b'supervisor_pid'] != samples[b'pid_after_recovery']:
        return error('unexpected_restart_owner')
    for direction in (b'rx', b'tx'):
        end = stage_bytes[direction, b'outage_end']
        if end != stage_bytes[direction, b'outage_start']:
            return error('outage_traffic')
        if not supervised and stage_bytes[direction, b'recovery_start'] < end:
            return error('counter_decreased')
    deliveries = {}
    for phase, label, start, end in (('before', 'a', b'start', b'a'),
                                     ('after', 'r', b'recovery_start', b'recovery_after')):
        rx = stage_bytes[b'rx', end] - stage_bytes[b'rx', start]
        tx = stage_bytes[b'tx', end] - stage_bytes[b'tx', start]
        if rx < exits[label]['http_tx'] + 40 or tx < exits[label]['http_rx'] + 40:
            return error('tun_below_http_exchange')
        deliveries[phase] = dict(tun_rx_bytes=rx, tun_tx_bytes=tx, marker_delivered=True)
    result = dict(
        experiment_complete=True,
        scope='disposable_offline_guest_lab_not_host_vpn',
        process_continuous=not supervised, same_interface_index=not supervised, guest_controller_verified=True,
        link_down_during_probes=True, link_restored_by_fixture=True,
        route_recovery=samples[b'route_recovery'].decode('ascii'),
        guard_preserved_through_recovery=True, blocked_probes=8, outage_direct_deliveries=0,
        outage_tun_bytes=0, drop_packets={k.decode('ascii'): v for k, v in drops.items()},
        deliveries=deliveries, local_control_deliveries=8, cleanup_confirmed=True,
    )
    if supervised:
        result.update(code='link_supervisor_verified', link_supervisor_verified=True,
                      event_source='rtnetlink', restart_by_guest_supervisor=True,
                      restart_inputs_verified=True, route_written_by_fixture=False)
    else:
        result.update(code='link_check_verified', link_check_verified=True)
    return result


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
            return _recovery_error(code, phase=phase or _recovery_phase(index), reason=reason)
        if udp_check:
            return _udp_check_error(code)
        if transfer_check:
            return _transfer_check_error(code)
        if lifecycle_check:
            return _lifecycle_check_error(code, phase=phase or _lifecycle_phase(index), reason=reason)
        if auth_check:
            return _auth_check_error(code, phase=phase or _auth_phase(index), reason=reason)
        if dns_check:
            return _dns_check_error(code, phase=phase or _dns_phase(index), reason=reason)
        if link_supervisor:
            return _supervisor_error(code)
        if link_check:
            return _link_error(code)
        if home_check:
            return _home_error(code)
        if service_interactive:
            return _interactive_error(code)
        if service_apply:
            return _apply_error(code)
        if service_disconnect:
            return _disconnect_error(code)
        if service_check:
            return _service_error(code)
        if process_check:
            return _process_error(code)
        if pool_loss:
            return _pool_loss_error(code)
        if country_check:
            return _country_error(code)
        if policy_reload:
            return _policy_reload_error(code)
        if policy_check:
            return _policy_check_error(code)
        if socks_check:
            return _socks_check_error(code)
        if dot_check or dot6_check:
            return _dot_error(code)
        if https_check:
            return _https_check_error(code)
        if pool_check:
            return _pool_check_error(code)
        return _error(code)

    if type(nonce) is not str or not _NONCE.fullmatch(nonce):
        if recovery is True:
            return _recovery_error('invalid_nonce', phase='capture')
        if udp_check is True:
            return _udp_check_error('invalid_nonce')
        if transfer_check is True:
            return _transfer_check_error('invalid_nonce')
        if lifecycle_check is True:
            return _lifecycle_check_error('invalid_nonce', phase='capture')
        if auth_check is True:
            return _auth_check_error('invalid_nonce', phase='capture')
        if dns_check is True:
            return _dns_check_error('invalid_nonce', phase='capture')
        if pool_check is True:
            return _pool_check_error('invalid_nonce')
        if dot_check is True or dot6_check is True:
            return _dot_error('invalid_nonce')
        if https_check is True:
            return _https_check_error('invalid_nonce')
        if socks_check is True:
            return _socks_check_error('invalid_nonce')
        if link_check is True:
            return _link_error('invalid_nonce')
        if link_supervisor is True:
            return _supervisor_error('invalid_nonce')
        if policy_check is True:
            return _policy_check_error('invalid_nonce')
        if policy_reload is True:
            return _policy_reload_error('invalid_nonce')
        if country_check is True:
            return _country_error('invalid_nonce')
        if pool_loss is True:
            return _pool_loss_error('invalid_nonce')
        if process_check is True:
            return _process_error('invalid_nonce')
        if service_check is True:
            return _service_error('invalid_nonce')
        if service_disconnect is True:
            return _disconnect_error('invalid_nonce')
        if service_apply is True:
            return _apply_error('invalid_nonce')
        if service_interactive is True:
            return _interactive_error('invalid_nonce')
        if home_check is True:
            return _home_error('invalid_nonce')
        return _error('invalid_nonce')
    modes = (
        firewall, firewall_ipv4_legacy, firewall_tcp_legacy, tun_legacy, link_check, link_supervisor, policy_check, policy_reload,
        country_check, pool_loss, process_check, service_check, service_disconnect, service_apply, service_interactive, home_check,
        recovery, udp_check, transfer_check, lifecycle_check, auth_check, dns_check, dot_check, dot6_check, pool_check, https_check, socks_check,
    )
    if (any(type(value) is not bool for value in modes) or sum(modes) > 1
            or type(raw) is not bytes or len(raw) > MAX_BYTES):
        if recovery is True:
            return _recovery_error('invalid_capture', phase='capture')
        if udp_check is True:
            return _udp_check_error('invalid_capture')
        if transfer_check is True:
            return _transfer_check_error('invalid_capture')
        if lifecycle_check is True:
            return _lifecycle_check_error('invalid_capture', phase='capture')
        if auth_check is True:
            return _auth_check_error('invalid_capture', phase='capture')
        if dns_check is True:
            return _dns_check_error('invalid_capture', phase='capture')
        if pool_check is True:
            return _pool_check_error('invalid_capture')
        if dot_check is True or dot6_check is True:
            return _dot_error('invalid_capture')
        if https_check is True:
            return _https_check_error('invalid_capture')
        if socks_check is True:
            return _socks_check_error('invalid_capture')
        if link_check is True:
            return _link_error('invalid_capture')
        if link_supervisor is True:
            return _supervisor_error('invalid_capture')
        if policy_check is True:
            return _policy_check_error('invalid_capture')
        if policy_reload is True:
            return _policy_reload_error('invalid_capture')
        if country_check is True:
            return _country_error('invalid_capture')
        if pool_loss is True:
            return _pool_loss_error('invalid_capture')
        if process_check is True:
            return _process_error('invalid_capture')
        if service_check is True:
            return _service_error('invalid_capture')
        if service_disconnect is True:
            return _disconnect_error('invalid_capture')
        if service_apply is True:
            return _apply_error('invalid_capture')
        if service_interactive is True:
            return _interactive_error('invalid_capture')
        if home_check is True:
            return _home_error('invalid_capture')
        return _error('invalid_capture')
    expected_nonce = nonce.encode('ascii')
    fields = _FIELDS
    if firewall:
        fields = _FIREWALL
    elif firewall_ipv4_legacy:
        fields = _FIREWALL_IPV4_LEGACY
    elif firewall_tcp_legacy:
        fields = _FIREWALL_TCP_LEGACY
    elif tun_legacy:
        fields = _TUN_LEGACY
    elif recovery:
        fields = _RECOVERY
    elif link_check:
        fields = _LINK_CHECK
    elif link_supervisor:
        fields = _LINK_SUPERVISOR
    elif udp_check:
        fields = _UDP_CHECK
    elif transfer_check:
        fields = _TRANSFER_CHECK
    elif lifecycle_check:
        fields = _LIFECYCLE_CHECK
    elif auth_check:
        fields = _AUTH_CHECK
    elif dns_check:
        fields = _DNS_CHECK
    elif pool_check:
        fields = _POOL_CHECK
    elif pool_loss:
        fields = _POOL_LOSS
    elif process_check:
        fields = _PROCESS_CHECK
    elif service_check:
        fields = _SERVICE_CHECK
    elif service_disconnect:
        fields = _SERVICE_DISCONNECT
    elif service_apply:
        fields = _SERVICE_APPLY
    elif home_check:
        fields = _HOME_CHECK
    elif service_interactive:
        trace = _interactive_trace(raw, expected_nonce)
        if trace is None:
            return _interactive_error('invalid_control_trace')
        fields, commands = trace
    elif dot_check or dot6_check:
        fields = _dot_fields(dot6_check)
    elif https_check:
        fields = _HTTPS_CHECK
    elif socks_check:
        fields = _SOCKS_CHECK
    elif policy_check:
        fields = _POLICY_CHECK
    elif policy_reload:
        fields = _POLICY_RELOAD
    elif country_check:
        fields = _COUNTRY_CHECK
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
                return fail('guest_failure', phase=_recovery_phase(min(index, len(_RECOVERY) - 1)),
                            reason=_recovery_guest_reason(value))
            if lifecycle_check:
                return fail('guest_failure', phase=_lifecycle_phase(min(index, len(_LIFECYCLE_CHECK) - 1)),
                            reason=_lifecycle_guest_reason(value))
            if auth_check:
                return fail('guest_failure', phase=_auth_phase(min(index, len(_AUTH_CHECK) - 1)),
                            reason=_auth_guest_reason(value))
            if dns_check:
                return fail('guest_failure', phase=_dns_phase(min(index, len(_DNS_CHECK) - 1)),
                            reason=_dns_guest_reason(value))
            return fail('guest_failure')
        if index >= len(fields) or name != fields[index][0]:
            return fail('unexpected_metric')
        _, expected = fields[index]
        if expected is None:
            if not _NUMBER.fullmatch(value) or int(value) > 2**31 - 1:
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
        elif expected is _DROPS:
            channel, stage = name.rsplit(b'_', 1)
            previous = drops.get(channel, -1)
            if (not _DROPS.fullmatch(value) or (stage == b'start' and value != b'0')
                    or int(value) <= previous
                    or (channel.startswith(b'drops_udp_') and int(value) != previous + 1)):
                return fail('invalid_drop_count')
            drops[channel] = int(value)
        elif expected is _BYTES:
            if not _BYTES.fullmatch(value) or int(value) >= 1 << 64:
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
        elif expected is _UDP_METRIC:
            if not _BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_udp_metric')
            current = int(value)
            metric_name = name.decode('ascii')
            if not _valid_udp_metric(metric_name, current):
                return fail('unexpected_udp_metric')
            udp_metrics[metric_name] = current
        elif expected is _TRANSFER_METRIC:
            if not _BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_transfer_metric')
            transfer_metrics[name.decode('ascii')] = int(value)
        elif expected is _TRANSFER_SHA256:
            if not _SHA256.fullmatch(value):
                return fail('invalid_transfer_sha256')
            transfer_digests[name.decode('ascii')] = value.decode('ascii')
        elif expected is _LIFECYCLE_FDS:
            if not _NUMBER.fullmatch(value) or int(value) > _LIFECYCLE_MAX_FDS:
                return fail('invalid_fd_count')
            lifecycle_fds[name.decode('ascii')] = int(value)
        elif expected is _LIFECYCLE_METRIC:
            if not _BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_lifecycle_metric')
            current = int(value)
            _, cycle_num, metric_name = name.decode('ascii').split('_', 2)
            if not _valid_lifecycle_metric(metric_name, current):
                return fail('unexpected_lifecycle_metric')
            lifecycle_metrics.setdefault(int(cycle_num), {})[metric_name] = current
        elif expected is _AUTH_FDS:
            if not _NUMBER.fullmatch(value) or int(value) > _AUTH_MAX_FDS:
                return fail('invalid_fd_count')
            auth_fds[name.decode('ascii')] = int(value)
        elif expected is _AUTH_METRIC:
            if not _BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_auth_metric')
            current = int(value)
            _, stage_name, metric_name = name.decode('ascii').split('_', 2)
            if not _valid_auth_metric(stage_name, metric_name, current):
                return fail('unexpected_auth_metric')
            auth_metrics.setdefault(stage_name, {})[metric_name] = current
        elif expected is _DNS_FDS:
            if not _NUMBER.fullmatch(value) or int(value) > _DNS_MAX_FDS:
                return fail('invalid_fd_count')
            dns_fds[name.decode('ascii')] = int(value)
        elif expected is _DNS_METRIC:
            if not _BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_dns_metric')
            current = int(value)
            _, stage_name, side, metric_name = name.decode('ascii').split('_', 3)
            if not _valid_dns_metric(stage_name, side, metric_name, current):
                return fail('unexpected_dns_metric')
            dns_metrics.setdefault(stage_name, {}).setdefault(side, {})[metric_name] = current
        elif expected is _EXIT_METRIC:
            if not _BYTES.fullmatch(value) or int(value) >= 1 << 64:
                return fail('invalid_exit_bytes')
            current = int(value)
            body = name.removeprefix(b'exit_')
            for suffix in _EXIT_METRICS:
                token = b'_' + suffix
                if body.endswith(token):
                    exit_id = body[:-len(token)].decode('ascii')
                    metric = suffix.decode('ascii')
                    break
            else:
                return fail('unexpected_metric')
            if not _valid_exit_metric(exit_id, metric, current):
                return fail('unexpected_exit_bytes')
            exit_metrics.setdefault(exit_id, {})[metric] = current
        elif expected is _KERNEL:
            if len(value) > 64 or not expected.fullmatch(value):
                return fail('invalid_release')
        elif value != expected:
            return fail('unexpected_value')
        index += 1
    if index != len(fields):
        return fail('incomplete')
    if link_check or link_supervisor:
        return _verify_link_check(samples, stage_bytes, exit_metrics, drops, supervised=link_supervisor)
    if country_check:
        return _verify_country(samples, stage_bytes, auth_fds)
    if socks_check or policy_check or policy_reload:
        return _verify_socks_check(samples, stage_bytes, auth_fds, policy=policy_check or policy_reload,
                                   reload=policy_reload)
    if dot_check or dot6_check:
        return _verify_dot(samples, stage_bytes, auth_fds, dot6_check)
    if https_check:
        return _verify_https_check(samples, stage_bytes, auth_fds)
    if home_check:
        return _verify_home(samples, stage_bytes, auth_fds, drops)
    if service_interactive:
        return _verify_interactive(commands, samples, stage_bytes, auth_fds)
    if service_apply:
        return _verify_apply_faults(samples, stage_bytes, auth_fds)
    if service_disconnect:
        return _verify_disconnect(samples, stage_bytes, auth_fds)
    if service_check:
        return _verify_service(samples, stage_bytes, auth_fds)
    if process_check:
        return _verify_process(samples, stage_bytes, auth_fds)
    if pool_loss:
        return _verify_pool_loss(samples, stage_bytes, auth_fds)
    if pool_check:
        return _verify_pool_check(samples, stage_bytes, auth_fds)
    if lifecycle_check:
        return _verify_lifecycle_check(samples, stage_bytes, lifecycle_metrics, lifecycle_fds)
    if auth_check:
        return _verify_auth_check(samples, counters, stage_bytes, auth_metrics, auth_fds)
    if dns_check:
        return _verify_dns_check(samples, counters, stage_bytes, dns_metrics, dns_fds)
    if transfer_check:
        return _verify_transfer_check(samples, counters, stage_bytes, transfer_metrics, transfer_digests)
    if udp_check:
        disabled_rx = stage_bytes[(b'rx', b'udp_disabled_end')] - stage_bytes[(b'rx', b'udp_disabled_start')]
        disabled_tx = stage_bytes[(b'tx', b'udp_disabled_end')] - stage_bytes[(b'tx', b'udp_disabled_start')]
        refuse_rx = stage_bytes[(b'rx', b'udp_refuse_end')] - stage_bytes[(b'rx', b'udp_refuse_start')]
        refuse_tx = stage_bytes[(b'tx', b'udp_refuse_end')] - stage_bytes[(b'tx', b'udp_refuse_start')]
        ok_rx = stage_bytes[(b'rx', b'udp_ok_end')] - stage_bytes[(b'rx', b'udp_ok_start')]
        ok_tx = stage_bytes[(b'tx', b'udp_ok_end')] - stage_bytes[(b'tx', b'udp_ok_start')]
        if (disabled_tx < udp_metrics['udp_disabled_client_tx'] + 28
                or refuse_tx < udp_metrics['udp_refuse_client_tx'] + 28
                or ok_tx < udp_metrics['udp_ok_client_tx'] + 28
                or ok_rx < udp_metrics['udp_ok_client_rx'] + 28):
            return _udp_check_error('tun_below_udp_exchange')
        if (udp_metrics['udp_ok_client_tx'] != udp_metrics['udp_ok_stub_udp_rx']
                or udp_metrics['udp_ok_client_rx'] != udp_metrics['udp_ok_stub_udp_tx']
                or udp_metrics['udp_ok_stub_wire_rx'] != udp_metrics['udp_ok_stub_udp_rx'] + 10
                or udp_metrics['udp_ok_stub_wire_tx'] != udp_metrics['udp_ok_stub_udp_tx'] + 10):
            return _udp_check_error('udp_side_mismatch')
        tun = len({v for k, v in samples.items() if k.startswith(b'if_')}) == 1
        process = len({v for k, v in samples.items() if k.startswith(b'pid_')}) == 1
        if not (tun and process):
            return {
                'code': 'changed',
                'experiment_complete': True,
                'udp_check_verified': False,
                'tun_continuous': tun,
                'process_continuous': process,
            }
        total_rx = counters[b'rx'] - samples[b'rx_udp_disabled_start']
        total_tx = counters[b'tx'] - samples[b'tx_udp_disabled_start']
        return {
            'code': 'udp_check_verified',
            'experiment_complete': True,
            'udp_check_verified': True,
            'scope': 'disposable_offline_guest_lab_not_host_vpn',
            'tun_continuous': True,
            'process_continuous': True,
            'guest_controller_verified': True,
            'cleanup_confirmed': True,
            'guest_tun_rx_bytes': total_rx,
            'guest_tun_tx_bytes': total_tx,
            'direct_delivery_blocked': {
                'before_core': 'unreachable',
                'route_via_tun': True,
                'no_direct_listener': True,
                'after_cleanup': 'unreachable',
            },
            'controls': {
                'provider_udp_disabled': {
                    'outcome': 'blocked',
                    'client_tx_bytes': udp_metrics['udp_disabled_client_tx'],
                    'client_rx_bytes': udp_metrics['udp_disabled_client_rx'],
                    'client_peer_match': bool(udp_metrics['udp_disabled_client_peer_match']),
                    'client_tag_match': bool(udp_metrics['udp_disabled_client_tag_match']),
                    'stub_tcp_conns': udp_metrics['udp_disabled_stub_tcp_conns'],
                    'stub_udp_rx_bytes': udp_metrics['udp_disabled_stub_udp_rx'],
                    'stub_udp_tx_bytes': udp_metrics['udp_disabled_stub_udp_tx'],
                    'tun_rx_bytes': disabled_rx,
                    'tun_tx_bytes': disabled_tx,
                },
                'socks_udp_refused': {
                    'outcome': 'refused',
                    'client_tx_bytes': udp_metrics['udp_refuse_client_tx'],
                    'client_rx_bytes': udp_metrics['udp_refuse_client_rx'],
                    'client_peer_match': bool(udp_metrics['udp_refuse_client_peer_match']),
                    'client_tag_match': bool(udp_metrics['udp_refuse_client_tag_match']),
                    'stub_tcp_conns': udp_metrics['udp_refuse_stub_tcp_conns'],
                    'stub_tcp_rx_bytes': udp_metrics['udp_refuse_stub_tcp_rx'],
                    'stub_tcp_tx_bytes': udp_metrics['udp_refuse_stub_tcp_tx'],
                    'stub_rep': udp_metrics['udp_refuse_stub_rep'],
                    'stub_udp_rx_bytes': udp_metrics['udp_refuse_stub_udp_rx'],
                    'stub_udp_tx_bytes': udp_metrics['udp_refuse_stub_udp_tx'],
                    'tun_rx_bytes': refuse_rx,
                    'tun_tx_bytes': refuse_tx,
                },
                'delivered': {
                    'outcome': 'delivered',
                    'client_tx_bytes': udp_metrics['udp_ok_client_tx'],
                    'client_rx_bytes': udp_metrics['udp_ok_client_rx'],
                    'client_peer_match': bool(udp_metrics['udp_ok_client_peer_match']),
                    'client_tag_match': bool(udp_metrics['udp_ok_client_tag_match']),
                    'stub_tcp_conns': udp_metrics['udp_ok_stub_tcp_conns'],
                    'stub_tcp_rx_bytes': udp_metrics['udp_ok_stub_tcp_rx'],
                    'stub_tcp_tx_bytes': udp_metrics['udp_ok_stub_tcp_tx'],
                    'stub_rep': udp_metrics['udp_ok_stub_rep'],
                    'stub_udp_rx_bytes': udp_metrics['udp_ok_stub_udp_rx'],
                    'stub_udp_tx_bytes': udp_metrics['udp_ok_stub_udp_tx'],
                    'stub_wire_rx_bytes': udp_metrics['udp_ok_stub_wire_rx'],
                    'stub_wire_tx_bytes': udp_metrics['udp_ok_stub_wire_tx'],
                    'stub_target_match': bool(udp_metrics['udp_ok_stub_target_match']),
                    'stub_tag_match': bool(udp_metrics['udp_ok_stub_tag_match']),
                    'tun_rx_bytes': ok_rx,
                    'tun_tx_bytes': ok_tx,
                },
            },
        }
    if recovery:
        if samples[b'pid_after_recovery'] == samples[b'pid_start']:
            return _recovery_error('process_not_recreated', phase='after')
        if samples[b'if_after_recovery'] == samples[b'if_start']:
            return _recovery_error('tun_not_recreated', phase='after')
        if samples[b'pid_after_final'] != samples[b'pid_after_recovery']:
            return _recovery_error('recovered_process_unstable', phase='after')
        if samples[b'if_after_final'] != samples[b'if_after_recovery']:
            return _recovery_error('recovered_tun_unstable', phase='after')
        before_rx = stage_bytes[(b'rx', b'a')] - stage_bytes[(b'rx', b'start')]
        before_tx = stage_bytes[(b'tx', b'a')] - stage_bytes[(b'tx', b'start')]
        if before_tx <= exit_metrics['a']['http_rx'] or before_rx <= exit_metrics['a']['http_tx']:
            return _recovery_error('tun_below_http_exchange', phase='before')
        after_rx = stage_bytes[(b'rx', b'recovery_after')] - stage_bytes[(b'rx', b'recovery_start')]
        after_tx = stage_bytes[(b'tx', b'recovery_after')] - stage_bytes[(b'tx', b'recovery_start')]
        if after_tx <= exit_metrics['r']['http_rx'] or after_rx <= exit_metrics['r']['http_tx']:
            return _recovery_error('tun_below_http_exchange', phase='after')
        return {
            'code': 'recovery_verified',
            'experiment_complete': True,
            'recovery_verified': True,
            'scope': 'disposable_offline_guest_lab_not_host_vpn',
            'tun_continuous': False,
            'process_continuous': False,
            'process_recreated': True,
            'tun_recreated': True,
            'recovered_process_stable': True,
            'recovered_tun_stable': True,
            'guest_controller_verified': True,
            'guard_preserved_during_crash': True,
            'guard_preserved_through_recovery': True,
            'outage_direct_deliveries': 0,
            'cleanup_confirmed': True,
            'phases': {
                'before': {
                    'guard_armed': True,
                    'guard_intact_before_crash': True,
                    'controller_verified': True,
                    'guest_tun_rx_bytes': before_rx,
                    'guest_tun_tx_bytes': before_tx,
                    'exit': _exit_summary('http', 1, ((exit_metrics['a'], before_rx, before_tx),)),
                },
                'during': {
                    'core_exit': 'killed',
                    'tun_lost': True,
                    'controller_lost': True,
                    'families': ['ipv4', 'ipv6'],
                    'transports': ['tcp', 'udp'],
                    'blocked_probes': 8,
                    'outage_direct_deliveries': 0,
                },
                'after': {
                    'process_recreated': True,
                    'tun_recreated': True,
                    'recovered_process_stable': True,
                    'recovered_tun_stable': True,
                    'controller_verified': True,
                    'guard_armed_at_recovery': True,
                    'guard_intact_during_delivery': True,
                    'guest_tun_rx_bytes': after_rx,
                    'guest_tun_tx_bytes': after_tx,
                    'exit': _exit_summary('http', 1, ((exit_metrics['r'], after_rx, after_tx),)),
                },
                'cleanup': {
                    'guard_removed': True,
                    'recovered_core_exit': 'clean',
                    'local_deliveries_before': 4,
                    'local_deliveries_after': 4,
                    'cleanup_confirmed': True,
                },
            },
        }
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
    window_parts = {}
    if not tun_legacy:
        for exit_id, start_stage, end_stage in _EXIT_WINDOWS:
            tun_rx = stage_bytes[(b'rx', end_stage)] - stage_bytes[(b'rx', start_stage)]
            tun_tx = stage_bytes[(b'tx', end_stage)] - stage_bytes[(b'tx', start_stage)]
            metrics = exit_metrics[exit_id]
            if exit_id != 'socks_bad' and (tun_tx <= metrics['http_rx'] or tun_rx <= metrics['http_tx']):
                return _error('tun_below_http_exchange')
            window_parts[exit_id] = (metrics, tun_rx, tun_tx)
    tun = len({v for k, v in samples.items() if k.startswith(b'if_')}) == 1
    process = len({v for k, v in samples.items() if k.startswith(b'pid_')}) == 1
    result = dict(code='stable' if tun and process else 'changed', experiment_complete=True,
                  tun_continuous=tun, process_continuous=process)
    if tun and process:
        total_rx = counters[b'rx'] - samples[b'rx_start']
        total_tx = counters[b'tx'] - samples[b'tx_start']
        result.update(guest_controller_verified=True,
                      guest_tun_rx_bytes=total_rx,
                      guest_tun_tx_bytes=total_tx)
        if not tun_legacy:
            exits = {
                'a': _exit_summary('http', 1, (window_parts['a'],)),
                'b': _exit_summary('http', 2, (window_parts['b1'], window_parts['b2'])),
                'socks_bad': _exit_summary('socks5', 0, (window_parts['socks_bad'],)),
                'socks_good': _exit_summary('socks5', 1, (window_parts['socks_good'],)),
            }
            result['guest_exit_traffic'] = {
                'measurement_basis': 'synthetic_guest_exits_not_vpn_billing',
                'exits': exits,
                'non_exit_tun_rx_bytes': total_rx - sum(item['tun_rx_bytes'] for item in exits.values()),
                'non_exit_tun_tx_bytes': total_tx - sum(item['tun_tx_bytes'] for item in exits.values()),
            }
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
    err = ((lambda code: _recovery_error(code, phase='capture')) if recovery
           else _udp_check_error if udp_check
           else _transfer_check_error if transfer_check
           else (lambda code: _lifecycle_check_error(code, phase='capture')) if lifecycle_check
           else (lambda code: _auth_check_error(code, phase='capture')) if auth_check
           else (lambda code: _dns_check_error(code, phase='capture')) if dns_check
           else _pool_check_error if pool_check
           else _dot_error if dot_check or dot6_check
           else _https_check_error if https_check
           else _socks_check_error if socks_check
           else _link_error if link_check
           else _supervisor_error if link_supervisor
           else _policy_check_error if policy_check
           else _policy_reload_error if policy_reload
           else _country_error if country_check
           else _pool_loss_error if pool_loss
           else _process_error if process_check
           else _service_error if service_check
           else _disconnect_error if service_disconnect
           else _apply_error if service_apply
           else _interactive_error if service_interactive
           else _home_error if home_check
           else _error)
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
