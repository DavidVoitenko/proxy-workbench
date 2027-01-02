"""Legacy read routes and the shared HTTP handler for legacy and /v1 requests."""
from __future__ import annotations

import hmac
import json
import random
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

from . import v1 as apiv1
from .v1_http import bad_framing
from proxy_workbench.proxies.export import formats
from proxy_workbench.proxies.checks import engine as proxytool
from .collections import _close
from .service import is_loopback
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from proxy_workbench.base.i18n import tr


ENDPOINTS = {
    '/proxies': 'working proxies, best first; filters: protocol, country, max_latency, min_mbps, anonymity, hosting, limit, format',
    '/random': 'random working proxies (limit, default 1); same filters',
    '/pac': 'proxy auto-config for browsers with the best matching proxies; same filters',
    '/clash': 'Clash / Mihomo config with the best matching proxies; same filters',
    '/singbox': 'sing-box config with the best matching proxies; same filters',
    '/status': 'summary of the latest export',
    '/sources': 'read-only source catalog; filters: q, set, category, protocol, format, access, state, limit, offset',
    '/sources/{id}': 'one source with research evidence, runtime history and cache',
    '/source-sets': 'available source sets and the saved selection',
    '/v1': 'versioned control API; needs an API key (read.status is enough for reads)',
}


class LegacyKeyStore(apiv1.KeyStore):
    """The ``--api-token`` secret as a read-only principal, and nothing more.

    It is deliberately *not* registered as an API key: it keeps exactly the
    permissions it had in 2.x (``read.*``), it is never upgraded to admin, and
    the pipeline marks every use as a deprecated compatibility path.
    """

    REQUIRED = apiv1.KeyStore.REQUIRED

    def __init__(self, token, manager=None, manager_store=None):
        self.token = token
        self.manager = manager
        self.store = manager_store or (apiv1.ApiKeyStore(manager) if manager is not None else None)

    def verify(self, secret):
        if self.token and hmac.compare_digest(str(secret).encode(), str(self.token).encode()):
            return apiv1.Principal(key_id='legacy-read-token', kind='legacy',
                                   permissions=frozenset(apiv1.LEGACY_READ_PERMISSIONS))
        if self.store is not None:
            return self.store.verify(secret)
        return None

    def _delegate(self, name, *args, **kwargs):
        if self.store is None:
            raise apiv1.ApiError('E_AUTH_PERMISSION', status=403,
                                 details={'reason': 'no key manager is attached'},
                                 action=tr('выдайте ключ через локальный bootstrap',
                                           'issue a key through the local bootstrap'))
        return getattr(self.store, name)(*args, **kwargs)

    def list_keys(self, principal, limit=None, **kwargs):
        return self._delegate('list_keys', principal, limit, **kwargs)

    def get_key(self, principal, key_id):
        return self._delegate('get_key', principal, key_id)

    def create_key(self, principal, spec):
        return self._delegate('create_key', principal, spec)

    def update_key(self, principal, key_id, patch):
        return self._delegate('update_key', principal, key_id, patch)

    def rotate_key(self, principal, key_id, grace_s=0.0, **kwargs):
        return self._delegate('rotate_key', principal, key_id, grace_s, **kwargs)

    def revoke_key(self, principal, key_id, **kwargs):
        return self._delegate('revoke_key', principal, key_id, **kwargs)

    def disable_key(self, principal, key_id, **kwargs):
        return self._delegate('disable_key', principal, key_id, **kwargs)

    def enable_key(self, principal, key_id, **kwargs):
        return self._delegate('enable_key', principal, key_id, **kwargs)

    def delete_key(self, principal, key_id, **kwargs):
        return self._delegate('delete_key', principal, key_id)

    def read_audit(self, principal, **filters):
        return self._delegate('read_audit', principal, **filters)

    def audit(self, record):
        if self.store is not None:
            return self.store.audit(record)
        return None


#: A bind on every interface.  The address itself is never what a client dials.
WILDCARD_HOSTS = ('0.0.0.0', '::', '')


