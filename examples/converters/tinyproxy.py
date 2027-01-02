#!/usr/bin/env python3
"""Convert proxy URL lines into a Tinyproxy configuration on loopback.

HTTP and SOCKS5 upstreams are supported. Only the first usable proxy is
written: Tinyproxy applies the last matching upstream rule, so multiple
unqualified upstreams would not provide failover. Safe, unreserved URL
credentials are accepted for authentication and written in plain text;
keep the generated configuration private.
"""

import ipaddress
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

_SCHEMES = {"http", "socks5"}
_CREDENTIAL = re.compile(r"[A-Za-z0-9._~-]+\Z")
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")


def _upstream(raw):
    line = raw.strip()
    # Configuration values are unquoted tokens. Reject comments, escaping,
    # whitespace and controls before URL parsing. Encoded credentials are
    # decoded and checked separately; encoded hosts are rejected below.
    if not line or any(
        not ch.isascii() or not ch.isprintable() or ch.isspace() or ch in "#?\\"
        for ch in line
    ):
        return None
    try:
        proxy = urlsplit(line)
        host, port = proxy.hostname, proxy.port
        if (proxy.scheme not in _SCHEMES or not host or not port
                or proxy.path not in ("", "/") or "%" in host):
            return None
        if ":" in host:
            address = ipaddress.IPv6Address(host)
            if address.is_unspecified or not proxy.netloc.rpartition("@")[2].lower().startswith(f"[{host}]:"):
                return None
            host = f"[{address}]"
        elif re.fullmatch(r"[0-9]+|0x[0-9a-f]+", host.rsplit(".", 1)[-1]):
            address = ipaddress.IPv4Address(host)
            if address.is_unspecified:
                return None
            host = str(address)
        elif ("[" in proxy.netloc or len(host) > 253
                or not all(_LABEL.fullmatch(label) for label in host.split("."))):
            return None
        login = ""
        if "@" in proxy.netloc:
            if proxy.netloc.count("@") != 1 or not proxy.username or not proxy.password:
                return None
            user = unquote(proxy.username, errors="strict")
            password = unquote(proxy.password, errors="strict")
            # Bound length for Tinyproxy's HTTP Basic and SOCKS5 credential
            # representations. Only unreserved ASCII tokens are emitted.
            if (not _CREDENTIAL.fullmatch(user) or not _CREDENTIAL.fullmatch(password)
                    or len(user) + len(password) > 250):
                return None
            login = f"{user}:{password}@"
    except ValueError:
        return None
    return f"Upstream {proxy.scheme} {login}{host}:{port}"


def convert(lines):
    """Return a loopback-only config, or no config if every line is invalid."""
    for raw in lines:
        upstream = _upstream(raw)
        if upstream is not None:
            return "\n".join(("Listen 127.0.0.1", "Port 8888", "Allow 127.0.0.1", upstream))
    return ""


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: python examples/converters/tinyproxy.py <proxies.txt>", file=sys.stderr)
        return 1
    try:
        with Path(args[0]).open(encoding="utf-8-sig") as source:
            config = convert(source)
    except (OSError, UnicodeError):
        print("Error: cannot read the proxy list as UTF-8", file=sys.stderr)
        return 1
    if not config:
        print("Error: no usable HTTP or SOCKS5 proxies found; no config generated", file=sys.stderr)
        return 1
    print(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
