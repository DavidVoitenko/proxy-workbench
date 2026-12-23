"""CI only. Verify a published release on native runners and stage review and catalog files."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

import package_managers as pm
import package_managers_catalog as catalog
import package_managers_winget as winget

from proxy_workbench.delivery import release_proof
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as local

SKIP_CASK = 'Not all macOS builds were signed and notarized'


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


def download(directory, tag, commit, digests, platform, *, proof=None):
    """Verify attestations for the index and this runner's inputs before parsing them."""
    if proof is not None:
        names = set(digests)
    else:
        names = {origin.INDEX}
        if platform == 'windows':
            names.update([pm.GUI_EXE, pm.CLI_EXE])
        prefix = f'{pm.PRODUCT}-{tag[1:]}-{platform}-'
        names.update(name for name in digests if name.startswith(prefix) and not name.endswith('.sha256'))
    patterns = [value for name in sorted(names) for value in ('--pattern', name)]
    origin.gh('release', 'download', tag, '--repo', origin.REPOSITORY,
              '--dir', str(directory), *patterns, timeout=600)
    pin = None
    if proof is None:
        origin.verify_files(directory, sorted(names), digests, commit)
    else:
        args = argparse.Namespace(action='save', tag=tag, commit=commit, directory=directory,
                                  proof=proof, file=None, platform=None)
        pin, _ = release_proof.verify(args)
        # Reopen the serialized evidence with the in-memory pin before trusting any manifest.
        catalog.check_proof(directory, proof, tag, commit, pin, digests[origin.INDEX])
    for name in names:
        if name.endswith('.manifest.json'):
            path = directory / name
            if path.stat().st_size > pm.MAX_MANIFEST_BYTES:
                raise pm.PackageManagerError(f'Build manifest too large: {name}')
            data = json.loads(path.read_bytes(), object_pairs_hook=local._unique)
            if not isinstance(data, dict) or data.get('channel') != 'stable':
                raise pm.PackageManagerError(f'Expected a stable build manifest: {name}')
    return {name: digests[name] for name in names}, pin


def macos(directory, tag, commit, proof=None):
    commit, digests = published(tag, commit)
    inputs, pin = download(directory, tag, commit, digests, 'macos', proof=proof)
    images = pm.macos_release(directory, tag[1:], skip_unnotarized=True)
    pm.confirm_unchanged(directory, inputs)
    stage = dict(tag=tag, commit=commit, index_sha256=digests[origin.INDEX])
    if pin is not None:
        stage['proof_sha256'] = pin
        print('Release proof SHA-256:', pin, file=sys.stderr)
    if images is None:
        stage['skipped'] = dict(homebrew=SKIP_CASK)
    else:
        stage['images'] = images
    return stage


def stage_catalogs(out, directory, review, pin, files, report):
    """Use only the current native checks. Never fetch or execute catalog contents."""
    if out.parent.resolve() != review.parent.resolve() or out.exists() or out.is_symlink():
        raise pm.PackageManagerError('Catalog output must be a new directory beside the review')
    version = report['version']
    release = report['release']
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp)
        # Recheck the whole review against its in-memory pin, including the installer and index.
        manifests = winget.prepare(review, pin, directory, version, release['commit'], 'x64',
                                    pm.DEFAULT_PACKAGE_ID, out=stage / 'winget')
        targets = {'scoop': report['targets']['scoop']}
        if 'skipped' not in report:
            targets['homebrew'] = report['targets']['homebrew']
        staged = {}
        for target in targets:
            source, root, name = catalog.LAYOUT[target]
            staged[f'{root}/{name}'] = files[source]
        kit = dict(report, targets=targets, review_sha256=pin, previous_version=None, replaces={})
        tap = stage / 'tap-and-bucket'
        _, digest = catalog.write_bundle(tap, staged, kit)
        stage.rename(out)
    print('Tap and bucket report SHA-256:', digest, file=sys.stderr)
    # Pass both in-memory report pins independently of the uploaded archive.
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            print('winget_sha256=' + catalog.sha(pm.report_bytes(manifests)), file=output)
            print('tap_sha256=' + digest, file=output)


