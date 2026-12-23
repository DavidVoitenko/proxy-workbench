"""Put the pinned Mihomo core into the desktop package that is built next, so that the first press needs no download.

    python packaging/pack_core.py [--target darwin-arm64]      before build_macos.py, build_windows.py or the AppImage

A package without it downloads the core at the first connection, and a network that closes GitHub and SourceForge then
leaves the application without any way. With it a package is 20 to 23 MB larger. No release does this by itself: the
core is a program of others under the GPL-3.0, and whoever publishes a package with it has to pass on the licence and
the source. This script puts both beside the archive. The application checks the pinned SHA-256 before each use.
The wheel, the portable kit and the embedded build stay without it: their lists of files are fixed.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proxy_workbench.vpn import distribution as vpn_distribution      # noqa: E402

LICENSE = ROOT / 'native' / 'android-vpn' / 'LICENSE'       # The text of the GPL-3.0, as the phone app carries it.
SOURCE = '''Mihomo {version} (https://github.com/MetaCubeX/mihomo) is a separate program under the GNU General Public License,
version 3. Its text is in LICENSE.txt. The file {archive} is the unchanged archive of its authors.
Complete source code of exactly this version: https://github.com/MetaCubeX/mihomo/tree/{version}
'''


def pack(target=None, folder=ROOT / 'proxy_workbench' / 'core'):
    pin = next(iter(vpn_distribution._pins(target or vpn_distribution._target()).values()))
    with tempfile.TemporaryDirectory() as root:
        raw = vpn_distribution._watched(pin, lambda *_: None, (), Path(root)).getvalue()     # Verified by its SHA-256.
    shutil.rmtree(folder, ignore_errors=True)               # Never two platforms in one package.
    folder.mkdir(parents=True)
    (folder / pin.archive).write_bytes(raw)
    shutil.copyfile(LICENSE, folder / 'LICENSE.txt')
    (folder / 'SOURCE.txt').write_text(SOURCE.format(version=pin.version, archive=pin.archive), encoding='utf-8')
    return folder / pin.archive


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--target', choices=sorted(vpn_distribution._manifest()['targets']))
    path = pack(parser.parse_args(argv).target)
    print(f'{path} ({path.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
