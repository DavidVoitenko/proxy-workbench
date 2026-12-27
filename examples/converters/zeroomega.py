#!/usr/bin/env python3
"""Convert Proxy Workbench ``proxies.txt`` lines into a ZeroOmega backup file.

Usage:
    python examples/converters/zeroomega.py proxies.txt

ZeroOmega (the successor of SwitchyOmega) reads the file through
Import/Export -> Restore from file. Restoring replaces the profiles that are
already there, so export your current profiles first if you want to keep them.

HTTP logins and passwords are stored in plain text in the profile's
``auth`` block. Keep the backup private. Chrome does not support SOCKS
authentication, so SOCKS URLs with a login are skipped.
"""

from __future__ import annotations

import ipaddress
import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote, urlsplit

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")

_SUPPORTED_SCHEMES = frozenset({"http", "socks5", "socks4"})
_PROFILE_COLOR = "#99ccee"


def _parse(raw):
    line = raw.strip()
    if not line or any(not ch.isprintable() or ch.isspace() or ch in "?#\\" for ch in line):
        return None
    try:
        parsed = urlsplit(line)
        scheme, host, port = parsed.scheme, parsed.hostname, parsed.port
        if scheme not in _SUPPORTED_SCHEMES or not host or not port or parsed.path not in ("", "/"):
            return None
        # Numeric hosts include legacy forms such as 0x0. Accept only
        # standard IP literals so different clients read the same address.
        if ":" in host or re.fullmatch(r"[0-9]+|0x[0-9a-f]+", host.rsplit(".", 1)[-1]):
            address = ipaddress.ip_address(host)
            if "%" in host or address.is_unspecified:
                return None
            endpoint = parsed.netloc.rpartition("@")[2].lower()
            if address.version == 6 and not endpoint.startswith(f"[{host}]:"):
                return None
            # ZeroOmega constructs PAC results by appending ":port" to host.
            host = f"[{address}]" if address.version == 6 else str(address)
        elif ("[" in parsed.netloc or len(host) > 253
              or not all(_LABEL.fullmatch(label) for label in host.split("."))):
            return None

        username, password = None, ""
        if "@" in parsed.netloc:
            if scheme != "http" or not parsed.username or parsed.netloc.count("@") != 1:
                return None
            if re.search(r"%(?![0-9a-fA-F]{2})", parsed.netloc):
                return None
            username = unquote(parsed.username, errors="strict")
            password = unquote(parsed.password or "", errors="strict")
            if ":" in username or not (username + password).isprintable():
                return None
    except ValueError:
        return None
    return scheme, host, port, username, password


def _document(lines: Iterable[str]) -> dict[str, object]:
    document: dict[str, object] = {"schemaVersion": 2}
    seen = set()
    for raw in lines:
        item = _parse(raw)
        if item is None or item in seen:
            continue
        seen.add(item)
        scheme, host, port, username, password = item
        name = f"p{len(seen)}"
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
                    "password": password,
                }
            }
        document[f"+{name}"] = profile
    return document


def convert(lines: Iterable[str]) -> str:
    """Return one fixed profile per distinct proxy, including its HTTP login."""
    return json.dumps(_document(lines), indent=2)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    usage = "Usage: python examples/converters/zeroomega.py <proxies.txt>"
    if args in (["-h"], ["--help"]):
        print(usage)
        print("Write a ZeroOmega backup. HTTP passwords are saved in plain text.")
        return 0
    if len(args) != 1:
        print(usage, file=sys.stderr)
        return 2
    try:
        with Path(args[0]).open(encoding="utf-8-sig") as source:
            document = _document(source)
    except (OSError, UnicodeError):
        print("Error: cannot read the proxy list as UTF-8", file=sys.stderr)
        return 1
    # Restoring a schema-only file would erase the user's existing profiles.
    if len(document) == 1:
        print("Error: no usable proxies found, so no backup was made", file=sys.stderr)
        return 1
    print(json.dumps(document, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
