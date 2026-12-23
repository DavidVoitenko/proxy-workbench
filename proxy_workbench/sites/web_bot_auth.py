"""Origin-pinned Web Bot Auth for bodyless HTTPS requests.

A deliberately narrow RFC 9421 profile of draft-ietf-webbotauth-httpsig-protocol-01.
No automatic directory discovery, key lookup over HTTP, redirects or client secrets.
"""
from __future__ import annotations

import base64
import heapq
import json
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from . import web_bot_keys as keys

DIRECTORY_PATH = '/.well-known/http-message-signatures-directory'
DIRECTORY_TYPE = 'application/http-message-signatures-directory+json'
LIFETIME = 60
_COMPONENTS = '("@method" "@target-uri" "signature-agent";key="pwb")'
_INPUT = re.compile(
    r'pwb=(' + re.escape(_COMPONENTS) +
    r';created=(0|[1-9][0-9]{0,11});expires=([1-9][0-9]{0,11});keyid="([A-Za-z0-9_-]{43})"'
    r';alg="ed25519";nonce="([A-Za-z0-9_-]{32})";tag="web-bot-auth")'
)
_SIGNATURE = re.compile(r'pwb=:([A-Za-z0-9+/]{86}==):')
_URI = re.compile(r"[A-Za-z0-9._~:/?&=+@!$'()*,-]+(?:%[0-9A-Fa-f]{2}[A-Za-z0-9._~:/?&=+@!$'()*,-]*)*")
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')


