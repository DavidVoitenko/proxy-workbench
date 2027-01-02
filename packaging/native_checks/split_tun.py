"""Load exported split profiles in a real system tunnel on a disposable GitHub machine.

Seven local nodes cover the six supported protocols. Nobody answers at the
approved address here, so a reply proves the whole way: application, system
route, tunnel, encrypted node, test exit. The other native checks reuse the
guard, the certificates and the small TLS service from this file.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import ExitStack, suppress
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import queue
import secrets
import shutil
import signal
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import unittest
from urllib.parse import quote
import uuid

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LOCAL = '127.0.0.1'
NODE_IP = '93.184.216.34'     # a temporary loopback alias, never contacted outside
TARGET_IP = '93.184.216.35'   # routed into the tunnel, assigned to nothing
CONTROL_IP = '93.184.216.36'  # must keep the ordinary route. No packet is sent to it
NODE_NAME = 'node.pwb-check.test'
SERVICE_NAME = 'service.pwb-check.test'
KINDS = ('vless', 'vmess', 'trojan', 'ss', 'ss2022', 'hysteria2', 'tuic')
LIMIT = 900
_KEYCHAIN = '/Library/Keychains/System.keychain'
_TRUST_RIGHT = 'com.apple.trust-settings.admin'
_HEAD = 8192


class CheckFailed(RuntimeError):
    """A fixed code for the report. The detail goes to the job log only."""

    def __init__(self, code, detail=''):
        super().__init__(code)
        self.code, self.detail = code, detail


def require(condition, code, detail=''):
    if not condition:
        raise CheckFailed(code, detail)


def disposable(platforms, environ=None, platform=None):
    """A self-hosted runner also sets GITHUB_ACTIONS and can be somebody's own computer."""
    environ = os.environ if environ is None else environ
    require(environ.get('GITHUB_ACTIONS') == 'true' and environ.get('RUNNER_ENVIRONMENT') == 'github-hosted',
            'disposable_machine_required')
    require((sys.platform if platform is None else platform) in platforms, 'unsupported_platform')


def wait(probe, code, seconds=20, pause=.1):
    deadline = time.monotonic() + seconds
    while True:
        result = probe()
        if result:
            return result
        require(time.monotonic() < deadline, code)
        time.sleep(pause)


# ---------------------------------------------------------------- guard process

def _command(argv, stdin=None, seconds=60):
    try:
        done = subprocess.run(argv, input=(stdin or '').encode('utf-8'), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=seconds)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, type(exc).__name__
    return done.returncode, done.stdout[-600:].decode('utf-8', 'replace').strip()


def _interrupt(child):
    """Let the core remove its own adapter and routes before it is killed."""
    with suppress(OSError, ValueError):
        child.send_signal(signal.CTRL_BREAK_EVENT if os.name == 'nt' else signal.SIGTERM)
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            pass
    if child.poll() is None:
        child.kill()
        child.wait(timeout=8)


