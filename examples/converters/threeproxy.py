import re
import sys
from pathlib import Path
from urllib.parse import urlparse

PARENTS = {"http": "connect", "socks5": "socks5", "socks4": "socks4"}

# 3proxy reads "$name" as "insert this file", so a host from a stranger's
# list may only contain what a host name or IP address really needs.
HOST = re.compile(r"[a-z0-9._:-]+")


def convert(lines):
    """Convert proxy lines into a 3proxy config that picks one at random.

    Blank lines, lines with any other scheme, lines without a usable host
    or port and lines with a login are skipped. The shares have to add up
    to 1000, so only the first 1000 proxies are used. With no usable proxy
    it raises ValueError, because 3proxy without a parent connects directly.
    """
    parents = []

    for line in lines:
        try:
            parsed = urlparse(line.strip())
            port = parsed.port
        except ValueError:
            continue
        if parsed.scheme not in PARENTS or not port or "@" in parsed.netloc:
            continue
        if not HOST.fullmatch(parsed.hostname or ""):
            continue

        parents.append(f"{PARENTS[parsed.scheme]} {parsed.hostname} {port}")

    if not parents:
        raise ValueError("no usable proxies found, so no config was made")

    parents = parents[:1000]
    share, remainder = divmod(1000, len(parents))
    config = ["auth iponly", "allow *"]
    for index, parent in enumerate(parents):
        config.append(f"parent {share + (index < remainder)} {parent}")
    config.append("proxy -i127.0.0.1 -p3128")

    return "\n".join(config)


def main():
    if len(sys.argv) != 2:
        print("Usage: python threeproxy.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    try:
        config = convert(lines)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(1)

    print(config)


if __name__ == "__main__":
    main()
