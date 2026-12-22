#!/usr/bin/env python3
"""Convert Proxy Workbench ``proxies.txt`` lines into Quantumult X config format.

Usage:
    python examples/converters/quantumult.py proxies.txt
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import urlsplit

_SUPPORTED_SCHEMES = frozenset({"http", "socks5"})


def convert(lines: Iterable[str]) -> str:
    """Return a Quantumult X ``[server_local]`` section for supported proxy URLs.

    Only ``http`` and ``socks5`` entries are emitted; blank lines, ``socks4``,
    and other unsupported or incomplete lines are skipped.
    """
    entries: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        parsed = urlsplit(line)
        scheme = parsed.scheme.lower()
        if scheme not in _SUPPORTED_SCHEMES:
            continue
        try:
            host = parsed.hostname
            port = parsed.port
        except ValueError:
            continue
        if not host or port is None:
            continue
        endpoint = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
        tag = f"p{len(entries) + 1}"
        entries.append(
            f"{scheme}={endpoint}, fast-open=false, udp-relay=false, tag={tag}"
        )
    return "\n".join(["[server_local]", *entries]) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        sys.stderr.write("Usage: python examples/converters/quantumult.py <proxies.txt>\n")
        return 2
    path = Path(args[0])
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        sys.stderr.write(f"Error reading {path}: {exc}\n")
        return 1
    sys.stdout.write(convert(content.splitlines()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
