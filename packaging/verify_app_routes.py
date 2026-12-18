"""Opt-in offline acceptance of app profiles with the pinned Mihomo releases."""
import argparse
from contextlib import ExitStack, closing, contextmanager
import gzip
import hashlib
from http.client import HTTPConnection, HTTPException, HTTPResponse
import io
import json
import os
from pathlib import Path
import secrets
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench import vpn_app_routes, vpn_app_routes_macos, vpn_core, vpn_distribution
from proxy_workbench.vpn_controller import Peer
from proxy_workbench.vpn_exits import Source, VpnError, parse_exit
from tests.offline_guard import offline_network
from vpn_core_lab import PROFILE, _stop, owns
from vpn_relay_fixture import HOST, _auth, local_relays


def _profile(scheme='http', credentials=False):
    owner = parse_exit(f'{scheme}://fixture:test-only@127.0.0.1:19881', source=Source.OWNER_APPROVED)
    profile = vpn_app_routes.render(
        [owner], ['busybox-exit', 'Example App', 'test_tool++'], blocked_apps=['busybox-blocked'],
        direct_apps=['busybox-direct'], confirm_direct=True,
        include_credentials=credentials, confirm=credentials)
    return profile.to_bytes(), 'exit-' + owner.id


def _check_profile(directory, raw):
    env = {key: str(directory) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
    binary, _, version = vpn_distribution.resolve_pinned(directory / 'data')
    command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', PROFILE,
               binary, '-t', '-d', directory, '-f', '-']
    check = subprocess.run(command, input=raw, env=env, cwd=directory, timeout=15, umask=0o077,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if check.returncode:
        raise VpnError('preflight_failed')
    return version


def _preflight(directory, archive):
    vpn_distribution.install(directory / 'data', archive=archive)
    count = 0
    for scheme in ('http', 'https', 'socks5', 'socks5h'):
        for credentials in (False, True):
            raw, _ = _profile(scheme, credentials)
            version = _check_profile(directory, raw)
            count += 1
    return dict(version=version, macos_profiles_checked=count)


def _macos_app():
    # A framework Python launcher can exec Python.app, so sys.executable
    # (even resolved) is not necessarily the program opening the socket.
    import ctypes

    path = ctypes.create_string_buffer(4096)
    size = ctypes.c_uint32(len(path))
    if ctypes.CDLL(None)._NSGetExecutablePath(path, ctypes.byref(size)):
        raise VpnError('unknown_lab_executable')
    return Path(path.value.decode()).resolve().name


@contextmanager
def _macos_connection(child, ports):
    with closing(HTTPConnection(HOST, ports.mixed_port, timeout=5)) as client:
        deadline = time.monotonic() + 8
        while True:
            if child.poll() is not None:
                raise VpnError('core_exited')
            try:
                client.connect()
                break
            except ConnectionRefusedError:
                if time.monotonic() >= deadline:
                    raise VpnError('core_unavailable') from None
                time.sleep(.04)
        if not owns(child, Peer(client.sock.getsockname()[1], ports.mixed_port)):
            raise VpnError('unverified_inbound')
        client.auto_open = False
        yield client


def _macos_request(child, ports, target):
    with _macos_connection(child, ports) as client:
        client.request('GET', f'http://{target}/fixture', headers={
            'Host': target, 'Connection': 'close', 'Proxy-Authorization': _auth('workbench', ports.password)})
        with client.getresponse() as response:
            return response.status, response.read(512)


def _macos_verdict(log, relays, app, reply):
    if any(s.invalid or s.seen or s.tunnel for s in (relays.trap, relays.second)) or relays.first.invalid:
        raise VpnError('unexpected_fixture_traffic')
    verdicts = [line for line in log.splitlines() if b'[TCP]' in line]
    prefix = f'--> {relays.target} match '
    expected = f'{prefix}ProcessName({app}) using exit-{relays.exits[0].id}"'.encode()
    if len(verdicts) == 1:
        if (verdicts[0].endswith(expected) and b'[Process] find process error' not in log
                and relays.first.seen == 1 and reply == (200, relays.first.marker)):
            return dict(ok=True, macos_process=dict(rule='PROCESS-NAME', status=200))
        if (verdicts[0].endswith(f'{prefix}Match using REJECT"'.encode()) and reply[0] == 502
                and not relays.first.seen and not relays.first.tunnel):
            missing = b'[Process] find process error for 127.0.0.1: process not found"' in log
            return dict(ok=False, code='macos_process_not_found' if missing else 'macos_process_unmatched',
                        macos_process=dict(rule='MATCH,REJECT', status=502))
    raise VpnError('macos_process_check_failed')


@contextmanager
def _macos_core(directory, log, runtime, exit_port):
    # The sandbox can reach only the non-forwarding exit. The target
    # address is a separate local trap and never an allowed destination.
    restrictions = PROFILE + f'(allow network-outbound (remote ip "localhost:{exit_port}"))\n'
    binary, _, _ = vpn_distribution.resolve_pinned(directory / 'data')
    command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', restrictions,
               binary, '-d', directory, '-f', '-']
    env = {key: str(directory) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
    child = subprocess.Popen(command, env=env, cwd=directory, umask=0o077, stdin=subprocess.PIPE,
                             stdout=log, stderr=log)
    try:
        with child.stdin:
            child.stdin.write(json.dumps(runtime).encode())
        yield child
        if child.poll() is not None:
            raise VpnError('core_exited')
    finally:
        _stop(child)


def _native_runtime(raw, ports):
    runtime = json.loads(raw)
    runtime.update({'port': ports.mixed_port, 'bind-address': HOST, 'log-level': 'debug',
                    'authentication': ['workbench:' + ports.password], 'tun': {'enable': False},
                    'dns': {'enable': False}, 'geo-auto-update': False})
    return runtime


def _macos_process(directory):
    app = _macos_app()
    with local_relays(True) as relays, tempfile.TemporaryFile(dir=directory) as log:
        profile = vpn_app_routes.render(relays.exits[:1], [app], include_credentials=True, confirm=True)
        with vpn_core.reserve_ports() as ports:
            runtime = _native_runtime(profile.to_bytes(), ports)
        with _macos_core(directory, log, runtime, relays.first.server_port) as child:
            reply = _macos_request(child, ports, relays.target)
        log.seek(0)
        return _macos_verdict(log.read(), relays, app, reply)


def _native_request(directory, core, ports, target, app):
    # Connect directly. A Python relay would turn *both* requests into
    # connections owned by Python. Send the one-use credential via stdin.
    port = ports.mixed_port
    until = time.monotonic() + 8
    while not vpn_app_routes_macos._owns(core.pid, port):
        if core.poll() is not None or time.monotonic() >= until:
            raise VpnError('core_unavailable')
        time.sleep(.04)
    if core.poll() is not None:
        raise VpnError('core_exited')
    with socket.socket() as reserve:
        reserve.bind((HOST, 0))
        source = reserve.getsockname()[1]
    auth = _auth('workbench', ports.password)
    if app == 'curl':
        args = ['/usr/bin/curl', '--disable', '--silent', '--include', '--http1.1', '--max-time', '7',
                '--interface', HOST, '--local-port', str(source), '--header', 'Connection: close',
                '--header', 'Proxy-Connection:',
                '--proxy', f'http://{HOST}:{port}', '--config', '-', f'http://{target}/fixture']
        data = f'proxy-header = "Proxy-Authorization: {auth}"\n'.encode()
    else:
        args = ['/usr/bin/nc', '-n', '-w', '7', '-s', HOST, '-p', str(source), HOST, str(port)]
        data = (f'GET http://{target}/fixture HTTP/1.1\r\nHost: {target}\r\nConnection: close\r\n'
                f'Proxy-Authorization: {auth}\r\n\r\n').encode()
    sandbox = vpn_app_routes_macos._CLIENT_SANDBOX.format(port=port)
    sandbox += f'(allow network-bind (local ip "localhost:{source}"))\n'
    command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', sandbox, *args]
    with ExitStack() as stack:
        child = subprocess.Popen(command, cwd=directory, env={'HOME': str(directory), 'TMPDIR': str(directory)},
                                 umask=0o077, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        stack.callback(child.stdin.close)
        stack.callback(child.stdout.close)
        stack.callback(_stop, child)
        child.stdin.write(data)
        child.stdin.flush()
        # curl needs EOF on its config. nc needs stdin open until the reply.
        if app == 'curl':
            child.stdin.close()
        if child.wait(timeout=9):
            raise VpnError('client_failed')
        payload = child.stdout.read(4097)
        if len(payload) > 4096:
            raise VpnError('unexpected_core_response')
        return source, payload


def _native_verdict(log, relays, allowed, blocked, requests):
    if any(s.invalid or s.seen or s.tunnel for s in (relays.trap, relays.second)) or relays.first.invalid:
        raise VpnError('unexpected_fixture_traffic')
    verdicts = [line for line in log.splitlines() if b'[TCP]' in line]
    if len(verdicts) != 2 or set(requests) != {allowed, blocked}:
        raise VpnError('native_check_failed')
    results = {}
    for app, line in zip((allowed, blocked), verdicts, strict=True):
        source, payload = requests[app]
        prefix = f'[TCP] {HOST}:{source}'
        via = 'exit-' + relays.exits[0].id if app == allowed else 'REJECT'
        match = f'{prefix}({app}) --> {relays.target} match ProcessName({app}) using {via}"'
        reject = f'{prefix} --> {relays.target} match Match using REJECT"'
        if line.endswith(match.encode()):
            if app == allowed:
                if (not payload.startswith(b'HTTP/1.1 200 ') or payload.partition(b'\r\n\r\n')[2] != relays.first.marker
                        or relays.first.seen != 1):
                    raise VpnError('native_delivery_failed')
                results[app] = dict(rule='PROCESS-NAME', status=200)
                continue
            rule = 'PROCESS-NAME'
        elif line.endswith(reject.encode()):
            rule = 'MATCH'
        else:
            raise VpnError('native_rule_mismatch')
        if not payload.startswith(b'HTTP/1.1 502 ') or relays.first.marker in payload:
            raise VpnError('native_rejection_failed')
        if app == allowed and (relays.first.seen or relays.first.tunnel):
            raise VpnError('unexpected_fixture_traffic')
        results[app] = dict(rule=rule, status=502)
    errors = log.count(b'[Process] find process error')
    missing = log.count(b'[Process] find process error for 127.0.0.1: process not found"')
    if errors != missing or missing != sum(row['rule'] == 'MATCH' for row in results.values()):
        raise VpnError('native_lookup_inconsistent')
    return dict(allowed=allowed, blocked=blocked, results=results, missing=missing, exit_requests=relays.first.seen,
                direct_requests=0)


def _macos_native(directory):
    if os.geteuid() == 0:
        raise VpnError('macos_user_required')
    checks = []
    for allowed, blocked in (('curl', 'nc'), ('nc', 'curl')):
        with local_relays(True) as relays, tempfile.TemporaryFile(dir=directory) as log:
            profile = vpn_app_routes.render(relays.exits[:1], [allowed], blocked_apps=[blocked],
                                            include_credentials=True, confirm=True)
            raw = profile.to_bytes()
            _check_profile(directory, raw)
            with vpn_core.reserve_ports() as ports:
                runtime = _native_runtime(raw, ports)
            with _macos_core(directory, log, runtime, relays.first.server_port) as core:
                requests = {app: _native_request(directory, core, ports, relays.target, app)
                            for app in (allowed, blocked)}
            log.seek(0)
            checks.append(_native_verdict(log.read(), relays, allowed, blocked, requests))
    return checks


def _macos_auto(directory):
    """Same uid, listener and request. Only the launcher's own socket may pass."""
    app = _macos_app()
    with local_relays(True) as relays, socket.socket() as listener, ExitStack() as stack:
        listener.bind((HOST, 0))
        listener.listen(2)
        listener.settimeout(8)
        port = listener.getsockname()[1]
        request = f'GET /fixture HTTP/1.1\r\nHost: {relays.target}\r\nConnection: close\r\n\r\n'.encode()
        sandbox = vpn_app_routes_macos._CLIENT_SANDBOX.format(port=port)
        executable = Path('/usr/bin/nc')
        child = subprocess.Popen(['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', sandbox,
                                  executable, '-n', '-w', '20', HOST, str(port)], cwd=directory, umask=0o077,
                                 env={'HOME': str(directory), 'TMPDIR': str(directory)},
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        stack.callback(child.stdin.close)
        stack.callback(child.stdout.close)
        stack.callback(_stop, child)
        child.stdin.write(request)
        child.stdin.flush()

        def route(client):
            return vpn_app_routes_macos.route_application(
                directory / 'data', relays.exits[0], client, [app], HOST, relays.trap.server_port,
                children={child: executable}, blocked_apps=['nc'], include_credentials=True, confirm=True)

        with listener.accept()[0] as blocked, socket.create_connection((HOST, port), timeout=8) as own:
            own.sendall(request)
            try:
                route(blocked)
            except VpnError as exc:
                if exc.code != 'app_blocked':
                    raise
            else:
                raise VpnError('unexpected_client_access')
            if relays.first.tunnel or relays.first.seen:
                raise VpnError('unexpected_fixture_traffic')
            with listener.accept()[0] as accepted:
                name = route(accepted)
            with HTTPResponse(own) as response:
                response.begin()
                reply = response.status, response.read(512)
        if (name != app or reply != (200, relays.first.marker) or relays.first.invalid
                or not relays.first.tunnel or relays.first.seen != 1
                or any(s.invalid or s.seen or s.tunnel for s in (relays.trap, relays.second))):
            raise VpnError('macos_auto_check_failed')
        return dict(status=200, verified_owners=True, blocked='nc', direct_requests=0)


@contextmanager
def _child_pair(directory, target, request, *, tunnel=False):
    with socket.socket() as listener, ExitStack() as stack:
        listener.bind((HOST, 0))
        listener.listen(2)
        listener.settimeout(8)
        port = listener.getsockname()[1]
        profile = vpn_app_routes_macos._CLIENT_SANDBOX.format(port=port)
        children = {}
        route = ['--connect-to', f'::{HOST}:{port}'] if tunnel else ['--proxy', f'http://{HOST}:{port}']
        for executable, args in (
            (Path('/usr/bin/nc'), ['-n', '-w', '15', HOST, str(port)]),
            (Path('/usr/bin/curl'), ['--disable', '--silent', '--include', '--http1.1', '--max-time', '15',
                                     '--header', 'Accept:', '--header', 'User-Agent:', '--header', 'Connection: close',
                                     '--header', 'Proxy-Connection:', *route,
                                     f'http://{target}/fixture']),
        ):
            child = subprocess.Popen(['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory),
                                      '-p', profile, executable, *args], cwd=directory, umask=0o077,
                                     env={'HOME': str(directory), 'TMPDIR': str(directory)},
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            stack.callback(child.stdin.close)
            stack.callback(child.stdout.close)
            stack.callback(_stop, child)
            children[child] = executable
            if executable.name == 'nc':
                child.stdin.write(request)
                child.stdin.flush()

        yield listener, children


def _child_requests(directory, core, ports, target):
    # Both programs send the same bytes to one port. Neither gets a password.
    head = (f'GET http://{target}/fixture HTTP/1.1\r\nHost: {target}\r\n'
            'Connection: close\r\n').encode()
    request = head + b'\r\n'
    results = {}
    with _child_pair(directory, target, request) as (listener, children):
        while children:
            with listener.accept()[0] as client:
                client.settimeout(5)
                child, app = vpn_app_routes.verified_child(client, children)
                with client.makefile('rb') as stream:
                    received = stream.read(len(request))
                if received != request:
                    raise VpnError('unexpected_client_request')
                # Only forward this exact fixture request after confirming both
                # socket owners. Credentials stay on the private core connection.
                with _macos_connection(core, ports) as proxy:
                    if vpn_app_routes.verified_child(client, children) != (child, app):
                        raise VpnError('unverified_client')
                    auth = _auth(app, ports.password)
                    proxy.sock.sendall(head + f'Proxy-Authorization: {auth}\r\n\r\n'.encode())
                    with proxy.sock.makefile('rb') as response:
                        payload = response.read(4097)
                    if len(payload) > 4096:
                        raise VpnError('unexpected_core_response')
                    client.sendall(payload)
            if child.wait(timeout=3):
                raise VpnError('client_failed')
            results[app] = child.stdout.read(4096)
            del children[child]
    return results


def _exercise_export(directory, relays, profile, digest, allowed, other):
    request = f'GET /fixture HTTP/1.1\r\nHost: {relays.target}\r\nConnection: close\r\n\r\n'.encode()
    results = {}
    with _child_pair(directory, relays.target, request, tunnel=True) as (listener, children):
        while children:
            with listener.accept()[0] as client:
                child, app = vpn_app_routes.verified_child(client, children)
                try:
                    name = vpn_app_routes_macos.route_export(
                        directory / 'data', relays.exits[0], client, children, profile,
                        HOST, relays.trap.server_port, sha256=digest, include_credentials=True, confirm=True)
                except VpnError as exc:
                    if exc.code != 'app_blocked' or app != other:
                        raise
                    results[app] = 'app_blocked'
                else:
                    if name != app or app != allowed:
                        raise VpnError('unexpected_client_access')
                    results[app] = 200
            status = child.wait(timeout=4)
            response = child.stdout.read(4097)
            if app == allowed:
                if (status or not response.startswith(b'HTTP/1.1 200 ')
                        or response.partition(b'\r\n\r\n')[2] != relays.first.marker):
                    raise VpnError('macos_delivery_failed')
            elif response:
                raise VpnError('unexpected_client_access')
            del children[child]
    if (results != {allowed: 200, other: 'app_blocked'} or not relays.first.tunnel
            or relays.first.seen != 1 or relays.first.invalid
            or any(s.invalid or s.seen or s.tunnel for s in (relays.trap, relays.second))):
        raise VpnError('unexpected_fixture_traffic')
    return results


def _macos_export(directory):
    if os.geteuid() == 0:
        raise VpnError('macos_user_required')
    checks = []
    for allowed, other, blocked in (('curl', 'nc', True), ('nc', 'curl', False)):
        with local_relays(True) as relays, tempfile.TemporaryDirectory(dir=directory) as home:
            raw = vpn_app_routes.render(relays.exits[:1], [allowed], blocked_apps=[other] if blocked else []).to_bytes()
            _check_profile(directory, raw)
            profile = Path(home) / 'workbench-apps.yaml'
            profile.touch(mode=0o600)
            profile.write_bytes(raw)
            checks.append(_exercise_export(directory, relays, profile, hashlib.sha256(raw).hexdigest(), allowed, other))
    return dict(checks=checks, verified_owners=True, direct_requests=0, core_rule='SRC-PORT')


def _macos_children(directory):
    if os.geteuid() == 0:
        raise VpnError('macos_user_required')
    checks = []
    for allowed, other, blocked in (('curl', 'nc', True), ('nc', 'curl', False)):
        with local_relays(True) as relays, tempfile.TemporaryFile(dir=directory) as log:
            owner = relays.exits[0]
            profile = vpn_app_routes.render([owner], [allowed], blocked_apps=[other] if blocked else [],
                                            include_credentials=True, confirm=True)
            runtime = json.loads(profile.to_bytes())
            with vpn_core.reserve_ports() as ports:
                runtime.update({'port': ports.mixed_port, 'bind-address': HOST, 'log-level': 'info',
                                'authentication': [app + ':' + ports.password for app in ('curl', 'nc')],
                                'find-process-mode': 'off', 'tun': {'enable': False},
                                'dns': {'enable': False}, 'geo-auto-update': False,
                                'rules': [r.replace('PROCESS-NAME,', 'IN-USER,', 1) for r in runtime['rules']]})
            with _macos_core(directory, log, runtime, relays.first.server_port) as core:
                results = _child_requests(directory, core, ports, relays.target)
            log.seek(0)
            verdicts = [line.rstrip() for line in log if b'[TCP]' in line]
            matches = {allowed: f'InUser({allowed}) using exit-{owner.id}',
                       other: f'InUser({other}) using REJECT' if blocked else 'Match using REJECT'}
            if (len(verdicts) != 2 or results.keys() != matches.keys()
                    or any(not line.endswith(f'--> {relays.target} match {matches[app]}"'.encode())
                           for app, line in zip(results, verdicts))
                    or not results[allowed].startswith(b'HTTP/1.1 200 ')
                    or results[allowed].partition(b'\r\n\r\n')[2] != relays.first.marker
                    or not results[other].startswith(b'HTTP/1.1 502 ') or relays.first.marker in results[other]
                    or relays.first.seen != 1 or relays.first.invalid
                    or any(s.invalid or s.seen or s.tunnel for s in (relays.trap, relays.second))):
                raise VpnError('macos_children_check_failed')
            checks.append({allowed: 200, other: 502, 'rejected_by': 'IN-USER' if blocked else 'MATCH'})
    return dict(rule='IN-USER', checks=checks, verified_owners=True, direct_requests=0)


def _macos_bound(directory):
    with local_relays(True) as relays, tempfile.TemporaryFile(dir=directory) as log:
        owner = relays.exits[0]
        with vpn_app_routes_macos._bound(directory / 'data', owner, _macos_app(), True, True, log=log) as session:
            sock, ports, child = session
            source = sock.getsockname()[1]
            # Even with the fresh password, an unbound second connection must fail.
            rejected = _macos_request(child, ports, relays.target)
            if rejected[0] != 502 or relays.first.tunnel or relays.first.seen:
                raise VpnError('unbound_access')
            with vpn_app_routes_macos._tunnel(sock, ports, HOST, relays.trap.server_port) as stream:
                stream.sendall(f'GET /fixture HTTP/1.1\r\nHost: {relays.target}\r\nConnection: close\r\n\r\n'.encode())
                with HTTPResponse(stream) as response:
                    response.begin()
                    reply = response.status, response.read(512)
        log.seek(0)
        verdicts = [line for line in log if b'[TCP]' in line]
        prefix = f'--> {relays.target} match '
        if (len(verdicts) != 2 or not verdicts[0].rstrip().endswith(f'{prefix}Match using REJECT"'.encode())
                or not verdicts[1].rstrip().endswith(f'{prefix}SrcPort({source}) using exit-{owner.id}"'.encode())
                or reply != (200, relays.first.marker) or relays.first.invalid or relays.first.seen != 1
                or not relays.first.tunnel or any(s.invalid or s.seen or s.tunnel for s in (relays.trap, relays.second))):
            raise VpnError('macos_bound_check_failed')
        return dict(rule='SRC-PORT', status=200, unbound_status=502, verified_owners=True)


# PID 1 only in a NIC-less disposable guest. All four clients run copies of
# the same nc applet. Check both the per-request rule and the actual reply.
_INIT = br'''#!/bin/sh
[ "$$" = 1 ] && [ -x /run/pwb/core ] || exit 64
export PATH=/usr/bin:/usr/sbin:/bin:/sbin HOME=/run/pwb LC_ALL=C
umask 077
cd /run/pwb || exit 1
/bin/busybox --install -s >/dev/null 2>&1
fail() { echo "APP-FAILED $1"; poweroff -f; exit 1; }
mount -t proc proc /proc && mount -t sysfs sys /sys && mount -t devtmpfs dev /dev || fail mounts
[ "$(ls /sys/class/net)" = lo ] && ip link set lo up || fail isolation
modprobe loop && modprobe squashfs && mkdir /mod && mount -t squashfs -o ro,loop modloop /mod || fail modules
for module in inet_diag tcp_diag; do
    [ -d "/sys/module/$module" ] || insmod /mod/modules/"$(uname -r)"/kernel/net/ipv4/"$module".ko* || fail diag
done
./core -t -d "$HOME" -f profile.json >private.log 2>&1 || fail preflight
./core -d "$HOME" -f runtime.json >private.log 2>&1 &
pid=$!
reply() {
    cr=$(printf '\r')
    while IFS= read -r line; do
        [ "$line" = "$cr" ] || continue
        if [ "$1" = P ]; then
            printf 'HTTP/1.1 200 Connection established\r\n\r\n'
            while IFS= read -r line; do [ "$line" != "$cr" ] || break; done
        fi
        printf 'HTTP/1.1 200 OK\r\nContent-Length: 1\r\nConnection: close\r\n\r\n%s' "$1"
        return
    done
}
serve() {
    mkfifo "$1" || fail fifo
    nc -n -l -w 20 -s 127.0.0.1 -p "$2" <"$1" | reply "$1" >"$1"
}
serve P 19881 &
proxy=$!
serve D 19882 &
direct=$!
for i in $(seq 1 200); do
    [ "$(grep -Ec ' 0100007F:4DA[89A] +00000000:0000 +0A ' /proc/net/tcp)" = 3 ] && break
    [ "$i" -lt 200 ] || fail listeners
    sleep .05
done
printf 'GET http://127.0.0.1:19882/fixture HTTP/1.1\r\nHost: 127.0.0.1:19882\r\nConnection: close\r\n\r\n' >request
check() {
    cp /bin/busybox "./busybox-$1" || fail copy
    first=$(wc -l <private.log)
    # Keep stdin open during the lookup. A half-closed socket may lose its owner.
    (cat request; sleep 1) | timeout 6 "./busybox-$1" nc -n -w 3 127.0.0.1 19880 >response || fail "client-$1"
    tail -n "+$((first+1))" private.log | grep -F '[TCP]' >verdict
    [ "$(wc -l <verdict)" = 1 ] && grep -Fq -- "--> 127.0.0.1:19882 match $2\"" verdict || fail "rule-$1"
    if [ "$3" = reject ]; then
        grep -q '^HTTP/1.1 502 ' response || fail reject
    else
        grep -q '^HTTP/1.1 200 ' response && [ "$(tail -c1 response)" = "$3" ] || fail delivery
    fi
    echo "APP-RESULT $1 $3"
}
check blocked 'ProcessName(busybox-blocked) using REJECT' reject
check unknown 'Match using REJECT' reject
check exit "ProcessName(busybox-exit) using $(cat tag)" P
check direct 'ProcessName(busybox-direct) using DIRECT' D
wait "$proxy" && wait "$direct" || fail responders
kill "$pid" && wait "$pid" || fail cleanup
[ "$(ls /sys/class/net)" = lo ] || fail network
echo "VERIFIED $(cat nonce)"
poweroff -f
'''


def _guest_files():
    raw, tag = _profile()
    runtime = json.loads(raw)
    runtime.update({'port': 19880, 'bind-address': '127.0.0.1', 'log-level': 'info',
                    'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False})
    return {'run/pwb/profile.json': raw, 'run/pwb/runtime.json': json.dumps(runtime).encode(),
            'run/pwb/tag': tag.encode()}


def _verify_receipt(result, nonce):
    lines = [line for line in result.stdout.splitlines() if line.startswith((b'APP-', b'VERIFIED '))]
    if result.returncode or lines != [
        b'APP-RESULT blocked reject', b'APP-RESULT unknown reject', b'APP-RESULT exit P',
        b'APP-RESULT direct D', b'VERIFIED ' + nonce,
    ]:
        raise VpnError('guest_check_failed')


def _guest(directory, boot, archive):
    from vm_lab import prepare

    kernel, base, modules = [prepare.local(boot / n, prepare.PINS[n])
                             for n in ('vmlinuz-virt', 'initramfs-virt', 'modloop-virt')]
    start, size = struct.unpack_from('<II', kernel, 8)
    image = prepare.verified(gzip.decompress(kernel[start:start + size]), prepare.PINS['Image'])
    pin = next(iter(vpn_distribution._pins('linux-arm64').values()))
    with vpn_distribution._local_archive(archive, pin) as packed, io.BytesIO() as unpacked:
        vpn_distribution._unpack(packed, pin, unpacked)
        core = unpacked.getvalue()
    nonce = secrets.token_hex(16).encode()
    files = {**_guest_files(), 'init': _INIT, 'run/pwb/core': core, 'run/pwb/modloop': modules,
             'run/pwb/nonce': nonce}
    (directory / 'Image').write_bytes(image)
    (directory / 'tests.cpio.gz').write_bytes(prepare.build(base, files))
    launcher = directory / 'IsolatedLinux'
    subprocess.run(['/bin/sh', prepare.HERE / 'build.sh', launcher], check=True, timeout=300,
                   stdin=subprocess.DEVNULL, capture_output=True)
    result = subprocess.run([launcher, '--kernel', directory / 'Image', '--initramfs',
                             directory / 'tests.cpio.gz', '--timeout', '45'],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=55)
    _verify_receipt(result, nonce)
    return dict(platform='linux-arm64', network='loopback', tun=False, dns=False,
                process_name=['exit', 'direct', 'reject'], unmatched='reject')


def run(archive, *, boot=None, linux_archive=None, macos_process=False, macos_bound=False, macos_children=False,
        macos_auto=False, macos_native=False, macos_export=False):
    if (boot is None) != (linux_archive is None):
        raise VpnError('incomplete_guest_inputs')
    if sys.platform != 'darwin' or not Path('/usr/bin/sandbox-exec').exists():
        raise VpnError('sandbox_unavailable')
    with tempfile.TemporaryDirectory(prefix='pwb-apps-') as name, offline_network() as problems:
        directory = Path(name).resolve()
        if stat.S_IMODE(directory.stat().st_mode) != 0o700:
            raise VpnError('private_directory_required')
        result = _preflight(directory, archive)
        result['ok'] = True
        if macos_process:
            result.update(_macos_process(directory))
        if macos_native:
            result['macos_native'] = _macos_native(directory)
            if any(row['missing'] for row in result['macos_native']):
                result.update(ok=False, code='macos_process_not_found')
        if macos_export:
            result['macos_export'] = _macos_export(directory)
        if macos_auto:
            result['macos_auto'] = _macos_auto(directory)
        if macos_children:
            result['macos_children'] = _macos_children(directory)
        if macos_bound:
            result['macos_bound'] = _macos_bound(directory)
        if boot is not None:
            result['guest'] = _guest(directory, boot, linux_archive)
        if problems:
            raise VpnError('unexpected_traffic')
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--archive', type=Path, required=True, help='Pinned local macOS archive.')
    parser.add_argument('--macos-process', action='store_true',
                        help='Require a local TCP request from this program to match its exported process rule.')
    parser.add_argument('--macos-native', action='store_true',
                        help='Require native PROCESS-NAME selection and rejection for system curl and nc.')
    parser.add_argument('--macos-export', action='store_true',
                        help='Apply two private exports to verified curl and nc sockets through Workbench.')
    parser.add_argument('--macos-auto', action='store_true',
                        help='Route this process and block a named child on the same Workbench listener.')
    parser.add_argument('--macos-children', action='store_true',
                        help='Verify two owned applications against the same authenticated loopback core.')
    parser.add_argument('--macos-bound', action='store_true',
                        help='Verify an explicitly bound caller socket and reject a second socket on macOS.')
    parser.add_argument('--boot', type=Path, help='Local Alpine Virt boot inputs for the optional Linux guest.')
    parser.add_argument('--linux-archive', type=Path, help='Pinned local Linux ARM64 archive for the guest.')
    try:
        result = run(**vars(parser.parse_args(argv)))
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except (OSError, ValueError, HTTPException, subprocess.SubprocessError):
        result = dict(ok=False, code='lab_failed')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
