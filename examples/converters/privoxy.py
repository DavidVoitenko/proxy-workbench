"""Convert proxy URLs into a Privoxy configuration listening on loopback.

Privoxy checks forwarding rules in order and the last matching rule wins,
so keep only the first usable HTTP or SOCKS5 proxy for the catch-all pattern.
HTTP URLs with credentials are skipped, as the forward directive does not
take a login. SOCKS5 credentials are retained only when representable as
unambiguous config tokens. Keep the generated config private if it has one.
An empty or entirely invalid list is an error, never a direct-only config.
"""

import ipaddress
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_LOGIN = re.compile(r"[A-Za-z0-9._~-]+")


def _forward_rule(line):
    line = line.strip()
    if not line or any(not ch.isprintable() or ch.isspace() or ch in "?#\\" for ch in line):
        return None
    try:
        parsed = urlsplit(line)
        scheme, host, port = parsed.scheme, parsed.hostname, parsed.port
        if scheme not in ("http", "socks5") or not host or not port:
            return None
        if parsed.path not in ("", "/"):
            return None

        # Only emit a single safe host:port token. Check the raw endpoint
        # as well so a bracketed address cannot hide trailing characters.
        raw_endpoint = parsed.netloc.rpartition("@")[2].lower()
        if ":" in host:
            if "%" in host or not raw_endpoint.startswith(f"[{host}]:"):
                return None
            address = ipaddress.IPv6Address(host)
            if address.is_unspecified:
                return None
            endpoint = f"[{address}]:{port}"
        else:
            if not raw_endpoint.startswith(f"{host}:"):
                return None
            if re.fullmatch(r"[0-9]+|0x[0-9a-f]+", host.rsplit(".", 1)[-1]):
                address = ipaddress.IPv4Address(host)
                if address.is_unspecified:
                    return None
            elif len(host) > 253 or not all(
                _LABEL.fullmatch(label) for label in host.removesuffix(".").split(".")
            ):
                return None
            endpoint = f"{host}:{port}"

        if "@" in parsed.netloc:
            if scheme != "socks5" or parsed.netloc.count("@") != 1:
                return None
            user = unquote(parsed.username or "", errors="strict")
            password = unquote(parsed.password or "", errors="strict")
            # Whitespace, control characters, comments and ambiguous login
            # separators must not become extra configuration syntax.
            if (not _LOGIN.fullmatch(user) or not _LOGIN.fullmatch(password)
                    or len(user) > 255 or len(password) > 255):
                return None
            endpoint = f"{user}:{password}@{endpoint}"
    except ValueError:
        return None

    if scheme == "http":
        return f"forward / {endpoint}"
    return f"forward-socks5t / {endpoint} ."


def convert(lines):
    """Return a one-parent Privoxy config; raise if none is usable."""
    for line in lines:
        rule = _forward_rule(line)
        if rule is not None:
            return "listen-address 127.0.0.1:8118\n" + rule
    raise ValueError("no usable proxies found, so no config was made")


def main():
    if len(sys.argv) != 2:
        print("Usage: python privoxy.py <filename>", file=sys.stderr)
        return 1
    try:
        with Path(sys.argv[1]).open(encoding="utf-8-sig") as source:
            config = convert(source)
    except (OSError, UnicodeError):
        print("Error: cannot read the proxy list as UTF-8", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