class Guard:
    """Owns every change to the machine and takes them back in reverse order."""

    pause = 1  # seconds between two attempts to undo one change
    reading = 20  # seconds for a new core to take its configuration

    def __init__(self):
        self.changes = []
        self.cores = {}

    def handle(self, request):
        operation = {'change': self.change, 'forget': self.forget,
                     'start': self.start, 'stop': self.stop}[request.pop('op')]
        try:
            return operation(**request)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
            return dict(ok=False, code='guard_error', detail=type(exc).__name__)

    def change(self, label, do, undo, *, stdin=None, undo_stdin=None, attempts=1, seconds=60):
        # Remember the way back first. A failed command can still leave a trace.
        entry = dict(label=label, undo=undo, stdin=undo_stdin, attempts=attempts, seconds=seconds, applied=not do)
        self.changes.append(entry)
        if do:
            code, detail = _command(do, stdin, seconds)
            if code:
                return dict(ok=False, code=label + '_failed', detail=detail)
            entry['applied'] = True
        return dict(ok=True)

    def forget(self, label):
        self.changes = [entry for entry in self.changes if entry['label'] != label]
        return dict(ok=True)

    def start(self, name, binary, digest, config):
        if name in self.cores:
            return dict(ok=False, code='already_started')
        if hashlib.sha256(Path(binary).read_bytes()).hexdigest() != digest:
            return dict(ok=False, code='core_changed')
        home = Path(tempfile.mkdtemp(prefix='pwb-core-'))
        flags = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else {}
        try:
            with (home / 'core.log').open('wb') as log:
                child = subprocess.Popen([binary, '-d', str(home), '-f', '-'], cwd=home, stdin=subprocess.PIPE,
                                         stdout=log, stderr=log, env=dict(os.environ, HOME=str(home)), **flags)
        except OSError:
            shutil.rmtree(home, ignore_errors=True)
            raise
        self.cores[name] = child, home
        # The configuration has test credentials. It never becomes a file. A
        # core that does not read the pipe must not hold up the time limit.
        written = []

        def feed():
            with suppress(OSError):
                with child.stdin as stream:
                    stream.write(base64.b64decode(config))
                written.append(True)

        writer = threading.Thread(target=feed, daemon=True)
        writer.start()
        writer.join(self.reading)
        if not written:
            return dict(ok=False, code='core_not_reading', detail=self.stop(name)['log'])
        return dict(ok=True, pid=child.pid)

    def stop(self, name):
        child, home = self.cores.pop(name)
        running = child.poll() is None
        if running:
            _interrupt(child)
        tail = (home / 'core.log').read_bytes()[-3000:].decode('utf-8', 'replace')
        shutil.rmtree(home, ignore_errors=True)
        return dict(ok=True, running=running, log=tail)

    def restore(self):
        for name in reversed(list(self.cores)):
            with suppress(Exception):
                self.stop(name)
        left = []
        while self.changes:
            entry = self.changes.pop()
            clean = True
            for argv in entry['undo']:
                for attempt in range(entry['attempts']):
                    if attempt:
                        time.sleep(self.pause)
                    if not _command(argv, entry['stdin'], entry['seconds'])[0]:
                        break
                else:
                    clean = False
            if entry['applied'] and not clean:
                left.append(entry['label'])
        return left


def _stopped(*_):
    raise SystemExit(3)


def guard_loop(stream, out, limit):
    """One JSON request per line. A closed pipe, a signal or the time limit restores the machine."""
    guard = Guard()
    requests = queue.Queue()

    def read():
        with suppress(OSError, ValueError):
            for line in stream:
                requests.put(line)
        requests.put(None)

    def reply(message):
        print(json.dumps(message), file=out, flush=True)

    names = [name for name in ('SIGTERM', 'SIGINT', 'SIGHUP', 'SIGBREAK') if hasattr(signal, name)]
    for name in names:
        signal.signal(getattr(signal, name), _stopped)
    threading.Thread(target=read, daemon=True).start()
    deadline = time.monotonic() + limit
    expired, left = False, []
    try:
        while (left_time := deadline - time.monotonic()) > 0:
            line = requests.get(timeout=left_time)
            if line is None:
                break
            reply(guard.handle(json.loads(line)))
        else:
            expired = True
    except queue.Empty:
        expired = True
    finally:
        for name in names:
            signal.signal(getattr(signal, name), signal.SIG_IGN)
        left = guard.restore()
        with suppress(OSError, ValueError):
            reply(dict(ok=not left and not expired, restored=not left, left=left, expired=expired))
    return 1 if left else 0


def guard_command(limit):
    command = [sys.executable, '-B', str(Path(__file__).resolve()), '--guard', '--limit', str(limit)]
    if sys.platform == 'win32':
        return command
    # sudo clears the environment, and the guard repeats the disposable-machine check.
    flags = [f'{name}={os.environ.get(name, "")}' for name in ('GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT')]
    return ['/usr/bin/sudo', '-n', '/usr/bin/env', *flags, *command]


