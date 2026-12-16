"""Build a new portable source folder from committed application files."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile

from linux_portable import MANIFEST, verify_bundle

ROOT = Path(__file__).resolve().parents[1]
# Use only the shipped examples and public demo, never a user's gallery.
STATIC = {
    'LICENSE', 'requirements.txt', 'packaging/portable-source.md', 'proxy_workbench/openapi.json',
    'proxy_workbench/source-catalog.json', 'proxy_workbench/sources.json',
    'proxy_workbench/vpn-cores.json', 'proxy_workbench/data/exit-regions.json',
    'proxy_workbench/data/service_sets.json',
    'docs/demo.html', 'docs/demo.js', 'docs/demo.css', 'docs/privacy.md', 'docs/privacy.ru.md',
    'docs/assets/social-preview.png', 'examples/gallery/demo-public-api.json',
    'examples/gallery/demo-status-page.json', 'examples/gallery/service-basic.json',
    'examples/gallery/service-search.json',
}
SOURCE = re.compile(r'proxy_workbench/(?:[A-Za-z_]\w*\.py|ui/(?:i18n/)?[\w-]+\.(?:html|css|js))')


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
            if name == 'packaging/portable-source.md':
                name = 'START.md'
            name = name.replace('docs/', 'proxy_workbench/demo/').replace(
                'examples/gallery/', 'proxy_workbench/gallery/')
            files[name] = reader.extractfile(member).read()
    # The builder's companion launcher requires a manifest even if a copy
    # operation accidentally drops the manifest itself.
    launcher = Path(__file__).with_name('linux_portable.py').read_bytes()
    if launcher.count(b'BUNDLED = False') != 1:
        raise ValueError('incompatible portable launcher')
    files['packaging/linux_portable.py'] = launcher.replace(b'BUNDLED = False', b'BUNDLED = True')
    return files


def build(destination):
    files = sources()
    destination.mkdir(mode=0o700)  # exclusive, with an existing parent
    hashes = {}
    for name, content in sorted(files.items()):
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(content)
        hashes[name] = hashlib.sha256(content).hexdigest()
    manifest = (json.dumps(hashes, indent=2, sort_keys=True) + '\n').encode()
    with (destination / MANIFEST).open('xb') as stream:
        stream.write(manifest)
    return verify_bundle(destination, hashlib.sha256(manifest).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--into', type=Path, required=True, help='new folder in a trusted directory')
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.into), indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        parser.error(str(exc))
