"""Paired HTTPS measurements against one explicitly approved owner origin."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, contextmanager, suppress
import hashlib
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import select
import signal
import socket
import ssl
import sys
import threading
import time

from proxy_workbench.base import local_files as corporate_bundle
from . import distribution as vpn_distribution, leaks
from .policy import policy as vpn_policy


_PATH = '/.well-known/proxy-workbench/observation-v1'
_REVIEW = '/.well-known/proxy-workbench/review-v1'
_ORIGIN = re.compile(r'https://([a-z0-9.-]{3,208})(?::([1-9][0-9]{0,4}))?')
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_CHALLENGE = re.compile('[0-9a-f]{32}')
_FAMILIES = {'ipv4': socket.AF_INET, 'ipv6': socket.AF_INET6}
_LIMIT = 8192
_TIMEOUT = 8


class ObservationError(ValueError):
    """Public messages are fixed codes, never network or filesystem details."""


def _require(condition, code='invalid_observation'):
    if not condition:
        raise ObservationError(code)


def _origin(value):
    match = _ORIGIN.fullmatch(value) if type(value) is str else None
    _require(match, 'invalid_origin')
    host, port = match[1], int(match[2] or 443)
    labels = host.split('.')
    _require(1 <= port <= 65535 and all(_LABEL.fullmatch(label) for label in labels)
             and re.fullmatch('[a-z]{2,63}', labels[-1]) and vpn_policy._domain(host)
             and labels[-1] not in ('example', 'invalid', 'test'), 'invalid_origin')
    return host, port


def _json(doc):
    return (json.dumps(doc, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode('ascii')


def _public(value, channel):
    ip = leaks._address(value, channel)
    _require(not leaks._example(ip))
    return str(ip)


def _dns(value):
    if value is None:
        return []
    _require(type(value) is list and len(value) <= leaks.MAX_ADDRESSES)
    return sorted({_public(ip, 'dns') for ip in value})


def _name(host, challenge):
    return f'pwb-{challenge}.{host}.'


def _digest(salt, address):
    return hashlib.sha256(f'{salt}:{address}'.encode('ascii')).hexdigest()


def _sources(reader, host, challenge):
    if reader is not None:
        with suppress(Exception):
            return _dns(reader(_name(host, challenge))) or None
    return None


def observer_handler(origin, *, dns_sources=None, desktop_review=False):
    """Handler for an owner's direct TLS server. No listener is opened here.

    dns_sources(fqdn) may return a complete list of authoritative query
    sources for exactly this name, or None when complete evidence is absent.
    Never substitute the peer, an HTTP header or the A/AAAA answers for DNS.
    Explicitly enable desktop_review for the Check setup GET endpoints.
    """
    host, _ = _origin(origin)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, status, content=b'', *, browser=False):
            self.close_connection = True
            self.send_response_only(status)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Connection', 'close')
            if browser:
                # The isolated Workbench frame has an opaque origin. No credentials.
                self.send_header('Access-Control-Allow-Origin', 'null')
                self.send_header('Vary', 'Origin')
            self.end_headers()
            if content:
                self.wfile.write(content)

        def parse_request(self):
            if not super().parse_request():
                return False
            # The base parser normalizes leading slashes. Accept only the
            # literal request target and well-formed headers on this service.
            if self.requestline.split()[1] != self.path or self.headers.defects:
                self._reply(400)
                return False
            return True

        def send_error(self, code, message=None, explain=None):
            # Do not reflect malformed requests or expose server details.
            self._reply(code)

        def do_POST(self):
            try:
                _require(isinstance(self.connection, ssl.SSLSocket) and self.path == _PATH
                         and self.headers.get_all('Host') == [origin[8:]]
                         and self.headers.get_all('Content-Type') == ['application/json']
                         and not any(h in self.headers for h in ('Authorization', 'Cookie', 'Proxy-Authorization',
                                                               'Transfer-Encoding', 'Origin', 'Expect'))
                         and len(self.headers.get_all('Content-Length', [])) == 1
                         and re.fullmatch('[1-9][0-9]{0,2}', self.headers['Content-Length']))
                self.connection.settimeout(_TIMEOUT)
                raw = self.rfile.read(int(self.headers['Content-Length']))
                _require(len(raw) == int(self.headers['Content-Length']))
                doc = leaks._decode(raw)
                _require(type(doc) is dict and doc.keys() == {'challenge', 'family'}
                         and doc['family'] in _FAMILIES and _CHALLENGE.fullmatch(doc['challenge']))
                address = _public(self.client_address[0], doc['family'])
                dns = _sources(dns_sources, host, doc['challenge'])
                content = _json(dict(doc, address=address, dns=dns))
            except Exception:
                return self._reply(400)
            self._reply(200, content)

        def do_GET(self):
            """Dedicated desktop echo and optional isolated tab measurements."""
            if desktop_review is not True:
                return self._reply(404)
            try:
                _require(isinstance(self.connection, ssl.SSLSocket)
                         and not any(h in self.headers for h in ('Authorization', 'Cookie', 'Proxy-Authorization',
                                                               'Transfer-Encoding', 'Content-Length', 'Expect')))
                authority = origin[8:]
                hosts = self.headers.get_all('Host')
                origins = self.headers.get_all('Origin')
                peer = _public(self.client_address[0], 'peer')
                if self.path == '/':
                    _require(hosts == [authority] and origins is None)
                    return self._reply(200, _json(dict(ip=peer)))
                direct = re.fullmatch(re.escape(_REVIEW) + r'/ipv6/([0-9a-f]{32})', self.path)
                if direct:
                    _require(hosts == [authority] and origins is None and ipaddress.ip_address(peer).version == 6)
                    return self._reply(200, _json(dict(ip=peer, challenge=direct[1])))
                match = re.fullmatch(re.escape(_REVIEW) + r'/([0-9a-f]{32})/([0-9a-f]{32})', self.path)
                _require(match and origins in (None, ['null']))
                salt, challenge = match.groups()
                browser = origins is not None
                family = ipaddress.ip_address(peer).version
                if hosts == [f'pwb-{challenge}.{authority}']:
                    sources = _sources(dns_sources, host, challenge)
                else:
                    _require(browser and hosts == [f'v6.{authority}'] and family == 6)
                    sources = None
                # No raw peer or resolver literals in the cross-origin response.
                doc = dict(challenge=challenge, family=family,
                           dns=[_digest(salt, ip) for ip in sources] if sources else None)
                if browser:
                    doc['digest'] = _digest(salt, peer)
                else:
                    doc['ip'] = peer
                content = _json(doc)
            except Exception:
                return self._reply(400)
            self._reply(200, content, browser=browser)

    return Handler


def _resolve(host, port):
    """Reject mixed private/public answers and pin at most one socket per family."""
    peers = {}
    for family, _, _, _, address in socket.getaddrinfo(host + '.', port, socket.AF_UNSPEC,
                                                       socket.SOCK_STREAM, socket.IPPROTO_TCP):
        _require(family in _FAMILIES.values(), 'unsafe_destination')
        ip = ipaddress.ip_address(address[0])
        _require(vpn_policy._public(ip) and (family == socket.AF_INET) == (ip.version == 4)
                 and not (ip.version == 6 and (ip.ipv4_mapped or address[3])), 'unsafe_destination')
        peers.setdefault('ipv4' if ip.version == 4 else 'ipv6', str(ip))
    _require(peers, 'origin_unavailable')
    return peers


class _Direct(HTTPSConnection):
    """Use one validated literal while preserving the original TLS name."""
    def __init__(self, host, port, family, peer):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_default_certs()
        super().__init__(host, port, timeout=_TIMEOUT, context=context)
        self.family, self.peer = family, peer

    def connect(self):
        with socket.socket(_FAMILIES[self.family], socket.SOCK_STREAM) as raw:
            raw.settimeout(_TIMEOUT)
            raw.connect((self.peer, self.port))
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


@contextmanager
def _deadline(sock, seconds):
    # A socket timeout alone can be reset by a trickle of bytes.
    def expire():
        with suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)

    timer = threading.Timer(seconds, expire)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()


def _request(origin, host, port, family, peer, challenge):
    with closing(_Direct(host, port, family, peer)) as connection:
        connection.connect()
        with _deadline(connection.sock, _TIMEOUT):
            headers = {'Host': origin[8:], 'Cache-Control': 'no-store',
                       'Accept-Encoding': 'identity', 'Connection': 'close'}
            if challenge is None:
                # Direct IPv6 echo only. No DNS challenge or authority log access.
                nonce = secrets.token_hex(16)
                connection.request('GET', f'{_REVIEW}/ipv6/{nonce}', headers=headers)
            else:
                body = _json(dict(family=family, challenge=challenge))
                connection.request('POST', _PATH, body=body, headers={**headers, 'Content-Type': 'application/json'})
            with connection.getresponse() as response:
                _require(response.status == 200 and response.getheader('Content-Type', '').split(';')[0] == 'application/json'
                         and response.getheader('Content-Encoding', 'identity') == 'identity')
                raw = response.read(_LIMIT + 1)
                _require(len(raw) <= _LIMIT)
    reply = leaks._decode(raw)
    if challenge is None:
        _require(type(reply) is dict and reply.keys() == {'ip', 'challenge'} and reply['challenge'] == nonce)
        return _public(reply['ip'], family), []
    _require(type(reply) is dict and reply.keys() == {'challenge', 'family', 'address', 'dns'}
             and reply['challenge'] == challenge and reply['family'] == family)
    # Bad or incomplete resolver evidence must not hide a valid peer outside
    # the policy. Never guess DNS addresses from the HTTPS observation.
    address = _public(reply['address'], family)
    try:
        dns = _dns(reply['dns'])
    except ValueError:
        dns = []
    return address, dns


def direct_ipv6(origin, verify):
    """Exactly one public AAAA target, no fallback to IPv4 or another peer."""
    host, port = _origin(origin)
    verify()
    try:
        peer = _resolve(host, port).get('ipv6')
        if peer:
            verify()
            return _request(origin, host, port, 'ipv6', peer, None)[0]
    except (OSError, HTTPException, ValueError, RecursionError):
        pass
    return None


def _measure(origin, policy, phase, *, active=None):
    host, port = _origin(origin)
    started = time.time()
    def continuing():
        _require(started <= time.time() < policy['valid_until'], 'outside_policy_window')
        _require(active is None or active(), 'run_expired')

    _require(policy['valid_from'] <= started < policy['valid_until'], 'outside_policy_window')
    continuing()
    try:
        peers = _resolve(host, port)
    except OSError:
        raise ObservationError('origin_unavailable') from None
    continuing()
    challenge = secrets.token_hex(16)
    # One fresh, absolute name in the approved origin's zone. We never
    # connect to the answers. Negative answers can also reach the authority.
    with suppress(socket.gaierror):
        socket.getaddrinfo(_name(host, challenge), None, socket.AF_INET, socket.SOCK_STREAM)
    channels = dict.fromkeys(leaks.CHANNELS, 'unknown')
    resolvers = set()
    for family, peer in peers.items():
        continuing()
        try:
            address, dns = _request(origin, host, port, family, peer, challenge)
        except (OSError, HTTPException, ValueError):
            continue
        channels[family] = [address]
        resolvers.update(dns)
    if resolvers and len(resolvers) <= leaks.MAX_ADDRESSES:
        channels['dns'] = sorted(resolvers)
    continuing()
    finished = time.time()
    _require(started <= finished < policy['valid_until'], 'outside_policy_window')
    _require(any(type(channels[name]) is list for name in _FAMILIES), 'no_verified_response')
    return dict({key: policy[key] for key in leaks._COMMON}, phase=phase,
                captured_at=int(finished), channels=channels)


def _read(path):
    with vpn_distribution._read(corporate_bundle.local_path(path)) as (stream, info):
        _require(0 < info.st_size <= leaks.MAX_BYTES, 'invalid_size')
        return stream.read(leaks.MAX_BYTES + 1)


def _dns_reader(directory, host):
    """Only trust completed, recent reports from the owner's local DNS exporter."""
    directory = corporate_bundle.local_path(directory)
    original = directory.lstat()
    vpn_distribution._safe(original, directory=True)
    started = int(time.time())

    def lookup(name):
        challenge = name.removeprefix('pwb-').partition('.')[0]
        _require(_CHALLENGE.fullmatch(challenge) and name == _name(host, challenge))
        current = directory.lstat()
        vpn_distribution._safe(current, directory=True)
        _require(os.path.samestat(original, current))
        doc = leaks._decode(_read(directory / (challenge + '.json')))
        now = int(time.time())
        _require(type(doc) is dict and doc.keys() == {'name', 'observed_at', 'complete', 'sources'}
                 and doc['name'] == name and doc['complete'] is True
                 and type(doc['observed_at']) is int and max(started, now - 60) <= doc['observed_at'] <= now)
        # _sources validates the entire list, including every public literal.
        return doc['sources']

    return lookup


