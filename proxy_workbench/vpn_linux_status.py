"""Read local systemd and route state for the single Linux personal TUN."""
from __future__ import annotations

from functools import partial
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import time

from .route_policy import unique_fields


_CORE = 'proxy-workbench-tun.service'
_GUARD = 'proxy-workbench-guard.service'
_HOME = 'proxy-workbench-home.service'
_INTERFACE = 'pwbtun0'
_ENV = {'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'SYSTEMD_COLORS': '0'}
_PROPERTIES = 'LoadState,ActiveState,SubState,MainPID'


def _now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _read(*command, deadline=None):
    timeout = 3 if deadline is None else min(3, (deadline - _now()) / 1e9)
    if timeout <= 0:
        return None
    try:
        process = subprocess.run(command, env=_ENV, stdin=subprocess.DEVNULL,
                                 capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    if len(process.stdout) > 65536 or len(process.stderr) > 65536:
        return None
    return process


def _unit(name, details=None, *, read=None):
    """Keep the PID private so a restart during route lookup invalidates success."""
    properties = _PROPERTIES
    if details is not None:
        details.clear()
        properties += ',InvocationID,NRestarts,StatusText,Result'
    process = (read or _read)('systemctl', '--system', '--no-pager', '--no-ask-password',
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


def _route(family, destination, read):
    process = read('ip', '-j', family, 'route', 'get', destination)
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


def _snapshot(*, history=False, deadline=None, evidence=None):
    read = partial(_read, deadline=deadline)
    unit = partial(_unit, read=read)
    details = {} if history or evidence is not None else None
    guard_details = {} if evidence is not None else None
    core, pid = unit(_CORE, details)
    guard, _ = unit(_GUARD, guard_details)
    if evidence is not None:
        evidence.update(pid=pid, details=details.copy(), guard=guard_details.get('InvocationID', ''))
    ipv4 = _route('-4', '192.0.2.1', read)
    ipv6 = _route('-6', '2001:db8::1', read)
    try:
        present = any(name == _INTERFACE for _, name in socket.if_nameindex())
        interface = 'present' if present else 'missing'
    except (OSError, UnicodeError):
        interface = 'unknown'
    paths_ok = interface == 'present' and ipv4 == ipv6 == 'tun'
    if paths_ok and core == 'running' and guard == 'active':
        guard, _ = unit(_GUARD, guard_details)
        core, current = unit(_CORE, details)
        if core == 'running' and current != pid:
            core = 'restarting'
        if evidence is not None:
            if guard == 'active' and guard_details.get('InvocationID') != evidence['guard']:
                guard = 'transition'
            if core == 'running' and details != evidence['details']:
                core = 'transition'
    ready = paths_ok and core == 'running' and guard == 'active'
    report = dict(ready=ready, core=core, guard_unit=guard, interface=interface,
                  ipv4=ipv4, ipv6=ipv6, firewall_verified=False)
    if history:
        from . import vpn_linux_recovery
        report['recovery'] = vpn_linux_recovery.summary(core, details, read, unit, _CORE, os.getuid())
    return report


def _service_binary(arch):
    """Check only the public, fixed executable. The checksum list also pins a private profile."""
    from . import vpn_distribution as dist, vpn_linux_guard as guard
    from .vpn_exits import VpnError

    try:
        pin = guard.core_pin(arch)
        platform = pin.target.removesuffix('-compatible')
        if dist._target() != platform:
            return dict(result='wrong_platform')
        binary = Path(guard.SERVICE_BINARY)
        for directory in reversed(binary.parents):
            info = directory.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                return dict(result='unsafe_path')
        with dist._read(binary, private=False) as (stream, info):
            if info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o755:
                return dict(result='unsafe_path')
            dist._verify(stream, pin.size, pin.sha256, 'binary_mismatch')
    except VpnError as exc:
        return dict(result=exc.code)
    except OSError:
        return dict(result='unavailable')
    return dict(result='matched', platform=platform, cpu='compatible' if arch == 'amd64-compatible' else 'standard',
                version=pin.version, size=pin.size, sha256=pin.sha256)


def _inspect(args, *, deadline=None, evidence=None):
    report = _snapshot(history=True, deadline=deadline, evidence=evidence)
    if '--home' in args:
        if evidence is None:
            home, _ = _unit(_HOME)
        else:
            details = {}
            home, _ = _unit(_HOME, details, read=partial(_read, deadline=deadline))
            evidence['home'] = details.get('InvocationID', '')
        report.update(home_unit=home, ready=report['ready'] and home == 'active')
    if '--verify-firewall' in args or evidence is not None:
        from .vpn_linux_firewall import snapshot
        options = {}
        if evidence is not None:
            from .vpn_linux_recovery import recovered_ms
            evidence['stamp'] = recovered_ms(evidence['details'], report['recovery'])
            options.update(deadline=deadline, after_ms=evidence['stamp'], expected_guard=evidence['guard'])
        result, age = snapshot(**options)
        report.update(firewall_source='admin_snapshot', firewall_result=result,
                      firewall_age_ms=age, firewall_verified=result == 'matched',
                      ready=report['ready'] and result == 'matched')
    return report


def _obstacle(report, evidence, since):
    recovery = report['recovery']
    if recovery['outcome'] == 'stopped':
        return 'manual_stop'
    if recovery['outcome'] == 'blocked':
        return 'recovery_blocked'
    if report['core'] != 'running':
        return 'core_' + report['core']
    if recovery['timeline'] and recovery['outcome'] == 'unknown':
        return 'paused'
    if report['guard_unit'] != 'active':
        return 'guard_inactive'
    if report.get('home_unit', 'active') != 'active':
        return 'home_inactive'
    if (report['interface'] != 'present' or report['ipv4'] != 'tun' or report['ipv6'] != 'tun'):
        return 'routes_unready'
    if evidence['stamp'] is None:
        return 'awaiting_recovery'
    if evidence['stamp'] <= since // 1_000_000:
        return 'previous_recovery'
    if evidence['stamp'] > _now() // 1_000_000:
        return 'invalid_recovery'
    if 'home' in evidence and (not re.fullmatch('[a-f0-9]{32}', evidence['home']) or not int(evidence['home'], 16)):
        return 'home_unknown'
    if not report['firewall_verified']:
        return 'firewall_' + report['firewall_result']
    return None


def _wait(args, seconds, *, arch=None):
    since = _now()
    deadline = since + seconds * 1_000_000_000
    previous = None
    checks = 0
    while True:
        evidence = {}
        sampled = _now()
        report = _inspect(args, deadline=deadline, evidence=evidence)
        checks += 1
        reason = _obstacle(report, evidence, since)
        if reason == 'paused':
            # An old completion cannot close a later observed interruption.
            since = sampled
        checked = _now()
        if reason is None and arch:
            # Hash only candidates for success, never every second of a long outage.
            report['service_binary'] = _service_binary(arch)
            if report['service_binary']['result'] != 'matched':
                reason = 'service_binary_failed'
        if reason is None:
            # A stop or a new pause during receipt verification invalidates this sample.
            latest = {}
            core, pid = _unit(_CORE, latest, read=partial(_read, deadline=deadline))
            if core != 'running' or pid != evidence['pid'] or latest != evidence['details']:
                reason = 'core_changed'
            elif report['firewall_age_ms'] + (_now() - checked) / 1e6 >= 30_000:
                report.update(firewall_verified=False, firewall_result='stale', firewall_age_ms=None)
                reason = 'firewall_stale'
        remaining = (deadline - _now()) / 1e9
        if remaining <= 0:
            reason = 'timeout'
            break
        if reason in ('manual_stop', 'core_stopped', 'core_failed', 'recovery_blocked',
                      'firewall_mismatch', 'invalid_recovery', 'service_binary_failed'):
            break
        if reason is None:
            if previous == evidence:
                reason = 'recovered'
                break
            previous = evidence
            reason = 'unstable'
        else:
            previous = None
        time.sleep(min(1, remaining))
        if _now() >= deadline:
            break
    timed_out = _now() >= deadline
    if reason == 'recovered' and timed_out:
        reason = 'timeout'
    report['ready'] = reason == 'recovered'
    report['wait'] = dict(reason=reason, checks=checks, timed_out=timed_out)
    return report


def main(argv=None):
    from .vpn_linux_guard import SYSTEMD_ARCHES
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (['--help'], ['-h']):
        print('usage: proxy-workbench vpn-policy linux-status [--arch ARCH] [--verify-firewall] [--home] [--wait-recovered SECONDS]\n'
              'Check local Linux units, interface and both route families as an ordinary user.\n'
              f'--arch ({", ".join(SYSTEMD_ARCHES)}) also checks the host and installed service binary.\n'
              'By default the firewall is unchecked. --verify-firewall also requires a matching\n'
              'administrator snapshot of the nftables guard at most 30 seconds old.\n'
              '--home also requires the dedicated home forwarding service to be active.\n'
              'Ordinary status includes local recovery events when available.\n'
              '--wait-recovered waits 3 to 120 seconds for a new supervisor recovery, a later\n'
              'matching firewall snapshot and two successful checks one second apart.\n'
              'No live firewall guarantee or connectivity test.')
        return 0
    arch = seconds = None
    flags = set()
    while args:
        option = args[0]
        if option in ('--verify-firewall', '--home') and option not in flags:
            flags.add(args.pop(0))
        elif option == '--arch' and arch is None and len(args) > 1 and args[1] in SYSTEMD_ARCHES:
            arch = args[1]
            del args[:2]
        elif (option == '--wait-recovered' and seconds is None and len(args) > 1
              and re.fullmatch('[1-9][0-9]{0,2}', args[1]) and 3 <= int(args[1]) <= 120):
            seconds = int(args[1])
            del args[:2]
        else:
            break
    if args:
        error = 'invalid_arguments'
    elif sys.platform != 'linux':
        error = 'unsupported_platform'
    elif os.geteuid() == 0 or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
        error = 'ordinary_user_required'
    else:
        if seconds is not None:
            report = _wait(flags, seconds, arch=arch)
        else:
            binary = _service_binary(arch) if arch else None
            report = _inspect(flags)
            if binary:
                report.update(service_binary=binary, ready=report['ready'] and binary['result'] == 'matched')
        print(json.dumps(report))
        if ('unknown' in report.values() or report.get('firewall_result') == 'stale'
                or report.get('service_binary', {}).get('result') not in (None, 'matched', 'binary_mismatch', 'wrong_platform')
                or report.get('wait', {}).get('timed_out')):
            return 2
        return 0 if report['ready'] else 1
    print(json.dumps(dict(error=error)), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
