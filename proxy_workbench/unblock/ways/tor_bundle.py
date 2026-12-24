"""Tor as a component that the application downloads itself: the Expert Bundle of the Tor Project.

It holds tor and lyrebird, one program for all bridges that hide Tor (obfs4, WebTunnel, Snowflake, meek), the public
bridges of Tor Browser and the table of countries. Its size and SHA-256 are pinned below, so every copy is as good as
the first one, whoever sent it: the Tor Project, its archive, which keeps old versions, or a mirror. A person's own
Tor always comes first, and nothing here is started: `tor.connect` looks at the files, `tor.Tor` runs them.

    path = install(data, progress, ways(detours))      # .../unblock/tor-16.0.4/tor/tor
"""
from __future__ import annotations

from contextlib import suppress
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

from proxy_workbench.base.held import patiently
from ..nodes.model import UnblockError
from .tor_bridges import parse_many


#: Tor Browser and what sha256sums-signed-build.txt of this version says. `packaging/pin_tor.py` renews all of it.
VERSION = '16.0.4'
PINS = {
    'darwin-arm64': ('macos-aarch64', 19130658, 'cad68d130daeaa24a10a6dd3c42174f5c20cbc0a91e84a9e0a88422fafebf0c8'),
    'darwin-amd64': ('macos-x86_64', 19676711, 'ef8d2b4e251b4649816caccac4b1006c0b44aa1d61ee7f08f3e10bb7724a6fd0'),
    'linux-amd64': ('linux-x86_64', 33873831, 'a5ac5838df392c793e98170ff86b4de01d85e9ac11a6471e5c8b6b60c83fc6c7'),
    'linux-arm64': ('linux-aarch64', 33545090, 'e0d3c391e5e94a9052e2a88c3d37548923b6f4a1b6011645d399a0ee7932ce98'),
    'windows-amd64': ('windows-x86_64', 23887396, 'a604c095282582fb7a466a47c945715f0ea148cbe8bbfe71a070970c702dbbd9'),
    # There is no build for ARM. Every Windows on ARM runs programs of 32 bits, and only Windows 11 those of 64.
    'windows-arm64': ('windows-i686', 23016866, '321a3a27026edbf40d0576515ea0c133b9848e36dd0e4c0e3c318d1704ce9db9'),
}
#: The Tor Project, its archive and two mirrors of its list. Only the archive has a version after the next one is out.
HOSTS = (('dist.torproject.org', '/torbrowser/'), ('archive.torproject.org', '/tor-package-archive/torbrowser/'),
         ('tor.eff.org', '/dist/torbrowser/'), ('mirrors.mit.edu', '/torproject/dist/torbrowser/'))
FOLDER = re.compile(r'tor-(\d+(?:\.\d+)+)')
#: What is taken out of the archive: not the debug symbols, and not a transport that nobody asks for here.
_WANTED = re.compile(r'tor/(?:tor|tor\.exe|lib[\w.+-]+|[\w.+-]+\.dll|pluggable_transports/(?:lyrebird|lyrebird\.exe|'
                     r'pt_config\.json))|data/geoip6?|docs/(?:tor|lyrebird|openssl|libevent|zlib)\.txt')
_UNPACKED = 160 << 20


def pin():
    """The archive for this computer. Raises `unsupported_platform` when the Tor Project has none."""
    from proxy_workbench.vpn import distribution as vpn_distribution
    target = vpn_distribution._target()
    if target not in PINS:
        raise UnblockError('unsupported_platform')
    name, size, sha256 = PINS[target]
    return vpn_distribution._Pin(target, VERSION, f'tor-expert-bundle-{name}-{VERSION}.tar.gz', size, sha256,
                                 None, 0, '')


def ways(detours=(), through=None):
    """Where to ask and how, for `vpn_distribution.patient`. `through` is the port of a connection that works."""
    name = pin().archive
    places = [(host, f'{path}{VERSION}/{name}') for host, path in HOSTS]
    first = [] if through is None else [(place, lambda: through) for place in places[:2]]
    # Names of the Tor Project are blocked more often than addresses, so the bypass asks for these.
    return [*first, *((place, None) for place in places), *((place, way) for way in detours for place in places[:2])]


def _program(folder):
    path = folder / 'tor' / ('tor.exe' if os.name == 'nt' else 'tor')
    return path if path.is_file() else None


