"""Check an exported PROCESS-NAME route for this Python client on Windows loopback."""
from __future__ import annotations

import base64
from contextlib import closing
import ctypes as c
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path, PureWindowsPath
import secrets
import select
import socket
import subprocess
import sys
import tempfile
import time

from . import db, device_policy_review, personal, route_policy, vpn_app_routes, vpn_core, vpn_distribution
from . import vpn_port_windows as win
from .vpn_exits import VpnError


def _identify(children, source, port):
    kernel = c.WinDLL('kernel32.dll', winmode=win._SYSTEM32)
    process_id = kernel.GetProcessId
    process_id.argtypes = [c.c_void_p]
    process_id.restype = win._DWORD
    image = kernel.QueryFullProcessImageNameW
    image.argtypes = [c.c_void_p, win._DWORD, c.c_wchar_p, c.POINTER(win._DWORD)]
    image.restype = c.c_int
    query = c.WinDLL('iphlpapi.dll', winmode=win._SYSTEM32).GetExtendedTcpTable
    query.argtypes = [c.c_void_p, c.POINTER(win._DWORD), c.c_int, win._DWORD, c.c_int, win._DWORD]
    query.restype = win._DWORD

    # Pin original process handles before the table snapshot. Never OpenProcess
    # on an observed PID, even if its image might have a familiar basename.
    allowed = {}
    for child in children:
        handle = int(child._handle)
        if not handle or process_id(handle) != child.pid or child.pid in allowed:
            raise VpnError('unverified_client')
        allowed[child.pid] = (child, handle)
    owners = {}
    for state, addr, raw_port, remote, raw_other, pid, created in win._rows(query, 2, 8, win._TCP4, 8):
        if addr != win._LOOPBACK or remote != win._LOOPBACK:
            continue
        endpoint = int.from_bytes(raw_port, 'big'), int.from_bytes(raw_other, 'big')
        if endpoint not in ((source, port), (port, source)):
            continue
        if state != win._ESTABLISHED or created <= 0 or endpoint in owners:
            raise VpnError('unverified_client')
        owners[endpoint] = pid
    pid = owners.get((source, port))
    if pid not in allowed or owners.get((port, source)) != os.getpid():
        raise VpnError('unverified_client')
    child, handle = allowed[pid]
    path = c.create_unicode_buffer(32768)
    length = win._DWORD(len(path))
    if (child.poll() is not None or not image(handle, 0, path, c.byref(length))
            or not 0 < length.value < len(path) or int(child._handle) != handle
            or process_id(handle) != pid or child.pid != pid):
        raise VpnError('unverified_client')
    return child, PureWindowsPath(path.value)


def _rules(profile, expected):
    with vpn_distribution._read(profile, private=False) as (stream, info):
        if not 0 < info.st_size <= vpn_app_routes._MAX_BYTES:
            raise VpnError('invalid_profile')
        raw = stream.read(info.st_size + 1)
    if len(raw) != info.st_size or hashlib.sha256(raw).hexdigest() != expected.lower():
        raise VpnError('profile_mismatch')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        tag, = device_policy_review._members(doc.pop('proxies'), clash=True)
        rules = doc.pop('rules')
        if (doc != {'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'find-process-mode': 'always'}
                or doc['allow-lan'] is not False or doc['ipv6'] is not False
                or type(rules) is not list or not 3 <= len(rules) <= vpn_app_routes.MAX_APPS + 2):
            raise ValueError
        groups = {'REJECT': [], tag: [], 'DIRECT': []}
        for line in rules[1:-1]:
            kind, app, target = line.split(',')
            if kind != 'PROCESS-NAME':
                raise ValueError
            groups[target].append(app)
        vpn_app_routes.validate_apps(groups[tag], groups['DIRECT'], groups['REJECT'], bool(groups['DIRECT']))
        middle = [f'PROCESS-NAME,{app},{target}' for target, apps in groups.items() for app in apps]
        if rules != ['NETWORK,UDP,REJECT', *middle, 'MATCH,REJECT']:
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError, personal.PersonalError):
        raise VpnError('invalid_profile') from None
    if Path(sys.executable).name.lower() not in {app.lower() for app in groups[tag]}:
        raise VpnError('app_blocked')
    # Never supply the exported server, credentials or a direct route to the test process.
    return tag, [line.removesuffix(',DIRECT') + ',REJECT' if line.endswith(',DIRECT') else line
                 for line in rules]


def _header(stream):
    data = bytearray()
    while len(data) < 8192:
        block = stream.recv(8192 - len(data))
        if not block:
            break
        data.extend(block)
        if data.endswith(b'\r\n\r\n'):
            return data.split(b'\r\n', 1)[0]
    raise VpnError('route_unconfirmed')


