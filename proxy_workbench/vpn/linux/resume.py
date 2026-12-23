"""Standalone supervisor compiled into an explicitly reviewed Linux service pair."""
from __future__ import annotations

import hashlib

from . import firewall as vpn_linux_firewall


def render(rules, *, home=None, pause_on_portal=False):
    table, lines = vpn_linux_firewall._approved_rules(
        rules['enable.nft'].decode('ascii'), rules['remove.nft'].decode('ascii'))
    expected = hashlib.sha256('\n'.join(lines).encode('ascii')).hexdigest()
    extra = ''
    if home is not None:
        from . import home_resume as vpn_linux_home_resume
        extra = vpn_linux_home_resume.render(home)
    if pause_on_portal:
        from . import portal as vpn_linux_portal
        extra = vpn_linux_portal.PROGRAM
    header = f'TABLE = {table!r}\nEXPECTED = {expected!r}\nPORTAL = {pause_on_portal!r}\n'
    return (header + _PROGRAM + extra + _MAIN).encode('ascii')


# Installed without Workbench. Runs in the core's unit, UID, capabilities and
# control group. No privileged helper, persistent restart request or unit write.
_PROGRAM = r'''
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
from subprocess import SubprocessError
import sys
import time
from time import monotonic as awake

BASE = Path('/etc/proxy-workbench')
UNITS = Path('/etc/systemd/system')
CORE = 'proxy-workbench-tun.service'
GUARD = 'proxy-workbench-guard.service'
BINARY = Path('/usr/local/libexec/proxy-workbench/mihomo')
START = [BINARY, '-d', '/run/proxy-workbench-tun', '-f', BASE / 'personal-default-tun.yaml']
NET = Path('/sys/class/net')
SUSPEND_COUNT = Path('/sys/power/suspend_stats/success')
HOME = None


def now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


# Re-publish the complete bounded history after every change. STATUS is
# advisory only. Failure to notify must never affect fencing or recovery.
history = []


def event(reason):
    history.append('%d:%s' % (int(now() * 1000), reason))
    payload = 'PWB1 ' + os.environ.get('INVOCATION_ID', '') + ' ' + ','.join(history)
    try:
        print(payload, file=sys.stderr, flush=True)
    except OSError:
        pass
    address = os.environ.get('NOTIFY_SOCKET')
    if address:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
                sock.setblocking(False)
                if address.startswith('@'):
                    address = '\0' + address[1:]
                sock.sendto(('STATUS=' + payload).encode('ascii'), address)
        except (OSError, ValueError):
            pass


def suspend_count():
    # Some s2idle systems advance both clocks while tasks are frozen.
    # Older kernels may not expose suspend statistics in sysfs.
    try:
        return int(SUSPEND_COUNT.read_text(encoding='ascii'))
    except (OSError, ValueError):
        return None


def query(*args, timeout=3):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            env={'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin',
                                 'SYSTEMD_COLORS': '0'}, timeout=timeout, check=True)
    if result.stderr or len(result.stdout) > 65536:
        raise ValueError
    return result.stdout.decode('ascii')


def default_route(family):
    # Mihomo captures "route get". Read only the underlying main table.
    rows = json.loads(query('/usr/sbin/ip', '-j', family, 'route', 'show', 'table', 'main', 'default'))
    if family == '-6' and rows == []:
        return None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError
    route = rows[0]
    dev = route.get('dev')
    if (route.get('dst') != 'default' or route.get('type', 'unicast') != 'unicast'
            or route.get('flags') or not isinstance(dev, str)
            or not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}', dev)
            or dev.startswith(('tun', 'tap', 'wg', 'tailscale', 'pwb', 'ppp'))):
        raise ValueError
    return route


def route(family, ip):
    rows = json.loads(query('/usr/sbin/ip', '-j', family, 'route', 'get', ip, timeout=1))
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError
    row = rows[0]
    if row.get('dst') != ip or row.get('type', 'unicast') != 'unicast' or row.get('flags'):
        raise ValueError
    return row


def tun_routes():
    # Local kernel lookups only. The physical defaults and the Mihomo
    # process can survive the loss of either TUN policy route.
    try:
        return all(route(family, address).get('dev') == 'pwbtun0'
                   for family, address in (('-4', '192.0.2.1'), ('-6', '2001:db8::1')))
    except (OSError, ValueError, RecursionError, SubprocessError):
        return False


def sources(physical, family, route):
    # Lease timers, address ordering and rotating IPv6 privacy addresses
    # are not network identities. mngtmpaddr itself marks a stable template.
    addresses, temporary = set(), set()
    for item in physical['addr_info']:
        if not isinstance(item, dict):
            raise ValueError
        if item['family'] != family or item['scope'] != 'global':
            continue
        if any(item.get(flag) for flag in ('tentative', 'dadfailed', 'deprecated')):
            continue
        if not isinstance(item['local'], str):
            raise ValueError
        local = ipaddress.ip_address(item['local'])
        if (local.version != (4 if family == 'inet' else 6) or local.is_link_local
                or local.is_multicast or local.is_loopback or local.is_unspecified):
            raise ValueError
        if family == 'inet6' and item.get('temporary'):
            temporary.add(str(local))
        else:
            addresses.add(str(local))
    if not addresses and not temporary:
        raise ValueError
    if 'prefsrc' in route and route['prefsrc'] not in temporary:
        if route['prefsrc'] not in addresses:
            raise ValueError
        return frozenset([route['prefsrc']])
    return frozenset(addresses)


def uplink():
    try:
        route = default_route('-4')
        route6 = default_route('-6')
        dev = route['dev']
        if route6 and route6['dev'] != dev:
            return None
        link = NET / dev
        index = int((link / 'ifindex').read_text())
        if ((link / 'type').read_text().strip() != '1' or (link / 'tun_flags').exists()
                or (link / 'carrier').read_text().strip() != '1'):
            return None
        physical, = json.loads(query('/usr/sbin/ip', '-j', 'addr', 'show', 'dev', dev))
        if (physical['ifname'] != dev or type(physical['ifindex']) is not int or physical['ifindex'] != index
                or not isinstance(physical['flags'], list) or not isinstance(physical['addr_info'], list)
                or int((link / 'ifindex').read_text()) != index or physical['link_type'] != 'ether'
                or 'UP' not in physical['flags'] or 'LOOPBACK' in physical['flags']):
            return None
        ipv4 = sources(physical, 'inet', route)
        ipv6 = (route6.get('gateway'), sources(physical, 'inet6', route6)) if route6 else None
        return dev, index, route.get('gateway'), ipv4, ipv6
    except (OSError, KeyError, TypeError, ValueError, RecursionError,
            subprocess.CalledProcessError, subprocess.TimeoutExpired):
        # A disappearing device or interrupted dump invalidates this sample.
        return None


def stamp(path):
    info = path.lstat()
    if (info.st_uid or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o6022
            or (path.name == 'personal-default-tun.yaml' and info.st_mode & 0o007)):
        raise ValueError
    return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size


def installed():
    for parent in (BASE, UNITS, BINARY.parent):
        for folder in (parent, *parent.parents):
            info = folder.lstat()
            if info.st_uid or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
                raise ValueError
    names = ('core.sha256', 'guard.sha256', 'ready.py', 'personal-default-tun.yaml',
             'enable.nft', 'remove.nft', 'resume.py')
    paths = (BINARY, UNITS / GUARD, UNITS / CORE)
    if HOME:
        names += ('home.sha256', 'home-ready.py')
        paths += (UNITS / HOME,)
    return [stamp(BASE / name) for name in names] + [stamp(p) for p in paths]


def invocation(name, initial=False):
    data = query('/usr/bin/systemctl', '--system', '--no-pager', '--no-ask-password', 'show', '--all',
                 '--property=ActiveState,SubState,MainPID,InvocationID,FragmentPath,DropInPaths,NeedDaemonReload',
                 name)
    unit = dict(line.split('=', 1) for line in data.splitlines())
    token = unit.get('InvocationID', '')
    if (unit.get('FragmentPath') != str(UNITS / name) or unit.get('DropInPaths') != ''
            or unit.get('NeedDaemonReload') != 'no'):
        raise ValueError
    state = (unit.get('ActiveState'), unit.get('SubState'))
    if name == HOME and state == ('inactive', 'dead') and unit.get('MainPID') == '0':
        return None
    if not re.fullmatch('[a-f0-9]{32}', token) or not int(token, 16):
        raise ValueError
    if name in (GUARD, HOME):
        if state != ('active', 'exited') or unit.get('MainPID') != '0':
            raise ValueError
    elif (token != os.environ.get('INVOCATION_ID') or unit.get('MainPID') != str(os.getpid())
          or not (state == ('active', 'running') or initial and state[0] == 'activating')):
        raise ValueError
    elif state[0] == 'activating':
        return None
    return token


def guard_id(expected=None):
    try:
        token = invocation(GUARD)
        if expected is not None and expected != token:
            raise ValueError
        return token
    except (OSError, ValueError, SubprocessError):
        event('guard_error')
        raise


def check(session, initial=False):
    files, guard = session
    if installed() != files:
        raise ValueError
    guard_id(guard)
    query('/usr/bin/sha256sum', '--strict', '--status', '-c', BASE / 'core.sha256', timeout=10)
    try:
        raw = query('/usr/sbin/nft', '-n', 'list', 'table', 'inet', TABLE)
    except (OSError, ValueError, SubprocessError):
        event('guard_error')
        raise
    lines = [re.sub(r'counter packets [0-9]+ bytes [0-9]+ ', 'counter ', line.strip())
             for line in raw.splitlines() if line.strip()]
    if hashlib.sha256('\n'.join(lines).encode('ascii')).hexdigest() != EXPECTED:
        event('guard_mismatch')
        raise ValueError
    invocation(CORE, initial)
    if installed() != files:
        raise ValueError


def stop(child):
    if child.poll() is None:
        child.terminate()
        child.wait(timeout=10)


portal_detected = False


def network():
    global portal_detected
    portal_detected = False
    if PORTAL:
        return managed_network()
    wan = uplink()
    return home_network(wan) if HOME and wan else wan


def supervise():
    history.clear()
    suspends = suspend_count()
    sleep_offset = now() - awake()

    def woke_up():
        # A suspend can split any blocking check, even on an unchanged
        # interface. Keep the last readable counter across sysfs failures.
        nonlocal suspends, sleep_offset
        offset = now() - awake()
        completed = suspend_count()
        woke = offset - sleep_offset >= 1 or (
                completed is not None and suspends is not None and completed != suspends)
        if completed is not None:
            suspends = completed
        sleep_offset = offset
        return woke

    session = installed(), guard_id()
    check(session, initial=True)
    previous = network()
    if not previous:
        if PORTAL:
            event('portal' if portal_detected else 'network_unavailable')
            raise SystemExit('TUN start blocked. Check the uplink and NetworkManager connectivity locally.')
        raise ValueError
    if PORTAL:
        # Sampling the bus can take seconds. Never rely on an invocation
        # and guard checked only before that observation.
        check(session, initial=True)
    sharing = None
    healthy = now()
    if woke_up():
        raise SystemExit('TUN start blocked by suspend. Review and start locally.')
    child = subprocess.Popen(START)
    starting = not HOME
    if HOME:
        query('/usr/bin/python3', '-I', '-S', '-B', BASE / 'ready.py', timeout=15)
    outage = False
    event('started')
    attempts = 0
    pending = None

    def fence():
        nonlocal sharing
        status = child.poll()
        if HOME:
            sharing = pause_home(child)
        else:
            stop(child)
        return status

    while True:
        time.sleep(1)
        woke = woke_up()
        if woke and not outage:
            # Do not keep the old core live through slow route or bus
            # queries once the wake is already known.
            exit_status = fence()
        current = network()
        stable = not woke and not outage and current == previous and child.poll() is None
        if stable:
            # ExecStartPost waits for the initial routes. Do not spend a
            # replacement attempt before it has finished on a slow host.
            if tun_routes():
                starting = False
            else:
                stable = starting and invocation(CORE, initial=True) is None
        observed = now()
        interrupted = woke_up()
        if interrupted:
            # A sample spanning suspend cannot count as the first one
            # after wake, even if the cached connectivity still says FULL.
            current = None
        if woke or interrupted:
            pending = None
        elif stable:
            healthy = observed
            continue
        # Fence the old core on the first observation. Waiting for the
        # new route to settle first could leave it running on a portal.
        if not outage:
            if not woke:
                exit_status = fence()
            if exit_status is not None:
                cause = 'core_crash' if exit_status else 'core_exit'
            elif portal_detected:
                cause = 'portal'
            elif woke or interrupted:
                cause = 'wake'
            elif current is None:
                cause = 'network_unavailable'
            elif current != previous:
                cause = 'network_change'
            else:
                cause = 'route_loss'
            if PORTAL and exit_status is None and current is None:
                print('TUN paused. Waiting for full NetworkManager connectivity.', flush=True)
            event(cause)
            outage = True
        if HOME and current is not None and current != previous:
            raise ValueError
        if now() - healthy > 120 or attempts >= 3:
            event('exhausted' if attempts >= 3 else 'expired')
            raise SystemExit('TUN recovery expired or exhausted. Review and start locally.')
        # Never replace the core on a single observation.
        if current is None:
            pending = None
            continue
        if pending != current:
            pending = current
            continue
        check(session)
        if network() != current:
            if HOME:
                raise ValueError
            pending = None
            continue
        if PORTAL:
            check(session)
        if now() - healthy > 120:
            event('expired')
            raise SystemExit('TUN recovery expired. Review and start locally.')
        if (NET / 'pwbtun0').exists():
            raise ValueError
        if woke_up():
            pending = None
            continue
        attempts += 1
        child = subprocess.Popen(START)
        try:
            query('/usr/bin/python3', '-I', '-S', '-B', BASE / 'ready.py', timeout=15)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            stop(child)
            pending = None
            continue
        if woke_up():
            stop(child)
            pending = None
            continue
        try:
            check(session)
            confirmed = not woke_up() and current == network()
            if confirmed:
                # Either route may disappear after ready.py while reading
                # the uplink. A local stop can race the route reads too.
                confirmed = tun_routes()
                check(session)
            observed = now()
            confirmed = confirmed and child.poll() is None and not woke_up()
            if confirmed and HOME:
                confirmed = restore_home(session, sharing, current, child, woke_up)
        except (OSError, ValueError, SubprocessError):
            stop(child)
            raise
        if not confirmed:
            stop(child)
            pending = None
            continue
        if HOME:
            sharing = None
        event('recovered_changed' if previous != current else 'recovered')
        starting = False
        outage = False
        print('TUN recovered after uplink change' if previous != current else 'TUN recovered', flush=True)
        previous, pending, healthy = current, None, observed
'''

_MAIN = r'''
if __name__ == '__main__':
    try:
        supervise()
    except (OSError, ValueError, SubprocessError):
        raise SystemExit('TUN recovery unavailable. Check the installed pair and uplink locally.')
'''
