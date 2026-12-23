#!/usr/bin/env python3
"""Real addresses of the personal IPv6 prefix proxy on a disposable Linux machine.

This machine plays the owner's server. A network namespace behind one veth pair plays the
provider's router and the site, so no packet leaves the machine. The check runs the scripts
of `ipv6_prefix.plan()` as they are given to a user: installation, use, rollback.

    sudo GITHUB_ACTIONS=true python3 packaging/native_checks/ipv6_prefix_linux.py

Needs root, systemd, iproute2, openssl and the ndppd package. It refuses to run outside
GitHub Actions, stops itself after four minutes and removes everything it added.
"""
from __future__ import annotations

import base64
import contextlib
import grp
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import pwd
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from proxy_workbench.network import ipv6_prefix  # noqa: E402


LIMIT = 240
SPACE, HERE, THERE = 'pwbsite', 'pwbveth0', 'pwbveth1'
# 2d00::/8 is not allocated to anyone. 192.31.196.0/24 is the public AS112 sink.
SERVER, ROUTER = '2d00:5057:1::2', '2d00:5057:1::1'
ROUTED = '2d00:5057:2::/48'
LINK_SERVER, LINK_ROUTER = '2d00:5057:3::2', '2d00:5057:3::1'
SITE, SITE4, PORT = '2d00:5057:beef::80', '192.31.196.80', 8080
FORWARD = '/proc/sys/net/ipv6/conf/all/forwarding'


def run(*command, check=True, **options):
    result = subprocess.run(command, capture_output=True, text=True, timeout=90, **options)
    if check and result.returncode:
        raise RuntimeError(f'{command[0]} failed: {result.stdout[-1500:]}{result.stderr[-1500:]}')
    return result


def site():
    """Inside the namespace: say who connected, then return every byte."""
    def answer(client, peer):
        with client:
            address = ipaddress.ip_address(peer[0])
            client.sendall(f'{address.ipv4_mapped or address if address.version == 6 else address}\n'.encode())
            while True:
                data = client.recv(65536)
                if not data:
                    return
                client.sendall(data)

    with socket.create_server(('::', PORT), family=socket.AF_INET6, dualstack_ipv6=True) as listener:
        print('ready', flush=True)
        while True:
            threading.Thread(target=answer, args=listener.accept(), daemon=True).start()


def network():
    def inside(*command):
        run('ip', 'netns', 'exec', SPACE, *command)

    run('ip', 'netns', 'add', SPACE)
    run('ip', 'link', 'add', HERE, 'type', 'veth', 'peer', 'name', THERE)
    run('ip', 'link', 'set', THERE, 'netns', SPACE)
    Path(f'/proc/sys/net/ipv6/conf/{HERE}/disable_ipv6').write_text('0')
    for address in (SERVER, LINK_SERVER):
        run('ip', '-6', 'address', 'add', address + '/64', 'dev', HERE, 'nodad')
    run('ip', 'address', 'add', '10.99.0.2/30', 'dev', HERE)
    run('ip', 'link', 'set', HERE, 'up')
    inside('ip', 'link', 'set', 'lo', 'up')
    for address in (ROUTER, LINK_ROUTER):
        inside('ip', '-6', 'address', 'add', address + '/64', 'dev', THERE, 'nodad')
    inside('ip', '-6', 'address', 'add', SITE + '/128', 'dev', 'lo')
    inside('ip', 'address', 'add', '10.99.0.1/30', 'dev', THERE)
    inside('ip', 'address', 'add', SITE4 + '/32', 'dev', 'lo')
    inside('ip', 'link', 'set', THERE, 'up')
    # The routed prefix is sent to the server. The /64 of the link has no route: only discovery.
    inside('ip', '-6', 'route', 'add', ROUTED, 'via', SERVER)
    run('ip', '-6', 'route', 'add', SITE + '/128', 'via', ROUTER)
    run('ip', 'route', 'add', SITE4 + '/32', 'via', '10.99.0.1')


