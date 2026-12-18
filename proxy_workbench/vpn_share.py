"""Private HTTPS handoff and optional per-device self-service. No desktop API."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import os
import re
import secrets
import socketserver
import threading
from contextlib import suppress
from http.server import ThreadingHTTPServer

from . import device_usage, phone_control, phone_control_page, phone_control_port, route_policy, vpn_grants
from . import vpn_invite_guides, vpn_invite_page, vpn_reach_page, vpn_share_tls, vpn_subscription
from .vpn_reach import Reach
from .vpn_exits import VpnError
from .vpn_invites import Invitations, picture_payload
from .vpn_personal import _selection


_ASSETS = {
    '/phone': ('text/html; charset=utf-8', phone_control_page.page),
    '/phone.js': ('text/javascript; charset=utf-8', phone_control_page.script),
    '/phone.css': ('text/css; charset=utf-8', phone_control_page.stylesheet),
    '/check': ('text/html; charset=utf-8', vpn_reach_page.page),
    '/check.js': ('text/javascript; charset=utf-8', vpn_reach_page.script),
    '/check.css': ('text/css; charset=utf-8', vpn_reach_page.stylesheet),
    '/invite': ('text/html; charset=utf-8', vpn_invite_page.page),
    '/invite.js': ('text/javascript; charset=utf-8', vpn_invite_page.script),
    '/invite.css': ('text/css; charset=utf-8', vpn_invite_page.stylesheet),
}


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    # A new check can follow immediately after the previous TLS connection
    # closed. Rebind the exact address past TIME_WAIT, never share a listener.
    allow_reuse_address = os.name == 'posix'
    allow_reuse_port = False

    def __init__(self, settings, handler, *, check_port=None):
        self.proof_only = check_port is not None
        if self.proof_only and check_port not in settings.check_ports:
            raise VpnError('invalid_share_settings')
        self.settings = settings
        self.slots = threading.BoundedSemaphore(12)
        super().__init__((settings.host, check_port if self.proof_only else settings.port), handler)

    def server_bind(self):
        # The configured IP is already canonical. Avoid a reverse lookup.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def verify_request(self, request, client_address):
        return self.settings.allows(client_address[0])

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(vpn_subscription.REQUEST_TIMEOUT)
            context = self.settings.context()
            with context.wrap_socket(request, server_side=True) as tls:
                self.finish_request(tls, client_address)
        except Exception:
            pass  # Never echo the request line, peer or TLS diagnostics.
        finally:
            request.close()
            self.slots.release()

    def handle_error(self, request, client_address):
        pass


@dataclass(slots=True)
class _Claim:
    at: float
    monotonic: float
    reply: str = 'waiting'
    metered: bool = True
    revision: int = 0
    # The first verified page read anchors all later ordinary profile requests.
    # Retain only a verifier for the acknowledgement, never the header itself.
    check_digest: bytes | None = field(default=None, repr=False)
    profile_after: int | None = None
    verified_at: int | None = None
    # Private, per-URL validators only. No profile, token or plaintext digest.
    snapshot: dict | None = field(default=None, repr=False)


def _port_report(owner, key, since):
    """Only a measured local gateway bound to this grant can supply evidence."""
    missing = dict(port='unknown', remaining=None, observed=False)
    try:
        usage = device_usage.DeviceUsageStore(owner._data, clock=owner._clock, read_only=True)
        with usage._transaction(write=False) as conn:
            now, rolled = usage._tick(conn, write=False)
            policy = usage._evaluate_access(conn, key, now, rolled)
            if (rolled or policy['grant_state'] != 'active' or policy['limit_source'] != 'measured'
                    or policy['period'] not in device_usage.PERIODS):
                return missing
            if set(policy['reasons']) - {'budget_exhausted'}:
                return dict(missing, port='restricted')
            remaining = policy['remaining_bytes']
            if remaining is not None and (type(remaining) is not int or not 0 <= remaining <= device_usage.MAX_BYTES):
                return missing
            # Sessions have second resolution. Exclude an ambiguous start in
            # the activation second, failed transfers and unverified totals.
            observed = conn.execute("""
                SELECT 1 FROM sessions WHERE device_id=? AND source_kind='local_gateway'
                AND state='settled' AND meter_id IS NOT NULL AND verified=1 AND counter_resets=0
                AND started_at>? AND ended_at BETWEEN started_at AND ?
                AND acc_requests>acc_errors AND acc_up+acc_down>acc_failed LIMIT 1
            """, (key, since, now)).fetchone() is not None
            opened = conn.execute("""
                SELECT session_id,meter_id,started_at,verified,counter_resets FROM sessions
                WHERE device_id=? AND source_kind='local_gateway' AND state='open' LIMIT 2
            """, (key,)).fetchall()
        state = 'exhausted' if remaining == 0 else 'unknown'
        if opened:
            # The ledger only settles at close. Never report a stale allowance
            # for an open session whose live counters we cannot verify.
            remaining = None
            if len(opened) == 1:
                listener = phone_control._bound_listener(owner._desk, key)
                bound = owner._desk._listener_usage if listener else None
                row = opened[0]
                if bound and (bound.session, bound.meter) == (row['session_id'], row['meter_id']):
                    budget = listener.gateway.traffic_budget
                    device = budget.snapshot() if listener._device_only else budget.session_snapshot()
                    remaining = device['remaining_bytes']
                    state = 'exhausted' if remaining == 0 else phone_control_port.state(listener)
                    counts = listener.gateway._traffic.billing_counts()
                    if (since < row['started_at'] <= now and row['verified'] == 1
                            and not row['counter_resets'] and counts['verified'] is True
                            and counts['requests'] > counts['errors']
                            and counts['bytes_up'] + counts['bytes_down'] > counts['failed_bytes']):
                        observed = True
        return dict(port=state or 'unknown', remaining=remaining, observed=observed)
    except (OSError, ValueError, TypeError, LookupError, OverflowError):
        return missing


class DeviceShare:
    """One primary listener and up to two temporary proof-only listeners."""

    def __init__(self, owner):
        self.owner = owner
        self.settings = None
        self.ready = 'off'
        try:
            self.settings = vpn_share_tls.load_settings()
            if self.settings is not None:
                self.ready = 'ready'
        except VpnError:
            self.ready = 'invalid'
        self._ledger = Invitations(clock=owner._clock, monotonic=owner._monotonic)
        self._shared = set()
        self._claims = {}
        self._reach = Reach(clock=owner._clock, monotonic=owner._monotonic)
        self._reach_failures = deque(maxlen=vpn_subscription.FAIL_LIMIT)
        self._server = None
        self._checks = {}
        self._stopping = threading.Event()
        self.phone = phone_control.Controls(self)

    def _open(self):
        if self.settings is None or self._stopping.is_set():
            raise VpnError('invalid_share_settings')
        self.settings.context()
        if self._server is None:
            try:
                server = _Server(self.settings, _handler(self))
            except OSError:
                raise VpnError('share_unavailable') from None
            self._server = server
            self._stop_timer = threading.Event()
            worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .1},
                                      name='pwb-device-https', daemon=True)
            try:
                worker.start()
                threading.Thread(target=self._watch, args=(self._stop_timer,),
                                 name='pwb-device-expiry', daemon=True).start()
            except Exception:
                if worker.is_alive():
                    server.shutdown()
                server.server_close()
                self._server = None
                raise VpnError('share_unavailable') from None

    def _watch(self, stop):
        while not stop.wait(1):
            with self.owner._lock:
                if stop.is_set() or self._stopping.is_set():
                    break
                try:
                    self.settings.context()
                    if self._shared:
                        now = self.owner._monotonic()
                        for claim in self._claims.values():
                            if now - claim.monotonic >= 30:
                                claim.snapshot = None
                            if now - claim.monotonic >= 60:
                                claim.check_digest = None
                        active = {r['grant']['id'] for r in self.owner.status()['served']}
                        for key in set(self._ledger.sweep()) | (self._shared - active):
                            self._forget(key)
                            with suppress(VpnError):
                                self.owner.revoke(key)
                        # A failed phone clock invalidates that capability,
                        # never unrelated subscriptions on the listener.
                        with suppress(VpnError):
                            self.phone.sweep()
                    if self._close_if_idle():
                        break
                except Exception:
                    self.close()
                    break

    def _forget(self, key):
        self._claims.pop(key, None)
        self.phone.forget(key)
        self._ledger.revoke(key)
        self._shared.discard(key)
        if not any(item.grant_id == key for item in self.owner._served.values()):
            self.owner._https_only.discard(key)

    def _open_checks(self):
        if self._checks:
            return
        for port in self.settings.check_ports:
            try:
                server = _Server(self.settings, _handler(self), check_port=port)
                try:
                    threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .1},
                                     name='pwb-check-https', daemon=True).start()
                except Exception:
                    server.server_close()
                    raise
                self._checks[port] = server
            except Exception:
                self._close_checks()
                raise VpnError('share_unavailable') from None

    def _close_checks(self):
        checks, self._checks = self._checks, {}
        for server in checks.values():
            server.shutdown()
            server.server_close()

    def _close_listener(self):
        self._close_checks()
        server, self._server = self._server, None
        if server is not None:
            self._stop_timer.set()
            server.shutdown()
            server.server_close()

    def close(self):
        with self.owner._lock:
            self._stopping.set()
            for key in tuple(self._shared):
                with suppress(VpnError):
                    self.owner.revoke(key)
            self._claims.clear()
            self._shared.clear()
            self.phone.clear()
            self._ledger.clear()
            self._reach.clear()
            self._reach_failures.clear()
            self._close_listener()

    def revoke(self, key):
        with self.owner._lock:
            self._forget(key)
            self._close_if_idle()

    def _close_if_idle(self):
        if self._reach.status()['state'] == 'pending':
            return False
        self._close_checks()
        if self._shared or self._reach.awaiting_receipt():
            return False
        self._close_listener()
        return True

    def check_link(self, *, variants=False):
        """One pending exchange per owner. This creates no subscription or proxy access."""
        with self.owner._lock:
            if self.owner._closed or not self.owner._permits_delivery():
                raise VpnError('preview_expired')
            if variants and not getattr(self.settings, 'check_ports', ()):
                raise VpnError('invalid_share_settings')
            self._open()
            try:
                if variants:
                    self._open_checks()
                else:
                    self._close_checks()
                ports = (self.settings.port, *self._checks) if variants else ()
                issued = self._reach.issue(ports=ports)
                issued['url'] = self.settings.origin + '/check#' + issued.pop('ticket')
                return issued
            except Exception:
                self._reach.clear()
                self._close_if_idle()
                raise

    def check_status(self):
        with self.owner._lock:
            status = self._reach.status(desktop=True, history=True)
            if getattr(self.settings, 'check_ports', ()):
                status['configured_ports'] = [self.settings.port, *self.settings.check_ports]
            return status

    def cancel_check(self, identifier):
        with self.owner._lock:
            result = self._reach.revoke(identifier)
            self._close_if_idle()
            return result

    def _exchange(self, server, path, body, peer):
        # The request may have been held open across a listener restart.
        # The guard is checked again after the complete body has arrived.
        with self.owner._lock:
            active = self._checks.get(server.server_port) if server.proof_only else self._server
            if (self._stopping.is_set() or self.owner._closed or server is not active
                    or not self.owner._permits_delivery()):
                raise VpnError('denied')
            now = self.owner._monotonic()
            failures = self._reach_failures
            while failures and now - failures[0] >= vpn_subscription.FAIL_WINDOW:
                failures.popleft()
            if len(failures) >= vpn_subscription.FAIL_LIMIT:
                raise VpnError('denied')
            try:
                if server.proof_only:
                    if path != '/check/proof' or set(body) != {'id'}:
                        raise VpnError('denied')
                    return {'proof': self._reach.proof(body['id'], server.server_port, peer)}
                if path == '/check/begin':
                    if set(body) == {'ticket'}:
                        return {'challenge': self._reach.begin(body['ticket'], peer=peer)}
                    if set(body) == {'ticket', 'confirm_variants'} and body['confirm_variants'] is True:
                        challenge = self._reach.begin(body['ticket'], peer=peer, variants=True)
                        return {'challenge': challenge, 'id': self._reach.status()['id']}
                if path == '/check/resume' and set(body) == {'digest', 'tag'}:
                    return self._reach.resume(body['digest'], body['tag'], peer=peer)
                if path == '/check/received' and set(body) == {'challenge', 'proofs'}:
                    self._reach.received(body['challenge'], peer=peer, proofs=body['proofs'])
                    return {'received': True}
                if path == '/check/finish':
                    if set(body) == {'challenge', 'proofs', 'next_round'} and body['next_round'] is True:
                        return self._reach.finish(body['challenge'], peer=peer, proofs=body['proofs'],
                                                  next_round=True)
                    # Proof listeners may already be closed on a retry. The
                    # ledger authenticates the original port list and peer.
                    recover = set(body) == {'challenge', 'proofs', 'recover'} and body['recover'] is True
                    if not recover and set(body) != ({'challenge', 'proofs'} if self._checks else {'challenge'}):
                        raise VpnError('denied')
                    self._reach.finish(body['challenge'], peer=peer, proofs=body.get('proofs'), recover=recover)
                    return {'confirmed': True}
                raise VpnError('denied')
            except VpnError:
                # A mistyped check link cannot consume a subscription's error budget.
                failures.append(now)
                raise

    def describe(self, key):
        with self.owner._lock:
            if key in self._shared:
                return 'claimed' if self._ledger.is_active(key) else 'pending'
            return None

    def require_https_exits(self, selection):
        # TLS on this listener cannot protect a plaintext hop from the
        # phone to a proxy. Check the whole selection before opening it.
        with self.owner._desk.lock:
            keys = set(_selection(selection))
            available = self.owner._pool._available(keys)
            if keys != set(available) or any(
                    not item['proxy'].startswith('https://') for _, item in available.values()):
                raise VpnError('https_exit_required')

    def offer(self, issued, *, kind, minutes):
        """Exchange a new, owner-issued local URL for a short-lived URL fragment."""
        grant = issued['grant']
        key = grant['id']
        with self.owner._lock:
            if self.owner._closed or not self.owner._permits_delivery():
                raise VpnError('preview_expired')
            self.require_https_exits(grant['selection'])
            self._open()
            try:
                token = issued['url'].rsplit('/', 1)[-1]
                ttl = min(minutes, 10)
                ticket = self._ledger.create(key, token, kind=kind, expires_at=grant['expires_at'], minutes=ttl)
                self._shared.add(key)
                self.owner._https_only.add(key)
                return dict(grant=grant, invitation=self.settings.origin + '/invite#' + ticket, minutes=ttl)
            except Exception:
                self.revoke(key)
                raise

    def pictures(self, body):
        """Desktop-only mutation. An empty set withdraws pictures before claim."""
        if set(body) != {'action', 'id', 'ticket', 'pictures', 'confirm_pictures', 'sequence'}:
            raise VpnError('invalid_request')
        if type(body['id']) is not str or type(body['sequence']) is not int or not 1 <= body['sequence'] <= 2**31:
            raise VpnError('invalid_request')
        if body['confirm_pictures'] is not True:
            raise VpnError('confirmation_required')
        payload = picture_payload(body['pictures'])
        with self.owner._lock:
            if (self._server is None or self._stopping.is_set() or self.owner._closed
                    or body['id'] not in self._shared or not self.owner._permits_delivery()):
                raise VpnError('denied')
            self._ledger.set_pictures(body['id'], body['ticket'], payload, body['sequence'])
            return {'attached': bool(payload)}

    def _device_access(self, key):
        """Read only. None means this optional device policy is absent."""
        try:
            usage = device_usage.DeviceUsageStore(self.owner._data, clock=self.owner._clock, read_only=True)
        except VpnError as exc:
            if exc.code == 'not_created':
                return None
            raise
        access = usage.check_access(key)
        return None if access['reasons'] == ['unknown_device'] else access['allowed']

    def _check_retry(self, key, peer, deadline):
        owner = self.owner
        claim = self._claims.get(key)
        if (claim is None or not hmac.compare_digest(self.phone._peers.get(key, b''), self.phone._peer(key, peer))):
            raise VpnError('denied')
        # A missing meter must not turn a previously limited claim into an unlimited one.
        access = self._device_access(key)
        if access is False or (access is None and claim.metered):
            raise VpnError('denied')
        self._ledger.check_deadline(deadline)
        if not (0 <= owner._monotonic() - claim.monotonic < 30 and 0 <= owner._clock() - claim.at < 30):
            raise VpnError('denied')

    def _snapshot(self, served, grant, token):
        """Under both locks, before the first claim. No GET, grant use or cache hit."""
        owner = self.owner
        selection = owner._store._public(grant, owner._clock())['selection']
        rows = served.refresh.select(owner._pool, selection)
        document = served.checked_policy(vpn_grants._checked_policy(grant))
        exits, body = owner._resolve_profile(served, rows, document)
        if exits is not None:
            body = owner._render(exits, served.kind, served.credentials, document)
        snapshot = {'profile': vpn_subscription._entity_tag(token, served.kind, body)}
        if served.kind == 'clash' and served.country_plan is None:
            startup = vpn_subscription._mihomo_profile(body, self.settings.origin, token, served.refresh.hours)
            snapshot['startup'] = vpn_subscription._entity_tag(token, served.kind, startup)
        return snapshot

    def _claim(self, ticket, *, peer=None, retry_key=None):
        with self.owner._lock:
            if (self.owner._closed or self._stopping.is_set() or not self.owner._permits_delivery()
                    or self.owner._limited() or (peer is not None and not self.settings.allows(peer))):
                raise VpnError('denied')
            try:
                key, token, kind, pictures, retry_deadline = self._ledger.claim_for_delivery(
                    ticket, retry_key=retry_key, peer=peer)
            except VpnError:
                self.owner._fail()
                raise
            served = self.owner._served.get(vpn_subscription._digest(token))
            if (not self.accepts(key) or key not in self.owner._https_only
                    or served is None or served.grant_id != key or served.kind != kind):
                self._forget(key)
                raise VpnError('denied')
            try:
                self.settings.context()
                with self.owner._desk.lock:
                    grant = self.owner._check_shared(served)
                    if retry_deadline is None:
                        snapshot = self._snapshot(served, grant, token)
                        self.owner._check_shared(served)
                if not self.owner._permits_delivery():
                    raise VpnError('denied')
            except Exception:
                self._forget(key)
                with suppress(VpnError):
                    self.owner.revoke(key)
                raise VpnError('denied') from None
            if retry_deadline is None:
                if peer is not None:
                    self.phone.claimed(key, peer)
                claim = self._claims[key] = _Claim(self.owner._clock(), self.owner._monotonic(),
                                                   revision=served.refresh.revision,
                                                   snapshot=snapshot if retry_key is not None else None)
                if retry_key is not None:
                    with suppress(VpnError, OSError, LookupError):
                        claim.metered = self._device_access(key) is not None
                self.owner._claimed(served)
            else:
                self._check_retry(key, peer, retry_deadline)
                if self._stopping.is_set() or not self.owner._permits_delivery():
                    raise VpnError('denied')
                claim = self._claims[key]
                snapshot, claim.snapshot = claim.snapshot, None
                if snapshot is None:
                    raise VpnError('denied')
            result = dict(url=self.settings.origin + '/sub/' + token, kind=kind, snapshot=snapshot)
            if kind == 'clash' and served.country_plan is None:
                result['mihomo_profile'] = True
            if pictures:
                result['pictures'] = pictures
            return result

    def activation(self, key):
        """Evidence for the authenticated owner. No capability or recipient information."""
        with self.owner._lock:
            claim = self._claims.get(key)
            if claim is None:
                return None
            window = (0 <= self.owner._monotonic() - claim.monotonic < 60
                      and 0 <= self.owner._clock() - claim.at < 60)
            return dict(at=int(claim.at), revision=claim.revision, page_window=window,
                        verified_at=claim.verified_at,
                        after=claim.profile_after if claim.verified_at is not None else None)

    def _verified(self, server, peer, body):
        """Acknowledge a single checked page write, including a lost 204. No grant use."""
        owner = self.owner
        if (self._server is not server or self._stopping.is_set() or owner._limited()
                or not self.settings.allows(peer) or set(body) != {'receipt'}
                or type(body['receipt']) is not str or not re.fullmatch('[0-9a-f]{64}', body['receipt'])):
            raise VpnError('denied')
        digest = hashlib.sha256(bytes.fromhex(body['receipt'])).digest()
        key = next((key for key, claim in self._claims.items()
                    if claim.check_digest and hmac.compare_digest(claim.check_digest, digest)), None)
        served = next((item for item in owner._served.values() if item.grant_id == key), None)
        if served is None or not owner._invite_current(self, served, peer):
            owner._fail()
            raise VpnError('denied')
        self.settings.context()
        if not owner._desk.lock.acquire(blocking=False):
            raise VpnError('denied')
        try:
            owner._check_shared(served)
            if (owner._closed or not owner._permits_delivery() or key not in owner._https_only
                    or not self.accepts(key) or not owner._invite_current(self, served, peer)):
                raise VpnError('denied')
            claim = self._claims[key]
            if claim.verified_at is None:
                claim.verified_at = int(owner._clock())
        finally:
            owner._desk.lock.release()

    def delivery(self, key):
        """Status for the authenticated desktop, independent of the page lifetime."""
        with self.owner._lock:
            served = next((item for item in self.owner._served.values() if item.grant_id == key), None)
            if served is not None:
                with suppress(VpnError, OSError, LookupError):
                    return self._delivery(served)
            return None

    def _delivery(self, served):
        owner = self.owner
        key = served.grant_id
        claim = self._claims.get(key)
        if (owner._closed or not self.accepts(key) or claim is None or key not in owner._https_only
                or not owner._permits_delivery() or not owner._desk.lock.acquire(blocking=False)):
            raise VpnError('denied')
        try:
            report = _port_report(owner, key, claim.at)
            # Recheck the live grant, identities and expiry after reading counters.
            grant = owner._check_shared(served)
            if not owner._permits_delivery():
                raise VpnError('denied')
            return dict(report, reply=claim.reply, expires_at=grant['expires_at'])
        finally:
            owner._desk.lock.release()

    def _review(self, server, peer, body):
        """The page may inspect its own claim for one minute, without a profile GET."""
        owner = self.owner
        if (server is None or self._server is not server or not self.settings.allows(peer)
                or owner._limited() or set(body) != {'token'}
                or type(body['token']) is not str or not vpn_grants._TOKEN.fullmatch(body['token'])):
            raise VpnError('denied')
        served = owner._served.get(vpn_subscription._digest(body['token']))
        key = served.grant_id if served else None
        claim = self._claims.get(key)
        if (claim is None or not hmac.compare_digest(self.phone._peers.get(key, b''), self.phone._peer(key, peer))):
            owner._fail()
            raise VpnError('denied')

        def valid():
            return 0 <= owner._monotonic() - claim.monotonic < 60 and 0 <= owner._clock() - claim.at < 60

        if not valid():
            raise VpnError('denied')
        self.settings.context()
        report = self._delivery(served)
        if not valid():
            raise VpnError('denied')
        return report

    def accepts(self, key):
        return key in self._shared and not self._stopping.is_set() and self._ledger.is_active(key)


def _handler(share):
    owner = share.owner

    class Handler(vpn_subscription._handler(owner)):
        def _send(self, status, content=b'', mime=None, *, connect=''):
            self.close_connection = True
            self._reply_started = True
            self.send_response_only(status)
            if self.server.proof_only and status in (200, 204):
                # Only a successful proof or its CORS preflight can be read
                # by the primary origin. Never reflect a caller-supplied value.
                self.send_header('Access-Control-Allow-Origin', share.settings.origin)
                if status == 204:
                    self.send_header('Access-Control-Allow-Methods', 'POST')
                    self.send_header('Access-Control-Allow-Headers', 'Content-Type')
                    self.send_header('Access-Control-Max-Age', '0')
            self.send_header('Cache-Control', 'no-store')
            images = 'img-src data:; ' if self.path == '/invite' else ''
            self.send_header('Content-Security-Policy', images + "default-src 'none'; script-src 'self'; style-src 'self'; "
                             f"connect-src 'self'{connect}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.send_header('Referrer-Policy', 'same-origin')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            if mime:
                self.send_header('Content-Type', mime)
            self.send_header('Connection', 'close')
            if status != 204:
                self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            if content:
                self.wfile.write(content)

        def _landing_navigation(self):
            return (self.command == 'GET' and self.path in ('/check', '/invite')
                    and self.headers.get_all('Sec-Fetch-Site') in (['cross-site'], ['same-site'])
                    and self.headers.get_all('Sec-Fetch-Mode') == ['navigate']
                    and self.headers.get_all('Sec-Fetch-Dest') == ['document']
                    and not any(name in self.headers for name in (
                        'Cookie', 'Authorization', 'Proxy-Authorization')))

        def _addressed(self):
            if self.server.proof_only:
                port = self.server.server_port
                return (share._checks.get(port) is self.server and not share._stopping.is_set()
                        and self.path == '/check/proof'
                        and self.headers.get_all('Host') == [f'{share.settings.host}:{port}']
                        and self.headers.get_all('Origin') == [share.settings.origin]
                        and self.headers.get_all('Sec-Fetch-Site') in (None, ['same-site'])
                        and self.headers.get_all('Sec-Fetch-Mode') in (None, ['cors'])
                        and not any(name in self.headers for name in (
                            'Transfer-Encoding', 'Expect', 'Cookie', 'Authorization', 'Proxy-Authorization')))
            # A link tapped in webmail is a cross-site navigation. Permit only
            # the static landing document. The fragment and the subsequent
            # same-origin POST still require explicit recipient confirmation.
            site = self.headers.get_all('Sec-Fetch-Site')
            check_link = self._landing_navigation() and self.headers.get_all('Sec-Fetch-User') == ['?1']
            return (self.server is share._server and not share._stopping.is_set()
                    and self.headers.get_all('Host') == [share.settings.origin[8:]]
                    and (site in (None, ['none'], ['same-origin']) or check_link)
                    and 'Transfer-Encoding' not in self.headers and 'Expect' not in self.headers)

        def do_OPTIONS(self):
            if (not self.server.proof_only or not self._addressed()
                    or self.headers.get_all('Content-Length') not in (None, ['0'])
                    or self.headers.get_all('Access-Control-Request-Method') != ['POST']
                    or [h.lower() for h in self.headers.get_all('Access-Control-Request-Headers', [])]
                    != ['content-type']):
                return self._send(403)
            self._send(204)

        def _reply(self, status, body=b'', *args, **kwargs):
            challenge = None
            if status == 200 and 'X-PWB-Invite-Check' in self.headers:
                # The owner may have changed the composition even if the new
                # profile happens to encode the same bytes. Only gate the page.
                token = vpn_subscription._PATH.fullmatch(self.path).group(1)
                served = owner._served.get(vpn_subscription._digest(token))
                claim = share._claims.get(served.grant_id) if served else None
                if claim is None or served.refresh.revision != claim.revision:
                    return super()._reply(409)
                # Only a page GET with a validated refresh ID and activation
                # tag is eligible. A startup YAML never verifies the profile.
                if ('X-PWB-Refresh' in self.headers and vpn_subscription._MIHOMO_HEADER not in self.headers
                        and claim.verified_at is None):
                    challenge = secrets.token_bytes(32)
                    kwargs['page_challenge'] = challenge.hex()
            sent = super()._reply(status, body, *args, **kwargs)
            if sent and challenge is not None:
                # The owner lock spans the write. Count from this point, even
                # when the acknowledgement arrives after the client refresh.
                # A client that saw just the headers cannot acknowledge.
                proof = hmac.digest(challenge, body, 'sha256')
                claim.check_digest = hashlib.sha256(proof).digest()
                claim.profile_after = owner._refresh_reports[served.grant_id].profile_number
            # Called under the subscription lock for successful writes. Keep
            # only ordinary profile replies. Neither a page check nor a startup
            # file containing a provider URL delivers the exit list to an app.
            if (sent and status in (200, 304) and 'X-PWB-Invite-Check' not in self.headers
                    and vpn_subscription._MIHOMO_HEADER not in self.headers):
                token = vpn_subscription._PATH.fullmatch(self.path).group(1)
                served = owner._served.get(vpn_subscription._digest(token))
                if served and served.grant_id in share._claims:
                    share._claims[served.grant_id].reply = 'sent' if status == 200 else 'unchanged'
            return sent

        def do_GET(self):
            if (not self._addressed() or self.headers.get_all('Content-Length') not in (None, ['0'])
                    or 'Origin' in self.headers):
                # Some mobile browsers omit the user-activation header. Never
                # consume or echo a ticket while explaining how to retry.
                if (self.server is share._server and not share._stopping.is_set()
                        and self._landing_navigation() and 'Sec-Fetch-User' not in self.headers
                        and self.headers.get_all('Host') == [share.settings.origin[8:]]
                        and self.headers.get_all('Content-Length') in (None, ['0'])
                        and not any(name in self.headers for name in ('Origin', 'Transfer-Encoding', 'Expect'))):
                    message = ('Open the original link directly in your browser or scan its QR code.\n'
                               'Откройте исходную ссылку прямо в браузере или отсканируйте QR-код.')
                    return self._send(403, message.encode('utf-8'), 'text/plain; charset=utf-8')
                return self._send(403)
            if self.path in _ASSETS:
                mime, asset = _ASSETS[self.path]
                if self.path == '/invite':
                    guides = vpn_invite_guides.for_page(owner._data, owner._clock())
                    return self._send(200, asset(guides=guides), mime)
                if self.path == '/check':
                    with owner._lock:
                        ports = tuple(share._checks)
                    connect = ''.join(f' https://{share.settings.host}:{p}/check/proof' for p in ports)
                    return self._send(200, asset(ports, connect), mime, connect=connect)
                return self._send(200, asset(), mime)
            if not vpn_subscription._PATH.fullmatch(self.path):
                return self._send(404)
            try:
                with owner._reads:
                    owner._request(self, share=share)
            except Exception:
                if not getattr(self, '_reply_started', False):
                    self._send(404)

        def do_PUT(self):
            if self.server.proof_only or self.path != '/check/received':
                return super().do_PUT()
            self._json_request(('/check/received',))

        def do_POST(self):
            allowed = (('/check/proof',) if self.server.proof_only else
                       ('/claim', '/invite/received', '/invite/status', '/invite/verified',
                        '/check/begin', '/check/finish', '/check/resume',
                        *phone_control.ROUTES))
            self._json_request(allowed)

        def _json_request(self, allowed):
            lengths = self.headers.get_all('Content-Length', [])
            if (len(lengths) != 1 or not re.fullmatch('[1-9][0-9]{0,2}', lengths[0])
                    or 'Transfer-Encoding' in self.headers or 'Expect' in self.headers):
                return self._send(403)
            size = int(lengths[0])
            if (not self._addressed() or self.path not in allowed
                    or self.headers.get_all('Origin') != [share.settings.origin]
                    or self.headers.get_all('Content-Type') != ['application/json']):
                self._send(403)
                # Closing with unread TLS data can reset the connection on
                # Linux before the client sees the refusal. Discard at most
                # one small record without parsing or extending the request.
                with suppress(OSError):
                    self.connection.settimeout(0.1)
                    self.rfile.read1(size)
                return
            try:
                raw = self.rfile.read(size)
                body = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
                if type(body) is not dict:
                    raise VpnError('denied')
                if self.path in ('/claim', '/invite/received'):
                    keyed = set(body) == {'ticket', 'retry_key'} and body['retry_key'] is not None
                    if not keyed and (self.path != '/claim' or set(body) != {'ticket'}):
                        raise VpnError('denied')
                    with owner._lock:
                        if self.server is not share._server:
                            raise VpnError('denied')
                        if self.path == '/invite/received':
                            key = share._ledger.received(body['ticket'], body['retry_key'], self.client_address[0])
                            if key in share._claims:
                                share._claims[key].snapshot = None
                            return self._send(204)
                        result = share._claim(body['ticket'], peer=self.client_address[0],
                                              retry_key=body.get('retry_key'))
                        return self._send(200, json.dumps(result).encode('ascii'),
                                          'application/json; charset=utf-8')
                else:
                    if any(name in self.headers for name in ('Cookie', 'Authorization', 'Proxy-Authorization')):
                        raise VpnError('denied')
                    if self.path == '/invite/verified':
                        with owner._lock:
                            share._verified(self.server, self.client_address[0], body)
                            return self._send(204)
                    if self.path == '/invite/status':
                        with owner._lock:
                            result = share._review(self.server, self.client_address[0], body)
                            return self._send(200, json.dumps(result).encode('ascii'),
                                              'application/json; charset=utf-8')
                    if self.path in phone_control.ROUTES:
                        # Serialize the short response with desktop cancellation.
                        # A delayed reader cannot obtain a fresh proof afterwards.
                        with owner._lock:
                            result = share.phone.exchange(self.server, self.client_address[0], self.path, body)
                            payload = json.dumps(result).encode('ascii')
                            return self._send(200, payload, 'application/json; charset=utf-8')
                    if self.path == '/check/resume':
                        # Keep cancellation serialized with this short private reply.
                        with owner._lock:
                            result = share._exchange(self.server, self.path, body, self.client_address[0])
                            return self._send(200, json.dumps(result).encode('ascii'),
                                              'application/json; charset=utf-8')
                    result = share._exchange(self.server, self.path, body, self.client_address[0])
                payload = json.dumps(result).encode('ascii')
            except Exception:
                if getattr(self, '_reply_started', False):
                    return
                return self._send(404)
            self._send(200, payload, 'application/json; charset=utf-8')

    return Handler
