#!/usr/bin/env python3
"""OpenVPN files against the real OpenVPN server, on a disposable machine.

Every way a client file can be protected gets a server of its own from the official program. The client file is read by
`nodes/openvpn.py`, and the pinned core of the application makes the connection. A web page, a name server and an echo of
datagrams exist only behind each tunnel, and the page says which address asked: the answer proves the way.

    sudo GITHUB_ACTIONS=true python3 packaging/native_checks/openvpn_real.py --core DATA [--openvpn PROGRAM] [--only NAME]

Needs root or an administrator for the adapter of the server. DATA is a folder where
`python -m proxy_workbench.vpn_distribution` installed the core. Runs on Linux, macOS and Windows, refuses to run outside
GitHub Actions, and nothing of it leaves the machine.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, suppress
import datetime
import http.client
import http.server
import ipaddress
import os
from pathlib import Path
import random
import shutil
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, rsa  # noqa: E402
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID  # noqa: E402

from proxy_workbench.unblock.connection import controller  # noqa: E402
from proxy_workbench.unblock.nodes import openvpn, profile  # noqa: E402
from proxy_workbench.vpn.distribution import resolve_pinned  # noqa: E402

WEB, ECHO, NAME = 8088, 8089, 'inside.office.test'
LOGIN, WORD, LOCK = 'some person', 'pass: "word"', 'key word'
BIG = os.urandom(3 << 20)
HIDDEN = 0x08000000 if os.name == 'nt' else 0


class Case(NamedTuple):
    name: str
    proto: str = 'udp'
    wrap: str = ''                  # tls-auth, tls-auth without a direction, tls-crypt, tls-crypt-v2
    login: bool = False
    certificate: bool = True
    server: str = ''                # more lines of the server
    client: str = ''                # more lines of the client file
    rsa: bool = False
    locked: bool = False
    works: bool = True
    rekey: bool = False
    dead_first: bool = False        # the first place of the file has no server
    forged: str = ''                # whose certificate the server shows
    word: str = WORD
    topology: str = 'subnet'        # net30 gives out pairs of addresses, as every server did by itself until 2.7


CASES = (
    Case('udp, certificate'),
    Case('tcp, certificate, RSA', proto='tcp', rsa=True),
    Case('udp, tls-auth', wrap='tls-auth', server='auth SHA256', client='auth SHA256'),
    Case('tcp, tls-auth, no direction', proto='tcp', wrap='tls-auth both', server='auth SHA512', client='auth SHA512'),
    Case('udp, tls-crypt', wrap='tls-crypt'),
    Case('tcp, tls-crypt', proto='tcp', wrap='tls-crypt'),
    Case('udp, tls-crypt-v2', wrap='tls-crypt-v2'),
    Case('tcp, tls-crypt-v2', proto='tcp', wrap='tls-crypt-v2'),
    Case('udp, login', login=True, certificate=False),
    Case('tcp, login and certificate, tls-crypt', proto='tcp', wrap='tls-crypt', login=True),
    Case('udp, locked key', locked=True),
    Case('udp, AES-128-CBC and SHA256', server='data-ciphers AES-128-CBC\nauth SHA256', client='cipher AES-128-CBC\nauth SHA256'),
    Case('udp, AES-256-CBC of an old file', server='data-ciphers AES-256-CBC', client='cipher AES-256-CBC'),
    Case('udp, old cipher in the file', client='cipher BF-CBC'),
    Case('udp, ChaCha20', server='data-ciphers CHACHA20-POLY1305', client='data-ciphers CHACHA20-POLY1305'),
    Case('udp, comp-lzo', server='allow-compression yes\ncomp-lzo adaptive', client='comp-lzo'),
    Case('udp, comp-lzo no', server='allow-compression yes\ncomp-lzo no', client='comp-lzo no'),
    Case('udp, compress stub-v2', server='allow-compression yes\ncompress stub-v2', client='compress stub-v2'),
    Case('udp, new keys every 12 seconds', rekey=True, server='reneg-sec 12'),
    Case('tcp, the first place is silent', proto='tcp', dead_first=True),
    Case('udp, the first place is silent', dead_first=True),
    Case('udp, login, addresses in pairs', login=True, certificate=False, topology='net30'),
    Case('wrong password', login=True, certificate=False, word='other', works=False),
    Case('server of another authority', forged='other', works=False),
    Case('server with a certificate of a person', forged='person', works=False),
)


# --- Certificates -----------------------------------------------------------

def _name(text):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])


def certificate(name, authority=None, usage=None, small=False):
    key = rsa.generate_private_key(65537, 2048) if small else ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    issuer, signer = (authority[0].subject, authority[1]) if authority else (_name(name), key)
    made = (x509.CertificateBuilder().subject_name(_name(name)).issuer_name(issuer).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=5))
            .add_extension(x509.BasicConstraints(ca=authority is None, path_length=None), True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), False))
    usages = dict.fromkeys(('digital_signature', 'content_commitment', 'key_encipherment', 'data_encipherment', 'key_agreement',
                            'key_cert_sign', 'crl_sign', 'encipher_only', 'decipher_only'), False)
    usages.update(dict(digital_signature=True) if authority else dict(key_cert_sign=True, crl_sign=True))
    made = made.add_extension(x509.KeyUsage(**usages), True)
    if usage:
        made = made.add_extension(x509.ExtendedKeyUsage([usage]), False)
    return made.sign(signer, hashes.SHA256()), key


def text_of(item, password=None):
    if isinstance(item, x509.Certificate):
        return item.public_bytes(serialization.Encoding.PEM).decode()
    lock = serialization.BestAvailableEncryption(password.encode()) if password else serialization.NoEncryption()
    return item.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, lock).decode()


# --- What exists only behind the tunnel --------------------------------------

class Web(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    asked = []

    def do_GET(self):
        self.asked.append(self.client_address[0])
        body = b'' if 'generate_204' in self.path else BIG if 'big' in self.path else self.client_address[0].encode()
        self.send_response(200 if body else 204)
        if body:
            self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):                  # This is what the core asks when it measures a server.
        self.asked.append(self.client_address[0])
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        left = size = int(self.headers['Content-Length'])
        while left and (part := self.rfile.read(min(left, 65536))):
            left -= len(part)
        body = str(size - left).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        sock.sendto(data + b' from inside', self.client_address)


class Names(socketserver.BaseRequestHandler):
    """Every name below `test` is the server itself. The others are looked up by this machine."""
    def handle(self):
        data, sock = self.request
        at, labels = 12, []
        while data[at]:
            labels.append(data[at + 1:at + 1 + data[at]].decode('ascii', 'replace'))
            at += 1 + data[at]
        end, kind, place = at + 5, struct.unpack('>H', data[at + 1:at + 3])[0], self.server.server_address[0]
        if labels[-1:] != ['test'] and kind == 1:
            with suppress(OSError):
                place = socket.getaddrinfo('.'.join(labels), 0, socket.AF_INET)[0][4][0]
        answer = b'\xc0\x0c\0\1\0\1\0\0\0\5\0\4' + socket.inet_aton(place) if kind == 1 else b''
        sock.sendto(data[:2] + b'\x81\x80\0\1' + struct.pack('>H', bool(answer)) + b'\0\0\0\0' + data[12:end] + answer,
                    self.client_address)


class Udp(socketserver.ThreadingUDPServer):
    daemon_threads = allow_reuse_address = True


class Http(http.server.ThreadingHTTPServer):
    daemon_threads = allow_reuse_address = True


def waiting(what, seconds, step=.3):
    """The answer of `what`, asked until it is there. Its last failure otherwise."""
    end, last = time.monotonic() + seconds, None
    while time.monotonic() < end:
        try:
            if (found := what()) is not None:
                return found
        except OSError as exc:
            last = exc
        time.sleep(step)
    raise SystemExit(f'nothing happened within {seconds} s: {last}')


def free_port(kind=socket.SOCK_STREAM):
    """Below the numbers that a system gives to outgoing connections. One of those was taken now and then before the core came."""
    while True:
        number = random.randint(20000, 31000)
        with socket.socket(socket.AF_INET, kind) as probe, suppress(OSError):
            probe.bind(('127.0.0.1', number))
            return number


# --- One case ---------------------------------------------------------------

class Lab:
    def __init__(self, folder, program, data, before=()):
        self.folder, self.program, self.data, self.before, self.mute = folder, program, data, before, []
        self.core = str(resolve_pinned(data)[0])
        self.version = subprocess.run([program, '--version'], capture_output=True, text=True, timeout=60).stdout.split('\n')[0]
        self.ca = certificate('Example office CA')
        self.server = certificate('server', self.ca, ExtendedKeyUsageOID.SERVER_AUTH)
        self.person = certificate('person', self.ca, ExtendedKeyUsageOID.CLIENT_AUTH)
        self.rsa = certificate('person with RSA', self.ca, ExtendedKeyUsageOID.CLIENT_AUTH, small=True)
        self.other = certificate('Another CA')
        self.forged = dict(other=certificate('server', self.other, ExtendedKeyUsageOID.SERVER_AUTH), person=self.person)
        self.auth = folder / 'auth.py'
        self.auth.write_text('import sys\nrows = open(sys.argv[1], encoding="utf-8").read().split("\\n")\n'
                             f'sys.exit(rows[:2] != [{LOGIN!r}, {WORD!r}])\n', encoding='utf-8')
        self.key('secret', self.folder / 'static.key')
        self.key('tls-crypt-v2-server', self.folder / 'v2.server')
        subprocess.run([program, '--tls-crypt-v2', str(self.folder / 'v2.server'), '--genkey', 'tls-crypt-v2-client',
                        str(self.folder / 'v2.client')], check=True, capture_output=True, timeout=60, creationflags=HIDDEN)

    def key(self, kind, path):
        subprocess.run([self.program, '--genkey', kind, str(path)], check=True, capture_output=True, timeout=60, creationflags=HIDDEN)

    def path(self, name, text):
        path = self.folder / name
        path.write_text(text, encoding='utf-8', newline='\n')
        path.chmod(0o600)
        return path.as_posix()

    def silent(self):
        """A port that takes everything and answers nothing, like a network that throws such packets away."""
        port = free_port()
        for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM):
            self.mute.append(socket.socket(socket.AF_INET, kind))
            self.mute[-1].bind(('127.0.0.1', port))
        self.mute[-1].listen(8)
        return port

    def files(self, case, number, port):
        """(the configuration of the server, the client file as somebody would get it)."""
        net, static = f'10.{60 + number}.0', (self.folder / 'static.key').read_text()
        shown = self.forged.get(case.forged, self.server)
        server = ['mode server', 'tls-server', 'dev tun', f'topology {case.topology}', f'server {net}.0 255.255.255.0',
                  'local 127.0.0.1', f'port {port}', f'proto {"tcp-server" if case.proto == "tcp" else "udp"}', 'dh none',
                  'keepalive 5 60', 'verb 4', 'duplicate-cn', 'push "redirect-gateway def1"', f'push "dhcp-option DNS {net}.1"',
                  f'ca "{self.path("ca.pem", text_of(self.ca[0]))}"', f'cert "{self.path("server.pem", text_of(shown[0]))}"',
                  f'key "{self.path("server.key", text_of(shown[1]))}"', case.server]
        places = [f'remote 127.0.0.1 {self.silent()}'] if case.dead_first else []
        client = ['client', 'dev tun', f'proto {case.proto}', *places, f'remote 127.0.0.1 {port}', 'resolv-retry infinite', 'nobind',
                  'persist-key', 'persist-tun', 'remote-cert-tls server', 'verb 3', f'dhcp-option DNS {net}.1', case.client,
                  f'<ca>\n{text_of(self.ca[0])}</ca>']
        if case.certificate:
            who = self.rsa if case.rsa else self.person
            client += [f'<cert>\n{text_of(who[0])}</cert>', f'<key>\n{text_of(who[1], LOCK if case.locked else None)}</key>']
        else:
            server.append('verify-client-cert none')
        if case.login:
            python = Path(sys.executable).as_posix()
            server += ['script-security 2', f'auth-user-pass-verify "{python} {self.auth.as_posix()}" via-file',
                       *(['username-as-common-name'] if not case.certificate else [])]
            client.append('auth-user-pass')
        static_path = (self.folder / 'static.key').as_posix()
        if case.wrap.startswith('tls-auth'):
            both = case.wrap.endswith('both')
            server.append(f'tls-auth "{static_path}"{"" if both else " 0"}')
            client += [*([] if both else ['key-direction 1']), f'<tls-auth>\n{static}</tls-auth>']
        elif case.wrap == 'tls-crypt':
            server.append(f'tls-crypt "{static_path}"')
            client.append(f'<tls-crypt>\n{static}</tls-crypt>')
        elif case.wrap == 'tls-crypt-v2':
            server.append(f'tls-crypt-v2 "{(self.folder / "v2.server").as_posix()}"')
            client.append(f'<tls-crypt-v2>\n{(self.folder / "v2.client").read_text()}</tls-crypt-v2>')
        if sys.platform == 'win32':
            # The adapter asks its own little DHCP server otherwise, and then goes without an address now and then.
            server += ['ip-win32 netsh', *(['windows-driver tap-windows6'] if ' 2.6' in self.version else [])]
        return '\n'.join(filter(None, server)) + '\n', '\n'.join(filter(None, client)) + '\n'

    @contextmanager
    def serving(self, case, number):
        """The server of one case with everything behind it. Gives the text of the client file and the address inside."""
        port = free_port(socket.SOCK_DGRAM if case.proto == 'udp' else socket.SOCK_STREAM)
        server, client = self.files(case, number, port)
        inside, log = f'10.{60 + number}.0.1', self.folder / f'server-{number}.log'
        with log.open('w') as out:
            process = subprocess.Popen([*self.before, self.program, '--config', self.path(f'server-{number}.conf', server)], stdout=out,
                                       stderr=subprocess.STDOUT, creationflags=HIDDEN)
        stop = [process.kill]
        try:
            def up():
                if process.poll() is not None:
                    raise SystemExit('the server has ended')
                return True if 'Initialization Sequence Completed' in log.read_text(errors='replace') else None
            waiting(up, 90)
            Web.asked.clear()
            for kind, handler, number_ in ((Http, Web, WEB), (Udp, Echo, ECHO), (Udp, Names, 53)):
                listener = waiting(lambda k=kind, h=handler, n=number_: k((inside, n), h), 30)
                threading.Thread(target=listener.serve_forever, daemon=True).start()
                stop.append(lambda this=listener: (this.shutdown(), this.server_close()))
            yield client, inside
        except BaseException:
            print('\n'.join(log.read_text(errors='replace').split('\n')[-45:]), flush=True)
            raise
        finally:
            for action in reversed(stop):
                with suppress(Exception):
                    action()
            process.wait(20)

    def run(self, case, number):
        with self.serving(case, number) as (client, inside):
            found = openvpn.read(client)
            assert (found.login, found.key_password) == (case.login, case.locked), found
            return self.ask(case, openvpn.build(
                found, case.name, username=LOGIN if case.login else '', password=case.word if case.login else '',
                key_password=LOCK if case.locked else ''), inside)

    def ask(self, case, nodes, inside):
        """First the check every server of the program goes through, then the document of a connection."""
        url, began = f'http://{inside}:{WEB}/generate_204', time.monotonic()
        # Of several places the first one that answers is taken, as `servers.first` does it.
        rows = controller.check(self.data, nodes, url=url, **(dict(timeout=8, want=1) if case.dead_first else dict(timeout=20)))
        took, good = time.monotonic() - began, [row.node for row in rows if row.ok]
        if not case.works:
            assert not good and not Web.asked, 'a server that must be refused was accepted'
            return f'refused in {took:.1f} s ({rows[0].code})'
        assert good == nodes[-1:], [row.code for row in rows]
        mixed, folder = free_port(), self.folder / f'run-{mixed_name(case)}'
        folder.mkdir()
        options = profile.Options(direct_private=False, test_url=url)
        document = dict(profile.build(good, options, mixed_port=mixed), **{'log-level': 'warning'})     # To say why it does not run.
        (folder / 'config.yaml').write_bytes(profile.encode(document))
        with (folder / 'core.log').open('w') as out:
            core = subprocess.Popen([self.core, '-d', str(folder), '-f', str(folder / 'config.yaml')], stdout=out,
                                    stderr=subprocess.STDOUT, creationflags=HIDDEN)
        try:
            who = waiting(lambda: get(mixed, inside, '/who') or None, 60).decode()
            assert ipaddress.ip_address(who) in ipaddress.ip_network(f'{inside}/24', strict=False) and who != inside, who
            named = get(mixed, NAME, '/who').decode()
            assert named == who, named
            began = time.monotonic()
            assert get(mixed, inside, '/big') == BIG
            speed = len(BIG) * 8 / 1e6 / (time.monotonic() - began)
            assert post(mixed, inside, BIG) == str(len(BIG)).encode()
            echo = waiting(lambda: datagram(mixed, inside), 15)
            assert echo == b'hello from inside', echo
            rekeyed = ''
            if case.rekey:
                for _ in range(35):
                    assert get(mixed, inside, '/who').decode() == who
                    time.sleep(1)
                rekeyed = ', 35 questions in 35 s while the keys changed'
            return f'checked in {took:.1f} s, seen as {who}, a name, {speed:.0f} Mbit/s, upload, datagrams{rekeyed}'
        except BaseException:
            print(f'port {mixed}, the core has ended: {core.poll()}', (folder / 'core.log').read_text(errors='replace')[-3000:], flush=True)
            raise
        finally:
            core.kill()
            core.wait(10)


def mixed_name(case):
    return ''.join(letter for letter in case.name if letter.isalnum())


def get(mixed, host, path):
    peer = http.client.HTTPConnection('127.0.0.1', mixed, timeout=40)
    try:
        peer.request('GET', f'http://{host}:{WEB}{path}', headers={'Connection': 'close'})
        answer = peer.getresponse()
        body = answer.read()
        if answer.status != 200:
            raise OSError(f'status {answer.status}')
        return body
    except http.client.HTTPException as exc:
        raise OSError(type(exc).__name__) from None
    finally:
        peer.close()


def post(mixed, host, body):
    peer = http.client.HTTPConnection('127.0.0.1', mixed, timeout=60)
    try:
        peer.request('POST', f'http://{host}:{WEB}/', body)
        return peer.getresponse().read()
    finally:
        peer.close()


def datagram(mixed, host):
    with socket.create_connection(('127.0.0.1', mixed), 10) as control:
        control.sendall(b'\5\1\0')
        assert control.recv(2) == b'\5\0'
        control.sendall(b'\5\3\0\1' + b'\0' * 6)
        answer = control.recv(32)
        relay = socket.inet_ntoa(answer[4:8]), struct.unpack('>H', answer[8:10])[0]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.settimeout(3)
            udp.sendto(b'\0\0\0\1' + socket.inet_aton(host) + struct.pack('>H', ECHO) + b'hello', relay)
            return udp.recv(4096)[10:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--core', type=Path, required=True)
    parser.add_argument('--openvpn', default=shutil.which('openvpn') or 'openvpn')
    parser.add_argument('--only', default='')
    parser.add_argument('--skip', action='append', default=[], help='a case this build of the server cannot offer')
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('This check makes network adapters. It runs only on a machine of GitHub.')
    failed = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        lab = Lab(Path(name).resolve(), args.openvpn, args.core.resolve())
        print(f'{lab.version}\n{sys.platform}, core {resolve_pinned(args.core.resolve())[2]}', flush=True)
        for number, case in enumerate(CASES):
            if args.only not in case.name or case.name in args.skip:
                continue
            try:
                print(f'ok    {case.name}: {lab.run(case, number)}', flush=True)
            except (Exception, SystemExit) as exc:
                failed.append(case.name)
                print(f'FAIL  {case.name}: {type(exc).__name__} {exc}', flush=True)
    if failed:
        raise SystemExit(f'{len(failed)} failed: {", ".join(failed)}')


if __name__ == '__main__':
    main()
