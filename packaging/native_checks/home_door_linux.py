#!/usr/bin/env python3
"""One port of a home computer for one guest behind a real router program, on a disposable Linux machine.

Four network namespaces play a home, its router, the internet and a guest, so no packet leaves the machine and its own
network stays as it is. The router runs miniupnpd. Both sides are the program itself: its service at home opens the
door with the pinned core, and its service of the guest opens the invitation. A small server that repeats what it
hears stands in for the game.

    sudo GITHUB_ACTIONS=true python3 packaging/native_checks/home_door_linux.py --core DATA

Needs what `friend_router_linux.py` needs, whose network it uses. Refuses to run outside GitHub Actions, stops itself
after five minutes and removes everything it added.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

import friend_router_linux as base


HOME, ROUTER, NET, GUEST = base.HOME, base.ROUTER, base.NET, 'pwbguest'
GUEST_IP, GATE = '9.9.8.2', '9.9.8.1'
GAME, BEDROCK, NEXT = 25565, 19132, 8080
LIMIT = 300


def network():
    base.network()
    base.run('ip', 'netns', 'add', GUEST)
    base.run('ip', '-n', GUEST, 'link', 'set', 'lo', 'up')
    base.run('ip', '-n', NET, 'link', 'add', 'guest0', 'type', 'veth', 'peer', 'name', 'eth0', 'netns', GUEST)
    for space, device, address in ((NET, 'guest0', GATE), (GUEST, 'eth0', GUEST_IP)):
        base.run('ip', '-n', space, 'link', 'set', device, 'up')
        base.run('ip', '-n', space, 'address', 'add', address + '/24', 'dev', device)
    base.run('ip', '-n', GUEST, 'route', 'add', 'default', 'via', GATE)
    base.run('ip', '-n', ROUTER, 'route', 'add', '9.9.8.0/24', 'via', base.SITE)
    base.within(NET, 'sysctl', '-qw', 'net.ipv4.ip_forward=1')
    # The name behind which the door stands by itself leads to the site of this small internet.
    hosts = Path('/etc/netns', HOME, 'hosts')
    hosts.write_text(hosts.read_text() + f'{base.SITE} www.samsung.com\n')


def echo(kind, port, word):
    """A game that repeats what it hears, open to this computer only."""
    sock = socket.socket(socket.AF_INET, kind)
    sock.bind(('127.0.0.1', port))
    if kind == socket.SOCK_DGRAM:
        while True:
            data, peer = sock.recvfrom(2048)
            sock.sendto(word + data, peer)
    sock.listen()

    def serve(line):
        with line:
            try:
                while data := line.recv(4096):
                    line.sendall(word + data)
            except OSError:
                pass
    while True:
        threading.Thread(target=serve, args=(sock.accept()[0],), daemon=True).start()


def act(service, action, /, **fields):
    reply = service.act(dict(action=action, **fields))
    assert reply['ok'], (action, reply)
    return reply


def talk(port, word=b'hi', wait=10):
    try:
        with socket.create_connection(('127.0.0.1', port), wait) as line:
            line.settimeout(wait)
            line.sendall(word)
            return line.recv(100).decode()
    except OSError:
        return ''


def knock(port, word=b'hi'):
    with socket.socket(type=socket.SOCK_DGRAM) as sock:
        sock.settimeout(1)
        for _ in range(8):
            sock.sendto(word, ('127.0.0.1', port))
            try:
                return sock.recv(100).decode()
            except TimeoutError:
                pass
    return ''


def guest(data):
    """The other computer. One order per line on standard input, one answer per line."""
    from proxy_workbench.unblock.service.service import Service
    from proxy_workbench.unblock.sharing import door_guest, friend
    service, held = Service(Path(data)), []

    def lie(visit, target):
        """A guest who changes his own program: the same key asked for something else."""
        document = door_guest.core_config(visit.invitation, visit.ports, visit._hello)
        document['tunnels'] = [dict(network=[protocol], address=f'127.0.0.1:{port}', target=target, proxy=protocol)
                               for protocol, port in (('tcp', 4001), ('udp', 4002))]
        core = friend._start_core(Path(data))
        try:
            core.load(json.dumps(document).encode())
            return [talk(4001, wait=6), knock(4002)]
        finally:
            core.close()

    def world():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('', door_guest.GAMES[1]))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(door_guest.GAMES[0]) + bytes(4))
            sock.settimeout(10)
            data, (address, _) = sock.recvfrom(1024)
        number = int(data.decode().partition('[AD]')[2].partition('[/AD]')[0])
        with socket.create_connection((address, number), 10) as line:
            line.settimeout(10)
            line.sendall(b'world')
            return [address, line.recv(100).decode()]
    try:
        for order in sys.stdin:
            order = json.loads(order)
            what, answer = order['do'], None
            if what == 'open':
                answer = act(service, 'visit.open', code=order['code'], agree=True)
            elif what == 'state':
                answer = act(service, 'state')['tools']['homepc']['visit']
            elif what == 'tcp':
                answer = talk(order['port'])
            elif what == 'udp':
                answer = knock(order['port'])
            elif what == 'lie':
                answer = lie(service.tools['visit'].visit, order['target'])
            elif what == 'world':
                answer = world()
            elif what == 'hold':
                line = socket.create_connection(('127.0.0.1', order['port']), 10)
                line.settimeout(60)
                line.sendall(b'hi')
                held[:] = [line]
                answer = line.recv(100).decode()
            elif what == 'end':
                try:
                    answer = held[0].recv(100).decode() or 'ended'
                except ConnectionError:
                    answer = 'ended'
                answer = [answer, time.time()]
            print(json.dumps(answer), flush=True)
    finally:
        service.close()


class Other:
    """The guest's computer as the home side of this check sees it."""

    def __init__(self, data):
        self.child = subprocess.Popen(['ip', 'netns', 'exec', GUEST, sys.executable, str(Path(__file__).resolve()), '--guest', data],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def send(self, what, **more):
        self.child.stdin.write(json.dumps(dict(do=what, **more)) + '\n')
        self.child.stdin.flush()

    def read(self):
        line = self.child.stdout.readline()
        assert line, 'the guest has ended'
        return json.loads(line)

    def __call__(self, what, **more):
        self.send(what, **more)
        return self.read()

    def until(self, check, seconds=40):
        end = time.monotonic() + seconds
        while not check(state := self('state')):
            assert time.monotonic() < end, state
            time.sleep(.5)
        return state


def minecraft():
    """A world that is open to the local network names itself, as the game does."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        while True:
            sock.sendto(b'[MOTD]Steve - New World[/MOTD][AD]25565[/AD]', ('224.0.2.60', 4445))
            time.sleep(1.5)


def closed(protocol, port):
    child = base.role(NET, '--probe', protocol, base.OUTSIDE, str(port))
    return child.communicate(timeout=30)[0].strip() == 'closed'


def check(router, data):
    from proxy_workbench.unblock.service.service import Service
    from proxy_workbench.unblock.sharing import door

    passed = []
    for kind, port, word in ((socket.SOCK_STREAM, GAME, b'game '), (socket.SOCK_DGRAM, BEDROCK, b'bedrock '),
                             (socket.SOCK_STREAM, NEXT, b'secret '), (socket.SOCK_DGRAM, NEXT, b'secret ')):
        threading.Thread(target=echo, args=(kind, port, word), daemon=True).start()
    threading.Thread(target=minecraft, daemon=True).start()
    router.start()
    service, other = Service(data), Other(str(data) + '-guest')
    try:
        assert act(service, 'door.find')['ports'] == [GAME], 'the open world was not found'
        assert router.rules() == 0 and not service.state()['tools']['homepc']['door']['running']
        passed.append('nothing is open before the press')

        made = act(service, 'door.open', kind='minecraft_java', name='Anna', hours=1, agree=True)['invite']
        assert router.rules() == 4, 'the router has not opened TCP and UDP'
        shown = other('open', code=made['code'])
        assert shown['reached'], shown
        here = shown['ports'][0]['here']
        assert here == GAME and other('tcp', port=here) == 'game hi'
        assert other('world') == [GUEST_IP, 'game world'], 'the game of the guest does not see the world'
        home = service.state()['tools']['homepc']['door']
        assert [(row['name'], row['connected']) for row in home['guests']] == [('Anna', True)], home
        passed.append('the guest plays and his name is shown')

        for target in (f'127.0.0.1:{NEXT}', f'127.0.0.1:{BEDROCK}', f'192.168.77.2:{GAME}', f'{base.INSIDE}:5000', f'{base.SITE}:80'):
            assert other('lie', target=target) == ['', ''], 'the guest got through to ' + target
        assert closed('tcp', GAME) and closed('tcp', NEXT), 'a port of the home is open to everybody'
        passed.append('the next port, the home network and the internet are closed')

        service.close()                             # The computer at home is restarted.
        assert router.rules() == 0, 'the port stayed open'
        other.until(lambda state: not state['reached'])
        service = Service(data)
        assert service.state()['tools']['homepc']['door']['waiting'] and router.rules() == 0, 'it opened by itself'
        act(service, 'door.again', agree=True)
        other.until(lambda state: state['reached'])
        assert other('tcp', port=here) == 'game hi', 'the same invitation does not fit after a restart'
        passed.append('one press opens it again after a restart')

        assert other('hold', port=here) == 'game hi'
        other.send('end')
        time.sleep(1)
        act(service, 'door.stop')
        assert other.read()[0] == 'ended' and router.rules() == 0
        passed.append('turned off: the open line has ended and the port is closed')

        # The page counts in hours. The shortest time of the program itself is a minute.
        made_short = service._home_door.admit('Boris', 'other', (('tcp', GAME), ('udp', BEDROCK)), door.MIN_SECONDS)
        end = made_short['expires']
        rows = {row['protocol']: row['here'] for row in other('open', code=made_short['code'])['ports']}
        assert other('tcp', port=rows['tcp']) == 'game hi' and other('udp', port=rows['udp']) == 'bedrock hi'
        assert other('lie', target=f'127.0.0.1:{NEXT}') == ['', '']
        assert time.time() < end - 1, 'this machine is too slow for the check'
        assert other('hold', port=rows['tcp']) == 'game hi'
        how, at = other('end')
        assert how == 'ended' and -1 < at - end < 5, ('the line ended at the wrong moment', at - end)
        other.until(lambda state: not state['running'])
        assert router.rules() == 4, 'the hour of Anna is not over'
        act(service, 'door.remove', guest=made['guest'])
        for _ in range(100):
            if router.rules() == 0:
                break
            time.sleep(.1)
        assert router.rules() == 0 and not service.state()['tools']['homepc']['door']['running']
        passed.append('TCP and UDP until the named moment (%.1f s after it), then the port of the router is closed' % (at - end))
        assert door.kept(data)
    finally:
        service.close()
        other.child.stdin.close()
        other.child.wait(30)
    assert not base.run('pgrep', '-x', 'mihomo.*', check=False), 'a core stayed'
    return passed


def expired(*_):
    raise TimeoutError(f'stopped after {LIMIT} seconds')


def home(data):
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(LIMIT)
    with tempfile.TemporaryDirectory() as folder:
        router, internet = base.Router(folder), base.role(NET, '--site')
        try:
            assert internet.stdout.readline() == 'ready\n'
            print(json.dumps(dict(passed=check(router, Path(data))), indent=1))
        except BaseException:
            print((Path(folder) / 'log').read_text()[-3000:] if (Path(folder) / 'log').exists() else '', file=sys.stderr)
            raise
        finally:
            router.stop()
            internet.kill()
            internet.wait()


def main():
    roles = {'--home': home, '--guest': guest}
    if sys.argv[1:] and sys.argv[1] in roles:
        return roles[sys.argv[1]](*sys.argv[2:])
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('This check changes the network. It runs only on a disposable GitHub Actions machine.')
    if not sys.platform.startswith('linux') or os.geteuid():
        raise SystemExit('Run it as root on Linux.')
    if len(sys.argv) != 3 or sys.argv[1] != '--core':
        raise SystemExit('Name the data folder of the core: --core DATA')
    data = Path(sys.argv[2]).resolve()
    shutil.copytree(data, str(data) + '-guest', dirs_exist_ok=True)
    made = not Path('/etc/netns').exists()
    try:
        network()
        code = subprocess.run(['ip', 'netns', 'exec', HOME, sys.executable, str(Path(__file__).resolve()), '--home', str(data)],
                              timeout=LIMIT + 60).returncode
    finally:
        for space in (HOME, ROUTER, NET, GUEST):
            for number in base.run('ip', 'netns', 'pids', space, check=False).split():
                os.kill(int(number), signal.SIGKILL)
            base.run('ip', 'netns', 'del', space, check=False)
            shutil.rmtree(Path('/etc/netns', space), ignore_errors=True)
        if made and Path('/etc/netns').exists():
            Path('/etc/netns').rmdir()
    if code:
        raise SystemExit(code)


if __name__ == '__main__':
    main()
