#!/usr/bin/env python3
"""Exercise the actual simulator WebKit stack using a closed, authenticated SOCKS fixture."""
from __future__ import annotations

import asyncio
from pathlib import Path
import subprocess
import sys
import time

BUNDLE = "org.proxyworkbench.browser"
PAGE = b"""<!doctype html><title>Workbench proxy test</title>
<meta name=viewport content="width=device-width, initial-scale=1">
<h1>Proxy Workbench</h1><p>Local proxy test</p>
<iframe hidden srcdoc="<script>parent.frameProtected = typeof RTCPeerConnection === 'undefined'</script>"></iframe>
<script src="http://assets.invalid/ok.js"></script>"""


def simctl(*args: str) -> str:
    return subprocess.check_output(["xcrun", "simctl", *args], text=True, timeout=40).strip()


class DirectTrap:
    """Count any direct TCP connection, even if the page cannot read its response."""

    def __init__(self):
        self.connections = 0

    async def __call__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        try:
            await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\nConnection: close\r\n\r\ndirect")
            await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()
            await writer.wait_closed()


async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, visited: set[str]) -> None:
    read = reader.readexactly
    try:
        version, count = await read(2)
        if version != 5 or 2 not in await read(count):
            raise ValueError("SOCKS authentication not offered")
        writer.write(b"\x05\x02")
        version, size = await read(2)
        if version != 1 or size != 36:
            raise ValueError("Missing proxy user")
        await read(size)
        size = (await read(1))[0]
        if size != 36:
            raise ValueError("Missing proxy password")
        await read(size)
        writer.write(b"\x01\x00")
        if await read(4) != b"\x05\x01\x00\x03":
            raise ValueError("WebKit did not hand the hostname to SOCKS")
        host = (await read((await read(1))[0])).decode("ascii")
        if host not in ("probe.invalid", "assets.invalid") or int.from_bytes(await read(2), "big") != 80:
            raise ValueError("Unexpected destination")
        writer.write(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x50")
        request = await reader.readuntil(b"\r\n\r\n")
        visited.add(host)
        if request.startswith(b"GET /too-large "):
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\n"
                         b"Content-Length: 67108865\r\nConnection: close\r\n\r\n" + bytes(32768))
            await writer.drain()
            await asyncio.wait_for(reader.read(1), timeout=10)
            return
        mime, data = ("text/html", PAGE) if host == "probe.invalid" else ("text/javascript", b"window.viaProxy=true")
        writer.write((f"HTTP/1.1 200 OK\r\nContent-Type: {mime}\r\nContent-Length: {len(data)}\r\n"
                      "Connection: close\r\nCache-Control: no-store\r\n\r\n").encode() + data)
        await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()


async def run(device: str, folder: Path) -> None:
    visited: set[str] = set()
    trap = DirectTrap()
    failures: list[str] = []

    async def proxy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await asyncio.wait_for(serve(reader, writer, visited), timeout=15)
        except (ValueError, asyncio.LimitOverrunError, asyncio.TimeoutError) as error:
            failures.append(str(error))
        except (ConnectionError, asyncio.IncompleteReadError):
            pass  # WebKit can abandon speculative sockets.

    async def wait_for(name: str) -> None:
        deadline = time.monotonic() + 55
        while time.monotonic() < deadline:
            failure = next(documents.glob("probe-failure*"), None)
            if trap.connections or failures or failure:
                raise RuntimeError(f"WebKit probe failed: {failure}, direct={trap.connections}, "
                                   f"visited={visited}, errors={failures[:3]}")
            if (documents / name).exists():
                return
            await asyncio.sleep(0.1)
        raise TimeoutError(f"{name}, visited={visited}")

    documents = Path(simctl("get_app_container", device, BUNDLE, "data")) / "Documents"
    if any(documents.glob("probe-*")):
        raise RuntimeError("Probe requires a fresh simulator")
    async with await asyncio.start_server(trap, "127.0.0.1", 0, limit=16384) as listener:
        async with await asyncio.start_server(proxy, "127.0.0.1", 0, limit=16384) as server:
            simctl("launch", "--terminate-running-process", device, BUNDLE, "--screen", "browser",
                   "--probe", str(server.sockets[0].getsockname()[1]), str(listener.sockets[0].getsockname()[1]),
                   "-AppleLanguages", "(en)", "-AppleLocale", "en_US")
            await wait_for("probe-loaded")
            if visited != {"probe.invalid", "assets.invalid"}:
                raise RuntimeError("Page or script did not pass through the proxy")
            simctl("io", device, "screenshot", str(folder / "browser-proxy.png"))
        (documents / "probe-stop").touch()
        await wait_for("probe-blocked")
        simctl("io", device, "screenshot", str(folder / "browser-no-proxy.png"))
        if trap.connections:
            raise RuntimeError("Direct TCP connection after proxy shutdown")
        print("PASS: waiting, restore, filter toggle, private tab, bookmark, authenticated SOCKS names, "
              "subresource, WebRTC in two frames, no direct fallback")


if __name__ == "__main__":
    try:
        asyncio.run(run(sys.argv[1], Path(sys.argv[2])))
    finally:
        subprocess.run(["xcrun", "simctl", "terminate", sys.argv[1], BUNDLE], timeout=40)
