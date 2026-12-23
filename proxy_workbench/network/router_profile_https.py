"""One private HTTPS subscription for the owner's router, in the foreground."""
from __future__ import annotations

import hmac
import json
import os
import secrets
import sys
import threading
import time

from proxy_workbench.base import local_files as corporate_bundle
from . import router_profile_refresh as refresh
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.sharing import share as vpn_share, share_tls as vpn_share_tls, server as vpn_subscription
from proxy_workbench.vpn.exits import VpnError


_TYPES = {'openclash': 'application/yaml', 'podkop': 'application/json',
          'homeproxy': 'text/plain; charset=utf-8', 'passwall2': 'text/plain; charset=utf-8'}


class _Listener(vpn_share._Server):
    def verify_request(self, request, client_address):
        return client_address[0] == self.router and super().verify_request(request, client_address)


class _Session:
    def __init__(self, args, settings):
        self.args = args
        self.settings = settings
        self.token = secrets.token_urlsafe(32)
        self.path = '/router/' + self.token
        self.stopped = threading.Event()
        self.gate = threading.Lock()
        self.started = time.time()
        self.expires = self.started + args.serve_seconds
        self.end = time.monotonic() + args.serve_seconds
        self.count = 0
        self.next_read = 0
        self.failure = None
        record = refresh.run(args, deliver=lambda raw, record, deadline: record)
        self.grant = refresh._approval(record)
        self.binding = record['binding']
        self.schema = record['schema']
        self.expires = min(self.expires, record['issued'] + refresh.DEFAULT_TTL)
        target = corporate_bundle.local_path(args.output)
        self.state = target.with_name('.' + target.name + '.refresh.json')

    def alive(self):
        return (not self.stopped.is_set() and time.monotonic() < self.end
                and self.started <= time.time() < self.expires)

    def issue(self, directory):
        directory.mkdir(mode=0o700)
        info = directory.lstat()
        vpn_distribution._safe(info, directory=True)
        self.link = directory / 'subscription.txt'
        self.url = (self.settings.origin + self.path + '\n').encode('ascii')
        corporate_bundle.publish_private_file(self.link, self.url, expected_parent=info)
        raw, current = refresh._read(self.link, 512, 'link_unavailable')
        if not hmac.compare_digest(self.url, raw):
            raise VpnError('link_unavailable')
        self.original = refresh._revision(current)

    def check_link(self):
        raw, current = refresh._read(self.link, 512, 'link_unavailable')
        if self.original != refresh._revision(current) or not hmac.compare_digest(self.url, raw):
            raise VpnError('link_unavailable')
        record, _ = refresh._load(self.state, self.binding, self.schema)
        if refresh._approval(record) != self.grant:
            raise VpnError('approval_mismatch')
        self.settings.context()

    def handle(self, request):
        if (request.headers.get_all('Host') != [self.settings.origin[8:]]
                or request.request_version not in ('HTTP/1.0', 'HTTP/1.1')
                or request.headers.get_all('Content-Length') not in (None, ['0'])
                or any(name in request.headers for name in ('Origin', 'Referer', 'Cookie', 'Authorization',
                                                           'Proxy-Authorization', 'Transfer-Encoding', 'Expect',
                                                           'Range', 'Sec-Fetch-Site'))
                or not request.path.isascii() or not hmac.compare_digest(request.path, self.path)
                or request.requestline.split()[1] != self.path or not self.alive()):
            return request._reply(404)
        if not self.gate.acquire(blocking=False):
            return request._reply(429)
        try:
            if time.monotonic() < self.next_read:
                return request._reply(429)
            self.next_read = time.monotonic() + 1

            def deliver(raw, record, deadline):
                self.check_link()
                if refresh._approval(record) != self.grant or not self.alive() or time.time() >= deadline:
                    raise VpnError('approval_expired')
                kind = self.args.target
                tag = vpn_subscription._entity_tag(self.token, kind, raw)
                cached = vpn_subscription._matches(request.headers, tag)
                if request._reply(304 if cached else 200, b'' if cached else raw, _TYPES[kind], tag=tag):
                    self.count += 1

            refresh.run(self.args, deliver=deliver)
        except Exception as exc:
            if isinstance(exc, VpnError) and exc.code == 'refresh_busy':
                return request._reply(503)
            self.failure = exc.code if isinstance(exc, VpnError) else 'subscription_unavailable'
            self.stopped.set()
            if not getattr(request, '_reply_started', False):
                request._reply(404)
        finally:
            self.gate.release()


def _handler(session):
    # Reuse the subscription server's no-store replies and silent error handling.
    class Handler(vpn_subscription._handler(None)):
        def do_GET(self):
            session.handle(self)

        def refuse(self):
            self._reply(405)

        do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = refuse

    return Handler


def serve(args):
    settings = vpn_share_tls.load_settings()
    if (settings is None or not settings.allows(args.confirm_router_ip)
            or settings.host == args.confirm_router_ip):
        raise VpnError('invalid_share_settings')
    if os.name == 'nt' and sys.version_info < (3, 13):
        raise VpnError('private_directory_required')
    try:
        if os.name == 'nt':
            from proxy_workbench.proxies.export.events_live_windows import check_local
            check_local(args.serve_https)
        folder = corporate_bundle.local_path(args.serve_https)
        db = corporate_bundle.local_path(args.personal_checks)
        if (folder.name == '.pwb-router.lock' or
                folder in {db.with_name(db.name + suffix) for suffix in ('-wal', '-shm', '-journal')} or
                folder == db.with_name('denylist.txt')):
            raise VpnError('invalid_arguments')
        if os.path.lexists(folder):
            raise VpnError('output_exists')
        session = _Session(args, settings)
        with _Listener(settings, _handler(session)) as server:
            server.router = args.confirm_router_ip
            server.timeout = .25
            session.issue(folder)
            session.check_link()
            print(json.dumps(dict(ok=True, code='subscription_ready', target=args.target,
                                  expires_at=int(session.expires))), flush=True)
            try:
                next_check = time.monotonic() + 2
                while session.alive():
                    if time.monotonic() >= next_check:
                        session.check_link()
                        next_check = time.monotonic() + 2
                    server.handle_request()
            finally:
                session.stopped.set()
                # No validated response may still be writing after close.
                with session.gate:
                    pass
        if session.failure:
            raise VpnError(session.failure)
        return dict(code='subscription_closed', responses=session.count)
    except VpnError:
        raise
    except (OSError, ValueError, NotImplementedError):
        raise VpnError('subscription_unavailable') from None
