"""Build a new portable source folder or verify a reproducible ZIP."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import subprocess
import tarfile
import tempfile

import build_asset_wheel as keys
from linux_portable import MANIFEST, verify_bundle

ROOT = Path(__file__).resolve().parents[1]
# Import the checkout's standard-library-only ZIP implementation without
# requiring an installation. The same verifier can be carried on its own.
sys.path.insert(0, str(ROOT))
try:
    from proxy_workbench.delivery.portable_verify import (
        SOURCE, STATIC, ZIP_ERRORS, archive_bytes, bundle_name, manifest_for, verify_zip,
    )
finally:
    sys.path.pop(0)


def publisher_options(parser):
    group = parser.add_argument_group('private build only (provide all four options once)')
    group.add_argument('--public-key-file', type=Path, action='append', help='asset Ed25519 public key (.pub)')
    group.add_argument('--publisher-sha256', action='append', help='trusted SHA-256 of raw asset public key')
    group.add_argument('--desktop-key-file', type=Path, action='append', help='separate Desktop public key (.pub)')
    group.add_argument('--desktop-key-sha256', action='append', help='trusted SHA-256 of raw Desktop public key')


def publisher_keys(args, *, building):
    options = (args.public_key_file, args.publisher_sha256, args.desktop_key_file, args.desktop_key_sha256)
    if not any(options):
        return None
    if not building:
        raise ValueError('publisher options are only available when building')
    if not all(option and len(option) == 1 for option in options):
        raise ValueError('supply all four publisher options exactly once')
    try:
        assets = keys.read_publisher(args.public_key_file[0], args.publisher_sha256[0])
        desktop = keys.read_publisher(args.desktop_key_file[0], args.desktop_key_sha256[0])
    except ImportError as exc:
        raise ValueError('private builds require the project dependencies') from exc
    keys._validate(assets, desktop)
    return assets, desktop


def sources(*, publishers=None):
    """Never traverse the working copy, even if it already has a profile."""
    if publishers is not None:
        # Programmatic builds must also provide two distinct, complete keys.
        assets, desktop = publishers
        if desktop is None:
            raise ValueError('private Linux builds require both publisher keys')
        keys._validate(assets, desktop)
    archive = subprocess.run(
        ['git', 'archive', '--format=tar', 'HEAD', '--', 'proxy_workbench', *sorted(STATIC)],
        cwd=ROOT, env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1'),
        check=True, stdout=subprocess.PIPE).stdout
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as reader:
        for member in reader:
            name = member.name
            if name not in STATIC and not SOURCE.fullmatch(name):
                continue
            if not member.isfile():
                raise ValueError(f'not a regular source file: {name}')
            files[bundle_name(name)] = reader.extractfile(member).read()
    # Read the launcher from the same commit, never from the working tree.
    launcher = files.get('packaging/linux_portable.py', b'')
    if launcher.count(b'BUNDLED = False') != 1:
        raise ValueError('incompatible portable launcher')
    files['packaging/linux_portable.py'] = launcher.replace(b'BUNDLED = False', b'BUNDLED = True')
    if publishers is not None:
        for name, public in ((keys.MODULE, assets), (keys.DESKTOP_MODULE, desktop)):
            files[name] = keys._pinned_code(files.get(name, b''), name, public)
    return files


def compile_bytecode(destination):
    """Compile Python modules deterministically with checked-hash invalidation."""
    script = (
        'import importlib.util, os, pathlib, py_compile, sys\n'
        'root = pathlib.Path(sys.argv[1]).resolve()\n'
        'for path in sorted((root / "proxy_workbench").rglob("*.py")):\n'
        '    rel = path.relative_to(root).as_posix()\n'
        '    cfile = importlib.util.cache_from_source(str(path))\n'
        '    py_compile.compile(str(path), cfile=cfile, dfile=rel,\n'
        '                       doraise=True, invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)\n'
        '    os.chmod(cfile, 0o644)\n'
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith('PYTHON')}
    env['PYTHONHASHSEED'] = '1'
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    subprocess.run([sys.executable, '-P', '-s', '-c', script, str(destination)],
                   check=True, env=env, stdin=subprocess.DEVNULL)


def build(destination, *, publishers=None, compile_pyc=False):
    files = sources(publishers=publishers)
    destination.mkdir(mode=0o700)  # exclusive, with an existing parent
    for name, content in sorted(files.items()):
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(content)
    if compile_pyc:
        compile_bytecode(destination)
        files = {
            path.relative_to(destination).as_posix(): path.read_bytes()
            for path in sorted(destination.rglob('*'))
            if path.is_file()
        }
    manifest = manifest_for(files)
    with (destination / MANIFEST).open('xb') as stream:
        stream.write(manifest)
    return verify_bundle(destination, hashlib.sha256(manifest).hexdigest())


def build_zip(destination, *, publishers=None):
    files = sources(publishers=publishers)
    files[MANIFEST] = manifest_for(files)
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix='.portable-') as staged:
        os.fchmod(staged.fileno(), 0o600)
        staged.write(archive_bytes(files))
        staged.flush()
        os.fsync(staged.fileno())
        receipt = verify_zip(Path(staged.name))
        # Publish only a verified file. link() refuses an existing name
        # atomically, including a dangling symlink or a concurrent creator.
        os.link(staged.name, destination)
        return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--into', type=Path, help='new folder in a trusted directory')
    mode.add_argument('--zip', type=Path, help='new portable ZIP in a trusted directory')
    mode.add_argument('--verify-zip', type=Path, help='verify a portable ZIP without extracting')
    parser.add_argument('--sha256', help='trusted SHA-256 of the entire ZIP for --verify-zip')
    parser.add_argument('--compile', action='store_true',
                        help='precompile deterministic checked-hash .pyc files (only with --into)')
    publisher_options(parser)
    args = parser.parse_args()
    if args.sha256 is not None and not args.verify_zip:
        parser.error('--sha256 requires --verify-zip')
    if args.compile and not args.into:
        parser.error('--compile requires --into')
    try:
        publishers = publisher_keys(args, building=not args.verify_zip)
        if args.verify_zip:
            result = verify_zip(args.verify_zip, args.sha256)
        elif args.zip:
            result = build_zip(args.zip, publishers=publishers)
        else:
            result = build(args.into, publishers=publishers, compile_pyc=args.compile)
        print(json.dumps(result, indent=2))
    except (OSError, subprocess.CalledProcessError, tarfile.TarError, *ZIP_ERRORS) as exc:
        parser.error(str(exc))
