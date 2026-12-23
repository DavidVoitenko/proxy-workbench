"""Destructive crash-loop probe for the diskless systemd gateway guest only.

The fixture supplies the ordinary Desktop operator, echo and second guest
checks. The WAN must be the veth to the synthetic HTTPS exit, with no NAT.
"""
import json
import os
from pathlib import Path
import re
import signal
import socket
import struct
import subprocess
import sys
import time

CORE = 'proxy-workbench-tun.service'
GUARD = 'proxy-workbench-guard.service'
WAN = 'clientwan'
EXIT = '93.184.216.34'
TARGETS = ('93.184.216.36', '2001:db8:32::2')


def exit_packet(packet):
    """Only unfragmented IPv4 TCP to the exact exit port is expected."""
    if len(packet) < 40 or packet[0] >> 4 != 4 or packet[9] != 6:
        return False
    start = (packet[0] & 15) * 4
    return (20 <= start <= len(packet) - 20 and not int.from_bytes(packet[6:8], 'big') & 0x3fff
            and packet[16:20] == socket.inet_aton(EXIT)
            and int.from_bytes(packet[start + 2:start + 4], 'big') == 8443)


def drain(capture):
    count = 0
    while True:
        try:
            packet, address = capture.recvfrom(65536)
        except BlockingIOError:
            break
        if address[2] == socket.PACKET_OUTGOING and address[1] != 0x0806:  # ARP
            assert address[1] == 0x0800 and exit_packet(packet), (address[1], packet[:40].hex())
            count += 1
    # Reading PACKET_STATISTICS resets it. Reject even a single lost sample.
    _, lost = struct.unpack('II', capture.getsockopt(263, 6, 8))
    assert lost == 0
    return count


def show(key, unit=CORE):
    return subprocess.check_output(['systemctl', 'show', '-p', key, '--value', unit],
                                   text=True, timeout=3).strip()


def wait_for(predicate):
    deadline = time.monotonic() + 16
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError(show('SubState'))
        time.sleep(.05)


def drops():
    table = Path('/lab/table').read_text()
    raw = subprocess.check_output(['nft', '-n', 'list', 'chain', 'inet', table, 'output'], text=True)
    total, = re.findall(r'^\s*counter packets (\d+) bytes \d+ drop$', raw, re.MULTILINE)
    return int(total)


def blocked():
    assert not Path('/sys/class/net/pwbtun0').exists()
    assert show('ActiveState', GUARD) == 'active'
    with socket.socket() as local:
        local.bind(('127.0.0.1', 0))
        local.listen()
        with socket.create_connection(local.getsockname(), timeout=.2) as client, local.accept()[0] as peer:
            client.sendall(b'ok')
            assert peer.recv(2) == b'ok'
    before = drops()
    for addr in (*TARGETS, EXIT):
        route, = json.loads(subprocess.check_output(['ip', '-j', 'route', 'get', addr]))
        assert route['dev'] == WAN
        family = socket.AF_INET6 if ':' in addr else socket.AF_INET
        # Even the approved address and port are private to the core UID.
        with socket.socket(family) as stream:
            stream.settimeout(.06)
            assert stream.connect_ex((addr, 8443 if addr == EXIT else 443)) != 0
        with socket.socket(family, socket.SOCK_DGRAM) as udp:
            for port in (53, 443, 3478):
                try:
                    udp.sendto(b'drop', (addr, port))
                except PermissionError:
                    pass
    # Exercise both sides of the endpoint exception with unprivileged sockets.
    for uid, port in ((1001, 8443), (1000, 443)):
        subprocess.run([sys.executable, '-I', '-S', '-c',
                        'import socket, sys; s = socket.socket(); s.settimeout(.05); '
                        'sys.exit(s.connect_ex((sys.argv[1], int(sys.argv[2]))) == 0)', EXIT, str(port)],
                       user=uid, group=uid, extra_groups=[], timeout=2, check=True)
    delta = drops() - before
    assert delta >= 14 and not Path('/sys/class/net/pwbtun0').exists()
    print('CRASH_BLOCKED', delta, 'loopback ok', flush=True)


