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
import package_managers_winget as manifests

from proxy_workbench.delivery import release_proof
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as local


def verified_catalogs(root, native_sha256, version, commit):
    raw = catalog.read_file(root, native.REPORT)
    if catalog.sha(raw) != pm._strict(native_sha256, pm.SHA256_RE, 'native report SHA-256'):
        raise pm.PackageManagerError('Native validation report differs from the validated job')
    report = json.loads(raw, object_pairs_hook=local._unique)
    pm._strict(version, pm.VERSION_RE, 'version')
    pm._strict(commit, origin.COMMIT, 'commit')
    release = catalog.checked_release(report['release'], version, commit)
    review = pm._strict(report['review_sha256'], pm.SHA256_RE, 'review SHA-256')
    if report['submitted'] is not False:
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
    return win, tap, checks, expected


def verified_assets(win, tap, dist, proof):
    release = win['release']
    if 'proof_sha256' not in release:
        if dist is not None or proof is not None:
            raise pm.PackageManagerError('This legacy catalog has no trusted proof pin. Rerun all workflow jobs')
        return None
    if dist is None or proof is None:
        raise pm.PackageManagerError('This catalog requires --dist and --proof for offline release verification')
    target = win['targets']['winget']
    scoop = tap['targets']['scoop']
    artifacts = {target['artifact']: target['sha256'], scoop['artifact']: scoop['sha256'],
                 **{exe: target['payload'][exe] for exe in (pm.GUI_EXE, pm.CLI_EXE)}}
    if 'homebrew' in tap['targets']:
        images = tap['targets']['homebrew']['artifacts']
        for arch in pm.MAC_ARCHES:
            artifacts[images[arch]['name']] = images[arch]['sha256']
    return catalog.check_proof(dist, proof, release['tag'], release['commit'],
                               release['proof_sha256'], release['index_sha256'], artifacts)


@dataclass(frozen=True)
class Change:
    root: Path
    name: str
    before: str | None
    data: bytes

    @property
    def path(self):
        return self.root / self.name

    @property
    def stage(self):
        return self.root / STAGE

    @property
    def new(self):
        return self.stage / (self.path.name + '.new')

    @property
    def publish(self):
        return self.stage / 'publish'

    @property
    def after(self):
        return catalog.sha(self.data)

    def check(self, *allowed):
        local._require_release_dir(self.root)
        for directory in reversed(self.path.relative_to(self.root).parents):
            path = self.root / directory
            if os.path.lexists(path):
                local._require_release_dir(path)
        raw = catalog.read_file(self.root, self.name, optional=True)
        actual = catalog.sha(raw) if raw is not None else None
        if actual not in allowed:
            raise pm.PackageManagerError(f'Conflict at {self.path}')
        return actual

    def verify_stage(self):
        """An interrupted prepare or cleanup can leave just some of the staged files."""
        if not os.path.lexists(self.stage):
            return
        local._require_release_dir(self.stage)
        for path, digest in ((self.new, self.after), (self.stage / 'old', self.before),
                             (self.publish, self.after if self.before else None)):
            data = catalog.read_file(self.stage, path.name, optional=True)
            if data is not None and catalog.sha(data) != digest:
                raise pm.PackageManagerError(f'Changed recovery file: {path}')

    def pending(self):
        self.verify_stage()
        if self.check(self.before, self.after) == self.before:
            return False
        # A matching digest alone does not prove we created this file.
        if not self.new.samefile(self.path):
            raise pm.PackageManagerError(f'Replaced after transfer: {self.path}')
        if self.before is not None and not (self.stage / 'old').exists():
            raise pm.PackageManagerError(f'Missing original for {self.path}')
        return True

    def restore(self):
        if self.pending():
            if self.before is None:
                self.path.unlink()
            else:
                (self.stage / 'old').replace(self.path)
        self.check(self.before)
        self.discard()

    def discard(self):
        self.verify_stage()
        self.new.unlink(missing_ok=True)
        if self.before is not None:
            self.publish.unlink(missing_ok=True)
            (self.stage / 'old').unlink(missing_ok=True)


STAGE = '.proxy-workbench-transfer'
PENDING = '.proxy-workbench-pending.json'
COMMITTED = '.proxy-workbench-committed.json'


def write_exclusive(root, path, data):
    """Only expose complete files, including the initial recovery record."""
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix='.proxy-workbench-write-', delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


