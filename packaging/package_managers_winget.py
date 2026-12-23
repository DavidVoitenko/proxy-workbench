"""Stage or check a WinGet catalog offline against a pinned Actions review bundle."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import package_managers as pm
from package_managers_catalog import (
    REPORT,
    checked_release,
    read_file,
    sha,
    validate_tree,
)

from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as local


def verified_review(review, report_sha256, version, commit, arch):
    """Only trust a digest from the successful prepare job, never one from the ZIP."""
    raw = read_file(review, REPORT)
    if sha(raw) != pm._strict(report_sha256, pm.SHA256_RE, 'review report SHA-256'):
        raise pm.PackageManagerError('Review report differs from the Actions log')
    report = json.loads(raw, object_pairs_hook=local._unique)
    if (not isinstance(report, dict) or (version is not None and report.get('version') != version)
            or report.get('submitted') is not False or not isinstance(report.get('release'), dict)):
        raise pm.PackageManagerError('Expected an Actions review for this stable version')
    # A previous release is identified by its independent review log pin.
    if version is None:
        version = pm._strict(report.get('version'), pm.VERSION_RE, 'previous version')
        commit = pm._strict(report['release'].get('commit'), origin.COMMIT, 'previous commit')
    release = checked_release(report['release'], version, commit)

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


def check_layout(root, current, *, applied, recovering):
    version = current['version']
    parent = root
    for part in Path(current['manifest_dir']).parent.parts:
        if parent.exists() and any(p.name.casefold() == part.casefold() and p.name != part for p in parent.iterdir()):
            raise pm.PackageManagerError(f'WinGet path case conflict for {part} in {parent}')
        parent /= part
        if parent.exists() or parent.is_symlink():
            local._require_release_dir(parent)

    latest = None
    names = {Path(path).name: digest for path, digest in current['files'].items()}
    if parent.exists():
        for child in parent.iterdir():
            local._require_release_dir(child)
            if (recovering or applied) and child.name == version:
                if {p.name for p in child.iterdir()} - names.keys():
                    raise pm.PackageManagerError(f'Unexpected WinGet files: {child}')
                continue
            if not pm.VERSION_RE.fullmatch(child.name) or pm.desktop.compare_versions(version, child.name) <= 0:
                raise pm.PackageManagerError(f'Unexpected or non-older WinGet entry: {child}')
            if latest is None or pm.desktop.compare_versions(child.name, latest) > 0:
                latest = child.name
    if applied:
        validate_tree(parent / version, names)
    return parent, latest


def check_checkout(root, current, previous_review, previous_report_sha256, *, applied=False, recovering=False,
                   require_previous=False):
    """Check only the selected identifier, without parsing YAML from the checkout."""
    local._require_release_dir(root)
    if (previous_review is None) != (previous_report_sha256 is None):
        raise pm.PackageManagerError('Use --previous-review and --previous-report-sha256 together')
    parent, latest = check_layout(root, current, applied=applied, recovering=recovering)
    if previous_review is None:
        if require_previous and latest is not None:
            raise pm.PackageManagerError(f'WinGet {latest} exists. Supply --previous-review and --previous-report-sha256')
        return None

    local._require_release_dir(previous_review)
    inputs, release, old = verified_review(previous_review, previous_report_sha256, None, None, 'x64')
    old_version, _, _, installer = inputs
    if latest != old_version:
        raise pm.PackageManagerError(f'Latest WinGet version {latest} differs from previous review {old_version}')
    target = current['targets']['winget']
    if old['app_id'] != target['app_id']:
        raise pm.PackageManagerError('WinGet upgrade would change the Inno ProductCode')
    if type(target['signed']) is not bool:
        raise pm.PackageManagerError('Expected the installer signing flag from Actions')
    if old['signed'] and not target['signed']:
        raise pm.PackageManagerError('WinGet upgrade would replace a signed installer with an unsigned one')
    if old['sha256'] == target['sha256']:
        raise pm.PackageManagerError('WinGet upgrade reuses the previous installer')
    previous = pm.render_winget(*inputs, package_id=target['package_id'])
    validate_tree(parent / latest, {Path(path).name: sha(text.encode()) for path, text in previous.items()})
    return dict(previous_version=latest, previous_commit=release['commit'], previous_review_sha256=previous_report_sha256,
                previous_installer_sha256=old['sha256'], previous_signed=old['signed'], signed=target['signed'],
                package_id=target['package_id'], product_code=installer['product_code'])


def prepare(review, report_sha256, dist, version, commit, arch, package_id, out=None, check=None,
            checkout=None, previous_review=None, previous_report_sha256=None, check_applied=False):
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
    if check_applied and (check is None or checkout is None):
        raise pm.PackageManagerError('--check-applied requires --check and --checkout')
    if checkout is None and (previous_review is not None or previous_report_sha256 is not None):
        raise pm.PackageManagerError('Supply --checkout to check a WinGet upgrade')
    if checkout is not None:
        # Keep the kit portable. Local checkout evidence belongs only in CLI output.
        upgrade = check_checkout(checkout, summary, previous_review, previous_report_sha256,
                                 applied=check_applied, require_previous=True)
        summary = dict(summary, winget_upgrade=upgrade, checkout_verified=check_applied)
    expected = {name: sha(raw) for name, raw in data.items()}
    data[origin.INDEX] = origin.checksum_bytes(expected)
    expected[origin.INDEX] = sha(data[origin.INDEX])
    if check is not None:
        validate_tree(check, expected)
        if checkout is not None and check.samefile(checkout):
            raise pm.PackageManagerError('Use separate directories for the kit and the WinGet checkout')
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
    roots = [root for root in (review, dist, checkout, previous_review) if root is not None]
    if any(p.exists() and any(p.samefile(root) for root in roots) for p in out.parents):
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
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--review', type=Path, required=True, help='extracted Actions review bundle')
    parser.add_argument('--report-sha256', required=True, help='Review report SHA-256 from the prepare job log')
    parser.add_argument('--dist', type=Path, required=True, help='release SHA256SUMS and installer')
    parser.add_argument('--version', required=True, help='stable X.Y.Z')
    parser.add_argument('--commit', required=True, help='full release commit')
    parser.add_argument('--arch', required=True, choices=('x64',))
    parser.add_argument('--package-id', required=True, help='candidate Publisher.Package')
    parser.add_argument('--checkout', type=Path, help='read-only WinGet checkout to check before handoff')
    parser.add_argument('--previous-review', type=Path, help='extracted Actions review for the latest checkout version')
    parser.add_argument('--previous-report-sha256', help='previous Review report SHA-256 from the prepare job log')
    parser.add_argument('--check-applied', action='store_true', help='also verify the new version in the checkout')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out', type=Path, help='new catalog directory')
    mode.add_argument('--check', type=Path, help='verify an existing catalog without writing')
    args = parser.parse_args(argv)
    try:
        summary = prepare(**vars(args))
    except (pm.PackageManagerError, local.Refusal, OSError, ValueError, RecursionError, KeyError, TypeError) as error:
        print(f'WinGet catalog refused: {error}', file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
