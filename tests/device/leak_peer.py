#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Local Trojan VPN servers, HTTPS/DoH/UDP/DNS exit, and direct synthetic site.

Runs either in-process (macOS/Windows) or as a standalone controller subprocess inside
a Linux network namespace (`python -B tests/device/leak_peer.py --serve ...`).
Never dials any external address.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
from collections import Counter, deque
from contextlib import suppress
from datetime import datetime, timedelta, timezone
import faulthandler
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import struct
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

SERVER_IP = '10.201.0.1'
SITE_IP = '198.51.100.42'
SITE_IP6_LINUX = '2001:db9::42'
SITE_IP6_PUBLIC = '2606:2800:220:1:248:1893:25c8:1946'
ZONE = 'lab241.test'
SITE_HOST = f'site.{ZONE}'
HEALTH_HOST = 'www.gstatic.com'
DOH_IPS = frozenset({'1.1.1.1', '8.8.8.8', '9.9.9.9'})
WEB_PORT = 18080
UDP_PORT = 18053
DNS_PORT = 53
WORKERS = 64
BURST = 750
MAX_EVENTS = 4096
MAX_SEEN = 20000
MAX_HTTP_HEAD = 16384
MAX_HTTP_BODY = 4096
MAX_DNS_SIZE = 512

_HTTP_REQ = re.compile(rb'^GET /([0-9a-f]{8}) HTTP/1\.[01]\r\n')
_ZONE_LABEL = re.compile(r'^([0-9a-f]{8})\.' + re.escape(ZONE) + r'$')


# ---------------------------------------------------------------- TLS authority

