"""Private, read-only local observations for the macOS personal launch daemon."""
from __future__ import annotations

from contextvars import ContextVar
import ipaddress
import json
import os
import re
import selectors
import subprocess
import sys
import time

_LABEL = 'org.proxyworkbench.personal-tun'
_TARGET = 'system/' + _LABEL
_DIRECTORY = '/Library/PrivilegedHelperTools/ProxyWorkbench/'
_HELPER = _DIRECTORY + 'vpn-helper'
_ENV = {'LC_ALL': 'C', 'PATH': '/usr/bin:/bin:/usr/sbin:/sbin'}
_LIMIT = 65536
# Desktop observations alone share a cancellable budget across system tools.
_watch = ContextVar("macos_watch", default=None)


def _read(*command):
    """Bound the combined output while reading, including diagnostics on failures."""
    check = _watch.get()
    if check:
        check()
    data = bytearray()
    deadline = time.monotonic() + (15 if command[:1] == ('/usr/bin/codesign',) else 2)
    try:
        with subprocess.Popen(command, env=_ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as child:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ)
                    while len(data) <= _LIMIT:
                        left = deadline - time.monotonic()
                        if check:
                            check()
                        if left <= 0:
                            break
                        if not selector.select(min(left, 0.2) if check else left):
                            if not check:
                                break
                            continue
                        block = os.read(child.stdout.fileno(), _LIMIT + 1 - len(data))
                        if not block:
                            while True:
                                if check:
                                    check()
                                remaining = deadline - time.monotonic()
                                if remaining <= 0:
                                    return None, ''
                                try:
                                    code = child.wait(timeout=min(remaining, 0.2) if check else remaining)
                                    return code, data.decode('utf-8')
                                except subprocess.TimeoutExpired:
                                    if not check:
                                        raise
                        data.extend(block)
            finally:
                if child.poll() is None:
                    child.kill()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        pass
    return None, ''


def _job(*, installed=False):
    code, text = _read('/bin/launchctl', 'print', _TARGET)
    if code != 0:
        if text.strip().split('\n')[-1] == f'Could not find service "{_LABEL}" in domain for system':
            return 'missing', None
        return 'unknown', None
    lines = text.splitlines()
    if len(lines) < 3 or lines[0] != _TARGET + ' = {' or lines[-1] != '}':
        return 'unknown', None
    # Only use immediate fields. Coalitions and environment blocks can repeat
    # names such as "state", and cannot supply missing launchd properties.
    indent = re.match(r'[ \t]+', lines[1])
    if not indent:
        return 'unknown', None
    prefix = indent[0]
    fields = {}
    args = []
    in_args = False
    for line in lines[1:-1]:
        if not in_args and not line.strip():
            continue
        if not line.startswith(prefix):
            return 'unknown', None
        row = line[len(prefix):]
        if in_args:
            if row == '}':
                in_args = False
            elif row.startswith(prefix):
                args.append(row[len(prefix):])
            else:
                return 'unknown', None
        elif not row[0].isspace():
            key, _, value = row.partition(' = ')
            if key in ('state', 'program', 'arguments', 'pid', 'runs', 'path', 'type'):
                if key in fields:
                    return 'unknown', None
                fields[key] = value
                in_args = key == 'arguments' and value == '{'
    if in_args or not {'state', 'program', 'arguments'} <= fields.keys():
        return 'unknown', None
    if fields['program'] != _HELPER or args != [_HELPER, 'macos-service']:
        return 'unexpected', None
    if installed and (fields.get('path') != '/Library/LaunchDaemons/' + _LABEL + '.plist'
                      or fields.get('type') != 'LaunchDaemon'
                      or not re.fullmatch('0|[1-9][0-9]{0,9}', fields.get('runs', ''))
                      or int(fields['runs']) > 0xffffffff):
        return 'unexpected', None
    if fields['state'] in ('not running', 'exited', 'waiting'):
        if installed:
            if 'pid' in fields or fields['state'] == 'waiting':
                return 'transition', None
            return 'stopped', (None, fields['runs'])
        return 'stopped', None
    if fields['state'] in ('spawn scheduled', 'spawning', 'starting', 'terminating'):
        return 'transition', None
    pid = fields.get('pid', '')
    runs = fields.get('runs', '')
    if (fields['state'] != 'running' or not re.fullmatch('[1-9][0-9]{0,4}', pid) or pid == '1'
            or (runs and not re.fullmatch('[1-9][0-9]{0,9}', runs))):
        return 'unknown', None
    return 'running', (pid, runs)


def _core(pid):
    # The helper execs mihomo in place. Inspect only that PID, without arguments.
    code, text = _read('/bin/ps', '-ww', '-p', pid, '-o', 'pid=,uid=,lstart=,comm=')
    if code != 0 or len(text.splitlines()) != 1:
        return 'unknown', None
    row = text.split(maxsplit=7)
    if len(row) != 8 or row[0] != pid or not re.fullmatch(
            r'[A-Z][a-z]{2} [A-Z][a-z]{2} [0-9]{1,2} [0-9]{2}:[0-9]{2}:[0-9]{2} [0-9]{4}', ' '.join(row[2:7])):
        return 'unknown', None
    if row[1] != '0' or row[7].rstrip('\n') != _DIRECTORY + 'mihomo':
        return 'unexpected', None
    return 'matched', row[2:7]