def exercise(operate, echo, client):
    if (not __debug__ or sys.platform != 'linux' or os.uname().machine != 'aarch64'
            or os.geteuid() != 0 or Path.cwd() != Path('/lab')
            or Path('/run/tun193').read_text() != 'guest-only'
            or set(os.listdir('/sys/class/net')) != {'lo', WAN, 'homewan0', 'pwbtun0'}
            or Path('/sys/class/net/homewan0/address').read_text().strip() != '02:05:04:03:02:10'):
        raise RuntimeError('Expected the disposable gateway VM')
    from proxy_workbench.vpn.linux import firewall as vpn_linux_firewall
    invocation = show('InvocationID', GUARD)
    assert invocation
    with socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.htons(3)) as capture:
        capture.bind((WAN, 0))
        capture.setblocking(False)
        started = time.monotonic()
        for attempt, delay in enumerate((1, 2, 4, 8, None), 1):
            echo(TARGETS[0])
            accepted = drain(capture)
            assert accepted > 0
            print('CRASH_CAPTURE', attempt, accepted, flush=True)
            pid = int(show('MainPID'))
            assert pid > 1
            fd = os.pidfd_open(pid)
            try:
                proc = Path('/proc') / str(pid)
                assert proc.stat().st_uid == 1000
                assert (proc / 'exe').readlink() == Path('/usr/local/libexec/proxy-workbench/mihomo')
                killed = time.monotonic()
                signal.pidfd_send_signal(fd, signal.SIGKILL)
            finally:
                os.close(fd)
            wait_for(lambda: show('SubState') == 'auto-restart')
            blocked()
            client('deny')
            assert vpn_linux_firewall._check_table()
            if delay:
                wait_for(lambda: show('ActiveState') == 'active')
                elapsed = time.monotonic() - killed
                assert delay <= elapsed < delay + 4 and int(show('MainPID')) not in (0, pid)
                wait_for(lambda: Path('/proc/sys/net/ipv4/conf/homewan0/forwarding').read_text().strip() == '1')
                client('ok')
                print('CRASH_RECOVERED', attempt, round(elapsed, 3), flush=True)
            else:
                wait_for(lambda: show('ActiveState') == 'failed')
                # systemd 257 keeps the last exit reason (signal) when
                # denying the fifth restart. Check the actual state and count.
                assert show('MainPID') == '0' and show('NRestarts') == '5'
                assert time.monotonic() - started < 120
                result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench',
                                         'vpn-policy', 'linux-status', '--home'],
                                        user=1001, group=1001, extra_groups=[], capture_output=True, timeout=5)
                status = json.loads(result.stdout)
                print('CRASH_FAILED', status, flush=True)
                assert (result.returncode == 1 and not status['ready'] and status['core'] == 'failed'
                        and status['guard_unit'] == 'active' and status['interface'] == 'missing')
                blocked()
                client('deny')
            assert show('InvocationID', GUARD) == invocation
        # Local administrator acknowledges the limit. No action on the guard.
        subprocess.run(['systemctl', 'reset-failed', CORE], check=True, timeout=3)
        operate('start')
        wait_for(lambda: show('ActiveState') == 'active')
        echo(TARGETS[0])
        wait_for(lambda: Path('/proc/sys/net/ipv4/conf/homewan0/forwarding').read_text().strip() == '1')
        client('ok')
        operate('stop')
        wait_for(lambda: show('ActiveState') == 'inactive')
        blocked()
        client('deny')
        assert invocation == show('InvocationID', GUARD) and vpn_linux_firewall._check_table()
        accepted = drain(capture)
        assert accepted > 0
        print('CRASH_CAPTURE', 'stop', accepted, flush=True)
        print('CRASH_STOP_PROTECTED unexpected 0 lost 0', flush=True)
