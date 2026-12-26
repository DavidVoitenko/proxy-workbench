# SPDX-License-Identifier: GPL-3.0-only
"""Closed synthetic TCP, UDP, DNS and TLS endpoints in the guest's peer namespace."""
import json
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time

V4, V6 = "93.184.216.36", "2001:db8:24::36"
DNS = "93.184.216.38"


class Endpoint(socketserver.BaseRequestHandler):
    def record(self, protocol, tag):
        # One write avoids blending replies from concurrent IPv4 and IPv6 requests.
        os.write(1, f"PEER {protocol} {self.client_address[0]} {tag}\n".encode())

    def echo(self, data, protocol):
        if not re.fullmatch(rb"[a-z0-9_.-]{3,75}", data):
            raise ValueError("Unexpected lab marker")
        self.record(protocol, data.decode())
        return data + b" " + self.client_address[0].encode()


class Echo(Endpoint):
    def handle(self):
        self.request.settimeout(5)
        tag = self.request.makefile("rb").readline(100).strip()
        self.request.sendall(self.echo(tag, "TCP") + b"\n")


class Datagram(Endpoint):
    def handle(self):
        tag, sock = self.request
        sock.sendto(self.echo(tag, "UDP"), self.client_address)


class Resolver(Endpoint):
    def handle(self):
        tcp = not isinstance(self.request, tuple)
        if tcp:
            sock = self.request
            sock.settimeout(5)
            stream = sock.makefile("rb")
            size = stream.read(2)
            if len(size) != 2:
                return
            data = stream.read(int.from_bytes(size, "big"))
        else:
            data, sock = self.request
        answer = self.answer(data)
        if not answer:
            return
        name, reply = answer
        if name:
            self.record("DNS_TCP" if tcp else "DNS_UDP", name)
        if tcp:
            sock.sendall(struct.pack("!H", len(reply)) + reply)
        else:
            sock.sendto(reply, self.client_address)

    @staticmethod
    def answer(data):
        if len(data) < 17 or data[4:6] != b"\x00\x01":
            return
        end, labels = 12, []
        while end < len(data) and data[end]:
            size = data[end]
            if size > 63 or end + size >= len(data):
                return
            labels.append(data[end + 1:end + size + 1])
            end += size + 1
        if end + 5 > len(data):
            return
        name = b".".join(labels).lower()
        kind = int.from_bytes(data[end + 1:end + 3], "big")
        result = None
        if not name and kind == 2:
            result = b"\x02ns\x07invalid\x00"
        elif re.fullmatch(rb"[a-z0-9-]+\.lab241\.test", name):
            if kind == 1:
                result = socket.inet_pton(socket.AF_INET, V4)
            if kind == 28:
                result = socket.inet_pton(socket.AF_INET6, V6)
        reply = data[:2] + struct.pack("!HHHHH", 0x8180 if result else 0x8183, 1, int(result is not None), 0, 0)
        reply += data[12:end + 5]
        if result:
            reply += b"\xc0\x0c" + struct.pack("!HHIH", kind, 1, 1, len(result)) + result
        return (name.decode() or "ROOT_NS") if result else None, reply


def serve(kind, ip, port, handler):
    class Server(kind):
        address_family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        daemon_threads = True
        allow_reuse_address = True

    server = Server((ip, port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()


def config(keys):
    listeners, routes, exits = [], [], []
    for i, key in enumerate(keys):
        source, target = "lab" + str(i), "out" + str(i)
        tls = dict(enabled=True, server_name="gateway.invalid",
                   certificate_path="server.pem", key_path="server.key")
        listeners.append(dict(type="trojan", listen="93.184.216.34", listen_port=18443 + i,
                              tag=source, users=[dict(password=key)], tls=tls))
        last = str(41 + i % 2)
        exits.append(dict(type="direct", tag=target, inet4_bind_address="93.184.216." + last,
                          inet6_bind_address="2001:db8:24::" + last))
        routes.append(dict(inbound=[source], ip_cidr=[V4 + "/32", V6 + "/128"],
                           port=[18080, 18081], action="route", outbound=target))
        routes.append(dict(inbound=[source], ip_cidr=[DNS + "/32"], port=[53],
                           action="route", outbound=target))
    routes.append(dict(action="reject"))
    return dict(log=dict(level="debug", timestamp=False), inbounds=listeners,
                outbounds=exits, route=dict(rules=routes))


def main():
    if not __debug__ or sys.platform != "linux" or os.geteuid() != 0:
        raise RuntimeError("Requires the disposable guest")
    assert Path("/scripts/mode").read_text() == "test"
    assert set(os.listdir("/sys/class/net")) == {"lo", "testwan"}
    assert not subprocess.check_output(["ip", "route", "show", "default"])
    assert not subprocess.check_output(["ip", "-6", "route", "show", "default"])
    os.umask(0o077)
    os.chdir("/tmp/network")
    for ip in (V4, V6):
        serve(socketserver.ThreadingTCPServer, ip, 18080, Echo)
        serve(socketserver.ThreadingUDPServer, ip, 18081, Datagram)
    serve(socketserver.ThreadingTCPServer, DNS, 53, Resolver)
    serve(socketserver.ThreadingUDPServer, DNS, 53, Resolver)
    keys = [secrets.token_urlsafe(23) for _ in range(3)]
    Path("creds").write_text("\n".join(keys) + "\n")
    with open("server.log", "wb") as log:
        core = subprocess.Popen(["./sing-box", "run", "-c", "stdin"], stdin=subprocess.PIPE,
                                stdout=log, stderr=subprocess.STDOUT)
        core.stdin.write(json.dumps(config(keys)).encode())
        core.stdin.close()
        for _ in range(100):
            if core.poll() is not None:
                raise RuntimeError("TLS fixture stopped")
            table = Path("/proc/net/tcp").read_text()
            if all(f":{port:04X} " in table for port in range(18443, 18446)):
                break
            time.sleep(0.05)
        else:
            core.terminate()
            raise TimeoutError("TLS fixture did not start")
        Path("ready").write_text("yes")
        print("PEER_READY", flush=True)
        core.wait()


if __name__ == "__main__":
    main()