def _server_context(cert, key):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    cert, key = map(corporate_bundle.local_path, (cert, key))
    with vpn_distribution._read(cert, private=False) as (_, chain), vpn_distribution._read(key) as (_, secret):
        _require(0 < chain.st_size <= leaks.MAX_BYTES and 0 < secret.st_size <= leaks.MAX_BYTES,
                 'invalid_size')
        # Never prompt for a passphrase in an unattended process.
        context.load_cert_chain(cert, key, password=b'')
    return context


def _handle_client(context, handler, raw, peer, seconds):
    with context.wrap_socket(raw, server_side=True, do_handshake_on_connect=False) as client:
        client.settimeout(seconds)
        with _deadline(client, seconds):
            client.do_handshake()
            handler(client, peer, None)


def _serve(*, origin, confirm_owned, bind, cert, key, dns_directory, seconds):
    _require(confirm_owned is True, 'consent_required')
    host, port = _origin(origin)
    _require(1 <= seconds <= 900 and 1 <= len(bind) <= 2, 'invalid_arguments')
    addresses = {}
    for value in bind:
        _require('%' not in value, 'invalid_bind')
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            raise ObservationError('invalid_bind') from None
        _require(not (ip.is_unspecified or ip.is_multicast or ip.version in addresses
                      or (ip.version == 6 and ip.ipv4_mapped is not None)), 'invalid_bind')
        addresses[ip.version] = str(ip)
    context = _server_context(cert, key)
    reader = _dns_reader(dns_directory, host) if dns_directory is not None else None
    handler = observer_handler(origin, dns_sources=reader)
    with ExitStack() as stack:
        listeners = []
        for version, address in addresses.items():
            family = socket.AF_INET if version == 4 else socket.AF_INET6
            listener = socket.create_server((address, port), family=family, backlog=4)
            listeners.append(stack.enter_context(listener))
            listener.setblocking(False)
        # One connection at a time for a single approved test. No worker queue.
        deadline = time.monotonic() + seconds
        print(json.dumps(dict(version=1, status='listening'), sort_keys=True), flush=True)
        for _ in range(64):
            ready, _, _ = select.select(listeners, [], [], max(0, deadline - time.monotonic()))
            if not ready:
                break
            with suppress(OSError):
                raw, peer = ready[0].accept()
                with raw:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    _handle_client(context, handler, raw, peer, min(_TIMEOUT, remaining))


