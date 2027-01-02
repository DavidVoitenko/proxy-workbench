"""Temporary captive-portal sign-in gate and isolated browser profile.

Mirrors Android's SignInScreen.java:
* Only the connectivity check URL and the sign-in page discovered from its
  redirect may pass through the local loopback proxy port (127.0.0.1:0).
* Every other host receives HTTP 403 Forbidden and never leaves the computer.
* Loopback, unspecified, link-local, fake-IP and obfuscated numeric hosts are
  always blocked (same rules as SignInScreen.java).
* At most ``MAX_SECONDS`` (10 minutes); closes itself as soon as the check URL
  answers HTTP 204 and resumes the VPN search automatically.
* Requires explicit consent (``agree=True``) while the address is to stay hidden.
* Stores nothing on disk and never reveals portal URLs or network names in state.
"""
from __future__ import annotations

import asyncio
import atexit
from contextlib import suppress
import ipaddress
import re
import secrets
import socket
import time
from urllib.parse import urljoin, urlsplit
from weakref import WeakKeyDictionary

from ..connection.local_ports import LOOPBACK
from ..nodes.model import UnblockError
from .jobs import action, blocking, job
from .truth import ask_first


CHECK_URL = 'http://connectivitycheck.gstatic.com/generate_204'
FALLBACK_CHECK_URL = 'http://example.com/'
MAX_SECONDS = 600
MAX_PORTAL_HOSTS = 6
POLL_SECONDS = 2.5
_MAX_HEAD = 64 * 1024
_MAX_BODY = 1024 * 1024
_REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
_NUMERIC_HOST = re.compile(r'(?:[0-9]+|0x[0-9a-f]*)(?:\.(?:[0-9]+|0x[0-9a-f]*)){0,3}')
_FAKE_NETS = (
    ipaddress.ip_network('198.18.0.0/15'),
    ipaddress.ip_network('fc00::/18'),
    ipaddress.ip_network('fdfe:dcba::/32'),
)
_BLOCKED_V4 = (
    ipaddress.ip_network('0.0.0.0/8'),
    ipaddress.ip_network('127.0.0.0/8'),
    ipaddress.ip_network('169.254.0.0/16'),
)
_BLOCKED_V6 = (
    ipaddress.ip_network('::/128'),
    ipaddress.ip_network('::1/128'),
    ipaddress.ip_network('fe80::/10'),
)
_sessions: WeakKeyDictionary = WeakKeyDictionary()


def blocked_host(raw_host: str | None) -> bool:
    """Return True if ``raw_host`` must never be reached from the sign-in window."""
    if not raw_host or not isinstance(raw_host, str) or len(raw_host) > 255:
        return True
    host = raw_host.strip().lower()
    if host.startswith('[') and host.endswith(']'):
        host = host[1:-1]
    while host.endswith('.'):
        host = host[:-1]
    if not host or host == 'localhost' or host.endswith('.localhost'):
        return True
    if any(ch.isspace() or ord(ch) < 32 for ch in host):
        return True
    # Short, octal or hexadecimal numeric forms must never slip past literal checks.
    if ':' not in host and _NUMERIC_HOST.fullmatch(host):
        try:
            addr = ipaddress.IPv4Address(host)
        except ValueError:
            return True
        return any(addr in net for net in (*_BLOCKED_V4, _FAKE_NETS[0]))
    if ':' in host:
        try:
            addr = ipaddress.IPv6Address(host)
        except ValueError:
            return True
        if addr.ipv4_mapped is not None:
            v4 = addr.ipv4_mapped
            return any(v4 in net for net in (*_BLOCKED_V4, _FAKE_NETS[0]))
        return any(addr in net for net in (*_BLOCKED_V6, _FAKE_NETS[1], _FAKE_NETS[2]))
    return False


def blocked_url(raw_url: str | None) -> bool:
    """Return True if ``raw_url`` is not HTTP(S) or points to a blocked host."""
    if not raw_url or not isinstance(raw_url, str):
        return True
    try:
        parts = urlsplit(raw_url)
    except ValueError:
        return True
    if parts.scheme.lower() not in ('http', 'https'):
        return True
    return blocked_host(parts.hostname)


def _normalize_target(host: str, port: int) -> tuple[str, int]:
    return host.strip().lower().strip('[]').rstrip('.'), int(port)


