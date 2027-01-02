"""Core controller, node tests and the supervised session of proxy_workbench.unblock.

Most tests drive a fake core: a separate Python process with the controller
endpoints the runtime uses. `LiveTests` repeats the important ones with the
pinned Mihomo and needs PROXY_WORKBENCH_TEST_CORE_DATA. Everything is on 127.0.0.1.
"""
from __future__ import annotations

from contextlib import contextmanager, nullcontext, suppress
from dataclasses import dataclass, replace
import errno
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import itertools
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
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import local_network
from proxy_workbench.network import pace, system_proxy
from proxy_workbench.unblock.connection import controller, pins, runtime
from proxy_workbench.unblock.nodes.model import Node, UnblockError


LIVE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
URL = 'http://127.0.0.1:9/generate_204'
FAST = runtime.Timing(tick=.02, probe=.05, retry=.02, timeout=1, failures=3, rescan=(.05,), restart=(.15,))

FAKE_CORE = r'''
import json, os, re, socket, socketserver, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

folder = sys.argv[1]
idle = json.loads(sys.stdin.buffer.read())
control, secret = int(idle['external-controller'].split(':')[1]), idle['secret']
lock, config, chosen, tested = threading.RLock(), {'proxies': []}, {}, {}
listener, reported, held, gone = None, 0, {}, set()
log = os.path.join(folder, 'calls-%020d-%d.log' % (time.time_ns(), os.getpid()))
writing = threading.Lock()

def asks(name):
    with writing, open(os.path.join(folder, 'asked.log'), 'a', encoding='utf-8') as stream:
        stream.write(name + '\n')

def health(server):
    while True:
        try:
            with open(os.path.join(folder, 'health.json'), encoding='utf-8') as stream:
                return json.load(stream).get(server, 'timeout')
        except PermissionError:         # Windows, while the test replaces the file.
            time.sleep(.01)

def listed(name):
    found = health(name)
    return found if type(found) is list else []

def note(text):
    with writing, open(log, 'a', encoding='utf-8') as stream:
        stream.write(text + '\n')

def group(name):
    return next((g for g in config.get('proxy-groups', ()) if g['name'] == name), None)

def now(name):
    found = group(name)
    if not found:
        return name
    if found['type'] == 'select':
        return chosen.get(name, found['proxies'][0])
    if found['type'] == 'fallback':     # The first of the list that has not failed its last test.
        return next((n for n in found['proxies'] if tested.get(n, 1)), found['proxies'][0])
    alive = [n for n in found['proxies'] if tested.get(n)]
    return min(alive, key=tested.get) if alive else found['proxies'][0]

def leaf(name):
    chain = [name]
    while group(chain[-1]):
        chain.append(now(chain[-1]))
    return chain[::-1]

def serve(sock):
    while True:
        try:
            client, _ = sock.accept()
        except OSError:
            return
        threading.Thread(target=answer, args=(client,), daemon=True).start()

def answer(client):
    head = client.recv(4096)
    chain = leaf('Open')
    if chain[0] == 'REJECT':
        return client.close()
    # Receiving the header must mean that the controller can already see this connection.
    if b'/hold' in head:
        with lock:
            held['%08x-0000-4000-8000-000000000000' % (len(held) + 1)] = client, chain
    client.sendall(b'HTTP/1.1 200 OK\r\nX-Node: ' + chain[0].encode() + b'\r\n\r\n')
    if b'/hold' not in head:
        client.close()

def drop(uid):
    with lock:
        client, _ = held.pop(uid, (None, None))
    if client:
        client.shutdown(socket.SHUT_RDWR)
        client.close()

class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    # Send headers and body together, as the real Go controller does on a persistent connection.
    wbufsize = 8192

    def setup(self):
        # Match Go's TCP listeners. The elevated test uses the same handler on a Unix socket.
        self.disable_nagle_algorithm = self.request.family == socket.AF_INET
        super().setup()

    def log_message(self, *args):
        pass

    def reply(self, status, body=None):
        raw = b'' if body is None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def handle_any(self):
        global config, listener
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if self.headers.get('Authorization') != 'Bearer ' + secret:
            return self.reply(401, {'message': 'Unauthorized'})
        body = json.loads(raw) if raw else None
        parts = urlsplit(self.path)
        path, query = [unquote(p) for p in parts.path.split('/')[1:]], parse_qs(parts.query)
        method = self.command
        if method != 'GET':
            note(method + ' ' + '/'.join(path) + (' ' + body['name'] if body and 'name' in body else ''))
        if path == ['version']:
            return self.reply(200, {'version': 'v0.0.0', 'meta': True})
        if path == ['configs'] and method == 'PUT':
            wanted = json.loads(body['payload'])
            for index, proxy in enumerate(wanted['proxies']):
                if proxy.get('cipher') == 'broken':
                    return self.reply(400, {'message': 'proxy %d: ss secret-of-node: unsupported' % index})
            ciphers = {p.get('cipher') for p in wanted['proxies']}
            if 'poison' in ciphers:
                return self.reply(400, {'message': 'rules[0] is wrong'})
            if 'fatal' in ciphers:
                os._exit(3)
            if 'panic' in ciphers:              # The server of the core survives it, the request does not.
                return self.connection.shutdown(socket.SHUT_RDWR)
            with lock:
                config, _ = wanted, chosen.clear()
            return self.listen(wanted['mixed-port'])
        if path == ['configs'] and method == 'PATCH':
            return self.listen(body['mixed-port'])
        if path == ['configs']:
            return self.reply(200, {'mixed-port': reported, 'tun': {'enable': health('tun.test') == 'up'}})
        if path == ['group']:
            return self.reply(200, {'proxies': [
                dict(name=g['name'], type=g['type'], all=g['proxies'], now=now(g['name']))
                for g in config['proxy-groups']]})
        if path == ['connections'] and method == 'GET':
            return self.reply(200, {'connections': [dict(id=uid, chains=chain, metadata={'host': 'visited.example'},
                                                         rule='RuleSet', rulePayload=health('rule.test'))
                                                    for uid, (_, chain) in held.items()]
                                                    + [row for row in listed('visits.test') if row['id'] not in gone]})
        if path[0] == 'connections':
            for uid in path[1:] or list(held):
                gone.add(uid)
                drop(uid)
            return self.reply(204)
        if path[0] == 'cache':
            return self.reply(204)
        if path == ['traffic']:
            self.send_response(200)
            self.end_headers()
            up, down = 30, 40
            while True:                 # 'silent': nobody asks or answers. 'asked': bytes leave, and none come back.
                kind = health('traffic.test')
                sent, came = kind != 'silent', 0 if kind in ('silent', 'asked') else 2
                up, down = up + sent, down + came
                self.wfile.write(b'{"up":%d,"down":%d,"upTotal":%d,"downTotal":%d}\n' % (sent, came, up, down))
                self.wfile.flush()
                time.sleep(.05)
        if path == ['logs']:
            self.send_response(200)
            self.end_headers()
            told = 0
            while query.get('level') == ['info']:       # What the test writes there line by line.
                for text in listed('lines.test')[told:]:
                    self.wfile.write(json.dumps({'type': 'info', 'payload': text}).encode() + b'\n')
                    self.wfile.flush()
                    told += 1
                time.sleep(.02)
            told = None
            while True:                     # A new text in the table is a new line of the log.
                text = health('logs.test')
                if text not in (told, 'timeout'):
                    self.wfile.write(json.dumps({'type': 'warning', 'payload': text}).encode() + b'\n')
                    self.wfile.flush()
                told = text
                time.sleep(.01)
        name, found = path[1], group(path[1])
        proxy = next((p for p in config['proxies'] if p['name'] == name), None)
        if not found and not proxy:
            return self.reply(404, {'message': 'Resource not found'})
        if path[2:] == ['delay']:
            target = leaf(name)[0]
            asks(name)
            proxy = next((p for p in config['proxies'] if p['name'] == target), None)
            value = health(proxy['server']) if proxy else 'error'
            if value == 'crash':
                os._exit(3)
            tested[name] = value if type(value) is int else 0       # Like the core: not the inner node.
            if type(value) is int:
                time.sleep(value / 1000)
                return self.reply(200, {'delay': value})
            if value == 'slow':
                time.sleep(int(query['timeout'][0]) / 1000)
            return self.reply(503 if value == 'error' else 504, {'message': 'Timeout'})
        if method == 'PUT':
            if body['name'] not in found['proxies']:
                return self.reply(400, {'message': 'proxy not exist'})
            chosen[name] = body['name']
            return self.reply(204)
        if method == 'DELETE':
            return self.reply(204 if found['type'] != 'select' else 400)
        alive = bool(tested.get(name))
        self.reply(200, dict(dict(all=found['proxies'], now=now(name)) if found else {}, name=name, alive=alive,
                             extra={'http://127.0.0.1:9/generate_204': {'alive': alive}}))

    do_GET = do_PUT = do_PATCH = do_DELETE = do_POST = handle_any

    def listen(self, port):
        global listener, reported
        gone = health('port.test') == 'gone'
        if listener and (gone or listener.getsockname()[1] != port):
            try:
                listener.shutdown(socket.SHUT_RDWR)     # Linux: ends the accept in the other thread.
            except OSError:
                pass
            listener.close()
            listener = None
        reported = port                 # Like the core, which names a port even after it closed the listener.
        if port and not listener and not gone:
            sock = socket.socket()
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(('127.0.0.1', port))
                sock.listen(50)
                listener = sock
                threading.Thread(target=serve, args=(sock,), daemon=True).start()
            except OSError:
                pass
        self.reply(204)

class Server(ThreadingHTTPServer):
    # That of HTTPServer asks the system for the name of 127.0.0.1. Some Macs answer after half a minute.
    server_bind = socketserver.TCPServer.server_bind
    daemon_threads = True
    request_queue_size = 128

note('START %d' % os.getpid())
Server(('127.0.0.1', control), Handler).serve_forever()
'''


@dataclass(frozen=True)
class Options:
    """What the runtime reads from the real options."""
    strategy: str = 'auto'
    test_url: str = URL
    chain: tuple = ()
    lan: bool = False
    tun: bool = False
    geoip: bool = False
    mode: str = 'rule'
    desync_port: int | None = None
    apps: tuple = ()
    direct_apps: tuple = ()
    gateway: bool = False
    fail_open: bool = False


def _build(nodes, options, *, mixed_port, control_port, secret, password):
    names = [node.name for node in nodes]
    if options.chain:
        nodes = [node for wanted in options.chain for node in nodes if node.key == wanted]
        names = [nodes[-1].name]
    groups = [{'name': 'Open', 'type': 'select', 'proxies': [*names, 'DIRECT'] if nodes else ['Desync']}]
    if options.strategy != 'manual' and len(names) > 1:
        groups[0]['proxies'].insert(0, 'Auto')
        kind = 'fallback' if options.strategy == 'fallback' else 'url-test'
        groups.append({'name': 'Auto', 'type': kind, 'proxies': [*names, 'DIRECT']})
    mode = 'rule' if options.mode in ('all', 'blocked', 'except') else options.mode
    return {'mixed-port': mixed_port, 'mode': mode, 'proxies': [node.outbound() for node in nodes],
            'proxy-groups': groups, 'external-controller': f'0.0.0.0:{control_port}', 'secret': secret,
            'allow-lan': True, 'authentication': ['workbench:' + password] if password else []}


PROFILE = SimpleNamespace(Options=Options, build=_build, encode=lambda config: json.dumps(config).encode())


def _accepts(_pid, port):
    with socket.socket() as probe:
        probe.settimeout(.2)
        return probe.connect_ex(('127.0.0.1', port)) == 0


def kill(pid):
    os.kill(pid, getattr(signal, 'SIGKILL', signal.SIGTERM))


