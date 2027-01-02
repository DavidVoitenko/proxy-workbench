import sys
from pathlib import Path
from urllib.parse import unquote, urlencode, urlparse


def convert(lines):
    """Convert SOCKS5 proxy lines into Telegram proxy links.

    Both socks5 and socks5h input use the same Telegram SOCKS5 link
    format. Other schemes, blank lines and lines without a host or
    port are skipped.
    """
    links = []

    for line in lines:
        proxy = line.strip()
        if not proxy:
            continue

        try:
            parsed = urlparse(proxy)
            port = parsed.port
        except ValueError:
            continue
        if parsed.scheme not in {"socks5", "socks5h"} or not parsed.hostname:
            continue
        if not port:
            continue

        query = {"server": parsed.hostname, "port": port}
        if parsed.username:
            query["user"] = unquote(parsed.username)
        if parsed.password:
            query["pass"] = unquote(parsed.password)

        links.append(f"https://t.me/socks?{urlencode(query)}")

    return "\n".join(links)


def main():
    if len(sys.argv) != 2:
        print("Usage: python telegram.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    print(convert(lines))


if __name__ == "__main__":
    main()