def _receipt(origin, policy, before):
    def digest(raw):
        return hashlib.sha256(raw).hexdigest()
    return dict(version=1, origin=digest(origin.encode('ascii')), policy=digest(policy), before=digest(before))


def capture(phase, directory, *, origin, confirm_owned=False, policy=None):
    """Acquire one phase only. Consent and the exact origin are required afresh."""
    _require(confirm_owned is True, 'consent_required')
    _require(phase in ('before', 'after') and (policy is not None) == (phase == 'before'), 'invalid_arguments')
    _origin(origin)
    folder = corporate_bundle.local_path(directory)
    if phase == 'before':
        _require(not os.path.lexists(folder), 'output_exists')
        if os.name == 'nt' and sys.version_info < (3, 13):
            raise ObservationError('private_storage_unavailable')
        policy_raw = _read(policy)
        model = leaks.observation_policy(policy_raw)
        parent = folder.parent.lstat()
        _require(os.name != 'posix' or parent.st_uid == os.geteuid() and not parent.st_mode & 0o022,
                 'unsafe_storage')
        snapshot = _measure(origin, model, phase)
        before = _json(snapshot)
        _require(os.path.samestat(parent, corporate_bundle.local_path(folder).parent.lstat()), 'unsafe_storage')
        folder.mkdir(mode=0o700)
        info = folder.lstat()
        vpn_distribution._safe(info, directory=True)
        for name, raw in (('policy.json', policy_raw), ('before.json', before),
                          ('observer.json', _json(_receipt(origin, policy_raw, before)))):
            corporate_bundle.publish_private_file(folder / name, raw, expected_parent=info)
        return dict(version=1, status='recorded', phase='before',
                    measured=[key for key, value in snapshot['channels'].items() if type(value) is list])

    info = folder.lstat()
    vpn_distribution._safe(info, directory=True)
    _require(not os.path.lexists(folder / 'after.json'), 'output_exists')
    policy_raw, before = _read(folder / 'policy.json'), _read(folder / 'before.json')
    model = leaks.observation_policy(policy_raw)
    receipt = _json(_receipt(origin, policy_raw, before))
    _require(_read(folder / 'observer.json') == receipt, 'observation_mismatch')
    first = leaks._decode(before)
    _require(leaks._pair_shape(first, leaks._SNAPSHOT) and first['phase'] == 'before'
             and all(first[k] == model[k] for k in leaks._COMMON)
             and type(first['captured_at']) is int
             and model['valid_from'] <= first['captured_at'] < int(time.time()) < model['valid_until'],
             'invalid_pair_time')
    after = _json(_measure(origin, model, phase))
    report = leaks.evaluate_pair(before, after, policy_raw)
    _require(report['verdict'] != 'invalid_input', 'invalid_pair')
    _require(_read(folder / 'observer.json') == receipt and _read(folder / 'before.json') == before
             and _read(folder / 'policy.json') == policy_raw, 'observation_mismatch')
    corporate_bundle.publish_private_file(folder / 'after.json', after, expected_parent=info)
    return report


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(3, '{"verdict":"invalid_input","reason":"invalid_arguments"}\n')