def _parse_head(raw: bytes) -> tuple[str, list[tuple[str, str]]]:
    text = raw.decode('latin-1')
    lines = text.split('\r\n')
    first = lines[0] if lines else ''
    headers = []
    for line in lines[1:]:
        if not line:
            break
        name, sep, value = line.partition(':')
        if sep:
            headers.append((name.strip().lower(), value.strip()))
    return first, headers


def _header(headers: list[tuple[str, str]], name: str) -> str | None:
    target = name.lower()
    for key, value in headers:
        if key == target:
            return value
    return None


def _parse_request_target(request_line: str, headers: list[tuple[str, str]]) -> tuple[str, str, str, int, str] | None:
    """Return ``(method, scheme, host, port, path)`` or None on malformed input."""
    parts = request_line.split(' ')
    if len(parts) != 3:
        return None
    method, target, version = parts
    method_up = method.upper()
    if not version.upper().startswith('HTTP/1.'):
        return None
    if method_up == 'CONNECT':
        host_port = target.strip()
        if host_port.startswith('['):
            end = host_port.find(']')
            if end < 0:
                return None
            host = host_port[1:end]
            rest = host_port[end + 1:]
            if not rest.startswith(':'):
                return None
            port_s = rest[1:]
        else:
            host, sep, port_s = host_port.rpartition(':')
            if not sep:
                return None
        try:
            port = int(port_s)
        except ValueError:
            return None
        if not 1 <= port <= 65535 or not host:
            return None
        return method_up, 'https', host, port, ''
    if target.lower().startswith(('http://', 'https://')):
        try:
            parsed = urlsplit(target)
        except ValueError:
            return None
        if not parsed.hostname:
            return None
        scheme = parsed.scheme.lower()
        port = parsed.port or (443 if scheme == 'https' else 80)
        path = parsed.path or '/'
        if parsed.query:
            path += '?' + parsed.query
        return method_up, scheme, parsed.hostname, port, path
    host_hdr = _header(headers, 'host')
    if not host_hdr:
        return None
    if host_hdr.startswith('['):
        end = host_hdr.find(']')
        if end < 0:
            return None
        host = host_hdr[1:end]
        rest = host_hdr[end + 1:]
        port = int(rest[1:]) if rest.startswith(':') and rest[1:].isdigit() else 80
    else:
        host, sep, port_s = host_hdr.partition(':')
        port = int(port_s) if sep and port_s.isdigit() else 80
    return method_up, 'http', host, port, target if target.startswith('/') else '/'


