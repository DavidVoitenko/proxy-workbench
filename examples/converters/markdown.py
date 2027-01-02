import sys
from pathlib import Path
from urllib.parse import urlparse

SCHEMES = {"http", "https", "socks5", "socks5h", "socks4"}


def convert(lines):
    """Convert proxy lines into a Markdown table.

    HTTP, HTTPS, SOCKS4, SOCKS5 and SOCKS5H lines retain their type.
    Blank lines, lines with any other scheme and lines without a host
    or port are skipped. A login is left out, so a shared table does
    not reveal it.
    """
    table = ["| Type | Address | Port |", "| --- | --- | --- |"]

    for line in lines:
        try:
            parsed = urlparse(line.strip())
            port = parsed.port
        except ValueError:
            continue
        if parsed.scheme not in SCHEMES or not parsed.hostname or not port:
            continue

        table.append(f"| {parsed.scheme} | {parsed.hostname} | {port} |")

    return "\n".join(table)


def main():
    if len(sys.argv) != 2:
        print("Usage: python markdown.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    print(convert(lines))


if __name__ == "__main__":
    main()
