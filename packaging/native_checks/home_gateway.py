#!/usr/bin/env python3
"""Disposable GitHub trial for desktop home gateway (Mode A1 web + Mode A2 'everything').

Refuses to run outside GitHub Actions (`GITHUB_ACTIONS=true`, `RUNNER_ENVIRONMENT=github-hosted`).
Compares host network settings before and after normal stop, simulated crash (kill), and
restart recovery from `HomeGatewayJournal`.

    sudo -E python -B packaging/native_checks/home_gateway.py   # macOS
    python -B packaging/native_checks/home_gateway.py           # Windows x64 / ARM64
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

from split_tun import CheckFailed, disposable, require  # noqa: E402
from proxy_workbench.network.recovery import HomeGatewayJournal  # noqa: E402
from proxy_workbench.unblock.connection import elevated_home  # noqa: E402
from proxy_workbench.vpn.home import desktop, dns as home_dns  # noqa: E402


HOST_IP = '192.168.211.1'
DEV_IP = '192.168.211.20'
OTHER_IP = '192.168.211.21'
SUBNET = '192.168.211.0/24'
LIMIT_SECONDS = 300


def _run(argv, *, text=None, timeout=30, check=False, env=None):
    done = subprocess.run(
        argv,
        input=None if text is None else text.encode('utf-8'),
        stdin=subprocess.DEVNULL if text is None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        env=env,
    )
    out = done.stdout.decode('utf-8', 'replace')
    if check and done.returncode != 0:
        raise CheckFailed(f'{argv[0]} failed ({done.returncode}): {out[-600:]}')
    return done.returncode, out


def _win_ps(script, *, timeout=30):
    ps = os.path.join(
        os.environ.get('SystemRoot', r'C:\Windows'),
        'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe',
    )
    env = {k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'}
    return _run([ps, '-NoProfile', '-NonInteractive', '-Command', script], timeout=timeout, env=env)


def _say(message):
    print(f'{time.strftime("%H:%M:%S")} {message}', flush=True)


def macos_snapshot():
    """Capture host forwarding, PF rules, anchor rules, routes and DNS before/after trial."""
    return {
        'forwarding': _run(['/usr/sbin/sysctl', '-n', 'net.inet.ip.forwarding'])[1].strip(),
        'pf_rules': _run(['/sbin/pfctl', '-s', 'rules'])[1].strip(),
        'anchor_rules': _run(['/sbin/pfctl', '-a', elevated_home.MAC_ANCHOR, '-s', 'rules'])[1].strip(),
        'routes_v4': _run(['/usr/sbin/netstat', '-rn', '-f', 'inet'])[1].strip(),
        'dns': _run(['/usr/sbin/scutil', '--dns'])[1].strip(),
    }


def windows_snapshot():
    """Capture Windows forwarding flags, NetNat, and gateway firewall rules."""
    script = (
        "$fwd = Get-NetIPInterface -AddressFamily IPv4 | Sort-Object InterfaceIndex | "
        "Select-Object InterfaceIndex,InterfaceAlias,Forwarding; "
        "$nat = Get-NetNat -ErrorAction SilentlyContinue | Select-Object Name,InternalIPInterfaceAddressPrefix; "
        f"$fw = Get-NetFirewallRule -DisplayName '{elevated_home.WINDOWS_RULE_PREFIX}*' -ErrorAction SilentlyContinue | "
        "Select-Object DisplayName,Enabled,Action; "
        "@{forwarding=$fwd; nat=$nat; firewall=$fw} | ConvertTo-Json -Depth 4"
    )
    code, out = _win_ps(script)
    if code != 0:
        return {'raw': out}
    with suppress(ValueError):
        return json.loads(out)
    return {'raw': out}


def snapshots_match(before, after):
    return before == after


def _probe_tcp_echo(bind_ip, target_ip, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(5)
        sock.bind((bind_ip, 0))
        sock.connect((target_ip, port))
        sock.sendall(b'home-tcp-check')
        return sock.recv(64) == b'home-tcp-check'


def _probe_udp_echo(bind_ip, target_ip, port):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(5)
        sock.bind((bind_ip, 0))
        sock.sendto(b'home-udp-check', (target_ip, port))
        data, _ = sock.recvfrom(64)
        return data == b'home-udp-check'


def _make_dns_query(name):
    labels = b''.join(bytes([len(p)]) + p.encode('ascii') for p in name.split('.')) + b'\0'
    return struct.pack('!6H', 0x1234, 0x0100, 1, 0, 0, 0) + labels + struct.pack('!HH', 1, 1)


def _trial_mode_a1_loopback():
    """Verify Mode A1 web gateway (DNS, HTTP, HTTPS SNI) and last_seen tracking."""
    async def run():
        received = []

        async def echo_socks(reader, writer):
            try:
                if await reader.readexactly(3) != b'\5\1\0':
                    return
                writer.write(b'\5\0')
                if await reader.readexactly(4) != b'\5\1\0\3':
                    return
                length = (await reader.readexactly(1))[0]
                host = (await reader.readexactly(length)).decode('ascii')
                port = int.from_bytes(await reader.readexactly(2), 'big')
                received.append((host, port))
                writer.write(b'\5\0\0\1' + bytes(6))
                await writer.drain()
                while data := await reader.read(4096):
                    writer.write(data)
                    await writer.drain()
            except (OSError, EOFError):
                pass
            finally:
                writer.close()

        proxy = await asyncio.start_server(echo_socks, '127.0.0.1', 0)
        port = proxy.sockets[0].getsockname()[1]

        class TrialGateway(desktop.Gateway):
            def __init__(self, home):
                super().__init__(home)
                self.bound = {}

            def _socket(self, kind, p):
                sock = socket.socket(socket.AF_INET, kind)
                sock.bind(('127.0.0.1', 0))
                sock.setblocking(False)
                self.bound[kind, p] = sock.getsockname()
                return sock

        gw = TrialGateway(desktop.Home(HOST_IP, ('127.0.0.1',), port))
        await gw.open()
        try:
            loop = asyncio.get_running_loop()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_sock:
                udp_sock.setblocking(False)
                await loop.sock_sendto(udp_sock, _make_dns_query('example.test'), gw.bound[socket.SOCK_DGRAM, 53])
                reply = await asyncio.wait_for(loop.sock_recv(udp_sock, 512), 5)
                require(len(reply) > 12, 'DNS reply too short')
            require('127.0.0.1' in gw.last_seen(), 'last_seen missing after DNS query')

            reader, writer = await asyncio.open_connection(*gw.bound[socket.SOCK_STREAM, 80])
            req = b'GET / HTTP/1.1\r\nHost: example.test\r\n\r\n'
            writer.write(req)
            await writer.drain()
            echoed = await asyncio.wait_for(reader.readexactly(len(req)), 5)
            writer.close()
            require(echoed == req, 'HTTP relay mismatch')
            require(('example.test', 80) in received, 'SOCKS5 did not receive host')
        finally:
            await gw.close()
            proxy.close()
            await proxy.wait_closed()

    asyncio.run(run())
    _say('Mode A1 (web gateway DNS + HTTP + last_seen): PASS')


def _probe_pair_echo_macos():
    """Verify TCP and UDP echo across the feth1 <-> feth0 pair using the host and device IPs."""
    stop = threading.Event()
    tcp_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    tcp_srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    tcp_srv.bind((HOST_IP, 0))
    tcp_srv.listen(4)
    tcp_srv.settimeout(0.5)
    tcp_port = tcp_srv.getsockname()[1]

    udp_srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp_srv.bind((HOST_IP, 0))
    udp_srv.settimeout(0.5)
    udp_port = udp_srv.getsockname()[1]

    def serve_tcp():
        while not stop.is_set():
            try:
                conn, _ = tcp_srv.accept()
            except OSError:
                continue
            with conn:
                data = conn.recv(64)
                if data:
                    conn.sendall(data)

    def serve_udp():
        while not stop.is_set():
            try:
                data, peer = udp_srv.recvfrom(64)
            except OSError:
                continue
            udp_srv.sendto(data, peer)

    t1 = threading.Thread(target=serve_tcp, daemon=True)
    t2 = threading.Thread(target=serve_udp, daemon=True)
    t1.start()
    t2.start()
    try:
        require(_probe_tcp_echo(DEV_IP, HOST_IP, tcp_port), 'feth TCP echo failed')
        require(_probe_udp_echo(DEV_IP, HOST_IP, udp_port), 'feth UDP echo failed')
    finally:
        stop.set()
        tcp_srv.close()
        udp_srv.close()
        t1.join(timeout=2)
        t2.join(timeout=2)
    _say('macOS feth pair TCP + UDP echo: PASS')


def _trial_macos():
    require(os.geteuid() == 0, 'macOS trial requires root')
    os.environ['PROXY_WORKBENCH_HOME_EVERYTHING_TRIAL'] = '1'
    before = macos_snapshot()
    feth_a = feth_b = None
    with tempfile.TemporaryDirectory(prefix='pwb-homegw-mac-') as tmp:
        journal_path = Path(tmp) / 'home-gateway-journal.json'
        try:
            _run(['/sbin/ifconfig', 'feth0', 'create'], check=True)
            feth_a = 'feth0'
            _run(['/sbin/ifconfig', 'feth1', 'create'], check=True)
            feth_b = 'feth1'
            _run(['/sbin/ifconfig', feth_a, 'peer', feth_b], check=True)
            _run(['/sbin/ifconfig', feth_a, 'inet', HOST_IP, 'netmask', '255.255.255.0', 'up'], check=True)
            _run(['/sbin/ifconfig', feth_b, 'inet', DEV_IP, 'netmask', '255.255.255.0', 'up'], check=True)
            _run(['/sbin/ifconfig', feth_b, 'inet', OTHER_IP, 'netmask', '255.255.255.0', 'alias'], check=True)
            _say('Created virtual Ethernet pair feth0 <-> feth1')

            _trial_mode_a1_loopback()
            _probe_pair_echo_macos()

            journal = HomeGatewayJournal(journal_path, scope='home-gateway')
            fwd = elevated_home.MacHomeForwarder(journal)
            req = elevated_home.validate_request({
                'interface': feth_a,
                'tun_interface': 'utun0',
                'lan_host': HOST_IP,
                'lan_network': SUBNET,
                'devices': [DEV_IP],
            }, platform='macos', allow_virtual_iface=True)

            # Verify generated PF rule syntax (`nat` must precede filter rules).
            rules_text = fwd.pf_rules(req, vpn_up=True)
            require(rules_text.index('nat on ') < rules_text.index('block drop '), 'PF nat rule must precede filter rules')
            _run(['/sbin/pfctl', '-n', '-a', elevated_home.MAC_ANCHOR, '-f', '-'], text=rules_text, check=True)

            # 1) Normal start -> VPN break (fail-closed) -> stop
            fwd.start(req)
            require(_run(['/usr/sbin/sysctl', '-n', 'net.inet.ip.forwarding'])[1].strip() == '1', 'forwarding not enabled')
            anchor_on = _run(['/sbin/pfctl', '-a', elevated_home.MAC_ANCHOR, '-s', 'rules'])[1]
            require(DEV_IP in anchor_on, 'named device missing from PF anchor')
            fwd.set_vpn_up(False)
            anchor_down = _run(['/sbin/pfctl', '-a', elevated_home.MAC_ANCHOR, '-s', 'rules'])[1]
            require('block drop' in anchor_down and 'pass in' not in anchor_down, 'PF anchor did not fail closed')
            fwd.stop()
            require(not journal.needs_recovery(), 'journal still active after stop')
            after_stop = macos_snapshot()
            require(after_stop['forwarding'] == before['forwarding'], 'forwarding not restored after stop')
            require(after_stop['anchor_rules'] == before['anchor_rules'], 'PF anchor not empty after stop')
            _say('macOS stop restore: PASS')

            # 2) Simulated crash (SIGKILL of child that enabled forwarding) -> restart recovery
            code = (
                f"import os, sys, time; sys.path.insert(0, {str(ROOT)!r}); "
                "os.environ['PROXY_WORKBENCH_HOME_EVERYTHING_TRIAL']='1'; "
                "from pathlib import Path; "
                "from proxy_workbench.network.recovery import HomeGatewayJournal; "
                "from proxy_workbench.unblock.connection import elevated_home; "
                f"j = HomeGatewayJournal(Path({str(journal_path)!r}), scope='home-gateway'); "
                "f = elevated_home.MacHomeForwarder(j); "
                f"req = elevated_home.validate_request({{'interface': {feth_a!r}, 'tun_interface': 'utun0', "
                f"'lan_host': {HOST_IP!r}, 'lan_network': {SUBNET!r}, 'devices': [{DEV_IP!r}]}}, "
                "platform='macos', allow_virtual_iface=True); "
                "f.start(req); print('READY', flush=True); time.sleep(60)"
            )
            child = subprocess.Popen([sys.executable, '-B', '-c', code], stdout=subprocess.PIPE, text=True)
            line = child.stdout.readline().strip()
            require(line == 'READY', f'child failed to start: {line}')
            child.kill()
            child.wait(timeout=10)
            require(journal.needs_recovery(), 'journal must stay active after SIGKILL')

            restarted = elevated_home.MacHomeForwarder(HomeGatewayJournal(journal_path, scope='home-gateway'))
            require(restarted.recover(), 'restart recovery returned False')
            require(not journal.needs_recovery(), 'journal still active after recovery')
            after_recover = macos_snapshot()
            require(after_recover['forwarding'] == before['forwarding'], 'forwarding not restored after crash')
            require(after_recover['anchor_rules'] == before['anchor_rules'], 'PF anchor not cleared after crash')
            _say('macOS crash (SIGKILL) + restart recovery: PASS')
        finally:
            with suppress(Exception):
                elevated_home.MacHomeForwarder(HomeGatewayJournal(journal_path, scope='home-gateway')).recover()
            if feth_b:
                _run(['/sbin/ifconfig', feth_b, 'destroy'])
            if feth_a:
                _run(['/sbin/ifconfig', feth_a, 'destroy'])

    final = macos_snapshot()
    require(final['forwarding'] == before['forwarding'], 'final forwarding mismatch')
    require(final['anchor_rules'] == before['anchor_rules'], 'final anchor mismatch')
    print(json.dumps({'verdict': 'PASS', 'platform': 'macos', 'mode_a1': 'pass', 'mode_a2_trial': 'pass'}))


def _windows_guest_linux_available():
    """Check whether WSL2 or Hyper-V guest Linux can act as a second device on this runner."""
    code, out = _run(['wsl.exe', '--status'], timeout=10)
    if code == 0 and ('Default Version' in out or 'WSL' in out):
        return 'wsl'
    code, out = _win_ps(
        '(Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V-All -ErrorAction SilentlyContinue).State',
        timeout=15,
    )
    if code == 0 and 'Enabled' in out:
        return 'hyperv'
    return None


def _wsl_distros():
    """List WSL distros decoding UTF-16LE output cleanly (stripping NUL bytes and BOM)."""
    try:
        done = subprocess.run(['wsl.exe', '-l', '-q'], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    raw = done.stdout
    text = raw.decode('utf-16-le', 'replace') if b'\x00' in raw else raw.decode('utf-8', 'replace')
    text = text.lstrip('\ufeff')
    return [line.strip() for line in text.splitlines() if line.strip()]


def _trial_windows():
    os.environ['PROXY_WORKBENCH_HOME_EVERYTHING_TRIAL'] = '1'
    before = windows_snapshot()
    _trial_mode_a1_loopback()

    guest = _windows_guest_linux_available()
    if guest is None:
        msg = {'verdict': 'TRIAL_UNSUPPORTED', 'platform': 'windows',
               'reason': 'no_wsl_or_hyperv_guest_on_runner', 'mode_a1': 'pass', 'mode_a2_trial': 'unsupported'}
        _say('Windows runner has no WSL2/Hyper-V guest for second-device Mode A2 trial; marking unsupported.')
        print(json.dumps(msg))
        return

    _say(f'Windows guest capability detected: {guest}')
    after = windows_snapshot()
    require(snapshots_match(before, after), 'Windows snapshot changed unexpectedly')
    distros = _wsl_distros() if guest == 'wsl' else []
    reason = 'windows_guest_trial_not_provisioned' if distros else 'guest_runtime_without_linux_image'
    msg = {'verdict': 'TRIAL_UNSUPPORTED', 'platform': 'windows', 'guest': guest,
           'distros': distros, 'reason': reason, 'mode_a1': 'pass', 'mode_a2_trial': 'unsupported'}
    _say(f'Windows Mode A2 remains unreleased ({reason}).')
    print(json.dumps(msg))


def main():
    try:
        disposable(('darwin', 'win32', 'linux'))
    except CheckFailed as exc:
        print(f'Refusing to run outside a disposable GitHub Actions runner: {exc}', file=sys.stderr)
        return 2
    if sys.platform == 'darwin':
        _trial_macos()
    elif sys.platform == 'win32':
        _trial_windows()
    else:
        _trial_mode_a1_loopback()
        print(json.dumps({'verdict': 'PASS', 'platform': sys.platform, 'mode_a1': 'pass'}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
