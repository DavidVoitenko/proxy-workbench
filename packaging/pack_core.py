"""Put the pinned network component, Mihomo, into a package, so that the first connection needs no download.

    python packaging/pack_core.py [--target darwin-arm64] [--into FOLDER]

The builds of the Windows, macOS and Linux downloads call `pack` themselves. By hand it serves a source folder: there
the files belong into `proxy_workbench/core`, which is the default. Where GitHub and SourceForge are closed, an
application without the component has no way out at all. A package grows by 20 to 23 MB.

Mihomo is a program of other authors under the GPL-3.0, and the application only starts it. Whoever passes it on also
passes on its licence and the way to its source, so three files always go together: the unchanged archive of the
authors, `mihomo-LICENSE.txt` and `mihomo-SOURCE.txt`. The archive and the program in it are checked against
`vpn-cores.json` here, and again by the application before it takes them.

The wheel, the container image and the portable source kit stay without it. They download it at the first connection.
"""
from __future__ import annotations

import argparse
import hashlib
import io
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proxy_workbench.delivery import offline_kit      # noqa: E402
from proxy_workbench.vpn import distribution as vpn_distribution      # noqa: E402

LICENSE = ROOT / 'native' / 'android-vpn' / 'LICENSE'       # The text of the GPL-3.0, the same bytes as in the tag.
NOTICES = 'mihomo-LICENSE.txt', 'mihomo-SOURCE.txt'
#: The commit behind the tag of each version. It is the checksum of the source: the authors publish no other one.
COMMITS = {
    'v1.19.35': 'af0c8cd6fe314e01cad8bb6bfbe3df717262a1a0',
    'v1.19.36': 'd3dadabf36a8bc9b957f3b023e2b41d47cc17cd0',
}
SOURCE = '''Mihomo {version}: the network component of Proxy Workbench
{line}

Mihomo is a separate program of other authors. Proxy Workbench starts it and is not
affiliated with them. Its licence is the GNU General Public License, version 3. The
text is in mihomo-LICENSE.txt. Proxy Workbench itself stays under the AGPL-3.0-only license.

File in this package: {archive}
SHA-256:              {sha256}
It is the unchanged archive of the authors:
https://github.com/MetaCubeX/mihomo/releases/download/{version}/{archive}

Complete source code of exactly this version, free of charge:
https://github.com/MetaCubeX/mihomo/tree/{version}
https://github.com/MetaCubeX/mihomo/archive/{commit}.tar.gz

Git commit of the source: {commit}
The authors publish no checksum of a source archive. The commit identifies every
file of the source. go.mod and go.sum in it name the libraries with their checksums.

How the authors build it: .github/workflows/build.yml in that source. Before that
they fill the empty file component/ca/ca-certificates.crt with the certificate
authorities that Ubuntu trusts, and their Go is https://github.com/MetaCubeX/go
'''


def pack(target, folder):
    """Write the three files into `folder` and return the archive. Files of another version or system go away."""
    pin = next(iter(vpn_distribution._pins(target).values()))
    commit = COMMITS[pin.version]               # A new version needs the address of its source first.
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / pin.archive
    raw = path.read_bytes() if path.is_file() else b''
    if hashlib.sha256(raw).hexdigest() != pin.archive_sha256:
        with tempfile.TemporaryDirectory() as root:         # GitHub, or the copy at SourceForge.
            raw = vpn_distribution._watched(pin, lambda *_: None, (), Path(root)).getvalue()
    vpn_distribution._unpack(io.BytesIO(raw), pin, offline_kit._Discard())
    for old in folder.glob('mihomo-*'):
        old.unlink()
    path.write_bytes(raw)
    texts = LICENSE.read_text(encoding='utf-8'), SOURCE.format(
        version=pin.version, archive=pin.archive, sha256=pin.archive_sha256, commit=commit,
        line='=' * len(f'Mihomo {pin.version}: the network component of Proxy Workbench'))
    for name, text in zip(NOTICES, texts, strict=True):
        (folder / name).write_text(text, encoding='utf-8', newline='\r\n' if target.startswith('windows') else '\n')
    return path


def packed_files(folder):
    """The archive, the licence and the source note of a folder that `pack` has filled."""
    files = sorted(Path(folder).glob('mihomo-*'))
    if len(files) != 1 + len(NOTICES) or not {path.name for path in files}.issuperset(NOTICES):
        raise ValueError(f'the network component is not in {folder}')
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('--target', choices=sorted(vpn_distribution._manifest()['targets']),
                        help='system and processor (default: this computer)')
    parser.add_argument('--into', type=Path, default=ROOT / 'proxy_workbench' / 'core')
    args = parser.parse_args(argv)
    path = pack(args.target or vpn_distribution._target(), args.into)
    print(f'{path} ({path.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
