"""Read local systemd and route state for the single Linux personal TUN."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys

from .route_policy import unique_fields


_CORE = 'proxy-workbench-tun.service'
_GUARD = 'proxy-workbench-guard.service'
_HOME = 'proxy-workbench-home.service'
_INTERFACE = 'pwbtun0'
_ENV = {'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'SYSTEMD_COLORS': '0'}
_PROPERTIES = 'LoadState,ActiveState,SubState,MainPID'


def _read(*command):
    try:
        process = subprocess.run(command, env=_ENV, stdin=subprocess.DEVNULL,
                                 capture_output=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    if len(process.stdout) > 65536 or len(process.stderr) > 65536:
        return None
    return process


def _unit(name, details=None):
    """Keep the PID private so a restart during route lookup invalidates success."""
    properties = _PROPERTIES
    if details is not None:
        details.clear()
        properties += ',InvocationID,NRestarts,StatusText,Result'
    process = _read('systemctl', '--system', '--no-pager', '--no-ask-password',
                    'show', '--all', '--property=' + properties, name)
    if process is None:
        return 'unknown', None
    try:
        lines = (line.decode('ascii', errors='replace' if line.startswith(b'StatusText=') else 'strict')
                 for line in process.stdout.splitlines())
        values = unique_fields(line.split('=', 1) for line in lines)
    except ValueError:
        return 'unknown', None
    if details is not None:
        for key in ('InvocationID', 'NRestarts', 'StatusText', 'Result'):
            details[key] = values.pop(key, '')
    if values.get('LoadState') == 'not-found' and process.returncode in (0, 4):
        return 'missing', None
    if process.returncode or set(values) != set(_PROPERTIES.split(',')):
        return 'unknown', None
    if values['LoadState'] != 'loaded':
        return 'unavailable', None
    state, sub, pid = values['ActiveState'], values['SubState'], values['MainPID']
    if state == 'failed':
        return 'failed', None
    if sub in ('auto-restart', 'auto-restart-queued'):
        return 'restarting', None
    if state in ('activating', 'deactivating', 'reloading', 'refreshing'):
        return 'transition', None
    if state == 'inactive':
        return 'stopped', None
    if state != 'active' or not pid.isdecimal() or len(pid) > 10:
        return 'unknown', None
    if name in (_GUARD, _HOME):
        return ('active' if sub == 'exited' and pid == '0' else 'unexpected'), None
    if pid == '0':
        return 'no_process', None
    if sub == 'running' and 1 < int(pid) < 2**22:
        return 'running', pid
    return 'unexpected', None


def _route(family, destination):
    process = _read('ip', '-j', family, 'route', 'get', destination)
    if process is None:
        return 'unknown'
    if process.returncode:
        if process.stderr.strip() in (b'RTNETLINK answers: Network is unreachable',
                                      b'RTNETLINK answers: No route to host'):
            return 'no_route'
        return 'unknown'
    try:
        routes = json.loads(process.stdout, object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        return 'unknown'
    if not isinstance(routes, list) or len(routes) != 1 or not isinstance(routes[0], dict):
        return 'unknown'
    row = routes[0]
    if row.get('dst') != destination:
        return 'unknown'
    if row.get('type', 'unicast') != 'unicast':
        return 'other'
    flags = row.get('flags', [])
    if not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags):
        return 'unknown'
    if 'linkdown' in flags or 'dead' in flags:
        return 'no_route'
    if not isinstance(row.get('dev'), str) or not row['dev']:
        return 'unknown'
    return 'tun' if row['dev'] == _INTERFACE else 'other'


def _snapshot(*, history=False):
    details = {} if history else None
    core, pid = _unit(_CORE, details)
    guard, _ = _unit(_GUARD)
    ipv4 = _route('-4', '192.0.2.1')
    ipv6 = _route('-6', '2001:db8::1')
    try:
        present = any(name == _INTERFACE for _, name in socket.if_nameindex())
        interface = 'present' if present else 'missing'
    except (OSError, UnicodeError):
        interface = 'unknown'
    paths_ok = interface == 'present' and ipv4 == ipv6 == 'tun'
    if paths_ok and core == 'running' and guard == 'active':
        guard, _ = _unit(_GUARD)
        core, current = _unit(_CORE, details)
        if core == 'running' and current != pid:
            core = 'restarting'
    ready = paths_ok and core == 'running' and guard == 'active'
    report = dict(ready=ready, core=core, guard_unit=guard, interface=interface,
                  ipv4=ipv4, ipv6=ipv6, firewall_verified=False)
    if history:
        from . import vpn_linux_recovery
        report['recovery'] = vpn_linux_recovery.summary(core, details, _read, _unit, _CORE, os.getuid())
    return report


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (['--help'], ['-h']):
        print('usage: proxy-workbench vpn-policy linux-status [--verify-firewall] [--home]\n'
              'Check local Linux units, interface and both route families as an ordinary user.\n'
              'By default the firewall is unchecked. --verify-firewall also requires a matching\n'
              'administrator snapshot of the nftables guard at most 30 seconds old.\n'
              '--home also requires the dedicated home forwarding service to be active.\n'
              'Includes local recovery events when available. Missing history leaves readiness unchanged.\n'
              'No live firewall guarantee or connectivity test.')
        return 0
    if len(set(args)) != len(args) or set(args) - {'--verify-firewall', '--home'}:
        error = 'invalid_arguments'
    elif sys.platform != 'linux':
        error = 'unsupported_platform'
    elif os.geteuid() == 0 or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
        error = 'ordinary_user_required'
    else:
        report = _snapshot(history=True)
        if '--home' in args:
            home, _ = _unit(_HOME)
            report.update(home_unit=home, ready=report['ready'] and home == 'active')
        if '--verify-firewall' in args:
            from .vpn_linux_firewall import snapshot
            result, age = snapshot()
            report.update(firewall_source='admin_snapshot', firewall_result=result,
                          firewall_age_ms=age, firewall_verified=result == 'matched',
                          ready=report['ready'] and result == 'matched')
        print(json.dumps(report))
        if 'unknown' in report.values() or report.get('firewall_result') == 'stale':
            return 2
        return 0 if report['ready'] else 1
    print(json.dumps(dict(error=error)), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