def exact(stream, size):
    data = b''
    while len(data) < size:
        part = stream.recv(size - len(data))
        if not part:
            raise ConnectionError('closed')
        data += part
    return data


class Proxy:
    """A small independent client, so the check does not trust the module's own code."""

    def __init__(self, plan, context=None):
        self.plan, self.context = plan, context

    def connect(self):
        stream = socket.create_connection(('127.0.0.1', self.plan.port), timeout=15)
        return self.context.wrap_socket(stream) if self.context else stream

    def socks(self, host=SITE, port=PORT, login=None):
        """(reply code, address in the reply, address the site saw)."""
        name, password = (login or self.plan.user).encode(), self.plan.password.encode()
        with self.connect() as stream:
            stream.sendall(b'\x05\x01\x02')
            assert exact(stream, 2) == b'\x05\x02'
            stream.sendall(b'\x01' + bytes([len(name)]) + name + bytes([len(password)]) + password)
            assert exact(stream, 2) == b'\x01\x00', 'the password was refused'
            address = ipaddress.ip_address(host)
            stream.sendall(b'\x05\x01\x00' + (b'\x01' if address.version == 4 else b'\x04') + address.packed
                           + port.to_bytes(2, 'big'))
            head = exact(stream, 4)
            bound = ipaddress.ip_address(exact(stream, 4 if head[3] == 1 else 16))
            exact(stream, 2)
            if head[1]:
                return head[1], None, None
            seen = b''
            while not seen.endswith(b'\n'):
                seen += exact(stream, 1)
            stream.sendall(b'echo' * 1000)
            assert exact(stream, 4000) == b'echo' * 1000
            return 0, bound, ipaddress.ip_address(seen.decode().strip())

    def http(self):
        """The address the site saw through HTTP CONNECT."""
        token = base64.b64encode(f'{self.plan.user}:{self.plan.password}'.encode()).decode()
        with self.connect() as stream:
            stream.sendall(f'CONNECT [{SITE}]:{PORT} HTTP/1.1\r\nProxy-Authorization: Basic {token}\r\n\r\n'.encode())
            answer = b''
            while answer.count(b'\n') < 3:
                answer += exact(stream, 1)
        assert answer.startswith(b'HTTP/1.1 200 '), answer
        return ipaddress.ip_address(answer.split(b'\r\n\r\n')[1].decode().strip())

    def seen(self, login=None):
        code, bound, seen = self.socks(login=login)
        assert code == 0, f'the proxy answered {code}'
        assert bound == seen, 'the reply names another address than the site saw'
        assert seen in self.plan.pool, 'the address is outside the pool'
        return seen


@contextlib.contextmanager
def installed(folder, prefix, **options):
    plan = ipv6_prefix.plan(prefix, HERE, **options)
    install, rollback = ipv6_prefix.save(plan, folder)
    try:
        result = run('sh', str(install))
        yield plan, result.stdout
    finally:
        run('sh', str(rollback))
    clean(plan)


def clean(plan):
    left = [item.path for item in plan.files if Path(item.path).exists()]
    assert not left, f'files stayed: {left}'
    assert str(plan.pool) not in run('ip', '-6', 'route', 'show', 'table', 'local').stdout, 'the route stayed'
    assert 'ALLMULTI' not in run('ip', 'link', 'show', 'dev', HERE).stdout, 'the interface flag stayed'
    for unit in (ipv6_prefix.SERVICE, ipv6_prefix.NDP_SERVICE):
        assert run('systemctl', 'is-active', unit, check=False).returncode, f'{unit} is active'
        assert 'not-found' in run('systemctl', 'show', '-p', 'LoadState', unit).stdout, f'{unit} stayed'
    for find in (pwd.getpwnam, grp.getgrnam):
        try:
            find(ipv6_prefix.ACCOUNT)
        except KeyError:
            continue
        raise AssertionError('the account or its group stayed')


def main_pid(unit):
    return int(run('systemctl', 'show', '-p', 'MainPID', '--value', unit).stdout)