class Machine:
    """The caller's side of the guard. Leaving the block always restores the machine."""

    def __init__(self, *, limit=LIMIT, command=None):
        self.command = guard_command(limit) if command is None else command
        self.closing = None

    def __enter__(self):
        self.child = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      encoding='utf-8')
        return self

    def __exit__(self, kind, exc, trace):
        with self.child.stdout:
            with suppress(OSError):
                self.child.stdin.close()
            with suppress(OSError, ValueError):
                while self.closing is None and self._read():
                    pass
        with suppress(subprocess.TimeoutExpired):
            self.child.wait(timeout=30)
        left = ', '.join((self.closing or {}).get('left', ['unknown']))
        if left and kind is None:
            raise CheckFailed('not_restored', left)
        # The guard took everything back too early, so the last results prove nothing.
        require(kind or not self.closing.get('expired'), 'time_limit')
        if left:
            print('Not restored: ' + left, file=sys.stderr)

    def _read(self):
        line = self.child.stdout.readline()
        answer = json.loads(line) if line else None
        if answer and 'restored' in answer:
            self.closing = answer
        return answer

    def ask(self, op, **fields):
        try:
            self.child.stdin.write(json.dumps(dict(op=op, **fields)) + '\n')
            self.child.stdin.flush()
            answer = self._read()
        except (OSError, ValueError):
            answer = None
        require(answer, 'guard_lost')
        require('restored' not in answer, 'time_limit')
        require(answer['ok'], answer.get('code', ''), answer.get('detail', ''))
        return answer

    def change(self, label, do, undo, **options):
        self.ask('change', label=label, do=do, undo=undo, **options)

    def start(self, name, core, config):
        binary, digest = core
        self.ask('start', name=name, binary=str(binary), digest=digest,
                 config=base64.b64encode(config).decode('ascii'))


# ---------------------------------------------------------------- shared system changes

def windows_tool(name):
    from proxy_workbench.vpn.local_routes import _windows_directory
    return str(_windows_directory() / name)


def alias_commands(address, platform):
    """Give the loopback interface one more address, without a stored setting."""
    if platform == 'darwin':
        base = ['/sbin/ifconfig', 'lo0']
        return [*base, 'alias', address, '255.255.255.255'], [*base, '-alias', address]
    if platform == 'linux':
        return tuple(['/sbin/ip', 'address', word, address + '/32', 'dev', 'lo'] for word in ('add', 'del'))
    base = [windows_tool('netsh.exe'), 'interface', 'ipv4']
    # Index 1 is the loopback pseudo-interface under every display language.
    return ([*base, 'add', 'address', 'name=1', f'address={address}', 'mask=255.255.255.255', 'store=active'],
            [*base, 'delete', 'address', 'name=1', f'address={address}', 'store=active'])


def _bindable(address):
    with suppress(OSError), socket.socket() as probe:
        probe.bind((address, 0))
        return True


def add_alias(machine, address):
    require(not _bindable(address), 'address_in_use')
    do, undo = alias_commands(address, sys.platform)
    machine.change('alias', do, [undo], attempts=3)
    wait(lambda: _bindable(address), 'alias_unavailable')


def add_trust(machine, authority):
    """Trust the throwaway root for this run, so the profile keeps full verification."""
    path, digest = str(authority.root), authority.fingerprint
    if sys.platform == 'win32':
        tool = windows_tool('certutil.exe')
        machine.change('trust', [tool, '-addstore', '-f', 'Root', path], [[tool, '-delstore', 'Root', digest]])
        return
    tool = '/usr/bin/security'

    def read_rule():
        return subprocess.run([tool, 'authorizationdb', 'read', _TRUST_RIGHT], capture_output=True, timeout=20,
                              text=True, check=True).stdout

    # Without a console user this right would open a dialog. Put the exact rule back afterwards.
    saved = read_rule()
    try:
        machine.change('trust_rule', [tool, 'authorizationdb', 'write', _TRUST_RIGHT, 'allow'],
                       [[tool, 'authorizationdb', 'write', _TRUST_RIGHT]], undo_stdin=saved)
    except CheckFailed as exc:
        if exc.code != 'trust_rule_failed' or exc.detail != 'NO (-60005)' or read_rule() != saved:
            raise
        machine.ask('forget', label='trust_rule')
        # The same right is needed to remove a trusted certificate. Leave the keychain untouched.
        print('Unchanged authorization rule (-60005), using a process-local CA', file=sys.stderr)
        return authority.root_pem
    machine.change('trust', [tool, 'add-trusted-cert', '-d', '-r', 'trustRoot', '-k', _KEYCHAIN, path],
                   [[tool, 'remove-trusted-cert', '-d', path],
                    [tool, 'delete-certificate', '-Z', digest, _KEYCHAIN]])


