"""A hotel with its own Wi-Fi: the sign-in window of the application, with a real browser and a real server behind it.

    sudo -E python packaging/native_checks/hotel_linux.py --core DATA      # on a disposable GitHub machine

Two network namespaces are joined by a cable. In one lives the guest: the whole application, its pinned core and Chrome, as
an ordinary user. In the other one lives everything else: a router that answers for every address of the internet, a names
service, the sign-in page and a VPN server that can be reached only after the sign-in. The router looks at every packet of
the guest itself, so what has gone out is not known from the application.

The page of the hotel does its worst: it loads scripts of other sites, opens a call (WebRTC), a socket and a frame, and asks
the browser to look names up. The guest wants to stay offline without a server. First he connects in vain, then he opens the sign-in page. The
page presses its own button after some seconds, as a guest would. From then on nobody touches anything: the window has to
close, and the connection has to come. Two hotels are tried: one leads on by a redirect, the other one lies about names and
answers every page with its own.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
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

import split_tun                                                    # noqa: E402
from split_tun import CheckFailed, disposable, require, wait        # noqa: E402

GUEST, HOTEL = 'pwb-guest', 'pwb-hotel'
ROUTER, VPN_PORT = '10.77.0.1', 8388
DOOR, CHECK, TEST = 'wifi.harbor-hotel.example', 'example.com', 'cp.cloudflare.com'
#: After the sign-in these sites show a certificate. The guest knows who has signed it, as he would know a real one.
SITES = (CHECK, 'www.wikipedia.org', 'www.youtube.com', 'telegram.org', 'www.bbc.com', 'www.gstatic.com', 'www.mozilla.org',
         'signal.org', 'github.com', 'www.cloudflare.com', TEST)
TEXT = {False: ('en', 'Harbor Hotel', 'Guest Wi-Fi', 'Room number', 'Sign in'), True: ('ru', 'Отель «Гавань»', 'Wi-Fi для гостей', 'Номер комнаты', 'Войти')}
PAGE = '''<!doctype html><html lang="{0}"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{1}</title>
<link rel="dns-prefetch" href="//prefetch.spy.example"><style>
body{margin:0 auto;max-width:420px;padding:12vh 24px;font:18px/1.5 system-ui,sans-serif;color:#1c2b33;background:#f3efe6}h1{margin:0;font-size:32px}
p{margin:4px 0 28px;color:#5d6b73}input,button{box-sizing:border-box;width:100%;margin:8px 0 20px;padding:14px;border:1px solid #b9c2c7;border-radius:10px;font:inherit}
button{border:0;color:#fff;background:#1d5c7a;font-weight:600}iframe,img{display:none}</style>
<h1>{1}</h1><p>{2}</p><form method="post" action="/login"><label>{3}<input name="room"></label><button>{4}</button></form>
<script src="http://plain.spy.example/a.js" async></script><script src="https://cdn.spy.example/a.js" async></script>
<img src="http://93.184.255.9/pixel"><iframe src="https://frame.spy.example/"></iframe><script>
const call = new RTCPeerConnection({iceServers: [{urls: 'stun:93.184.255.10:3478'}]}); call.createDataChannel('x');
call.createOffer().then(offer => call.setLocalDescription(offer));
try { new WebSocket('wss://socket.spy.example/'); } catch {}
fetch('http://fetch.spy.example/').catch(() => 0);
document.forms[0].room.value = '12';
setTimeout(() => document.forms[0].submit(), 16000);</script>'''


def run(*argv, check=True):
    done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
    require(not check or not done.returncode, 'command_failed', f'{argv} {done.stdout.decode("utf-8", "replace")}')
    return done.stdout.decode('utf-8', 'replace')


# ---------------------------------------------------------------- the hotel and the internet behind it

class Town:
    """Every address on earth is here, and each name has one of its own."""

    def __init__(self, lies, book, secret):
        self.lies, self.book, self.signed, self.names, self.secret = lies, book, False, {}, secret
        self.lock = threading.Lock()

    def note(self, **row):
        with self.lock, self.book.open('a', encoding='utf-8') as out:
            out.write(json.dumps(dict(row, signed=self.signed)) + '\n')

    def address(self, name):
        if self.lies and not self.signed:
            return ROUTER                       # Such a hotel answers for every name with its own address.
        number = self.names.setdefault(name, len(self.names) + 1)
        return f'93.184.{number // 250}.{number % 250 + 1}'

    def packets(self):
        """Every packet of the guest: where to, and which name it asks for."""
        sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.ntohs(0x0800))
        sock.bind(('pwbh1', 0))
        seen = set()
        while True:
            data, (_, _, kind, *_) = sock.recvfrom(65535)
            if kind == 4 or len(data) < 28:     # 4: our own answer.
                continue
            start, proto, to = (data[0] & 15) * 4, data[9], socket.inet_ntoa(data[16:20])
            port = struct.unpack_from('!H', data, start + 2)[0] if proto in (6, 17) else 0
            name = ''
            if proto == 17 and port == 53:
                with suppress(IndexError, UnicodeDecodeError):
                    name, place = [], start + 20
                    while size := data[place]:
                        name.append(data[place + 1:place + 1 + size].decode('ascii').lower())
                        place += size + 1
                    name = '.'.join(name)
            row = (proto, to, port, name, self.signed)
            if row not in seen:
                seen.add(row)
                known = next((key for key, number in self.names.items() if to == f'93.184.{number // 250}.{number % 250 + 1}'), to)
                self.note(kind={6: 'tcp', 17: 'udp'}.get(proto, str(proto)), to=known, port=port, name=name)

    def resolver(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(('0.0.0.0', 53))
        while True:
            query, whence = sock.recvfrom(1500)
            with suppress(IndexError, UnicodeDecodeError, OSError):
                parts, place = [], 12
                while size := query[place]:
                    parts.append(query[place + 1:place + 1 + size].decode('ascii').lower())
                    place += size + 1
                kind, name = struct.unpack_from('!H', query, place + 1)[0], '.'.join(parts)
                found = [socket.inet_aton(self.address(name))] if kind == 1 else []
                sock.sendto(query[:2] + struct.pack('!5H', 0x8180, 1, len(found), 0, 0) + query[12:place + 5] + b''.join(
                    b'\xc0\x0c' + struct.pack('!2HIH', 1, 1, 5, 4) + item for item in found), whence)

    def serve(self, sock):
        sock.settimeout(10)
        with suppress(OSError, ValueError, IndexError), sock:
            data = b''
            while b'\r\n\r\n' not in data:
                part = sock.recv(4096)
                if not part:
                    return
                data += part
            head, _, sent = data.partition(b'\r\n\r\n')
            lines = head.decode('latin-1').split('\r\n')
            method, path, _ = lines[0].split(' ')
            fields = {name.lower(): value.strip() for name, _, value in (line.partition(':') for line in lines[1:])}
            while len(sent) < int(fields.get('content-length', 0)):
                sent += sock.recv(4096)
            host = fields.get('host', '')
            self.note(kind='page', to=host, port=80, name=path, method=method)
            sock.sendall(self.page(host, method, path, sent))

    def page(self, host, method, path, sent):
        def answer(text, status='200 OK', *more):
            body = text.encode()
            return ('\r\n'.join([f'HTTP/1.1 {status}', 'Content-Type: text/html', f'Content-Length: {len(body)}', 'Connection: close',
                                 *more, '', ''])).encode() + body
        if host == DOOR:
            if method == 'POST' and b'room=12' in sent:
                self.signed = True
                return answer('Welcome')
            text = PAGE
            for number, word in enumerate(TEXT[self.lies]):
                text = text.replace('{%d}' % number, word)
            return answer(text)
        if self.signed:
            if path == '/generate_204':
                return b'HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n'
            return answer('<title>Example Domain</title>' if host == CHECK else 'the internet')
        if self.lies:
            return answer(f'<meta http-equiv="refresh" content="1; url=http://{DOOR}/start">')
        return answer('', '302 Found', f'Location: http://{DOOR}/start')

    def door(self, port, serve):
        sock = socket.create_server(('0.0.0.0', port), backlog=100)
        while True:
            found, _ = sock.accept()
            threading.Thread(target=serve, args=(found,), daemon=True).start()

    def closed(self, sock):
        with suppress(OSError):
            if not self.signed:                 # No router has a certificate for the names of others.
                return sock.close()
            sock.settimeout(10)
            self.serve(self.secret.wrap_socket(sock, server_side=True))


def hotel(lies, book, binary, password):
    """The router and the internet, in a namespace of its own, until somebody ends it."""
    authority = split_tun.Authority(Path(book).parent, SITES)
    os.chmod(authority.root, 0o644)
    town = Town(lies, Path(book), authority.server)
    for work in (town.packets, town.resolver, lambda: town.door(80, town.serve), lambda: town.door(443, town.closed)):
        threading.Thread(target=work, daemon=True).start()
    while not town.signed:
        time.sleep(.1)
    config = json.dumps({
        'mode': 'rule', 'allow-lan': True, 'ipv6': False, 'log-level': 'warning', 'geo-auto-update': False, 'dns': {'enable': False},
        'profile': {'store-selected': False}, 'rules': ['MATCH,DIRECT'],
        'listeners': [dict(name='vpn', type='shadowsocks', listen='0.0.0.0', port=VPN_PORT, cipher='aes-256-gcm', password=password)]})
    with tempfile.TemporaryDirectory() as home:
        core = subprocess.Popen([binary, '-d', home, '-f', '-'], stdin=subprocess.PIPE, stdout=sys.stderr, stderr=sys.stderr)
        core.stdin.write(config.encode())
        core.stdin.close()
        core.wait()


# ---------------------------------------------------------------- the guest

def guest(data, password, picture):
    """The application of the guest, as an ordinary user. The last line of its output is the report."""
    import base64
    import certifi
    place, bundle = certifi.where(), Path(data) / 'known.pem'
    bundle.write_text(Path(place).read_text(encoding='ascii') + (Path(data).parent / 'root.pem').read_text(encoding='ascii'), encoding='ascii')
    certifi.where = certifi.core.where = lambda: str(bundle)
    from proxy_workbench.gateway import launch_browser
    from proxy_workbench.unblock.service.service import Service

    def say(text):
        print(f'{time.strftime("%H:%M:%S")} {text}', file=sys.stderr, flush=True)

    started, launch = [], launch_browser.launch_isolated

    def launched(*args):
        started.append(launch(*args))
        return started[-1]
    launch_browser.launch_isolated = launched
    found = Service(Path(data), extra=dict(test_url=f'http://{TEST}/generate_204')).open()
    try:
        def act(action, **fields):
            reply = found.act(dict(action=action, **fields))
            require(reply.get('ok'), f'refused_{action}', str(reply))
            return reply

        def state():
            return act('state')
        account = base64.urlsafe_b64encode(f'aes-256-gcm:{password}'.encode()).decode().rstrip('=')
        act('add', text=f'ss://{account}@93.184.255.77:{VPN_PORT}#Home')
        act('save_options', kill_switch=True, system_proxy=False, allow_public=False, use_warp=False, use_tor=False)
        act('auto.start', kill_switch=True, system_proxy=False, allow_public=False)
        wait(lambda: not state()['auto']['running'], 'search_never_ends', 150, 1)
        before = state()
        say(f'in vain: {before["auto"]["code"]} {before["session"]["reason"]}')
        require(before['session']['phase'] != 'connected', 'connected_before_the_sign_in')
        told = act('health.check', agree=True)
        require(told['first']['action'] == 'open_sign_in', 'self_check_does_not_lead_to_the_page', str(told['first']))
        require(before['session']['reason'] == 'sign_in_first', 'the_page_was_not_noticed', str(before['auto']))
        refused = found.act(dict(action='sign_in.start'))
        require(refused.get('code') == 'shows_address', 'opened_without_a_yes', str(refused))
        view = act('sign_in.start', agree=True)
        say(f'window: {view}')
        require(view['state'] == 'running' and not view['own'], 'no_window', str(view))
        process, folder = started[0]
        if picture != '-':                      # The window as the guest sees it, for the guide about hotels.
            time.sleep(11)
            run('import', '-window', 'root', picture)
        asked = set()

        def ended():
            now = act('sign_in.status')
            asked.update(now['asked'])
            return None if now['active'] else now
        view = wait(ended, 'window_never_closes', 90, .3)
        say(f'after the sign-in: {view}')
        require(view['state'] == 'signed_in' and view['goes_on'], 'sign_in_not_noticed', str(view))
        require(process.poll() is not None and not Path(folder.name).exists(), 'window_left_something')
        try:
            wait(lambda: state()['session']['phase'] == 'connected', 'connection_did_not_come_back', 120, .5)
        except CheckFailed as exc:
            exc.detail = json.dumps({key: value for key, value in state().items() if key in ('session', 'auto', 'events', 'truth')}, default=str)[-4000:]
            raise
        now = state()['session']
        say(f'connected: {now["current"]["name"]}')
        print(json.dumps(dict(reason=before['session']['reason'], asked=sorted(asked), connected=now['current']['name'], port=now['port'])))
    finally:
        found.close()


# ---------------------------------------------------------------- both of them

def stay(lies, core, user, pictures):
    from proxy_workbench.vpn import distribution
    binary, password = str(distribution.resolve_pinned(core)[0]), secrets.token_hex(16)
    with tempfile.TemporaryDirectory(prefix='pwb-hotel-') as work:
        os.chmod(work, 0o755)
        book, data = Path(work) / 'book', Path(work) / 'data'
        book.touch()
        shutil.copytree(core, data)
        run('chown', '-R', user.pw_name, str(data))
        for name, server in ((GUEST, ROUTER), (HOTEL, '127.0.0.1')):
            place = Path('/etc/netns') / name
            place.mkdir(parents=True, exist_ok=True)
            (place / 'resolv.conf').write_text(f'nameserver {server}\noptions timeout:2 attempts:2\n')
            (place / 'nsswitch.conf').write_text('hosts: files dns\n')
            run('ip', 'netns', 'add', name)
        town = None
        try:
            run('ip', 'link', 'add', 'pwbh0', 'netns', GUEST, 'type', 'veth', 'peer', 'name', 'pwbh1', 'netns', HOTEL)
            for name, card, address in ((GUEST, 'pwbh0', '10.77.0.2/24'), (HOTEL, 'pwbh1', ROUTER + '/24')):
                inside = 'ip', '-n', name
                run('ip', 'netns', 'exec', name, 'sysctl', '-qw', 'net.ipv6.conf.all.disable_ipv6=1')
                run(*inside, 'addr', 'add', address, 'dev', card)
                run(*inside, 'link', 'set', 'lo', 'up')
                run(*inside, 'link', 'set', card, 'up')
            run('ip', '-n', GUEST, 'route', 'add', 'default', 'via', ROUTER)
            run('ip', '-n', HOTEL, 'route', 'add', 'local', '0.0.0.0/0', 'dev', 'lo')       # Every address is this router.
            town = subprocess.Popen(['ip', 'netns', 'exec', HOTEL, sys.executable, '-B', __file__, '--hotel', str(book), binary, password,
                                     *(['--lies'] if lies else [])], stdin=subprocess.DEVNULL)
            time.sleep(2)
            require(town.poll() is None, 'hotel_is_closed')
            env = [f'{name}={os.environ[name]}' for name in ('DISPLAY', 'XAUTHORITY', 'GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT') if name in os.environ]
            done = subprocess.run(
                ['ip', 'netns', 'exec', GUEST, 'sudo', '-u', user.pw_name, 'env', *env, f'HOME={user.pw_dir}', f'XDG_RUNTIME_DIR={work}/none',
                 'PYTHONUTF8=1', 'PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring', sys.executable, '-B', __file__, '--guest', str(data), password,
                 str(data / 'window.png') if pictures else '-'],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=420)
            rows = [json.loads(line) for line in book.read_text().splitlines()]
            require(not done.returncode, 'guest_is_not_happy', json.dumps(rows[-60:]))
            report = json.loads(done.stdout.decode().strip().splitlines()[-1])
            if pictures:
                pictures.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(data / 'window.png', pictures / f'hotel-window.{TEXT[lies][0]}.png')
        finally:
            if town is not None:
                town.kill()
                town.wait(10)
            for name in (GUEST, HOTEL):
                run('ip', 'netns', 'del', name, check=False)
                shutil.rmtree(Path('/etc/netns') / name, ignore_errors=True)
    return judge(rows, report)


def judge(rows, report):
    """What the router has seen of the window: between the first look at the sign-in page and the sign-in itself."""
    pages = [row for row in rows if row['kind'] == 'page']
    first = next((index for index, row in enumerate(rows) if row['kind'] == 'page' and row['to'] == DOOR), None)
    require(first is not None, 'sign_in_page_never_opened', str(pages[-20:]))
    last = next(index for index, row in enumerate(rows) if row['kind'] == 'page' and row.get('method') == 'POST')
    window = rows[first:last + 1]
    spies = [row for row in rows if 'spy' in json.dumps(row) or row['to'].startswith('93.184.255.') and row['port'] != VPN_PORT]
    require(not spies, 'the_page_has_reached_others', str(spies))
    allowed = {DOOR, CHECK, 'connectivitycheck.gstatic.com', ROUTER}
    # A browser joins a group for the names of its own cable. Such a packet reaches nobody behind the router.
    window = [row for row in window if not row['to'].startswith('224.0.0.')]
    strange = [row for row in window if row['to'] not in allowed or row['name'] and row['port'] == 53 and row['name'] not in allowed]
    require(not strange, 'something_else_went_out', str(strange))
    require({'cdn.spy.example', 'plain.spy.example'} & set(report['asked']), 'the_page_has_not_asked_for_others', str(report))
    return dict(report, went_out=sorted({row['name'] or row['to'] for row in window if row['port'] in (53, 80)}), packets=len(rows))


def check(core, pictures=None):
    disposable(('linux',))
    require(not os.geteuid(), 'administrator_required')
    user = pwd.getpwnam(os.environ.get('SUDO_USER') or 'runner')
    return dict(ok=True, redirect=stay(False, core, user, pictures), lies=stay(True, core, user, pictures))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--core', type=Path, help='folder with the pinned core, see proxy_workbench.vpn_distribution')
    parser.add_argument('--pictures', type=Path, help='folder for pictures of the window')
    parser.add_argument('--hotel', nargs=3, help=argparse.SUPPRESS)
    parser.add_argument('--guest', nargs=3, help=argparse.SUPPRESS)
    parser.add_argument('--lies', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.hotel:
        return hotel(args.lies, *args.hotel)
    if args.guest:
        disposable(('linux',))
        try:
            return guest(*args.guest)
        except CheckFailed as exc:
            print(exc.code, exc.detail, file=sys.stderr)
            return 1
    return split_tun.finish('Sign-in page of a hotel', lambda: check(args.core, args.pictures))


if __name__ == '__main__':
    raise SystemExit(main())
