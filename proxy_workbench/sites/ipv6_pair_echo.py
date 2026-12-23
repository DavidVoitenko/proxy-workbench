"""Run a temporary peer-family diagnostic on two explicit addresses and one port."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack, suppress
from http.server import BaseHTTPRequestHandler
import ipaddress
import json
import select
import socket
import sys
import time

from proxy_workbench.proxies.own import check_ipv6 as personal_check_ipv6
from . import reference_store
from proxy_workbench.vpn import observe as vpn_observe
from .reference_store import ReferenceError


_PATH = '/peer-family'
_WORKERS = 4


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _reply(self, status, body=b''):
        self.close_connection = True
        self.send_response_only(status)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        if body:
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None):
        self._reply(code)  # Never reflect malformed input.

    def do_GET(self):
        if self.path != _PATH or self.requestline.split()[1] != _PATH:
            return self._reply(404)
        if (self.request_version not in ('HTTP/1.0', 'HTTP/1.1') or self.headers.defects
                or len(self.headers.get_all('Host', [])) != 1
                or any(k in self.headers for k in ('Content-Length', 'Transfer-Encoding', 'Expect'))):
            return self._reply(400)
        peer = ipaddress.ip_address(self.connection.getpeername()[0])
        if peer.version == 6 and peer.ipv4_mapped is not None:
            peer = peer.ipv4_mapped
        self._reply(200, personal_check_ipv6.PEER_FAMILY[peer.version])


def _handle(raw, peer, tls, deadline):
    with raw, suppress(OSError):
        timeout = min(5, deadline - time.monotonic())
        if timeout <= 0:
            return
        if tls:
            vpn_observe._handle_client(tls, _Handler, raw, peer, timeout)
        else:
            raw.settimeout(timeout)
            with vpn_observe._deadline(raw, timeout):
                _Handler(raw, peer, None)


def _settings(args):
    if not (0 <= args.port <= 65535 and 1 <= args.seconds <= 900):
        raise ReferenceError('invalid_arguments')
    try:
        hosts = ipaddress.IPv4Address(args.ipv4), ipaddress.IPv6Address(args.ipv6)
    except ValueError:
        raise ReferenceError('invalid_bind') from None
    if ('%' in args.ipv6 or hosts[1].ipv4_mapped or any(ip.is_unspecified or ip.is_multicast for ip in hosts)
            or hosts[0].is_loopback != hosts[1].is_loopback):
        raise ReferenceError('invalid_bind')
    if args.confirm_owned is not None or not hosts[0].is_loopback:
        if args.confirm_owned != [args.ipv4, args.ipv6]:
            raise ReferenceError('confirmation_mismatch')
    if args.cert is None and args.key is None and hosts[0].is_loopback:
        return hosts, None
    if not args.cert or not args.key:
        raise ReferenceError('tls_required')
    try:
        return hosts, vpn_observe._server_context(args.cert, args.key)
    except (OSError, ValueError):
        raise ReferenceError('invalid_tls_files') from None


def _serve(args):
    hosts, tls = _settings(args)
    port = args.port
    with ThreadPoolExecutor(max_workers=_WORKERS) as pool, ExitStack() as stack:
        listeners = []
        for address, family in zip(hosts, (socket.AF_INET, socket.AF_INET6)):
            listener = socket.create_server((str(address), port), family=family, backlog=_WORKERS)
            stack.enter_context(listener)
            listener.setblocking(False)
            listeners.append(listener)
            port = listener.getsockname()[1]
        deadline = time.monotonic() + args.seconds
        print(json.dumps(dict(status='listening', scheme='https' if tls else 'http', port=port,
                              path=_PATH, seconds=args.seconds)), flush=True)
        active = set()
        for _ in range(64):
            if len(active) >= _WORKERS:
                _, active = wait(active, timeout=max(0, deadline - time.monotonic()), return_when=FIRST_COMPLETED)
            ready, _, _ = select.select(listeners, [], [], max(0, deadline - time.monotonic()))
            if not ready or time.monotonic() >= deadline:
                return
            with suppress(BlockingIOError):
                raw, peer = ready[0].accept()
                active.add(pool.submit(_handle, raw, peer, tls, deadline))


def main(argv):
    parser = reference_store._Parser(prog='proxy-workbench ipv6-pair serve-echo', description=__doc__,
                                     allow_abbrev=False, epilog='HTTP is loopback-only. Stops after 64 connections.')
    parser.add_argument('--ipv4', default='127.0.0.1', help='Local IPv4 bind address (default 127.0.0.1)')
    parser.add_argument('--ipv6', default='::1', help='Local IPv6 bind address (default ::1)')
    parser.add_argument('--confirm-owned', nargs=2, metavar=('IP4', 'IP6'),
                        help='Repeat both addresses you control for a non-loopback listener')
    parser.add_argument('--port', type=int, default=8443, help='Shared listener port (default 8443, 0 to allocate)')
    parser.add_argument('--seconds', type=int, default=300, help='Maximum listening time (1–900, default 300)')
    parser.add_argument('--cert', help='PEM certificate chain for your target domain')
    parser.add_argument('--key', help='Private PEM key file for the chain, owner-only')
    try:
        _serve(parser.parse_args(argv))
    except (ValueError, OSError) as exc:
        code = str(exc) if isinstance(exc, ReferenceError) else 'listener_unavailable'
        print(json.dumps(dict(error=code)), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0
