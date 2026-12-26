"""Convert proxy lines into an nginx stream block (fail-closed when empty)."""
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
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def convert(lines):
    """Convert proxy lines into an nginx stream upstream configuration."""
    servers = []
    for line in lines:
        target = _parse(line)
        if target:
            servers.append(f"        server {target};")
    if servers:
        lines_out = [
            "stream {",
            "    upstream proxy_workbench {",
            *servers,
            "    }",
            "    server {",
            "        listen 127.0.0.1:8899;",
            "        proxy_pass proxy_workbench;",
            "    }",
            "}",
        ]
    else:
        lines_out = [
            "stream {",
            "    server {",
            "        listen 127.0.0.1:8899;",
            "        deny all;",
            "    }",
            "}",
        ]
    return "\n".join(lines_out)


def main():
    if len(sys.argv) != 2:
        print("Usage: python nginx_stream.py <filename>", file=sys.stderr)
        raise SystemExit(1)
    lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    print(convert(lines))


if __name__ == "__main__":
    main()
