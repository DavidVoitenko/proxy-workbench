#!/usr/bin/env python3
"""Convert Proxy Workbench ``proxies.txt`` lines into a ZeroOmega backup file.

Usage:
    python examples/converters/zeroomega.py proxies.txt

ZeroOmega (the successor of SwitchyOmega) reads the file through
Import/Export -> Restore from file. Restoring replaces the profiles that are
already there, so export your current profiles first if you want to keep them.

A line with a login keeps it for HTTP proxies: ZeroOmega stores it in the
profile's ``auth`` block, so the proxy answers with credentials instead of a
407. SOCKS proxies have no login field in Chrome, so lines with a login on a
SOCKS scheme are skipped rather than imported without it.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote, urlsplit

_SUPPORTED_SCHEMES = frozenset({"http", "socks5", "socks4"})
_PROFILE_COLOR = "#99ccee"


def convert(lines: Iterable[str]) -> str:
    """Return a ZeroOmega backup document with one fixed profile per proxy line."""
    document: dict[str, object] = {"schemaVersion": 2}
    count = 0
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        try:
            parsed = urlsplit(line)
            host = parsed.hostname
            port = parsed.port
        except ValueError:
            continue
        scheme = parsed.scheme.lower()
        if scheme not in _SUPPORTED_SCHEMES or not host or not port:
            continue
        username = unquote(parsed.username) if parsed.username is not None else None
        password = unquote(parsed.password or "")
        if username is not None and scheme.startswith("socks"):
            continue
        count += 1
        name = f"p{count}"
        profile: dict[str, object] = {
            "name": name,
            "profileType": "FixedProfile",
            "color": _PROFILE_COLOR,
            "fallbackProxy": {
                "scheme": scheme,
                "host": host,
                "port": port,
            },
            "bypassList": [],
        }
        if username is not None:
            profile["auth"] = {
                "fallbackProxy": {
                    "username": username,
                    "password": password or "",
                }
            }
        document[f"+{name}"] = profile
    return json.dumps(document, indent=2)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        sys.stderr.write("Usage: python examples/converters/zeroomega.py <proxies.txt>\n")
        return 2
    path = Path(args[0])
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        sys.stderr.write(f"Error reading {path}: {exc}\n")
        return 1
    print(convert(content.splitlines()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