def accepted_host_names(host):
    """The ``Host`` names ``/v1`` answers for a server bound to ``host``.

    A loopback bind is reached as ``localhost`` as often as by its number, and
    a network bind (``serve --host 0.0.0.0 --api-token ...``) is reached by the
    machine's own name and addresses -- before this, the wildcard bind only
    accepted ``Host: 0.0.0.0``, which no client sends.  Every other name is
    still refused, which is what keeps DNS rebinding out.  Nothing here
    resolves a name: the addresses come from the local routing table.
    """
    names = [str(host or '').strip('[]'), *apiv1.LOOPBACK_HOSTS]
    if not is_loopback(str(host or '')):
        import socket
        try:
            hostname = socket.gethostname().strip().rstrip('.')
        except OSError:
            hostname = ''
        if hostname:
            short = hostname.split('.')[0]
            names += [hostname, short, short + '.local']
        if str(host or '').strip('[]') in WILDCARD_HOSTS:
            from proxy_workbench.base.local_network import route_addresses
            names += list(route_addresses())
    return tuple(dict.fromkeys(name.lower() for name in names
                               if name and name not in WILDCARD_HOSTS))


def _status_body(status, available):
    """The legacy ``/status`` shape, extended with what the contract requires."""
    body = {
        'service': PRODUCT_NAME, 'version': PRODUCT_VERSION, 'available': available,
        'schema_version': status.get('schema_version'), 'generation': status.get('generation'),
        'profile': status.get('profile'), 'state': status.get('state'),
        'state_detail': status.get('state_detail'),
        'stop_reason': status.get('stop_reason'), 'scope': status.get('scope'),
        'scope_digest': status.get('scope_digest'),
        'collection_id': status.get('collection_id'),
        'profile_revision': status.get('profile_revision'),
        'network_id': status.get('network_id'),
        'scope_candidates': status.get('scope_candidates'), 'checked': status.get('checked'),
        'pending': status.get('pending'), 'passed': status.get('passed'),
        'query': status.get('query'), 'quick': status.get('quick'),
        'candidates': status.get('candidates'), 'generated_at': status.get('generated_at'),
        'max_age_seconds': status.get('max_age_seconds'),
        'valid_until': status.get('valid_until'), 'expires_at': status.get('expires_at'),
        'stale': status.get('stale', False), 'complete': status.get('complete'),
        'sort': status.get('sort'), 'reputation': status.get('reputation'),
        'reader_state': status.get('reader_state'),
        'reader_detail': status.get('reader_detail'),
        'anonymity': status.get('anonymity'), 'source_quality': status.get('source_quality'),
        'source_health_basis': status.get('source_health_basis'),
        'breakdown': status.get('breakdown'),
        'selection_requested': status.get('selection_requested', 0),
        'selection_exported': status.get('selection_exported', 0),
        'selection_missing': status.get('selection_missing', []),
        'targets': status.get('targets', []), 'endpoints': ENDPOINTS,
    }
    return body


