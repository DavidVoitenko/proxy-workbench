"""Ordered PWBTEST/1 fields, metric constraints and guest failure phases."""
import io
import re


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


_AUTH_BEFORE_HTTP_RX = 65
_AUTH_RESTORE_HTTP_RX = 66
_AUTH_HTTP_TX = 74
_AUTH_MARKER_BYTES = 16
_AUTH_ALLOW_PROXY_TX = 14
_AUTH_DENY_PROXY_TX = 4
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


_POOL_CHECK = (
    *_BOOT, (b'experiment', b'tun_pool_check'), *_SESSION_START,
    (b'provider_before', b'2'), *_pair(b'start'), *_pair(b'a'),
    (b'marker_first', b'matched'), (b'unauthorized_update', b'rejected'),
    (b'provider_after', b'1'), *_pair(b'provider'), *_pair(b'b'),
    (b'marker_remaining', b'matched'), (b'if_after_provider', None),
    (b'pid_after_provider', None), (b'controller_provider', b'verified'),
    (b'last_admission', b'stop_required'), *_SESSION_END,
)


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