def _route(family, destination):
    code, text = _read('/sbin/route', '-n', 'get', family, destination)
    if code != 0:
        if text.strip() in ('route: writing to routing socket: not in table',
                             'route: message indicates error: No route to host',
                             'route: message indicates error: Network is unreachable'):
            return 'no_route', None
        return 'unknown', None
    fields = {}
    for line in text.splitlines():
        key, _, value = line.strip().partition(':')
        if key in ('route to', 'interface', 'flags'):
            if key in fields:
                return 'unknown', None
            fields[key] = value.strip()
    interface = fields.get('interface', '')
    flags = fields.get('flags', '')
    if (fields.get('route to') != destination or not re.fullmatch('[A-Za-z0-9_.-]{1,15}', interface)
            or not re.fullmatch('<[A-Z0-9_]+(?:,[A-Z0-9_]+)*>', flags)):
        return 'unknown', None
    options = set(flags[1:-1].split(','))
    if 'UP' not in options or options & {'REJECT', 'BLACKHOLE'}:
        return 'blocked', interface
    if not re.fullmatch(r'utun(?:0|[1-9][0-9]{0,9})', interface):
        return 'other', interface
    return 'utun', interface


def _dns(shared):
    """Read the first general resolver entry without querying a name."""
    code, text = _read('/usr/sbin/scutil', '--dns')
    if code != 0:
        return 'unknown'
    if text.strip() == 'No DNS configuration available':
        return 'no_server'
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines[:2] != ['DNS configuration', 'resolver #1']:
        return 'unknown'
    values = {}
    for line in lines[2:]:
        if line.startswith(('resolver #', 'DNS configuration')):
            break
        key, _, value = line.partition(':')
        key = key.strip()
        if key in ('if_index', 'nameserver[0]'):
            if key in values:
                return 'unknown'
            values[key] = value.strip()
    if 'nameserver[0]' not in values:
        return 'no_server'
    try:
        ipaddress.ip_address(values['nameserver[0]'])
    except ValueError:
        return 'unknown'
    if 'if_index' not in values:
        return 'unscoped'
    index = re.fullmatch(r'[1-9][0-9]* \(([A-Za-z0-9_.-]{1,15})\)', values['if_index'])
    if not index:
        return 'unknown'
    if not shared:
        return 'scoped'
    return 'same_utun' if index[1] == shared else 'other'


def _snapshot(*, evidence=None):
    installed = evidence is not None
    service, job = _job(installed=installed)
    core, start = _core(job[0]) if job and job[0] else ('not_checked', None)
    ipv4, link4 = _route('-inet', '192.0.2.1')
    ipv6, link6 = _route('-inet6', '2001:db8::1')
    shared = link4 if ipv4 == ipv6 == 'utun' and link4 == link6 else None
    dns = _dns(shared)
    if installed:
        # Keep identifiers local. Even identical public reports can describe
        # different launches, processes or interfaces.
        evidence.update(job=job, start=start, links=(link4, link6))
    if job:
        service, current = _job(installed=installed)
        if current != job:
            if current:
                service = 'changed'
            core = 'not_checked'
        elif start:
            core, latest = _core(job[0])
            if latest and latest != start:
                core = 'changed'
    if 'unknown' in (service, core, ipv4, ipv6):
        code, hint = 2, 'check_local_tools'
    elif service in ('changed', 'transition') or core == 'changed':
        code, hint = 1, 'retry_after_transition'
    elif service != 'running' or core != 'matched':
        code, hint = 1, 'review_installation'
    elif not shared:
        code, hint = 1, 'review_both_routes'
    else:
        code, hint = 0, 'verify_ownership_and_traffic_separately'
    return code, {
        'local_checks_match': code == 0, 'service': service, 'core': core,
        'ipv4': ipv4, 'ipv6': ipv6, 'shared_utun': bool(shared), 'dns': dns,
        'ownership_verified': False, 'protection_verified': False, 'hint': hint,
    }


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (['--help'], ['-h']):
        print('usage: proxy-workbench vpn-policy macos-status\n'
              'Check the local macOS launch daemon, process and routes as an ordinary user.\n'
              'An IPv6 route to a utun does not show whether the profile allows IPv6 TCP.\n'
              'Interface ownership, DNS operation and traffic protection remain unverified.\n'
              'Use macos-status installed --help for the signed administrator handoff.')
        return 0
    if args[:1] == ['installed']:
        from . import control as vpn_macos_control
        return vpn_macos_control.main(args[1:])
    if args:
        error = 'invalid_arguments'
    elif sys.platform != 'darwin':
        error = 'unsupported_platform'
    elif os.geteuid() == 0 or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
        error = 'ordinary_user_required'
    else:
        code, report = _snapshot()
        print(json.dumps(report))
        return code
    print(json.dumps({'error': error}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