def _exchange(child, executable, ports, relay, trap):
    owner = win._Owner(child, ports)
    owner.ports.remove(ports.control_port)  # This probe opens no controller.
    deadline = time.monotonic() + 8
    while not owner.check():
        if time.monotonic() >= deadline:
            raise VpnError('not_owned')
        time.sleep(.05)
    target = f'{win._LOCAL}:{trap.getsockname()[1]}'
    path = '/' + secrets.token_hex(16)
    with closing(HTTPConnection(win._LOCAL, ports.mixed_port, timeout=5)) as client:
        client.connect()
        client.auto_open = False
        peer = win.Peer(client.sock.getsockname()[1], ports.mixed_port)
        if not owner.owns(peer, ports.mixed_port):
            raise VpnError('not_owned')
        token = base64.b64encode(('workbench:' + ports.password).encode()).decode('ascii')
        client.request('GET', f'http://{target}{path}', headers={
            'Host': target, 'Proxy-Authorization': 'Basic ' + token, 'Connection': 'close'})
        ready, _, _ = select.select([relay, trap, client.sock], [], [], 5)
        if ready != [relay]:
            raise VpnError('route_unconfirmed')
        with relay.accept()[0] as upstream:
            upstream.settimeout(5)

            def verify():
                if (not owner.owns(peer, ports.mixed_port)
                        or vpn_app_routes.verified_child(upstream, {child: executable}) != (child, executable.name)):
                    raise VpnError('unverified_client')

            verify()
            if _header(upstream) != f'CONNECT {target} HTTP/1.1'.encode():
                raise VpnError('route_unconfirmed')
            verify()
            upstream.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            if _header(upstream) != f'GET {path} HTTP/1.1'.encode():
                raise VpnError('route_unconfirmed')
            verify()
            marker = secrets.token_bytes(32)
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 32\r\nConnection: close\r\n\r\n' + marker)
        with client.getresponse() as response:
            if response.status != 200 or response.read(33) != marker:
                raise VpnError('route_unconfirmed')
        if select.select([relay, trap], [], [], 0)[0] or child.poll() is not None:
            raise VpnError('route_unconfirmed')


def _probe(executable, tag, rules):
    directory = executable.parent
    env = dict(SystemRoot=str(win.vpn_local_routes._windows_directory().parent),
               HOME=str(directory), TEMP=str(directory), TMP=str(directory))
    with socket.socket() as relay, socket.socket() as trap:
        for listener in (relay, trap):
            listener.bind((win._LOCAL, 0))
            listener.listen(1)
            listener.settimeout(5)
        with vpn_core.reserve_ports() as ports:
            payload = vpn_core._encode({
                'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'find-process-mode': 'always',
                'bind-address': win._LOCAL, 'port': ports.mixed_port, 'log-level': 'silent',
                'authentication': ['workbench:' + ports.password],
                'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
                'proxies': [dict(name=tag, server=win._LOCAL, port=relay.getsockname()[1], type='http', tls=False)],
                'rules': rules,
            }).to_bytes()
        child = subprocess.Popen([executable, '-d', directory, '-f', '-'], cwd=directory, env=env,
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            with child.stdin:
                child.stdin.write(payload)
            _exchange(child, executable, ports, relay, trap)
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)


def check(data, profile, sha256):
    if sys.platform != 'win32' or sys.version_info < (3, 13):
        raise VpnError('check_unavailable')
    from .desktop_updates_install import _pin
    from .update_preflight import Refusal

    if '..' in profile.parts:
        raise VpnError('unsafe_path')
    profile = profile.absolute()
    try:
        with _pin(profile):
            tag, rules = _rules(profile, sha256)
            binary, digest, version = vpn_distribution.resolve_pinned(data)
            with tempfile.TemporaryDirectory(prefix='pwb-app-') as name:
                executable = Path(name) / 'core.exe'
                with vpn_distribution._read(binary) as (source, info), executable.open('xb') as copy:
                    if not 0 < info.st_size <= vpn_core._MAX_BINARY:
                        raise VpnError('binary_mismatch')
                    vpn_distribution._verify(source, info.st_size, digest, 'binary_mismatch', copy)
                with _pin(executable):
                    if db.sha256_file(executable) != digest:
                        raise VpnError('binary_mismatch')
                    _probe(executable, tag, rules)
    except Refusal:
        raise VpnError('unsafe_path') from None
    return dict(ok=True, version=version, rule='PROCESS-NAME', verified_owners=True, direct_requests=0, status=200)


def main(argv=None):
    parser = vpn_distribution._Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args(argv)
    try:
        result = check(args.data, args.profile, args.sha256)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, c.ArgumentError, RuntimeError,
            subprocess.SubprocessError, HTTPException):
        result = dict(ok=False, code='check_unavailable')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
