import json
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

PROTOCOLS = {"http": "http", "socks5": "socks"}


def convert(lines):
    """Convert proxy lines into an Xray config that balances between them.

    Xray does not support SOCKS4, so lines with any scheme other than
    http or socks5, blank lines and lines without a host or port are
    skipped.
    """
    outbounds = []

    for line in lines:
        try:
            parsed = urlparse(line.strip())
            port = parsed.port
        except ValueError:
            continue
        if parsed.scheme not in PROTOCOLS or not parsed.hostname or not port:
            continue

        settings = {"address": parsed.hostname, "port": port}
        if parsed.username:
            settings["user"] = unquote(parsed.username)
            settings["pass"] = unquote(parsed.password or "")

        outbounds.append({
            "tag": f"free-{len(outbounds) + 1}",
            "protocol": PROTOCOLS[parsed.scheme],
            "settings": settings,
        })

    config = {
        "inbounds": [{"listen": "127.0.0.1", "port": 1080, "protocol": "socks"}],
        "outbounds": outbounds,
        "routing": {
            "balancers": [{"tag": "free", "selector": ["free-"]}],
            "rules": [{"network": "tcp", "balancerTag": "free"}],
        },
    }
    return json.dumps(config, indent=2)


def main():
    if len(sys.argv) != 2:
        print("Usage: python xray.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    print(convert(lines))


if __name__ == "__main__":
    main()