def _parser():
    parser = _Parser(prog='proxy-workbench vpn-observe', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='phase', required=True)
    for phase in ('before', 'after', 'serve'):
        sub = commands.add_parser(phase, allow_abbrev=False)
        sub.add_argument('--confirm-owned', action='store_true', required=True,
                         help='I control this HTTPS origin and the DNS zone beneath its host')
        sub.add_argument('--origin', required=True, help='Your HTTPS observer origin only')
        if phase == 'serve':
            sub.add_argument('--bind', required=True, nargs='+', metavar='IP',
                             help='Local listener address, at most one literal per family')
            sub.add_argument('--cert', required=True, help='Server PEM certificate chain')
            sub.add_argument('--key', required=True, help='Private unencrypted PEM key file')
            sub.add_argument('--dns-directory', help='Private authoritative DNS reports, one JSON per challenge')
            sub.add_argument('--seconds', default=900, type=int, help='Run for 1 to 900 seconds (default 900)')
            continue
        sub.add_argument('--directory', type=Path, required=True, help='Private run directory')
        if phase == 'before':
            sub.add_argument('--policy', type=Path, required=True, help='Independent v1 policy JSON')
    return parser


def main(argv=None):
    parser = _parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    options = [arg.partition('=')[0] for arg in argv if arg.startswith('--')]
    if len(options) != len(set(options)):
        parser.error('invalid_arguments')
    args = parser.parse_args(argv)
    try:
        if args.phase == 'serve':
            options = vars(args).copy()
            del options['phase']
            with ExitStack() as stack:
                if threading.current_thread() is threading.main_thread():
                    previous = signal.signal(signal.SIGTERM, signal.default_int_handler)
                    stack.callback(signal.signal, signal.SIGTERM, previous)
                try:
                    _serve(**options)
                except KeyboardInterrupt:
                    pass
            result = dict(version=1, status='stopped')
        else:
            result = capture(**vars(args))
    except ObservationError as exc:
        if str(exc) in ('no_verified_response', 'origin_unavailable'):
            result = dict(version=1, verdict='incomplete', status='not_recorded', reason=str(exc))
        else:
            result = leaks._invalid(str(exc))
    except (OSError, ValueError, TypeError, RuntimeError, OverflowError):
        result = leaks._invalid('observer_unavailable' if args.phase == 'serve' else 'invalid_policy_or_storage')
    print(json.dumps(result, sort_keys=True))
    return leaks.EXIT_CODES[result['verdict']] if 'verdict' in result else 0


if __name__ == '__main__':
    raise SystemExit(main())
