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

from linux_portable import MANIFEST, verify_bundle

ROOT = Path(__file__).resolve().parents[1]
# Import the checkout's standard-library-only ZIP implementation without
# requiring an installation. The same verifier can be carried on its own.
sys.path.insert(0, str(ROOT))
try:
    from proxy_workbench.portable_verify import (
        SOURCE, STATIC, ZIP_ERRORS, archive_bytes, bundle_name, manifest_for, verify_zip,
    )
finally:
    sys.path.pop(0)


def sources():
    """Never traverse the working copy, even if it already has a profile."""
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
    return files


def build(destination):
    files = sources()
    destination.mkdir(mode=0o700)  # exclusive, with an existing parent
    for name, content in sorted(files.items()):
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(content)
    manifest = manifest_for(files)
    with (destination / MANIFEST).open('xb') as stream:
        stream.write(manifest)
    return verify_bundle(destination, hashlib.sha256(manifest).hexdigest())


def build_zip(destination):
    files = sources()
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
    args = parser.parse_args()
    if args.sha256 is not None and not args.verify_zip:
        parser.error('--sha256 requires --verify-zip')
    try:
        if args.verify_zip:
            result = verify_zip(args.verify_zip, args.sha256)
        elif args.zip:
            result = build_zip(args.zip)
        else:
            result = build(args.into)
        print(json.dumps(result, indent=2))
    except (OSError, subprocess.CalledProcessError, tarfile.TarError, *ZIP_ERRORS) as exc:
        parser.error(str(exc))
