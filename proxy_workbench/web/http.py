"""Loopback HTTP responses and browser session checks."""
from __future__ import annotations

import gzip
import hmac
import json
import re
import secrets
import socket
import sys
import time

from proxy_workbench.base.branding import PRODUCT_VERSION
from .later import IDENTITY, waits

MAX_BODY = 32 * 1024 * 1024


# Offline reports run inside srcdoc, so their two fixed stylesheets must
# satisfy both their own policy and the embedding page's policy.
_GUI_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' "
    "'sha256-nlQ+AjSmkHbGA/Y5MRWuqepRXOnaAMy9JlAD9qLX1aU=' "
    "'sha256-tIXgp69uhol6kD/WDsLIpfrriyhYjhanjc6iq6Ipua0='; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)


def _finish_refusal(connection):
    """Send FIN before discarding bytes still in Winsock's receive queue."""
    try:
        connection.shutdown(socket.SHUT_WR)
        deadline = time.monotonic() + 1.5
        budget = 4 * 1024 * 1024
        while budget:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            connection.settimeout(remaining)
            block = connection.recv(min(budget, 65536))
            if not block:
                return
            budget -= len(block)
    except OSError:
        # The response is complete and this socket will never be reused.
        return


class BrowserSessionMixin:
    def log_message(self, *args):
        pass

    @property
    def app(self):
        return self.server.app

    # Answers a browser repolls twice a second: an unchanged state is a hash
    # the client revalidates with If-None-Match, so an idle bench costs the
    # server a digest and crosses the wire as an empty 304, and large
    # compressible answers ride gzip instead of raw bytes.
    COMPRESSIBLE = frozenset(('application/json', 'text/html', 'text/javascript', 'text/css'))

    def respond(self, code, payload, mime='application/json; charset=utf-8', *, etag=None, cache='no-store',
                attachment=None, result_count=None, retry_after=None, fetch_route=None):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode()
        if etag and self.etag_matches(etag):
            return self.not_modified(etag, cache)
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', cache)
        if type(retry_after) is int and 0 < retry_after <= 253402300799:
            self.send_header('Retry-After', str(retry_after))
        if fetch_route is not None:
            # Only the exact signed-fetch handler supplies these values. Never
            # copy headers verbatim from an upstream proxy or remote page.
            self.send_header('X-Workbench-Upstream', fetch_route[0])
            if fetch_route[1] is not None:
                self.send_header('X-Workbench-Exit-IP', fetch_route[1])
        if attachment is not None:
            self.send_header('Content-Disposition', f'attachment; filename="{attachment}"')
            self.send_header('X-Result-Count', str(result_count))
        if etag:
            self.send_header('ETag', f'"{etag}"')
            self.send_header('Vary', 'Accept-Encoding')
        body = payload
        if (len(payload) >= 1024 and mime.split(';')[0].strip() in self.COMPRESSIBLE
                and 'gzip' in (self.headers.get('Accept-Encoding') or '')):
            body = gzip.compress(payload, 1)    # Only this computer reads it: time counts, not size.
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(body)))
        rejecting = code in (400, 413) and getattr(self, 'close_connection', False)
        if rejecting:
            self.send_header('Connection', 'close')
        # A tab can close between the request and a background response.
        # Never try to report a read error over the already closed connection.
        try:
            self.end_headers()
            self.wfile.write(body)
            if rejecting and sys.platform == 'win32' and getattr(self, 'connection', None) is not None:
                # A close with an unread upload can replace the HTTP refusal
                # with a TCP reset. Do not delay the reply or parse the body.
                self.wfile.flush()
                _finish_refusal(self.connection)
        except ConnectionError:
            self.close_connection = True

    def end_headers(self):
        # A reviewed single-use iframe may reach the exact observer URLs.
        # Do not let its policy survive into the next keep-alive response.
        self.send_header('Content-Security-Policy', self.__dict__.pop('_review_csp', _GUI_CSP))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Referrer-Policy', 'same-origin')
        super().end_headers()

    def etag_matches(self, etag):
        header = self.headers.get('If-None-Match')
        if not header:
            return False
        for candidate in header.split(','):
            candidate = candidate.strip()
            if candidate == '*' or candidate.removeprefix('W/').strip('"') == etag:
                return True
        return False

    def not_modified(self, etag, cache='no-cache'):
        self.send_response(304)
        self.send_header('Cache-Control', cache)
        self.send_header('ETag', f'"{etag}"')
        self.send_header('Content-Length', '0')
        try:
            self.end_headers()
        except ConnectionError:
            self.close_connection = True

    def serve_static(self, source, mime, *, substitutions=()):
        """A UI file with a content ETag: reloads revalidate instead of resending."""
        tags = getattr(self.server, 'static_tags', None)
        if tags is None:
            from .static_cache import StaticTags
            tags = StaticTags()
        content, etag = tags.read(source, substitutions, self.etag_matches)
        if content is None:
            return self.not_modified(etag)
        return self.respond(200, content, mime, etag=etag, cache='no-cache')

    def wait_for_start(self, path):
        """The page is served while the ports are still opening. What depends on them waits, see `later`."""
        gate = getattr(self.server, 'gate', None)
        if gate is not None and waits(path):
            gate.wait(self.command, path)

    def _browser_request(self):
        # Fetch supplies these metadata headers itself. A cross-origin form,
        # navigation, preflight or embedded resource cannot start a session.
        return (self.headers.get_all('Sec-Fetch-Site') == ['same-origin']
                and self.headers.get_all('Sec-Fetch-Mode') == ['same-origin']
                and self.headers.get_all('Sec-Fetch-Dest') == ['empty']
                and self.headers.get_all('X-Workbench-Request') == ['gui']
                and (self.command != 'POST' or 'Origin' in self.headers))

    def _browser_pass(self, nonce):
        # No cookies: every loopback port would receive the same cookie.
        # Each tab gets its own proof, valid only until this GUI restarts.
        signature = hmac.new(self.app.token.encode(), ('gui:' + nonce).encode(), 'sha256')
        return nonce + '.' + signature.hexdigest()

    def allowed(self, auth=True):
        expected = f'127.0.0.1:{self.server.server_port}'
        if self.client_address[0] != '127.0.0.1' or self.headers.get_all('Host') != [expected]:
            self.respond(403, dict(error='Неверный адрес приложения.'))
            return False
        if self.headers.get_all('Origin') not in (None, ['http://' + expected]):
            self.respond(403, dict(error='Запрос с другого сайта отклонён.'))
            return False
        if not auth:
            return True
        direct = self.headers.get_all('X-Workbench-Token', [])
        passes = self.headers.get_all('X-Workbench-Session', [])
        scoped = self.headers.get_all('X-Workbench-Fetch-Token', [])
        if scoped:
            if (self.command == 'POST' and self.path == '/api/fetch' and not direct and not passes
                    and 'Origin' not in self.headers and len(scoped) == 1 and self.app.owner_fetch is not None
                    and self.app.owner_fetch.accepts_token(scoped[0])):
                return True
            self.respond(403, dict(code='session_required'))
            return False
        if len(direct) == 1 and not passes and direct[0].isascii() and secrets.compare_digest(direct[0], self.app.token):
            return True
        if (not direct and len(passes) == 1 and self._browser_request()
                and re.fullmatch(r'[0-9a-f]{32}\.[0-9a-f]{64}', passes[0])
                and secrets.compare_digest(passes[0], self._browser_pass(passes[0][:32]))):
            if (speak := getattr(self.app, '_speak', None)) is not None:
                speak(passes[0][:32], self.headers.get('X-Workbench-Language'))
            return True
        self.respond(403, dict(error='Обновите страницу приложения.', code='session_required'))
        return False

    def do_HEAD(self):
        """Public launch identity for a second local instance. Grants no access."""
        if not self.allowed(auth=False):
            return
        gate = getattr(self.server, 'gate', None)
        if gate is not None and not gate.ready.wait(IDENTITY):
            # An updated version is there when all of it is there. Until then the old one hears nothing, as before.
            self.close_connection = True
            return
        instance = getattr(self.server, 'gui_instance', None)
        if self.path == '/' and instance:
            self.send_response(200)
            self.send_header('X-Workbench-Instance', instance)
            word = getattr(getattr(self.app, 'version_notice', None), 'word', lambda: None)()
            if word:                            # The old program waits for exactly this, see desktop/updates/self_update.py.
                self.send_header('X-Workbench-Version', PRODUCT_VERSION)
                self.send_header('X-Workbench-Update', word)
        else:
            self.send_response(404)
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()

    def query_body(self, query):
        """Query parameters as a payload, for the reads that take options.

        Every value is a list because `parse_qs` says so; the first one is the
        only one a single-valued option can have, and a repeated one is the
        caller's mistake rather than something to guess at.
        """
        body = {}
        for name, values in (query or {}).items():
            if not isinstance(values, (list, tuple)) or not values:
                continue
            text = values[0]
            if text in ('true', 'false'):
                body[name] = text == 'true'
            elif text.lstrip('-').isdigit():
                body[name] = int(text)
            else:
                body[name] = text
        return body

    def discard_body(self):
        """Read an unused request body, or close the connection if it cannot be read.

        Answering before the body is read leaves it in the socket: on a kept-alive
        connection it would be parsed as the next request, and on Windows closing
        a socket with unread data resets it, so the client sees a connection
        abort instead of the refusal.
        """
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            length = -1
        if 0 < length <= MAX_BODY:
            self.rfile.read(length)
        elif length != 0:
            self.close_connection = True
