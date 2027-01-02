"""Build, launch and name the Linux AppImage of a release, or check the finished pair.

    python packaging/build_appimage_release.py --dist dist
    python packaging/build_appimage_release.py --verify dist

The build runs natively on x86_64 or arm64 Linux as an ordinary user. It fetches
one reviewed type-2 runtime, freezes the committed sources with
``build_linux_appimage``, starts the result without FUSE through ``ci_appimage``
and only then gives the file its release name, next to its ``.sha256``. Nothing
is overwritten and a failed check leaves no file behind.

The frozen program needs a C library at least as new as the one on the build
machine, so the release job uses the oldest maintained runner image. The version
is part of the printed receipt.
"""
from __future__ import annotations

import argparse
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.base.branding import PRODUCT_VERSION

RUNTIME_URL = 'https://github.com/AppImage/type2-runtime/releases/download'
# Reviewed runtimes, in order of preference. The project replaces the files of
# "continuous" with every change. ci.yml notices that, so review the new build
# and change both pins together. A release does not wait for it: the dated
# release keeps its files, and the image is launched with it like with the other.
RUNTIMES = {
    'continuous': {
        'x86_64': '617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46',
        'aarch64': '9a72a744d221576c9347ec074243acc5c3c7568896b12714e0e82e9f0bf47900',
    },
    '20251108': {
        'x86_64': '2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d',
        'aarch64': '00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444',
    },
}
RELEASE_ARCH = {'x86_64': 'x86_64', 'aarch64': 'arm64'}
ELF_MACHINE = {'x86_64': 62, 'arm64': 183}
MAX_RUNTIME = 16 << 20
ATTEMPTS = 3
RETRY_WAIT_S = 5


class ReleaseError(Exception):
    """No AppImage with a release name may exist after this."""