class Batch:
    """The first selected root holds the decision until every checkout is clean."""

    def __init__(self, changes, plan, winget):
        self.changes = changes
        self.winget = [c for c in changes if c.root == winget]
        self.roots = list(dict.fromkeys(c.root for c in changes))
        self.coordinator = self.roots[0]
        self.directories = list(dict.fromkeys(
            c.root / parent for c in changes
            for parent in reversed(Path(c.name).parents) if parent.name
        ))
        self.missing = [d for d in self.directories if not os.path.lexists(d)]
        self.plan = plan

    def record(self):
        # Bind the exact checkouts as well as the regenerated release and file hashes.
        identities = []
        for root in self.roots:
            info = root.stat()
            identities.append([str(root), info.st_dev, info.st_ino])
        body = {'format': 1, 'plan': self.plan, 'roots': identities, 'missing': list(map(str, self.missing))}
        return pm.report_bytes(dict(body, sha256=catalog.sha(pm.report_bytes(body))))

    def preflight(self):
        for root in self.roots:
            if any(os.path.lexists(root / name) for name in (STAGE, PENDING, COMMITTED)):
                raise pm.PackageManagerError(f'Unfinished transfer at {root}. Inspect with --recover')

    def inspect(self):
        committed = os.path.lexists(self.coordinator / COMMITTED)
        name = COMMITTED if committed else PENDING
        if any(os.path.lexists(root / other) for root in self.roots for other in (PENDING, COMMITTED)
               if root != self.coordinator or other != name):
            raise pm.PackageManagerError('Conflicting transfer records')
        raw = catalog.read_file(self.coordinator, name, optional=True)
        if raw is None:
            raise pm.PackageManagerError('No recovery record for these checkouts')
        saved = json.loads(raw, object_pairs_hook=local._unique)
        # No path from disk is ever used as a write or deletion target.
        self.missing = [d for d in self.directories if str(d) in saved['missing']]
        if raw != self.record():
            raise pm.PackageManagerError('Recovery record differs from this transfer')
        for root in self.roots:
            stage = root / STAGE
            if os.path.lexists(stage):
                local._require_release_dir(stage)
                names = {c.new.name for c in self.changes if c.root == root}
                if any(c.before and c.root == root for c in self.changes):
                    names.update(('old', 'publish'))
                if any(p.name not in names for p in stage.iterdir()):
                    raise pm.PackageManagerError(f'Unexpected recovery files at {stage}')
        observed = []
        for change in self.changes:
            if committed:
                change.verify_stage()
                observed.append(change.check(change.after))
            else:
                observed.append(change.after if change.pending() else change.before)
        return committed, observed

    def verify(self, committed):
        for change in self.changes:
            change.check(change.after if committed else change.before)
        if committed and self.winget:
            directory = self.winget[0].path.parent
            if {p.name for p in directory.iterdir()} != {c.path.name for c in self.winget}:
                raise pm.PackageManagerError(f'Unexpected WinGet files: {directory}')

    def finish(self, committed):
        # Remove the record last. If interrupted, the same checks and operations
        # work again even after individual originals have already been restored.
        failures = []
        for change in reversed(self.changes):
            try:
                if committed:
                    change.check(change.after)
                    change.discard()
                else:
                    change.restore()
            except (OSError, local.Refusal, pm.PackageManagerError) as error:
                failures.append(f'{change.path}: {error}')
        if failures:
            action = 'cleanup' if committed else 'rollback'
            raise pm.PackageManagerError(f'Incomplete {action}: {failures}')
        self.verify(committed)
        for root in self.roots:
            stage = root / STAGE
            if os.path.lexists(stage):
                local._require_release_dir(stage)
                stage.rmdir()
        if not committed:
            for directory in reversed(self.missing):
                if os.path.lexists(directory):
                    local._require_release_dir(directory)
                    directory.rmdir()
        name = COMMITTED if committed else PENDING
        if catalog.read_file(self.coordinator, name) != self.record():
            raise pm.PackageManagerError('Recovery record changed during transfer')
        (self.coordinator / name).unlink()

    def apply(self, before_commit=None):
        pending = self.coordinator / PENDING
        write_exclusive(self.coordinator, pending, self.record())
        reserved = []
        try:
            for root in self.roots:
                stage = root / STAGE
                stage.mkdir(mode=0o700)
                reserved.append(stage)
        except BaseException:
            # A competing reservation is never ours to roll back.
            for stage in reserved:
                stage.rmdir()
            pending.unlink()
            raise
        try:
            for change in self.changes:
                change.check(change.before)
                write_exclusive(change.root, change.new, change.data)
                if change.before is not None:
                    os.link(change.path, change.stage / 'old', follow_symlinks=False)
                    os.link(change.new, change.publish)
                change.verify_stage()
            for directory in self.missing:
                directory.mkdir()
            for change in self.changes:
                change.check(change.before)
                if change.before is None:
                    os.link(change.new, change.path)
                else:
                    change.publish.replace(change.path)
            self.verify(True)
            if before_commit is not None:
                before_commit()
            pending.rename(self.coordinator / COMMITTED)
        except BaseException as error:
            if os.path.lexists(pending):
                try:
                    self.finish(False)
                except (OSError, local.Refusal, pm.PackageManagerError) as failure:
                    raise pm.PackageManagerError(f'{error}. Incomplete rollback: {failure}. Use --recover') from error
            raise
        self.finish(True)


