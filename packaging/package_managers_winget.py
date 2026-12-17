"""Stage or check a WinGet catalog offline against a pinned Actions review bundle."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

import package_managers as pm
from package_managers_catalog import REPORT, read_file, sha
from proxy_workbench import release_provenance as origin
from proxy_workbench import update_preflight as local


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


def verified_review(review, report_sha256, version, commit, arch):
    """Only trust a digest from the successful prepare job, never one from the ZIP."""
    raw = read_file(review, REPORT)
    if sha(raw) != pm._strict(report_sha256, pm.SHA256_RE, 'review report SHA-256'):
        raise pm.PackageManagerError('Review report differs from the Actions log')
    report = json.loads(raw, object_pairs_hook=local._unique)
    if (not isinstance(report, dict) or report.get('version') != version
            or report.get('submitted') is not False or not isinstance(report.get('release'), dict)):
        raise pm.PackageManagerError('Expected an Actions review for this stable version')
    release = report['release']
    index = pm._strict(release.get('index_sha256'), pm.SHA256_RE, 'release index SHA-256')
    if release != dict(repository=origin.REPOSITORY, workflow=origin.WORKFLOW,
                       tag='v' + version, commit=commit, index_sha256=index):
        raise pm.PackageManagerError('Unexpected release repository, workflow, tag or commit')

    if not isinstance(report.get('targets'), dict) or not isinstance(report['targets'].get('winget'), dict):
        raise pm.PackageManagerError('Missing WinGet target')
    target = report['targets']['winget']
    name = f'{pm.PRODUCT}-{version}-windows-{arch}-setup.exe'
    if (arch != 'x64' or target['architecture'] != arch or target['artifact'] != name
            or target['package_id'] != pm.DEFAULT_PACKAGE_ID or type(target['signed']) is not bool):
        raise pm.PackageManagerError('Expected the verified Windows x64 setup from Actions')
    setup = dict(name=name, sha256=pm._strict(target['sha256'], pm.SHA256_RE, 'installer SHA-256'))
    project = pm.project_description(target['description'])
    installer = dict(product_code=pm._strict(target['app_id'], pm.GUID_RE, 'AppId') + '_is1')
    inputs = (version, dict(setup=setup), project, installer)

    # Recreate from the tagged metadata. Never interpret YAML or paths from the report.
    source = pm.render_winget(*inputs)
    paths = set(source) | {'scoop/proxy-workbench.json'}
    if 'homebrew' in report['targets']:
        paths.add('homebrew/proxy-workbench.rb')
    digests = report['files']
    if not isinstance(digests, dict) or paths != digests.keys():
        raise pm.PackageManagerError('Unexpected review layout')
    if any(sha(text.encode()) != digests[path] for path, text in source.items()):
        raise pm.PackageManagerError('Review files disagree with the release metadata')
    expected = {REPORT: report_sha256, **digests}
    expected[origin.INDEX] = sha(origin.checksum_bytes(expected))
    validate_tree(review, expected)
    return inputs, release, target


def prepare(review, report_sha256, dist, version, commit, arch, package_id, out=None, check=None):
    pm._strict(version, pm.VERSION_RE, 'version')
    pm._strict(commit, origin.COMMIT, 'commit')
    publisher, package = pm.winget_identifier(package_id).split('.')
    for root in (review, dist):
        local._require_release_dir(root)
    inputs, release, target = verified_review(review, report_sha256, version, commit, arch)
    index = read_file(dist, origin.INDEX)
    line = f"{target['sha256']}  {target['artifact']}".encode('ascii')
    if sha(index) != release['index_sha256'] or line not in index.splitlines():
        raise pm.PackageManagerError('Release index does not match the reviewed setup')
    setup = dist / target['artifact']
    stamp = local._stamp(setup)
    local._artifact_digest(setup, stamp, target['sha256'])

    folder = f'manifests/{publisher[0].lower()}/{publisher}/{package}/{version}'
    files = {f'{folder}/{Path(name).name}': text
             for name, text in pm.render_winget(*inputs, package_id=package_id).items()}
    report = dict(version=version, release=release, review_sha256=report_sha256,
                  targets=dict(winget=dict(target, package_id=package_id)), manifest_dir=folder)
    data, summary = pm.output_bytes(files, report)
    expected = {name: sha(raw) for name, raw in data.items()}
    data[origin.INDEX] = origin.checksum_bytes(expected)
    expected[origin.INDEX] = sha(data[origin.INDEX])
    if check is not None:
        validate_tree(check, expected)
        local._require_unchanged(setup, stamp)
        return summary

    if str(out).startswith(('//', '\\\\')) or out.is_symlink() or out.exists():
        raise pm.PackageManagerError('Output must be a new local directory')
    for parent in out.parents:
        if parent.exists() or parent.is_symlink():
            local._require_release_dir(parent)
            break
    out = out.resolve()
    if out.exists() or str(out).startswith(('//', '\\\\')):
        raise pm.PackageManagerError('Output must be a new local directory')
    if any(p.exists() and (p.samefile(review) or p.samefile(dist)) for p in out.parents):
        raise pm.PackageManagerError('Stage outside the inputs')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp)
        for name, raw in data.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(raw)
        validate_tree(stage, expected)
        local._require_unchanged(setup, stamp)
        if out.exists() or out.is_symlink():
            raise pm.PackageManagerError('Output already exists')
        stage.rename(out)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review', type=Path, required=True, help='extracted Actions review bundle')
    parser.add_argument('--report-sha256', required=True, help='Review report SHA-256 from the prepare job log')
    parser.add_argument('--dist', type=Path, required=True, help='release SHA256SUMS and installer')
    parser.add_argument('--version', required=True, help='stable X.Y.Z')
    parser.add_argument('--commit', required=True, help='full release commit')
    parser.add_argument('--arch', required=True, choices=('x64',))
    parser.add_argument('--package-id', required=True, help='candidate Publisher.Package')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out', type=Path, help='new catalog directory')
    mode.add_argument('--check', type=Path, help='verify an existing catalog without writing')
    args = parser.parse_args(argv)
    try:
        summary = prepare(**vars(args))
    except (pm.PackageManagerError, local.Refusal, OSError, ValueError, RecursionError, KeyError) as error:
        print(f'WinGet catalog refused: {error}', file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