class _OnlyHttps(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith('https://'):
            raise ReleaseError('The AppImage runtime was redirected away from HTTPS.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def machine():
    name = platform.machine()
    if sys.platform != 'linux' or name not in RELEASE_ARCH:
        raise ReleaseError('Build the AppImage natively on x86_64 or arm64 Linux.')
    return name


def _download(url, opener):
    """The body, or the reason why there is none."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with opener.open(url, timeout=60) as response:
                return response.read(MAX_RUNTIME + 1), None
        except (OSError, HTTPException) as error:
            if attempt == ATTEMPTS:
                return None, f'download failed ({type(error).__name__})'
            time.sleep(RETRY_WAIT_S)


def fetch_runtime(name, folder, *, opener=None):
    """Download a reviewed runtime. Only the expected bytes are written to disk."""
    opener = opener or urllib.request.build_opener(_OnlyHttps)
    problems = []
    for release, pins in RUNTIMES.items():
        data, problem = _download(f'{RUNTIME_URL}/{release}/runtime-{name}', opener)
        if data is not None:
            if hashlib.sha256(data).hexdigest() == pins[name]:
                path = Path(folder) / f'runtime-{name}'
                path.write_bytes(data)
                return path
            problem = 'differs from its pin, review the new build'
        problems.append(f'{release}: {problem}')
        print(f'AppImage runtime {problems[-1]}', file=sys.stderr)
    raise ReleaseError('No reviewed AppImage runtime is available. ' + '; '.join(problems))


def runtime_digest(path, name):
    """The pin this local file matches. Nothing else may become part of a release."""
    with Path(path).open('rb') as stream:
        digest = hashlib.sha256(stream.read(MAX_RUNTIME + 1)).hexdigest()
    if digest not in {pins[name] for pins in RUNTIMES.values()}:
        raise ReleaseError('The supplied AppImage runtime is not one of the reviewed builds.')
    return digest


def check_program(image, pins, work):
    """Ask the packed program itself for its version and its built-in publishers."""
    from verify_delivery import child_environment

    home = work / 'probe'
    home.mkdir()
    # The portable profile is created beside the image, so keep a separate copy.
    copy = home / 'Workbench.AppImage'
    copy.write_bytes(image.read_bytes())
    copy.chmod(0o700)
    env = child_environment(home, {'APPIMAGE_EXTRACT_AND_RUN': '1'})

    def run(*args):
        return subprocess.run([str(copy), *args], env=env, cwd=home, capture_output=True, text=True, timeout=120)

    version = run('--version')
    if version.returncode or PRODUCT_VERSION not in re.findall(r'[0-9][0-9A-Za-z.]*', version.stdout):
        raise ReleaseError(f'The packed program does not report version {PRODUCT_VERSION}.')
    if pins is not None:
        assets, desktop = pins
        if run('asset-catalog', 'publishers', '--expect-assets', assets, '--expect-desktop', desktop).returncode:
            raise ReleaseError('The packed program does not contain the expected public update keys.')


def write_pair(image, digest, target):
    """Create the image and its checksum together, or neither of them."""
    checksum = target.with_name(target.name + '.sha256')
    try:
        with checksum.open('x', encoding='ascii', newline='\n') as stream:
            stream.write(f'{digest}  {target.name}\n')
    except FileExistsError:
        raise ReleaseError(f'{checksum.name} already exists.') from None
    try:
        image.chmod(0o755)
        os.link(image, target)
    except OSError as error:
        checksum.unlink()
        raise ReleaseError(f'Cannot create {target.name}: {type(error).__name__}.') from None


def build(dist, *, publishers=None, runtime=None):
    """Return the receipt of a launched AppImage that now has its release name."""
    import build_asset_wheel as keys
    import build_linux_appimage as builder
    import ci_appimage

    arch = machine()
    if publishers is not None:
        keys._validate(*publishers)
    pins = publishers and tuple(hashlib.sha256(public).hexdigest() for public in publishers)
    name = origin.appimage_name(PRODUCT_VERSION, RELEASE_ARCH[arch])
    dist = Path(dist).absolute()
    dist.mkdir(parents=True, exist_ok=True)
    target = dist / name
    for path in (target, dist / f'{name}.sha256'):
        if os.path.lexists(path):  # before a build of several minutes
            raise ReleaseError(f'{path.name} already exists.')
    # Stay on the file system of the output, so that publishing is one hard link.
    with tempfile.TemporaryDirectory(dir=dist, prefix='.appimage-') as temporary:
        work = Path(temporary).resolve()
        if runtime is None:
            runtime = fetch_runtime(arch, work)
        digest = runtime_digest(runtime, arch)
        image = work / 'built.AppImage'
        receipt = builder.build_image(image, Path(runtime), digest, publishers=publishers)
        launch = work / 'launch'
        launch.mkdir()
        ci_appimage.verify(image, receipt, launch)
        check_program(image, pins, work)
        with image.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != receipt['sha256']:
                raise ReleaseError('The AppImage changed while it was being checked.')
        write_pair(image, receipt['sha256'], target)
    return dict(receipt, name=name, bytes=target.stat().st_size, version=PRODUCT_VERSION,
                executed=True, publishers=pins and dict(zip(('assets', 'desktop'), pins, strict=True)),
                requires=os.confstr('CS_GNU_LIBC_VERSION'))


def verify(folder, version=PRODUCT_VERSION):
    """Require exactly the images of this version for both architectures and their sums."""
    folder = Path(folder)
    names = {arch: origin.appimage_name(version, arch) for arch in origin.LINUX_ARCHES}
    if {path.name for path in folder.iterdir()} != {*names.values(), *(f'{name}.sha256' for name in names.values())}:
        raise ReleaseError('Expected exactly one AppImage and one checksum per architecture.')
    found = {}
    for arch, name in names.items():
        with (folder / name).open('rb') as stream:
            head = stream.read(20)
            stream.seek(0)
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if (head[:7] != b'\x7fELF\x02\x01\x01' or head[8:11] != b'AI\x02'
                or int.from_bytes(head[18:20], 'little') != ELF_MACHINE[arch]):
            raise ReleaseError(f'{name} is not a type-2 AppImage for {arch}.')
        if (folder / f'{name}.sha256').read_bytes() != f'{digest}  {name}\n'.encode('ascii'):
            raise ReleaseError(f'{name} does not match its checksum.')
        found[name] = digest
    return found


def take_packages(source, folder, version=PRODUCT_VERSION):
    """Move the .deb and .rpm files of both processors beside the AppImages, and nothing else."""
    source, folder = Path(source), Path(folder)
    names = {name for arch in origin.LINUX_ARCHES for name in origin.linux_packages(version, arch)}
    if {path.name for path in source.iterdir()} != names | {f'{name}.sha256' for name in names}:
        raise ReleaseError('Expected exactly one .deb and one .rpm with their checksums per architecture.')
    found = {}
    for name in sorted(names):
        path = source / name
        with path.open('rb') as stream:
            head = stream.read(8)
            stream.seek(0)
            found[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        if not head.startswith(b'!<arch>\n' if name.endswith('.deb') else b'\xed\xab\xee\xdb'):
            raise ReleaseError(f'{name} is not a package of its kind.')
        if (source / f'{name}.sha256').read_bytes() != f'{found[name]}  {name}\n'.encode('ascii'):
            raise ReleaseError(f'{name} does not match its checksum.')
        if os.path.lexists(folder / name) or os.path.lexists(folder / f'{name}.sha256'):
            raise ReleaseError(f'{name} already exists.')
    for path in sorted(source.iterdir()):
        os.replace(path, folder / path.name)
    return found


def main(argv=None):
    import build_linux_portable as source

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dist', type=Path, help='output folder for the AppImage of this machine')
    mode.add_argument('--verify', type=Path, metavar='DIR', help='check the finished pair for both architectures')
    parser.add_argument('--packages', type=Path, metavar='DIR', help='with --verify: take the .deb and .rpm files from there')
    parser.add_argument('--runtime', type=Path, help='use this local copy of a reviewed runtime')
    source.publisher_options(parser)
    args = parser.parse_args(argv)
    if args.verify and args.runtime:
        parser.error('--runtime is only used when building')
    if args.packages and not args.verify:
        parser.error('--packages is only used with --verify')
    try:
        publishers = source.publisher_keys(args, building=args.dist is not None)
        result = verify(args.verify) if args.verify else build(args.dist, publishers=publishers, runtime=args.runtime)
        if args.packages:
            result |= take_packages(args.packages, args.verify)
    except (ReleaseError, OSError, ValueError, KeyError, RuntimeError, tarfile.TarError,
            subprocess.SubprocessError) as error:
        print(f'AppImage release failed: {error}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
