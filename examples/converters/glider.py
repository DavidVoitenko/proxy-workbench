
import ipaddress
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

# Glider supports these directly; HTTPS requires a separate protocol chain,
# and socks5h is curl-specific rather than a Glider scheme.
SCHEMES = {"http", "socks4", "socks4a", "socks5"}
_HOST_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")


def _valid_proxy(proxy):
    # Glider treats literal commas as chain separators and # as options.
    # Workbench exports one plain proxy URL per line, not either syntax.
    if any(ch.isspace() or not ch.isprintable() or ch in ",#?\\" for ch in proxy):
        return False
    try:
        parsed = urlsplit(proxy)
        host, port = parsed.hostname, parsed.port
        if (parsed.scheme not in SCHEMES or not host or port is None
                or not 1 <= port <= 65535 or parsed.path not in ("", "/")):
            return False
        if parsed.netloc.count("@") > 1 or re.search(r"%(?![0-9a-fA-F]{2})", parsed.netloc):
            return False
        endpoint = parsed.netloc.rpartition("@")[2]
        if ":" in host:
            # urlsplit can accept extra characters after an IPv6 closing
            # bracket. Require the actual endpoint to match the parsed host.
            if "%" in host or not endpoint.lower().startswith(f"[{host}]:"):
                return False
            ipaddress.IPv6Address(host)
            return True
        if "[" in endpoint or len(host) > 253:
            return False
        if all(ch in "0123456789." for ch in host):
            ipaddress.IPv4Address(host)
            return True
        return all(_HOST_LABEL.fullmatch(label) for label in host.removesuffix(".").split("."))
    except ValueError:
        return False


def convert(lines):
    """Convert plain HTTP/SOCKS4/SOCKS4A/SOCKS5 URLs into a Glider config.

    Skip malformed and unsupported lines. Glider defaults to a direct
    forwarder when none is configured, so raise instead of rendering an
    empty round-robin configuration.
    """
    config = [
        "listen=127.0.0.1:3128",
        "strategy=rr",
    ]

    for line in lines:
        proxy = line.strip()

        if proxy and _valid_proxy(proxy):
            config.append(f"forward={proxy}")

    if len(config) == 2:
        raise ValueError("no usable proxy")
    return "\n".join(config)


def main():
    if len(sys.argv) != 2:
        print("Usage: python glider.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    try:
        config = convert(lines)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    print(config)


if __name__ == "__main__":
    main()