# ---------------------------------------------------------------- certificates and the TLS service

class Authority:
    """One root and one server certificate for this run only."""

    def __init__(self, folder, names):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        now = datetime.now(timezone.utc)

        def issue(subject, issuer, public, signer, *extensions):
            builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(public)
                       .serial_number(x509.random_serial_number())
                       .not_valid_before(now - timedelta(hours=1)).not_valid_after(now + timedelta(days=1)))
            for extension, critical in extensions:
                builder = builder.add_extension(extension, critical)
            return builder.sign(signer, hashes.SHA256())

        def name(text):
            return x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, text)])

        def usage(ca):
            return x509.KeyUsage(True, False, False, False, False, ca, ca, False, False), True

        root_key, key = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
        label = name('Proxy Workbench disposable check ' + secrets.token_hex(4))
        identifier = x509.SubjectKeyIdentifier.from_public_key(root_key.public_key())
        root = issue(label, label, root_key.public_key(), root_key,
                     (x509.BasicConstraints(True, 0), True), usage(True), (identifier, False))
        leaf = issue(name(names[0]), label, key.public_key(), root_key,
                     (x509.BasicConstraints(False, None), True), usage(False),
                     (x509.SubjectAlternativeName([x509.DNSName(item) for item in names]), False),
                     (x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), False),
                     (x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(identifier), False))
        pem = serialization.Encoding.PEM
        self.root_pem = root.public_bytes(pem).decode('ascii')
        self.chain = leaf.public_bytes(pem).decode('ascii') + self.root_pem
        self.key = key.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()).decode('ascii')
        self.fingerprint = root.fingerprint(hashes.SHA1()).hex()
        self.root = Path(folder) / 'root.pem'
        self.root.write_text(self.root_pem, encoding='ascii')
        bundle = Path(folder) / 'server.pem'
        with os.fdopen(os.open(bundle, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
            stream.write(self.chain + self.key)
        self.server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server.load_cert_chain(bundle)
        bundle.unlink()


def _head(sock):
    data = b''
    while not data.endswith(b'\r\n\r\n'):
        block = sock.recv(_HEAD - len(data)) if len(data) < _HEAD else b''
        if not block:
            raise OSError('incomplete request')
        data += block
    return data.decode('latin-1').split('\r\n')


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        with suppress(OSError, ValueError):
            self.server.owner.serve(self.request)


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    block_on_close = False


class Service:
    """A TLS service that answers each path with a value only this run can compute."""

    def __init__(self, tls, address=(LOCAL, 0)):
        self.tls, self.address = tls, address
        self.secret = secrets.token_bytes(32)
        self.seen, self.refused = [], []

    def __enter__(self):
        self.server = _Server(self.address, _Handler)
        self.server.owner = self
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)

    def answer(self, path):
        return hmac.digest(self.secret, path.encode('ascii'), 'sha256').hex()

    def serve(self, sock):
        self.reply(sock, 'direct')

    def reply(self, sock, label):
        with self.tls.wrap_socket(sock, server_side=True) as secure:
            method, path, _ = _head(secure)[0].split(' ')
            if method != 'GET':
                raise ValueError
            self.seen.append((label, path))
            body = self.answer(path).encode('ascii')
            secure.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n'
                           b'Content-Length: %d\r\n\r\n%s' % (len(body), body))


