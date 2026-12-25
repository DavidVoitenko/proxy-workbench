import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

# A host name goes into squid.conf as one bare word, so only allow the
# characters a host name or IP address can really contain. Anything else
# (a "#" comment, a ";" or whitespace smuggled in through a stranger's
# proxy list) would let one line rewrite the rest of the config.
_HOST = re.compile(r"[A-Za-z0-9._:-]+\Z")


def _peer(line):
    """Return (host, port, login) for an http proxy line, else None."""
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
    if not 1 <= port <= 65535 or not _HOST.match(host):
        return None
    if host.startswith(("-", ".")) or parsed.path.strip("/"):
        return None
    if parsed.query or parsed.fragment:
        return None

    if parsed.password and not parsed.username:
        return None
    login = None
    if parsed.username:
        # cache_peer takes credentials as login=user:password, one bare
        # word again: decode them, then refuse anything that could
        # break out of that word (an encoded newline or space, a "#").
        user = unquote(parsed.username)
        password = unquote(parsed.password or "")
        if any(
            ch.isspace() or ord(ch) < 32 or ord(ch) == 127 or ch in "#;"
            for ch in user + password
        ) or ":" in user:
            return None
        login = f"{user}:{password}"
    return host, port, login


def convert(lines):
    """Convert proxy lines into a Squid config that balances between them.

    Squid's cache_peer speaks HTTP to its parent, so lines with any
    scheme other than http, blank lines and lines without a usable
    host or port are skipped. Each remaining proxy becomes one
    round-robin cache_peer; credentials on a line are kept as the
    peer's login. With no usable proxy there is no peer to force
    traffic through, so never_direct is left out.
    """
    peers = []
    for line in lines:
        peer = _peer(line.strip())
        if peer is not None:
            peers.append(peer)

    config = [
        "http_port 127.0.0.1:3128",
        "http_access allow localhost",
        "http_access deny all",
    ]
    for number, (host, port, login) in enumerate(peers, start=1):
        peer_line = (
            f"cache_peer {host} parent {port} 0 no-query "
            f"round-robin name=p{number}"
        )
        if login:
            peer_line += f" login={login}"
        config.append(peer_line)
    if peers:
        config.append("never_direct allow all")

    return "\n".join(config)


def main():
    if len(sys.argv) != 2:
        print("Usage: python squid.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    print(convert(lines))


if __name__ == "__main__":
    main()
