"""Build the `cryptography` library for an Intel Mac, so that the app starts on every macOS that it promises.

    python packaging/intel_cryptography.py        # before `pip install --requirement requirements.txt`

Its makers publish no ready build for Intel Macs since version 49. Left alone, pip compiles the library with the OpenSSL
of Homebrew, and that one is made only for the macOS of the build machine. The last ready build is no way out: its
check of certificate chains, which we use, has known holes. So this compiles the OpenSSL that is in the makers' other
builds of the pinned version, with their options, for the oldest macOS of the app, and puts it inside the library.

It takes some minutes and needs the Xcode Command Line Tools and Rust. Other machines get a ready build from pip, there
is nothing to do for them. `build_macos.py` refuses a package with any part that needs a newer macOS than promised.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tray_helper      # noqa: E402

#: The OpenSSL inside the ready builds of the pinned `cryptography`. A test fails when a new version brings another one.
OPENSSL = '4.1.1'
SHA256 = 'cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62'
ADDRESS = 'https://github.com/openssl/openssl/releases/download/openssl-{0}/openssl-{0}.tar.gz'
#: From openssl-version.sh of https://github.com/pyca/infra, where the ready builds come from.
OPTIONS = ('no-zlib no-shared no-module no-comp no-apps no-docs no-sm2-precomp no-atexit no-tests '
           'enable-ec_nistp_64_gcc_128').split()
#: OpenSSL looks there for its settings. Only the system may write to it, so nobody can slip in a file.
SETTINGS = '/System/Library/OpenSSL'


def source(folder):
    """The checked and unpacked source of OpenSSL."""
    with urllib.request.urlopen(ADDRESS.format(OPENSSL), timeout=120) as answer:
        data = answer.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit(f'The source of OpenSSL {OPENSSL} does not have the pinned checksum.')
    archive = folder / 'openssl.tar.gz'
    archive.write_bytes(data)
    with tarfile.open(archive) as packed:
        packed.extractall(folder, filter='data')
    return folder / f'openssl-{OPENSSL}'


def main():
    if sys.platform != 'darwin' or platform.machine() != 'x86_64':
        print('Nothing to do: pip has a ready build of cryptography for this machine.')
        return 0
    pin = re.search(r'^cryptography==[\d.]+$', (ROOT / 'requirements.txt').read_text(encoding='utf-8'), re.M).group()
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder).resolve()
        built = folder / 'built'
        env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET=tray_helper.MIN_MACOS_VERSION, ARCHFLAGS='-arch x86_64',
                   OPENSSL_DIR=str(built), OPENSSL_STATIC='1')

        def run(*command, cwd=None):
            subprocess.run(command, cwd=cwd, env=env, check=True, timeout=1800)

        tree = source(folder)
        run('perl', './Configure', 'darwin64-x86_64-cc', *OPTIONS, f'--prefix={built}', f'--openssldir={SETTINGS}', cwd=tree)
        run('make', f'-j{os.cpu_count() or 2}', cwd=tree)
        run('make', 'install_sw', cwd=tree)
        # Without the cache: a library that pip has compiled earlier is the one with the OpenSSL of Homebrew.
        run(sys.executable, '-m', 'pip', 'install', '--force-reinstall', '--no-cache-dir', '--no-binary', 'cryptography', pin)
    found = subprocess.run(
        [sys.executable, '-c', 'from cryptography.hazmat.backends.openssl.backend import backend\n'
                               'print(backend.openssl_version_text())'],
        capture_output=True, text=True, check=True, timeout=60).stdout.strip()
    if not found.startswith(f'OpenSSL {OPENSSL} '):
        raise SystemExit(f'cryptography uses {found or "an unknown library"} instead of OpenSSL {OPENSSL}.')
    print(f'{pin} with {found} inside, for macOS {tray_helper.MIN_MACOS_VERSION} and later')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
