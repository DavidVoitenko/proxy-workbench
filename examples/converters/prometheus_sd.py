"""Convert proxy lines into Prometheus file_sd_configs JSON."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

SCHEMES = {"http", "https", "socks4", "socks5", "socks5h"}
_SAFE_HOST = re.compile(r"[A-Za-z0-9._:-]+\Z")


def _parse(line):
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
    target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    return ("socks5" if scheme == "socks5h" else scheme), target


def convert(lines):
    """Convert proxy lines into Prometheus file_sd target groups."""
    groups = []
    for line in lines:
        item = _parse(line)
        if item:
            protocol, target = item
            groups.append({"targets": [target], "labels": {"proxy_protocol": protocol}})
    return json.dumps(groups, indent=2)


def main():
    if len(sys.argv) != 2:
        print("Usage: python prometheus_sd.py <filename>", file=sys.stderr)
        raise SystemExit(1)
    lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    print(convert(lines))


if __name__ == "__main__":
    main()
