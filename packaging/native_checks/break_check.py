"""Cross-platform proof script for package `health` (faults, break check, outside apps).

Runs safely with ``--local`` on developer machines using only loopback servers and synthetic
fault inputs (never changes OS routes, proxy, DNS or VPN settings). On disposable GitHub
runners it exercises the same flows natively across Windows, macOS and Linux.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
from unittest.mock import patch

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from proxy_workbench.unblock.nodes.model import CLOSED, Node
from proxy_workbench.unblock.service import check, health, outside
from proxy_workbench.unblock.service.service import Service


NOW = 1798588800.0  # 2026-12-30 UTC


def _base_health(**overrides) -> health.HealthInput:
    base = dict(
        now_s=NOW,
        app_version='4.8.0',
        os_name=health._os_label(),
        has_network=True,
        portal=False,
        direct_probed=True,
        direct_has_answer=True,
        direct_skipped_for_privacy=False,
        whitelist_active=False,
        recovery_pending=False,
        dns_recovery_pending=False,
        clock_wrong=False,
        clock_verified=True,
        other_vpn=False,
        foreign_proxy=False,
        conflicts_unknown=False,
        store_readable=True,
        allow_public=True,
        own_servers=0,
        lists_count=20,
        lists_updated_s=NOW - 3600,
        lists_source='github',
        core_installed=True,
        core_error='',
        session_phase='connected',
        session_code='',
        last_failed=False,
        guard_forged_seen=False,
        guard_plain_failed=False,
        free_bytes=512 << 20,
        data_writable=True,
        update_ready='',
        update_known='',
        auto_update_on=True,
        update_source='github',
    )
    base.update(overrides)
    return health.HealthInput(**base)


def run_faults() -> dict:
    cases = {
        'no_network': (_base_health(has_network=False), 'internet', 'problem', 'open_networks'),
        'wrong_clock': (_base_health(clock_wrong=True, clock_verified=False), 'clock', 'problem', 'open_clock'),
        'other_vpn': (_base_health(other_vpn=True), 'other_vpn', 'problem', 'open_vpn_settings'),
        'stale_lists': (_base_health(lists_updated_s=NOW - 5 * 86400), 'lists', 'attention', 'refresh_lists'),
        'no_space': (_base_health(free_bytes=2 << 20), 'disk_space', 'problem', 'open_storage'),
        'stopped_core': (_base_health(session_phase='stopped', last_failed=True), 'core', 'problem', 'start_connection'),
    }
    results = {}
    all_ok = True
    for name, (inp, exp_item, exp_level, exp_action) in cases.items():
        report = health.evaluate(inp)
        ok = (
            report.first_issue is not None
            and report.first_issue.item == exp_item
            and report.first_issue.level == exp_level
            and report.first_action is not None
            and report.first_action['action'] == exp_action
            and report.plain_text.startswith(health.REPORT_HEADER)
        )
        results[name] = dict(
            ok=ok,
            item=report.first_issue.item if report.first_issue else None,
            level=report.first_issue.level if report.first_issue else None,
            action=report.first_action['action'] if report.first_action else None,
        )
        all_ok = all_ok and ok
    return dict(ok=all_ok, cases=results)


def _unused_port(family: int, socktype: int, host: str) -> int:
    with socket.socket(family, socktype) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def _make_dns_reply(query: bytes, ip_bytes: bytes = b'\x5d\xb8\xd8\x22') -> bytes:
    """Build a minimal valid DNS A reply for ``query``."""
    txid = query[:2]
    # Header: QR=1, RD=1, RA=1, QDCOUNT=1, ANCOUNT=1
    header = txid + struct.pack('!5H', 0x8180, 1, 1, 0, 0)
    # Echo question section up to terminating zero label + QTYPE/QCLASS (4 bytes)
    pos = 12
    while pos < len(query) and query[pos] != 0:
        pos += 1 + query[pos]
    q_end = min(len(query), pos + 5)
    question = query[12:q_end]
    answer = b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 60, 4) + ip_bytes
    return header + question + answer


class _RouteSession:
    def __init__(self):
        self.nodes = (Node('Main', {'type': 'socks5', 'server': 'example.net', 'port': 1080}),)
        self.loaded = object()
        self.reloads = []
        self.selected = []

    def live(self):
        return self.nodes

    def reload(self, nodes, options):
        self.reloads.append((tuple(n.key for n in nodes), options))

    def select(self, ident):
        self.selected.append(ident)


async def run_break() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        service = Service(Path(tmp)).open()
        try:
            # 0) Verify _default_break_route switches to CLOSED and restores live nodes + selection.
            route_sess = _RouteSession()
            service.connection.session = route_sess
            service.private.set(selected='main-node-id')
            restore_cb = check._default_break_route(service)
            restore_cb()
            route_ok = (
                len(route_sess.reloads) == 2
                and route_sess.reloads[0][0] == (CLOSED.key,)
                and route_sess.reloads[1][0] == (route_sess.nodes[0].key,)
                and route_sess.selected == ['main-node-id']
            )

            # 1) With protection ON: real _probe_tcp_direct / _probe_dns_direct hit closed ports;
            #    an independent spy listener on another port must record 0 hits.
            spy_hits = 0
            spy_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            spy_srv.bind(('127.0.0.1', 0))
            spy_srv.listen(2)
            spy_srv.setblocking(False)
            closed_tcp = _unused_port(socket.AF_INET, socket.SOCK_STREAM, '127.0.0.1')
            closed_udp = _unused_port(socket.AF_INET, socket.SOCK_DGRAM, '127.0.0.1')
            try:
                closed_v6 = _unused_port(socket.AF_INET6, socket.SOCK_STREAM, '::1')
            except OSError:
                closed_v6 = closed_tcp
            service.connection.session = object()
            service.connection.settings.update(device=True, kill_switch=True)
            with patch.object(service.connection, 'view', return_value=dict(phase='connected', way='server', device=True)):
                r_closed = await check.run_break_check(
                    service,
                    confirm=True,
                    duration=0.4,
                    ipv4_target=('127.0.0.1', closed_tcp),
                    ipv6_target=('::1', closed_v6),
                    dns_host='invalid',
                    dns_target=('127.0.0.1', closed_udp),
                    break_route=lambda _s: (lambda: None),
                )
            spy_srv.settimeout(0.05)
            try:
                c, _ = spy_srv.accept()
                spy_hits += 1
                c.close()
            except OSError:
                pass
            spy_srv.close()

            # 2) With protection OFF: real loopback TCP + UDP DNS responders count both leaks.
            tcp_counter = 0
            dns_counter = 0
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.bind(('127.0.0.1', 0))
            srv.listen(4)
            srv.setblocking(False)
            tcp_port = srv.getsockname()[1]

            udp_srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp_srv.bind(('127.0.0.1', 0))
            udp_srv.settimeout(3.0)
            udp_port = udp_srv.getsockname()[1]

            def serve_dns():
                nonlocal dns_counter
                try:
                    data, addr = udp_srv.recvfrom(1500)
                    dns_counter += 1
                    udp_srv.sendto(_make_dns_reply(data), addr)
                except OSError:
                    pass

            async def accept_leak():
                nonlocal tcp_counter
                loop = asyncio.get_running_loop()
                conn, _ = await asyncio.wait_for(loop.sock_accept(srv), timeout=3.0)
                tcp_counter += 1
                await loop.sock_sendall(conn, b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
                conn.close()

            dns_thread = threading.Thread(target=serve_dns, daemon=True)
            dns_thread.start()
            try:
                task = asyncio.create_task(accept_leak())
                service.connection.settings.update(device=False, kill_switch=False)
                with patch.object(service.connection, 'view', return_value=dict(phase='connected', way='server', device=False)):
                    r_leaked = await check.run_break_check(
                        service,
                        confirm=True,
                        duration=0.6,
                        ipv4_target=('127.0.0.1', tcp_port),
                        ipv6_target=('::1', closed_v6),
                        dns_host='example.com',
                        dns_target=('127.0.0.1', udp_port),
                        break_route=lambda _s: (lambda: None),
                    )
                await task
            finally:
                srv.close()
                udp_srv.close()
                dns_thread.join(timeout=2.0)

            # 3) Crash recovery marker is cleared and recovered cleanly.
            check._write_break_marker(service, dict(at=1, was_connected=True, selected=None))
            recovered = check.recover_break(service)

            ok = (
                route_ok
                and r_closed['status'] == 'closed'
                and spy_hits == 0
                and r_leaked['status'] == 'leaked'
                and 'ipv4' in r_leaked['leaked']
                and 'dns' in r_leaked['leaked']
                and tcp_counter == 1
                and dns_counter == 1
                and 'device' in r_leaked['fixes']
                and 'kill_switch' in r_leaked['fixes']
                and recovered is True
                and not (service.folder / check.BREAK_MARKER).exists()
            )
            return dict(
                ok=ok,
                default_route_verified=route_ok,
                protected_status=r_closed['status'],
                protected_spy_hits=spy_hits,
                unprotected_status=r_leaked['status'],
                unprotected_tcp_counter=tcp_counter,
                unprotected_dns_counter=dns_counter,
                fixes=r_leaked['fixes'],
                crash_recovered=recovered,
            )
        finally:
            service.close()


def run_outside() -> dict:
    # Two programs: one through local VPN proxy port, one going directly to a public IP.
    samples = [
        outside.ConnectionSample(1001, 'ViaVpnApp', '/usr/bin/via-vpn', '127.0.0.1', 51001, '127.0.0.1', 10808),
        outside.ConnectionSample(1002, 'DirectApp', '/usr/bin/direct-app', '192.0.2.10', 51002, '93.184.216.34', 443),
    ]
    rows = outside.classify_outside(samples, own_pids={os.getpid()}, proxy_port=10808, device=False)
    names = [row['name'] for row in rows]
    leaked_ip = '93.184.216.34' in repr(rows)
    # Also exercise the native OS reader without admin rights (must not raise).
    native_samples, native_limited, native_reason = outside.read_account_connections()
    ok = names == ['DirectApp'] and not leaked_ip and isinstance(native_samples, list)
    return dict(
        ok=ok,
        named=names,
        leaked_ip=leaked_ip,
        native_reader_count=len(native_samples),
        native_limited=native_limited,
        native_reason=native_reason,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('faults', 'break', 'outside', 'all'), default='all')
    parser.add_argument('--local', action='store_true', help='Safe loopback/mock verification without altering OS state')
    args = parser.parse_args(argv)

    out = {}
    if args.mode in ('faults', 'all'):
        out['faults'] = run_faults()
    if args.mode in ('break', 'all'):
        out['break'] = asyncio.run(run_break())
    if args.mode in ('outside', 'all'):
        out['outside'] = run_outside()
    out['ok'] = all(section.get('ok') for section in out.values() if isinstance(section, dict))
    print(json.dumps(out, sort_keys=True))
    return 0 if out['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