def process_rights():
    pid = main_pid(ipv6_prefix.SERVICE)
    status = dict(line.split(':', 1) for line in Path(f'/proc/{pid}/status').read_text().splitlines())
    account = pwd.getpwnam(ipv6_prefix.ACCOUNT)
    assert set(status['Uid'].split()) == {str(account.pw_uid)}, 'the proxy has another account'
    assert int(status['CapEff'], 16) == int(status['CapBnd'], 16) == 0, 'the proxy has capabilities'
    command = Path(f'/proc/{pid}/cmdline').read_bytes()
    return command.decode().split('\0')


def routed(folder):
    with installed(folder, ROUTED) as (plan, _):
        proxy = Proxy(plan)
        assert plan.pool == ipaddress.ip_network(ROUTED) and not plan.on_link
        addresses = [proxy.seen() for _ in range(8)]
        assert len(set(addresses)) == 8, 'two connections had the same address'
        assert len({int(address) >> 64 for address in addresses}) > 1, 'one /64 was used'
        assert proxy.http() in plan.pool and proxy.http() != proxy.http()
        one, two = plan.user + '-session-one', plan.user + '-session-two'
        held = proxy.seen(one)
        assert held == proxy.seen(one) == proxy.seen(one), 'the session changed its address'
        assert proxy.seen(two) != held, 'two sessions share an address'
        short = plan.user + '-session-short-ttl-1'
        before = proxy.seen(short)
        time.sleep(1.2)
        assert proxy.seen(short) != before, 'the lifetime did not end'
        assert plan.password not in ' '.join(process_rights()), 'the password is visible in the process list'
        assert oct(Path(ipv6_prefix.CONFIG, 'auth').stat().st_mode & 0o777) == '0o640'
        # A local service of the server must not be reachable through any of its addresses.
        for target in (SERVER, '2d00:5057:2::5', '::1', '127.0.0.1', '10.99.0.2', 'fe80::1', '169.254.169.254'):
            assert proxy.socks(target, 22)[0] == 2, f'{target} is open'
        assert proxy.socks(SITE4)[0] == 8, 'IPv4 was used without permission'


def options(folder):
    before = Path(ipv6_prefix.NONLOCAL_BIND).read_text()
    with installed(folder, ROUTED, mode='rotate', rotate_size=3, ipv4='direct', tls=True, port=443,
                   nonlocal_bind=True) as (plan, output):
        digest = output.rpartition('=')[2].strip().replace(':', '').lower()
        context = ssl.create_default_context(cafile=ipv6_prefix.CERTIFICATE)
        context.check_hostname = False
        proxy = Proxy(plan, context)
        with proxy.connect() as stream:
            assert hashlib.sha256(stream.getpeercert(True)).hexdigest() == digest, 'another fingerprint'
        ring = [proxy.seen() for _ in range(6)]
        assert len(set(ring)) == 3 and ring[:3] == ring[3:], f'not a ring: {ring}'
        code, bound, seen = proxy.socks(SITE4)
        assert (code, str(bound), str(seen)) == (0, '10.99.0.2', '10.99.0.2'), 'IPv4 did not use the server address'
        assert Path(ipv6_prefix.NONLOCAL_BIND).read_text().strip() == '1'
    assert Path(ipv6_prefix.NONLOCAL_BIND).read_text() == before, 'the kernel setting was not restored'


def router_in_the_block(folder):
    """A router that the owner did not name stops the installation before it changes anything."""
    plan = ipv6_prefix.plan(LINK_SERVER + '/64', HERE)
    route = ('default', 'via', str(plan.pool.network_address + 9), 'dev', HERE, 'onlink', 'metric', '4000')
    run('ip', '-6', 'route', 'add', *route)
    try:
        result = run('sh', str(ipv6_prefix.save(plan, folder)[0]), check=False)
        assert result.returncode == 65 and 'router' in result.stderr, f'not refused: {result}'
        clean(plan)
    finally:
        run('ip', '-6', 'route', 'del', *route)


