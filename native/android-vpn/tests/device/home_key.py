#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""The phone as a guest of a home without an open port: give the code of such a home to a --test-only package on an emulator.

    home_key.py APK SERIAL

The same way as open_key.py, only the key leads to a meeting point and not to a server. The home, the meeting point and the two
servers that tell everybody his address are on this machine, so nothing outside is asked. The emulator stands behind the address
translation of its own, as a phone does behind a router.
"""
from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
import socket
import struct
import sys
import threading

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "packaging")]
import open_key
import release_start
import remote
from proxy_workbench.unblock.nodes import links
from proxy_workbench.unblock.servers import server
from proxy_workbench.unblock.sharing import meeting

#: This machine as an emulator sees it.
HOST = "10.0.2.2"


def stun(shown=None):
    """A server that says where a datagram came from, or a fixed address: the phone finds this machine only under HOST."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))

    def serve():
        while True:
            data, peer = sock.recvfrom(1500)
            if len(data) >= 20 and data[:2] == b"\0\1":
                raw = bytes(a ^ b for a, b in zip(socket.inet_aton(shown or peer[0]), b"\x21\x12\xa4\x42"))
                sock.sendto(b"\1\1\0\x0c" + data[4:20] + struct.pack("!HHBBH", 0x20, 8, 0, 1, peer[1] ^ 0x2112) + raw, peer)
    threading.Thread(target=serve, daemon=True).start()
    return sock.getsockname()[1]


class Home(release_start.Server):
    """In the place of the server of that check. The listener and the code are the ones that the program makes."""

    def key(self, host):
        realm = {**self.point.options(), "server-url": f"http://{host}:{self.port}", "stun-servers": [f"{host}:{stun()}" for _ in range(2)]}
        node = meeting.node(self.point, self.plan, "phone")
        # Without a certificate that the emulator knows, this meeting point speaks plain HTTP. The app itself makes only HTTPS.
        return links.to_link(node.replace(server=host, port=self.port, realm_opts=realm))

    @contextmanager
    def open(self):
        self.plan = replace(server.create_plan(HOST, cover="cover.example", users=["phone"]), hysteria_port=443)
        self.point = meeting.Point()
        listeners = json.loads(server.render_server(self.plan)["config.yaml"])
        meeting.listen(listeners, self.point, release_start.free_port())
        with release_start.page() as (site, self.text, self.seen):
            self.page, self.port = f"http://{release_start.NAME}:{site}/", release_start.free_port()
            home, = listeners["listeners"]
            home["realm-opts"].update({"server-url": f"http://127.0.0.1:{self.port}", "stun-servers": [f"127.0.0.1:{stun(HOST)}" for _ in range(2)]})
            with release_start.running(self.core, self.port, **{
                    "log-level": "info", "rules": [f"DOMAIN,{release_start.NAME},DIRECT", f"DOMAIN,{release_start.CHECKED},DIRECT", "MATCH,REJECT"],
                    "listeners": [{"name": "meeting", "type": "hysteria2-realm", "listen": "127.0.0.1", "port": self.port,
                                   "token": self.point.token}, home]}) as self.log:
                yield self


if __name__ == "__main__":
    remote.require(len(sys.argv) == 3, __doc__)
    release_start.Server = Home
    open_key.main(*sys.argv[1:])
