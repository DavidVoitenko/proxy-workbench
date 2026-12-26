import ipaddress
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

# A host name goes into the config as one bare word, so only allow the
# characters a host name or IPv4 address can really contain. Anything
# else (a ";" or "}" smuggled in through a stranger's proxy list, an
# encoded newline) would let one line rewrite the rest of the config.
_HOST = re.compile(r"[A-Za-z0-9._-]+\Z")


def _server(line):
    """Return "host:port" for an http proxy line, else None."""
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in line):
        return None
    try:
        parsed = urlparse(line)
        port = parsed.port
    except ValueError:
        return None
    host = parsed.hostname
    if parsed.scheme != "http" or not host or not port:
        return None
    if not 1 <= port <= 65535:
        return None
    if parsed.path.strip("/") or parsed.query or parsed.fragment:
        return None
    # The stream module forwards raw TCP and cannot answer a proxy's
    # authentication challenge, so a line carrying credentials would
    # only produce a server that replies 407. Skip it instead of
    # silently dropping the credentials.
    if parsed.username or parsed.password:
        return None

    if ":" in host:
        # An IPv6 literal: urlparse hands it back without the brackets
        # nginx needs, and only a real address may go in.
        if "%" in host:
            # A zone id (fe80::1%25eth0) names an interface on the
            # machine that wrote the list, not on this one.
            return None
        try:
            host = f"[{ipaddress.IPv6Address(host)}]"
        except ValueError:
            return None
    elif not _HOST.match(host) or host.startswith(("-", ".")):
        return None
    return f"{host}:{port}"


def convert(lines):
    """Convert proxy lines into an nginx stream config.

    Only http lines are used, as in the issue example: lines with any
    other scheme, blank lines and lines without a usable host or port
    are skipped. Each remaining proxy becomes one server in the
    upstream, and nginx listens on 127.0.0.1:3128 and passes
    connections to them in turn. With no usable proxy an upstream
    would have no servers, which nginx refuses to load, so the stream
    block is left empty apart from a comment saying why.
    """
    servers = []
    for line in lines:
        server = _server(line.strip())
        if server is not None:
            servers.append(server)

    if not servers:
        return "stream {\n    # No usable http proxies in the input.\n}"

    config = [
        "stream {",
        "    upstream proxies {",
    ]
    config.extend(f"        server {server};" for server in servers)
    config.extend(
        [
            "    }",
            "    server {",
            "        listen 127.0.0.1:3128;",
            "        proxy_pass proxies;",
            "    }",
            "}",
        ]
    )
    return "\n".join(config)


def main():
    if len(sys.argv) != 2:
        print("Usage: python nginx.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    print(convert(lines))


if __name__ == "__main__":
    main()
