"""Offline workspace-plan transfer at the packaged launcher's first-run boundary."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from .. import host as desktop
from . import portable_profile as profile
from proxy_workbench.workspace import plan, plan_store as store, upgrade
from proxy_workbench.workspace.plan_store import WorkspaceStoreError as Refusal


def _read(path):
    info = path.lstat()
    if not profile._plain(info) or info.st_nlink != 1:
        raise Refusal('unsafe_path')
    return plan._read_raw(path)


def _export(base, path, confirm):
    data = upgrade.resolve_source_dir(base / 'data')
    profile._check_folder(data)
    if profile._regular(data / desktop.PORTABLE_PROFILE_ID, len(profile.PROFILE_CONTENT)) != profile.PROFILE_CONTENT:
        raise Refusal('invalid_profile')
    # The normal launch probes create temporary entries in data, which would
    # invalidate the stopped-workspace preview. Export before those probes.
    report = plan.export(data, path, confirm=confirm)
    if report['written']:
        report['sha256'] = plan.load_plan_bytes(_read(path)).source_sha256
    return report


def _fresh(base, linux):
    # Publish the entire new sibling .profile on Linux. On Windows the root
    # already contains the kit, but must have no previous runtime directories.
    target = store.resolve_target_dir(base if linux else base / 'data')
    if os.path.lexists(target) or (not linux and any(os.path.lexists(base / name) for name in ('cache', 'logs'))):
        raise Refusal('target_conflict')
    parent = target.parent.lstat()
    if not store._is_private_dir(parent):
        raise Refusal('data_not_private')
    return target, parent


def _restore(base, linux, path, digest, confirm, policy):
    target, parent = _fresh(base, linux)
    raw = _read(path)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise Refusal('sha256_mismatch')
    model = plan.load_plan_bytes(raw)
    preview = plan.plan(target, model)
    if preview['status'] != 'create':
        raise Refusal('target_conflict')
    # Pin the physical parent as well as the destination name, bytes,
    # normalized plan and both catalog revisions covered by workspace-plan.
    identity = (parent.st_dev, parent.st_ino)
    plan_id = store.canonical_sha256(dict(workspace=preview['plan_id'], parent=identity, linux=linux))
    report = dict(status='preview', sha256=digest, plan_id=plan_id, data=str(base / 'data'),
                  sections=preview['sections'])
    if 'policy_id' in preview:
        report['policy_id'] = preview['policy_id']
    if confirm is None:
        return report
    if confirm != plan_id:
        raise Refusal('stale_plan')
    if policy != preview.get('policy_id'):
        raise Refusal('policy_confirmation_required')

    # The ordinary workspace writer verifies each section and the receipt
    # before publication. Keep the result private until the launcher marker
    # and storage probe have also succeeded.
    with store._open_directory_fd(target.parent) as fd:
        if fd is not None and not os.path.samestat(parent, os.fstat(fd)):
            raise Refusal('target_conflict')
        with tempfile.TemporaryDirectory(prefix='.pwb-portable-', dir=target.parent) as tmp:
            stage = Path(tmp) / 'profile'
            if linux:
                stage.mkdir(mode=0o700)
            data = stage / 'data' if linux else stage
            store.stage_and_publish(data, model, source_catalog_doc=plan.source_catalog.load_bundled(),
                                    service_catalog_obj=plan.servicecatalog.load_catalog())
            profile._storage_probe(data)
            with (data / desktop.PORTABLE_PROFILE_ID).open('xb') as marker:
                marker.write(profile.PROFILE_CONTENT)
                marker.flush()
                os.fsync(marker.fileno())
            if not os.path.samestat(parent, _fresh(base, linux)[1]):
                raise Refusal('target_conflict')
            store._publish_dir_noreplace(fd, str(stage.relative_to(target.parent)), target.name, target.parent)
    return dict(report, status='imported')


def main(base, argv, *, linux):
    """Parse only the portable switches. Never echo arbitrary arguments or exceptions."""
    try:
        if len(argv) < 2 or sys.stdout is None:
            raise Refusal('invalid_arguments')
        path = store.resolve_target_dir(argv[1])
        if path.suffix.lower() != '.json' or ':' in path.name or path.is_relative_to(base):
            raise Refusal('invalid_file')
        args = argv[2:]
        policy = confirm = None
        if argv[0] == '--portable-import':
            if len(args) < 2 or args[0] != '--sha256':
                raise Refusal('sha256_required')
            digest, args = args[1], args[2:]
            if len(args) == 4 and args[2] == '--approve-policy':
                policy, args = args[3], args[:2]
        if args:
            if len(args) != 2 or args[0] != '--confirm':
                raise Refusal('invalid_arguments')
            confirm = args[1]
        if argv[0] == '--portable-export':
            report = _export(base, path, confirm)
        else:
            report = _restore(base, linux, path, digest, confirm, policy)
        print(json.dumps(report))
        return 0
    except (Refusal, plan.WorkspacePlanError) as exc:
        error = exc.code
    except (OSError, sqlite3.Error, ValueError, RecursionError):
        error = 'portable_transfer_failed'
    if sys.stderr is not None:
        print(json.dumps(dict(error=error)), file=sys.stderr)
    return 2