def windows(directory, stage, out, catalogs=None, scoop_input=None, winget_input=None, require_proof=False):
    required = {'tag', 'commit', 'index_sha256'}
    if require_proof or isinstance(stage, dict) and 'proof_sha256' in stage:
        required.add('proof_sha256')
    if not isinstance(stage, dict) or set(stage) not in (required | {'images'}, required | {'skipped'}):
        raise pm.PackageManagerError('Expected the complete macOS verification report')
    pm._strict(stage['commit'], origin.COMMIT, 'verified release commit')
    pm._strict(stage['tag'], origin.TAG, 'verified release tag')
    if 'proof_sha256' in stage:
        pm._strict(stage['proof_sha256'], pm.SHA256_RE, 'release proof SHA-256')
    tag = stage['tag']
    version = tag[1:]
    commit, digests = published(tag, stage['commit'])
    if stage['index_sha256'] != digests[origin.INDEX]:
        raise pm.PackageManagerError('The release changed between runners')
    inputs, _ = download(directory, tag, commit, digests, 'windows')
    for name in ('pyproject.toml', 'LICENSE', 'packaging/windows-installer.iss'):
        (directory / Path(name).name).write_bytes(source_file(commit, name))
    if tomllib.loads((directory / 'pyproject.toml').read_text('utf-8'))['project']['version'] != version:
        raise pm.PackageManagerError('The tag and project version disagree')
    files, report = pm.generate(directory, version, targets=('winget', 'scoop'),
                                iss_path=directory / 'windows-installer.iss', project_dir=directory)
    if stage.get('skipped') == dict(homebrew=SKIP_CASK):
        report['skipped'] = stage['skipped']
    else:
        images = stage.get('images')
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
    if 'proof_sha256' in stage:
        report['release']['proof_sha256'] = stage['proof_sha256']
    pm.confirm_unchanged(directory, inputs)
    if winget_input is not None:
        # Pin the installed executables independently of the setup that will unpack them.
        report['targets']['winget']['payload'] = {name: inputs[name] for name in (pm.GUI_EXE, pm.CLI_EXE)}
    summary, pin = catalog.write_bundle(out, files, report)
    if catalogs is not None:
        stage_catalogs(catalogs, directory, out, pin, files, report)
    # Keep both release binaries out of the review and catalog bundles.
    for folder, manager in ((scoop_input, 'scoop'), (winget_input, 'winget')):
        if folder is not None:
            folder.mkdir()
            target = report['targets'][manager]
            name = target['artifact']
            shutil.copyfile(directory / name, folder / name)
            pm.confirm_unchanged(folder, {name: target['sha256']})
    # Pin the report independently of the files in the downloadable bundle.
    print('Review report SHA-256:', pin, file=sys.stderr)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='Windows only: new or empty output directory')
    parser.add_argument('--catalogs', type=Path, help='Windows only: new directory beside --out for catalog kits')
    parser.add_argument('--scoop-input', type=Path, help='New directory for the verified portable ZIP')
    parser.add_argument('--winget-input', type=Path, help='New directory for the verified Inno setup')
    parser.add_argument('--proof', type=Path, help='macOS: save and recheck full release evidence in a new file')
    parser.add_argument('--require-proof', action='store_true', help='Windows: require the macOS release proof pin')
    args = parser.parse_args()
    if (args.out and args.proof) or (not args.out and args.require_proof):
        parser.error('Use --proof on macOS and --require-proof on Windows')
    for folder in (args.scoop_input, args.winget_input):
        if folder and (not args.catalogs or folder.parent.resolve() != args.catalogs.parent.resolve()):
            parser.error('Windows inputs require a directory beside --catalogs')
    if args.catalogs and not args.out:
        parser.error('--catalogs requires --out')
    if os.environ['GITHUB_REPOSITORY'].casefold() != origin.REPOSITORY.casefold():
        parser.error('Only the project repository is supported')
    try:
        with tempfile.TemporaryDirectory() as temporary:
            if args.out:
                if sys.platform != 'win32':
                    parser.error('Final assembly requires Windows')
                stage = json.loads(os.environ['MACOS_REPORT'], object_pairs_hook=local._unique)
                result = windows(Path(temporary), stage, args.out, args.catalogs, args.scoop_input,
                                 args.winget_input, args.require_proof)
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
            stage = macos(Path(temporary), tag, commit, args.proof)
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
                print(f'tag={tag}', file=output)
                print(f'report={json.dumps(stage)}', file=output)
    except origin.VerificationError as error:
        print(origin.MESSAGES[error.code], error.name or '', file=sys.stderr)
        return 1
    except (pm.PackageManagerError, release_proof.InvalidProof, local.Refusal, OSError,
            ValueError, RecursionError, KeyError) as error:
        print(f'Package manifests not prepared: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
