"""Generate and import a pinned local release into private catalogs, without Actions or downloads."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import package_managers as pm
import package_managers_catalog as catalog
import package_managers_transfer as transfer
import package_managers_winget as manifests

from proxy_workbench.delivery import release_proof as proof
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as local


def pinned_build(dist, version, pin, targets, stamps):
    """The index may describe other platforms. Only open fixed build paths for selected targets."""
    pm._strict(version, pm.VERSION_RE, 'version')
    pm._strict(pin, pm.SHA256_RE, 'release index SHA-256')
    raw = catalog.read_file(dist, origin.INDEX)
    if catalog.sha(raw) != pin:
        raise pm.PackageManagerError('Release index SHA-256 mismatch')
    index = {}
    for line in raw.decode('ascii').splitlines():
        digest, _, name = line.partition('  ')
        pm._strict(name, pm.FILE_NAME_RE, 'release filename')
        index[name] = pm._strict(digest, pm.SHA256_RE, 'release file SHA-256')
    if origin.checksum_bytes(index) != raw:
        raise pm.PackageManagerError('Expected a sorted release index with unique names')

    platforms = []
    if 'scoop' in targets or 'winget' in targets:
        platforms.append('windows-x64')
    if 'homebrew' in targets:
        platforms.extend(f'macos-{arch}' for arch in pm.MAC_ARCHES
                         if (dist / f'{pm.PRODUCT}-{version}-macos-{arch}.manifest.json').exists())
    expected = {origin.INDEX: pin}
    publishers = {}
    for platform in platforms:
        stem = f'{pm.PRODUCT}-{version}-{platform}'
        name = stem + '.manifest.json'
        data = catalog.read_file(dist, name)
        expected[name] = catalog.sha(data)
        if expected[name] != index.get(name):
            raise pm.PackageManagerError(f'Unpinned or changed build manifest: {name}')
        manifest = json.loads(data, object_pairs_hook=local._unique)
        if (manifest.get('channel') != 'stable' or manifest.get('version') != version
                or manifest.get('notes_url') not in (None, f'{origin.PROJECT_URL}/releases/tag/v{version}')):
            raise pm.PackageManagerError(f'Unexpected version, channel or release source: {name}')
        allowed = origin.asset_names('v' + version, [platform])
        for item in manifest['artifacts']:
            asset = item['name']
            if (asset not in allowed or not asset.endswith(('.zip', '.exe', '.dmg'))
                    or asset not in index or index[asset] != item['sha256']):
                raise pm.PackageManagerError(f'Unexpected or unpinned build artifact: {asset}')
            expected[asset] = index[asset]
            signature = item['signature']
            if signature['signed']:
                # SignTool's authority field is empty. The Windows verifier
                # checks this certificate against every executable instead.
                if platform == 'windows-x64':
                    publishers[platform] = manifest['signing']['thumbprint'].upper()
                else:
                    publishers[platform] = signature['authority']
    checked, _ = proof.check_directory(dist, set(expected), expected, exact=False)
    stamps.update({path: (stamp, expected[path.name]) for path, stamp in checked.items()})
    files, report = pm.generate(dist, version, targets=targets)
    for target in ('winget', 'scoop'):
        if target in targets:
            asset = report['targets'][target]
            if expected.get(asset['artifact']) != asset['sha256']:
                raise pm.PackageManagerError(f'{target} build changed during verification')
    if 'winget' in targets:
        report['targets']['winget']['payload'] = {name: expected[name] for name in (pm.CLI_EXE, pm.GUI_EXE)}
    if 'homebrew' in targets:
        for image in report['targets']['homebrew']['artifacts'].values():
            if expected.get(image['name']) != image['sha256']:
                raise pm.PackageManagerError('Homebrew build changed during verification')
    report.update(index_sha256=pin, publishers=publishers, source=str(dist), verified_files=sorted(expected))
    return files, report


def winget_files(files, version):
    publisher, name = pm.DEFAULT_PACKAGE_ID.split('.')
    folder = f'manifests/{publisher[0].lower()}/{publisher}/{name}/{version}'
    return {f'{folder}/{Path(path).name}': text.encode()
            for path, text in files.items() if path.startswith('winget/')}


def prepare(dist, version, index_sha256, *, tap=None, bucket=None, winget=None,
            previous_dist=None, previous_version=None, previous_index_sha256=None,
            apply=False, recover=False, check_applied=False):
    if not (tap or bucket or winget):
        raise pm.PackageManagerError('Choose --tap, --bucket or --winget')
    if check_applied and (recover or apply):
        raise pm.PackageManagerError('--check-applied must run alone')
    previous = (previous_dist, previous_version, previous_index_sha256)
    if any(arg is not None for arg in previous) and not all(previous):
        raise pm.PackageManagerError('Use --previous-dist, --previous-version and --previous-index-sha256 together')
    paths = (dist, previous_dist, tap, bucket, winget)
    for path in paths:
        if path is not None:
            proof.check_folder(path)
    dist, previous_dist, tap, bucket, winget = transfer.separate_roots(*paths)
    roots = {'homebrew': tap, 'scoop': bucket, 'winget': winget}
    targets = [name for name, root in roots.items() if root]
    stamps = {}
    files, current = pinned_build(dist, version, index_sha256, targets, stamps)
    old_files, old = {}, None
    if previous_dist:
        pm._strict(previous_version, pm.VERSION_RE, 'previous version')
        if pm.desktop.compare_versions(version, previous_version) <= 0:
            raise pm.PackageManagerError(f'Expected a newer version than {previous_version}')
        old_files, old = pinned_build(previous_dist, previous_version, previous_index_sha256, targets, stamps)
        if tap:
            catalog.check_cask_upgrade(old_files[catalog.LAYOUT['homebrew'][0]].encode(), previous_version,
                                       current['targets']['homebrew']['artifacts'])
        if not old['publishers'].items() <= current['publishers'].items():
            raise pm.PackageManagerError('Upgrade loses a signature or changes publisher')
        if winget and old['targets']['winget']['sha256'] == current['targets']['winget']['sha256']:
            raise pm.PackageManagerError('WinGet upgrade reuses the previous installer')

    changes = []
    for target, (source, _, name) in catalog.LAYOUT.items():
        if roots[target]:
            before = catalog.sha(old_files[source].encode()) if old else None
            changes.append(transfer.Change(roots[target], name, before, files[source].encode()))
    if winget:
        data = winget_files(files, version)
        layout = {'version': version, 'manifest_dir': Path(next(iter(data))).parent.as_posix(),
                  'files': {name: catalog.sha(raw) for name, raw in data.items()}}
        parent, latest = manifests.check_layout(winget, layout, applied=check_applied, recovering=recover)
        current.update(layout)
        if latest != previous_version:
            raise pm.PackageManagerError(f'Latest WinGet version {latest} differs from previous build {previous_version}')
        if old:
            previous_hashes = {Path(path).name: catalog.sha(raw)
                               for path, raw in winget_files(old_files, latest).items()}
            catalog.validate_tree(parent / latest, previous_hashes)
        changes.extend(transfer.Change(winget, name, None, raw) for name, raw in data.items())

    for change in changes:
        if recover:
            change.check(change.before, change.after)
        else:
            change.check(change.after if check_applied else change.before)

    def verify_sources(*, rehash=False):
        for path, (stamp, digest) in stamps.items():
            local._require_unchanged(path, stamp)
            # Windows path timestamps can survive a same-size in-place edit.
            if rehash and proof.file_digest(path, stamp) != digest:
                raise pm.PackageManagerError(f'Release file changed during transfer: {path.name}')

    def before_commit():
        if winget:
            _, observed = manifests.check_layout(winget, layout, applied=True, recovering=False)
            if latest != observed:
                raise pm.PackageManagerError('WinGet checkout changed during transfer')
            if old:
                catalog.validate_tree(parent / latest, previous_hashes)
        verify_sources(rehash=True)

    verify_sources()
    plan = {'release': current, 'previous': old, 'submitted': False, 'native_validation': 'not_checked',
            'changes': [{'path': str(c.path), 'before': c.before, 'after': c.after} for c in changes]}
    return transfer.run_batch(changes, plan, winget, recover, apply, check_applied, before_commit)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='package_managers_catalog.py local', description=__doc__, allow_abbrev=False)
    parser.add_argument('--dist', type=Path, required=True, help='local release directory including SHA256SUMS')
    parser.add_argument('--version', required=True, help='stable X.Y.Z')
    parser.add_argument('--index-sha256', required=True, help='independently trusted SHA-256 of SHA256SUMS')
    parser.add_argument('--tap', type=Path, help='existing private Homebrew tap root')
    parser.add_argument('--bucket', type=Path, help='existing private Scoop bucket root')
    parser.add_argument('--winget', type=Path, help='existing private WinGet checkout root')
    parser.add_argument('--previous-dist', type=Path, help='retained release used for the last import')
    parser.add_argument('--previous-version', help='stable version being replaced')
    parser.add_argument('--previous-index-sha256', help='trusted SHA-256 of the previous release SHA256SUMS')
    parser.add_argument('--recover', action='store_true', help='preview interrupted recovery, add --apply to run')
    parser.add_argument('--check-applied', action='store_true', help='verify the selected catalog files')
    parser.add_argument('--apply', action='store_true', help='write the files after checking all selected roots')
    try:
        result = prepare(**vars(parser.parse_args(argv)))
    except origin.VerificationError as error:
        print('Local catalog refused:', origin.MESSAGES[error.code], error.name or '', file=sys.stderr)
        return 1
    except (pm.PackageManagerError, local.Refusal, OSError, ValueError, RecursionError,
            TypeError, KeyError, AttributeError) as error:
        print(f'Local catalog refused: {error}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0