def separate_roots(*paths):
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

    return tuple(map(checkout, paths))


def transfer(validated, native_sha256, version, commit, tap, bucket, winget, previous, apply,
             recover=False, check_applied=False, dist=None, proof=None,
             previous_review=None, previous_report_sha256=None):
    if not (tap or bucket or winget):
        raise pm.PackageManagerError('Choose --tap, --bucket or --winget')
    if check_applied and (recover or apply):
        raise pm.PackageManagerError('--check-applied must run alone')
    if winget is None and (previous_review is not None or previous_report_sha256 is not None):
        raise pm.PackageManagerError('Supply --winget to check a WinGet upgrade')
    if dist is not None:
        release_proof.check_folder(dist)
    validated, previous, tap, bucket, winget, previous_review, dist = separate_roots(
        validated, previous, tap, bucket, winget, previous_review, dist)
    win, tap_kit, checks, digests = verified_catalogs(validated, native_sha256, version, commit)
    assets = verified_assets(win, tap_kit, dist, proof)
    old, baseline = catalog.baseline(previous, version)
    changes = []

    def add(root, name, source, before=None):
        data = catalog.read_file(validated, source)
        if catalog.sha(data) != digests[source]:
            raise pm.PackageManagerError(f'Changed catalog file: {source}')
        change = Change(root, name, before, data)
        if recover:
            change.check(before, change.after)
        else:
            change.check(change.after if check_applied else before)
        changes.append(change)

    for target, root in [('homebrew', tap), ('scoop', bucket)]:
        if root is None:
            continue
        if checks[target]['status'] != 'passed':
            raise pm.PackageManagerError(f'{target} has no validated manifest')
        _, folder, name = catalog.LAYOUT[target]
        relative = f'{folder}/{name}'
        add(root, name, f'tap-and-bucket/{relative}', baseline.get(relative))
    upgrade = None
    if winget:
        if checks['winget_install']['status'] != 'passed':
            raise pm.PackageManagerError('WinGet installation was not checked')
        for name in win['files']:
            add(winget, name, f'winget/{name}')
        upgrade = manifests.check_checkout(winget, win, previous_review, previous_report_sha256,
                                           applied=check_applied, recovering=recover)
    plan = {
        'release': win['release'], 'previous_version': old, 'native_sha256': native_sha256,
        'submitted': False, 'checks': checks,
        'changes': [{'path': str(c.path), 'before': c.before, 'after': c.after} for c in changes],
    }
    if assets is not None:
        plan['verified_files'] = assets
    if upgrade is not None:
        plan['winget_upgrade'] = upgrade

    return run_batch(changes, plan, winget, recover, apply, check_applied)


def run_batch(changes, plan, winget, recover, apply, check_applied, before_commit=None):
    batch = Batch(changes, plan, winget)
    if recover:
        committed, observed = batch.inspect()
        if apply:
            batch.finish(committed)
        return dict(plan, recovery='cleanup' if committed else 'rollback',
                    changes=[dict(item, observed=digest) for item, digest in zip(plan['changes'], observed)],
                    recovered=apply, applied=committed)
    batch.preflight()
    if check_applied:
        return dict(plan, applied=True, verified=True)
    if apply:
        batch.apply(before_commit)
    return dict(plan, applied=apply)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--validated', type=Path, required=True, help='extracted package-validated artifact')
    parser.add_argument('--native-sha256', required=True, help='native validation report SHA-256 from Actions')
    parser.add_argument('--version', required=True)
    parser.add_argument('--commit', required=True, help='full release commit')
    parser.add_argument('--dist', type=Path, help='all attested release files including SHA256SUMS')
    parser.add_argument('--proof', type=Path, help='release-attestations.json from the same workflow attempt')
    parser.add_argument('--tap', type=Path)
    parser.add_argument('--bucket', type=Path)
    parser.add_argument('--winget', type=Path)
    parser.add_argument('--previous', type=Path, help='trusted previous tap-and-bucket kit')
    parser.add_argument('--previous-review', type=Path, help='previous Actions review for the WinGet checkout')
    parser.add_argument('--previous-report-sha256', help='previous Review report SHA-256 from the prepare job log')
    parser.add_argument('--recover', action='store_true', help='preview interrupted batch recovery, add --apply to run')
    parser.add_argument('--check-applied', action='store_true', help='verify the full transfer without writing')
    parser.add_argument('--apply', action='store_true', help='write the files after checking all selected roots')
    args = parser.parse_args(argv)
    try:
        result = transfer(**vars(args))
    except origin.VerificationError as error:
        print('Catalog transfer failed:', origin.MESSAGES[error.code], error.name or '', file=sys.stderr)
        return 1
    except (pm.PackageManagerError, release_proof.InvalidProof, local.Refusal, OSError, ValueError, RecursionError,
            TypeError, KeyError, AttributeError) as error:
        print(f'Catalog transfer failed: {error}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0
