import shlex
import sys
from pathlib import Path
from urllib.parse import urlparse

SCHEMES = {"http", "https", "socks4", "socks5", "socks5h"}


def _valid_proxy(proxy):
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in proxy):
        return False
    try:
        parsed = urlparse(proxy)
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme in SCHEMES
        and bool(parsed.hostname)
        and port is not None
        and 1 <= port <= 65535
        and not parsed.path.strip("/")
        and not parsed.query
        and not parsed.fragment
    )


def convert(lines):
    """Convert proxy lines into a curl test script."""
    script = ["#!/bin/sh"]

    for line in lines:
        proxy = line.strip()
        if not proxy or not _valid_proxy(proxy):
            continue
        # The proxy goes into a shell script, so quote it for both spots:
        # inside the -w format string and as the -x argument. In the -w
        # format curl reads % commands of its own (for example
        # %output{name} writes a file), so double every % there first.
        in_format = proxy.replace("%", "%%").replace("'", "'\\''")
        script.append(
            "curl -s -o /dev/null -m 10 "
            f"-w '%{{http_code}} {in_format}\\n' "
            f"-x {shlex.quote(proxy)} https://example.com/"
        )

    return "\n".join(script)


def main():
    if len(sys.argv) != 2:
        print("Usage: python curl.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    print(convert(lines))


if __name__ == "__main__":
    main()
