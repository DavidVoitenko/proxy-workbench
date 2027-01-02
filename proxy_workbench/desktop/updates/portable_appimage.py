"""Offline recovery of a previously working Linux AppImage and stopped profile."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile

from proxy_workbench.base.storage import db
from . import portable_upgrade as upgrade
from .portable_upgrade import Refusal, check, profile, store, workspace


def _identity(data, snapshot, name, sha256):
    # This digest must survive a move to a new disk. File identity and timestamps
    # belong to the short-lived confirmation plan, never the recovery receipt.
    files = upgrade._profile_state(data, snapshot)
    identity = store.canonical_sha256(dict(
        format='appimage-backup-v1', name=name, sha256=sha256, entries=snapshot['entries'],
        files={rel: (digest, mode) for rel, (_, digest, mode) in files.items()}))
    return files, identity


def _verify_database(data, files):
    if db.DB_FILENAME not in files or not files[db.DB_FILENAME][2] & 0o200:
        raise Refusal('writable_profile_database_required')
    for folder in ('cache', 'logs', 'home', 'tmp'):
        if folder in files:
            raise Refusal('invalid_profile')
    schema = check._database(data)
    if schema is None:
        raise Refusal('profile_database_required')
    return schema


def _pair(image, sha256):
    if os.name != 'posix' or os.geteuid() == 0:
        raise Refusal('ordinary_posix_user_required')
    image = store.resolve_target_dir(image)
    stamp, arch = upgrade._image(image, sha256)
    source = workspace.resolve_source_dir(image.with_name(image.name + '.profile'))
    profile._check_folder(source)
    source_stamp = workspace._stat_stamp(source.lstat())
    if set(source.iterdir()) != {source / 'data'}:
        raise Refusal('unexpected_profile_contents')
    data = workspace.resolve_source_dir(source / 'data')
    profile._check_folder(data)
    return image, stamp, arch, source, source_stamp, data


def verify_restored(image, sha256, backup_id):
    """Compare the published pair to the saved cold backup before first use."""
    image, stamp, arch, source, source_stamp, data = _pair(image, sha256)
    root = image.parent
    if any(part.startswith(('.pwb-recovery-', profile.UPGRADE_STAGE_PREFIX)) for part in root.parts):
        raise Refusal('incomplete_installation')
    profile._check_folder(root)
    root_stamp = workspace._stat_stamp(root.lstat())
    if set(root.iterdir()) != {image, source}:
        raise Refusal('unexpected_restore_contents')
    # A backup holds exactly the same bytes, but must never be launched.
    if stat.S_IMODE(image.lstat().st_mode) != 0o700 or not os.access(image, os.X_OK):
        raise Refusal('executable_restored_image_required')
    with workspace._stopped_source_guard(data) as (snapshot, recheck):
        files, identity = _identity(data, snapshot, image.name, sha256)
        if identity != backup_id:
            raise Refusal('backup_id_mismatch')
        # The portable ID records owner bits on files only. Check the rest
        # of the published permissions separately, including empty folders.
        for rel, directory, _ in snapshot['entries']:
            path = data / rel
            if path.name.startswith(('.pw-store-', '.pw-write-')):
                raise Refusal('pending_changes')
            info = path.lstat()
            if stat.S_IMODE(info.st_mode) != (0o700 if directory else files[rel][2]):
                raise Refusal('data_not_private')
            if rel in workspace._LOCK_SET and (directory or not os.access(path, os.W_OK)):
                raise Refusal('writable_profile_lock_required')
        if not os.access(data / db.DB_FILENAME, os.W_OK):
            raise Refusal('writable_profile_database_required')
        schema = _verify_database(data, files)
        recheck()
        check._require_unchanged(image, stamp)
        if (source_stamp != workspace._stat_stamp(source.lstat())
                or root_stamp != workspace._stat_stamp(root.lstat())):
            raise Refusal('source_changed')
    return dict(action='verify-restored', status='verified', image=str(image), sha256=sha256,
                arch=arch, schema=schema, backup_id=identity, data=str(data),
                profile_bytes=sum(size for _, _, size in snapshot['entries']))


def recover(image, into, sha256, backup_id=None, confirm=None):
    """Create a cold backup or restore the exact pair identified by backup_id."""
    restoring = backup_id is not None
    image, stamp, arch, source, source_stamp, data = _pair(image, sha256)
    target = workspace.resolve_target_dir_for_upgrade(into, source)
    if os.path.lexists(target):
        raise Refusal('target_conflict')
    parent = target.parent.lstat()
    if not store._is_private_dir(parent):
        raise Refusal('data_not_private')

    with workspace._stopped_source_guard(data) as (snapshot, recheck):
        files, identity = _identity(data, snapshot, image.name, sha256)
        if restoring and identity != backup_id:
            raise Refusal('backup_id_mismatch')
        schema = _verify_database(data, files)
        size = sum(size for _, _, size in snapshot['entries'])
        report = dict(action='restore' if restoring else 'backup', image=str(image), sha256=sha256,
                      arch=arch, schema=schema, profile_bytes=size, backup_id=identity,
                      destination=str(target / image.name))
        plan = store.canonical_sha256(dict(report=report, image=stamp, source=source_stamp,
                                           root=workspace._stat_stamp(snapshot['dir_stat']),
                                           entries=snapshot['stamps'], parent=(parent.st_dev, parent.st_ino)))

        def unchanged():
            recheck()
            check._require_unchanged(image, stamp)
            now = target.parent.lstat()
            if (source_stamp != workspace._stat_stamp(source.lstat())
                    or not os.path.samestat(parent, now) or not store._is_private_dir(now)):
                raise Refusal('source_changed')

        unchanged()
        if confirm is None:
            return dict(report, status='preview', plan_id=plan)
        if plan != confirm:
            raise Refusal('stale_plan')
        with store._open_directory_fd(target.parent) as fd:
            if not os.path.samestat(parent, os.fstat(fd)):
                raise Refusal('target_conflict')
            with tempfile.TemporaryDirectory(prefix='.pwb-recovery-', dir=target.parent) as tmp:
                stage = Path(tmp) / 'copy'
                fresh = stage / source.name / 'data'
                for folder in (stage, fresh.parent, fresh):     # `parents=True` gives the ones above the usual rights.
                    folder.mkdir(mode=0o700)
                upgrade._copy(image, stage / image.name, stamp, sha256, 0o700 if restoring else 0o600)
                for rel, directory, _ in snapshot['entries']:
                    if directory:
                        (fresh / rel).mkdir(mode=0o700)
                    else:
                        upgrade._copy(data / rel, fresh / rel, *files[rel])
                profile._storage_probe(fresh)
                with workspace._stopped_source_guard(fresh) as (copied, verify):
                    saved, copied_id = _identity(fresh, copied, image.name, sha256)
                    if copied_id != identity or _verify_database(fresh, saved) != schema:
                        raise Refusal('verification_failed')
                    verify()
                unchanged()
                store._publish_dir_noreplace(fd, str(stage.relative_to(target.parent)), target.name, target.parent)
        return dict(report, status='ready', plan_id=plan)


class _Once(argparse.Action):
    def __call__(self, parser, namespace, value, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f'supply {option_string} only once')
        setattr(namespace, self.dest, value)


def _digest(text):
    if len(text) != 64 or any(c not in 'abcdefABCDEF0123456789' for c in text):
        raise argparse.ArgumentTypeError('expected a 64-digit SHA-256 value')
    return text.lower()


def _parser():
    parser = argparse.ArgumentParser(prog='proxy-workbench appimage', allow_abbrev=False,
        description='Check or copy a stopped Linux AppImage and its adjacent profile. '
                    'Use a trusted copy of Workbench. The selected files are never launched.')
    actions = parser.add_subparsers(dest='operation', required=True)
    for name, description in (
        ('backup', 'Save the working image and its profile in a new directory'),
        ('upgrade', 'Pair a new image with a copy of the current profile'),
        ('restore', 'Restore a verified backup into a new directory'),
        ('verify-restored', 'Verify a restored image and profile before first launch'),
    ):
        cmd = actions.add_parser(name, allow_abbrev=False, help=description, description=description)
        cmd.add_argument('source', metavar='APPIMAGE', type=Path, help='path to the current, backup or restored file')
        cmd.add_argument('--current-sha256', type=_digest, action=_Once, metavar='HASH', required=True,
                         help='trusted SHA-256 of the source image')
        if name == 'upgrade':
            cmd.add_argument('--image', type=Path, required=True, action=_Once, help='replacement AppImage')
            cmd.add_argument('--sha256', type=_digest, required=True, action=_Once, metavar='HASH',
                             help='trusted SHA-256 of the replacement image')
        if name in ('restore', 'verify-restored'):
            cmd.add_argument('--backup-id', type=_digest, required=True, action=_Once, metavar='ID',
                             help='backup_id saved independently when creating the backup')
        if name != 'verify-restored':
            cmd.add_argument('--into', type=Path, required=True, action=_Once, metavar='DIR',
                             help='new directory inside an existing private local directory')
            cmd.add_argument('--confirm', type=_digest, action=_Once, metavar='PLAN',
                             help='apply the preview with this exact plan_id')
    return parser


def main(argv=None):
    """Run before the portable launcher opens or creates any profile."""
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.operation == 'verify-restored':
            report = verify_restored(args.source, args.current_sha256, args.backup_id)
        elif args.operation == 'upgrade':
            report = upgrade.upgrade(args.source, args.image, args.into, args.current_sha256, args.sha256, args.confirm)
        else:
            report = recover(args.source, args.into, args.current_sha256, getattr(args, 'backup_id', None),
                             args.confirm)
    except (Refusal, check.Refusal) as exc:
        parser.error(str(exc))
    except (OSError, sqlite3.Error, ValueError, RecursionError):
        parser.error('portable_upgrade_failed' if args.operation == 'upgrade' else 'portable_recovery_failed')
    print(json.dumps(report))
    return 0
