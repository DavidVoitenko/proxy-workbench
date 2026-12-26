"""Convert proxy lines into a Surge configuration (fail-closed when empty)."""
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

SCHEMES = {"http": "http", "https": "https", "socks5": "socks5", "socks5h": "socks5"}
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
    return SCHEMES[scheme], host, int(port)


def convert(lines):
    """Convert proxy lines into Surge [Proxy], [Proxy Group] and [Rule] sections."""
    entries = []
    names = []
    for line in lines:
        item = _parse(line)
        if not item:
            continue
        scheme, host, port = item
        name = f"PW-{len(names) + 1}"
        entries.append(f"{name} = {scheme}, {host}, {port}")
        names.append(name)
    out = ["[Proxy]", *entries, "", "[Proxy Group]"]
    if names:
        out.append(f"auto = url-test, {', '.join(names)}, url=http://www.gstatic.com/generate_204, interval=300")
        out += ["", "[Rule]", "FINAL,auto"]
    else:
        out += ["", "[Rule]", "FINAL,REJECT"]
    return "\n".join(out)


def main():
    if len(sys.argv) != 2:
        print("Usage: python surge.py <filename>", file=sys.stderr)
        raise SystemExit(1)
    lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    print(convert(lines))


if __name__ == "__main__":
    main()