class SignInGate:
    """Loopback HTTP/HTTPS proxy letting out ONLY the check host and redirect portal hosts."""

    def __init__(
        self,
        check_url: str = CHECK_URL,
        *,
        max_portal_hosts: int = MAX_PORTAL_HOSTS,
        allow_host_filter=None,
        upstream_connect=None,
        on_success=None,
        use_outside: bool = False,
    ):
        self.check_url = check_url
        parsed = urlsplit(check_url)
        check_port = parsed.port or (443 if parsed.scheme.lower() == 'https' else 80)
        self.check_target = _normalize_target(parsed.hostname or 'connectivitycheck.gstatic.com', check_port)
        self.max_portal_hosts = max_portal_hosts
        self._allow_host_filter = allow_host_filter
        self._upstream_connect = upstream_connect
        self._on_success = on_success
        self._use_outside = use_outside

        self.allowed_hosts: set[tuple[str, int]] = {self.check_target}
        self.portal_hosts: list[tuple[str, int]] = []
        self.portal_seen = False
        self.blocked_count = 0
        self.allowed_count = 0
        self.signed_in = asyncio.Event()
        self._server = None
        self.port: int | None = None
        self._active_writers: set = set()

    def _host_allowed(self, host: str, port: int, *, check_blocklist: bool = True) -> bool:
        target = _normalize_target(host, port)
        if check_blocklist:
            if self._allow_host_filter is not None:
                if not self._allow_host_filter(target[0]):
                    return False
            elif blocked_host(target[0]):
                return False
        return target in self.allowed_hosts

    def _learn_portal(self, base_url: str, location: str) -> None:
        if not location:
            return
        try:
            resolved = urljoin(base_url, location)
            parts = urlsplit(resolved)
        except ValueError:
            return
        scheme = parts.scheme.lower()
        if scheme not in ('http', 'https') or not parts.hostname:
            return
        port = parts.port or (443 if scheme == 'https' else 80)
        host = parts.hostname
        if self._allow_host_filter is not None:
            if not self._allow_host_filter(host):
                return
        elif blocked_host(host):
            return
        target = _normalize_target(host, port)
        if target in self.allowed_hosts:
            if target != self.check_target:
                self.portal_seen = True
            return
        if len(self.portal_hosts) >= self.max_portal_hosts:
            return
        self.portal_hosts.append(target)
        self.allowed_hosts.add(target)
        self.portal_seen = True

    async def start(self) -> int:
        if self._server is None:
            self._server = await asyncio.start_server(self._serve, LOOPBACK, 0, limit=_MAX_HEAD)
            self.port = self._server.sockets[0].getsockname()[1]
        return self.port

    async def close(self) -> None:
        server, self._server, self.port = self._server, None, None
        if server is not None:
            server.close()
        writers = list(self._active_writers)
        self._active_writers.clear()
        for writer in writers:
            with suppress(OSError):
                writer.close()
        if server is not None:
            with suppress(Exception):
                await asyncio.wait_for(server.wait_closed(), timeout=2.0)

    async def _dial(self, host: str, port: int):
        if self._upstream_connect is not None:
            return await self._upstream_connect(host, port)
        loop = asyncio.get_running_loop()
        infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        # Validate every resolved address to stop DNS rebinding to loopback / link-local / fake-IP.
        if self._allow_host_filter is not None:
            safe_infos = [info for info in infos if self._allow_host_filter(info[4][0])]
        else:
            safe_infos = [info for info in infos if not blocked_host(info[4][0])]
        if not safe_infos:
            raise OSError('blocked destination')
        if self._use_outside:
            from ..connection import elevated
        else:
            elevated = None
        last_err: OSError | None = None
        for family, socktype, proto, _, sockaddr in safe_infos:
            sock = socket.socket(family, socktype, proto)
            sock.setblocking(False)
            try:
                if elevated is not None:
                    elevated.outside(sock)
                await loop.sock_connect(sock, sockaddr)
                return await asyncio.open_connection(sock=sock)
            except OSError as exc:
                last_err = exc
                sock.close()
        raise last_err or OSError('unreachable')

    async def _send_forbidden(self, writer) -> None:
        self.blocked_count += 1
        writer.write(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        with suppress(OSError):
            await writer.drain()

    async def _pipe(self, reader, writer) -> None:
        try:
            while chunk := await reader.read(16384):
                writer.write(chunk)
                await writer.drain()
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            with suppress(OSError):
                writer.close()

    async def _serve(self, reader, writer) -> None:
        self._active_writers.add(writer)
        try:
            async with asyncio.timeout(30):
                raw_head = await reader.readuntil(b'\r\n\r\n')
        except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError):
            self._active_writers.discard(writer)
            with suppress(OSError):
                writer.close()
            return
        try:
            first, headers = _parse_head(raw_head)
            parsed = _parse_request_target(first, headers)
            if parsed is None:
                await self._send_forbidden(writer)
                return
            method, scheme, host, port, path = parsed
            target = _normalize_target(host, port)
            if not self._host_allowed(target[0], target[1]):
                await self._send_forbidden(writer)
                return
            self.allowed_count += 1
            if method == 'CONNECT':
                await self._handle_connect(reader, writer, target[0], target[1])
            else:
                await self._handle_http(reader, writer, method, scheme, target[0], target[1], path, headers)
        except Exception:
            with suppress(OSError):
                writer.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                await writer.drain()
        finally:
            self._active_writers.discard(writer)
            with suppress(OSError):
                writer.close()

    async def _handle_connect(self, reader, writer, host: str, port: int) -> None:
        try:
            up_reader, up_writer = await asyncio.wait_for(self._dial(host, port), timeout=10.0)
        except (OSError, TimeoutError):
            writer.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            with suppress(OSError):
                await writer.drain()
            return
        self._active_writers.add(up_writer)
        try:
            writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            await writer.drain()
            await asyncio.gather(self._pipe(reader, up_writer), self._pipe(up_reader, writer))
        finally:
            self._active_writers.discard(up_writer)
            with suppress(OSError):
                up_writer.close()

    async def _send_simple(self, writer, status: bytes) -> None:
        writer.write(b'HTTP/1.1 ' + status + b'\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        with suppress(OSError):
            await writer.drain()

    async def _read_chunked_body(self, reader) -> tuple[bytes | None, bytes | None]:
        """Read a bounded chunked request body. Returns ``(body, error_status)``."""
        total = 0
        chunks = bytearray()
        while True:
            try:
                size_line = await asyncio.wait_for(reader.readuntil(b'\r\n'), timeout=10.0)
            except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError):
                return None, b'400 Bad Request'
            size_text = size_line[:-2].split(b';', 1)[0].strip()
            try:
                size = int(size_text, 16)
            except ValueError:
                return None, b'400 Bad Request'
            if size < 0:
                return None, b'400 Bad Request'
            if size == 0:
                # Consume trailer lines up to the terminating empty line.
                while True:
                    try:
                        trailer = await asyncio.wait_for(reader.readuntil(b'\r\n'), timeout=10.0)
                    except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError):
                        return None, b'400 Bad Request'
                    if trailer == b'\r\n':
                        return bytes(chunks), None
            total += size
            if total > _MAX_BODY:
                return None, b'413 Content Too Large'
            try:
                data = await asyncio.wait_for(reader.readexactly(size), timeout=10.0)
                crlf = await asyncio.wait_for(reader.readexactly(2), timeout=10.0)
            except (OSError, EOFError, TimeoutError):
                return None, b'400 Bad Request'
            if crlf != b'\r\n':
                return None, b'400 Bad Request'
            chunks.extend(data)

    async def _handle_http(
        self,
        reader,
        writer,
        method: str,
        scheme: str,
        host: str,
        port: int,
        path: str,
        headers: list[tuple[str, str]],
    ) -> None:
        is_chunked = False
        content_length: int | None = None
        for key, value in headers:
            if key == 'transfer-encoding':
                if 'chunked' in value.lower():
                    is_chunked = True
                else:
                    await self._send_simple(writer, b'400 Bad Request')
                    return
            elif key == 'content-length':
                if not value.isdigit():
                    await self._send_simple(writer, b'400 Bad Request')
                    return
                parsed_len = int(value)
                if content_length is not None and parsed_len != content_length:
                    await self._send_simple(writer, b'400 Bad Request')
                    return
                if parsed_len > _MAX_BODY:
                    await self._send_simple(writer, b'413 Content Too Large')
                    return
                content_length = parsed_len
        if is_chunked and content_length is not None:
            await self._send_simple(writer, b'400 Bad Request')
            return

        body = b''
        if is_chunked:
            chunked_body, err_status = await self._read_chunked_body(reader)
            if err_status is not None or chunked_body is None:
                await self._send_simple(writer, err_status or b'400 Bad Request')
                return
            body = chunked_body
        elif content_length:
            body = await asyncio.wait_for(reader.readexactly(content_length), timeout=10.0)

        try:
            up_reader, up_writer = await asyncio.wait_for(self._dial(host, port), timeout=10.0)
        except (OSError, TimeoutError):
            await self._send_simple(writer, b'502 Bad Gateway')
            return
        self._active_writers.add(up_writer)
        try:
            out_lines = [f'{method} {path} HTTP/1.1']
            has_host = False
            for key, value in headers:
                if key in ('proxy-connection', 'proxy-authorization', 'connection', 'transfer-encoding', 'content-length'):
                    continue
                if key == 'host':
                    has_host = True
                out_lines.append(f'{key}: {value}')
            if not has_host:
                host_val = f'[{host}]:{port}' if ':' in host else (f'{host}:{port}' if port != 80 else host)
                out_lines.append(f'host: {host_val}')
            if body or content_length is not None or is_chunked:
                out_lines.append(f'content-length: {len(body)}')
            out_lines.append('connection: close')
            up_writer.write(('\r\n'.join(out_lines) + '\r\n\r\n').encode('latin-1'))
            if body:
                up_writer.write(body)
            await up_writer.drain()

            raw_resp = await asyncio.wait_for(up_reader.readuntil(b'\r\n\r\n'), timeout=10.0)
            status_line, resp_headers = _parse_head(raw_resp)
            parts = status_line.split(' ')
            status_code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
            if status_code in _REDIRECT_CODES:
                location = _header(resp_headers, 'location')
                if location:
                    self._learn_portal(f'{scheme}://{host}:{port}{path}', location)
            elif status_code == 204 and _normalize_target(host, port) == self.check_target:
                self._mark_signed_in()

            writer.write(raw_resp)
            await writer.drain()
            await self._pipe(up_reader, writer)
        finally:
            self._active_writers.discard(up_writer)
            with suppress(OSError):
                up_writer.close()

    def _mark_signed_in(self) -> None:
        if not self.signed_in.is_set():
            self.signed_in.set()
            if self._on_success is not None:
                with suppress(Exception):
                    self._on_success()

    async def probe_check(self, timeout: float = 4.0) -> bool:
        """Send one GET to ``check_url`` and detect redirect portal or HTTP 204 completion."""
        parts = urlsplit(self.check_url)
        host = parts.hostname or 'connectivitycheck.gstatic.com'
        port = parts.port or (443 if parts.scheme.lower() == 'https' else 80)
        path = parts.path or '/'
        if parts.query:
            path += '?' + parts.query
        try:
            up_reader, up_writer = await asyncio.wait_for(self._dial(host, port), timeout=timeout)
        except (OSError, TimeoutError):
            return False
        try:
            host_hdr = f'{host}:{port}' if port not in (80, 443) else host
            up_writer.write(
                f'GET {path} HTTP/1.1\r\nHost: {host_hdr}\r\nConnection: close\r\n\r\n'.encode('latin-1')
            )
            await up_writer.drain()
            raw_resp = await asyncio.wait_for(up_reader.readuntil(b'\r\n\r\n'), timeout=timeout)
            status_line, resp_headers = _parse_head(raw_resp)
            status_parts = status_line.split(' ')
            status_code = int(status_parts[1]) if len(status_parts) >= 2 and status_parts[1].isdigit() else 0
            if status_code in _REDIRECT_CODES:
                location = _header(resp_headers, 'location')
                if location:
                    self._learn_portal(self.check_url, location)
                return False
            if status_code == 204:
                self._mark_signed_in()
                return True
            return False
        except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError):
            return False
        finally:
            with suppress(OSError):
                up_writer.close()