class Exit(Service):
    """The HTTP exit behind the test nodes. One login per node, one destination, no dialling."""

    def __init__(self, tls, target, labels):
        super().__init__(tls)
        self.target = target
        self.logins = {label: secrets.token_hex(16) for label in labels}

    def serve(self, sock):
        first, *headers = _head(sock)
        given = [row.partition(':')[2].strip() for row in headers
                 if row.lower().startswith('proxy-authorization:')]
        label = next((name for name, password in self.logins.items() if given == [
            'Basic ' + base64.b64encode(f'{name}:{password}'.encode()).decode('ascii')]), None)
        if label is None or first.split(' ')[:2] != ['CONNECT', self.target]:
            self.refused.append(first)
            sock.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            return
        sock.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
        self.reply(sock, label)


def fetch(sock, name, root, path):
    """One verified HTTPS GET over an already connected socket."""
    context = ssl.create_default_context(cafile=str(root))
    with context.wrap_socket(sock, server_hostname=name) as secure:
        secure.sendall(f'GET {path} HTTP/1.1\r\nHost: {name}\r\nConnection: close\r\n\r\n'.encode('ascii'))
        data = b''
        while block := secure.recv(_HEAD):
            data += block
            require(len(data) <= 65536, 'oversized_reply')
    head, _, body = data.partition(b'\r\n\r\n')
    return head.split(b'\r\n', 1)[0].decode('latin-1'), body.decode('latin-1')


# ---------------------------------------------------------------- nodes and routes

def node_links(ports, host=NODE_IP):
    """Fresh links in the formats that providers hand out."""
    password, identity = secrets.token_urlsafe(18), str(uuid.uuid4())
    key = base64.b64encode(secrets.token_bytes(32)).decode('ascii')
    login = base64.urlsafe_b64encode(b'chacha20-ietf-poly1305:' + password.encode()).decode('ascii').rstrip('=')
    vmess = dict(v='2', ps='check', add=host, port=str(ports['vmess']), id=identity, aid='0', scy='auto',
                 net='tcp', tls='tls', sni=NODE_NAME)
    tls = f'security=tls&type=tcp&sni={NODE_NAME}'
    quic = f'sni={NODE_NAME}&alpn=h3'
    return {
        'vless': f'vless://{identity}@{host}:{ports["vless"]}?{tls}&encryption=none',
        'vmess': 'vmess://' + base64.b64encode(json.dumps(vmess).encode()).decode('ascii'),
        'trojan': f'trojan://{password}@{host}:{ports["trojan"]}?{tls}',
        'ss': f'ss://{login}@{host}:{ports["ss"]}',
        'ss2022': f'ss://2022-blake3-aes-256-gcm:{quote(key, safe="")}@{host}:{ports["ss2022"]}',
        'hysteria2': f'hysteria2://{password}@{host}:{ports["hysteria2"]}/?{quic}',
        'tuic': f'tuic://{identity}:{password}@{host}:{ports["tuic"]}/?{quic}',
    }


def free_ports(host):
    """Hold all sockets until every number is known, so two nodes never share one."""
    with ExitStack() as stack:
        ports = {}
        for kind in KINDS:
            udp = kind in ('hysteria2', 'tuic')
            probe = stack.enter_context(socket.socket(type=socket.SOCK_DGRAM if udp else socket.SOCK_STREAM))
            probe.bind((host, 0))
            ports[kind] = probe.getsockname()[1]
        return ports