def on_link(folder):
    router_in_the_block(folder / 'router')
    forwarding, bind = Path(FORWARD).read_text(), Path(ipv6_prefix.NONLOCAL_BIND).read_text()
    with installed(folder, LINK_SERVER + '/64', gateway=LINK_ROUTER, nonlocal_bind=True) as (plan, _):
        proxy = Proxy(plan)
        assert plan.on_link and ipaddress.ip_address(LINK_ROUTER) not in plan.pool
        assert proxy.seen() != proxy.seen(), 'two connections had the same address'
        # The router and the server's own address still answer for themselves.
        run('ping', '-6', '-c', '1', '-W', '2', LINK_ROUTER)
        run('ip', 'netns', 'exec', SPACE, 'ping', '-6', '-c', '1', '-W', '2', LINK_SERVER)
        assert Path(FORWARD).read_text() == forwarding, 'forwarding was changed'
        # Without neighbour discovery the same request must fail, or the check proves nothing.
        run('systemctl', 'kill', '-s', 'STOP', ipv6_prefix.NDP_SERVICE)
        assert proxy.socks()[0] in (4, 6), 'an address worked without neighbour discovery'
        run('systemctl', 'kill', '-s', 'CONT', ipv6_prefix.NDP_SERVICE)
        held, pid = proxy.seen(plan.user + '-session-held'), main_pid(ipv6_prefix.NDP_SERVICE)
        # A crash of ndppd is repaired without the loss of a session.
        run('systemctl', 'kill', '-s', 'KILL', ipv6_prefix.NDP_SERVICE)
        for _ in range(100):
            if main_pid(ipv6_prefix.NDP_SERVICE) not in (0, pid):
                break
            time.sleep(0.2)
        run('ip', 'netns', 'exec', SPACE, 'ip', '-6', 'neighbour', 'flush', 'dev', THERE)
        assert proxy.seen(plan.user + '-session-held') == held, 'the proxy was restarted with ndppd'
        # Installing another prefix over this one leaves no route behind.
        other = ipv6_prefix.plan(ROUTED, HERE)
        run('sh', str(ipv6_prefix.save(other, folder / 'other')[0]))
        table = run('ip', '-6', 'route', 'show', 'table', 'local').stdout
        assert str(plan.pool) not in table and str(other.pool) in table, 'the first route stayed'
        assert not Path(ipv6_prefix.CONFIG, 'ndppd.conf').exists()
        assert Path(ipv6_prefix.NONLOCAL_BIND).read_text() == bind, 'the kernel setting of the first one stayed'
        assert 'ALLMULTI' not in run('ip', 'link', 'show', 'dev', HERE).stdout, 'the interface flag stayed'
        assert Proxy(other).seen() in other.pool
        run('sh', str(ipv6_prefix.save(other, folder / 'other')[1]))
        clean(other)


def expired(*_):
    raise TimeoutError(f'stopped after {LIMIT} seconds')


def main():
    if sys.argv[1:] == ['--site']:
        return site()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('This check changes the network. It runs only on a disposable GitHub Actions machine.')
    if not sys.platform.startswith('linux') or os.geteuid():
        raise SystemExit('Run it as root on Linux.')
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(LIMIT)
    server, passed = None, []
    with tempfile.TemporaryDirectory() as folder:
        try:
            network()
            server = subprocess.Popen(['ip', 'netns', 'exec', SPACE, sys.executable, str(Path(__file__).resolve()),
                                       '--site'], stdout=subprocess.PIPE, text=True)
            assert server.stdout.readline() == 'ready\n'
            for check in (routed, options, on_link):
                check(Path(folder, check.__name__))
                passed.append(check.__name__)
        finally:
            signal.alarm(0)
            if server:
                server.kill()
                server.wait()
            run('ip', 'link', 'del', HERE, check=False)
            run('ip', 'netns', 'del', SPACE, check=False)
    print(json.dumps(dict(passed=passed)))


if __name__ == '__main__':
    main()