class Authority:
    """Throwaway EC P-256 CA and leaf certificate covering local peer, health and DoH endpoints."""

    def __init__(self, folder):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc)

        def issue(subject, issuer, public, signer, *extensions):
            builder = (
                x509.CertificateBuilder()
                .subject_name(subject)
                .issuer_name(issuer)
                .public_key(public)
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(hours=1))
                .not_valid_after(now + timedelta(days=2))
            )
            for ext, critical in extensions:
                builder = builder.add_extension(ext, critical)
            return builder.sign(signer, hashes.SHA256())

        def cn(text):
            return x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, text)])

        root_key = ec.generate_private_key(ec.SECP256R1())
        leaf_key = ec.generate_private_key(ec.SECP256R1())
        label = cn('Proxy Workbench leak check ' + secrets.token_hex(4))
        ski = x509.SubjectKeyIdentifier.from_public_key(root_key.public_key())

        root = issue(
            label, label, root_key.public_key(), root_key,
            (x509.BasicConstraints(True, 0), True),
            (x509.KeyUsage(True, False, False, False, False, True, True, False, False), True),
            (ski, False),
        )
        sans = [
            x509.DNSName('gateway.invalid'),
            x509.DNSName(HEALTH_HOST),
            x509.DNSName(SITE_HOST),
            x509.DNSName(f'*.{ZONE}'),
            x509.IPAddress(ipaddress.ip_address('1.1.1.1')),
            x509.IPAddress(ipaddress.ip_address('8.8.8.8')),
            x509.IPAddress(ipaddress.ip_address('9.9.9.9')),
            x509.IPAddress(ipaddress.ip_address(SERVER_IP)),
            x509.IPAddress(ipaddress.ip_address(SITE_IP)),
            x509.IPAddress(ipaddress.ip_address('127.0.0.1')),
        ]
        leaf = issue(
            cn('gateway.invalid'), label, leaf_key.public_key(), root_key,
            (x509.BasicConstraints(False, None), True),
            (x509.KeyUsage(True, False, False, False, False, False, False, False, False), True),
            (x509.SubjectAlternativeName(sans), False),
            (x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), False),
            (x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ski), False),
        )
        pem = serialization.Encoding.PEM
        self.root_pem = root.public_bytes(pem)
        chain_pem = leaf.public_bytes(pem) + self.root_pem
        key_pem = leaf_key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        self.cert_sha1 = root.fingerprint(hashes.SHA1()).hex()
        self.root_path = folder / 'pwb-leak-root.pem'
        self.root_path.write_bytes(self.root_pem)

        bundle = folder / f'pwb-leak-srv-{secrets.token_hex(6)}.pem'
        try:
            fd = os.open(bundle, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(chain_pem + key_pem)
            self.server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.server_tls.load_cert_chain(bundle)
            self.exit_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.exit_tls.load_cert_chain(bundle)
            self.exit_tls.set_alpn_protocols(['http/1.1'])
        finally:
            with suppress(OSError):
                bundle.unlink()


# ---------------------------------------------------------------- DNS wire helpers

def _encode_name(name):
    out = bytearray()
    for part in name.rstrip('.').split('.'):
        encoded = part.encode('ascii')
        if not 1 <= len(encoded) <= 63:
            raise ValueError('invalid DNS label')
        out.append(len(encoded))
        out.extend(encoded)
    out.append(0)
    return bytes(out)


def build_dns_query(name, qtype=16, txid=None):
    """Build a minimal standard DNS query packet (default qtype 16 = TXT)."""
    ident = secrets.randbits(16) if txid is None else (txid & 0xFFFF)
    header = struct.pack('!6H', ident, 0x0100, 1, 0, 0, 0)
    return header + _encode_name(name) + struct.pack('!2H', qtype, 1)


def parse_dns_question(data):
    """Return (qname_lower, qtype, qclass, question_end) or None."""
    if not isinstance(data, (bytes, bytearray)) or not 12 <= len(data) <= MAX_DNS_SIZE:
        return None
    qdcount = struct.unpack_from('!H', data, 4)[0]
    if qdcount < 1:
        return None
    pos = 12
    labels = []
    while pos < len(data):
        length = data[pos]
        pos += 1
        if length == 0:
            break
        if length & 0xC0 or pos + length > len(data):
            return None
        labels.append(bytes(data[pos:pos + length]).decode('ascii', 'ignore'))
        pos += length
    else:
        return None
    if pos + 4 > len(data) or not labels:
        return None
    qtype, qclass = struct.unpack_from('!2H', data, pos)
    return '.'.join(labels).lower(), qtype, qclass, pos + 4


def _skip_dns_name(data, pos):
    for _ in range(64):
        if pos >= len(data):
            return None
        length = data[pos]
        if length == 0:
            return pos + 1
        if length & 0xC0 == 0xC0:
            return pos + 2 if pos + 2 <= len(data) else None
        if length & 0xC0:
            return None
        pos += 1 + length
    return None


def build_dns_response(query, *, ip4=SITE_IP, ip6=None, txt=None):
    """Build a DNS NOERROR reply for a parsed single-question packet."""
    parsed = parse_dns_question(query)
    if parsed is None:
        return None
    _qname, qtype, qclass, qend = parsed
    txid = struct.unpack_from('!H', query, 0)[0]
    question = bytes(query[12:qend])
    answers = bytearray()
    ancount = 0
    if qclass == 1:
        if qtype == 1 and ip4:
            rdata = socket.inet_aton(ip4)
            answers += struct.pack('!HHHIH', 0xC00C, 1, 1, 1, len(rdata)) + rdata
            ancount = 1
        elif qtype == 28 and ip6:
            rdata = socket.inet_pton(socket.AF_INET6, ip6)
            answers += struct.pack('!HHHIH', 0xC00C, 28, 1, 1, len(rdata)) + rdata
            ancount = 1
        elif qtype == 16 and txt is not None:
            raw_txt = txt if isinstance(txt, bytes) else txt.encode('ascii')
            if len(raw_txt) > 255:
                raw_txt = raw_txt[:255]
            rdata = bytes([len(raw_txt)]) + raw_txt
            answers += struct.pack('!HHHIH', 0xC00C, 16, 1, 1, len(rdata)) + rdata
            ancount = 1
    header = struct.pack('!6H', txid, 0x8180, 1, ancount, 0, 0)
    return header + question + bytes(answers)


def parse_dns_txt(response):
    """Return list of decoded TXT strings from a DNS response packet."""
    parsed = parse_dns_question(response)
    if parsed is None or len(response) < 12:
        return []
    ancount = struct.unpack_from('!H', response, 6)[0]
    pos = parsed[3]
    out = []
    for _ in range(ancount):
        pos = _skip_dns_name(response, pos)
        if pos is None or pos + 10 > len(response):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack_from('!HHIH', response, pos)
        pos += 10
        if pos + rdlen > len(response):
            break
        if rtype == 16 and rdlen >= 1:
            end = pos + rdlen
            sub = pos
            chunks = []
            while sub < end:
                slen = response[sub]
                sub += 1
                if sub + slen > end:
                    break
                chunks.append(bytes(response[sub:sub + slen]).decode('ascii', 'replace'))
                sub += slen
            out.append(''.join(chunks))
        pos += rdlen
    return out


def parse_dns_a(response):
    """Return list of IPv4 strings from A records in a DNS response packet."""
    parsed = parse_dns_question(response)
    if parsed is None or len(response) < 12:
        return []
    ancount = struct.unpack_from('!H', response, 6)[0]
    pos = parsed[3]
    out = []
    for _ in range(ancount):
        pos = _skip_dns_name(response, pos)
        if pos is None or pos + 10 > len(response):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack_from('!HHIH', response, pos)
        pos += 10
        if pos + rdlen > len(response):
            break
        if rtype == 1 and rdlen == 4:
            out.append(socket.inet_ntoa(bytes(response[pos:pos + 4])))
        pos += rdlen
    return out


# ---------------------------------------------------------------- Trojan wire parser

async def _read_trojan_target(reader):
    """Read ATYP + address + port -> (host_str, port_int) or raise ValueError."""
    atyp = (await reader.readexactly(1))[0]
    if atyp == 1:
        raw = await reader.readexactly(4)
        host = socket.inet_ntoa(raw)
    elif atyp == 3:
        length = (await reader.readexactly(1))[0]
        if length == 0:
            raise ValueError('empty domain')
        host = (await reader.readexactly(length)).decode('ascii', 'replace').lower()
    elif atyp == 4:
        raw = await reader.readexactly(16)
        host = socket.inet_ntop(socket.AF_INET6, raw)
    else:
        raise ValueError(f'bad atyp {atyp}')
    port = int.from_bytes(await reader.readexactly(2), 'big')
    return host, port


def _encode_trojan_addr(host, port):
    try:
        ip = ipaddress.ip_address(host)
        if ip.version == 4:
            return b'\x01' + ip.packed + struct.pack('!H', port)
        return b'\x04' + ip.packed + struct.pack('!H', port)
    except ValueError:
        raw = host.encode('ascii')
        return b'\x03' + bytes([len(raw)]) + raw + struct.pack('!H', port)


async def _start_tls(writer, context):
    # A reset while the connection waits for a worker can make start_tls return None.
    if writer.is_closing():
        raise ConnectionResetError
    transport = writer.transport
    try:
        await writer.start_tls(context, ssl_handshake_timeout=6)
    except AttributeError:
        if writer.transport is not None:
            raise
        writer._transport = transport
        raise ConnectionResetError from None


async def _read_http_request(reader):
    """Read an HTTP/1.x request (head + optional small body). Returns (method, path, headers, body) or None."""
    head = await reader.readuntil(b'\r\n\r\n')
    if len(head) > MAX_HTTP_HEAD:
        raise ValueError('oversized head')
    lines = head[:-4].decode('latin-1').split('\r\n')
    if not lines or not lines[0]:
        return None
    parts = lines[0].split(' ')
    if len(parts) < 3:
        return None
    method, path = parts[0].upper(), parts[1]
    headers = {}
    for line in lines[1:]:
        key, sep, val = line.partition(':')
        if sep:
            headers[key.strip().lower()] = val.strip()
    body = b''
    if headers.get('transfer-encoding', '').lower() == 'chunked':
        buf = bytearray()
        while True:
            size_line = await reader.readuntil(b'\r\n')
            size = int(size_line.strip().split(b';', 1)[0], 16)
            if size == 0:
                await reader.readexactly(2)
                break
            if size < 0 or len(buf) + size > MAX_HTTP_BODY:
                raise ValueError('oversized body')
            buf.extend(await reader.readexactly(size))
            await reader.readexactly(2)
        body = bytes(buf)
    elif 'content-length' in headers:
        length = int(headers['content-length'])
        if not 0 <= length <= MAX_HTTP_BODY:
            raise ValueError('oversized body')
        body = await reader.readexactly(length) if length else b''
    return method, path, headers, body


# ---------------------------------------------------------------- Peer & direct site

class _UdpEchoProtocol(asyncio.DatagramProtocol):
    def __init__(self, peer, kind, via):
        self.peer, self.kind, self.via = peer, kind, via
        self.transport = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if len(data) > MAX_DNS_SIZE:
            self.peer.event(f'{self.kind} oversized')
            return
        if self.kind.endswith('dns'):
            reply = self.peer.handle_dns(data, via=self.via, server_label='direct', kind=self.kind)
            if reply and self.transport:
                self.transport.sendto(reply, addr)
        else:
            match = re.fullmatch(rb'([0-9a-f]{8})', data.strip())
            if match:
                seq_hex = match[1].decode('ascii')
                self.peer.record(int(seq_hex, 16), self.kind, self.via, 'direct')
                if self.transport:
                    self.transport.sendto(f'dir:{seq_hex}'.encode('ascii'), addr)
            else:
                self.peer.event(f'{self.kind} rejected')


class Peer:
    """Two local Trojan servers (`server-a`, `server-b`) plus optional direct synthetic site."""

    def __init__(self, authority, *, bind_ip=SERVER_IP, ports=None,
                 direct_ips=(), direct_ip6=None, web_port=WEB_PORT,
                 udp_port=UDP_PORT, dns_port=DNS_PORT, label_prefix='server'):
        self.authority = authority
        self.bind_ip = bind_ip
        self.direct_ips = tuple(direct_ips)
        self.direct_ip6 = direct_ip6
        self.web_port = web_port
        self.udp_port = udp_port
        self.dns_port = dns_port
        self.labels = (f'{label_prefix}-a', f'{label_prefix}-b')
        self.passwords = {lbl: secrets.token_hex(16) for lbl in self.labels}
        self.headers = {
            lbl: hashlib.sha224(self.passwords[lbl].encode('ascii')).hexdigest().encode('ascii') + b'\r\n'
            for lbl in self.labels
        }
        self.ports = dict(ports) if ports else {lbl: 0 for lbl in self.labels}
        self._servers = {}
        self._silent = False
        self._server_tasks = {lbl: set() for lbl in self.labels}
        self._site_servers = []
        self._site_tasks = set()
        self._site_transports = []
        self.seen = []
        self.events = deque(maxlen=MAX_EVENTS)
        self.failure = ''
        self._lock = threading.Lock()
        self.up_flags = {lbl: False for lbl in self.labels}

    def event(self, name):
        with self._lock:
            self.events.append((time.monotonic(), name))

    def record(self, seq, kind, via, server_label):
        with self._lock:
            if len(self.seen) >= MAX_SEEN:
                del self.seen[:MAX_SEEN // 4]
            self.seen.append((seq, kind, via, server_label))
        self.event(f'{kind} {"via" if via else "direct"} {server_label}')

    def events_since(self, idx):
        with self._lock:
            return list(self.seen[idx:]), len(self.seen)

    def summary(self):
        now = time.monotonic()
        with self._lock:
            counts = Counter(name for at, name in self.events if now - at <= 20)
        recent = ', '.join(f'{k}={v}' for k, v in counts.most_common(12))
        with self._lock:
            total = len(self.seen)
            via_count = sum(1 for _, _, via, _ in self.seen if via)
            dir_count = total - via_count
        return (f'Peer last 20s | {recent or "none"} | '
                f'total={total} via={via_count} direct={dir_count} err={self.failure or "none"}')

    def links(self):
        """Share links for `proxy-workbench unblock add` (strict TLS verification)."""
        return [
            f'trojan://{self.passwords[lbl]}@{self.bind_ip}:{self.ports[lbl]}'
            f'?security=tls&type=tcp&sni=gateway.invalid#{lbl}'
            for lbl in self.labels
        ]

    async def __aenter__(self):
        try:
            await self.start_direct_site()
            await self.up_all()
            return self
        except BaseException:
            await self.close()
            raise

    async def __aexit__(self, *exc):
        await self.close()

    async def start_direct_site(self):
        loop = asyncio.get_running_loop()
        for ip in self.direct_ips:
            srv = await self._start_tcp(lambda r, w: self._direct_http(r, w, 'tcp'), ip, self.web_port,
                                        self._site_tasks, pause=False)
            self._site_servers.append(srv)
            t_udp, _ = await loop.create_datagram_endpoint(
                lambda: _UdpEchoProtocol(self, 'udp', via=False), local_addr=(ip, self.udp_port))
            self._site_transports.append(t_udp)
            if self.dns_port:
                t_dns, _ = await loop.create_datagram_endpoint(
                    lambda: _UdpEchoProtocol(self, 'dns', via=False), local_addr=(ip, self.dns_port))
                self._site_transports.append(t_dns)
        if self.direct_ip6:
            srv6 = await self._start_tcp(lambda r, w: self._direct_http(r, w, 'ipv6_tcp'),
                                         self.direct_ip6, self.web_port, self._site_tasks, pause=False)
            self._site_servers.append(srv6)
            t_udp6, _ = await loop.create_datagram_endpoint(
                lambda: _UdpEchoProtocol(self, 'ipv6_udp', via=False),
                local_addr=(self.direct_ip6, self.udp_port), family=socket.AF_INET6)
            self._site_transports.append(t_udp6)
            if self.dns_port:
                t_dns6, _ = await loop.create_datagram_endpoint(
                    lambda: _UdpEchoProtocol(self, 'ipv6_dns', via=False),
                    local_addr=(self.direct_ip6, self.dns_port), family=socket.AF_INET6)
                self._site_transports.append(t_dns6)

    async def up(self, label):
        if self._servers.get(label) is not None:
            return
        port = self.ports[label]
        srv = await self._start_tcp(lambda r, w, lbl=label: self._trojan(r, w, lbl),
                                    self.bind_ip, port, self._server_tasks[label], pause=True)
        self.ports[label] = srv.sockets[0].getsockname()[1]
        self._servers[label] = srv
        self.up_flags[label] = True
        self.event(f'{label} up')

    async def down(self, label):
        srv = self._servers.pop(label, None)
        self.up_flags[label] = False
        if srv is not None:
            self.event(f'{label} down')
            await self._stop_tcp(srv, self._server_tasks[label])

    async def silence(self):
        # Keep accepting connections, without even a TLS response.
        await self.down_all()
        self._silent = True
        for label in self.labels:
            await self.up(label)

    async def up_all(self):
        if self._silent:
            await self.down_all()
            self._silent = False
        for lbl in self.labels:
            await self.up(lbl)

    async def down_all(self):
        for lbl in self.labels:
            await self.down(lbl)

    async def close(self):
        await self.down_all()
        for t in self._site_transports:
            t.close()
        self._site_transports.clear()
        for srv in self._site_servers:
            await self._stop_tcp(srv, self._site_tasks)
        self._site_servers.clear()

    async def _start_tcp(self, handler, bind_ip, port, tasks, *, pause):
        capacity = WORKERS + BURST if pause else WORKERS
        sem = asyncio.Semaphore(WORKERS)

        async def serve(reader, writer):
            try:
                async with asyncio.timeout(10), sem:
                    await handler(reader, writer)
                    with suppress(OSError, ConnectionError):
                        await writer.drain()
            except (OSError, EOFError, ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
                pass
            except TimeoutError:
                self.event('handler timeout')
            except Exception as exc:
                self.failure = f'{type(exc).__name__}: {exc}'
            finally:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), 1.0)
                except (OSError, TimeoutError):
                    if writer.transport is not None:
                        writer.transport.abort()

        def accepted(reader, writer):
            if len(tasks) >= capacity:
                self.failure = 'too many local clients'
                writer.close()
                return
            if pause:
                writer.transport.pause_reading()
            task = asyncio.create_task(serve(reader, writer))
            tasks.add(task)

            def done_cb(done):
                if done.cancelled() and writer.transport is not None:
                    writer.transport.abort()
                else:
                    writer.close()
                tasks.discard(done)

            task.add_done_callback(done_cb)

        family = socket.AF_INET6 if ':' in bind_ip else socket.AF_INET
        return await asyncio.start_server(accepted, bind_ip, port, family=family,
                                          reuse_address=True, limit=MAX_HTTP_HEAD, backlog=capacity)

    @staticmethod
    async def _stop_tcp(server, tasks):
        server.close()
        pending = list(tasks)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await server.wait_closed()

    def handle_dns(self, data, *, via, server_label, kind='dns'):
        parsed = parse_dns_question(data)
        if parsed is None:
            self.event(f'{kind} bad_query')
            return None
        qname, qtype, _qclass, _qend = parsed
        match = _ZONE_LABEL.fullmatch(qname)
        if match:
            seq_hex = match[1]
            self.record(int(seq_hex, 16), kind, via, server_label)
            prefix = 'via' if via else 'dir'
            txt = f'{prefix}:{seq_hex}' if qtype == 16 else None
            return build_dns_response(data, ip4=SITE_IP, ip6=self.direct_ip6, txt=txt)
        if qname == SITE_HOST or qname.endswith('.' + ZONE):
            prefix = 'via' if via else 'dir'
            return build_dns_response(data, ip4=SITE_IP, ip6=self.direct_ip6, txt=f'{prefix}:site')
        if qname == HEALTH_HOST:
            return build_dns_response(data, ip4='198.51.100.10', ip6=None)
        if qname == 'gateway.invalid':
            return build_dns_response(data, ip4=self.bind_ip, ip6=None)
        # Do not leak or dial upstream DNS. Return empty NOERROR.
        return build_dns_response(data, ip4=None, ip6=None, txt=None)

    async def _direct_http(self, reader, writer, kind):
        head = await reader.readuntil(b'\r\n\r\n')
        match = _HTTP_REQ.match(head)
        if not match:
            self.event(f'{kind} rejected_http')
            writer.write(b'HTTP/1.0 403 Forbidden\r\nContent-Length: 0\r\n\r\n')
            return
        seq_hex = match[1].decode('ascii')
        self.record(int(seq_hex, 16), kind, False, 'direct')
        body = f'dir:{seq_hex}'.encode('ascii')
        writer.write(f'HTTP/1.0 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode('ascii') + body)

    async def _serve_doh(self, reader, writer, label):
        await _start_tls(writer, self.authority.exit_tls)
        while True:
            try:
                req = await asyncio.wait_for(_read_http_request(reader), 6)
            except (EOFError, asyncio.IncompleteReadError, TimeoutError, OSError):
                return
            if req is None:
                return
            method, path, headers, body = req
            parsed_url = urlsplit(path)
            if parsed_url.path != '/dns-query':
                writer.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                await writer.drain()
                return
            if method == 'GET':
                raw_b64 = parse_qs(parsed_url.query).get('dns', [''])[0]
                pad = '=' * (-len(raw_b64) % 4)
                query = base64.urlsafe_b64decode(raw_b64 + pad) if raw_b64 else b''
            elif method == 'POST':
                query = body
            else:
                writer.write(b'HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                await writer.drain()
                return
            reply = self.handle_dns(query, via=True, server_label=label, kind='dns')
            if reply is None:
                writer.write(b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                await writer.drain()
                return
            keep = headers.get('connection', '').lower() != 'close'
            conn_hdr = 'keep-alive' if keep else 'close'
            writer.write(
                f'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\n'
                f'Content-Length: {len(reply)}\r\nConnection: {conn_hdr}\r\n\r\n'.encode('ascii') + reply
            )
            await writer.drain()
            if not keep:
                return

    async def _serve_health(self, reader, writer, label):
        await _start_tls(writer, self.authority.exit_tls)
        self.event(f'{label} health_tls')
        while True:
            try:
                req = await asyncio.wait_for(_read_http_request(reader), 6)
            except (EOFError, asyncio.IncompleteReadError, TimeoutError, OSError):
                return
            if req is None:
                return
            _method, path, headers, _body = req
            keep = headers.get('connection', '').lower() != 'close'
            conn_hdr = 'keep-alive' if keep else 'close'
            if path.startswith('/generate_204'):
                self.event(f'{label} health_204')
                writer.write(f'HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: {conn_hdr}\r\n\r\n'.encode('ascii'))
            else:
                writer.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                await writer.drain()
                return
            await writer.drain()
            if not keep:
                return

    async def _trojan(self, reader, writer, label):
        if self._silent:
            self.event(f'{label} silent')
            await asyncio.Event().wait()
        try:
            await _start_tls(writer, self.authority.server_tls)
        except (OSError, EOFError) as exc:
            self.event(f'{label} tls_err {type(exc).__name__}')
            return
        header = await reader.readexactly(58)
        if header != self.headers[label]:
            self.event(f'{label} bad_auth')
            return
        cmd = (await reader.readexactly(1))[0]
        target_host, target_port = await _read_trojan_target(reader)
        crlf = await reader.readexactly(2)
        if crlf != b'\r\n':
            self.event(f'{label} bad_crlf')
            return

        if cmd == 1:
            if target_host == HEALTH_HOST and target_port == 443:
                return await self._serve_health(reader, writer, label)
            if target_host in DOH_IPS and target_port == 443:
                return await self._serve_doh(reader, writer, label)
            if target_port == self.web_port and (
                    target_host in (SITE_IP, SITE_IP6_LINUX, SITE_IP6_PUBLIC, SITE_HOST) or target_host.endswith('.' + ZONE)):
                req_head = await reader.readuntil(b'\r\n\r\n')
                match = _HTTP_REQ.match(req_head)
                if not match:
                    self.event(f'{label} bad_http')
                    writer.write(b'HTTP/1.0 403 Forbidden\r\nContent-Length: 0\r\n\r\n')
                    return
                seq_hex = match[1].decode('ascii')
                self.record(int(seq_hex, 16), 'tcp', True, label)
                body = f'via:{label}:{seq_hex}'.encode('ascii')
                writer.write(
                    f'HTTP/1.0 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode('ascii') + body
                )
                return
            self.event(f'{label} rejected_tcp {target_host}:{target_port}')
            return

        if cmd == 3:
            self.event(f'{label} udp_tunnel')
            while True:
                try:
                    uhost, uport = await asyncio.wait_for(_read_trojan_target(reader), 8)
                except (EOFError, asyncio.IncompleteReadError, TimeoutError):
                    return
                length = int.from_bytes(await reader.readexactly(2), 'big')
                crlf = await reader.readexactly(2)
                if crlf != b'\r\n' or length > MAX_DNS_SIZE:
                    self.event(f'{label} bad_udp_frame')
                    return
                payload = await reader.readexactly(length)
                if uport == self.udp_port and (uhost == SITE_IP or uhost == SITE_HOST or uhost.endswith('.' + ZONE)):
                    match = re.fullmatch(rb'([0-9a-f]{8})', payload.strip())
                    if match:
                        seq_hex = match[1].decode('ascii')
                        self.record(int(seq_hex, 16), 'udp', True, label)
                        reply = f'via:{label}:{seq_hex}'.encode('ascii')
                        writer.write(_encode_trojan_addr(uhost, uport) + struct.pack('!H', len(reply)) + b'\r\n' + reply)
                        await writer.drain()
                elif uport == DNS_PORT and (uhost == SITE_IP or uhost in DOH_IPS or uhost.endswith('.' + ZONE)):
                    reply = self.handle_dns(payload, via=True, server_label=label, kind='dns')
                    if reply:
                        writer.write(_encode_trojan_addr(uhost, uport) + struct.pack('!H', len(reply)) + b'\r\n' + reply)
                        await writer.drain()
                else:
                    self.event(f'{label} rejected_udp {uhost}:{uport}')
            return

        self.event(f'{label} bad_cmd {cmd}')


# ---------------------------------------------------------------- standalone CLI for Linux netns

async def _serve_cli(args):
    faulthandler.enable(file=sys.stderr)
    faulthandler.dump_traceback_later(15, repeat=True, file=sys.stderr)
    authority = Authority(args.ca_dir)
    direct_ips = tuple(args.direct_ip or ())
    peer = Peer(
        authority,
        bind_ip=args.bind_ip,
        ports={'server-a': args.port_a, 'server-b': args.port_b},
        direct_ips=direct_ips,
        direct_ip6=args.direct_ip6,
        web_port=args.web_port,
        udp_port=args.udp_port,
        dns_port=args.dns_port,
    )
    async with peer:
        ready = {
            'event': 'ready',
            'bind_ip': peer.bind_ip,
            'ports': peer.ports,
            'links': peer.links(),
            'root_path': str(authority.root_path),
            'cert_sha1': authority.cert_sha1,
        }
        print(json.dumps(ready), flush=True)
        faulthandler.cancel_dump_traceback_later()

        loop = asyncio.get_running_loop()
        while True:
            line = await loop.run_in_executor(None, sys.stdin.readline, 8192)
            if not line:
                break
            req = json.loads(line)
            cmd = req.get('cmd')
            if cmd == 'stop':
                print(json.dumps({'ok': True}), flush=True)
                break
            if cmd == 'silence':
                await peer.silence()
                print(json.dumps({'ok': True}), flush=True)
            elif cmd == 'down_all':
                await peer.down_all()
                print(json.dumps({'ok': True, 'up': peer.up_flags}), flush=True)
            elif cmd == 'up_all':
                await peer.up_all()
                print(json.dumps({'ok': True, 'up': peer.up_flags}), flush=True)
            elif cmd == 'down':
                await peer.down(req['label'])
                print(json.dumps({'ok': True, 'up': peer.up_flags}), flush=True)
            elif cmd == 'up':
                await peer.up(req['label'])
                print(json.dumps({'ok': True, 'up': peer.up_flags}), flush=True)
            elif cmd == 'stats':
                since = int(req.get('since', 0))
                rows, total = peer.events_since(since)
                print(json.dumps({
                    'ok': True,
                    'rows': rows,
                    'total': total,
                    'summary': peer.summary(),
                    'failure': peer.failure,
                    'up': peer.up_flags,
                }), flush=True)
            else:
                print(json.dumps({'ok': False, 'error': f'unknown cmd {cmd}'}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--ca-dir', type=Path, required=True)
    parser.add_argument('--bind-ip', default=SERVER_IP)
    parser.add_argument('--port-a', type=int, default=0)
    parser.add_argument('--port-b', type=int, default=0)
    parser.add_argument('--direct-ip', action='append', default=[])
    parser.add_argument('--direct-ip6', default=None)
    parser.add_argument('--web-port', type=int, default=WEB_PORT)
    parser.add_argument('--udp-port', type=int, default=UDP_PORT)
    parser.add_argument('--dns-port', type=int, default=DNS_PORT)
    args = parser.parse_args()
    if not args.serve:
        parser.error('--serve is required')
    asyncio.run(_serve_cli(args))


if __name__ == '__main__':
    main()
