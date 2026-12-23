"""Pin the newest Tor Expert Bundle in proxy_workbench/unblock/ways/tor_bundle.py before a release.

    python packaging/pin_tor.py             # says whether a newer version is out
    python packaging/pin_tor.py --write     # downloads every archive, compares it and writes the new pins

The Tor Project keeps only the present version on its servers and mirrors. An older one stays in its archive alone, so
an application with old pins has one host left instead of four. The checksums come from sha256sums-signed-build.txt
over HTTPS, and each archive is downloaded once and compared. The OpenPGP signature of that list is not checked here:
do it by hand with `gpg --verify` and the key of the Tor Browser developers before a release.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.ways import tor_bundle      # noqa: E402

NEWEST = 'https://aus1.torproject.org/torbrowser/update_3/release/download-linux-x86_64.json'
PLACE = 'https://dist.torproject.org/torbrowser/{0}/'
SOURCE = ROOT / 'proxy_workbench' / 'unblock' / 'ways/tor_bundle.py'
LIMIT = 64 << 20


def get(url, limit=LIMIT):
    with urlopen(url, timeout=60) as response:      # An https address of this file, redirects included.
        body = response.read(limit + 1)
    if len(body) > limit:
        raise SystemExit(f'{url} is larger than expected')
    return body


def newest():
    version = json.loads(get(NEWEST, 65536))['version']
    if not re.fullmatch(r'\d+(\.\d+)+', version):
        raise SystemExit('unexpected version')
    return version


def pins(version, fetch=get):
    """{name of the platform: (size, SHA-256)} of the archives that the application needs."""
    base, wanted = PLACE.format(version), {}
    for line in fetch(base + 'sha256sums-signed-build.txt', 1 << 20).decode('ascii').splitlines():
        checksum, _, name = line.partition('  ')
        wanted[name] = checksum
    found = {}
    for platform in {name for name, _, _ in tor_bundle.PINS.values()}:
        name = f'tor-expert-bundle-{platform}-{version}.tar.gz'
        body = fetch(base + name)
        checksum = hashlib.sha256(body).hexdigest()
        if checksum != wanted.get(name):
            raise SystemExit(f'{name} does not have the published SHA-256')
        found[platform] = len(body), checksum
        print(f'{name} {len(body)} {checksum}')
    return found


def rewrite(text, version, found):
    """The module with new pins. Every row has to be found, or nothing is written."""
    text, count = re.subn(r"(?m)^VERSION = '[\d.]+'$", f"VERSION = '{version}'", text)
    for platform, (size, checksum) in found.items():
        text, more = re.subn(rf"\('{re.escape(platform)}', \d+, '[0-9a-f]{{64}}'\)", f"('{platform}', {size}, '{checksum}')", text)
        count += more
    if count != 1 + len(tor_bundle.PINS):
        raise SystemExit('the table in tor_bundle.py has another shape')
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--version')
    args = parser.parse_args(argv)
    version = args.version or newest()
    if version == tor_bundle.VERSION:
        return print(f'{version} is pinned already')
    if not args.write:
        return print(f'{version} is out, {tor_bundle.VERSION} is pinned. Repeat with --write.')
    SOURCE.write_text(rewrite(SOURCE.read_text('utf-8'), version, pins(version)), 'utf-8')
    print(f'{SOURCE} is written. Verify the signature of the list, run the tests and commit.')


if __name__ == '__main__':
    main()
