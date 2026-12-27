"""Convert proxy lines into a Playwright proxy configuration JSON list."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

SCHEMES = {"http": "http", "https": "https", "socks5": "socks5", "socks5h": "socks5"}
_SAFE_HOST = re.compile(r"[A-Za-z0-9._:-]+\Z")


def _valid(line):
    raw = line.strip()
    if not raw or any(ord(ch) < 33 or ord(ch) == 127 or ch in ";{}#\"'\\`" for ch in raw):
        return None
    try:
        parsed = urlsplit(raw)
        port = parsed.port
    except ValueError:
        return None
    scheme = parsed.scheme.lower()
    host = parsed.hostname or ""
    if (scheme not in SCHEMES or not host or port is None or not 1 <= port <= 65535
            or parsed.path.strip("/") or parsed.query or parsed.fragment
            or host.startswith(("-", ".")) or not _SAFE_HOST.match(host)):
        return None
    formatted = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    return f"{SCHEMES[scheme]}://{formatted}"


def convert(lines):
    """Convert proxy lines into JSON objects accepted by Playwright's proxy option."""
    entries = []
    for line in lines:
        server = _valid(line)
        if server:
            entries.append({"server": server})
    return json.dumps(entries, indent=2)


def main():
    if len(sys.argv) != 2:
        print("Usage: python playwright.py <filename>", file=sys.stderr)
        raise SystemExit(1)
    lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    print(convert(lines))


if __name__ == "__main__":
    main()
