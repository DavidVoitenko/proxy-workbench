"""Stage a local kit. Use local --help for pinned builds or transfer --help for validated Actions catalogs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import package_managers as pm

from proxy_workbench.delivery import release_proof
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as local

# Paths are fixed here, never supplied by a previous report or a checkout.
LAYOUT = {
    'homebrew': ('homebrew/proxy-workbench.rb', 'homebrew-tap', 'Casks/proxy-workbench.rb'),
    'scoop': ('scoop/proxy-workbench.json', 'scoop-bucket', 'bucket/proxy-workbench.json'),
}
REPORT = 'package-managers.json'


def read_file(root, relative, *, optional=False):
    """Read only our named files, without traversing links under a catalog root."""
    path = root
    for part in Path(relative).parts:
        path = path / part
        if path.is_symlink():
            raise pm.PackageManagerError(f'Cannot use a link: {path}')
    try:
        stamp = local._stamp(path)
    except local.Refusal as error:
        raise pm.PackageManagerError(f'Expected a regular, nonempty catalog file: {path}') from error
    except FileNotFoundError:
        if optional:
            return None
        raise
    if stamp[2] > pm.MAX_MANIFEST_BYTES:
        raise pm.PackageManagerError(f'Catalog file too large: {path}')
    with local._checked_open(path, stamp) as stream:
        return stream.read(pm.MAX_MANIFEST_BYTES + 1)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked_release(release, version, commit):
    index = pm._strict(release.get('index_sha256'), pm.SHA256_RE, 'release index SHA-256')
    expected = {'repository': origin.REPOSITORY, 'workflow': origin.WORKFLOW,
                'tag': 'v' + version, 'commit': commit, 'index_sha256': index}
    if 'proof_sha256' in release:
        expected['proof_sha256'] = pm._strict(release['proof_sha256'], pm.SHA256_RE, 'release proof SHA-256')
    if release != expected:
        raise pm.PackageManagerError('Wrong release repository, workflow, tag or commit')
    return expected


def check_proof(directory, proof, tag, commit, pin, index_sha256, artifacts=None):
    """Require the entire saved release, including files no package manager installs."""
    args = argparse.Namespace(action='check', tag=tag, commit=commit, directory=directory,
                              proof=proof, proof_sha256=pin, file=None, platform=None)
    _, names = release_proof.verify(args)
    index = read_file(directory, origin.INDEX)
    if sha(index) != index_sha256:
        raise pm.PackageManagerError('Release index differs from the reviewed release')
    # The verifier already enforced a canonical index and every digest. Bind
    # each generated manifest and the installed Windows payload to its entry.
    if artifacts and not set(origin.checksum_bytes(artifacts).splitlines()) <= set(index.splitlines()):
        raise pm.PackageManagerError('Catalog artifacts disagree with the attested release')
    return names


def validate_tree(root, expected):
    """Match the exact generated subset, including case, whitespace and directory contents."""
    children = {}
    for name in expected:
        path = Path(name)
        while path.name:
            children.setdefault(path.parent, set()).add(path.name)
            path = path.parent
    for folder in sorted(children, key=lambda p: len(p.parts)):
        directory = root / folder
        local._require_release_dir(directory)
        if {p.name for p in directory.iterdir()} != children[folder]:
            raise pm.PackageManagerError(f'Unexpected file set in {directory}')
    for name, digest in expected.items():
        if sha(read_file(root, name)) != digest:
            raise pm.PackageManagerError(f'File differs from the verified release: {name}')


def write_bundle(out, files, report):
    """Keep the report pin independent of the files read back from disk."""
    data, summary = pm.output_bytes(files, report)
    checksums = {**summary['files'], REPORT: sha(data[REPORT])}
    data[origin.INDEX] = origin.checksum_bytes(checksums)
    pm.write_bytes(out, data)
    validate_tree(out, {**checksums, origin.INDEX: sha(data[origin.INDEX])})
    return summary, checksums[REPORT]


def baseline(previous, version):
    """Verify a retained kit. Its hashes only identify the files being replaced."""
    if previous is None:
        return None, {}
    raw = read_file(previous, REPORT)
    report = json.loads(raw, object_pairs_hook=local._unique)
    if not isinstance(report, dict) or report.get('submitted') is not False:
        raise pm.PackageManagerError('Expected a previous catalog report')
    old = pm._strict(report.get('version'), pm.VERSION_RE, 'previous version')
    if pm.desktop.compare_versions(version, old) <= 0:
        raise pm.PackageManagerError(f'Expected a newer version than {old}')
    paths = {f'{folder}/{name}' for _, folder, name in LAYOUT.values()}
    files = report.get('files')
    if not isinstance(files, dict) or not files or not files.keys() <= paths:
        raise pm.PackageManagerError('Unexpected previous catalog layout')
    digests = {name: sha(read_file(previous, name)) for name in files}
    sums = origin.checksum_bytes({REPORT: sha(raw), **digests})
    if files != digests or read_file(previous, origin.INDEX) != sums:
        raise pm.PackageManagerError('Previous catalog checksums do not match')
    return old, files


def check_cask_upgrade(previous, version, images):
    """Read only the fixed URL stanzas of our previous cask. Never evaluate Ruby."""
    urls = [line.strip() for line in previous.splitlines() if line.lstrip().startswith(b'url ')]
    known = {}
    for arch in pm.MAC_ARCHES:
        image = f'{pm.PRODUCT}-{version}-macos-{arch}.dmg'
        known[f'url "{pm.release_url(version, image)}"'.encode()] = arch
    if not urls or len(set(urls)) != len(urls) or set(urls) - known.keys():
        raise pm.PackageManagerError('Cannot determine previous Homebrew architectures')
    missing = {known[url] for url in urls} - images.keys()
    if missing:
        raise pm.PackageManagerError('Homebrew update missing disk images for: ' + ', '.join(sorted(missing)))


def prepare(dist, version, out, *, tap=None, bucket=None, previous=None):
    roots = {target: root for target, root in [('homebrew', tap), ('scoop', bucket)] if root is not None}
    if not roots:
        raise pm.PackageManagerError('Select --tap and/or --bucket')
    version = pm._strict(version, pm.VERSION_RE, 'version')
    if str(out).startswith(('//', '\\\\')) or out.is_symlink():
        raise pm.PackageManagerError(f'{out} must be a new directory on a local disk')
    out = out.resolve()
    if out.exists():
        raise pm.PackageManagerError(f'{out} must be a new directory')
    for root in (dist, previous, *roots.values()):
        if root is None:
            continue
        if str(root).startswith(('//', '\\\\')) or root.is_symlink() or not root.is_dir():
            raise pm.PackageManagerError(f'Expected a local directory: {root}')
        # samefile also catches alternate casing on case-insensitive macOS volumes.
        if any(parent.exists() and parent.samefile(root) for parent in out.parents):
            raise pm.PackageManagerError(f'Stage outside the input directory: {root}')
    old, digests = baseline(previous, version)
    generated, report = pm.generate(dist, version, targets=roots)
    staged = {}
    report['previous_version'] = old
    report['replaces'] = {}
    for target, root in roots.items():
        source, folder, name = LAYOUT[target]
        relative = f'{folder}/{name}'
        data = read_file(root, name, optional=True)
        if previous is None:
            if data is not None:
                raise pm.PackageManagerError(f'{root / name} exists; supply --previous to update')
        elif data is None or sha(data) != digests.get(relative):
            raise pm.PackageManagerError(f'Conflict: {root / name} does not match the previous kit')
        else:
            if target == 'homebrew':
                check_cask_upgrade(data, old, report['targets'][target]['artifacts'])
            report['replaces'][relative] = digests[relative]
        staged[relative] = generated[source]

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp)
        summary, _ = write_bundle(stage, staged, report)
        stage.rename(out)
    return summary


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ['local']:
        import package_managers_local
        return package_managers_local.main(argv[1:])
    if argv[:1] == ['transfer']:
        import package_managers_transfer
        return package_managers_transfer.main(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', type=Path, required=True, help='local build manifests and artifacts')
    parser.add_argument('--version', required=True, help='stable X.Y.Z')
    parser.add_argument('--tap', type=Path, help='read-only Homebrew tap root')
    parser.add_argument('--bucket', type=Path, help='read-only Scoop bucket root')
    parser.add_argument('--previous', type=Path, help='retained kit for the version being replaced')
    parser.add_argument('--out', type=Path, required=True, help='new directory outside the inputs')
    args = parser.parse_args(argv)
    try:
        result = prepare(**vars(args))
    except (pm.PackageManagerError, local.Refusal, OSError, ValueError, RecursionError) as error:
        print(f'Catalog kit not written: {error}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
