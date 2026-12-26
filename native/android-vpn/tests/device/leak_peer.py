# SPDX-License-Identifier: GPL-3.0-only
"""Loopback HTTP, DNS and a restricted TLS Trojan peer for the Android emulator."""
import asyncio
from collections import Counter, deque
import hashlib
from pathlib import Path
import re
import secrets
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "guest"))
from peer import DNS, Resolver

LOCAL = "127.0.0.1"
HOST = "10.0.2.2"
SERVER = "93.184.216.34"  # Same synthetic pool address as guest/TunnelCheck.java.
VIA = b"via "              # Added only on the hop from the peer to the site, never by Android.
HTTP = rb"GET /([0-9a-f]{8}) HTTP/1\.0\r\n\r\n"
REPLY = b"HTTP/1.0 200 OK\r\nContent-Length: 8\r\n\r\n"
WORKERS = 64
# A retained TUN can release both probes from every 200 ms tick of a 75 s recovery at once.
BURST = 750


def address(ip, port):
    return b"\x01" + socket.inet_aton(ip) + struct.pack("!H", port)


def certificate():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=gateway.invalid", "-addext", "subjectAltName=DNS:gateway.invalid",
                        "-keyout", "peer.key", "-out", "peer.pem"], cwd=tmp, check=True, timeout=10,
                       stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        context.load_cert_chain(Path(tmp, "peer.pem"), Path(tmp, "peer.key"))
        with Path(tmp, "peer.pem").open("rb") as public:
            return context, public.read(4096)