def legacy_handler(data, host, token, service, exports, control):
    """Build the combined handler for one server and its shared publication."""
    class Handler(BaseHTTPRequestHandler):
        server_version = f'{PRODUCT_NAME}/{PRODUCT_VERSION}'
        sys_version = ''

        def log_message(self, *args):
            pass

        def send(self, status, body, content_type='application/json; charset=utf-8', headers=()):
            data = body if isinstance(body, bytes) else body.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            lower_names = {name.lower() for name, _ in headers}
            if ('access-control-allow-origin' not in lower_names
                    and 'cross-origin-resource-policy' not in lower_names):
                self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        def send_json(self, status, value, headers=()):
            self.send(status, json.dumps(value, ensure_ascii=False, indent=1) + '\n', headers=headers)

        def authorized(self, query):
            """The legacy token check, plus the deprecation notice for ``?token=``."""
            if not token:
                return True, ()
            supplied = self.headers.get('Authorization', '').removeprefix('Bearer ').strip()
            query_token = (parse_qs(query).get('token') or [''])[-1]
            notice = ()
            if not supplied and query_token:
                supplied = query_token
                notice = (('Deprecation', 'true'),
                          ('Warning', '299 - "a token in the query string is deprecated; '
                                      'send Authorization: Bearer instead"'))
            return hmac.compare_digest(supplied.encode(), token.encode()), notice

        def trusted_host(self):
            # Blocks DNS rebinding when the API is only meant for this computer.
            hosts = self.headers.get_all('Host') or []
            if len(hosts) > 1:
                return False
            if token or not is_loopback(host):
                return True
            if len(hosts) != 1:
                return False
            return apiv1.is_loopback_host(hosts[0])

        def trusted_origin(self):
            origins = self.headers.get_all('Origin') or []
            if not origins:
                return True
            if len(origins) > 1:
                return False
            origin = origins[0].strip()
            if origin in (control.config.allowed_origins or ()):
                return True
            scheme = 'https' if control.config.tls_cert else 'http'
            raw_host = (self.headers.get('Host') or '').strip()
            return bool(raw_host) and origin.lower() == f'{scheme}://{raw_host.lower()}'

        def do_HEAD(self):
            self.do_GET()

        def do_POST(self):
            self.do_GET()

        def do_PATCH(self):
            self.do_GET()

        def do_DELETE(self):
            self.do_GET()

        def do_PUT(self):
            self.do_GET()

        def do_OPTIONS(self):
            self.do_GET()

        def discard_legacy_body(self):
            """Consume bounded request bytes before a legacy refusal closes TCP.

            Closing a Windows socket with unread data can reset it before the
            client receives the intended HTTP response.
            """
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                return False
            if length < 0 or length > control.config.max_body_bytes:
                return False
            if not length:
                return True
            timeout = self.connection.gettimeout()
            try:
                self.connection.settimeout(2.0)
                return len(self.rfile.read(length)) == length
            except OSError:
                return False
            finally:
                self.connection.settimeout(timeout)

        def _control(self):
            if message := bad_framing(self.headers):
                self.close_connection = True
                return self.send_json(400, {'error': {
                    'code': 'E_VALIDATION_SCHEMA', 'message': message}})
            url = urlsplit(self.path)
            try:
                length = max(0, int(self.headers.get('Content-Length') or 0))
            except ValueError:
                # A malformed length used to raise out of the handler and drop
                # the connection with no answer at all.
                self.close_connection = True
                return self.send_json(400, {'error': {
                    'code': 'E_VALIDATION_SCHEMA',
                    'message': 'the Content-Length header is not a number'}})
            capped = min(length, control.config.max_body_bytes + 1)
            if capped and (blocked := control.blocked_upload(self)):
                self.close_connection = True
                return self.send(blocked.status, blocked.body, blocked.content_type, tuple(blocked.headers))
            body = self.rfile.read(capped) if capped else b''
            if length > capped:
                self.close_connection = True
            response = control.handle(apiv1.Request(
                method=self.command, path=url.path, query=url.query,
                headers=dict(self.headers.items()), body=body,
                client_host=self.client_address[0],
                wait_cancelled=lambda delay: self.server.wait_cancelled(self.connection, delay)))
            if response.stream is None:
                return self.send(response.status, response.body, response.content_type,
                                 tuple(response.headers))
            try:
                self._send_stream(response)
            except OSError:
                pass  # the subscriber went away
            finally:
                response.stream.close()

        def _send_stream(self, response):
            # An event stream has no length known in advance.  It used to be
            # sent with ``Content-Length: 0`` and its frames written as ``str``,
            # so the client read an empty body and the thread died on the
            # first frame.  This handler speaks HTTP/1.0: the body is the
            # frames, and the end of the stream is the end of the connection.
            self.close_connection = True
            self.send_response(response.status)
            self.send_header('Content-Type', response.content_type)
            self.send_header('X-Content-Type-Options', 'nosniff')
            lower_names = {name.lower() for name, _ in response.headers}
            if ('access-control-allow-origin' not in lower_names
                    and 'cross-origin-resource-policy' not in lower_names):
                self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            for name, value in response.headers:
                self.send_header(name, value)
            if not any(name.lower() == 'cache-control' for name, _ in response.headers):
                self.send_header('Cache-Control', 'no-store')
            self.send_header('Connection', 'close')
            self.end_headers()
            if self.command == 'HEAD':
                return
            for frame in response.stream:
                self.wfile.write(frame.encode('utf-8') if isinstance(frame, str) else frame)
                self.wfile.flush()

        def do_GET(self):
            from .server import _copy_result, parse_query, select
            url = urlsplit(self.path)
            if url.path.startswith(apiv1.API_PREFIX):
                return self._control()
            if not self.trusted_host():
                return self.send_json(403, {'error': 'host not allowed'})
            if not self.trusted_origin():
                return self.send_json(403, {'error': 'origin not allowed'})
            peer = self.client_address[0]
            with control.auth_backoff.verification(peer):
                retry = control.auth_backoff.retry_after(peer)
                if not retry:
                    allowed, notice = self.authorized(url.query)
                    if not allowed:
                        control.auth_backoff.failed(peer)
            if retry:
                self.close_connection = True
                return self.send_json(429, {'error': 'too many failed sign-in attempts'},
                                      headers=(('Retry-After', str(retry)),))
            if not allowed:
                return self.send_json(401, {'error': 'missing or wrong token'}, headers=notice)
            if self.command not in ('GET', 'HEAD'):
                # Every legacy path is a read.  Only the source paths used to
                # say so; ``POST /proxies`` or ``DELETE /status`` answered 200
                # with the data, as if the method had meant something.
                self.discard_legacy_body()
                return self.send_json(405, {'error': 'read-only endpoint'},
                                      headers=(('Allow', 'GET, HEAD'), *notice))
            if url.path == '/source-sets' or url.path == '/sources' or url.path.startswith('/sources/'):
                from proxy_workbench.proxies.sources import management as source_management
                source_id = url.path.removeprefix('/sources/') if url.path.startswith('/sources/') else None
                if source_id is not None and (not source_id or '/' in source_id):
                    return self.send_json(404, {'error': 'source not found'})
                db = service.connection()
                try:
                    catalog = proxytool.sources_catalog(data)
                    settings = service._catalog_settings()
                    if url.path == '/source-sets':
                        body = {'sets': source_management.sets_view(catalog, settings)}
                    else:
                        runtime = source_management.runtime_snapshot(
                            db, now=service.clock(), source_ids=[source_id] if source_id else None)
                        body = (source_management.detail_view(
                            catalog, settings, source_id, runtime, db=db, now=service.clock()) if source_id else
                            source_management.build_view(catalog, settings, runtime, query=url.query,
                                                         db=db, now=service.clock()))
                    if body is None:
                        return self.send_json(404, {'error': 'source not found'})
                    return self.send_json(200, body, headers=notice)
                except (ValueError, OSError) as exc:
                    return self.send_json(400, {'error': str(exc)})
                finally:
                    _close(db)
            view, now = exports._timed_view()
            rows, status = view.fresh, view.status
            if url.path in ('/', '/status'):
                return self.send_json(200, _status_body(status, len(rows)), headers=notice)
            if url.path not in ('/proxies', '/random', '/pac', '/clash', '/singbox'):
                return self.send_json(404, {'error': 'not found', 'endpoints': ENDPOINTS})
            try:
                query = parse_query(url.query)
            except ValueError as exc:
                return self.send_json(400, {'error': str(exc)})
            # The reader has already decided freshness for this instant.
            # Never include non-admitted rows in client configurations.
            if query['freshness'] not in ('fresh', 'all'):
                selected = ()
            else:
                selected = view.by_country(rows, query['countries'])
                if (query['protocol'] != 'all' or query['max_latency'] or query['min_mbps']
                        or query['hosting'] or query['anonymity'] != 'any'):
                    selected = select(selected, dict(query, countries=(), freshness='all'),
                                      limit=query['limit'] if url.path == '/proxies' else None)
            if url.path == '/pac':
                return self.send(200, formats.pac(row['proxy'] for row in selected),
                                 'application/x-ns-proxy-autoconfig', notice)
            if url.path == '/clash':
                selected = list(selected)
                if selected and formats.without_clash(selected) == len(selected):
                    # Such a file would block everything in Clash.
                    return self.send_json(409, {'error': 'Clash knows HTTP and SOCKS5 proxies only, and none of the '
                                                         'matching ones is of this kind.', 'code': 'clash_unsupported'},
                                          headers=notice)
                return self.send(200, formats.clash(selected), 'text/yaml; charset=utf-8', notice)
            if url.path == '/singbox':
                return self.send(200, formats.singbox(selected), 'application/json; charset=utf-8', notice)
            if url.path == '/random':
                selected = random.sample(selected, min(len(selected), query['limit'] or 1))
            elif query['limit']:
                selected = selected[:query['limit']]
            from proxy_workbench.proxies.export import programs
            if query['format'] in programs.PROGRAM_FORMAT_KEYS:
                res = programs.render_program(query['format'], selected)
                return self.send(200, res.content, res.content_type,
                                 (*notice, ('X-Export-Included', str(res.included)),
                                  ('X-Export-Skipped', str(res.skipped))))
            if url.path == '/random' and not selected:
                return self.send_json(404, {'error': 'no proxy matches these filters', 'available': len(rows)})
            if query['format'] == 'txt':
                return self.send(200, ''.join(row['proxy'] + '\n' for row in selected),
                                 'text/plain; charset=utf-8', notice)
            if query['format'] == 'hostport':
                return self.send(200, ''.join(f"{row['proxy'].partition('://')[2]}\n" for row in selected),
                                 'text/plain; charset=utf-8', notice)
            body = {'count': len(selected), 'generated_at': status.get('generated_at'),
                    'generation': status.get('generation'), 'state': status.get('state'),
                    'state_detail': status.get('state_detail'),
                    'valid_until': status.get('valid_until'), 'expires_at': status.get('expires_at'),
                    'stale': status.get('stale', False), 'proxies': [_copy_result(row, now) for row in selected]}
            return self.send_json(200, body, headers=notice)

    return Handler
