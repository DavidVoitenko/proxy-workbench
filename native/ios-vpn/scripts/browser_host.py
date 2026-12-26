#!/usr/bin/env python3
"""Run the browser's real Foundation proxy configuration against the local fixture."""
from __future__ import annotations

import asyncio
from pathlib import Path
import platform
import subprocess
import tempfile

from browser_probe import serve

ROOT = Path(__file__).resolve().parents[1]


async def check(executable: Path) -> None:
    visited: set[str] = set()
    direct = asyncio.Event()

    def trap(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        direct.set()
        writer.close()

    async def proxy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await asyncio.wait_for(serve(reader, writer, visited), timeout=12)

    async with await asyncio.start_server(trap, "127.0.0.1", 0) as listener:
        async with await asyncio.start_server(proxy, "127.0.0.1", 0, limit=16384) as server:
            child = await asyncio.create_subprocess_exec(
                str(executable), str(server.sockets[0].getsockname()[1]), str(listener.sockets[0].getsockname()[1]),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
            try:
                first = await asyncio.wait_for(child.stdout.readline(), timeout=20)
                if first != b"loaded\n" or visited != {"probe.invalid"}:
                    raise RuntimeError(f"Local proxy check failed: {first[:80]!r}")
                server.close()
                await server.wait_closed()
                output, _ = await asyncio.wait_for(child.communicate(b"stopped\n"), timeout=20)
                if direct.is_set() or child.returncode != 0 or output != b"blocked\n":
                    raise RuntimeError(f"Direct={direct.is_set()}, exit={child.returncode}")
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
    print("PASS: URLSession used authenticated SOCKS with a hostname and stopped when the proxy stopped")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        binary = Path(work) / "browser-host"
        subprocess.run(["xcrun", "swiftc", "-swift-version", "5", "-target", f"{platform.machine()}-apple-macos14.0",
                        *sorted((ROOT / "Shared").glob("*.swift")), ROOT / "scripts/browser_host.swift",
                        "-o", binary], check=True, timeout=120)
        asyncio.run(check(binary))
