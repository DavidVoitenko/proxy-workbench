"""Install authenticated DB-IP data offline. Retain the signed version floor on recovery."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext, suppress
import json
import os
import re
import sys
import time

from . import releases as catalog
from proxy_workbench.base import local_files as files
from proxy_workbench.proxies.checks.geography import geo, geoip
from .. import offline_kit as kit
from proxy_workbench.vpn import distribution as dist
from ..offline_delivery import _read_bounded
from ..pipx_update import _json, _require, _sha
from proxy_workbench.vpn.exits import VpnError


def _stamp(path, *, folder=False):
    try:
        info = dist._local(path).lstat()
    except FileNotFoundError:
        return None
    dist._safe(info, directory=folder, private=False)
    if os.name == 'posix':
        _require(info.st_uid == os.geteuid() and not info.st_mode & 0o022, 'unsafe_permissions')
    identity = (info.st_dev, info.st_ino)
    return identity if folder else (*identity, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _paths(data):
    _require(os.name != 'nt' or sys.version_info >= (3, 13), 'private_storage_unavailable')
    data = dist._local(data)
    _require(_stamp(data, folder=True), 'data_required')
    if catalog._BUILTIN_PUBLISHER is not None:
        # Standalone CLI verify --data and restore-geoip also address a workspace.
        catalog._workspace_key(data)
    target = geoip.default_path(data)
    _stamp(target.parent, folder=True)
    return target, target.parent / '.signed-country'


def _filter_plan(folder):
    """The reservation and the original approval must survive together."""
    marker, checkpoint = folder / 'set-filter', folder / 'set-plan.json'
    issue = 'set_history_mismatch'
    if not _stamp(marker):
        if _stamp(checkpoint):
            _require(b'"action":"update-set-v3"' not in _read_bounded(checkpoint, 8192, issue), issue)
        return None
    digest = _read_bounded(marker, 64, issue)
    _require(_stamp(checkpoint) and _sha(_read_bounded(checkpoint, 8192, issue)).encode() == digest, issue)
    return digest


def _history_version(history, *, allow_pending=False, updating=None):
    """Use a separate installation floor even for a release supplied without fetch."""
    if not _stamp(history, folder=True):
        return 0
    dist._safe(history.lstat(), directory=True)
    highest = 0
    for path in history.iterdir():
        if re.fullmatch(r'\.pwb-kit-[0-9a-f]{32}', path.name):
            continue  # interrupted staging never authorizes a version
        _require(re.fullmatch('v[1-9][0-9]{0,14}', path.name), 'invalid_geoip_history')
        dist._safe(path.lstat(), directory=True)
        highest = max(highest, int(path.name[1:]))
    if highest and not allow_pending:
        folder = history / f'v{highest}'
        _require(not _stamp(folder / 'set-restore') or _stamp(folder / 'set-restored'), 'set_restore_pending')
        digest = _filter_plan(folder)
        if digest and not _stamp(folder / 'set-restored'):
            if _stamp(folder / 'set-applied'):
                _require(_read_bounded(folder / 'set-applied', 64, 'set_history_mismatch') == digest,
                         'set_history_mismatch')
            else:
                _require(updating == highest, 'set_update_pending')
    return highest


def _latest(history, public, *, allow_pending=False, updating=None):
    highest = _history_version(history, allow_pending=allow_pending, updating=updating)
    if not highest:
        return 0, None
    doc = catalog._catalog(history / f'v{highest}', public, highest, current=False)
    _require('geoip' in doc['assets'], 'invalid_geoip_history')
    return highest, doc


def _stamps(target):
    return dict(data=str(target.parent.parent), identity=_stamp(target.parent.parent, folder=True),
                database=_stamp(target), metadata=_stamp(geo.meta_path(target)))


def _snapshot(target):
    meta = geo.meta_path(target)
    state = _stamps(target)
    raw = _read_bounded(target, geoip.MAX_DOWNLOAD_BYTES, 'geoip_too_large') if state['database'] else None
    status = _read_bounded(meta, 4096, 'invalid_geoip_metadata') if state['metadata'] else b'{}'
    state.update(sha256=_sha(raw) if raw is not None else None, meta_sha256=_sha(status))
    return state, raw, status


def _check(target, state):
    _require(_stamp(target.parent.parent, folder=True) == state['identity']
             and _stamp(target) == state['database'] and _stamp(geo.meta_path(target)) == state['metadata'],
             'changed_file')


@contextmanager
def _writer(target, state):
    _check(target, state)
    parent = target.parent
    parent.mkdir(mode=0o700, exist_ok=True)
    identity = _stamp(parent, folder=True)
    with dist._writer(parent), files._directory(parent) as fd:
        if fd is not None:
            info = os.fstat(fd)
            _require(identity == (info.st_dev, info.st_ino), 'changed_file')
        _check(target, state)
        yield fd, identity


def _replace(writer, target, raw, expected, recheck):
    """Fsync and verify a private sibling before the sole activation rename."""
    fd, identity = writer
    name = '.pwb-geoip-' + os.urandom(16).hex()
    path = target.parent / name
    stage = path if fd is None else name
    dest = target if fd is None else target.name
    created = {}
    try:
        files._write(fd, stage, raw, created)
        stamp = _stamp(path)
        _require(_read_bounded(path, len(raw), 'changed_file') == raw, 'changed_file')
        recheck()
        _require(identity == _stamp(target.parent, folder=True) and _stamp(target) == expected
                 and stamp == _stamp(path) and os.path.samestat(created[stage], path.lstat()), 'changed_file')
        if expected is None:
            files._publish(fd, stage, dest)
        else:
            os.replace(stage, dest, src_dir_fd=fd, dst_dir_fd=fd)
    finally:
        if stage in created:
            with suppress(OSError):
                if os.path.samestat(created[stage], os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                    os.unlink(stage, dir_fd=fd)


def _receipt(folder):
    raw = _read_bounded(folder / 'before.json', 8192, 'invalid_geoip_history')
    try:
        record = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
        if (type(record) is not dict or record.keys() != {'sha256', 'meta_sha256'}
                or record['sha256'] is not None and not re.fullmatch('[a-f0-9]{64}', record['sha256'])
                or not re.fullmatch('[a-f0-9]{64}', record['meta_sha256']) or raw != _json(record)):
            raise ValueError
        return record
    except (ValueError, TypeError, RecursionError):
        raise VpnError('invalid_geoip_history') from None


def _reserve(history, folder, doc, signature, before, previous, status, recheck, set_plan=None):
    history.mkdir(mode=0o700, exist_ok=True)
    dist._safe(dist._local(history).lstat(), directory=True)
    content = {'catalog.json': _json(doc), 'catalog.sig': signature, 'before.json': _json(before)}
    if set_plan is not None:
        content['set-plan.json'] = set_plan
        if json.loads(set_plan)['action'] == 'update-set-v3':
            content['set-filter'] = _sha(set_plan).encode()
    if previous is not None:
        content.update({'previous.gz': previous, 'previous.meta.json': status})
    with kit._staged_folder(folder, history.lstat(), 'changed_file') as (root, stage):
        for name, raw in content.items():
            kit._write_new(root / name, raw, stage)
            _require(_read_bounded(root / name, len(raw), 'changed_file') == raw, 'changed_file')
        recheck()


def _mark_applied(folder):
    marker = folder / 'applied'
    if not _stamp(marker):
        files.publish_private_file(marker, b'1')


def _installed_status(status, version):
    try:
        record = json.loads(status.decode('ascii'), object_pairs_hook=dist._unique)
        return (type(record) is dict and record.keys() == {'kind', 'version', 'installed_at'}
                and record['kind'] == geo.COUNTRY_DATABASE and record['version'] == f'catalog-v{version}'
                and type(record['installed_at']) in (int, float) and record['installed_at'] > 0
                and _json(record) == status)
    except (ValueError, RecursionError):
        return False


def install(args, public, doc, signature, raw, unchanged, *, allow_current=False, writer=None,
            set_plan=None):
    target, history = _paths(args.data)
    root = dist._local(args.directory)
    _require(not target.is_relative_to(root) and not root.is_relative_to(target.parent), 'unsafe_path')
    _require(public == catalog._key(target.parent, args.public_key_file), 'changed_file')
    state, previous, status = _snapshot(target)
    updating = args.version if getattr(args, 'with_filter', False) else None
    highest, latest = _latest(history, public, updating=updating)
    folder = history / f'v{args.version}'
    before = dict(sha256=state['sha256'], meta_sha256=state['meta_sha256'])
    resume = highest == args.version
    finish_status = False
    if resume:
        # If publication was interrupted between the two renames, the signed
        # bytes are already live. Only allow the original metadata to be finished.
        _require(doc == latest and not _stamp(folder / 'restored'), 'version_not_newer')
        original = _receipt(folder)
        # A combined update can be interrupted after GeoIP but before the
        # bundle switch. Authenticate the live database and its status in place.
        if (allow_current and _stamp(folder / 'applied') and state['sha256'] == doc['assets']['geoip']['sha256']
                and _installed_status(status, args.version)):
            unchanged()
            _check(target, state)
            return dict(code='geoip_current', applied=False, highest_version=highest,
                        previous_sha256=original['sha256'], state_sha256=_sha(_json(state)))
        finish_status = (state['sha256'] == doc['assets']['geoip']['sha256']
                         and state['meta_sha256'] == original['meta_sha256'])
        _require(finish_status or (not _stamp(folder / 'applied') and before == original),
                 'version_not_newer')
    else:
        _require(args.version > highest, 'version_not_newer')
    if latest:
        last = history / f'v{highest}'
        current = latest['assets']['geoip']['sha256']
        if _stamp(last / 'restored') or not _stamp(last / 'applied') and state['sha256'] != current:
            current = _receipt(last)['sha256']
        _require(state['sha256'] == current, 'geoip_changed')
    if previous is not None:
        catalog._validate('geoip', previous)
    pin = _sha(_json(dict(action='install-geoip-v1', catalog=args.confirm_sha256, state=state,
                          highest=highest, resume=resume, finish_status=finish_status)))
    result = dict(code='geoip_planned', applied=False, install_sha256=pin,
                  previous_sha256=original['sha256'] if finish_status else state['sha256'],
                  highest_version=highest, resume=resume, metadata_only=finish_status)
    unchanged()
    _check(target, state)
    if args.preview:
        return result
    _require(pin == args.install_geoip, 'install_plan_mismatch')

    def check_previous():
        _check(target, state)
        _require(_latest(history, public, updating=updating) == (highest, latest), 'changed_file')
        unchanged()

    def check_reserved():
        _check(target, state)
        _require(_latest(history, public, updating=updating) == (args.version, doc) and before == _receipt(folder)
                 and not _stamp(folder / 'applied'), 'changed_file')
        unchanged()

    with (_writer(target, state) if writer is None else nullcontext(writer)) as writer:
        check_previous()
        if not resume:
            _reserve(history, folder, doc, signature, before, previous, status, check_previous, set_plan)
        if updating:
            # Make the reader gate durable before the first visible replacement,
            # including on a retry after a failed directory flush.
            for directory in (folder, history, target.parent):
                with files._directory(directory) as fd:
                    if fd is not None:
                        os.fsync(fd)
        if not finish_status:
            _replace(writer, target, raw, state['database'], check_reserved)
        stamp = _stamp(target)
        _require(stamp and (not finish_status or stamp == state['database'])
                 and _sha(_read_bounded(target, geoip.MAX_DOWNLOAD_BYTES, 'changed_file')) ==
                 doc['assets']['geoip']['sha256'], 'changed_file')

        def check_live():
            _require(_stamp(target) == stamp and not _stamp(folder / 'restored')
                     and _latest(history, public, updating=updating) == (args.version, doc)
                     and _receipt(folder) == (original if finish_status else before), 'changed_file')

        check_live()
        _mark_applied(folder)
        # A repair must not make an older install look fresh.
        metadata = _json(dict(kind=geo.COUNTRY_DATABASE, version=f'catalog-v{args.version}',
                              installed_at=min(time.time(), stamp[3] / 1e9) if finish_status else time.time()))
        if _stamp(folder / 'set-plan.json'):
            # Keep the exact status across interrupted installations and detect later edits.
            saved = folder / 'set-status'
            if _stamp(saved):
                metadata = _read_bounded(saved, 4096, 'invalid_geoip_history')
                _require(_installed_status(metadata, args.version), 'invalid_geoip_history')
            else:
                files.publish_private_file(saved, metadata)
        _replace(writer, geo.meta_path(target), metadata, state['metadata'], check_live)
    return dict(result, code='geoip_installed', applied=True, highest_version=args.version)


def restore(args, *, guard=None, require_signed_live=False):
    target, history = _paths(args.data)
    public = catalog._key(history, args.public_key_file)
    highest, doc = _latest(history, public)
    _require(highest and highest == args.version, 'version_mismatch')
    digest = catalog._confirm(doc, args.confirm_sha256)
    folder = history / f'v{highest}'
    _require(not _filter_plan(folder), 'restore_set_required')
    before = _receipt(folder)
    _require(before['sha256'], 'geoip_backup_unavailable')
    raw = _read_bounded(folder / 'previous.gz', geoip.MAX_DOWNLOAD_BYTES, 'geoip_backup_mismatch')
    status = _read_bounded(folder / 'previous.meta.json', 4096, 'geoip_backup_mismatch')
    _require(_sha(raw) == before['sha256'] and _sha(status) == before['meta_sha256'], 'geoip_backup_mismatch')
    preview = catalog._validate('geoip', raw)
    state, _, _ = _snapshot(target)
    _require(before['sha256'] != state['sha256'] or before['meta_sha256'] != state['meta_sha256'],
             'geoip_already_restored')
    if require_signed_live:
        # Desktop must not overwrite an unrelated local update. A previous
        # interrupted restore may already have published the backup bytes.
        _require(state['sha256'] == doc['assets']['geoip']['sha256']
                 or _stamp(folder / 'restored') and state['sha256'] == before['sha256'], 'geoip_changed')
    pin = _sha(_json(dict(action='restore-geoip-v1', catalog=digest, state=state, before=before)))
    result = dict(ok=True, code='geoip_restore_planned', applied=False, publisher=doc['publisher'],
                  catalog_sha256=digest, highest_version=highest, current_sha256=state['sha256'],
                  previous_sha256=before['sha256'], restore_sha256=pin, preview=preview)
    if args.preview:
        return result
    _require(args.restore_sha256 == pin, 'install_plan_mismatch')

    def recheck():
        if guard is not None:
            guard()
        _check(target, state)
        _require(public == catalog._key(history, args.public_key_file)
                 and _latest(history, public) == (highest, doc) and before == _receipt(folder), 'changed_file')

    with _writer(target, state) as writer:
        recheck()
        _mark_applied(folder)
        if not _stamp(folder / 'restored'):
            files.publish_private_file(folder / 'restored', b'1')
        _replace(writer, target, raw, state['database'], recheck)
        _replace(writer, geo.meta_path(target), status, state['metadata'], lambda: None)
    return dict(result, code='geoip_restored', applied=True)
