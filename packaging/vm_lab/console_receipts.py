"""Validate relationships between console observations and build redacted reports."""
import importlib.util
from pathlib import Path


# Keep the schema and the verifier on the same set of field identity markers.
_spec = importlib.util.spec_from_file_location(
    'console_fields', Path(__file__).resolve().with_name('console_fields.py'))
schema = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(schema)


def _error(code):
    return dict(code=code, experiment_complete=False, tun_continuous=None, process_continuous=None)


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


def _firewall_receipt(*, firewall, firewall_tcp_legacy, firewall_ipv4_legacy):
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


def _verify_tun(samples, counters, stage_bytes, exit_metrics, *, tun_legacy):
    window_parts = {}
    if not tun_legacy:
        for exit_id, start_stage, end_stage in schema._EXIT_WINDOWS:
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


def _udp_check_error(code):
    return {
        'code': code,
        'experiment_complete': False,
        'udp_check_verified': False,
        'tun_continuous': None,
        'process_continuous': None,
    }


def _verify_udp_check(samples, counters, stage_bytes, udp_metrics):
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


_LIFECYCLE_TUN_FRAMING_MIN = 40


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
        'minimum_cycles_required': schema._LIFECYCLE_CYCLES,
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


def _verify_lifecycle_check(samples, stage_bytes, lifecycle_metrics, lifecycle_fds):
    baseline_fds = lifecycle_fds['baseline_fds']
    seen_pids = set()
    seen_ifs = set()
    cycles = []
    for n in range(1, schema._LIFECYCLE_CYCLES + 1):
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
        'cycles_completed': schema._LIFECYCLE_CYCLES,
        'minimum_cycles_required': schema._LIFECYCLE_CYCLES,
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
        'vpn_setup_handoff': _lifecycle_handoff(schema._LIFECYCLE_CYCLES),
    }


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


def _interactive_error(code):
    return dict(_error(code), service_interactive_verified=False)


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


def _dot_error(code):
    return dict(_error(code), dot_check_verified=False)


def _verify_dot(samples, counters, fds, ipv6):
    if fds['baseline_fds'] != fds['fds_after']:
        return _dot_error('fd_count_changed')
    for stage, size in schema._DOT_STAGES:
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
    stages = [stage for stage, _ in schema._DOT_STAGES] + [b'personal']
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


_AUTH_TUN_FRAMING_MIN = 40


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
        cfg = schema._DNS_STAGE_CONFIG[stage_key]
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
    for stage, (_, outcome_str, exp_req, exp_body, exp_match, exp_trunc, exp_sha) in schema._TRANSFER_STAGES:
        p = f'transfer_{stage}_'
        elapsed_ms = transfer_metrics[p + 'client_elapsed_ms']
        if elapsed_ms > schema._TRANSFER_DEADLINE_MS:
            return _transfer_check_error('transfer_deadline_exceeded')
        conns = transfer_metrics[p + 'responder_conns']
        proxy_rx = transfer_metrics[p + 'responder_proxy_rx']
        proxy_tx = transfer_metrics[p + 'responder_proxy_tx']
        client_hdr_rx = transfer_metrics[p + 'client_header_rx']
        client_declared = transfer_metrics[p + 'client_declared_bytes']
        resp_declared = transfer_metrics[p + 'responder_declared_bytes']
        sha_match = transfer_metrics[p + 'client_sha256_match']
        resp_trunc = transfer_metrics[p + 'responder_truncated']
        if (conns != 1 or not (118 <= proxy_rx <= 4096) or proxy_tx != schema._TRANSFER_PROXY_TX_BYTES
                or client_hdr_rx != schema._TRANSFER_HEADER_BYTES
                or client_declared != schema._TRANSFER_BODY_BYTES or resp_declared != schema._TRANSFER_BODY_BYTES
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
        if c_http_tx != exp_req or c_body_rx != exp_body or c_http_rx != schema._TRANSFER_HEADER_BYTES + exp_body:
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
            'declared_bytes': schema._TRANSFER_BODY_BYTES,
            'payload_rx_bytes': exp_body,
            'payload_tx_bytes': exp_body,
            'http_header_rx_bytes': schema._TRANSFER_HEADER_BYTES,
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
            'target_bytes': schema._TRANSFER_BODY_BYTES,
            'cutoff_bytes': schema._TRANSFER_CUTOFF_BYTES,
            'deadline_ms': schema._TRANSFER_DEADLINE_MS,
            'expected_sha256': schema._TRANSFER_FULL_SHA256,
            'cutoff_sha256': schema._TRANSFER_CUTOFF_SHA256,
            'corrupt_sha256': schema._TRANSFER_CORRUPT_SHA256,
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


def _verify_recovery(samples, stage_bytes, exit_metrics):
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
