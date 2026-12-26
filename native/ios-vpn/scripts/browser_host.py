#!/usr/bin/env python3
"""Run the browser's real Foundation proxy configuration against the local fixture."""
from __future__ import annotations

import asyncio
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from browser_probe import serve

ROOT = Path(__file__).resolve().parents[1]


async def expect_signal(reader: asyncio.StreamReader, expected: bytes) -> None:
    # libXray can print deprecation warnings on stdout even for a valid test config.
    for _ in range(32):
        line = await reader.readline()
        if line == expected:
            return
        if not (b"[Warning]" in line and b"common/errors:" in line):
            raise RuntimeError(f"Expected {expected!r}, got {line[:100]!r}")
    raise RuntimeError("Too many libXray warnings")


async def check(executable: Path) -> None:
    visited: set[str] = set()
    direct = asyncio.Event()

    def trap(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        direct.set()
        writer.close()

    async def proxy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await asyncio.wait_for(serve(reader, writer, visited), timeout=12)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass

    async with await asyncio.start_server(trap, "127.0.0.1", 0) as listener:
        async with await asyncio.start_server(proxy, "127.0.0.1", 0, limit=16384) as server:
            child = await asyncio.create_subprocess_exec(
                str(executable), str(server.sockets[0].getsockname()[1]), str(listener.sockets[0].getsockname()[1]),
                cwd=executable.parent, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
            try:
                await asyncio.wait_for(expect_signal(child.stdout, b"loaded\n"), timeout=30)
                if visited != {"probe.invalid"}:
                    raise RuntimeError(f"Local proxy check failed: visited={visited}")
                server.close()
                await server.wait_closed()
                child.stdin.write(b"stopped\n")
                await child.stdin.drain()
                child.stdin.close()
                await asyncio.wait_for(expect_signal(child.stdout, b"blocked\n"), timeout=20)
                await asyncio.wait_for(child.wait(), timeout=10)
                if direct.is_set() or child.returncode != 0:
                    raise RuntimeError(f"Direct={direct.is_set()}, exit={child.returncode}")
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
    print("PASS: URLSession used authenticated SOCKS with a hostname and stopped when the proxy stopped")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        binary = Path(work) / "browser-host"
        flags = []
        if sys.argv[1:] == ["--core"]:
            framework, = (ROOT / "Frameworks/LibXray.xcframework").glob("macos-*/LibXray.framework")
            flags = ["-D", "BROWSER", "-F", framework.parent, "-framework", "LibXray", "-lresolv",
                     ROOT / "Browser/BrowserCore.swift"]
        elif sys.argv[1:]:
            raise SystemExit("Expected --core or no arguments")
        target = f"{platform.machine()}-apple-macos" + ("15.0" if flags else "14.0")
        subprocess.run(["xcrun", "swiftc", "-swift-version", "5", "-target", target,
                        *flags, *sorted((ROOT / "Shared").glob("*.swift")), ROOT / "Browser/BrowserDownload.swift",
                        ROOT / "scripts/browser_host.swift",
                        "-o", binary], check=True, timeout=120)
        asyncio.run(check(binary))
        if flags:
            print("PASS: BrowserCore started libXray, forwarded to the local SOCKS fixture and stopped")
