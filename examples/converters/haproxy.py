import ipaddress
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

# Only one address and port may occupy a server directive. Do not let
# a proxy list introduce HAProxy's address-family prefixes, comments,
# variable expansions, escapes, or extra configuration directives.
_AUTHORITY = re.compile(r"(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\]):[0-9]+\Z")
_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\Z")


def _server(line):
    """Return a safe HAProxy host:port token for an HTTP URL, else None."""
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in line):
        return None
    if "?" in line or "#" in line:
        return None
    try:
        parsed = urlsplit(line)
        port = parsed.port
        host = parsed.hostname
    except ValueError:
        return None
    if parsed.scheme != "http" or not host or not port:
        return None
    if not _AUTHORITY.fullmatch(parsed.netloc) or parsed.path not in ("", "/"):
        return None
    if not 1 <= port <= 65535:
        return None

    # urlsplit removes IPv6 brackets; HAProxy needs them to distinguish
    # the address from the port. Zone IDs are machine-specific and skipped.
    if ":" in host:
        try:
            address = ipaddress.IPv6Address(host)
            if address.is_unspecified or (
                address.ipv4_mapped and address.ipv4_mapped.is_unspecified
            ):
                return None
            host = f"[{address}]"
        except ValueError:
            return None
    else:
        try:
            # An unspecified server address has special destination
            # semantics in HAProxy; never emit it as a parent proxy.
            if ipaddress.IPv4Address(host).is_unspecified:
                return None
        except ValueError:
            name = host.removesuffix(".")
            if (
                len(name) > 253
                or not all(_LABEL.fullmatch(label) for label in name.split("."))
                or all(label.isdigit() for label in name.split("."))
            ):
                return None
    return f"{host}:{port}"


def convert(lines):
    """Convert HTTP proxy URLs into a loopback-only HAProxy TCP config.

    HAProxy passes bytes through and cannot add a proxy password here,
    so any URL carrying a login is skipped, as are non-HTTP and broken
    URLs. Each usable address receives its own TCP health check. This
    checks reachability, not whether the proxy can serve a given URL.
    If no address is usable, the backend explicitly rejects connections.
    """
    servers = []
    for line in lines:
        server = _server(line.strip())
        if server is not None:
            servers.append(server)

    config = [
        "defaults",
        "    mode tcp",
        "    timeout connect 5s",
        "    timeout client 30s",
        "    timeout server 30s",
        "",
        "frontend proxy_frontend",
        "    bind 127.0.0.1:3128",
        "    default_backend proxy_backend",
        "",
        "backend proxy_backend",
        "    balance roundrobin",
    ]
    if servers:
        config.extend(
            f"    server p{number} {server} check"
            for number, server in enumerate(servers, start=1)
        )
    else:
        config.append("    tcp-request content reject")
    return "\n".join(config)


def main():
    if len(sys.argv) != 2:
        print("Usage: python haproxy.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()
    print(convert(lines))


if __name__ == "__main__":
    main()
