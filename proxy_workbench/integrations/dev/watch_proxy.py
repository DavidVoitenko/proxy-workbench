"""Opt-in local metadata-only relay for `tools run --watch`.

Forwards bytes verbatim to the local Workbench endpoint on 127.0.0.1 without
decrypting TLS, installing certificates, or storing URLs, headers or bodies.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import select
import socket
import threading
import time
from urllib.parse import urlsplit

from proxy_workbench.base.i18n import tr

MAX_HEAD_BYTES = 16384
MAX_CONNECTIONS = 64
MAX_HOSTS = 512
HEADER_TIMEOUT = 15.0
IDLE_TIMEOUT = 900.0    # An AI program can wait many minutes for the first word of an answer.
OTHER_HOST = '<other>'
_SAFE_HOST = re.compile(r'^[a-z0-9.\-:\[\]]{1,253}$')


def _now_utc():
    return datetime.now(timezone.utc).strftime('%H:%M:%S')


def _strip_port(host_port):
    text = (host_port or '').strip().lower()
    if text.startswith('['):
        end = text.find(']')
        if end != -1:
            return text[:end + 1]
    if text.count(':') == 1:
        host, _, port = text.partition(':')
        if port.isdigit():
            return host
    return text


def _extract_host(head_bytes):
    """Return ONLY the destination host name (never path, query, headers or credentials)."""
    head = head_bytes.split(b'\r\n\r\n', 1)[0]
    lines = head.split(b'\r\n')
    if not lines:
        return None
    parts = lines[0].split(b' ')
    if len(parts) < 2:
        return None
    method = parts[0].decode('latin-1', errors='replace').upper()
    target = parts[1].decode('latin-1', errors='replace').strip()
    host = ''
    if method == 'CONNECT':
        host = _strip_port(target)
    elif '://' in target:
        try:
            host = (urlsplit(target).hostname or '').lower()
        except ValueError:
            host = ''
    if not host:
        for line in lines[1:]:
            name, sep, value = line.partition(b':')
            if sep and name.strip().lower() == b'host':
                host = _strip_port(value.decode('latin-1', errors='replace'))
                break
    if not host or '@' in host:
        return None
    if host.startswith('[') and host.endswith(']'):
        candidate = host
    else:
        candidate = host.rstrip('.')
    return candidate if _SAFE_HOST.fullmatch(candidate) else None


def format_bytes(count):
    value = float(max(0, int(count)))
    for unit in ('B', 'KB', 'MB', 'GB'):
        if value < 1024 or unit == 'GB':
            return f'{int(value)} {unit}' if unit == 'B' else f'{value:.1f} {unit}'
        value /= 1024
    return f'{int(count)} B'


@dataclass
class HostStats:
    host: str
    connections: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    first_seen: str = ''
    last_seen: str = ''


def format_summary(rows):
    """Format host metadata summary without any request content."""
    header = tr(
        'Просмотр узлов (только имена, объём и время; без расшифровки TLS и без записи содержимого):',
        'Host summary (names, sizes and time only; no TLS decryption, no content saved):',
    )
    if not rows:
        return f'{header}\n  {tr("Соединений не было.", "No connections recorded.")}\n'
    ordered = sorted(rows, key=lambda item: (-item.bytes_sent, -item.bytes_received, item.host))
    lines = [
        header,
        f"  {'HOST':<36} {'SENT':>10} {'RECV':>10} {'CONN':>5}  {'FIRST':>8}  {'LAST':>8}",
    ]
    for item in ordered:
        lines.append(
            f'  {item.host:<36} {format_bytes(item.bytes_sent):>10} {format_bytes(item.bytes_received):>10} '
            f'{item.connections:>5}  {item.first_seen:>8}  {item.last_seen:>8}'
        )
    return '\n'.join(lines) + '\n'


class WatchProxy:
    """Loopback-only pass-through proxy recording host names, byte counts and UTC timestamps."""

    def __init__(self, upstream_port, *, on_connect=None, max_connections=MAX_CONNECTIONS, max_hosts=MAX_HOSTS):
        if type(upstream_port) is not int or not 1 <= upstream_port <= 65535:
            raise ValueError('upstream_port must be 1..65535')
        self.upstream_port = upstream_port
        self._on_connect = on_connect
        self._max_hosts = max(1, int(max_hosts))
        self._slots = threading.BoundedSemaphore(max(1, int(max_connections)))
        self._lock = threading.Lock()
        self._stats = {}
        self._sockets = set()
        self._workers = set()
        self._stop = threading.Event()
        self._server = None
        self._accept_thread = None
        self.port = None

    def start(self):
        if self._server is not None:
            return self.port
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(('127.0.0.1', 0))
            srv.listen(32)
            srv.settimeout(0.2)
            self._server = srv
            self.port = srv.getsockname()[1]
            self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
            self._accept_thread.start()
        except BaseException:
            self._server = self._accept_thread = self.port = None
            srv.close()
            raise
        return self.port

    def stop(self):
        self._stop.set()
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass
            self._server = None
        with self._lock:
            active = list(self._sockets)
            self._sockets.clear()
        for sock in active:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=2.0)
            self._accept_thread = None
        deadline = time.monotonic() + 2.0
        with self._lock:
            workers = list(self._workers)
        for worker in workers:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            worker.join(timeout=remaining)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stop()
        return False

    def snapshot(self):
        with self._lock:
            return [
                HostStats(
                    host=item.host,
                    connections=item.connections,
                    bytes_sent=item.bytes_sent,
                    bytes_received=item.bytes_received,
                    first_seen=item.first_seen,
                    last_seen=item.last_seen,
                )
                for item in self._stats.values()
            ]

    def format_summary(self):
        return format_summary(self.snapshot())

    def _track(self, sock):
        with self._lock:
            self._sockets.add(sock)

    def _untrack(self, sock):
        with self._lock:
            self._sockets.discard(sock)

    def _record_open(self, host):
        stamp = _now_utc()
        with self._lock:
            key = host if host in self._stats else (host if len(self._stats) < self._max_hosts else OTHER_HOST)
            entry = self._stats.get(key)
            if entry is None:
                entry = HostStats(host=key, connections=1, first_seen=stamp, last_seen=stamp)
                self._stats[key] = entry
            else:
                entry.connections += 1
                entry.last_seen = stamp
        if self._on_connect is not None:
            try:
                self._on_connect(key, stamp)
            except Exception:
                pass
        return key

    def _record_bytes(self, key, sent=0, received=0):
        stamp = _now_utc()
        with self._lock:
            entry = self._stats.get(key)
            if entry is None:
                return
            entry.bytes_sent += sent
            entry.bytes_received += received
            entry.last_seen = stamp

    def _accept_loop(self):
        while not self._stop.is_set():
            srv = self._server
            if srv is None:
                break
            try:
                client, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if not self._slots.acquire(blocking=False):
                try:
                    client.close()
                except OSError:
                    pass
                continue
            worker = threading.Thread(target=self._handle, args=(client,), daemon=True)
            with self._lock:
                self._workers.add(worker)
            try:
                worker.start()
            except RuntimeError:
                with self._lock:
                    self._workers.discard(worker)
                self._slots.release()
                try:
                    client.close()
                except OSError:
                    pass

    def _read_head(self, client):
        deadline = time.monotonic() + HEADER_TIMEOUT
        buf = bytearray()
        while True:
            head_end = buf.find(b'\r\n\r\n')
            if head_end != -1:
                if head_end + 4 > MAX_HEAD_BYTES:
                    raise ValueError('header too large')
                client.settimeout(HEADER_TIMEOUT)
                return bytes(buf)
            if len(buf) > MAX_HEAD_BYTES:
                raise ValueError('header too large')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            client.settimeout(remaining)
            chunk = client.recv(4096)
            if not chunk:
                return None
            buf.extend(chunk)

    def _handle(self, client):
        upstream = None
        self._track(client)
        try:
            if self._stop.is_set():
                return
            try:
                initial = self._read_head(client)
            except OSError:
                return
            except ValueError:
                try:
                    client.sendall(b'HTTP/1.1 431 Request Header Fields Too Large\r\n'
                                   b'Content-Length: 0\r\nConnection: close\r\n\r\n')
                except OSError:
                    pass
                return
            if not initial or self._stop.is_set():
                return
            host = _extract_host(initial)
            if host is None:
                try:
                    client.sendall(b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                except OSError:
                    pass
                return
            try:
                upstream = socket.create_connection(('127.0.0.1', self.upstream_port), timeout=HEADER_TIMEOUT)
            except OSError:
                try:
                    client.sendall(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                except OSError:
                    pass
                return
            if self._stop.is_set():
                return
            self._track(upstream)
            key = self._record_open(host)
            upstream.sendall(initial)
            self._record_bytes(key, sent=len(initial))
            self._relay(client, upstream, key)
        except OSError:
            pass
        finally:
            self._untrack(client)
            try:
                client.close()
            except OSError:
                pass
            if upstream is not None:
                self._untrack(upstream)
                try:
                    upstream.close()
                except OSError:
                    pass
            with self._lock:
                self._workers.discard(threading.current_thread())
            self._slots.release()

    def _relay(self, client, upstream, key):
        active = [client, upstream]
        while active and not self._stop.is_set():
            try:
                readable, _, _ = select.select(active, (), (), IDLE_TIMEOUT)
            except (OSError, ValueError):
                return
            if not readable:
                return
            for src in readable:
                try:
                    data = src.recv(16384)
                except OSError:
                    return
                dst = upstream if src is client else client
                if not data:
                    active.remove(src)
                    try:
                        dst.shutdown(socket.SHUT_WR)
                    except OSError:
                        pass
                    continue
                try:
                    dst.sendall(data)
                except OSError:
                    return
                if src is client:
                    self._record_bytes(key, sent=len(data))
                else:
                    self._record_bytes(key, received=len(data))