def gone(pid):
    """Whether a process that is not our child has ended."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


class OneCopyTests(unittest.TestCase):
    """A search and the connection after it start one copy of the core."""

    def setUp(self):
        from proxy_workbench.vpn.wireguard import port_runtime, port_windows
        self.made, self.gone, self.digest, self.broken = [], [], 'a', False

        @contextmanager
        def verified(binary, digest, version):
            if self.broken:
                raise controller.VpnError('binary_mismatch')
            self.made.append(digest)
            number = len(self.made)
            yield Path(f'copy-{number}')
            self.gone.append(number)
        module = port_windows if sys.platform == 'win32' else port_runtime
        self.enterContext(mock.patch.object(module, 'verified_core', verified))
        self.enterContext(mock.patch.object(controller.vpn_distribution, 'resolve_pinned', lambda data: ('core', self.digest, '1')))

    def test_it_stays_as_long_as_somebody_uses_it(self):
        with controller.one_copy('data'):
            with controller.Cores('data') as first:
                pass
            self.assertEqual(self.gone, [], 'the next one needs it')
            session = controller.Cores('data').__enter__()
            self.assertEqual((first._tool, session._tool, self.made), (Path('copy-1'), Path('copy-1'), ['a']))
            with controller.Cores('elsewhere') as other:
                self.assertEqual(other._tool, Path('copy-2'))
        self.assertEqual(self.gone, [2])
        session.__exit__(None, None, None)
        self.assertEqual(self.gone, [2, 1])
        with controller.Cores('data') as later:
            self.assertEqual(later._tool, Path('copy-3'))

    def test_the_end_of_a_search_does_not_wait_for_a_copy(self):
        begun, go = threading.Event(), threading.Event()
        verified = controller._Copy()

        @contextmanager
        def slow(*_):
            begun.set()
            go.wait(20)
            yield Path('copy')
            self.gone.append('slow')
        work = threading.Thread(target=lambda: verified.take(SimpleNamespace(verified_core=slow), 'core', 'a', '1') and verified.leave())
        work.start()
        self.assertTrue(begun.wait(20))
        started = time.monotonic()
        verified.leave()                        # On the event loop, while the copy is being made.
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(self.gone, [])
        go.set()
        work.join(20)
        self.assertEqual(self.gone, ['slow'])

    def test_another_core_gets_a_copy_of_its_own(self):
        with controller.one_copy('data'):
            self.broken = True
            with self.assertRaises(controller.UnblockError):
                controller.Cores('data').__enter__()
            self.broken = False                 # One failure is not the last word.
            with controller.Cores('data') as before:
                self.digest = 'b'
                with controller.Cores('data') as after:
                    self.assertEqual((before._tool, after._tool), (Path('copy-1'), Path('copy-2')))
        self.assertEqual((self.made, self.gone), (['a', 'b'], [2, 1]))


class FakeCores:
    version = 'fake'

    def __init__(self, folder):
        self.folder = Path(folder)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def start(self, port, config, reservation):
        command = [sys.executable, '-I', '-S', str(self.folder / 'core.py'), str(self.folder)]
        return controller._unguarded(command, port, config.to_bytes(), reservation, owns=_accepts)


def node(name, **options):
    """The server name is the key of the fake health table."""
    return Node.build(dict(dict(type='ss', server=name.replace(' ', '-') + '.test', port=443,
                                cipher='aes-128-gcm', password='secret-of-node'), **options), name)


def request(port, path='/', timeout=2.0):
    """One proxied request. Returns the answering node, a status line, or '' for a closed connection."""
    with socket.create_connection(('127.0.0.1', port), timeout) as sock:
        sock.sendall(f'GET http://visited.example{path} HTTP/1.1\r\n\r\n'.encode())
        raw = b''
        while part := sock.recv(4096):
            raw += part
    head = raw.decode().split('\r\n')
    return next((line[8:] for line in head if line.startswith('X-Node: ')), head[0])


def refusal(port, send=b'GET http://visited.example/ HTTP/1.1\r\n\r\n'):
    """The answer of a barrier. On a busy computer it drops a client that was too slow to speak, so ask again."""
    end = time.monotonic() + 8
    while time.monotonic() < end:
        with suppress(ConnectionError), socket.create_connection(('127.0.0.1', port), 2) as sock:
            sock.sendall(send)
            if answer := sock.recv(4096):
                return answer.split(b'\r\n')[0]
    raise AssertionError('no answer')


@contextmanager
def refusals(longest=2.0):
    """Refused connections as slow as on Windows, which repeats them for two seconds. Yields their ports."""
    connect, ports = socket.socket.connect_ex, []

    def connect_ex(sock, address):
        code = connect(sock, address)
        if code:
            ports.append(address[1])
        if code == errno.ECONNREFUSED and os.name != 'nt':
            time.sleep(min(longest, sock.gettimeout() or longest))
        return code

    with mock.patch.object(socket.socket, 'connect_ex', connect_ex):
        yield ports


class FakeCase(unittest.TestCase):
    def setUp(self):
        # The fake core answers .test locally. Counting these as public starts a real router probe.
        outside = pace.outside
        self.enterContext(mock.patch.object(pace, 'outside', lambda host: not host.endswith('.test') and outside(host)))
        self.folder = Path(tempfile.mkdtemp(prefix='pwb-test-'))
        self.addCleanup(shutil.rmtree, self.folder, True)
        (self.folder / 'core.py').write_text(FAKE_CORE, encoding='utf-8')
        self.cores = FakeCores(self.folder)

    def health(self, **table):
        """Servers without an entry time out. Values: milliseconds, 'timeout', 'error', 'slow', 'crash'."""
        body = json.dumps({name.replace('_', '-') + '.test': value for name, value in table.items()})
        (self.folder / 'next.json').write_text(body, encoding='utf-8')
        self.wait(lambda: self.replaced(self.folder / 'next.json', self.folder / 'health.json'))

    @staticmethod
    def replaced(source, target):
        try:
            os.replace(source, target)
            return True
        except PermissionError:             # Windows, while the fake core reads the file.
            return False

    def calls(self):
        # Every core has its own file, the first core first. On Windows an append looks for the end of the file and
        # writes in two steps, so two cores with one file can lose a line.
        return [line for path in sorted(self.folder.glob('calls-*.log')) for line in path.read_text(encoding='utf-8').splitlines()]

    def asked(self):
        """What the core was asked to test, in order: names of nodes and groups."""
        path = self.folder / 'asked.log'
        return path.read_text(encoding='utf-8').splitlines() if path.exists() else []

    def wait(self, ready, seconds=8.0):
        end = time.monotonic() + seconds
        while not (value := ready()):
            self.assertLess(time.monotonic(), end, 'the expected state never came')
            time.sleep(.01)
        return value

    def starts(self):
        return sum(line.startswith('START') for line in self.calls())

    def finishes(self, function, *args, seconds=6.0):
        """Run a call that must not block forever, and return its result."""
        rows = []
        worker = threading.Thread(target=lambda: rows.append(function(*args)), daemon=True)
        worker.start()
        worker.join(seconds)
        self.assertTrue(rows, 'the call never returned')
        return rows[0]

    def fails(self, code, function, *args, **kwargs):
        with self.assertRaises(UnblockError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn('secret-of-node', f'{caught.exception} {caught.exception.detail}')
        return caught.exception


class ReasonTests(unittest.TestCase):
    def test_core_messages(self):
        for text, code in (
                # Exact messages of the pinned core.
                ('127.0.0.1:1 connect error: dial tcp 127.0.0.1:1: connect: connection refused', 'refused'),
                ('a.test:443 connect error: tls: first record does not look like a TLS handshake', 'tls'),
                ("a.test:443 connect error: dns resolve failed: couldn't find ip", 'dns'),
                ('rejected username/password', 'auth'),
                ('can not connect remote err code: 403', 'auth'),
                ('authentication failed, status code: 404', 'auth'),
                ('dial tcp 10.0.0.1:443: i/o timeout', 'timeout'),
                ('context deadline exceeded', 'timeout'),
                # The address of a node must not decide anything.
                ('auth.tls.test:407 connect error: broken pipe', 'unknown')):
            self.assertEqual(controller.reason(text), code, text)

    def test_early_close_is_a_tls_failure_only_with_tls(self):
        self.assertEqual(controller.reason('a.test:443 connect error: EOF', encrypted=True), 'tls')
        self.assertEqual(controller.reason('read tcp: connection reset by peer', encrypted=True), 'tls')
        self.assertEqual(controller.reason('a.test:443 connect error: EOF'), 'unknown')


class ExplainTests(unittest.TestCase):
    def test_the_reason_ends_the_wait_where_nothing_wakes_the_socket(self):
        """On Windows every refused server cost the whole time: a waiting socket sleeps on when another thread ends it."""
        errors = SimpleNamespace(watch=lambda *_: None, known=lambda user: time.monotonic() >= told,
                                 code=lambda user, wait: 'auth' if time.monotonic() >= told else None)
        made = Node.build({'type': 'trojan', 'server': 'one.test', 'port': 443, 'password': 'p'})
        for scheme in ('http', 'https'):
            for after in (0, 1):                        # Silent from the start, or after the answer to CONNECT.
                with self.subTest(scheme, after=after), socket.create_server(('127.0.0.1', 0)) as server:
                    def core():
                        with server.accept()[0] as peer:
                            peer.recv(4096)
                            if after:
                                peer.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                            while peer.recv(4096):
                                pass
                    threading.Thread(target=core, daemon=True).start()
                    began = time.monotonic()
                    told = began + .4
                    self.assertEqual(controller._explain(server.getsockname()[1], 'p', 'n0', made, f'{scheme}://site.test/',
                                                         errors, 5), 'auth')
                    self.assertLess(time.monotonic() - began, 3)


class ControllerTests(unittest.TestCase):
    """Exact requests and the handling of answers, against a scripted server."""

    def setUp(self):
        case = self
        self.seen, self.answers = [], []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def any(self):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                case.seen.append((self.command, self.path, self.headers.get('Authorization'), body))
                status, answer = case.answers.pop(0)
                self.send_response(status)
                self.end_headers()
                self.wfile.write(answer if type(answer) is bytes else json.dumps(answer).encode())

            do_GET = do_PUT = do_PATCH = do_DELETE = do_POST = any

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.controller = controller.Controller(self.server.server_port, 'the-secret', timeout=1)

    def code(self, function, *args):
        with self.assertRaises(UnblockError) as caught:
            function(*args)
        self.assertNotIn('private', repr(caught.exception.args) + repr(caught.exception.detail))
        return caught.exception.code

    def test_names_and_urls_are_quoted(self):
        self.answers = [(200, {'delay': 12}), (204, b'')]
        self.assertEqual(self.controller.delay('a/b ю', 'https://t.test/x?a=1&b=2', 1.5, '204'), 12)
        self.controller.select('Open', 'имя')
        self.assertEqual(self.seen, [
            # Every byte is escaped, see the live test of names.
            ('GET', '/proxies/%61%2F%62%20%D1%8E/delay?url=https%3A%2F%2Ft.test%2Fx%3Fa%3D1%26b%3D2&timeout=1500'
                    '&expected=204', 'Bearer the-secret', b''),
            ('PUT', '/proxies/%4F%70%65%6E', 'Bearer the-secret', '{"name": "имя"}'.encode())])
        self.assertNotIn('the-secret', repr(self.controller))

    def test_delay_errors(self):
        self.answers = [(504, {'message': 'Timeout'}), (503, {'message': 'private'}), (404, {}), (200, {'delay': 0}),
                        (401, {'message': 'private'})]
        self.assertEqual([self.code(self.controller.delay, 'n', 'https://t.test/', 1) for _ in range(5)],
                         ['timeout', 'unknown', 'unknown_node', 'unknown', 'controller_denied'])
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(self.code(self.controller.version), 'controller_unavailable')

    def test_plain_http_answer_of_a_stranger_is_not_a_working_node(self):
        # The core returns the time for any status and only marks the address as dead.
        url = 'http://t.test/generate_204'
        for alive in (False, True):
            self.answers = [(200, {'delay': 7}), (200, {'extra': {url: {'alive': alive}}, 'alive': True})]
            if alive:
                self.assertEqual(self.controller.delay('n', url, 1, '204'), 7)
            else:
                self.assertEqual(self.code(self.controller.delay, 'n', url, 1, '204'), 'unknown')

    def test_core_that_ends_in_the_middle_of_an_answer_is_gone(self):
        with socket.socket() as server:
            server.bind(('127.0.0.1', 0))
            server.listen()

            def serve():
                client, _ = server.accept()
                with client:
                    client.recv(4096)
                    client.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 50\r\n\r\n{"version": ')

            threading.Thread(target=serve, daemon=True).start()
            port = server.getsockname()[1]
            self.assertEqual(self.code(controller.Controller(port, 'the-secret').version), 'controller_unavailable')

    def test_rejected_configuration(self):
        self.answers = [(400, {'message': 'proxy 17: private key is wrong'}), (400, {'message': 'private rule'}),
                        (500, b'private')]
        with self.assertRaises(UnblockError) as caught:
            self.controller.load(b'{}')
        self.assertEqual((caught.exception.code, caught.exception.detail), ('invalid_node', 17))
        self.assertEqual(self.code(self.controller.load, b'{}'), 'invalid_core_config')
        self.assertEqual(self.code(self.controller.load, b'{}'), 'controller_failed')
        self.assertEqual(self.seen[0][:2], ('PUT', '/configs?force=true'))
        self.assertEqual(json.loads(self.seen[0][3]), {'path': '', 'payload': '{}'})

    def test_connections_of_a_group_only(self):
        ids = [f'{n:08x}-0000-4000-8000-000000000000' for n in range(4)]
        rows = [dict(id=ids[0], chains=['old', 'Auto', 'Open']), dict(id=ids[1], chains=['new', 'Open']),
                dict(id=ids[2], chains=['DIRECT']), dict(id=ids[3], chains=['third', 'Open']),
                dict(id='../configs', chains=['old', 'Open'])]
        self.answers = [(200, {'connections': rows}), (204, b''), (204, b''), (200, {'connections': rows}), (204, b'')]
        self.assertEqual(self.controller.close_connections('Open', keep='new'), 2)
        self.assertEqual(self.controller.close_connections('Open', only=frozenset({'old'})), 1)
        self.assertEqual([path for method, path, _, _ in self.seen if method == 'DELETE'],
                         ['/connections/' + ids[0], '/connections/' + ids[3], '/connections/' + ids[0]])


class BarrierTests(unittest.TestCase):
    def test_refuses_and_holds_the_port(self):
        barrier = controller.Barrier()
        self.addCleanup(barrier.close)
        self.assertEqual(refusal(barrier.port), b'HTTP/1.1 503 Service Unavailable')
        self.assertEqual(refusal(barrier.port, b'\x05\x01\x00'), b'\x05\xff')
        with self.assertRaises(UnblockError) as caught:
            controller.Barrier(barrier.port)
        self.assertEqual(caught.exception.code, 'port_unavailable')
        barrier.close()
        barrier.close()
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(('127.0.0.1', barrier.port)), 0)
        controller.Barrier(barrier.port).close()    # Free at once, despite the connections above.
        # Only a new port is asked first. A question about the own one would leave it to nobody for a while.
        with refusals(.1) as asked:
            controller.Barrier(barrier.port).close()
            self.assertEqual(asked, [barrier.port])
            controller.Barrier(barrier.port, ours=True).close()
            self.assertEqual(asked, [barrier.port])

    def test_a_port_that_is_closed_for_udp_is_left_alone(self):
        # Windows with Hyper-V: the system offers a TCP port, and the next ones, from a block reserved for UDP.
        offered = set()

        class Socket(socket.socket):
            def bind(self, address):
                if self.type == socket.SOCK_DGRAM and address[1] in offered:
                    raise PermissionError(errno.EACCES, 'reserved')
                super().bind(address)
                if not address[1]:
                    offered.add(self.getsockname()[1])

        with mock.patch.object(socket, 'socket', Socket):
            barrier = controller.Barrier()
            self.addCleanup(barrier.close)
            port = controller._free_port()
        self.assertEqual(refusal(barrier.port), b'HTTP/1.1 503 Service Unavailable')
        self.assertTrue(offered.isdisjoint((barrier.port, port)))
        with (mock.patch.object(Socket, 'bind', side_effect=OSError), mock.patch.object(socket, 'socket', Socket),
              mock.patch.object(Socket, 'connect_ex', return_value=errno.ECONNREFUSED)):
            self.assertRaisesRegex(UnblockError, 'port_unavailable', controller.Barrier)

    @unittest.skipIf(os.name == 'nt', 'descriptor numbers have no limit there')
    def test_works_next_to_a_scan_with_many_open_sockets(self):
        import resource
        limits = resource.getrlimit(resource.RLIMIT_NOFILE)
        if limits[1] not in (-1, resource.RLIM_INFINITY) and limits[1] < 1300:
            self.skipTest('the system allows too few descriptors')
        resource.setrlimit(resource.RLIMIT_NOFILE, (max(limits[0], 1300), limits[1]))
        self.addCleanup(resource.setrlimit, resource.RLIMIT_NOFILE, limits)
        held = [os.open(os.devnull, os.O_RDONLY)]
        try:
            while held[-1] < 1030:          # select() refuses numbers from 1024 on.
                held.append(os.dup(held[0]))
            barrier = controller.Barrier()
            try:
                self.assertEqual(refusal(barrier.port), b'HTTP/1.1 503 Service Unavailable')
            finally:
                barrier.close()
        finally:
            for number in held:
                os.close(number)


class CheckTests(FakeCase):
    def check(self, nodes, **options):
        return controller.check(None, nodes, url=URL, timeout=1, cores=self.cores, **options)

    def test_every_node_gets_a_result_in_order(self):
        self.health(fast=5, slow=40, dead='timeout', bad='error')
        nodes = [node('slow'), node('dead'), node('rejected', cipher='broken'), node('fast'), node('bad')]
        seen = []
        rows = self.check(nodes, on_result=seen.append)
        self.assertEqual([(row.node.name, row.delay, row.code) for row in rows], [
            ('slow', 40, None), ('dead', None, 'timeout'), ('rejected', None, 'invalid'), ('fast', 5, None),
            ('bad', None, 'auth')])      # The connection was closed after the core had dialled the node.
        self.assertEqual([row.node.name for row in controller.rank(rows)], ['fast', 'slow'])
        self.assertCountEqual(seen, rows)
        self.assertNotIn('secret-of-node', json.dumps([row.public() for row in rows]) + repr(rows))

    def test_a_node_that_kills_the_core_is_isolated(self):
        self.health(a=1, b=1, killer='crash', c=1)
        rows = self.check([node('a'), node('b'), node('killer'), node('c')], parallel=1)
        self.assertEqual({row.node.name: row.code for row in rows},
                         {'a': None, 'b': None, 'killer': 'unknown', 'c': None})

    def test_a_node_that_breaks_the_document_is_isolated(self):
        # The core names no position here, so the batch is halved.
        self.health(a=1, b=1, c=1)
        rows = self.check([node('a'), node('b'), node('p', cipher='poison'), node('c')])
        self.assertEqual([row.code for row in rows], [None, None, 'invalid', None])

    def test_a_wireguard_node_looks_up_the_test_address_behind_itself(self):
        # Its outbound resolves names here. The resolver of the provider may lie, and a good node would look dead.
        self.health(wg=1, a=1)
        keys = {name: 'yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIgJBgB3fBmk=' for name in ('private-key', 'public-key')}
        wireguard = Node.build(dict(type='wireguard', server='wg.test', port=1, ip='10.0.0.2', **keys), 'wg')
        seen, load = [], controller.Controller.load
        with mock.patch.object(controller.Controller, 'load', lambda found, payload, **options: seen.append(
                json.loads(payload)) or load(found, payload, **options)):
            self.assertTrue(all(row.ok for row in self.check([wireguard, node('a')])))
        own, other = seen[0]['proxies']
        self.assertTrue(own['remote-dns-resolve'] and own['dns'] and own['udp'] and 'dns' not in other)
        self.assertNotIn('dns', wireguard.options)

    def test_stops_after_enough_working_nodes(self):
        self.health(**{f'n{index}': 1 for index in range(30)})
        rows = self.check([node(f'n{index}') for index in range(30)], want=3, batch=10, jobs=1, parallel=1)
        self.assertEqual([row.code for row in rows], [None] * 3 + ['not_checked'] * 27)
        # The other two batches never got a core.
        self.assertEqual(self.starts(), 1)

    def test_a_few_working_nodes_do_not_wait_for_the_silent_ones(self):
        self.health(a=1, b=1, **{f's{index}': 'slow' for index in range(4)})
        nodes = [node(name) for name in ('s0', 'a', 's1', 'b', 's2', 's3')]
        self.enterContext(mock.patch.object(controller, 'QUIET', .2))
        started = time.monotonic()
        rows = controller.check(None, nodes, url=URL, timeout=20, cores=self.cores, few=2)
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual({row.node.name: row.code for row in rows},
                         {'a': None, 'b': None, **{f's{index}': 'not_checked' for index in range(4)}})

    def test_batches_have_their_own_cores(self):
        self.health(**{f'n{index}': 1 for index in range(5)})
        rows = self.check([node(f'n{index}') for index in range(5)], batch=2)
        self.assertTrue(all(row.ok for row in rows))
        self.assertEqual(self.starts(), 3)

    def test_cancel_does_not_wait_for_the_timeout(self):
        self.health(a=1, b='slow', c='slow')
        cancel, started = threading.Event(), time.monotonic()
        rows = controller.check(None, [node('a'), node('b'), node('c')], url=URL, timeout=8, cores=self.cores,
                                cancelled=cancel.is_set, on_result=lambda row: cancel.set())
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual([row.code for row in rows], [None, 'not_checked', 'not_checked'])

    def test_one_missed_start_does_not_lose_a_long_scan(self):
        self.health(**{f'n{index}': 1 for index in range(4)})
        nodes, start, failures = [node(f'n{index}') for index in range(4)], self.cores.start, []

        def missed(*args):
            if not failures:
                failures.append(1)
                raise UnblockError('listener_unverified')
            return start(*args)

        with mock.patch.object(self.cores, 'start', missed):
            self.assertTrue(all(row.ok for row in self.check(nodes, batch=2, jobs=1)))
        # A computer that cannot start a core at all is told so at once, not after every batch.
        for problem, code in ((UnblockError('listener_unverified'), 'listener_unverified'),
                              (ValueError('filedescriptor out of range in select()'), 'core_start_failed')):
            with mock.patch.object(self.cores, 'start', side_effect=problem) as broken:
                self.fails(code, self.check, nodes, batch=1, jobs=1)
                self.assertLessEqual(broken.call_count, 2)

    @unittest.skipIf(os.name == 'nt', 'a job object does this on Windows')
    def test_privileged_core_ends_with_a_killed_application(self):
        # The guard refuses root, so such a core is a direct child with a watcher.
        self.health()
        script = ('import sys, time\n'
                  'from proxy_workbench.unblock.connection.controller import Core\n'
                  'from tests.unblock.connection.test_unblock_runtime import FakeCores\n'
                  'core = Core(FakeCores(sys.argv[1])); print(core._child.pid, flush=True); time.sleep(30)')
        with subprocess.Popen([sys.executable, '-c', script, str(self.folder)], stdout=subprocess.PIPE,
                              cwd=Path(__file__).resolve().parents[3],
                              env=dict(os.environ, TMPDIR=str(self.folder))) as application:
            try:
                pid = int(application.stdout.readline())
                self.assertFalse(gone(pid))
            finally:
                application.kill()
        self.addCleanup(lambda: gone(pid) or kill(pid))
        self.wait(lambda: gone(pid))

    def test_empty_list_needs_no_core(self):
        self.assertEqual(controller.check('/nowhere', []), [])


class Settings:
    """Injected system proxy operations that remember every write."""
    write_supported = True

    def __init__(self):
        self.fields, self.writes = {'HTTPEnable': 0, 'HTTPSEnable': 0}, []

    def read(self):
        return system_proxy.Snapshot('service', dict(self.fields), False, False, False, False)

    def compare_exchange(self, expected, replacement):
        if expected.fields != self.fields:
            return False
        self.fields = dict(replacement)
        self.writes.append(replacement)
        return True


class SessionCase(FakeCase):
    def setUp(self):
        super().setUp()
        # A second process per core costs time. The tests of `check` run with the real watcher.
        patch = mock.patch.object(controller, '_watched', lambda pid: nullcontext())
        patch.start()
        self.addCleanup(patch.stop)

    def session(self, **options):
        options = dict(dict(timing=FAST, cores=lambda: self.cores, profile=PROFILE,
                            route=lambda: self.route), **options)
        self.route = ('10.0.0.2',)
        session = runtime.Session(None, **options)

        def finish():
            session.stop()
            self.assertEqual([row for row in session.state()['events'] if row['event'] == 'supervisor_error'], [])

        self.addCleanup(finish)
        return session

    @staticmethod
    def names(session):
        return [row['event'] for row in session.state()['events']]

    @staticmethod
    def current(session):
        return (session.state()['current'] or {}).get('name')

    def after_takeover(self, session, name):
        # A quick switch is followed by a check of the new route and a first probe of the spare.
        # Restoring the old server in the middle can change the core's automatic group on its own.
        self.wait(lambda: self.current(session) == name and session._changed > 0
                  and session._warm_at > session._changed and not session._warming and not session._hurry)

    def hold(self, port):
        sock = socket.create_connection(('127.0.0.1', port), 5)
        self.addCleanup(sock.close)
        sock.sendall(b'GET http://visited.example/hold HTTP/1.1\r\n\r\n')
        self.assertIn(b'X-Node: ', sock.recv(4096))
        return sock

    def closed(self, sock, seconds=3.0):
        sock.settimeout(seconds)
        try:
            return sock.recv(1) == b''
        except ConnectionError:
            return True
        except TimeoutError:
            return False


class SessionTests(SessionCase):
    def test_start_chooses_a_working_node_and_stop_frees_the_port(self):
        self.health(near=5, far=60)
        session = self.session()
        state = session.start([node('dead'), node('far'), node('near')], Options())
        self.assertEqual((state['state'], state['code'], state['selected']), ('on', None, 'auto'))
        self.wait(lambda: self.current(session) == 'near'
                  and all(row['code'] != 'not_checked' for row in session.state()['nodes']))
        self.assertEqual(request(state['port']), 'near')
        self.wait(lambda: session.state()['traffic']['down_total'] >= 40)
        rows = {row['name']: (row['delay'], row['code']) for row in session.state()['nodes']}
        self.assertEqual(rows, {'near': (5, None), 'far': (60, None), 'dead': (None, 'timeout')})
        text = json.dumps(session.state())
        self.assertNotIn('secret-of-node', text)
        self.assertNotIn('visited.example', text)
        self.fails('already_running', session.start, [node('near')])
        self.assertEqual(session.stop()['state'], 'off')
        controller.Barrier(state['port']).close()
        self.assertEqual(session.stop()['state'], 'off')
        self.fails('not_running', session.select, 'near')
        # The same object starts again.
        self.assertEqual(session.start([node('far')], Options())['state'], 'on')

    def test_configuration_is_closed_whatever_the_builder_returns(self):
        self.health(a=1, b=1)
        seen = []
        profile = SimpleNamespace(**dict(vars(PROFILE), encode=lambda config: seen.append(config) or
                                         json.dumps(config).encode()))
        session = self.session(profile=profile)
        session.start([node('a'), node('b')], Options())
        config = seen[-1]
        self.assertRegex(config['external-controller'], r'^127\.0\.0\.1:\d+$')
        self.assertEqual((config['allow-lan'], config['bind-address'], config['profile']),
                         (False, '127.0.0.1', {'store-selected': False}))
        self.assertEqual([group['proxies'] for group in config['proxy-groups']],
                         [['Auto', 'a', 'b', 'REJECT'], ['a', 'b']])
        # The port opens only after the configuration was accepted.
        self.assertEqual(config['mixed-port'], 0)
        calls = self.calls()
        self.assertLess(calls.index('PUT proxies/Open REJECT'), calls.index('PATCH configs'))

    def test_failed_node_is_replaced_and_its_connections_close(self):
        self.health(a=1, b=30)
        session = self.session()
        port = session.start([node('a'), node('b')], Options())['port']
        self.wait(lambda: self.current(session) == 'a')
        sock, before = self.hold(port), len(session.state()['events'])
        self.health(b=30)
        self.assertTrue(self.closed(sock))
        self.wait(lambda: self.current(session) == 'b')
        self.assertEqual(request(port), 'b')
        # The state names the new node first, then the old connections close, and only then comes the event.
        self.wait(lambda: any(row['event'] == 'switched' for row in session.state()['events'][before:]))
        events = session.state()['events'][before:]     # On a busy computer 'b' may have been the first one.
        names = [row['event'] for row in events]
        self.assertLess(names.index('node_failed'), names.index('switched'))
        self.assertEqual([row['name'] for row in events if row['event'] in ('node_failed', 'switched')], ['a', 'b'])
        self.assertEqual(set(events[-1]) - {'at', 'event', 'node', 'name', 'count', 'code', 'port'}, set())

    def test_a_sudden_silence_is_a_reason_to_ask_at_once(self):
        """The usual request comes every hour here, so only the silence of the traffic can bring the change."""
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, probe=3600, hesitate=.2))
        port = session.start([node('a'), node('b')], Options())['port']
        self.wait(lambda: self.current(session) == 'a')
        self.wait(lambda: session.state()['traffic']['down_total'] >= 40)
        # Everybody has what they wanted: the server answers the question, and nothing changes.
        self.health(**{'a': 1, 'b': 30, 'traffic': 'silent'})
        self.wait(lambda: session._vains == 1)
        self.assertEqual(self.current(session), 'a')
        self.assertNotIn('node_failed', self.names(session))
        # It is asked once for each silence, and not again before some time has passed.
        self.health(a=1, b=30)
        self.wait(lambda: session._vains == 0)
        session._vain = float('-inf')
        began = time.monotonic()
        self.health(**{'a': 'slow', 'b': 30, 'traffic': 'silent'})
        self.wait(lambda: self.current(session) == 'b')
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual(request(port), 'b')
        self.assertIn('node_failed', self.names(session))

    def test_when_nobody_answers_it_is_the_network(self):
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, probe=3600, hesitate=.2, failures=1000))
        session.start([node('a'), node('b')], Options())
        self.wait(lambda: self.current(session) == 'a' and session.state()['traffic']['down_total'] >= 40)
        self.health(**{'a': 'error', 'b': 'error', 'traffic': 'silent'})
        self.wait(lambda: session._vains >= 1)
        self.assertEqual((session.state()['state'], self.current(session)), ('on', 'a'))

    REFUSED = ('[TCP] dial Open (match Match/) 127.0.0.1:5000 --> visited.example:443 error: '
               'a.test:443 connect error: dial tcp 192.0.2.1:443: connect: connection refused')

    def begun(self, table, *names, timing=None, options=None, rule=None):
        """A session on the first of these servers. The usual request comes every hour, so a change has another reason."""
        self.health(**table)
        session = self.session(timing=replace(FAST, **{'probe': 3600, 'hesitate': .2, **(timing or {})}))
        session.rule = rule
        session.start([node(name) for name in names], options or Options())
        self.wait(lambda: self.current(session) == names[0]
                  and all(row['code'] != 'not_checked' for row in session.state()['nodes']))
        self.wait(lambda: session._heard)
        return session

    def test_the_first_refused_connection_brings_the_spare_server(self):
        """It has answered lately and the machine has said no, so nobody waits for one more answer of the spare one."""
        session = self.begun(dict(a=1, b=30, c=60), 'a', 'b', 'c')
        before, sock = len(self.asked()), self.hold(session.port)
        self.health(a='error', b=30, c=60, logs=self.REFUSED)
        self.wait(lambda: self.current(session) == 'b')
        self.assertTrue(self.closed(sock))
        self.assertEqual(request(session.port), 'b')
        self.wait(lambda: 'switched' in self.names(session)[-2:] and len(self.asked()) > before + 1)
        self.assertEqual(self.asked()[before], 'Open')          # The one in use was asked, the spare one only as the new way.
        self.assertNotIn('b', self.asked()[before:])
        self.assertEqual([row['name'] for row in session.state()['events'][-2:]], ['a', 'b'])

    def test_a_spare_server_that_has_died_as_well_is_left_at_once(self):
        session = self.begun(dict(a=1, b=30, c=60), 'a', 'b', 'c')
        self.health(a='error', c=60, logs=self.REFUSED)
        self.wait(lambda: self.current(session) == 'c')
        self.assertEqual(request(session.port), 'c')

    def test_a_failure_that_is_no_refusal_costs_nothing_when_the_network_is_gone(self):
        """An unreachable network fails at once too. The connections and the address stay for the time after it."""
        session = self.begun(dict(a=1, b=30), 'a', 'b', timing=dict(failures=10 ** 6))
        sock = self.hold(session.port)
        self.health(a='error', b='error', logs=self.REFUSED.replace('connection refused', 'network is unreachable'))
        self.wait(lambda: session._failed >= 2)
        self.assertEqual(self.current(session), 'a')
        self.health(a=1, b=30)
        self.wait(lambda: session._failed == 0)
        self.assertNotIn('switched', self.names(session))
        self.assertFalse(self.closed(sock, .2))

    def test_a_question_without_an_answer_is_a_first_sign(self):
        """Bytes leave and none come back. The server hesitates, the other one answers, and nobody waits for a second sign."""
        session = self.begun(dict(a=1, b=30), 'a', 'b', timing=dict(hush=10 ** 6, timeout=20))
        self.health(a='slow', b=30, traffic='asked')
        self.wait(lambda: self.current(session) == 'b')

    def test_first_signs_that_mean_nothing_become_rare_and_hold_nothing_up(self):
        session = self.begun(dict(a=1, b=30), 'a', 'b', timing=dict(hush=10 ** 6))
        self.health(a=1, b=30, traffic='asked')
        self.wait(lambda: session._hinted > 0)
        self.assertEqual((session._vains, self.current(session)), (0, 'a'))
        before = self.asked().count('Open')
        self.health(a=1, b=30)
        self.wait(lambda: time.monotonic() - session._heard < .05)
        self.health(a=1, b=30, traffic='asked')
        self.wait(lambda: time.monotonic() - session._heard > .5)
        self.assertEqual(self.asked().count('Open'), before)
        session._doubt(session._core)       # A good reason does not wait for ten seconds because of them.
        self.wait(lambda: session._vains == 1)
        self.assertEqual(self.asked().count('Open'), before + 1)

    def test_a_sign_does_not_wait_for_the_end_of_the_usual_request(self):
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, timeout=20, hesitate=.2))
        session.start([node('a'), node('b')], Options())
        self.wait(lambda: self.current(session) == 'a' and session._heard)
        self.health(a='slow', b=30)         # The next usual request hangs for twenty seconds.
        before = self.asked().count('Open')
        self.wait(lambda: self.asked().count('Open') > before)
        time.sleep(.1)
        self.assertEqual(self.current(session), 'a')
        self.health(a='slow', b=30, traffic='asked')
        self.wait(lambda: self.current(session) == 'b')

    def test_the_spare_server_is_kept_warm_while_somebody_uses_the_connection(self):
        session = self.begun(dict(a=1, b=30, c=60), 'a', 'b', 'c', timing=dict(spare=.1))
        before = len(self.asked())
        self.wait(lambda: len(self.asked()) >= before + 3)
        self.assertEqual({*self.asked()[before:]}, {'b'})       # Only the best one, and nothing else is disturbed.
        self.health(a=1, c=60)
        self.wait(lambda: session._health[node('b').key].code == 'timeout' and self.asked()[-1] == 'c')
        self.assertEqual(self.current(session), 'a')
        self.assertNotIn('switched', self.names(session))
        # Nobody has used the connection for a long time.
        self.health(a=1, c=60, traffic='silent')
        self.wait(lambda: time.monotonic() - session._heard > .3)
        with mock.patch('proxy_workbench.unblock.connection.runtime_spare.UNUSED', .1):
            time.sleep(.3)
            self.wait(lambda: not session._warming)
            before = len(self.asked())
            for _ in range(20):
                session._warm_at = 0.0
                session._keep_warm(session._core)
            self.assertFalse(session._warming)
            self.assertEqual(len(self.asked()), before)

    def test_only_a_server_that_is_allowed_takes_over(self):
        """The spare one answers, but nobody has proved that it hides the address. The traffic stops instead."""
        good = {'a'}
        rule = SimpleNamespace(back=lambda: False, past=lambda: False,
                               server=lambda row, route=(), pairs=False: row.name in good)
        session = self.begun(dict(a=1, b=30, c=60), 'a', 'b', 'c', rule=rule, timing=dict(spare=.1, failures=10 ** 6))
        before = len(self.asked())
        time.sleep(.3)
        self.assertEqual(self.asked()[before:], [])         # Nobody is even asked as a spare one.
        self.health(a='error', b=30, c=60, logs=self.REFUSED)
        self.wait(lambda: session.state()['state'] == 'no_node')
        self.assertEqual((session.state()['code'], self.current(session)), ('exit_unproven', None))
        self.assertEqual(request(session.port), '')
        self.assertNotIn('PUT proxies/Open b', self.calls())
        self.assertNotIn('PUT proxies/Open DIRECT', self.calls())
        good.add('c')
        session.look()
        self.wait(lambda: self.current(session) == 'c')
        self.assertNotIn('PUT proxies/Open b', self.calls())

    def test_the_own_server_takes_over_from_a_stranger_as_soon_as_it_works(self):
        """Strangers only help out. A moment without an answer must not leave the traffic with one of them for hours."""
        own, fast, slow = node('own'), *(Node.build(dict(type='ss', server=f'{name}.test', port=443, cipher='aes-128-gcm',
                                                         password='secret-of-node'), name, 'public') for name in ('fast', 'slow'))
        table = dict(own=40, fast=1, slow=30)
        self.health(**table)
        with mock.patch.object(pins, 'look', lambda nodes: tuple(nodes)), mock.patch.object(pins, 'table', lambda nodes: {
                f'{name}.test': ('192.0.2.7',) for name in ('fast', 'slow')}):
            session = self.session(timing=replace(FAST, probe=3600, hesitate=.1, spare=.2))
            session.start([own, fast, slow], Options(strategy='fallback'))
            self.wait(lambda: self.current(session) == 'own' and session._heard and session._target == 'Auto')
            self.health(**table | dict(own='error', logs=self.REFUSED))
            self.wait(lambda: self.current(session) == 'fast')
            sock = self.hold(session.port)
            self.health(**table)                    # It was only a moment.
            self.wait(lambda: self.current(session) == 'own')
            self.assertEqual(request(session.port), 'own')
            self.assertFalse(self.closed(sock, .1), 'an open page may end on the server that still works')
            in_order = lambda: session._core.controller.proxy('Open').get('now') == 'Auto'     # noqa: E731
            self.wait(in_order)                     # From here on the core keeps the order by itself again.
            # Another document names one server as well, for example after a new rule for a site.
            session.adjust()
            self.assertFalse(in_order())
            self.wait(in_order)
            # It is dead for longer: the group names the stranger meanwhile, and gets the traffic back for that very reason.
            self.health(**table | dict(own='error', logs=self.REFUSED))
            self.wait(lambda: self.current(session) == 'fast' and in_order())
            self.health(**table)
            session._core.controller.delay('own', URL)      # What the core does by itself once a minute.
            session._next = 0.0
            self.wait(lambda: self.current(session) == 'own')

    def test_an_own_server_is_asked_before_the_strangers(self):
        """The quickest answer would nearly always be that of a stranger."""
        strangers = [Node.build(dict(type='ss', server=f'{name}.test', port=443, cipher='aes-128-gcm', password='secret-of-node'),
                                name, 'public') for name in ('fast', 'slow')]
        table = dict(own=5, other=60, fast=1, slow=2)
        self.health(**table)
        with mock.patch.object(pins, 'look', lambda nodes: tuple(nodes)), mock.patch.object(pins, 'table', lambda nodes: {
                f'{name}.test': ('192.0.2.7',) for name in ('fast', 'slow')}):
            session = self.session(timing=replace(FAST, probe=3600, hesitate=1))
            session.start([node('own'), node('other'), *strangers], Options(strategy='fallback'))
            self.wait(lambda: self.current(session) == 'own' and session._heard)
            # Count only the failover probes, after all four startup answers.
            self.wait(lambda: all(row['delay'] for row in session.state()['nodes']))
            before = len(self.asked())
            self.health(**table | dict(own='error', logs=self.REFUSED.replace('connection refused', 'EOF')))
            self.wait(lambda: self.current(session) not in ('own', None))
            self.assertEqual(self.current(session), 'other')
            self.assertFalse({'fast', 'slow'} & {*self.asked()[before:before + 2]})

    def test_a_server_that_fails_again_soon_waits_longer_for_its_return(self):
        # Nothing here may depend on the speed of the machine: a slow answer is no failure, and nobody goes home by himself.
        spare = 1000.0
        session = self.begun(dict(a=1, b=30), 'a', 'b', options=Options(strategy='fallback'),
                             timing=dict(spare=spare, hesitate=5, timeout=20))
        pauses, tries = [], itertools.count()

        def left():
            """A program that is refused tries again, and one of these signs comes when the session listens."""
            if self.current(session) == 'b':
                return True
            self.health(a='error', b=30, logs=self.REFUSED.replace('visited.example', f'visited{next(tries)}.example'))
            time.sleep(.5)
            return False
        for _ in range(3):
            self.wait(left, 60)
            pauses.append(session._away)
            self.assertGreater(session._home_at, time.monotonic())
            self.health(a=1, b=30)
            self.wait(lambda: not session._hurry, 60)
            session._return_home(session._epoch, next(item for item in session._live if item.name == 'a'))
            self.assertEqual(self.current(session), 'a')
        self.assertEqual([round(pause / spare) for pause in pauses], [1, 2, 4])

    def test_a_server_that_nobody_prefers_does_not_get_the_traffic_back(self):
        session = self.begun(dict(a=1, b=30), 'a', 'b', options=Options(strategy='fallback'), timing=dict(spare=3600))
        session.prefers = lambda node: False
        self.health(a='error', b=30, logs=self.REFUSED)
        self.after_takeover(session, 'b')
        with suppress(UnblockError):
            session._core.controller.delay('a', URL)
        self.assertEqual(session._core.controller.current('Auto'), 'b')
        looked, look = threading.Event(), session._look_home

        def watch(core):
            before = session._home_at
            look(core)
            if session._home_at != before:
                looked.set()
        session._look_home = watch
        session._home_at = 0.0
        session._kick.set()
        self.assertTrue(looked.wait(5))
        self.assertEqual(session._core.controller.proxy('Open').get('now'), 'b')
        self.health(a=1, b=30)
        session._core.controller.delay('a', URL)
        self.assertEqual(session._core.controller.current('Auto'), 'a')
        asked_before = len(self.asked())
        looked.clear()
        session._home_at = 0.0
        session._kick.set()
        self.assertTrue(looked.wait(5))
        self.assertNotIn('a', self.asked()[asked_before:])
        self.assertEqual(session._core.controller.proxy('Open').get('now'), 'b')
        self.assertEqual(self.current(session), 'b')
        self.assertEqual(request(session.port), 'b')

    def test_choose_does_not_hand_open_to_auto_past_an_unpreferred_server(self):
        self.health(a='error', b=30, c=10)
        session = self.session(timing=replace(FAST, probe=3600, spare=3600))
        session.prefers = lambda node: False
        session.start([node('a'), node('b'), node('c')], Options(strategy='fallback'))
        self.wait(lambda: session._home_at > 0 and self.current(session) == 'b')
        self.assertEqual(session._core.controller.proxy('Open').get('now'), 'b')
        self.health(a=1, b=30, c=10)
        session._core.controller.delay('a', URL)
        self.assertEqual(session._core.controller.current('Auto'), 'a')
        self.assertEqual(self.current(session), 'b')
        self.assertEqual(request(session.port), 'b')

    def test_passed_pins_open_when_auto_moves_past_an_unpreferred_server(self):
        session = self.begun(dict(a=1, b=30), 'a', 'b', options=Options(strategy='fallback'),
                             timing=dict(probe=3600, spare=3600))
        self.wait(lambda: session._home_at > 0 and session._target == 'Auto' and self.current(session) == 'a')
        self.assertEqual(session._core.controller.proxy('Open').get('now'), 'Auto')
        session.prefers = lambda node: False
        self.health(a='error', b=30)
        with suppress(UnblockError):
            session._core.controller.delay('a', URL)
        self.assertEqual(session._core.controller.current('Auto'), 'b')
        passed_ev, orig_passed = threading.Event(), session._passed

        def watch(core, delay):
            orig_passed(core, delay)
            passed_ev.set()
        session._passed = watch
        session._next = 0.0
        session._kick.set()
        self.assertTrue(passed_ev.wait(5))
        self.assertEqual(self.current(session), 'b')
        self.assertEqual(session._core.controller.proxy('Open').get('now'), 'b')
        self.assertEqual(session._target, 'b')
        self.health(a=1, b=30)
        session._core.controller.delay('a', URL)
        self.assertEqual(self.current(session), 'b')
        self.assertEqual(request(session.port), 'b')

    def test_look_home_finds_a_preferred_server_ahead_even_behind_an_unpreferred_one(self):
        self.health(own='error', mid='error', tail=30)
        session = self.session(timing=replace(FAST, probe=3600, spare=3600))
        session.prefers = lambda node: node.name == 'own'
        session.start([node('own'), node('mid'), node('tail')], Options(strategy='fallback'))
        self.wait(lambda: session._home_at > 0 and not session._homing and self.current(session) == 'tail')
        self.health(own='error', mid=10, tail=30)
        session._core.controller.delay('mid', URL)
        self.assertEqual(session._core.controller.current('Auto'), 'mid')
        self.health(own=5, mid=10, tail=30)
        asked_before = len(self.asked())
        session._home_at = 0.0
        session._kick.set()
        self.wait(lambda: self.current(session) == 'own')
        asked = self.asked()[asked_before:]
        self.assertIn('own', asked)
        self.assertNotIn('mid', asked)
        self.assertEqual(request(session.port), 'own')
        self.assertEqual(session._core.controller.proxy('Open').get('now'), 'Auto')
        session.stop()

        # A second preferred server behind an unpreferred one returns directly without handing Open to Auto.
        self.health(own1='error', mid='error', own2='error', tail=30)
        second = self.session(timing=replace(FAST, probe=3600, spare=3600))
        second.prefers = lambda node: node.name in ('own1', 'own2')
        second.start([node('own1'), node('mid'), node('own2'), node('tail')], Options(strategy='fallback'))
        self.wait(lambda: second._home_at > 0 and not second._homing and self.current(second) == 'tail')
        self.health(own1='error', mid=10, own2=20, tail=30)
        second._core.controller.delay('mid', URL)
        self.assertEqual(second._core.controller.current('Auto'), 'mid')
        asked_before = len(self.asked())
        second._home_at = 0.0
        second._kick.set()
        self.wait(lambda: self.current(second) == 'own2')
        asked = self.asked()[asked_before:]
        self.assertIn('own1', asked)
        self.assertIn('own2', asked)
        self.assertNotIn('mid', asked)
        self.assertEqual(second._core.controller.proxy('Open').get('now'), 'own2')

    def test_a_lost_packet_does_not_cost_the_server(self):
        """The system repeats a lost first packet after one second. The answer comes then, and nothing changes."""
        self.assertGreater(runtime.Timing().hesitate, 1.2)
        session = self.begun(dict(a=1, b=30), 'a', 'b', timing=dict(timeout=5))
        session.timing = replace(session.timing, hesitate=runtime.Timing().hesitate)
        before = self.asked().count('Open')
        self.health(a=1100, b=30, traffic='asked')
        self.wait(lambda: self.asked().count('Open') > before)
        self.wait(lambda: session._hinted > 0)
        self.assertEqual(self.current(session), 'a')
        self.assertNotIn('node_failed', self.names(session))

    def test_devices_of_a_gateway_are_heard_as_well(self):
        """Those that may go directly without a server have a group of their own, and the core names it in its log."""
        line = self.REFUSED.replace('dial Open (match Match/)', 'dial Spare (match SrcIPCIDR/192.168.1.5/32)')
        session = self.begun(dict(a=1, b=30), 'a', 'b')
        self.health(a='error', b=30, logs=line)
        self.wait(lambda: self.current(session) == 'b')
        # While they go directly, a refusal is that of the site and says nothing about any server.
        core, session._turned_away = SimpleNamespace(controller=SimpleNamespace(warnings=lambda stop: [line])), float('-inf')
        for spared in (True, False):
            with mock.patch.object(session, '_doubt') as doubt, mock.patch.object(session, '_spared', spared):
                session._overhear(core, None)
            self.assertEqual((doubt.called, session._turned_away > 0), (not spared, not spared))

    def test_the_server_in_use_keeps_its_time_when_all_others_refuse(self):
        """Else "nobody answers" is noted, and a real failure in the next seconds is not looked at."""
        session = self.begun(dict(a=1, b=30), 'a', 'b', timing=dict(hesitate=2, timeout=5))
        self.health(a=1200, b='error', traffic='asked')
        self.wait(lambda: session._hinted > 0 and session._health[node('a').key].delay == 1200)
        self.assertEqual(session._vain, float('-inf'))

    def test_the_first_server_of_a_chain_never_takes_over(self):
        """It answers, and that says only that the network is fine. The way stays for the exit to come back."""
        self.health(entry=1, exit=5)
        session, nodes = self.session(timing=replace(FAST, probe=3600, hesitate=.1, failures=10 ** 6)), [node('entry'), node('exit')]
        session.start(nodes, Options(chain=tuple(item.key for item in nodes)))
        self.wait(lambda: self.current(session) == 'exit' and session._heard)
        before = len(self.calls())
        self.health(entry=1, exit='error', logs=self.REFUSED)
        self.wait(lambda: session._failed >= 2)
        self.assertEqual((session.state()['state'], self.current(session)), ('on', 'exit'))
        self.assertFalse([line for line in self.calls()[before:] if line.endswith((' REJECT', ' entry', ' DIRECT'))])
        self.health(entry=1, exit=5)
        self.wait(lambda: session._failed == 0)

    def test_a_chosen_server_gets_a_second_chance(self):
        """It may be starting again. The choice of the person is worth a second."""
        session = self.begun(dict(a=1, b=30), 'a', 'b', timing=dict(retry=1))
        session.select('a')
        self.wait(lambda: session.state()['selected'] != 'auto' and session._next > time.monotonic() + 60)
        before = self.asked().count('Open')
        self.health(a='error', b=30, logs=self.REFUSED)
        self.wait(lambda: self.asked().count('Open') > before)
        self.health(a=1, b=30)
        self.wait(lambda: self.asked().count('Open') > before + 1)
        self.wait(lambda: session._hinted > 0)
        self.assertEqual((self.current(session), session.state()['selected']), ('a', node('a').key[:16]))
        self.assertNotIn('switched', self.names(session))

    def test_failover_does_not_wait_for_silent_nodes(self):
        self.health(a=1, b=20, c=30)
        session = self.session(timing=replace(FAST, timeout=20))
        session.start([node('a'), node('b'), node('c')], Options())
        self.wait(lambda: self.current(session) == 'a')
        # The first answer opens the session before the other startup probes have even begun.
        self.wait(lambda: all(row['delay'] for row in session.state()['nodes']))
        self.health(b=20, c='slow')
        self.wait(lambda: self.current(session) == 'b')

    def test_only_the_exit_of_a_chain_counts(self):
        self.health(entry=1, spare=1)
        session = self.session()
        nodes = [node('spare'), node('entry'), node('exit')]
        options = Options(chain=(nodes[1].key, nodes[2].key))
        port = session.start(nodes, options)['port']
        self.assertEqual([row['name'] for row in session.state()['nodes']], ['entry', 'exit'])
        self.assertEqual((session.state()['state'], request(port)), ('no_node', ''))
        self.health(exit=1)
        self.wait(lambda: self.current(session) == 'exit')
        self.assertEqual(request(port), 'exit')
        self.fails('unknown_node', session.select, 'entry')

    def test_labels_of_the_core_and_a_session_without_nodes(self):
        self.health(open=1)
        session = self.session()
        state = session.start([node('Open', server='Open.test')], Options())
        self.assertEqual(state['current']['name'], 'Open (node)')
        session.stop()
        # A local bypass alone: nothing to test, everything still goes through the main group.
        state = session.start([], Options())
        self.assertEqual((state['state'], state['nodes'], request(state['port'])), ('on', [], 'Desync'))

    def test_node_that_kills_the_core_is_left_out(self):
        self.health(a=20, killer='crash')
        session = self.session(timing=replace(FAST, restart=(.01,)))
        session.start([node('killer'), node('a')], Options())
        self.wait(lambda: session.state()['state'] == 'on' and len(session.state()['nodes']) == 1)
        self.assertEqual(self.current(session), 'a')

    def test_one_lost_answer_does_not_switch(self):
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, failures=10 ** 6))
        session.start([node('a'), node('b')], Options())
        self.wait(lambda: self.current(session) == 'a')
        before = len(self.names(session))
        self.health(b=30)
        self.wait(lambda: session._failed >= 3)
        self.assertEqual(self.current(session), 'a')
        self.health(a=1, b=30)
        self.wait(lambda: session._failed == 0)
        self.assertNotIn('switched', self.names(session)[before:])

    def test_kill_switch_refuses_until_a_node_returns(self):
        self.health(a=1)
        session = self.session()
        port = session.start([node('a'), node('b')], Options())['port']
        sock = self.hold(port)
        self.health()
        self.wait(lambda: session.state()['state'] == 'no_node')
        self.assertTrue(self.closed(sock))
        self.assertEqual(request(port), '')
        self.assertTrue(session.serving())
        self.assertEqual((session.state()['code'], session.state()['current']), ('no_working_node', None))
        self.health(b=1)
        self.wait(lambda: self.current(session) == 'b')
        self.assertEqual(request(port), 'b')
        self.assertEqual(self.names(session).count('no_node'), 1)

    def test_start_without_a_working_node_stays_on_and_waits(self):
        self.health()
        session = self.session()
        state = session.start([node('a')], Options())
        self.assertEqual((state['state'], state['code']), ('no_node', 'no_working_node'))
        self.assertEqual(request(state['port']), '')
        self.health(a=1)
        self.wait(lambda: self.current(session) == 'a')

    def test_without_kill_switch_a_dead_node_ends_serving(self):
        self.health(a=1)
        session = self.session(kill_switch=False)
        session.start([node('a')], Options())
        self.assertTrue(session.serving())
        self.health()
        self.wait(lambda: session.state()['state'] == 'no_node')
        self.assertFalse(session.serving())
        self.assertNotIn('PUT proxies/Open REJECT', self.calls())

    def test_gateway_fail_open_keeps_direct_connections_across_rescans_and_dead_reload(self):
        opts = Options(tun=True, gateway=True, fail_open=True)
        with mock.patch.object(runtime, '_privileged', return_value=True), \
                mock.patch.object(runtime, '_near_dns', return_value=()), \
                mock.patch.object(runtime, '_past_the_adapter', lambda _on: None):
            self.health(a=1, tun='up')
            session = self.session(kill_switch=False, timing=replace(FAST, rescan=(.08,)))
            port = session.start([node('a')], opts)['port']
            self.wait(lambda: session.state()['state'] == 'on')
            self.health(tun='up')
            self.wait(lambda: session.state()['state'] == 'no_node')
            self.assertEqual(request(port), 'DIRECT')
            sock = self.hold(port)
            self.wait(lambda: session._scans >= 3)
            self.assertFalse(self.closed(sock, .05))
            session.reload([node('c')], opts)
            self.assertEqual(request(port), 'DIRECT')
            self.assertFalse(self.closed(sock, .05))
            self.health(c=1, tun='up')
            self.wait(lambda: session.state()['state'] == 'on' and self.current(session) == 'c')
            self.assertTrue(self.closed(sock))
            self.assertEqual(request(port), 'c')

    def pid(self):
        return int(next(line for line in reversed(self.calls()) if line.startswith('START')).split()[1])

    def test_crashed_core_returns_on_the_same_port(self):
        self.health(a=30, b=1)
        session = self.session(timing=replace(FAST, restart=(.6,)))
        port = session.start([node('a'), node('b')], Options())['port']
        session.select('a')
        first = self.pid()
        with refusals() as asked:
            kill(first)
            self.wait(lambda: session.state()['state'] == 'restarting')
            self.wait(lambda: (barrier := session._barrier) and barrier._tcp.fileno() >= 0)
            self.assertNotIn(port, asked)
        self.assertEqual(refusal(port), b'HTTP/1.1 503 Service Unavailable')
        self.assertTrue(session.serving())
        self.wait(lambda: session.state()['state'] == 'on')
        self.assertNotEqual(self.pid(), first)
        self.assertEqual((session.state()['port'], request(port)), (port, 'a'))
        self.assertEqual(session.state()['restarts'], 1)
        self.wait(lambda: session.state()['traffic']['down_total'] >= 80)   # Both cores together.
        names = self.names(session)
        self.assertLess(names.index('core_stopped'), names.index('core_restarted'))

    def test_a_port_that_the_old_core_releases_late_costs_no_second_restart(self):
        # Windows refuses an exclusive bind until the last connection of the port has ended.
        self.health(a=1)
        session = self.session()
        port = session.start([node('a')], Options())['port']
        hold, tries = runtime.Barrier, []

        def late(*args, **options):
            tries.append(args)
            if len(tries) == 1:
                raise UnblockError('port_unavailable')
            return hold(*args, **options)

        with mock.patch.object(runtime, 'Barrier', late):
            kill(self.pid())
            self.wait(lambda: session.state()['restarts'] == 1 and session.state()['state'] == 'on')
        self.assertEqual((tries, request(port)), ([(port,)] * 2, 'a'))
        self.assertNotIn('restart_failed', self.names(session))

    def test_deaf_core_is_replaced(self):
        self.health(a=1)
        session = self.session()
        session.start([node('a')], Options())
        first = self.pid()
        with mock.patch.object(session._core.controller, '_open', side_effect=OSError):
            self.wait(lambda: self.pid() != first)
        self.wait(lambda: session.state()['state'] == 'on')

    def test_busy_port_is_replaced_by_another(self):
        self.health(a=1)
        with socket.socket() as busy:
            busy.bind(('127.0.0.1', 0))
            busy.listen()
            wanted = busy.getsockname()[1]
            session = self.session(port=wanted)
            port = session.start([node('a')], Options())['port']
            self.assertNotEqual(port, wanted)
            self.assertEqual(session.state()['events'][0]['event'], 'port_changed')
            self.assertEqual(request(port), 'a')

    def test_reload_keeps_the_port_and_a_failed_one_changes_nothing(self):
        self.health(a=1, b=1)
        session = self.session()
        port = session.start([node('a')], Options())['port']
        sock = self.hold(port)
        self.fails('invalid_node', session.reload, [node('c', cipher='poison')], Options())
        self.assertEqual((request(port), self.current(session)), ('a', 'a'))
        self.assertEqual([row['name'] for row in session.state()['nodes']], ['a'])
        state = session.reload([node('b'), node('odd', cipher='broken')], Options())
        self.assertEqual((state['port'], state['state'], state['current']['name']), (port, 'on', 'b'))
        self.assertTrue(self.closed(sock))
        self.assertEqual(request(port), 'b')
        self.assertIn('node_rejected', self.names(session))
        self.assertEqual(session._core._child.pid, int(self.calls()[0].split()[1]))        # Still the first process.

    def test_reload_replacing_the_current_node_does_not_probe_the_closed_group(self):
        self.health(a=1, b=1)
        session = self.session()
        port = session.start([node('a')], Options())['port']
        time.sleep(.06)                     # Past `FAST.probe`, so the next tick is ready to probe.
        select, fired = controller.Controller.select, threading.Event()

        def slow_select(found, group, name):
            if name == runtime.REJECT and not fired.is_set():
                fired.set()
                session._kick.set()
                time.sleep(.08)
            return select(found, group, name)

        with mock.patch.object(controller.Controller, 'select', slow_select):
            state = session.reload([node('b'), node('odd', cipher='broken')], Options())
        self.assertTrue(fired.is_set())
        self.assertEqual((state['state'], state['current']['name']), ('on', 'b'))
        self.assertEqual(request(port), 'b')
        self.assertNotIn('supervisor_error', self.names(session))

    def test_reload_out_of_a_wall_waits_for_the_new_server(self):
        session = self.session()
        walled = session.start([runtime.CLOSED], Options())
        self.assertEqual(walled['state'], 'no_node')
        self.health(a=1)
        launch = session._launch

        def slow_launch(*args, **kwargs):
            time.sleep(.1)                  # Several wall ticks pass before the new core is up.
            return launch(*args, **kwargs)

        with mock.patch.object(session, '_launch', side_effect=slow_launch):
            state = session.reload([node('a')], Options())
        self.assertEqual((state['state'], state['current']['name']), ('on', 'a'))
        self.assertEqual(request(state['port']), 'a')

    def test_reload_during_a_refill_waits_for_the_new_server(self):
        self.health(n0=1, n1=1, good=1, n2='slow', n3='slow', n4='slow', n5='slow', n6='slow', n7='slow')
        nodes = [node(f'n{index}') for index in range(8)]
        real_check, in_refill, started = runtime.check, threading.Event(), False

        def watched_check(*args, **kwargs):
            if started:
                in_refill.set()
            return real_check(*args, **kwargs)

        with (mock.patch.object(runtime, 'LIVE_MAX', 4), mock.patch.object(runtime, 'WANT', 2),
              mock.patch.object(runtime, 'check', side_effect=watched_check)):
            session = self.session(timing=replace(FAST, timeout=1.5))
            state = session.start(nodes, Options())
            self.assertEqual(state['state'], 'on')
            started = True
            self.health(good=1, n2='slow', n3='slow', n4='slow', n5='slow', n6='slow', n7='slow')
            self.assertTrue(in_refill.wait(5))
            reloaded = session.reload([node('good')], Options())
        self.assertEqual((reloaded['state'], reloaded['current']['name']), ('on', 'good'))
        self.assertEqual(request(reloaded['port']), 'good')

    def test_captured_long_list_still_answers_after_its_first_round(self):
        self.health(tun='up', n0=1, n1=1)
        nodes = [node(f'n{index}') for index in range(8)]
        with (mock.patch.object(runtime, 'LIVE_MAX', 4), mock.patch.object(runtime, 'WANT', 2),
              mock.patch.object(runtime, '_privileged', return_value=True)):
            session = self.session(timing=replace(FAST, timeout=10))
            launch = session._launch

            def launch_then_die(*args, **kwargs):
                self.health(tun='up', n0='error', n1='error', n2='slow', n3='slow', n4='slow',
                            n5='slow', n6='slow', n7='slow')
                return launch(*args, **kwargs)

            with mock.patch.object(session, '_launch', side_effect=launch_then_die):
                state = self.finishes(session.start, nodes, Options(tun=True), seconds=4.0)
        self.assertEqual(state['state'], 'no_node')

    def rejected(self, session):
        return {row['name'] for row in session.state()['nodes'] if row['code'] == 'invalid'}

    def test_keys_the_core_refuses_do_not_stop_the_others(self):
        # Without a position in the answer, without an answer and without a core after it.
        self.health(a=1, b=1, c=1)
        for cipher in ('broken', 'poison', 'panic', 'fatal'):
            with self.subTest(cipher):
                bad = [node(f'{cipher} {number}', cipher=cipher) for number in range(2)]
                nodes = [bad[0], node('a'), node('b'), bad[1], node('c')]
                session = self.session()
                state = session.start(nodes, Options())
                self.assertEqual((state['state'], state['total']), ('on', 5))
                self.assertEqual(self.rejected(session), {item.name for item in bad})
                self.assertIn(request(state['port']), 'abc')
                events = [row for row in session.state()['events'] if row['event'] == 'node_rejected']
                self.assertEqual({(row['name'], row['code']) for row in events}, {(item.name, 'invalid') for item in bad})
                self.fails('invalid_node', session.select, bad[0].name)
                # The next list does not search for the same keys again, and a removed key is forgotten.
                with mock.patch.object(runtime, 'refused', side_effect=AssertionError):
                    session.reload(nodes[1:], Options())
                self.assertEqual(self.rejected(session), {bad[1].name})
                self.wait(lambda: session.state()['state'] == 'on')
                session.stop()
                self.assertEqual(session.state()['nodes'], [])

    def test_a_refused_key_in_a_new_list_does_not_disturb_the_running_core(self):
        self.health(a=1, b=1)
        session = self.session()
        port = session.start([node('a')], Options())['port']
        sock, seen = self.hold(port), []
        load = controller.Controller.load

        def watched(found, payload, **options):
            seen.append((found is session._core.controller, len(json.loads(payload)['proxies'])))
            return load(found, payload, **options)

        with mock.patch.object(controller.Controller, 'load', watched):
            state = session.reload([node('a'), node('bad', cipher='poison'), node('b')], Options())
        self.assertEqual((state['state'], self.rejected(session)), ('on', {'bad'}))
        # The halves were tried by another core. This one saw the whole list and the good part of it.
        self.assertEqual([size for own, size in seen if own], [3, 2])
        self.assertFalse(self.closed(sock, .2))

    def test_a_list_that_kills_the_core_reaches_the_next_one_without_its_key(self):
        self.health(a=1, b=1)
        session = self.session()
        port = session.start([node('a')], Options())['port']
        state = session.reload([node('b'), node('bad', cipher='fatal')], Options())
        self.wait(lambda: self.current(session) == 'b')
        self.assertEqual((state['port'], request(port), self.rejected(session)), (port, 'b', {'bad'}))
        self.assertEqual(session.state()['restarts'], 1)

    def test_only_refused_keys(self):
        bad = node('bad', cipher='poison')
        self.fails('invalid_node', self.session().start, [bad], Options())
        self.health(a=1)
        # A chain without one of its links would be another route.
        self.fails('invalid_node', self.session().start, [node('a'), bad], Options(chain=(node('a').key, bad.key)))
        # The local bypass works without a single key.
        session = self.session()
        state = session.start([bad], Options(desync_port=1081, mode='blocked'))
        self.assertEqual((state['state'], self.rejected(session)), ('on', {'bad'}))

    def test_a_fault_outside_the_keys_is_not_blamed_on_them(self):
        self.health(a=1)

        def encode(config):                 # Only the configuration of a session has groups.
            wrong = [dict(cipher='poison')] if 'proxy-groups' in config else []
            return json.dumps(dict(config, proxies=[*config['proxies'], *wrong])).encode()

        session = self.session(profile=SimpleNamespace(**dict(vars(PROFILE), encode=encode)))
        self.fails('invalid_core_config', session.start, [node('a'), node('b')], Options())

    def test_reload_that_fails_after_the_core_took_it_goes_back(self):
        self.health(a=1, b=1)
        session = self.session()
        port = session.start([node('a')], Options())['port']
        with mock.patch.object(runtime, '_privileged', return_value=True):
            self.fails('tun_failed', session.reload, [node('b')], Options(tun=True))
        self.assertEqual((request(port), self.current(session)), ('a', 'a'))
        self.assertEqual(session._core.controller.groups()['Open'].members, ('a', 'REJECT'))
        self.assertEqual([row['name'] for row in session.state()['nodes']], ['a'])
        self.assertEqual(self.starts(), 1)

    def test_reload_notices_a_lost_listener(self):
        # The core still names the port, but nobody answers there. The refusal is slow on Windows, and meanwhile the
        # core runs the new list: neither its good nor its dead node may be taken for a node of the old one.
        for answer in (1, 'error'):
            with self.subTest(answer), refusals(.5):
                self.health(a=1, b=answer)
                session = self.session()
                port = session.start([node('a')], Options())['port']
                self.health(a=1, b=answer, port='gone')
                self.fails('port_unavailable', session.reload, [node('b')], Options())
                self.health(a=1, b=answer)
                self.wait(lambda: session.state()['restarts'] == 1 and session.state()['state'] == 'on')
                self.assertEqual((session.state()['port'], request(port)), (port, 'a'))
                self.assertEqual(self.names(session), ['started', 'node_found', 'core_stopped', 'core_restarted',
                                                       'node_found'])
                session.stop()

    def test_reload_without_a_network_does_not_block(self):
        self.health(a=1, b=1)
        session = self.session()
        port = session.start([node('a')], Options())['port']
        self.route = ()
        self.wait(lambda: session.state()['state'] == 'offline')
        self.assertEqual(self.finishes(session.reload, [node('b')], Options())['state'], 'offline')
        self.route = ('10.0.0.2',)
        self.wait(lambda: self.current(session) == 'b')
        self.assertEqual(request(port), 'b')

    def test_trouble_of_the_supervisor_does_not_block_the_caller(self):
        self.health()

        def route(answers=iter([RuntimeError()])):
            for problem in answers:
                raise problem
            return ('10.0.0.2',)

        broken = mock.patch.object(controller.Controller, 'close_connections',
                                   side_effect=UnblockError('controller_failed'))
        for options, patch in ((dict(route=route), nullcontext()), ({}, broken)):
            with self.subTest(sorted(options)), patch:
                session = runtime.Session(None, **dict(dict(
                    timing=FAST, cores=lambda: self.cores, profile=PROFILE, route=lambda: ('10.0.0.2',)), **options))
                self.addCleanup(session.stop)
                self.finishes(session.start, [node('a')], Options())
                self.assertIn('supervisor_error', self.names(session))
                session.stop()

    def test_results_follow_the_list(self):
        self.health(a=1, b=1)
        session = self.session(timing=replace(FAST, probe=60))
        session.start([node('a'), node('gone')], Options())
        self.wait(lambda: all(row['code'] != 'not_checked' for row in session.state()['nodes']))
        self.health(a='slow', b=1)
        renamed = Node('new label', node('a').options)
        # The first answer opens the way. The silent node is still being tested then.
        state = session.reload([node('b'), renamed], Options())
        self.assertEqual(state['current']['name'], 'b')
        # The old result of the same server is shown under the new label until the new one comes.
        self.assertEqual([(row['name'], row['delay']) for row in state['nodes']], [('b', 1), ('new label', 1)])
        self.assertEqual(session._health.keys(), {renamed.key, node('b').key})

    def test_late_answers_about_the_old_list_change_nothing(self):
        self.health(a=1, b=1)
        session = self.session(timing=replace(FAST, probe=60))
        port = session.start([node('a')], Options())['port']
        session.select('a')
        epoch = session._epoch
        session.reload([node('b')], Options())
        session._choose([controller.Result(node('a'), code='timeout')], epoch)
        self.assertEqual((session.state()['state'], request(port)), ('on', 'b'))

    def test_list_longer_than_the_core_takes_works_inside_a_tun(self):
        # A second core would send its tests into the adapter of the first, so none may start.
        nodes = [node(f'n{index}') for index in range(6)]
        with mock.patch.object(runtime, 'LIVE_MAX', 2), mock.patch.object(runtime, '_privileged', return_value=True):
            session = self.session()
            self.health(tun='up', n0=1)
            port = session.start(nodes, Options(tun=True))['port']
            before = self.starts()
            self.health(tun='up', n5=1)
            self.wait(lambda: self.current(session) == 'n5')
            self.assertEqual(request(port), 'n5')
            self.health(tun='up', n1=1)         # Before the current part of the list: the search goes round.
            self.wait(lambda: self.current(session) == 'n1')
            self.health(tun='up', n3=1, n0='error')
            session.reload(nodes, Options(tun=True))
            self.wait(lambda: self.current(session) == 'n3')
            self.health(tun='up', n3='error', n2='error')
            self.assertEqual({row.code for row in session.test()}, {'unknown'})
            self.assertEqual(self.starts(), before)

    def test_mode_that_ignores_the_groups_is_refused(self):
        # The built-in GLOBAL group of the core starts at DIRECT.
        self.health(a=1)
        for mode in ('global', 'direct'):
            self.fails('invalid_core_config', self.session().start, [node('a')], Options(mode=mode))
        self.assertNotIn('PUT configs', self.calls())

    def test_kill_switch_can_be_turned_on_while_running(self):
        self.health(a=1)
        session = self.session(kill_switch=False)
        port = session.start([node('a')], Options())['port']
        session.kill_switch = True
        self.health()
        self.wait(lambda: session.state()['state'] == 'no_node')
        self.assertIn('PUT proxies/Open REJECT', self.calls())
        self.assertEqual(request(port), '')

    def test_impossible_port_is_refused(self):
        for port in (-1, 65536, '80x', True):
            self.fails('invalid_port', runtime.Session, None, port=port)

    def test_reload_keeps_connections_of_a_kept_node(self):
        self.health(a=1, b=500)
        session = self.session()
        port = session.start([node('a')], Options())['port']
        sock = self.hold(port)
        session.reload([node('a'), node('b')], Options())
        self.assertFalse(self.closed(sock, .1))

    def test_changed_options_keep_the_servers_and_end_what_may_no_longer_go_past_them(self):
        self.health(a=1, b=5, rule='direct-apps')
        session = self.session()
        session.start([node('a'), node('b')], Options(direct_apps=('/one',)))
        self.wait(lambda: self.current(session) == 'a')
        sock, tested = self.hold(session.port), self.calls().count('PUT configs')
        session.change(direct_apps=('/one', '/two'))
        self.assertEqual((self.calls().count('PUT configs'), self.closed(sock, .3)), (tested + 1, False))
        session.change(direct_apps=('/two',))
        self.assertTrue(self.closed(sock))
        self.assertEqual((session.state()['state'], self.current(session)), ('on', 'a'))
        session.stop()
        self.fails('not_running', session.change, direct_apps=())

    def test_apps_only_changes_close_old_connections(self):
        self.health(a=1, b=5, rule='tunnel-apps')
        session = self.session()
        session.start([node('a'), node('b')], Options(mode='blocked', apps=('/one',)))
        self.wait(lambda: self.current(session) == 'a')
        sock = self.hold(session.port)
        # Removing a program closes its tunnel-apps connection.
        session.change(mode='blocked', apps=('/two',))
        self.assertTrue(self.closed(sock))
        # Adding a program calls close_past so direct connections stop immediately.
        with mock.patch.object(session._core.controller, 'close_past', wraps=session._core.controller.close_past) as past:
            session.change(mode='blocked', apps=('/two', '/three'))
            past.assert_called_once_with('Open')
        # Switching from mode='all' to apps-only closes unlisted connections in Open.
        session.change(mode='all', apps=())
        sock = self.hold(session.port)
        session.change(mode='blocked', apps=('/one',))
        self.assertTrue(self.closed(sock))
        session.stop()

    def test_ruled_strict_strips_apps_when_hiding_but_not_for_kill_switch_only(self):
        session = self.session()
        session.rule = SimpleNamespace(past=lambda: True, back=lambda: False)
        opts = Options(mode='blocked', apps=('/one',), direct_apps=('/two',))
        self.assertEqual(session.strict(opts), opts)
        session.rule = SimpleNamespace(past=lambda: False, back=lambda: False)
        strict = session.strict(opts)
        self.assertEqual((strict.mode, strict.apps, strict.direct_apps), ('all', (), ()))

    def test_open_connections_finish_on_a_server_that_still_works(self):
        """A download must not be cut because another server is better now."""
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, probe=60, finish=.6))
        a, b = node('a'), node('b')
        port = session.start([a, b], Options())['port']
        self.wait(lambda: self.current(session) == 'a')
        sock = self.hold(port)
        session.select('b')                             # The same list, another choice.
        self.assertEqual((self.current(session), request(port)), ('b', 'b'))
        self.assertFalse(self.closed(sock, .2))
        self.assertTrue(self.closed(sock), 'some seconds, and not for ever')
        session.select('auto')
        self.wait(lambda: self.current(session) == 'a')

        sock = self.hold(port)
        session.reload([b], Options(), finish=True)     # The search moves to servers of another list.
        self.assertEqual(self.current(session), 'b')
        self.assertFalse(self.closed(sock, .2))
        self.assertTrue(self.closed(sock))
        self.wait(lambda: not session._leaving)

    def test_a_server_that_is_no_longer_wanted_is_left_at_once(self):
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, probe=60, finish=30))
        port = session.start([node('a')], Options())['port']
        sock = self.hold(port)
        session.reload([node('b')], Options())          # Taken out of the list, or its consent taken back.
        self.assertTrue(self.closed(sock))

    def test_the_first_lost_answer_is_told_once(self):
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, failures=10 ** 6))
        session.start([node('a'), node('b')], Options())
        self.wait(lambda: self.current(session) == 'a')
        before = self.names(session).count('probe_failed')
        self.health(b=30)
        self.wait(lambda: session._failed >= 3)
        self.assertEqual(self.names(session).count('probe_failed'), before + 1)
        self.assertEqual(self.current(session), 'a')

    def test_select_by_id_and_back(self):
        self.health(a=1, b=30)
        session = self.session()
        nodes = [node('a'), node('b')]
        port = session.start(nodes, Options())['port']
        state = session.select(nodes[1].key[:16])
        self.assertEqual((state['selected'], request(port)), (nodes[1].key[:16], 'b'))
        self.fails('unknown_node', session.select, 'nobody')
        self.assertEqual(session.select('auto')['selected'], 'auto')
        self.wait(lambda: request(port) == 'a')

    def test_selection_never_opens_an_unproven_exit_even_before_the_next_tick(self):
        rule = SimpleNamespace(back=lambda: False, past=lambda: False,
                               server=lambda row, route=(), pairs=False: row.name == 'b')
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, probe=3600, spare=3600))
        session.rule = rule
        session.start([node('a'), node('b')], Options(strategy='fallback'))
        self.wait(lambda: self.current(session) == 'b' and session._core.controller.current('Auto') == 'a')
        with session._op:
            session.select('b')
            session.select('auto')
            self.assertEqual(request(session.port), 'b')
            self.fails('address_unknown', session.select, 'a')
            self.assertEqual(request(session.port), 'b')
            self.assertEqual(session.state()['selected'], 'auto')

    def test_late_return_cannot_override_a_new_pin_or_a_removed_favourite(self):
        session = self.begun(dict(a=1, b=30), 'a', 'b', options=Options(strategy='fallback'))
        with session._op:
            epoch = session._epoch
            session.select('b')
            session._return_home(epoch, node('a'))
            self.assertEqual(request(session.port), 'b')
            session.select('auto')
            session._route_to('b')
            session.prefers = lambda row: False
            session._return_home(epoch, node('a'))
            self.assertEqual(request(session.port), 'b')

    def test_adding_a_spare_does_not_move_traffic_to_another_stranger(self):
        session = self.begun(dict(b=30), 'b', options=Options(strategy='fallback'))
        session.prefers = lambda row: False
        self.health(a=1, b=30)
        session.reload([node('a'), node('b')])
        self.assertEqual(session._core.controller.current('Auto'), 'a')
        self.assertEqual(request(session.port), 'b')
        self.assertEqual(self.current(session), 'b')

    def test_pinned_node_fails_over_unless_the_choice_is_manual(self):
        for strategy, expected in (('auto', 'a'), ('manual', None)):
            with self.subTest(strategy):
                self.health(a=1, b=1)
                session = self.session()
                session.start([node('a'), node('b')], Options(strategy=strategy))
                session.select('b')
                self.wait(lambda: self.current(session) == 'b')
                self.health(a=1)
                self.wait(lambda: self.current(session) == expected)
                self.assertEqual(session.state()['state'], 'on' if expected else 'no_node')
                session.stop()

    def test_test_refreshes_only_the_named_nodes(self):
        self.health(a=1, b=1)
        session = self.session(timing=replace(FAST, probe=60))
        session.start([node('a'), node('b')], Options())
        self.wait(lambda: all(row['delay'] == 1 for row in session.state()['nodes']))
        self.health(a=9, b=9)
        self.assertEqual([(row.node.name, row.delay) for row in session.test(['b'])], [('b', 9)])
        self.assertEqual([row['delay'] for row in session.state()['nodes']], [1, 9])
        self.fails('unknown_node', session.test, ['nobody'])

    def test_new_network_closes_connections_and_tests_again(self):
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, probe=60))
        port = session.start([node('a'), node('b')], Options())['port']
        self.wait(lambda: self.current(session) == 'a')
        sock = self.hold(port)
        self.health(b=30)
        self.route = ()
        self.wait(lambda: session.state()['state'] == 'offline')
        self.assertTrue(session.serving())
        self.route = ('192.168.1.5',)
        self.assertTrue(self.closed(sock))
        self.wait(lambda: self.current(session) == 'b')
        self.assertIn('POST cache/dns/flush', self.calls())
        self.assertIn('network_changed', self.names(session))

    def test_rotated_ipv6_address_is_not_a_new_network(self):
        self.health(a=1)
        looks = []
        session = self.session(route=lambda: looks.append(1) or self.route)
        port = session.start([node('a')], Options())['port']
        sock = self.hold(port)
        for route in (('10.0.0.2', '2001:db8:1:2::5'), ('10.0.0.2', '2001:db8:1:2::9'), ('10.0.0.2',)):
            before = len(looks)
            self.wait(lambda: len(looks) >= before + 4)     # The supervisor has seen the last change twice.
            self.assertNotIn('network_changed', self.names(session))
            self.assertFalse(self.closed(sock, .01))
            self.route = route
        # The address of the last step is gone for good, so its connections are gone too.
        self.wait(lambda: 'network_changed' in self.names(session))
        self.assertTrue(self.closed(sock))

    def test_wake_starts_a_new_test(self):
        self.health(a=1, b=30)
        session = self.session(timing=replace(FAST, probe=60))
        session.start([node('a'), node('b')], Options())
        self.wait(lambda: self.current(session) == 'a')
        self.health(b=30)
        session.notify('wake')
        self.wait(lambda: self.current(session) == 'b')
        self.assertIn('woke', self.names(session))
        # The same without a native signal: the wall clock jumps between two steps.
        self.health(a=1)
        clock, jump = time.time, itertools.count(0, 3600)
        with mock.patch.object(runtime.time, 'time', lambda: clock() + next(jump)):
            self.wait(lambda: self.current(session) == 'a')
        self.fails('invalid_event', session.notify, 'sleep')

    def test_long_list_is_filtered_and_refilled(self):
        self.health(n3=1, n5=1)
        nodes = [node(f'n{index}') for index in range(8)]
        with mock.patch.object(runtime, 'LIVE_MAX', 4), mock.patch.object(runtime, 'WANT', 2):
            session = self.session()
            state = session.start(nodes, Options())
            self.assertEqual((sorted(row['name'] for row in state['nodes']), state['total']), (['n3', 'n5'], 8))
            self.health(n7=1)
            self.wait(lambda: self.current(session) == 'n7')
            self.assertEqual(request(state['port']), 'n7')
            session.stop()
            self.health()
            self.fails('no_working_node', session.start, nodes, Options())
            self.assertEqual(session.state()['state'], 'off')

    def test_stop_interrupts_a_long_start(self):
        self.health(**{f'n{index}': 'slow' for index in range(8)})
        with mock.patch.object(runtime, 'LIVE_MAX', 4):
            session = self.session(timing=replace(FAST, timeout=20))
            caught = []

            def start():
                try:
                    session.start([node(f'n{index}') for index in range(8)], Options())
                except UnblockError as exc:
                    caught.append(exc.code)

            worker = threading.Thread(target=start)
            worker.start()
            self.wait(self.asked)
            started = time.monotonic()
            session.stop()
            worker.join(5)
            self.assertLess(time.monotonic() - started, 5)
            self.assertEqual((caught, session.state()['state']), (['interrupted'], 'off'))

    def test_stop_interrupts_the_search_for_refused_keys(self):
        load, caught, seen = controller.Controller.load, [], []
        searching = threading.Event()

        def slow(found, payload, **options):
            seen.append(payload)
            if len(seen) == 4:
                searching.set()
                self.assertTrue(session._stop.wait(5))
            return load(found, payload, **options)

        session = self.session()

        def start():
            try:
                session.start([node(f'n{index}', cipher='poison') for index in range(100)], Options())
            except UnblockError as exc:
                caught.append(exc.code)

        with mock.patch.object(controller.Controller, 'load', slow):
            worker = threading.Thread(target=start)
            worker.start()
            self.assertTrue(searching.wait(5))
            started = time.monotonic()
            session.stop()
            worker.join(5)
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(len(seen), 4)
        self.assertEqual((caught, session.state()['state']), (['interrupted'], 'off'))

    def test_unsafe_options_are_refused_before_a_core_starts(self):
        session = self.session()
        self.fails('lan_needs_password', session.start, [node('a')], Options(lan=True))
        with mock.patch.object(runtime, '_privileged', return_value=False):
            self.fails('administrator_required', session.start, [node('a')], Options(tun=True))
        self.assertEqual(self.calls(), [])
        self.assertEqual(session.state()['state'], 'off')

    def test_country_database_reaches_every_core(self):
        self.health(a=1)
        session = self.session()
        session.data = self.folder
        self.fails('geoip_missing', session.start, [node('a')], Options(geoip=True))
        (self.folder / 'vpn-core').mkdir()
        (self.folder / 'vpn-core' / 'Country.mmdb').write_bytes(b'countries')
        session.start([node('a')], Options(geoip=True))
        self.assertEqual((session._core.directory / 'Country.mmdb').read_bytes(), b'countries')

    def test_a_tun_leaves_the_question_about_the_network_outside(self):
        # Inside the TUN the system would name the address of the TUN for ever, and a new Wi-Fi would go unnoticed.
        self.health(tun='up', a=1)
        seen, asked = [], []
        tun = {'enable': True, 'route-exclude-address': ['198.51.100.7/32']}
        profile = SimpleNamespace(Options=Options, build=lambda *args, **more: dict(_build(*args, **more), tun=tun),
                                  encode=lambda config: seen.append(config) or json.dumps(config).encode())
        with mock.patch.object(runtime, '_privileged', return_value=True):
            session = self.session(profile=profile)
            session.start([node('a')], Options(tun=True))
        session.stop()                      # Its control requests would be counted below.
        outside = [ipaddress.ip_network(item) for item in seen[0]['tun']['route-exclude-address']]
        self.assertIn(ipaddress.ip_network('198.51.100.7/32'), outside)
        self.assertEqual(tun['route-exclude-address'], ['198.51.100.7/32'])

        class Socket(socket.socket):
            def connect(self, target):
                asked.append(ipaddress.ip_address(target[0]))

        with mock.patch.object(local_network.socket, 'socket', Socket):
            local_network.route_addresses()
        self.assertEqual(sorted(item.version for item in asked), [4, 6])
        for address in asked:
            self.assertTrue(any(address in item for item in outside if item.version == address.version), address)

    def test_a_tun_knows_the_resolvers_of_the_network_it_is_in(self):
        self.health(tun='up', a=1)

        @dataclass(frozen=True)
        class Near(Options):
            near_dns: tuple = ()

        built = []
        profile = SimpleNamespace(Options=Near, encode=PROFILE.encode, build=lambda nodes, options, **more: (
            built.append(options.near_dns) or _build(nodes, options, **more)))
        from proxy_workbench.unblock.ways.dns_tunnel import Resolver
        # A resolver of this computer and that of the adapter would only lead back into the core.
        found = [Resolver('udp', item) for item in ('127.0.0.53', '192.168.1.1', '198.18.0.2', 'fdfe:dcba:9876::2',
                                                    '2001:db8::53', '::1')]
        with mock.patch.object(runtime, '_privileged', return_value=True), mock.patch(
                'proxy_workbench.unblock.ways.dns_tunnel.system_resolvers', lambda: tuple(found)):
            session = self.session(profile=profile)
            session.start([node('a')], Near(tun=True))
            self.assertEqual(set(built), {('192.168.1.1', '2001:db8::53')})
            found[:] = [Resolver('udp', '10.1.0.1')]
            self.route = ('10.1.0.7',)
            self.wait(lambda: 'network_changed' in self.names(session) and built[-1] == ('10.1.0.1',))
            self.wait(lambda: self.current(session) == 'a')
            before = len(built)
            session.notify('wake')                      # The same network needs no new configuration.
            self.wait(lambda: 'woke' in self.names(session))
            session.test()
            self.assertEqual(len(built), before)
            session.reload([node('a')], Near())
            self.assertEqual(built[-1], ())             # Without a TUN the system is asked as always.
            session.stop()

    def test_failed_tun_does_not_pass_as_a_working_session(self):
        self.health(a=1)
        session = self.session()
        with mock.patch.object(runtime, '_privileged', return_value=True):
            self.fails('tun_failed', session.start, [node('a')], Options(tun=True))
        self.assertEqual(session.state()['state'], 'off')


class SystemProxyTests(SessionCase):
    def setUp(self):
        super().setUp()                     # Nobody is asked where the name of the imitated server leads.
        self.enterContext(mock.patch.dict(pins._known, {node('a').server: (float('inf'), ('8.8.8.8',))}))

    def manager(self):
        settings = Settings()
        folder = self.folder / 'system'
        folder.mkdir(mode=0o700)
        return settings, runtime._Manager(None, folder, system_proxy.MacOS, settings)

    def start(self, **options):
        self.health(a=1)
        session = self.session(**options)
        port = session.start([node('a')], Options())['port']
        settings, manager = self.manager()
        return session, port, settings, session.system_proxy(manager)

    def test_enable_needs_consent_and_stop_restores_before_the_core_ends(self):
        session, port, settings, switch = self.start()
        self.fails('confirmation_required', switch.enable)
        self.assertEqual(settings.writes, [])
        self.assertEqual(switch.enable(confirmed=True)['state'], 'active')
        self.assertEqual(settings.fields, system_proxy.MacOS.target(port))
        self.assertEqual(session.state()['system_proxy']['state'], 'active')
        alive = []
        exchange = settings.compare_exchange
        settings.compare_exchange = lambda *args: alive.append(session._core.alive()) or exchange(*args)
        session.stop()
        self.assertEqual((settings.fields, alive), ({'HTTPEnable': 0, 'HTTPSEnable': 0}, [True]))

    def test_kill_switch_keeps_the_settings_while_nothing_works(self):
        session, port, settings, switch = self.start()
        switch.enable(confirmed=True)
        self.health()
        self.wait(lambda: session.state()['state'] == 'no_node')
        for _ in range(3):
            self.assertEqual(switch.probe(port).available, 1)
        self.assertEqual(switch.status()['state'], 'active')
        self.assertEqual(settings.fields, system_proxy.MacOS.target(port))
        self.assertEqual(request(port), '')

    def test_without_kill_switch_the_settings_return(self):
        session, _, settings, switch = self.start(kill_switch=False)
        switch.enable(confirmed=True)
        self.health()
        self.wait(lambda: settings.fields == {'HTTPEnable': 0, 'HTTPSEnable': 0})
        self.wait(lambda: switch.status()['state'] == 'error')
        self.assertEqual(switch.status()['code'], 'gateway_unavailable')

    def test_public_nodes_are_welcome_again_after_the_settings_returned(self):
        session, _, settings, switch = self.start(kill_switch=False)
        switch.enable(confirmed=True)
        self.assertTrue(switch.personal)
        self.health()
        self.wait(lambda: switch.status()['state'] == 'error')
        self.health(a=1)
        state = session.reload([Node('a', node('a').options, 'public')], Options())
        self.assertEqual([row['source'] for row in state['nodes']], ['public'])

    def test_second_enable_does_not_disturb_the_first(self):
        session, port, settings, switch = self.start()
        switch.enable(confirmed=True)
        observed = switch._manager._choice.probe
        before = observed(port)
        self.fails('unavailable', switch.enable, confirmed=True)
        self.assertEqual(observed(port), before)    # Any difference makes the switch return the settings.
        self.assertTrue(switch.personal)

    def test_local_programs_need_no_password_when_only_other_devices_do(self):
        self.health(a=1)
        session = self.session(password='twelve-signs')
        port = session.start([node('a')], Options(lan=True))['port']
        settings, manager = self.manager()
        self.assertEqual(session.system_proxy(manager).enable(confirmed=True)['state'], 'active')
        self.assertEqual(settings.fields, system_proxy.MacOS.target(port))

    def test_settings_left_by_a_crash_come_back_on_request(self):
        session, port, settings, switch = self.start()
        switch.enable(confirmed=True)
        journal = self.folder / 'system' / 'system-proxy-recovery.json'
        saved = journal.read_bytes()
        switch.disable()
        self.assertFalse(journal.exists())
        # What a killed application leaves: its journal and its settings.
        descriptor = os.open(journal, os.O_CREAT | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(saved)
        settings.fields = system_proxy.MacOS.target(port)
        self.assertEqual(switch.status()['state'], 'recovery')
        self.fails('recovery_pending', switch.enable, confirmed=True)
        self.fails('confirmation_required', switch.recover)
        self.assertEqual(switch.recover(confirmed=True)['state'], 'off')
        self.assertEqual((settings.fields, journal.exists()), ({'HTTPEnable': 0, 'HTTPSEnable': 0}, False))
        self.fails('stale_review', switch.recover, confirmed=True)

    def test_password_port_and_public_nodes(self):
        session, _, settings, switch = self.start(password='pass')
        self.assertEqual(session.credentials(), ('workbench', 'pass'))
        self.assertNotIn('"pass"', json.dumps(session.state()))
        self.fails('system_proxy_needs_open_port', switch.enable, confirmed=True)
        session.stop()

        self.health(a=1)
        public = Node(node('a').name, node('a').options, 'public')
        other = self.session()
        other.start([public], Options())
        shutil.rmtree(self.folder / 'system')
        settings, manager = self.manager()
        switch = other.system_proxy(manager)
        self.fails('public_nodes_need_consent', switch.enable, confirmed=True)
        self.assertEqual(settings.writes, [])
        self.assertEqual(switch.enable(confirmed=True, allow_public=True)['state'], 'active')

    def test_public_nodes_cannot_slip_under_a_personal_system_proxy(self):
        session, _, _, switch = self.start()
        switch.enable(confirmed=True)
        self.fails('public_nodes_need_consent', session.reload, [Node('a', node('a').options, 'public')], Options())
        self.assertEqual(switch.status()['state'], 'active')


class Web(ThreadingHTTPServer):
    daemon_threads = True


@unittest.skipUnless(LIVE, 'set PROXY_WORKBENCH_TEST_CORE_DATA to a data folder with the pinned core')
class LiveTests(unittest.TestCase):
    """The real core on both ends. The server side is Mihomo with local inbounds."""
    UUID = 'b831381d-6324-4d53-ad4f-8cda48b30811'

    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(204 if self.path == '/generate_204' else 200)
                self.send_header('Content-Length', '0')
                self.send_header('X-Node', 'web')
                self.end_headers()

            do_HEAD = do_GET

        cls.web = Web(('127.0.0.1', 0), Handler)
        cls.addClassCleanup(cls.web.server_close)
        cls.addClassCleanup(cls.web.shutdown)
        threading.Thread(target=cls.web.serve_forever, args=(.01,), daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.web.server_port}/generate_204'
        cls.cores = cls.enterClassContext(controller.Cores(LIVE))

    @classmethod
    def certificate(cls):
        """A throwaway certificate for the TLS inbounds, or None without openssl."""
        tool = shutil.which('openssl')
        if not tool:
            return None
        with tempfile.TemporaryDirectory() as name:
            pair = [Path(name) / 'key', Path(name) / 'cert']
            subprocess.run([tool, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', pair[0], '-out', pair[1],
                            '-days', '2', '-subj', '/CN=localhost'], check=True, capture_output=True, timeout=10)
            return {'private-key': pair[0].read_text(), 'certificate': pair[1].read_text()}

    @contextmanager
    def server(self, *inbounds):
        """One core that serves the inbounds and connects directly."""
        core = controller.Core(self.cores)
        try:
            ports = [controller._free_port() for _ in inbounds]
            config = dict(controller._idle(core.controller.port, core.secret), rules=['MATCH,DIRECT'],
                          hosts={'web.test': '127.0.0.1'}, listeners=[
                              dict(row, name=f'in{index}', port=port, listen='127.0.0.1')
                              for index, (row, port) in enumerate(zip(inbounds, ports))])
            core.controller.load(json.dumps(config).encode())
            yield core, ports
        finally:
            self.assertTrue(core.close())

    @staticmethod
    def ss(name, port, password='pw'):
        return Node.build(dict(type='ss', server='127.0.0.1', port=port, cipher='aes-128-gcm', password=password), name)

    def test_reasons_of_real_protocols(self):
        pair = self.certificate()
        if not pair:
            self.skipTest('openssl is not installed')
        with self.server(
                dict(type='shadowsocks', cipher='aes-128-gcm', password='pw'),
                dict(type='vless', users=[dict(username='u', uuid=self.UUID)], **pair),
                dict(type='trojan', users=[dict(username='u', password='pw')], **pair),
                dict(type='hysteria2', users={'u': 'pw'}, **pair),
                dict(type='http', users=[dict(username='u', password='pw')])) as (_, ports):
            def tls(name, kind, port, **options):
                return Node.build({'type': kind, 'server': '127.0.0.1', 'port': port, 'skip-cert-verify': True,
                                   **options}, name)

            other = self.UUID[:-1] + '2'
            with socket.socket() as hang:
                hang.bind(('127.0.0.1', 0))
                hang.listen()
                rows = controller.check(LIVE, [
                    self.ss('ss', ports[0]), self.ss('ss wrong', ports[0], 'no'),
                    Node.build(dict(type='ss', server='127.0.0.1', port=1, cipher='nonsense', password='x'), 'cipher'),
                    tls('vless', 'vless', ports[1], uuid=self.UUID, tls=True),
                    tls('vless wrong', 'vless', ports[1], uuid=other, tls=True),
                    tls('trojan wrong', 'trojan', ports[2], password='no'),
                    tls('trojan untrusted', 'trojan', ports[2], password='pw', **{'skip-cert-verify': False}),
                    tls('hysteria2', 'hysteria2', ports[3], password='pw'),
                    tls('hysteria2 wrong', 'hysteria2', ports[3], password='no'),
                    Node.build(dict(type='http', server='127.0.0.1', port=ports[4], username='u', password='no'),
                               'http wrong'),
                    tls('not tls', 'trojan', self.web.server_port, password='pw'),
                    self.ss('closed', 1), self.ss('silent', hang.getsockname()[1]),
                ], url=self.url, timeout=1, cores=self.cores)
        self.assertEqual({row.node.name: row.code for row in rows}, {
            'ss': None, 'ss wrong': 'auth', 'cipher': 'invalid', 'vless': None, 'vless wrong': 'auth',
            'trojan wrong': 'auth', 'trojan untrusted': 'tls', 'hysteria2': None, 'hysteria2 wrong': 'auth',
            'http wrong': 'auth', 'not tls': 'tls', 'closed': 'refused', 'silent': 'timeout'})

    def test_reason_of_a_slow_refusal_does_not_cost_the_whole_timeout(self):
        # The usual test address is https. The core tells the reason long before the TLS handshake gives up.
        with socket.socket() as server:
            server.bind(('127.0.0.1', 0))
            server.listen()

            def serve():
                while True:
                    try:
                        client, _ = server.accept()
                    except OSError:
                        return
                    threading.Timer(.15, client.close).start()

            threading.Thread(target=serve, daemon=True).start()
            nodes = [Node.build({'type': 'trojan', 'server': '127.0.0.1', 'port': server.getsockname()[1],
                                 'password': f'p{index}', 'skip-cert-verify': True}) for index in range(4)]
            times = []
            rows = controller.check(LIVE, nodes, url='https://127.0.0.1:9/generate_204', timeout=5, parallel=1,
                                    cores=self.cores, on_result=lambda row: times.append(time.monotonic()))
            with suppress(OSError):
                server.shutdown(socket.SHUT_RDWR)
        self.assertEqual([row.code for row in rows], ['tls'] * 4)
        self.assertLess(min(after - before for before, after in itertools.pairwise(times)), 2.5)

    def test_keys_the_core_does_not_take(self):
        from proxy_workbench.unblock.nodes import profile

        lost = [Node.build(dict(type='ss', server='127.0.0.1', port=1, cipher='nonsense', password='x'), 'cipher'),
                Node.build({'type': 'vless', 'server': '127.0.0.1', 'port': 1, 'uuid': self.UUID, 'tls': True,
                            'servername': 'a.example', 'reality-opts': {'public-key': 'short'}}, 'reality')]
        with self.server(dict(type='shadowsocks', cipher='aes-128-gcm', password='pw')) as (_, ports):
            good = self.ss('good', ports[0])
            rows = [node.outbound() for node in (lost[0], good, self.ss('other', 1), lost[1])]
            # What is only a missing link of a chain is not a fault of the node.
            rows[2]['dialer-proxy'] = 'nobody'
            self.assertEqual(controller.refused(self.cores, rows, profile.encode), [0, 3])
            session = runtime.Session(LIVE, cores=self.shared)
            self.addCleanup(session.stop)
            state = session.start([*lost, good], profile.Options(test_url=self.url))
            self.assertEqual((state['state'], state['current']['name']), ('on', 'good'))
            self.assertEqual([(row['name'], row['code']) for row in state['nodes']],
                             [('good', None), ('cipher', 'invalid'), ('reality', 'invalid')])

    def shared(self):
        """The verified copy is reused, so only this test's processes are measured."""
        return nullcontext(SimpleNamespace(version=self.cores.version, start=self.cores.start))

    def test_facts_the_runtime_relies_on(self):
        from proxy_workbench.unblock.nodes import profile

        core = controller.Core(self.cores)
        self.addCleanup(core.close)
        port, names = controller._free_port(), ['50%20off', '%D0%A0', '%2F', 'Speed 100%', 'a/b', '..', 'x?y#z', 'Ю 🇩🇪']

        def load(**changes):
            config = profile.build([self.ss(name, 1, name) for name in names], profile.Options(lan=True),
                                   mixed_port=port, control_port=core.controller.port, secret=core.secret,
                                   password='twelve-signs')
            config.update({'allow-lan': False, 'bind-address': '127.0.0.1', 'mixed-port': 0}, **changes)
            core.controller.load(profile.encode(config))

        load()
        for name in names:                  # Any label can be found and selected.
            core.controller.select('Open', name)
            self.assertEqual((core.controller.proxy(name)['name'], core.controller.current('Open')), (name, name))
        with socket.socket(type=socket.SOCK_DGRAM) as other:
            other.bind(('127.0.0.1', port))
            with self.assertRaises(UnblockError) as caught:
                core.listen(port)           # The core names the port, but it closed the listener.
        self.assertEqual((caught.exception.code, core.controller.settings()['mixed-port']), ('port_unavailable', port))
        core.controller.open_port(0)
        core.listen(port)

        def method():
            """What the port answers to a program that offers no password."""
            with socket.create_connection(('127.0.0.1', port), 5) as sock:
                sock.sendall(b'\x05\x01\x00')
                return sock.recv(2)

        self.assertEqual(method(), b'\x05\x00')     # With `lan` the password is for other devices.
        load(**{'mode': 'global', 'mixed-port': port, 'skip-auth-prefixes': []})
        self.assertEqual(method(), b'\x05\x02')     # Without `lan` it asks for one.
        self.assertEqual(core.controller.proxy('GLOBAL')['now'], 'DIRECT')

    @unittest.skipIf(os.name == 'nt', 'a job object does this on Windows')
    def test_core_without_its_guard_is_not_left_behind(self):
        core = controller.Core(self.cores)
        pid = core._child.pid
        self.addCleanup(lambda: gone(pid) or kill(pid))
        kill(core._child.guard.pid)
        self.wait(lambda: not core.alive())
        self.assertFalse(gone(pid))
        self.assertFalse(core.close())
        self.wait(lambda: gone(pid))

    def test_session_survives_a_dead_server_and_a_dead_core(self):
        from proxy_workbench.unblock.nodes import profile

        def get(port):
            with socket.create_connection(('127.0.0.1', port), 5) as sock:
                # Only the server side knows this name, so an answer proves the way through a node.
                site = f'web.test:{self.web.server_port}'
                sock.sendall(f'GET http://{site}/x HTTP/1.1\r\nHost: {site}\r\nConnection: close\r\n\r\n'.encode())
                return sock.recv(4096).split(b'\r\n')[0][9:12]

        inbound = dict(type='shadowsocks', cipher='aes-128-gcm', password='pw')
        timing = runtime.Timing(tick=.05, probe=.2, retry=.05, timeout=2, rescan=(.1,), restart=(.2,))
        with self.server(inbound) as (entry, first):
            second = self.server(inbound)
            core, ports = second.__enter__()
            session = runtime.Session(LIVE, cores=self.shared, timing=timing)
            try:
                nodes = [self.ss('one', first[0]), self.ss('two', ports[0])]
                state = session.start(nodes, profile.Options(test_url=self.url))
                self.assertEqual(state['state'], 'on')
                self.assertEqual(session.select('two')['current']['name'], 'two')
                self.assertEqual(get(state['port']), b'200')

                second.__exit__(None, None, None)       # The server of the current node disappears.
                second = None
                self.wait(lambda: (session.state()['current'] or {}).get('name') == 'one')

                old = session._core
                kill(old._child.pid)
                self.wait(lambda: session.state()['restarts'] == 1 and session.state()['state'] == 'on')
                self.assertEqual(session.state()['port'], state['port'])
                self.assertEqual(get(state['port']), b'200')
                child = session._core._child
                session.notify('network')
                self.wait(lambda: any(row['event'] == 'network_changed' for row in session.state()['events']))

                entry.controller.load(json.dumps(controller._idle(entry.controller.port, entry.secret)).encode())
                self.wait(lambda: session.state()['state'] == 'no_node')
                self.assertEqual(session._core.controller.current('Open'), 'REJECT')
                self.assertNotEqual(get(state['port']), b'200')
                self.assertTrue(session.serving())
                self.assertNotIn('supervisor_error', [row['event'] for row in session.state()['events']])
            finally:
                session.stop()
                if second is not None:
                    second.__exit__(None, None, None)
        if os.name != 'nt':                 # There `stop` has waited for the end and closed the handle of the process.
            self.assertIsNotNone(child.poll())
            self.assertTrue(gone(child.pid))

    @unittest.skipIf(os.name == 'nt', 'a job object does this on Windows')
    def test_core_ends_with_a_killed_application(self):
        script = ('import sys, time; from proxy_workbench.unblock.connection.controller import Core, Cores\n'
                  'with Cores(sys.argv[1]) as cores:\n'
                  '    core = Core(cores); print(core._child.pid, flush=True); time.sleep(30)')
        root = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as folder, subprocess.Popen(
                [sys.executable, '-c', script, LIVE], cwd=root, stdout=subprocess.PIPE,
                env=dict(os.environ, TMPDIR=folder)) as application:
            try:
                pid = int(application.stdout.readline())
                os.kill(pid, 0)
            finally:
                application.kill()

            self.wait(lambda: gone(pid))

    def wait(self, ready, seconds=8.0):
        end = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), end, 'the expected state never came')
            time.sleep(.02)


if __name__ == '__main__':
    unittest.main()
