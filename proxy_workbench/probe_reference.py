"""Self-hosted reference service and its matching target and capability profiles."""
from __future__ import annotations

import json
import time
from urllib.parse import parse_qs, urlsplit

from .probe_targets import TargetProfile
from .probe_capabilities import CapabilitySpec


REFERENCE_PROBE_MAX_BYTES = 8 * 1024 * 1024
_REFERENCE_CHUNK = 64 * 1024
_REFERENCE_HOLD_MAX_S = 30.0


def _reference_targets(base_url: str) -> tuple[dict, ...]:
    """Target profiles pointing at a running reference probe."""
    return (
        {'id': 'reference-health', 'name': 'Reference probe: health', 'kind': 'custom',
         'url': f'{base_url}/health', 'statuses': [200], 'content_type': 'application/json',
         'min_body_bytes': 2, 'max_body_bytes': 65_536,
         'json_assertions': [{'path': 'status', 'op': 'equals', 'value': 'ok'},
                             {'path': 'service', 'op': 'type', 'value': 'string'}]},
        {'id': 'reference-echo', 'name': 'Reference probe: judge echo', 'kind': 'custom',
         'url': f'{base_url}/echo', 'statuses': [200], 'content_type': 'application/json',
         'min_body_bytes': 2, 'max_body_bytes': 65_536,
         'json_assertions': [{'path': 'origin', 'op': 'exists'},
                             {'path': 'origin', 'op': 'type', 'value': 'string'}]},
    )


def reference_probe_targets(base_url: str) -> tuple[TargetProfile, ...]:
    from .probes import validate_target

    return tuple(validate_target(item) for item in _reference_targets(base_url.rstrip('/')))


def reference_probe_capabilities(base_url: str) -> tuple[CapabilitySpec, ...]:
    """The three bounded capabilities against a running reference probe.

    Every one of them is a local endpoint this module serves, with a budget
    small enough for a laptop, and a negative twin (``/ws-none``,
    ``/hold-flaky``, ``/manifest-empty.m3u8``) for the other side of the check.
    """
    from .probes import validate_capability

    base = base_url.rstrip('/')
    return (
        validate_capability({'kind': 'websocket', 'id': 'reference-ws', 'url': f'{base}/ws',
                             'budget': {'handshake_timeout_s': 3.0, 'ping_timeout_s': 3.0,
                                        'max_pings': 2, 'max_frame_bytes': 4096}}),
        validate_capability({'kind': 'duration', 'id': 'reference-hold', 'url': f'{base}/hold?seconds=2',
                             'budget': {'hold_s': 3.0, 'min_sustained_s': 1.5, 'min_bytes': 1}}),
        validate_capability({'kind': 'media', 'id': 'reference-media', 'url': f'{base}/manifest.m3u8',
                             'budget': {'manifest_max_bytes': 65_536, 'max_segments': 1,
                                        'segment_max_bytes': 131_072, 'min_segment_bytes': 16}}),
    )


# Negative twins: same kinds, deliberately broken endpoints, so the local
# scenarios can prove that each measurement really discriminates.
REFERENCE_PROBE_NEGATIVE = {
    'websocket_no_upgrade': '/ws-none',
    'websocket_no_pong': '/ws-silent',
    'duration_closed_early': '/hold-flaky',
    'media_no_manifest': '/manifest-empty.m3u8',
    'media_manifest_missing': '/manifest-missing.m3u8',
    'media_bad_segment': '/manifest-bad-segment.m3u8',
    'api_broken_json': '/api/broken',
    'judge_challenge': '/challenge',
    'speed_truncated': '/bytes/2048',
}


# --------------------------------------------------------------------------
# a minimal RFC 6455 endpoint, enough to prove an upgrade and a pong
# --------------------------------------------------------------------------

_WS_GUID = b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


def _ws_accept(key: str) -> str:
    import base64
    import hashlib
    digest = hashlib.sha1(key.encode('ascii') + _WS_GUID).digest()
    return base64.b64encode(digest).decode('ascii')


