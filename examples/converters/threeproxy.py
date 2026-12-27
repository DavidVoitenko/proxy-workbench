"""Convert proxy URLs to one group of 3proxy parents on a loopback listener."""

import ipaddress
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

SCHEMES = {"http": "http", "socks4": "socks4", "socks5": "socks5", "socks5h": "socks5"}
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def _parse(line):
    raw = line.strip()
    if not raw or any(not ch.isprintable() or ch.isspace() or ch in "@?#" for ch in raw):
        return None
    try:
        parsed = urlsplit(raw)
        port = parsed.port
        host = parsed.hostname
        if parsed.scheme not in SCHEMES or not host or not port or parsed.path not in ("", "/"):
            return None
        # 3proxy treats $name as a file reference and a zero IP as the
        # original destination. Only emit a hostname or a concrete address.
        # Numeric hosts include legacy forms such as 0x0. Accept only
        # standard IP literals so different clients read the same address.
        if ":" in host or re.fullmatch(r"[0-9]+|0x[0-9a-f]+", host.rsplit(".", 1)[-1]):
            address = ipaddress.ip_address(host)
            if "%" in host or address.is_unspecified:
                return None
            if address.version == 6 and not parsed.netloc.lower().startswith(f"[{host}]:"):
                return None
            host = str(address)
        elif ("[" in parsed.netloc or len(host) > 253
              or not all(_LABEL.fullmatch(label) for label in host.split("."))):
            return None
    except ValueError:
        return None
    return SCHEMES[parsed.scheme], host, port


def _parents(lines):
    parents = {}
    for line in lines:
        item = _parse(line)
        if item:
            parents[item] = None
            if len(parents) == 1000:
                break
    return parents


def _config(parents):
    out = ["nscache 65536", "auth iponly"]
    if parents:
        out.append("allow *")
        # Each full 1000 starts another hop in a chain. Keep a single group.
        share, remainder = divmod(1000, len(parents))
        for index, (scheme, host, port) in enumerate(parents):
            weight = share + (index < remainder)
            out.append(f"parent {weight} {scheme} {host} {port}")
    else:
        out.append("deny *")
    out.append("proxy -p3128 -i127.0.0.1")
    return "\n".join(out)


def convert(lines):
    """Pick one of up to 1000 distinct parents. Deny all if none are usable."""
    return _config(_parents(lines))


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    usage = "Usage: python examples/converters/threeproxy.py <proxies.txt>"
    if args in (["-h"], ["--help"]):
        print(usage)
        print("Write a local 3proxy config. Lines with a login are skipped.")
        return 0
    if len(args) != 1:
        print(usage, file=sys.stderr)
        return 2
    try:
        with Path(args[0]).open(encoding="utf-8-sig") as source:
            parents = _parents(source)
    except (OSError, UnicodeError):
        print("Error: cannot read the proxy list as UTF-8", file=sys.stderr)
        return 1
    if not parents:
        print("Error: no usable proxies found, so no config was made", file=sys.stderr)
        return 1
    print(_config(parents))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