def server_document(nodes, authority, exit_, host=NODE_IP, match=f'IP-CIDR,{TARGET_IP}/32,no-resolve'):
    """The pinned core as a server. Each listener reaches only its own login at the test exit."""
    listeners, proxies, rules = [], [], []
    for label, node in nodes.items():
        row = dict(name=label, type=node.kind, listen=host, port=node.port)
        if node.kind == 'ss':
            row.update(type='shadowsocks', cipher=node.method, password=node.credential, udp=False)
        else:
            row.update({'certificate': authority.chain, 'private-key': authority.key})
            if node.kind == 'trojan':
                row['users'] = [dict(username=label, password=node.credential)]
            elif node.kind in ('vless', 'vmess'):
                row['users'] = [dict(username=label, uuid=node.credential)]
            else:
                row.update(users={node.user_id or label: node.credential}, alpn=['h3'])
        listeners.append(row)
        proxies.append(dict(name='via-' + label, type='http', server=LOCAL, port=exit_.port,
                            username=label, password=exit_.logins[label]))
        rules.append(f'AND,((IN-NAME,{label}),({match}),(DST-PORT,443)),via-{label}')
    return json.dumps({
        'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'log-level': 'warning', 'find-process-mode': 'off',
        'geo-auto-update': False, 'tun': {'enable': False}, 'dns': {'enable': False},
        'profile': {'store-selected': False}, 'listeners': listeners, 'proxies': proxies,
        'rules': [*rules, 'MATCH,REJECT'],
    }).encode()


def lookup(address):
    """The link the system would use now, and whether it is the tunnel. Sends no packet."""
    if sys.platform == 'darwin':
        from proxy_workbench.vpn.macos.status import _route
        kind, link = _route('-inet', address)
        require(link, 'route_unreadable', kind)
        return kind == 'utun', link
    from proxy_workbench.vpn.windows import status
    destination = ipaddress.IPv4Address(address)
    _, (verdict,) = status._observe((destination,))
    return verdict == 'adapter', str(status._route(status._api()[1], destination))


def default_routes():
    from proxy_workbench.vpn import conflicts as vpn_conflicts, local_routes as vpn_local_routes
    table = vpn_local_routes.snapshot()['routes']
    rows = vpn_conflicts._parse_routes(table['format'], table['text'])
    # The two halves of the address space are the usual way to override a default route.
    return sorted([str(row.net), row.iface, str(row.gateway), row.metric]
                  for row in rows if row.net.prefixlen <= 1 and not row.scoped)


def resolvers():
    if sys.platform != 'darwin':
        return []
    from proxy_workbench.vpn.macos.status import _read
    code, text = _read('/usr/sbin/scutil', '--dns')
    require(code == 0, 'resolvers_unreadable')
    return sorted({line.partition(':')[2].strip() for line in text.splitlines()
                   if line.strip().startswith('nameserver[')})


def observe():
    return dict(defaults=default_routes(), resolvers=resolvers(), node=lookup(NODE_IP), control=lookup(CONTROL_IP))


def adapter_gone():
    """Windows removes a named adapter a little later than its routes."""
    if sys.platform != 'win32':
        return True
    from proxy_workbench.vpn.windows import status
    return status._adapter(status._api()[0]).state == 'missing'


def _matches(baseline):
    return observe() == baseline


def product_status():
    """The product's own Windows inspector, here with a real adapter."""
    done = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'vpn-policy', 'windows-status',
                           '--split-stdin'], cwd=ROOT, input=TARGET_IP + '\n', capture_output=True, text=True,
                          timeout=60)
    try:
        report = json.loads(done.stdout)
    except ValueError:
        raise CheckFailed('windows_status_failed', done.stderr[-600:]) from None
    require(done.returncode == 0 and report.get('local_checks_match') is True, 'windows_status_mismatch',
            json.dumps(report))
    return report['dns']


# ---------------------------------------------------------------- the check

def _reply(label, exit_, root):
    """The core opens its listeners slightly before it accepts connections, so an early one can close.

    A retry never hides a wrong path. Only a complete verified answer through this node counts.
    """
    problem = ''
    for attempt in range(1, 7):
        path, before = '/' + secrets.token_hex(12), len(exit_.seen)
        try:
            with socket.create_connection((TARGET_IP, 443), timeout=8) as sock:
                status, body = fetch(sock, SERVICE_NAME, root, path)
        except OSError as exc:
            problem = type(exc).__name__
            time.sleep(.5)
            continue
        require(status.startswith('HTTP/1.1 200') and body == exit_.answer(path), 'wrong_answer', status)
        require(exit_.seen[before:] == [(label, path)], 'wrong_node', str(exit_.seen[before:]))
        return attempt
    raise CheckFailed('no_answer', problem)