def _ws_frame(opcode: int, payload: bytes) -> bytes:
    """A server-to-client frame; unmasked, which is what RFC 6455 requires."""
    header = bytes([0x80 | opcode])
    size = len(payload)
    if size < 126:
        header += bytes([size])
    elif size < 65536:
        header += bytes([126]) + size.to_bytes(2, 'big')
    else:
        header += bytes([127]) + size.to_bytes(8, 'big')
    return header + payload


def _ws_read_frame(handle) -> tuple[int, bytes] | None:
    """One client frame, or None when the peer went away."""
    from .probes import REFERENCE_PROBE_MAX_BYTES

    def read_exact(count):
        data = b''
        while len(data) < count:
            part = handle.read(count - len(data))
            if not part:
                return None
            data += part
        return data

    head = read_exact(2)
    if head is None:
        return None
    opcode = head[0] & 0x0F
    masked = bool(head[1] & 0x80)
    size = head[1] & 0x7F
    if size == 126:
        raw = read_exact(2)
        if raw is None:
            return None
        size = int.from_bytes(raw, 'big')
    elif size == 127:
        raw = read_exact(8)
        if raw is None:
            return None
        size = int.from_bytes(raw, 'big')
    mask = read_exact(4) if masked else None
    if size > REFERENCE_PROBE_MAX_BYTES:
        return None
    payload = read_exact(size) if size else b''
    if payload is None:
        return None
    if mask:
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return opcode, payload


