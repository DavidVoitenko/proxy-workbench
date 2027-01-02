
import sys
from pathlib import Path


def convert(lines):
    """Convert proxy lines into a Glider configuration."""
    config = [
        "listen=127.0.0.1:3128",
        "strategy=rr",
    ]

    for line in lines:
        proxy = line.strip()

        if proxy and not proxy.startswith('#'):
            config.append(f"forward={proxy}")

    return "\n".join(config)


def main():
    if len(sys.argv) != 2:
        print("Usage: python glider.py <filename>", file=sys.stderr)
        raise SystemExit(1)

    filename = Path(sys.argv[1])
    lines = filename.read_text(encoding="utf-8").splitlines()

    print(convert(lines))


if __name__ == "__main__":
    main()