class Peer(asyncio.DatagramProtocol):
    def __init__(self):
        self.tls, self.pem = certificate()
        self.issued = int(time.time())
        self.password = secrets.token_hex(16).encode()
        self.header = hashlib.sha224(self.password).hexdigest().encode() + b"\r\n"
        self.site = self.udp = self.server = self.relay = None
        self.port = 0
        self.checks = 0
        self.seen = []
        self.failure = ""
        self.peers = set()
        self.clients = set()
        self.events = deque(maxlen=4096)

    def event(self, name):
        self.events.append((time.monotonic(), name))

    def summary(self):
        now = time.monotonic()
        counts = Counter(name for at, name in self.events if now - at <= 20)
        recent = ", ".join(f"{name}={n}" for name, n in counts.items())
        return (f"Server / site last 20s | {recent or 'no requests'}\n"
                f"Total | DNS NS replies={self.checks}, site requests={len(self.seen)}, "
                f"peer error={self.failure or 'none'}")

    async def __aenter__(self):
        try:
            self.site = await self.listen(self.http, self.clients)
            self.web = self.site.sockets[0].getsockname()[1]
            self.udp, _ = await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: self, local_addr=(LOCAL, 0))
            self.dns = self.udp.get_extra_info("sockname")[1]
            self.relay = await self.listen(self.direct_dns, self.clients)
            self.relay_port = self.relay.sockets[0].getsockname()[1]
            await self.up()
            return self
        except BaseException:
            await self.close()
            raise

    async def __aexit__(self, *exc):
        await self.close()

    async def close(self):
        await self.down()
        if self.udp:
            self.udp.close()
        if self.relay:
            await self.stop(self.relay, self.clients)
        if self.site:
            await self.stop(self.site, self.clients)

    async def up(self):
        self.server = await self.listen(self.trojan, self.peers, self.port)
        self.port = self.server.sockets[0].getsockname()[1]
        self.event("server up")

    async def down(self):
        if self.server:
            self.event("server down")
            await self.stop(self.server, self.peers)
            self.server = None

    @staticmethod
    async def stop(server, tasks):
        server.close()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await server.wait_closed()

    async def listen(self, handler, tasks, port=0):
        endpoint = "server" if tasks is self.peers else "site"
        capacity = WORKERS + BURST if tasks is self.peers else WORKERS
        workers = asyncio.Semaphore(WORKERS)

        async def serve(reader, writer):
            try:
                async with asyncio.timeout(8), workers:
                    await handler(reader, writer)
                    await writer.drain()
            except (OSError, EOFError, ValueError) as error:
                self.event(f"{endpoint} {type(error).__name__}")  # Android drops sockets during outages.
            except Exception as error:
                self.failure = type(error).__name__
            finally:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), 1)
                except (OSError, TimeoutError):
                    writer.transport.abort()

        def accepted(reader, writer):
            if len(tasks) >= capacity:
                self.failure = "Too many local clients"
                writer.close()
                return
            if tasks is self.peers:
                self.event("server TCP")
                # Don't consume a fast ClientHello as plaintext before start_tls takes over.
                writer.transport.pause_reading()
            task = asyncio.create_task(serve(reader, writer))
            tasks.add(task)
            def finished(done):
                if done.cancelled():
                    writer.transport.abort()  # A stopped peer cannot wait for the remote TLS close.
                else:
                    writer.close()
                tasks.discard(done)
            task.add_done_callback(finished)

        return await asyncio.start_server(accepted, LOCAL, port, limit=1024, reuse_address=True, backlog=capacity)

    def record(self, addr, seq, udp, via):
        if len(self.seen) >= 12000:
            self.failure = "Too many site requests"
        else:
            self.seen.append((addr, 2 * seq + int(udp), via))
            self.event("site " + ("DNS" if udp else "TCP") + (" VPN" if via else " direct"))

    async def http(self, reader, writer):
        request = await reader.readuntil(b"\r\n\r\n")
        match = re.fullmatch(HTTP, request.removeprefix(VIA))
        if match:
            self.record(writer.get_extra_info("peername"), int(match[1], 16), False, request.startswith(VIA))
            writer.write(REPLY + match[1])
        else:
            self.event("site rejected HTTP")

    def datagram_received(self, data, addr):
        if len(data) > 512:
            self.event("site oversized DNS")
            return
        answer = Resolver.answer(data.removeprefix(VIA))
        if answer and re.fullmatch(r"[a-f0-9]{8}\.lab241\.test", answer[0] or ""):
            self.record(addr, int(answer[0][:8], 16), True, data.startswith(VIA))
            self.udp.sendto(answer[1], addr)
        else:
            self.event("site rejected DNS")

    async def query(self, packet):
        loop = asyncio.get_running_loop()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setblocking(False)
            await loop.sock_connect(sock, (LOCAL, self.dns))
            await loop.sock_sendall(sock, packet)
            return await loop.sock_recv(sock, 512)

    async def direct_dns(self, reader, writer):
        # adb reverse carries streams only. Deliver the exact datagram to the same UDP site, unmarked.
        packet = await reader.readexactly(38)
        if not packet.startswith(VIA):
            writer.write(await self.query(packet))

    async def trojan(self, reader, writer):
        # The same wire header as engine/main_test.go. No caller-supplied address is ever dialled.
        try:
            await writer.start_tls(self.tls, ssl_handshake_timeout=6)
        except (OSError, EOFError) as error:
            # Some clients reset the connection instead of sending a TLS alert.
            self.event(f"server TLS {getattr(error, 'reason', None) or type(error).__name__}")
            return
        self.event("server TLS OK")
        header = await reader.readexactly(68)
        if header[:58] != self.header or header[-2:] != b"\r\n":
            self.event("server rejected Trojan header")
            return
        command, target = header[58], header[59:66]
        if command == 1 and target == address(DNS, 53):
            self.event("server TCP DNS")
            size = int.from_bytes(await reader.readexactly(2), "big")
            if size <= 512:
                answer = Resolver.answer(await reader.readexactly(size))
                if answer and answer[0] == "ROOT_NS":
                    self.checks += 1
                    self.event("server NS reply")
                    writer.write(struct.pack("!H", len(answer[1])) + answer[1])
                    return
            self.event("server rejected DNS question")
        elif command == 1 and target == address(HOST, self.web):
            self.event("server TCP HTTP")
            request = await reader.readuntil(b"\r\n\r\n")
            if re.fullmatch(HTTP, request):
                response, site = await asyncio.open_connection(LOCAL, self.web, limit=512)
                try:
                    site.write(VIA + request)
                    writer.write(await response.readexactly(len(REPLY) + 8))
                finally:
                    site.close()
                    await site.wait_closed()
        elif command == 3:
            self.event("server UDP")
            frame = await reader.readexactly(11)
            size = int.from_bytes(frame[7:9], "big")
            if frame[:7] != address(HOST, 53) or size > 512 or frame[9:] != b"\r\n":
                self.event("server rejected UDP frame")
                return
            packet = await reader.readexactly(size)
            reply = await self.query(VIA + packet)
            writer.write(frame[:7] + struct.pack("!H", len(reply)) + b"\r\n" + reply)
        else:
            self.event("server rejected target")