class SignInSession:
    """Lifecycle controller for one hotel Wi-Fi sign-in attempt on a ``Service``."""

    def __init__(self, service):
        self._service = service
        self.gate: SignInGate | None = None
        self.state = 'idle'             # idle | running | signed_in | timeout | stopped | error
        self.started_at = 0.0
        self.deadline_at = 0.0
        self.browser_found = False
        self.error = ''
        self.sign_in_login = ''         # Ephemeral token for whole-computer mode rule (keys package).
        self._browser_proc = None
        self._browser_profile = None
        self._watch_task: asyncio.Task | None = None

    def view(self) -> dict:
        active = self.gate is not None and self.state == 'running'
        remaining = max(0, int(self.deadline_at - time.monotonic())) if active else 0
        return dict(
            active=active,
            state=self.state,
            port=self.gate.port if self.gate is not None else None,
            remaining_seconds=remaining,
            portal_seen=bool(self.gate and self.gate.portal_seen),
            browser_found=self.browser_found,
            blocked_count=self.gate.blocked_count if self.gate is not None else 0,
            error=self.error,
        )

    async def start(
        self,
        *,
        check_url: str = CHECK_URL,
        max_seconds: float = MAX_SECONDS,
        poll_seconds: float = POLL_SECONDS,
        launch_browser: bool = True,
        gate_kwargs: dict | None = None,
        on_resume=None,
    ) -> dict:
        await self.stop(reason='stopped')
        self.error = ''
        self.sign_in_login = f'signin-{secrets.token_hex(8)}'
        kwargs = dict(gate_kwargs or {})
        kwargs.setdefault('use_outside', bool(self._service.connection.captured()))
        gate = SignInGate(check_url, **kwargs)
        port = await gate.start()
        self.gate = gate
        self.state = 'running'
        self.started_at = time.monotonic()
        self.deadline_at = self.started_at + max(0.05, min(float(max_seconds), float(MAX_SECONDS)))

        # First probe discovers the hotel portal redirect before the browser hits it.
        await gate.probe_check(timeout=2.0)

        self.browser_found = False
        if launch_browser:
            self._launch_browser(port, check_url)

        self._watch_task = asyncio.ensure_future(
            self._watch(poll_seconds=poll_seconds, on_resume=on_resume)
        )
        return self.view()

    def _launch_browser(self, port: int, start_url: str) -> None:
        from proxy_workbench.gateway import launch_browser as lb
        found = lb.installed()
        executable = next(iter(found.values()), None)
        if not executable:
            self.browser_found = False
            return
        try:
            proc, profile = lb.launch_isolated(executable, f'http://{LOOPBACK}:{port}', start_url)
            self._browser_proc = proc
            self._browser_profile = profile
            self.browser_found = True
        except OSError:
            self.browser_found = False
            self.error = 'browser_launch_failed'

    async def _watch(self, *, poll_seconds: float, on_resume) -> None:
        gate = self.gate
        if gate is None:
            return
        try:
            while self.gate is gate and self.state == 'running':
                if gate.signed_in.is_set():
                    await self._finish('signed_in', on_resume=on_resume)
                    return
                if time.monotonic() >= self.deadline_at:
                    await self._finish('timeout', on_resume=None)
                    return
                if await gate.probe_check(timeout=2.0):
                    await self._finish('signed_in', on_resume=on_resume)
                    return
                sleep_for = min(poll_seconds, max(0.05, self.deadline_at - time.monotonic()))
                try:
                    await asyncio.wait_for(gate.signed_in.wait(), timeout=sleep_for)
                except TimeoutError:
                    pass
        except asyncio.CancelledError:
            pass

    async def _finish(self, final_state: str, *, on_resume) -> None:
        gate, self.gate = self.gate, None
        self.deadline_at = 0.0
        self.sign_in_login = ''
        proc, self._browser_proc = self._browser_proc, None
        profile, self._browser_profile = self._browser_profile, None
        if proc is not None or profile is not None:
            from proxy_workbench.gateway import launch_browser as lb
            await blocking(lb.close_isolated, proc, profile)
        if gate is not None:
            await gate.close()
        if final_state == 'signed_in':
            await self._resume_vpn(on_resume)
        self.state = final_state

    async def _resume_vpn(self, on_resume) -> None:
        if on_resume is not None:
            with suppress(Exception):
                result = on_resume()
                if asyncio.iscoroutine(result):
                    await result
            return
        auto = getattr(self._service, 'auto', None)
        if auto is not None and getattr(auto, '_vain', None) is not None and not getattr(auto, 'running', False):
            with suppress(Exception):
                await auto._signed_in()

    async def stop(self, *, reason: str = 'stopped') -> dict:
        task, self._watch_task = self._watch_task, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task
        await self._finish(reason if self.state == 'running' or reason != 'stopped' else self.state, on_resume=None)
        if self.state == 'idle':
            return self.view()
        return self.view()


def get_session(service) -> SignInSession:
    session = _sessions.get(service)
    if session is None:
        session = SignInSession(service)
        _sessions[service] = session
    return session


@atexit.register
def _cleanup_sessions() -> None:
    """Terminate any lingering isolated browser profiles when the process exits."""
    from proxy_workbench.gateway import launch_browser as lb
    for session in list(_sessions.values()):
        proc, session._browser_proc = session._browser_proc, None
        profile, session._browser_profile = session._browser_profile, None
        if proc is not None or profile is not None:
            with suppress(Exception):
                lb.close_isolated(proc, profile)


@action('sign_in.status')
def sign_in_status(service):
    """Read current sign-in session state without starting anything."""
    return get_session(service).view()


@job('sign_in.start', key='sign_in', wait=True, agree=(bool, False))
async def sign_in_start(service, job, agree):
    """Open the temporary captive-portal sign-in gate and disposable browser."""
    ask_first(service, agree)
    session = get_session(service)
    return await session.start()


@action('sign_in.stop')
def sign_in_stop(service):
    """Close the temporary sign-in gate and disposable browser immediately."""
    session = get_session(service)
    return service.loop.run(session.stop(reason='stopped'), 15)
