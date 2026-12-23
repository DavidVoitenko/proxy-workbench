"""Single-ticket HTTPS checks, independent of subscription grants.

One check can use several listeners of the same server. The phone may open the
page on any of them, and the report may return through any of them. `Reach` keeps
the exchange, `CheckRoutes` is the HTTP side of every listener.
"""
from __future__ import annotations

from contextlib import nullcontext, suppress
import hashlib
import hmac
import ipaddress
import json
import math
import re
import secrets
import threading
import time

from proxy_workbench.base import route_policy
from . import reach_page as vpn_reach_page
from ..exits import VpnError


_LIFETIME = 300
_REPLY_WINDOW = 20
_PHONE_WINDOW = 12
_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')
_ID = re.compile(r'[a-f0-9]{32}')
_MAX_NETWORKS = 8
_ROUTED = tuple(ipaddress.IPv4Network(cidr) for cidr in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10'))
_PAGES = {
    '/check': ('text/html; charset=utf-8', None),
    '/check.js': ('text/javascript; charset=utf-8', vpn_reach_page.script),
    '/check.css': ('text/css; charset=utf-8', vpn_reach_page.stylesheet),
}
_RECEIVED = '/check/received'
# A page opened on one port may finish on another one of the same check. Only
# reload recovery stays with the port that served the page.
_CROSS = frozenset({'/check/begin', '/check/proof', '/check/finish', _RECEIVED})
_POSTS = _CROSS - {_RECEIVED} | {'/check/resume'}
CHECK_PATHS = frozenset(_PAGES) | _CROSS | _POSTS
_CREDENTIALS = ('Cookie', 'Authorization', 'Proxy-Authorization')


def _digest(role, token):
    if type(token) is not str or not _TOKEN.fullmatch(token):
        raise VpnError('denied')
    return hashlib.sha256(b'pwb-reach-v1\0' + role + b'\0' + token.encode('ascii')).digest()


def client_networks(value):
    """Parse the owner's explicit list, such as '10.20.0.0/16,100.64.0.0/10'.

    These ranges are for a phone outside the subscription network. Parsing
    admits nobody: a link needs its own consent, see approved_networks().
    """
    if not value:
        return ()
    try:
        items = value.split(',')
        networks = tuple(ipaddress.IPv4Network(item) for item in items)
        if (len(networks) > _MAX_NETWORKS or [str(item) for item in networks] != items
                or any(a.overlaps(b) for i, a in enumerate(networks) for b in networks[:i])):
            raise ValueError
        for item in networks:
            # A campus or company can route public client addresses to a private
            # server. Keep such ranges to a single organization's size.
            if not any(item.subnet_of(known) for known in _ROUTED) and (
                    item.prefixlen < 16 or not item.is_global or item.is_multicast):
                raise ValueError
        return networks
    except (AttributeError, TypeError, ValueError):
        raise VpnError('invalid_share_settings') from None


def approved_networks(configured, confirmed):
    """Consent names exactly the ranges shown to the owner and covers one link."""
    if not configured or type(confirmed) is not list or confirmed != [str(item) for item in configured]:
        raise VpnError('confirmation_required')
    return configured


def links(host, ports, ticket):
    """One link per listener in the order to try them. Each carries that order."""
    order = '.'.join(map(str, ports))
    return [dict(port=port, url=f'https://{host}:{port}/check#{ticket}.{order}') for port in ports]


class Reach:
    """Keep the latest public status and short-lived exchange material in memory.

    Call clear() when the listener closes or its network authorization changes.
    rtt_ms measures server time from begin to finish, including client handling.
    """

    def __init__(self, clock=time.time, monotonic=time.monotonic):
        self._clock = clock
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self.clear()

    def __repr__(self):
        return 'Reach(<private>)'

    def __reduce__(self):
        raise TypeError('Reach cannot be serialized')

    def _end(self, state, rtt=None, receipt=None):
        self._peer = self._proof_id = None
        self._proofs = {}
        if state not in ('confirmed', 'partial'):
            self._failed = set()
            self._requests_seen = set()
            self._previous = ()
        self._state = state
        self._rtt = rtt
        self._verifier = self._began = None
        self._receipt = receipt
        if receipt is None:
            self._networks = ()
            self._guest = None
            self._reload = self._reload_until = None
            self._deadline = self._wall_until = self._wall = self._mono = None

    def _expire(self):
        if self._receipt is not None:
            # Losing the recovery window must never erase a committed result.
            self._end(self._state, self._rtt)
        else:
            self._end('expired' if self._id else 'idle')

    def _time(self):
        try:
            wall, mono = self._clock(), self._monotonic()
            if not all(type(v) in (int, float) and math.isfinite(v) for v in (wall, mono)):
                raise ValueError
            if self._mono is not None and mono < self._mono:
                raise ValueError
            if any(t + _REPLY_WINDOW <= t for t in (wall, mono)):
                raise ValueError
            return wall, mono
        except Exception:
            self._expire()
            raise VpnError('denied') from None

    def _advance(self):
        if self._state == 'pending' or self._receipt is not None:
            wall, self._mono = self._time()
            # Anchor expiry in monotonic time. A forward jump can shorten the
            # window but clock correction and polling cannot extend it.
            self._deadline = min(self._deadline, self._mono + (self._wall_until - wall))
            if self._mono >= self._deadline:
                self._expire()
            else:
                self._wall = wall
                if self._reload is not None and self._mono >= self._reload_until:
                    self._reload = self._reload_until = None

    def _entries(self, *, desktop=False):
        state = 'confirmed' if self._state == 'partial' else self._state
        rows = []
        for port in self._ports:
            row = dict(port=port, state='failed' if port in self._failed else state)
            if desktop and port in self._failed:
                row['request_received'] = port in self._requests_seen
            rows.append(row)
        return rows

    def _session(self):
        # A started exchange without an accepted report has no per-port
        # verdict. In particular, an issued proof is not a round trip.
        attempts = [dict(rtt_ms=ms, results=list(results)) for ms, results in self._reports]
        if self._outstanding:
            attempts.append(dict(rtt_ms=None, results=None))
        return dict(family=self._family, attempts=attempts)

    def _status(self, *, desktop=False, history=False):
        seconds = 0
        if self._state == 'pending':
            limit = _REPLY_WINDOW if self._began is not None else _LIFETIME
            seconds = min(limit, math.ceil(self._deadline - self._mono))
        status = dict(id=self._id, state=self._state, seconds=seconds, rtt_ms=self._rtt)
        if self._ports:
            status['entries'] = self._entries(desktop=desktop)
            if desktop and history and (self._reports or self._outstanding or self._state in ('expired', 'revoked')):
                status['session'] = self._session()
            if desktop and self._previous and self._state in ('confirmed', 'partial'):
                status['previous_entries'] = [row.copy() for row in self._previous]
        return status

    def issue(self, *, ports=(), networks=()):
        """Start one link. Networks come from approved_networks() and end with it."""
        with self._lock:
            # Rotate once per new link, never on polls, retries or receipt expiry.
            # Only adjacent accepted reports in the same ordered scope can compare.
            ports = tuple(ports)
            previous = ()
            if ports and ports == self._ports and self._state in ('confirmed', 'partial'):
                previous = self._entries(desktop=True)
            self._end('revoked' if self._id else 'idle')
            wall, mono = self._time()
            ticket = secrets.token_urlsafe(32)
            self._verifier = _digest(b'ticket', ticket)
            identifier = secrets.token_hex(16)
            if identifier != self._id:
                self._previous = previous
            self._id = identifier
            self._ports = ports
            self._networks = tuple(networks)
            self._entry = self._via = self._answered = ports[0] if ports else None
            self._reset_session()
            self._state = 'pending'
            self._wall, self._mono = wall, mono
            self._deadline = mono + _LIFETIME
            self._wall_until = wall + _LIFETIME
            return dict(self._status(), ticket=ticket)

    def _others(self):
        # The port that returned the current challenge is confirmed by it.
        # Every other port needs its own proof, including the main one.
        return tuple(port for port in self._ports if port != self._entry)

    def _arrival(self, port):
        port = self._entry if port is None else port
        if self._ports and port not in self._ports:
            raise VpnError('denied')
        return port

    def admits(self, peer):
        """Whether an approved network lets this peer reach the check right now."""
        with self._lock:
            if not self._networks:
                return False
            try:
                self._advance()
                address = ipaddress.IPv4Address(peer)
            except ValueError:
                return False
            # The first exchange binds the link to one phone, also while a
            # finished report waits for its receipt without a clear address.
            return ((self._guest is None or hmac.compare_digest(self._guest, hashlib.sha256(peer.encode()).digest()))
                    and any(address in network for network in self._networks))

    def fallback_in_use(self):
        """A receipt is pending on a port that would otherwise close by now."""
        with self._lock:
            self._advance()
            return self._receipt is not None and {self._via, self._entry, self._answered} != {self._ports[0]}

    def status(self, *, desktop=False, history=False):
        with self._lock:
            self._advance()
            status = self._status(desktop=desktop, history=history)
            if desktop and self._began is not None:
                # The ticket is already spent, but no proof is final yet.
                status['checking'] = True
            return status

    def begin(self, ticket, *, peer=None, variants=False, port=None):
        """Spend the ticket. `port` is the listener that received the request."""
        digest = _digest(b'ticket', ticket)
        with self._lock:
            self._advance()
            port = self._arrival(port)
            if (self._state != 'pending' or self._began is not None
                    or not hmac.compare_digest(self._verifier, digest)):
                raise VpnError('denied')
            if variants is not bool(self._ports) or (variants and (type(peer) is not str or not peer)):
                raise VpnError('denied')
            if variants:
                self._proof_id = self._id
                self._outstanding = True
                try:
                    self._family = ipaddress.ip_address(peer).version
                except ValueError:
                    self._family = None
            self._peer = peer
            self._guest = hashlib.sha256(peer.encode()).digest() if type(peer) is str else None
            self._entry = self._via = self._answered = port
            challenge = secrets.token_urlsafe(32)
            self._verifier = _digest(b'challenge', challenge)
            if variants:
                # Keep the two domain-separated derivatives only as long as
                # the report or its receipt is pending. No clear peer after finish.
                self._reload_until = self._mono + _PHONE_WINDOW
                self._reload = (self._guest,
                                _digest(b'reload-auth', challenge), _digest(b'reload-aes', challenge))
            self._began = self._mono
            self._deadline = min(self._deadline, self._mono + _REPLY_WINDOW)
            self._wall_until = min(self._wall_until, self._wall + _REPLY_WINDOW)
            return challenge

    def resume(self, digest, tag, *, peer):
        """Authenticate a sealed browser report without receiving the report itself."""
        with self._lock:
            self._advance()
            if (self._reload is None or type(peer) is not str or not peer
                    or any(type(v) is not str or not re.fullmatch('[a-f0-9]{64}', v) for v in (digest, tag))):
                raise VpnError('denied')
            address, auth, key = self._reload
            # Neither the public ID nor a new check with the same ports
            # authorizes recovery. Include the original order after bind teardown,
            # led by the port that returned the challenge.
            scope = self._id + ':' + ','.join(map(str, (self._entry, *self._others()))) + ':' + digest
            if (not hmac.compare_digest(address, hashlib.sha256(peer.encode()).digest())
                    or not hmac.compare_digest(hmac.digest(auth, scope.encode('ascii'), 'sha256'), bytes.fromhex(tag))):
                raise VpnError('denied')
            remaining = math.floor((min(self._deadline, self._reload_until) - self._mono) * 1000)
            if remaining <= 0:
                raise VpnError('denied')
            return dict(key=key.hex(), remaining_ms=remaining, committed=self._receipt is not None)

    def proof(self, identifier, port, peer):
        """One opaque reply per other listener and round, returned with the report."""
        with self._lock:
            self._advance()
            if (self._began is None or self._peer != peer or self._proof_id != identifier
                    or port not in self._others() or port in self._proofs):
                raise VpnError('denied')
            proof = secrets.token_urlsafe(32)
            self._proofs[port] = _digest(b'proof', proof)
            return proof

    def awaiting_receipt(self):
        with self._lock:
            self._advance()
            return self._receipt is not None

    def _fingerprint(self, challenge, peer, proofs):
        # Include the exact ordered list, even the missing replies. Keep neither
        # the peer address nor individual proof verifiers after committing the report.
        if (type(challenge) is not str or not _TOKEN.fullmatch(challenge)
                or not self._ports or type(peer) is not str or not peer
                or type(proofs) is not list or len(proofs) != len(self._ports) - 1
                or any(p is not None and (type(p) is not str or not _TOKEN.fullmatch(p)) for p in proofs)):
            raise VpnError('denied')
        fields = [self._id, self._ports, peer, challenge, proofs]
        return hashlib.sha256(b'pwb-reach-report-v1\0' + json.dumps(fields).encode('ascii')).digest()

    def received(self, challenge, *, peer, proofs):
        """The original phone received the reply. Forget its recovery capability."""
        with self._lock:
            self._advance()
            if self._receipt is None or not hmac.compare_digest(
                    self._receipt, self._fingerprint(challenge, peer, proofs)):
                raise VpnError('denied')
            self._end(self._state, self._rtt)

    def finish(self, challenge, *, peer=None, proofs=None, recover=False, next_round=False, port=None):
        """Commit a report from any port. A new round makes that port its entry."""
        digest = _digest(b'challenge', challenge)
        with self._lock:
            self._advance()
            port = self._arrival(port)
            if type(next_round) is not bool or (next_round and (
                    recover or not self._ports or len(self._reports) >= 2)):
                raise VpnError('denied')
            receipt = self._fingerprint(challenge, peer, proofs) if recover is True else None
            if (receipt is not None and self._receipt is not None
                    and hmac.compare_digest(receipt, self._receipt)):
                self._answered = port
                return
            if (self._state != 'pending' or self._began is None
                    or not hmac.compare_digest(self._verifier, digest)):
                raise VpnError('denied')
            if self._peer != peer:
                raise VpnError('denied')
            failed = set()
            if self._ports:
                if type(proofs) is not list or len(proofs) != len(self._ports) - 1:
                    raise VpnError('denied')
                for other, proof in zip(self._others(), proofs):
                    if proof is None:
                        failed.add(other)
                    elif not hmac.compare_digest(self._proofs.get(other, b''), _digest(b'proof', proof)):
                        raise VpnError('denied')
            elif proofs is not None:
                raise VpnError('denied')
            elapsed = round((self._mono - self._began) * 1000)
            if self._ports:
                outcomes = tuple('confirmed' if row not in failed else
                                 'no_return' if row in self._proofs else 'no_request'
                                 for row in self._ports)
                if next_round:
                    # Rotate both capabilities, keeping the peer, link ID and
                    # both deadlines. A delayed request cannot enter a new round.
                    following = secrets.token_urlsafe(32)
                    identifier = secrets.token_hex(16)
                    self._verifier = _digest(b'challenge', following)
                    self._proof_id = identifier
                    self._proofs = {}
                    self._began = self._mono
                    if self._reload is not None:
                        self._reload = (self._reload[0], _digest(b'reload-auth', following),
                                        _digest(b'reload-aes', following))
                    self._reports.append((elapsed, outcomes))
                    self._entry = port
                    return dict(challenge=following, id=identifier)
                self._reports.append((elapsed, outcomes))
                self._outstanding = False
            # A proof can be issued even if the browser never receives it.
            # Keep only the affected port numbers once the report is final.
            self._requests_seen = failed.intersection(self._proofs)
            self._failed = failed
            self._answered = port
            self._end('partial' if failed else 'confirmed', elapsed, receipt)

    def revoke(self, id):
        with self._lock:
            if (type(id) is not str or not _ID.fullmatch(id) or self._id is None
                    or not hmac.compare_digest(self._id, id)):
                raise VpnError('denied')
            self._end('revoked')
            return self._status(desktop=True, history=True)

    def _reset_session(self):
        self.saved_receipt = None
        self._reports = []
        self._family = None
        self._outstanding = False

    def clear(self):
        with self._lock:
            self._reset_session()
            self._ports = ()
            self._entry = self._via = self._answered = None
            self._id = None
            self._end('idle')


def dispatch(reach, path, body, *, port, peer):
    """Run one decoded exchange that arrived on `port`. Unknown fields are refused."""
    fields = set(body)
    if path == '/check/begin' and fields == {'ticket'}:
        return dict(challenge=reach.begin(body['ticket'], peer=peer, port=port))
    if path == '/check/begin' and fields == {'ticket', 'confirm_variants'} and body['confirm_variants'] is True:
        challenge = reach.begin(body['ticket'], peer=peer, variants=True, port=port)
        return dict(challenge=challenge, id=reach.status()['id'])
    if path == '/check/proof' and fields == {'id'}:
        return dict(proof=reach.proof(body['id'], port, peer))
    if path == '/check/resume' and fields == {'digest', 'tag'}:
        return reach.resume(body['digest'], body['tag'], peer=peer)
    if path == _RECEIVED and fields == {'challenge', 'proofs'}:
        reach.received(body['challenge'], peer=peer, proofs=body['proofs'])
        return dict(received=True)
    if path == '/check/finish':
        if fields == {'challenge', 'proofs', 'next_round'} and body['next_round'] is True:
            return reach.finish(body['challenge'], peer=peer, proofs=body['proofs'], next_round=True, port=port)
        # The other listeners may already be closed on a retry. The ledger
        # authenticates the original port list and peer.
        recover = fields == {'challenge', 'proofs', 'recover'} and body['recover'] is True
        if ((recover or fields in ({'challenge'}, {'challenge', 'proofs'}))
                and not ('proofs' in body and body['proofs'] is None)):
            reach.finish(body['challenge'], peer=peer, proofs=body.get('proofs'), recover=recover, port=port)
            return dict(confirmed=True)
    raise VpnError('denied')


def landing(headers):
    """Judge a link followed from another site: 'open', 'explain' or None.

    Some mobile browsers omit the user-activation header. The caller can then
    explain how to retry without consuming or echoing a ticket.
    """
    get = headers.get_all
    if (get('Sec-Fetch-Site') not in (['cross-site'], ['same-site']) or get('Sec-Fetch-Mode') != ['navigate']
            or get('Sec-Fetch-Dest') != ['document'] or any(name in headers for name in _CREDENTIALS)):
        return None
    if 'Sec-Fetch-User' not in headers:
        return 'explain'
    return 'open' if get('Sec-Fetch-User') == ['?1'] else None


def allowed_origin(method, path, headers, *, host, port, ports):
    """Judge a check request before its body is read, on any listener.

    Return the origin of another listener of this check, for the CORS answer, or
    None for the listener's own page. Raise for everything else. A caller's
    origin is compared with the known list and never reflected.
    """
    get = headers.get_all
    if (port not in ports or get('Host') != [f'{host}:{port}']
            or 'Transfer-Encoding' in headers or 'Expect' in headers):
        raise VpnError('denied')
    site, origin = get('Sec-Fetch-Site'), get('Origin')
    if method == 'GET':
        if (path in _PAGES and origin is None and get('Content-Length') in (None, ['0'])
                and (site in (None, ['none'], ['same-origin']) or path == '/check' and landing(headers) == 'open')):
            return None
        raise VpnError('denied')
    preflight = method == 'OPTIONS'
    if preflight:
        method = 'PUT' if path == _RECEIVED else 'POST'
        if (get('Content-Length') not in (None, ['0']) or get('Access-Control-Request-Method') != [method]
                or [v.lower() for v in get('Access-Control-Request-Headers') or ()] != ['content-type']):
            raise VpnError('denied')
    if path not in ({_RECEIVED} if method == 'PUT' else _POSTS if method == 'POST' else ()):
        raise VpnError('denied')
    if origin == [f'https://{host}:{port}'] and not preflight and site in (None, ['none'], ['same-origin']):
        return None
    if (path in _CROSS and origin in ([f'https://{host}:{other}'] for other in ports if other != port)
            and site in (None, ['same-site']) and get('Sec-Fetch-Mode') in (None, ['cors'])
            and not any(name in headers for name in _CREDENTIALS)):
        return origin[0]
    raise VpnError('denied')


class CheckRoutes:
    """The check side of an HTTPS handler, the same on the main and spare ports.

    The handler calls check_request() first and sets `desk`, which supplies
    check_host, check_lock, check_ports(server, peer) and
    check_exchange(server, path, body, peer). check_ports() returns the open
    ports in link order, or nothing for a replaced listener or a foreign peer.
    """

    def check_request(self):
        """Answer a check path and return True. Leave any other path alone."""
        if self.path not in CHECK_PATHS:
            return False
        desk, port, peer = self.desk, self.server.server_port, self.client_address[0]
        ports = desk.check_ports(self.server, peer)
        try:
            origin = allowed_origin(self.command, self.path, self.headers, host=desk.check_host, port=port, ports=ports)
        except VpnError:
            self._refuse_check(port in ports)
            return True
        if self.command == 'OPTIONS':
            self._send_check(204, origin=origin)
        elif self.command == 'GET':
            mime, asset = _PAGES[self.path]
            sources = vpn_reach_page.sources(desk.check_host, port, ports) if asset is None else ''
            body = vpn_reach_page.landing(port, ports, sources) if asset is None else asset()
            self._send_check(200, body, mime, sources=sources)
        else:
            self._exchange_check(origin)
        return True

    def _exchange_check(self, origin):
        lengths = self.headers.get_all('Content-Length', [])
        if (len(lengths) != 1 or not re.fullmatch('[1-9][0-9]{0,2}', lengths[0])
                or self.headers.get_all('Content-Type') != ['application/json']):
            return self._refuse_check()
        desk, sent = self.desk, False
        try:
            raw = self.rfile.read(int(lengths[0]))
            body = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
            if type(body) is not dict or any(name in self.headers for name in _CREDENTIALS):
                raise VpnError('denied')
            # Keep cancellation serialized with the short private recovery reply.
            with desk.check_lock if self.path == '/check/resume' else nullcontext():
                result = desk.check_exchange(self.server, self.path, body, self.client_address[0])
                sent = True
                self._send_check(200, json.dumps(result).encode('ascii'), 'application/json; charset=utf-8',
                                 origin=origin)
        except Exception:
            # Never explain a refusal. The other port of this check may read
            # that it was refused, so a denial does not look like a dead port.
            if not sent:
                self._send_check(404, origin=origin)

    def _refuse_check(self, active=True):
        lengths = self.headers.get_all('Content-Length', [])
        if (active and self.command == 'GET' and self.path == '/check' and lengths in ([], ['0'])
                and landing(self.headers) == 'explain'
                and self.headers.get_all('Host') == [f'{self.desk.check_host}:{self.server.server_port}']
                and not any(name in self.headers for name in ('Origin', 'Transfer-Encoding', 'Expect'))):
            return self._send_check(403, vpn_reach_page.RETRY.encode('utf-8'), 'text/plain; charset=utf-8')
        self._send_check(403)
        if self.command in ('POST', 'PUT') and len(lengths) == 1 and re.fullmatch('[1-9][0-9]{0,2}', lengths[0]):
            # Closing with unread TLS data can reset the connection on Linux
            # before the client sees the refusal. Discard at most one small
            # record without parsing or extending the request.
            with suppress(OSError):
                self.connection.settimeout(0.1)
                self.rfile.read1(int(lengths[0]))

    def _send_check(self, status, content=b'', mime=None, *, sources='', origin=None):
        self.close_connection = True
        self._reply_started = True
        self.send_response_only(status)
        if origin is not None:
            self.send_header('Access-Control-Allow-Origin', origin)
            if status == 204:
                self.send_header('Access-Control-Allow-Methods', 'PUT' if self.path == _RECEIVED else 'POST')
                self.send_header('Access-Control-Allow-Headers', 'Content-Type')
                self.send_header('Access-Control-Max-Age', '0')
        for name, value in vpn_reach_page.headers(sources):
            self.send_header(name, value)
        if mime:
            self.send_header('Content-Type', mime)
        self.send_header('Connection', 'close')
        if status != 204:
            self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        if content:
            self.wfile.write(content)
