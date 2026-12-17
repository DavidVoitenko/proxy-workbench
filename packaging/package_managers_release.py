"""CI only. Verify a published release on native runners and prepare one review bundle."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import tomllib

import package_managers as pm
from proxy_workbench import release_provenance as origin


def source_file(commit, name):
    """Read only data from the release commit. Never run its Python or actions."""
    if not commit or not origin.COMMIT.fullmatch(commit):
        raise origin.VerificationError('invalid_target')
    return origin.gh('api', '-H', 'Accept: application/vnd.github.raw+json',
                     f'repos/{origin.REPOSITORY}/contents/{name}?ref={commit}')


def published(tag, commit):
    if not tag.startswith('v') or not pm.VERSION_RE.fullmatch(tag[1:]):
        raise pm.PackageManagerError('Expected a stable tag vX.Y.Z')
    release = origin._api(f'releases/tags/{tag}')
    if release.get('prerelease') is not False or not release.get('published_at'):
        raise pm.PackageManagerError('Expected a published stable release')
    return origin.release_info(tag, commit)


def download(directory, tag, commit, digests, platform):
    """Verify attestations for the index and this runner's inputs before parsing them."""
    names = {origin.INDEX}
    if platform == 'windows':
        names.update([pm.GUI_EXE, pm.CLI_EXE])
    prefix = f'{pm.PRODUCT}-{tag[1:]}-{platform}-'
    names.update(name for name in digests if name.startswith(prefix) and not name.endswith('.sha256'))
    patterns = [value for name in sorted(names) for value in ('--pattern', name)]
    origin.gh('release', 'download', tag, '--repo', origin.REPOSITORY,
              '--dir', str(directory), *patterns, timeout=600)
    origin.verify_files(directory, sorted(names), digests, commit)
    for name in names:
        if name.endswith('.manifest.json'):
            path = directory / name
            if path.stat().st_size > pm.MAX_MANIFEST_BYTES:
                raise pm.PackageManagerError(f'Build manifest too large: {name}')
            data = json.loads(path.read_bytes())
            if not isinstance(data, dict) or data.get('channel') != 'stable':
                raise pm.PackageManagerError(f'Expected a stable build manifest: {name}')
    return {name: digests[name] for name in names}


def macos(directory, tag, commit):
    commit, digests = published(tag, commit)
    inputs = download(directory, tag, commit, digests, 'macos')
    images = pm.macos_release(directory, tag[1:], skip_unnotarized=True)
    pm.confirm_unchanged(directory, inputs)
    return dict(tag=tag, commit=commit, index_sha256=digests[origin.INDEX], images=images)


def windows(directory, stage, out):
    tag = stage['tag']
    version = tag[1:]
    commit, digests = published(tag, stage['commit'])
    if stage['index_sha256'] != digests[origin.INDEX]:
        raise pm.PackageManagerError('The release changed between runners')
    inputs = download(directory, tag, commit, digests, 'windows')
    for name in ('pyproject.toml', 'LICENSE', 'packaging/windows-installer.iss'):
        (directory / Path(name).name).write_bytes(source_file(commit, name))
    if tomllib.loads((directory / 'pyproject.toml').read_text('utf-8'))['project']['version'] != version:
        raise pm.PackageManagerError('The tag and project version disagree')
    files, report = pm.generate(directory, version, targets=('winget', 'scoop'),
                                iss_path=directory / 'windows-installer.iss', project_dir=directory)
    images = stage['images']
    if images is None:
        report['skipped'] = dict(homebrew='Not all macOS builds were signed and notarized')
    else:
        expected = {}
        for arch in pm.MAC_ARCHES:
            name = f'{pm.PRODUCT}-{version}-macos-{arch}.dmg'
            expected[arch] = dict(name=name, sha256=digests[name])
        if images != expected:
            raise pm.PackageManagerError('The verified macOS images differ from the release')
        project = pm.project_facts(directory / 'pyproject.toml', directory / 'LICENSE')
        files.update(pm.render_homebrew(version, images, project))
        report['targets']['homebrew'] = dict(draft=True, artifacts=images)
    report['release'] = dict(repository=origin.REPOSITORY, workflow=origin.WORKFLOW,
                             tag=tag, commit=commit, index_sha256=digests[origin.INDEX])
    pm.confirm_unchanged(directory, inputs)
    summary = pm.write_outputs(out, files, report)
    checksums = dict(summary['files'])
    checksums['package-managers.json'] = pm.desktop.sha256_file(out / 'package-managers.json')
    pm.confirm_unchanged(out, checksums)
    (out / 'SHA256SUMS').write_bytes(origin.checksum_bytes(checksums))
    # Pin the report independently of the files in the downloadable bundle.
    print('Review report SHA-256:', checksums['package-managers.json'], file=sys.stderr)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='Windows only: new or empty output directory')
    args = parser.parse_args()
    if os.environ['GITHUB_REPOSITORY'].casefold() != origin.REPOSITORY.casefold():
        parser.error('Only the project repository is supported')
    try:
        with tempfile.TemporaryDirectory() as temporary:
            if args.out:
                if sys.platform != 'win32':
                    parser.error('Final assembly requires Windows')
                result = windows(Path(temporary), json.loads(os.environ['MACOS_REPORT']), args.out)
                print(json.dumps(result, indent=2))
                return 0
            if sys.platform != 'darwin':
                parser.error('macOS verification requires macOS')
            tag = os.environ.get('RELEASE_TAG', '')
            commit = os.environ.get('RELEASE_SHA') or None
            event = os.environ['GITHUB_EVENT_NAME']
            if event != 'workflow_dispatch' and not commit:
                raise origin.VerificationError('invalid_target')
            if event == 'workflow_run':
                # A dispatched source build can run on a branch and create the tag later.
                version = tomllib.loads(source_file(commit, 'pyproject.toml').decode())['project']['version']
                tag = f'v{version}'
            if event != 'workflow_dispatch' and not (tag.startswith('v') and pm.VERSION_RE.fullmatch(tag[1:])):
                print('Skipping a non-stable release')
                return 0
            stage = macos(Path(temporary), tag, commit)
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
                print(f'tag={tag}', file=output)
                print(f'report={json.dumps(stage)}', file=output)
    except origin.VerificationError as error:
        print(origin.MESSAGES[error.code], error.name or '', file=sys.stderr)
        return 1
    except (pm.PackageManagerError, OSError, ValueError, KeyError) as error:
        print(f'Package manifests not prepared: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