def _other_port_refused(exit_):
    before = len(exit_.seen), len(exit_.refused)
    with suppress(OSError), socket.create_connection((TARGET_IP, 8443), timeout=5) as sock:
        sock.sendall(b'GET / HTTP/1.1\r\n\r\n')
        require(not sock.recv(1), 'other_port_open')
    require((len(exit_.seen), len(exit_.refused)) == before, 'other_port_forwarded')


def _diagnose(machine, core, profile):
    """The exported profile is silent by design. Repeat it with a log for the job output only."""
    document = json.loads(profile)
    document['log-level'] = 'info'
    with suppress(CheckFailed):
        machine.start('client', core, json.dumps(document).encode())
        time.sleep(6)
        return machine.ask('stop', name='client')['log']
    return ''


def with_test_ca(profile, pem):
    # Mihomo spells this field "certifactes". QUIC uses its own certificate pool.
    document = json.loads(profile)
    require('tls' not in document, 'unexpected_tls_settings')
    document['tls'] = {'custom-certifactes': [pem]}
    node, = document['proxies']
    if node['type'] in ('hysteria2', 'tuic'):
        require('fingerprint' not in node, 'unexpected_pin')
        node['fingerprint'] = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()
    return json.dumps(document).encode()


def check_profile(machine, core, label, link, platform, exit_, root, baseline, *, test_ca=None):
    """Check the export, use the approved address, stop, compare the routes."""
    from proxy_workbench.vpn.clients import nodes as vpn_nodes

    node, = vpn_nodes.parse(link.encode('ascii'))
    profile = vpn_nodes.render(node, SERVICE_NAME, None, None, address=TARGET_IP, platform=platform).to_bytes()
    if test_ca:
        # Validate the unmodified export as well as running it with the temporary trust anchor.
        with tempfile.TemporaryDirectory() as home:
            checked = subprocess.run([core[0], '-t', '-d', home, '-f', '-'], input=profile, cwd=home,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        require(not checked.returncode, 'export_refused')
        profile = with_test_ca(profile, test_ca)
    outside = lookup(TARGET_IP)
    require(not outside[0], 'target_already_tunnelled')
    started = time.monotonic()
    machine.start('client', core, profile)
    try:
        wait(lambda: lookup(TARGET_IP)[0], 'tunnel_missing', 25)
        ready = time.monotonic() - started
        wait(lambda: _matches(baseline), 'main_route_changed', 10)
        attempts = _reply(label, exit_, root)
        _other_port_refused(exit_)
        dns = product_status() if platform == 'windows' else 'unchanged'
        require(_matches(baseline), 'main_route_changed')
    except CheckFailed as exc:
        with suppress(CheckFailed):
            exc.detail += '\n' + machine.ask('stop', name='client')['log']
            if exc.code == 'tunnel_missing':
                exc.detail += '\n' + _diagnose(machine, core, profile)
        exc.code = f'{label}_{exc.code}'
        raise
    require(machine.ask('stop', name='client')['running'], label + '_client_stopped')
    wait(lambda: lookup(TARGET_IP) == outside and adapter_gone(), label + '_route_left', 15)
    wait(lambda: _matches(baseline), label + '_main_route_changed', 10)
    return dict(node=label, protocol=node.kind, status=200, attempts=attempts, dns=dns,
                ready_ms=round(ready * 1000), sha256=hashlib.sha256(profile).hexdigest())


def _listening(host, ports):
    for kind in KINDS[:5]:
        try:
            socket.create_connection((host, ports[kind]), timeout=1).close()
        except OSError:
            return False
    return True


def prepare_core(work, archive=None):
    """Install the pinned release and verify its checksum with the product's own code."""
    from proxy_workbench.vpn import distribution as vpn_distribution
    data = Path(work).resolve() / 'data'
    vpn_distribution.install(data, archive=archive, download=archive is None)
    return data, vpn_distribution.resolve_pinned(data)


def run(archive=None):
    from proxy_workbench.vpn.clients import nodes as vpn_nodes

    platform = 'macos' if sys.platform == 'darwin' else 'windows'
    with tempfile.TemporaryDirectory(prefix='pwb-tun-') as work:
        _, (binary, digest, version) = prepare_core(work, archive)
        core = binary, digest
        authority = Authority(work, (NODE_NAME, SERVICE_NAME))
        original = default_routes(), resolvers(), lookup(NODE_IP), lookup(TARGET_IP)
        with Machine() as machine, Exit(authority.server, TARGET_IP + ':443', KINDS) as exit_:
            add_alias(machine, NODE_IP)
            test_ca = add_trust(machine, authority)
            ports = free_ports(NODE_IP)
            links = node_links(ports)
            nodes = {label: vpn_nodes.parse(link.encode('ascii'))[0] for label, link in links.items()}
            machine.start('server', core, server_document(nodes, authority, exit_))
            wait(lambda: _listening(NODE_IP, ports), 'test_server_unavailable')
            baseline = observe()
            require(not baseline['node'][0] and not baseline['control'][0], 'unexpected_tunnel')
            rows = []
            for label, link in links.items():
                rows.append(check_profile(machine, core, label, link, platform, exit_, authority.root, baseline,
                                          test_ca=test_ca))
                print(f'{label}: {rows[-1]["ready_ms"]} ms to tunnel, HTTPS 200', file=sys.stderr, flush=True)
            require(not exit_.refused, 'unexpected_destination')
            require(machine.ask('stop', name='server')['running'], 'test_server_stopped')
        wait(lambda: (default_routes(), resolvers(), lookup(NODE_IP), lookup(TARGET_IP)) == original,
             'system_not_restored')
    return dict(ok=True, platform=platform, version=version, protocols=len({row['protocol'] for row in rows}),
                default_route='unchanged', restored=True, profiles=rows)


# ---------------------------------------------------------------- shared reporting

def run_tests(names):
    """Named native tests must really run. A skipped test is a failed check."""
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    result = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)
    require(result.testsRun >= len(names) and result.wasSuccessful(), 'native_tests_failed')
    require(not result.skipped, 'native_tests_skipped', '; '.join(reason for _, reason in result.skipped))
    return result.testsRun


