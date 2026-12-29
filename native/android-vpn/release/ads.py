# SPDX-License-Identifier: GPL-3.0-only
"""Renews engine/ads.gz, the names behind "Block ads and trackers". Run it by hand before a release, then look at the tests.

    ads.py            downloads the commit below, checks it and packs it with the engine of this tree
    ads.py --check    says whether the file in the tree is made of that commit

The list is https://github.com/StevenBlack/hosts (MIT). For a newer one change COMMIT and SHA256.
"""
from pathlib import Path
import hashlib
import subprocess
import sys

COMMIT = '93493ee0162650a992e8d416ef940d5a3989ab1c'
SHA256 = '28f17709a4aaa2de035dc7f8e33d7bb504c32364ef599ce0d1d2c87174571c1a'
ENGINE = Path(__file__).resolve().parents[1] / 'engine'
TAGS = 'with_gvisor,cmfa,no_tailscale,no_zerotier,no_easytier,no_naive'


def main(check):
    address = f'https://raw.githubusercontent.com/StevenBlack/hosts/{COMMIT}/hosts'
    hosts = subprocess.run(['curl', '-q', '--proto', '=https', '-fsSL', '--max-time', '120', '--retry', '2', address], capture_output=True, check=True).stdout
    if hashlib.sha256(hosts).hexdigest() != SHA256:
        sys.exit('SHA-256 mismatch: the list is not the reviewed one')
    target = ENGINE / 'ads.gz'
    if not check and not target.exists():       # F-Droid builds without the packed file. The engine that packs it wants one, even empty.
        target.touch()
    packed = subprocess.run(['go', 'run', '-mod=readonly', '-tags', TAGS, '.', '--ads'], cwd=ENGINE, input=hosts, capture_output=True, check=True).stdout
    if check:
        sys.exit(0 if target.read_bytes() == packed else 'engine/ads.gz is made of another list')
    target.write_bytes(packed)
    print(f'{target.name}: {len(packed)} bytes, SHA-256 {hashlib.sha256(packed).hexdigest()}')


if __name__ == '__main__':
    main(sys.argv[1:] == ['--check'])