def _reference_handler_class(version: str):
    from http.server import BaseHTTPRequestHandler

    from .probes import REFERENCE_PROBE_MAX_BYTES, _REFERENCE_CHUNK, _REFERENCE_HOLD_MAX_S

    service = f'proxy-workbench-reference/{version}'

    class Handler(BaseHTTPRequestHandler):
        """A tiny local endpoint: health, an echo judge, bounded bytes, redirects."""

        protocol_version = 'HTTP/1.1'
        server_version = service
        sys_version = ''

        def log_message(self, *args):  # the reference probe must not spam the console
            return

        def _send(self, status, body=b'', content_type='application/json', extra=()):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            if body and self.command != 'HEAD':
                self.wfile.write(body)

        def do_HEAD(self):
            self._route(body=False)

        def do_GET(self):
            self._route(body=True)

        def _route(self, body):
            parsed = urlsplit(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            if path == '/health':
                payload = json.dumps({'service': service, 'status': 'ok',
                                      'reference_probe': {'version': version}})
                return self._send(200, payload.encode())
            if path == '/echo':
                origin = self.client_address[0] if self.client_address else ''
                payload = json.dumps({'service': service, 'origin': origin, 'path': path,
                                      'headers': {name: value for name, value in self.headers.items()}})
                return self._send(200, payload.encode())
            if path == '/challenge':
                # A judge answer that proves nothing: a JS challenge page.
                page = ('<html><head><title>Just a moment...</title></head><body>'
                        '<div id="cf-challenge">Checking your browser before accessing.</div>'
                        '</body></html>')
                return self._send(503, page.encode(), 'text/html; charset=utf-8')
            if path.startswith('/api/'):
                return self._route_api(path, query)
            if path.startswith('/ws'):
                return self._route_ws(path, query)
            if path.startswith('/hold'):
                return self._route_hold(query, body)
            if path.startswith('/manifest'):
                return self._route_manifest(path, query, body)
            if path.startswith('/segment/'):
                return self._route_segment(path, query, body)
            if path.startswith('/bytes/'):
                raw = path[len('/bytes/'):].replace('_', '')
                if not raw.isdigit():
                    return self._send(400, b'{"error":"size"}')
                size = min(int(raw), REFERENCE_PROBE_MAX_BYTES)
                # ``rate`` throttles the stream so a local scenario can have a
                # transfer window long enough for an honest number; without it
                # loopback finishes in milliseconds and the measurement says
                # ``insufficient``, which is the correct answer for a window
                # that short.
                try:
                    rate = int((query.get('rate') or ['0'])[0].replace('_', ''))
                except ValueError:
                    return self._send(400, b'{"error":"rate"}')
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Length', str(size))
                self.end_headers()
                if body:
                    block = b'0' * _REFERENCE_CHUNK
                    sent = 0
                    started = time.monotonic()
                    while sent < size:
                        if rate > 0:
                            due = started + sent / rate
                            delay = due - time.monotonic()
                            if delay > 0:
                                time.sleep(min(delay, 1.0))
                        piece = block[:min(_REFERENCE_CHUNK, size - sent)]
                        self.wfile.write(piece)
                        sent += len(piece)
                return None
            if path.startswith('/redirect/'):
                raw = path[len('/redirect/'):]
                if raw.isdigit() and int(raw) > 0:
                    return self._send(302, b'', 'text/plain', (('Location', f'/redirect/{int(raw) - 1}'),))
                return self._send(302, b'', 'text/plain', (('Location', '/health'),))
            return self._send(404, b'{"error":"not_found"}')

        # -- HTTP API assertions: one nested, typed JSON document -------------
        def _route_api(self, path, query):
            if path == '/api/broken':
                return self._send(200, b'{"status": "ok", ', 'application/json')
            if path == '/api/empty':
                return self._send(200, b'', 'application/json')
            document = {
                'service': service,
                'status': 'ok',
                'quota': {'requests_per_minute': 60, 'used': 12, 'exhausted': False},
                'regions': [{'code': 'eu', 'latency_ms': 12.5}, {'code': 'us', 'latency_ms': 41.0}],
                'limits': {'bandwidth_mbps': 100, 'slots': None},
                'build': 'reference',
            }
            if query.get('status') == ['degraded']:
                document['status'] = 'degraded'
                document['quota']['exhausted'] = True
            return self._send(200, json.dumps(document).encode(), 'application/json')

        # -- WebSocket: a real 101 upgrade, a real pong, or neither ------------
        def _route_ws(self, path, query):
            key = self.headers.get('Sec-WebSocket-Key')
            if path == '/ws-none' or not key or 'websocket' not in (self.headers.get('Upgrade') or '').lower():
                # Deliberately refuses to upgrade: a plain HTTP answer.
                return self._send(400, b'{"error":"expected_websocket_upgrade"}')
            silent = path == '/ws-silent'
            self.send_response(101, 'Switching Protocols')
            self.send_header('Upgrade', 'websocket')
            self.send_header('Connection', 'Upgrade')
            self.send_header('Sec-WebSocket-Accept', _ws_accept(key))
            protocol = self.headers.get('Sec-WebSocket-Protocol')
            if protocol:
                self.send_header('Sec-WebSocket-Protocol', protocol.split(',')[0].strip())
            self.end_headers()
            self.close_connection = True
            if silent:
                # Upgrades, then never answers a ping: proves that a handshake
                # alone must not be reported as a working socket.
                return None
            try:
                self.wfile.write(_ws_frame(0x1, json.dumps(
                    {'service': service, 'kind': 'reference-ws', 'origin': self.client_address[0]}
                ).encode()))
                self.wfile.flush()
                while True:
                    frame = _ws_read_frame(self.rfile)
                    if frame is None:
                        break
                    opcode, payload = frame
                    if opcode == 0x8:
                        self.wfile.write(_ws_frame(0x8, payload[:2]))
                        break
                    if opcode == 0x9:
                        self.wfile.write(_ws_frame(0xA, payload))
                    elif opcode == 0x1:
                        self.wfile.write(_ws_frame(0x1, payload))
                    self.wfile.flush()
            except OSError:
                pass
            return None

        # -- long-lived connection: holds the socket, or closes it early -------
        def _route_hold(self, query, body):
            try:
                seconds = float((query.get('seconds') or ['2'])[0])
            except ValueError:
                return self._send(400, b'{"error":"seconds"}')
            flaky = (query.get('flaky') or ['0'])[0] not in ('', '0')
            seconds = max(0.0, min(seconds, _REFERENCE_HOLD_MAX_S))
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if not body:
                return None
            deadline = time.monotonic() + seconds
            try:
                while time.monotonic() < deadline:
                    self.wfile.write(b'.' * 1024)
                    self.wfile.flush()
                    if flaky:
                        # Closes after the first burst: a real "short" answer.
                        return None
                    time.sleep(0.05)
            except OSError:
                pass
            return None

        # -- media: a manifest that names a segment, or one that does not -----
        def _route_manifest(self, path, query, body):
            if path == '/manifest-missing.m3u8':
                return self._send(404, b'not found', 'text/plain')
            if path == '/manifest-empty.m3u8':
                return self._send(200, b'#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:4\n',
                                  'application/vnd.apple.mpegurl')
            if path == '/manifest-bad-segment.m3u8':
                return self._send(200, ('#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:4\n'
                                        '#EXTINF:4.0,\n/no-such-segment/1\n#EXT-X-ENDLIST\n').encode(),
                                  'application/vnd.apple.mpegurl')
            try:
                count = max(1, min(int((query.get('segments') or ['2'])[0]), 5))
            except ValueError:
                return self._send(400, b'{"error":"segments"}')
            lines = ['#EXTM3U', '#EXT-X-VERSION:3', '#EXT-X-TARGETDURATION:4', '#EXT-X-MEDIA-SEQUENCE:0']
            for index in range(count):
                lines.append('#EXTINF:4.0,')
                lines.append(f'/segment/{index}?bytes=65536')
            lines.append('#EXT-X-ENDLIST')
            return self._send(200, ('\n'.join(lines) + '\n').encode(),
                              'application/vnd.apple.mpegurl')

        def _route_segment(self, path, query, body):
            raw = path[len('/segment/'):]
            if not raw.isdigit():
                return self._send(404, b'{"error":"no_such_segment"}')
            try:
                size = min(int((query.get('bytes') or ['65536'])[0]), REFERENCE_PROBE_MAX_BYTES)
            except ValueError:
                return self._send(400, b'{"error":"bytes"}')
            start = 0
            header = self.headers.get('Range')
            if header and header.startswith('bytes=') and '-' in header:
                head = header.split('=', 1)[1].split('-', 1)[0]
                if head.isdigit():
                    start = min(int(head), max(0, size - 1))
            length = max(0, size - start)
            status = 206 if header else 200
            self.send_response(status)
            self.send_header('Content-Type', 'video/mp4')
            self.send_header('Content-Length', str(length))
            if status == 206:
                self.send_header('Content-Range', f'bytes {start}-{size - 1}/{size}')
            self.end_headers()
            if not body:
                return None
            block = b'\x00' * _REFERENCE_CHUNK
            left = length
            while left > 0:
                self.wfile.write(block[:min(left, _REFERENCE_CHUNK)])
                left -= _REFERENCE_CHUNK
            return None

    return Handler


def serve_reference_probe(host='127.0.0.1', port=0, *, version=1):
    """Run the reference probe in a background thread; yields its base URL.

    This is the self-hosted endpoint F20 asks for: a user can point the
    workbench at their own machine and verify a profile without any cloud
    service.  It binds to loopback by default and serves bounded bodies only.
    """
    import contextlib
    import threading
    from http.server import ThreadingHTTPServer

    from .probes import _reference_handler_class

    server = ThreadingHTTPServer((host, port), _reference_handler_class(str(version)))
    server.daemon_threads = True
    # A short poll interval keeps shutdown() from adding half a second to every
    # caller that starts and stops the probe around a single check.
    thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02},
                              name='reference-probe', daemon=True)
    thread.start()

    @contextlib.contextmanager
    def running():
        try:
            yield {'url': f'http://{server.server_address[0]}:{server.server_address[1]}',
                   'host': server.server_address[0], 'port': server.server_address[1],
                   'version': str(version), 'service': f'proxy-workbench-reference/{version}'}
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    return running()
