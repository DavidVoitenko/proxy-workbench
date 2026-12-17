"""Preview or apply a pinned Actions catalog to private local checkouts, offline."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import package_managers as pm
import package_managers_catalog as catalog
import package_managers_native as native

from proxy_workbench import release_provenance as origin
from proxy_workbench import update_preflight as local


def verified_catalogs(root, native_sha256, version, commit):
    raw = catalog.read_file(root, native.REPORT)
    if catalog.sha(raw) != pm._strict(native_sha256, pm.SHA256_RE, 'native report SHA-256'):
        raise pm.PackageManagerError('Native validation report differs from the validated job')
    report = json.loads(raw, object_pairs_hook=local._unique)
    pm._strict(version, pm.VERSION_RE, 'version')
    pm._strict(commit, origin.COMMIT, 'commit')
    index = pm._strict(report['release']['index_sha256'], pm.SHA256_RE, 'release index SHA-256')
    release = {'repository': origin.REPOSITORY, 'workflow': origin.WORKFLOW,
               'tag': 'v' + version, 'commit': commit, 'index_sha256': index}
    review = pm._strict(report['review_sha256'], pm.SHA256_RE, 'review SHA-256')
    if report['release'] != release or report['submitted'] is not False:
        raise pm.PackageManagerError('Wrong release or submission state')

    expected = {}

    def kit(folder):
        local._require_release_dir(root / folder)
        pin = report['files'][f'{folder}/{catalog.REPORT}']
        data = native.trusted_kit(root, folder, pin, expected)
        if (data['release'] != release or data['version'] != version
                or data['review_sha256'] != review or data['submitted'] is not False):
            raise pm.PackageManagerError('Catalogs must belong to this exact review')
        return data

    win, tap = kit('winget'), kit('tap-and-bucket')
    # The WinGet plan checks all original paths and digests before changing its
    # in-memory install URL. Only transfer the original release files.
    _, passed, skipped = native.winget.plan(win)
    _, scoop = native.scoop.plan(win, tap, expected)
    text, _, brew = native.homebrew_plan(win, tap, expected)
    allowed = {native.SCOOP}
    if text is not None:
        allowed.add(native.CASK)
    if {f'tap-and-bucket/{name}' for name in tap['files']} != allowed or expected != report['files']:
        raise pm.PackageManagerError('Unexpected validated catalog layout')
    checks = report['checks']
    if (checks['winget'] != native.WINGET or checks['scoop'] != scoop
            or checks['homebrew'] != brew or checks['winget_install'] not in (passed, skipped)):
        raise pm.PackageManagerError('Missing or inconsistent native validation evidence')
    expected[native.REPORT] = native_sha256
    expected[origin.INDEX] = catalog.sha(origin.checksum_bytes(expected))
    catalog.validate_tree(root, expected)
    return win, checks, expected


@dataclass(frozen=True)
class Change:
    root: Path
    name: str
    before: str | None
    data: bytes

    @property
    def path(self):
        return self.root / self.name

    def check(self, digest):
        local._require_release_dir(self.root)
        for directory in reversed(self.path.relative_to(self.root).parents):
            path = self.root / directory
            if os.path.lexists(path):
                local._require_release_dir(path)
        raw = catalog.read_file(self.root, self.name, optional=True)
        if (catalog.sha(raw) if raw is not None else None) != digest:
            raise pm.PackageManagerError(f'Conflict at {self.path}')


def apply_changes(changes):
    created, applied, scratch = [], [], []
    try:
        for change in changes:
            change.check(change.before)
            path = change.path
            for parent in reversed(path.relative_to(change.root).parents):
                directory = change.root / parent
                if not os.path.lexists(directory):
                    directory.mkdir()
                    created.append(directory)
                local._require_release_dir(directory)
            stage = Path(tempfile.mkdtemp(dir=path.parent, prefix='.proxy-workbench-'))
            scratch.append(stage)
            new = stage / 'new'
            with new.open('xb') as stream:
                stream.write(change.data)
            change.check(change.before)
            if change.before is None:
                # Exclusive creation even when another file appeared after preflight.
                os.link(new, path)
            else:
                os.link(path, stage / 'old', follow_symlinks=False)
                change.check(change.before)
                new.replace(path)
            applied.append((change, stage))
        for change in changes:
            change.check(catalog.sha(change.data))
    except BaseException as error:
        failures = []
        for change, stage in reversed(applied):
            try:
                # Never remove a subsequent edit during recovery.
                change.check(catalog.sha(change.data))
                if change.before is None:
                    change.path.unlink()
                else:
                    if catalog.sha(catalog.read_file(stage, 'old')) != change.before:
                        raise pm.PackageManagerError('Original changed during transfer')
                    (stage / 'old').replace(change.path)
                change.check(change.before)
            except (OSError, local.Refusal, pm.PackageManagerError) as failure:
                failures.append(f'{change.path} (inspect {stage}): {failure}')
                scratch.remove(stage)
        if failures:
            raise pm.PackageManagerError(f'{error}. Incomplete rollback: {failures}') from error
        raise
    finally:
        for stage in scratch:
            try:
                (stage / 'new').unlink(missing_ok=True)
                (stage / 'old').unlink(missing_ok=True)
                stage.rmdir()
            except OSError as error:
                print(f'Inspect temporary files in {stage}: {error}', file=sys.stderr)
        for directory in reversed(created):
            try:
                directory.rmdir()  # Only empty directories created by this invocation.
            except OSError:
                pass


def transfer(validated, native_sha256, version, commit, tap, bucket, winget, previous, apply):
    if not (tap or bucket or winget):
        raise pm.PackageManagerError('Choose --tap, --bucket or --winget')
    roots = []

    def checkout(path):
        if path is None:
            return None
        local._require_release_dir(path)
        root = path.resolve(strict=True)
        local._require_release_dir(root)
        for other in roots:
            if (any(p.samefile(other) for p in (root, *root.parents))
                    or any(p.samefile(root) for p in other.parents)):
                raise pm.PackageManagerError('Use separate, non-overlapping local directories')
        roots.append(root)
        return root

    validated, previous, tap, bucket, winget = map(checkout, (validated, previous, tap, bucket, winget))
    win, checks, digests = verified_catalogs(validated, native_sha256, version, commit)
    old, baseline = catalog.baseline(previous, version)
    changes = []

    def add(root, name, source, before=None):
        data = catalog.read_file(validated, source)
        if catalog.sha(data) != digests[source]:
            raise pm.PackageManagerError(f'Changed catalog file: {source}')
        change = Change(root, name, before, data)
        change.check(before)
        changes.append(change)

    for target, root in [('homebrew', tap), ('scoop', bucket)]:
        if root is None:
            continue
        if checks[target]['status'] != 'passed':
            raise pm.PackageManagerError(f'{target} has no validated manifest')
        _, folder, name = catalog.LAYOUT[target]
        relative = f'{folder}/{name}'
        add(root, name, f'tap-and-bucket/{relative}', baseline.get(relative))
    if winget:
        if checks['winget_install']['status'] != 'passed':
            raise pm.PackageManagerError('WinGet installation was not checked')
        for name in win['files']:
            add(winget, name, f'winget/{name}')
        parent = (winget / win['manifest_dir']).parent
        if parent.exists():
            for child in parent.iterdir():
                if not pm.VERSION_RE.fullmatch(child.name) or pm.desktop.compare_versions(version, child.name) <= 0:
                    raise pm.PackageManagerError(f'Unexpected or non-older WinGet entry: {child}')
                local._require_release_dir(child)
    if apply:
        apply_changes(changes)
    return {
        'release': win['release'], 'previous_version': old, 'native_sha256': native_sha256,
        'applied': apply, 'submitted': False, 'checks': checks,
        'changes': [{'path': str(c.path), 'before': c.before, 'after': catalog.sha(c.data)} for c in changes],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--validated', type=Path, required=True, help='extracted package-validated artifact')
    parser.add_argument('--native-sha256', required=True, help='native validation report SHA-256 from Actions')
    parser.add_argument('--version', required=True)
    parser.add_argument('--commit', required=True, help='full release commit')
    parser.add_argument('--tap', type=Path)
    parser.add_argument('--bucket', type=Path)
    parser.add_argument('--winget', type=Path)
    parser.add_argument('--previous', type=Path, help='trusted previous tap-and-bucket kit')
    parser.add_argument('--apply', action='store_true', help='write the files after checking all selected roots')
    args = parser.parse_args(argv)
    try:
        result = transfer(**vars(args))
    except (pm.PackageManagerError, local.Refusal, OSError, ValueError, RecursionError,
            TypeError, KeyError, AttributeError) as error:
        print(f'Catalog transfer failed: {error}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0