class AuthError(ValueError):
    """Fixed diagnostic codes. Do not copy request data into errors."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _parts(url):
    if (type(url) is not str or not 1 <= len(url) <= 8192 or not _URI.fullmatch(url)
            or not url.startswith('https://')):
        raise AuthError('invalid_https_url')
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise AuthError('invalid_https_url') from None
    host = parts.hostname or ''
    labels = host.split('.')
    if (len(host) > 253 or len(labels) < 2 or not labels[-1][:1].isalpha()
            or any(not _LABEL.fullmatch(label) for label in labels)
            or (port is not None and not 1 <= port <= 65535)
            or parts.netloc != host + (f':{port}' if port is not None else '')):
        raise AuthError('invalid_https_url')
    return parts


def _origin(origin):
    parts = _parts(origin)
    if parts.path not in ('', '/') or '?' in origin:
        raise AuthError('invalid_origin')
    return 'https://' + parts.netloc


def _agent(agent):
    parts = _parts(agent)
    if parts.path != DIRECTORY_PATH or '?' in agent:
        raise AuthError('invalid_agent_directory')
    return agent


def _target(method, url, origin):
    if type(method) is not str or method not in ('GET', 'HEAD'):
        raise AuthError('method_not_allowed')
    parts = _parts(url)
    if 'https://' + parts.netloc != origin:
        raise AuthError('origin_mismatch')
    if not parts.path.startswith('/') or url.endswith('?') or parts.path.startswith('//'):
        raise AuthError('invalid_target_uri')
    # The signing point is after URL preparation. Never decode, reorder or
    # reconstruct the path or the query here.
    return url


def _base(method, url, agent, params):
    return '\n'.join((f'"@method": {method}', f'"@target-uri": {url}',
                      f'"signature-agent";key="pwb": "{agent}"',
                      f'"@signature-params": {params}')).encode('ascii')


def _clock(clock):
    now = clock()
    if type(now) not in (int, float) or not 0 <= now < 253402300800 - LIFETIME:
        raise AuthError('invalid_clock')
    return int(now)


class Signer:
    """Sign for exactly one HTTPS origin. A new nonce is generated for each request."""

    def __init__(self, private, *, agent, origin, clock=time.time):
        if not isinstance(private, Ed25519PrivateKey):
            raise AuthError('invalid_key')
        self._agent, self._origin = _agent(agent), _origin(origin)
        self._key = private
        self._id = keys.thumbprint(private.public_key())
        self._clock = clock

    def headers(self, method, url):
        target = _target(method, url, self._origin)
        now = _clock(self._clock)
        nonce = secrets.token_urlsafe(24)
        params = (f'{_COMPONENTS};created={now};expires={now + LIFETIME};keyid="{self._id}"'
                  f';alg="ed25519";nonce="{nonce}";tag="web-bot-auth"')
        sig = self._key.sign(_base(method, target, self._agent, params))
        return {'Signature-Agent': f'pwb="{self._agent}"',
                'Signature-Input': f'pwb={params}',
                'Signature': 'pwb=:' + base64.b64encode(sig).decode('ascii') + ':'}


def _fields(headers, authority):
    try:
        pairs = (headers.multi_items() if hasattr(headers, 'multi_items') else
                 headers.items() if hasattr(headers, 'items') else iter(headers))
        values = {}
        for name, value in pairs:
            if type(name) is not str or type(value) is not str:
                raise AuthError('invalid_header')
            key = name.lower()
            if key not in ('signature', 'signature-agent', 'signature-input', 'host', 'transfer-encoding',
                           'content-length', 'authorization', 'proxy-authorization', 'cookie', 'cookie2'):
                continue
            if key in values or len(value) > 1024:
                raise AuthError('invalid_header')
            values[key] = value
    except (TypeError, ValueError):
        raise AuthError('invalid_header') from None
    if (values.pop('host', authority).lower() != authority or values.pop('content-length', '0') != '0'
            or values.keys() != {'signature', 'signature-agent', 'signature-input'}):
        raise AuthError('invalid_header')
    return values


class Verifier:
    """Validate this profile with an independently pinned directory and in-memory replay window."""

    def __init__(self, document, *, agent, origin, clock=time.time, capacity=4096):
        self._agent, self._origin = _agent(agent), _origin(origin)
        if type(capacity) is not int or not 1 <= capacity <= 100000:
            raise AuthError('invalid_capacity')
        if type(document) is not dict or type(document.get('keys')) is not list or not 1 <= len(document['keys']) <= 16:
            raise AuthError('invalid_directory')
        try:
            self._keys = {entry['kid']: keys.lookup(document, entry['kid']) for entry in document['keys']}
        except (keys.KeyErrorWBA, TypeError, KeyError):
            raise AuthError('invalid_directory') from None
        self._clock, self._capacity = clock, capacity
        self._lock = threading.Lock()
        self._seen, self._expiry, self._last = set(), [], 0

    def verify(self, method, url, headers, *, body=b''):
        """Return the public key ID or raise AuthError. The caller supplies the actual request."""
        if type(body) is not bytes or body:
            raise AuthError('body_not_allowed')
        target = _target(method, url, self._origin)
        values = _fields(headers, self._origin.removeprefix('https://'))
        if values['signature-agent'] != f'pwb="{self._agent}"':
            raise AuthError('agent_mismatch')
        parsed = _INPUT.fullmatch(values['signature-input'])
        signature = _SIGNATURE.fullmatch(values['signature'])
        if not parsed or not signature:
            raise AuthError('invalid_signature_fields')
        params, created, expires, keyid, nonce = parsed.groups()
        start, end = int(created), int(expires)
        if not 0 < end - start <= LIFETIME:
            raise AuthError('invalid_lifetime')
        public = self._keys.get(keyid)
        if public is None:
            raise AuthError('unknown_key')
        raw = base64.b64decode(signature[1], validate=True)
        if base64.b64encode(raw).decode('ascii') != signature[1]:
            raise AuthError('invalid_signature_fields')
        try:
            public.verify(raw, _base(method, target, self._agent, params))
        except InvalidSignature:
            raise AuthError('invalid_signature') from None
        with self._lock:
            now = _clock(self._clock)
            if now < self._last:
                raise AuthError('clock_rollback')
            if not start <= now < end:
                raise AuthError('outside_signature_window')
            self._last = now
            while self._expiry and self._expiry[0][0] <= now:
                self._seen.discard(heapq.heappop(self._expiry)[1])
            token = keyid, nonce
            if token in self._seen:
                raise AuthError('replayed_signature')
            if len(self._seen) >= self._capacity:
                raise AuthError('replay_window_full')
            self._seen.add(token)
            heapq.heappush(self._expiry, (end, token))
        return keyid


def _parser():
    import argparse

    class Parser(argparse.ArgumentParser):
        def error(self, message):
            raise AuthError('invalid_arguments')

    parser = Parser(prog='proxy-workbench web-bot-auth', allow_abbrev=False,
                    description='Create keys and test agent signatures for a service you control. Only check sends a request.')
    commands = parser.add_subparsers(dest='command', required=True)
    for action, description in (
        ('init', 'Create a new private Ed25519 key. Print only its public directory.'),
        ('public', 'Print a public JWKS for one or more local keys.'),
        ('sign', 'Print short-lived signature headers for an exact prepared URL. No request is sent.'),
        ('verify', 'Check a captured signature against a trusted local directory.'),
        ('check', 'Send one signed request to your own service through a local gateway and show its status.'),
        ('self-test', 'Run a synthetic signature, modification and replay check in memory.'),
    ):
        sub = commands.add_parser(action, help=description, allow_abbrev=False)
        if action in ('init', 'public', 'sign', 'check'):
            sub.add_argument('--key', action='append' if action == 'public' else 'store', required=True,
                             help='Private key file in an owner-controlled folder')
        if action in ('sign', 'verify', 'check'):
            sub.add_argument('--agent', required=True, help='Exact HTTPS URL of the public directory')
            sub.add_argument('--origin', required=True, help='Single trusted destination origin')
            sub.add_argument('--url', required=True, help='Final HTTPS URL including the exact path and query')
            sub.add_argument('--method', choices=('GET', 'HEAD'), default='GET')
        if action == 'check':
            sub.add_argument('--port', type=int, required=True, help='Local passwordless or authenticated gateway port')
            sub.add_argument('--confirm-owner', required=True, help='Exact name of the destination domain you operate')
        if action == 'verify':
            sub.add_argument('--directory', required=True, help='Independently trusted local JWKS')
            sub.add_argument('--headers', default='-', help='Local JSON header object, or - for stdin')
    return parser


def _read_json(path, *, stdin=False):
    import sys
    from . import integrity
    from proxy_workbench.base import route_policy

    limit = 32768
    raw = sys.stdin.buffer.read(limit + 1) if stdin and path == '-' else integrity._read_stable(path, limit)
    if len(raw) > limit:
        raise AuthError('invalid_input')
    def reject_constant(_):
        raise AuthError('invalid_input')
    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields, parse_constant=reject_constant)
    if type(doc) is not dict:
        raise AuthError('invalid_input')
    return doc


def _self_test():
    private = Ed25519PrivateKey.generate()
    scope = dict(agent='https://agent.example.test' + DIRECTORY_PATH, origin='https://service.example.test')
    url = scope['origin'] + '/health?version=1'
    headers = Signer(private, **scope).headers('GET', url)
    verifier = Verifier(keys.directory(private), **scope)
    verifier.verify('GET', url, headers)
    for target, reason in ((url + '0', 'invalid_signature'), (url, 'replayed_signature')):
        try:
            verifier.verify('GET', target, headers)
        except AuthError as exc:
            if exc.code == reason:
                continue
        raise AuthError('self_test_failed')
    return dict(ok=True, modified_request_rejected=True, replay_rejected=True)


def _check(args, signer):
    import httpx
    from . import browser_check
    from proxy_workbench.gateway import client_adapters as clients
    try:
        # Validate before performing even the local gateway status request.
        _target(args.method, args.url, _origin(args.origin))
        domain = browser_check.normalize_domain(_parts(args.url).hostname)
        browser_check.validate_ownership(domain, args.confirm_owner)
    except browser_check.BrowserCheckError as exc:
        raise AuthError(exc.code) from None
    try:
        with clients.httpx_client(port=args.port, signer=signer) as client:
            with client.stream(args.method, args.url, timeout=8) as response:
                return dict(http_status=response.status_code, signature_sent=True,
                            verification_confirmed=False, redirected=False)
    except clients.GatewayError as exc:
        raise AuthError('gateway_' + exc.code) from None
    except (httpx.HTTPError, OSError):
        raise AuthError('request_failed') from None


def main(argv=None):
    import sys
    try:
        args = _parser().parse_args(argv)
        if args.command == 'init':
            result = keys.directory(keys.generate(args.key))
        elif args.command == 'public':
            if not 1 <= len(args.key) <= 16:
                raise AuthError('invalid_directory')
            result = {'keys': [keys.directory(keys.load(name))['keys'][0] for name in args.key]}
            keys.lookup(result, result['keys'][0]['kid'])
        elif args.command == 'self-test':
            result = _self_test()
        elif args.command in ('sign', 'check'):
            signer = Signer(keys.load(args.key), agent=args.agent, origin=args.origin)
            result = _check(args, signer) if args.command == 'check' else signer.headers(args.method, args.url)
        else:
            verifier = Verifier(_read_json(args.directory), agent=args.agent, origin=args.origin)
            kid = verifier.verify(args.method, args.url, _read_json(args.headers, stdin=True))
            result = dict(ok=True, keyid=kid, scope='single_message')
        print(json.dumps(result, sort_keys=True, allow_nan=False))
        return 1 if args.command == 'check' and not 200 <= result['http_status'] < 300 else 0
    except (AuthError, keys.KeyErrorWBA) as exc:
        code = exc.code
    except (OSError, ValueError, RecursionError, OverflowError):
        code = 'invalid_input'
    print(json.dumps({'error': code}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