def finish(title, action):
    """Print one JSON report. Exit 2 means that this machine is not a disposable one."""
    try:
        report = action()
    except CheckFailed as exc:
        report = dict(ok=False, code=exc.code)
        if exc.detail:
            print(exc.detail, file=sys.stderr)
    except Exception:
        traceback.print_exc()
        report = dict(ok=False, code='unexpected_error')
    print(json.dumps(report, sort_keys=True))
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as output:
            output.write(f'### {title}\n\n```json\n{json.dumps(report, indent=2, sort_keys=True)}\n```\n')
    if report['ok']:
        return 0
    return 2 if report['code'] in ('disposable_machine_required', 'unsupported_platform') else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--archive', type=Path, help='pinned Mihomo archive instead of the GitHub download')
    parser.add_argument('--limit', type=int, default=LIMIT, help=argparse.SUPPRESS)
    parser.add_argument('--guard', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    def action():
        disposable(('darwin', 'win32'))
        return run(args.archive)

    if args.guard:
        with suppress(CheckFailed):
            disposable(('darwin', 'win32', 'linux'))        # Linux for the checks that borrow this process.
            return guard_loop(sys.stdin, sys.stdout, args.limit)
        return 2
    return finish('Split tunnel for six protocols', action)


if __name__ == '__main__':
    raise SystemExit(main())