def installed(data):
    """The program in the newest folder here, or None. An older version stays in use until the pinned one is there."""
    found = []
    with suppress(OSError):
        for item in (Path(data) / 'unblock').iterdir():
            if (match := FOLDER.fullmatch(item.name)) and not item.is_symlink() and _program(item):
                found.append((tuple(map(int, match[1].split('.'))), item))
    return _program(max(found)[1]) if found else None


def current(data):
    path = installed(data)
    return path is not None and path.parent.parent.name == f'tor-{VERSION}'


def download_bytes(data):
    """The size of the download that is still needed, or 0."""
    if current(data):
        return 0
    with suppress(Exception):                   # An unknown computer has nothing to download.
        return pin().archive_size
    return 0


def install(data, progress, routes):
    """Download, verify and unpack the bundle, or take the one inside the package. Blocks. Returns the program."""
    from proxy_workbench.vpn import distribution as vpn_distribution
    chosen, root = pin(), Path(data) / 'unblock'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    archive = vpn_distribution._packed(chosen) or vpn_distribution.patient(chosen, progress, list(routes), root)
    stage = Path(tempfile.mkdtemp(prefix='.tor-', dir=root))
    try:
        _unpack(archive, stage)
        if _program(stage) is None:
            raise UnblockError('invalid_archive')
        if sys.platform == 'darwin':
            _seal(stage)
        target = root / f'tor-{VERSION}'
        shutil.rmtree(target, ignore_errors=True)
        patiently(lambda: os.replace(stage, target))
    except OSError:
        raise UnblockError('storage_failed') from None
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    for item in root.iterdir():
        if FOLDER.fullmatch(item.name) and item.name != target.name:
            shutil.rmtree(item, ignore_errors=True)         # Windows keeps a running one, and the next time takes it.
    with suppress(OSError):
        vpn_distribution._discard_parts(root)
    return _program(target)


def _unpack(archive, folder):
    """The wanted files of a verified archive as private files. Links and other names in it are passed over."""
    left = _UNPACKED
    try:
        with tarfile.open(fileobj=archive, mode='r:gz') as package:
            for member in package:
                if not member.isreg() or not _WANTED.fullmatch(member.name):
                    continue
                left -= member.size
                if left < 0:
                    raise UnblockError('invalid_archive')
                path = folder.joinpath(*member.name.split('/'))
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                mode = 0o700 if member.mode & stat.S_IXUSR else 0o600
                handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), mode)
                with package.extractfile(member) as source, os.fdopen(handle, 'wb') as target:
                    shutil.copyfileobj(source, target)
    except (tarfile.TarError, EOFError, ValueError):
        raise UnblockError('invalid_archive') from None


def _seal(folder):
    """Sign the programs for this Mac alone where their own signature is broken.

    Apple silicon kills such a program before its first instruction, and the arm64 bundle came like that at least from
    16.0.4 on: its signature was made before the last change of the file. The archive has just been verified by its
    SHA-256, the new signature names nobody and uses no key.
    """
    tool = '/usr/bin/codesign'
    for path in sorted((folder / 'tor').rglob('*')):
        if not path.is_file() or not path.stat().st_mode & stat.S_IXUSR:
            continue
        with suppress(OSError, subprocess.SubprocessError):
            quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            if subprocess.run([tool, '--verify', str(path)], **quiet).returncode:
                subprocess.run([tool, '--force', '--sign', '-', str(path)], **quiet)


def builtin(data, other=None):
    """The public bridges of Tor Browser that came with the bundle, or with the `other` tor in use: [(transport,
    bridges)], the quick kinds first. For a network in which nobody can be asked for better ones."""
    found = {}
    for path in filter(None, (installed(data), other and Path(other))):
        for folder in ('pluggable_transports', 'PluggableTransports'):
            with suppress(OSError, ValueError, KeyError, TypeError, AttributeError):
                for lines in json.loads((path.parent / folder / 'pt_config.json').read_text('utf-8'))['bridges'].values():
                    for line in lines:
                        with suppress(UnblockError):
                            bridge = parse_many(line)[0]
                            found.setdefault(bridge.transport, []).append(bridge)
        if found:
            break
    return [(name, found[name]) for name in ('obfs4', 'webtunnel', 'snowflake', 'meek_lite') if name in found]


