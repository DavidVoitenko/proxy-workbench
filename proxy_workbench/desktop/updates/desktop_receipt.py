"""One private record of the last approved handoff. Never authorizes an action."""
from __future__ import annotations

from contextlib import suppress
import hashlib
import json
import os
import re
import secrets

from .. import host as desktop
from . import desktop_macos as desktop_updates_macos, desktop_windows as desktop_updates_windows
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.workspace import records
from proxy_workbench.base.branding import PRODUCT_VERSION
from .. import artifacts as desktop_artifacts

DIRECTORY = desktop_artifacts.INSTALL_DIRECTORY
PENDING = desktop_artifacts.FIRST_LAUNCH
pending = desktop_artifacts.first_launch_pending
FILE = 'last.json'
_DIGEST = re.compile('[0-9a-f]{64}')


def prepare(data):
    # Reserve the directory before taking the stopped-workspace snapshot.
    # Publishing the receipt must not invalidate or bypass this guard.
    folder = vpn_distribution._local(data / DIRECTORY)
    folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    vpn_distribution._safe(info, directory=True)
    return info


def read(path):
    """Allow the local inventory to grow without relaxing signed manifest limits."""
    from proxy_workbench.workspace import transfer

    try:
        raw, info = transfer._read_regular_file(path, records.MAX_MANIFEST_BYTES)
        vpn_distribution._safe(info)
        return check._file_stamp(info), _parse(raw)
    except records.WorkspaceTransferError:
        raise check.Refusal('invalid_receipt') from None


def _parse(raw):
    record = records.strict_json_loads(raw, limit=records.MAX_MANIFEST_BYTES)
    if not isinstance(record, dict):
        raise check.Refusal('invalid_receipt')
    header = {k: v for k, v in record.items() if k != 'database_v1'}
    if len(json.dumps(header, separators=(',', ':'))) > check.MAX_MANIFEST:
        raise check.Refusal('invalid_receipt')
    return record


def _validate_header(receipt, key):
    from proxy_workbench.delivery import update_preflight_recovery as recovery

    required = {'previous', 'pointer', 'signer', 'recovery_sha256'}
    if (not required <= receipt.keys() <= required | {'previous_gui_sha256', 'database_v1'}
            or not all(isinstance(receipt[k], str) for k in ('previous', 'signer', 'recovery_sha256'))
            or not recovery._PROGRAM_VERSION.fullmatch(receipt['previous'])
            or not _DIGEST.fullmatch(receipt['recovery_sha256'])):
        raise check.Refusal('invalid_receipt')
    target = check._verify_pointer(receipt['pointer'], key, require_newer=False)
    name = check._target(target.version)
    mac = name.endswith('.dmg')
    signer = receipt['signer']
    if 'previous_gui_sha256' in receipt and (mac or not isinstance(receipt['previous_gui_sha256'], str)
                                              or not _DIGEST.fullmatch(receipt['previous_gui_sha256'])):
        raise check.Refusal('invalid_receipt')
    if (desktop.compare_versions(target.version, receipt['previous']) <= 0
            or target.url != f'{check.PROJECT_URL}/releases/download/v{target.version}/{name}'
            or not (re.fullmatch('[A-Z0-9]{10}', signer) if mac else _DIGEST.fullmatch(signer))):
        raise check.Refusal('invalid_receipt')

    return target, mac, signer


def current(folder, *, key=None):
    """Bind an approval to the receipt it may supersede, including absence."""
    from proxy_workbench.workspace import transfer

    path = vpn_distribution._local(folder / FILE)
    try:
        vpn_distribution._safe(path.lstat())
    except FileNotFoundError:
        return None
    raw, info = transfer._read_regular_file(path, records.MAX_MANIFEST_BYTES)
    vpn_distribution._safe(info)
    if key is not None:
        _validate_header(_parse(raw), key)
    return transfer._stat_stamp(info), hashlib.sha256(raw).hexdigest()


def retry_marker(folder, directory, parent, previous, pointer, publisher, gui, files):
    """Scope a lookup hint to the same directories, handoff and exact stopped snapshot."""
    identity = [(info.st_dev, info.st_ino) for info in (directory, parent)]
    contents = {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()}
    scope = [identity, PRODUCT_VERSION, previous, pointer, publisher, gui, contents]
    key = hashlib.sha256(json.dumps(scope, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return vpn_distribution._local(folder / ('.retry-' + key))


def retry_point(marker):
    from proxy_workbench.workspace import transfer

    try:
        vpn_distribution._safe(marker.lstat())
    except FileNotFoundError:
        return None
    raw, info = transfer._read_regular_file(marker, 144)
    vpn_distribution._safe(info)
    if (not re.fullmatch(rb'[a-f0-9]{144}', raw)
            or raw[80:] != hashlib.sha256(marker.name.encode() + raw[:80]).hexdigest().encode()):
        raise check.Refusal('recovery_changed')
    return raw[:16].decode(), raw[16:80].decode()


def remember_point(marker, directory, suffix, digest, recheck):
    """Make the encrypted point discoverable before writing any fingerprints."""
    from proxy_workbench.base import local_files as corporate_bundle

    raw = (suffix + digest).encode()
    recheck()
    if retry_point(marker) is None:
        checksum = hashlib.sha256(marker.name.encode() + raw).hexdigest().encode()
        corporate_bundle.publish_private_file(marker, raw + checksum, expected_parent=directory)
    with corporate_bundle._directory(marker.parent) as fd:
        if fd is not None:
            if not os.path.samestat(directory, os.fstat(fd)):
                raise check.Refusal('changed_during_check')
            os.fsync(fd)
    if (not os.path.samestat(directory, vpn_distribution._local(marker).parent.lstat())
            or retry_point(marker) != (suffix, digest)):
        raise check.Refusal('recovery_changed')
    recheck()


def save(data, directory, pointer, signer, digest, recheck, *, previous_gui=None, baseline=None, previous=None):
    """Atomically replace only our local record, then read it back before dispatch."""
    from proxy_workbench.base import local_files as corporate_bundle
    from proxy_workbench.workspace import transfer

    path = vpn_distribution._local(data / DIRECTORY / FILE)
    record = dict(previous=PRODUCT_VERSION, pointer=pointer, signer=signer, recovery_sha256=digest)
    if previous_gui is not None:
        record['previous_gui_sha256'] = previous_gui
    if baseline is not None:
        record['database_v1'] = baseline
    raw = json.dumps(record, separators=(',', ':')).encode('ascii')
    if len(raw) > records.MAX_MANIFEST_BYTES:
        raise check.Refusal('receipt_too_large')
    if os.path.lexists(path):
        vpn_distribution._safe(path.lstat())
    with corporate_bundle._directory(path.parent) as fd:
        if not os.path.samestat(directory, os.fstat(fd) if fd is not None else path.parent.lstat()):
            raise check.Refusal('changed_during_check')
        name = '.receipt-' + secrets.token_hex(16)
        tmp = name if fd is not None else path.parent / name
        created = {}
        try:
            transfer._write_exclusive(fd, path.parent, name, raw, created)
            recheck()
            if (current(path.parent) != previous
                    or not os.path.samestat(directory, vpn_distribution._local(path.parent).lstat())
                    or not os.path.samestat(created[name], os.stat(tmp, dir_fd=fd, follow_symlinks=False))):
                raise check.Refusal('changed_during_check')
            if previous is None:
                corporate_bundle._publish(fd, tmp, FILE if fd is not None else path)
            else:
                os.replace(tmp, FILE if fd is not None else path, src_dir_fd=fd, dst_dir_fd=fd)
            if fd is not None:
                os.fsync(fd)
        except Exception:
            with suppress(OSError):
                if name in created and os.path.samestat(created[name], os.stat(tmp, dir_fd=fd, follow_symlinks=False)):
                    os.unlink(tmp, dir_fd=fd)
            raise
    raw_saved, info = transfer._read_regular_file(path, records.MAX_MANIFEST_BYTES)
    if raw_saved != raw or not os.path.samestat(created[name], info):
        raise check.Refusal('changed_during_check')
    return path, check._file_stamp(info)


def inspect(data, *, before_open=False):
    """Authenticate the target independently of the mutable daily catalog cache."""
    path = vpn_distribution._local(data / DIRECTORY / FILE)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None, None
    from . import desktop as updates
    from proxy_workbench.delivery import update_preflight_recovery as recovery

    vpn_distribution._safe(path.parent.lstat(), directory=True)
    vpn_distribution._safe(info)
    stamp, receipt = read(path)
    key_path = data / updates.PUBLIC_KEY
    key_stamp, key = updates._read_key(key_path)
    target, mac, signer = _validate_header(receipt, key)

    def recheck():
        # Windows timestamps can survive a same-length edit during a native probe.
        if (read(vpn_distribution._local(path)) != (stamp, receipt)
                or updates._read_key(key_path) != (key_stamp, key)):
            raise check.Refusal('changed_during_check')

    result = {'previous': receipt['previous'], 'expected': target.version, 'current': PRODUCT_VERSION,
              'recovery_sha256': receipt['recovery_sha256']}
    try:
        if mac:
            publisher = desktop_updates_macos.verify_running(recheck)
        else:
            publisher, app = desktop_updates_windows.verify_running(recheck, with_pin=True)
    except check.Refusal:
        recheck()
        return dict(result, code='unverified'), None
    recheck()
    if publisher != signer:
        return dict(result, code='publisher_mismatch'), None
    if PRODUCT_VERSION == target.version:
        if before_open:
            return dict(result, code='installed'), None
        from . import desktop_database as database

        status = database.inspect(data, receipt)
        recheck()
        return dict(result, code='installed', database=status), None
    if PRODUCT_VERSION != receipt['previous']:
        return dict(result, code='version_mismatch'), None
    running_gui = None if mac else app[2]
    if 'previous_gui_sha256' in receipt and receipt['previous_gui_sha256'] != running_gui:
        return dict(result, code='unverified'), None
    if before_open:
        return dict(result, code='previous'), None

    def restore(point_id, password, active):
        """Keep the original trust decision in this process. Never re-run platform tools."""
        from proxy_workbench.base.storage import db
        from proxy_workbench.workspace import transfer

        home = transfer._local_path(data)
        parent = home.parent.lstat()
        if os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022):
            raise check.Refusal('unsafe_permissions')
        archive = transfer._local_path(home.parent / f'pre-update-{PRODUCT_VERSION}-{point_id}.pwr')
        if any(os.path.lexists(p / db.DB_FILENAME) for p in home.parents):
            raise check.Refusal('reserved_output')

        def guard():
            active()
            if not mac:
                desktop_updates_windows.recheck_running(app)
            if not os.path.samestat(parent, transfer._local_path(home).parent.lstat()):
                raise check.Refusal('changed_during_check')
            recheck()

        guard()
        raw, original = transfer._read_regular_file(archive, recovery._MAX_POINT)
        vpn_distribution._safe(original)
        digest = hashlib.sha256(raw).hexdigest()
        if digest != receipt['recovery_sha256']:
            raise check.Refusal('pin_mismatch')
        files, _, version = recovery._open(raw, password, key, expected_pointer=receipt['pointer'],
                                            running_gui=running_gui)
        del raw
        if version != target.version:
            raise check.Refusal('invalid_recovery')

        def unchanged():
            guard()
            if transfer._stat_stamp(original) != transfer._stat_stamp(transfer._local_path(archive).lstat()):
                raise check.Refusal('recovery_changed')

        unchanged()
        return _restore_copy(home, path.parent, files, digest, unchanged)

    return dict(result, code='previous', restore_token=secrets.token_hex(16)), restore


def _restore_copy(home, folder, files, digest, recheck):
    """Remember only a random destination suffix, never a path or permission to resume."""
    from proxy_workbench.base import local_files as corporate_bundle
    from proxy_workbench.delivery import update_preflight_recovery as recovery
    from proxy_workbench.workspace import transfer

    marker = transfer._local_path(folder / ('restore-' + digest))
    directory = folder.lstat()
    vpn_distribution._safe(directory, directory=True)

    def encode(suffix):
        # Detect a damaged suffix or a marker accidentally copied from another point.
        return suffix + hashlib.sha256(bytes.fromhex(digest) + suffix).hexdigest().encode('ascii')

    retry = os.path.lexists(marker)
    if not retry:
        suffix = secrets.token_hex(8)
        if os.path.lexists(home.parent / f'recovered-{PRODUCT_VERSION}-{suffix}'):
            raise check.Refusal('reserved_output')
        created = encode(suffix.encode('ascii'))
        corporate_bundle.publish_private_file(marker, created, expected_parent=directory)
    # Make the destination discoverable before writing any plaintext, including
    # a retry after the previous process exited just after publishing the marker.
    with corporate_bundle._directory(folder) as fd:
        if fd is not None:
            if not os.path.samestat(directory, os.fstat(fd)):
                raise check.Refusal('changed_during_check')
            os.fsync(fd)
    raw, info = transfer._read_regular_file(marker, 80)
    vpn_distribution._safe(info)
    if (not re.fullmatch(rb'[a-f0-9]{80}', raw) or raw != encode(raw[:16])
            or (not retry and raw != created)):
        raise check.Refusal('restore_conflict')
    output = transfer._local_path(home.parent / f"recovered-{PRODUCT_VERSION}-{raw[:16].decode('ascii')}")

    def unchanged():
        recheck()
        saved, current = transfer._read_regular_file(transfer._local_path(marker), len(raw))
        vpn_distribution._safe(current)
        if saved != raw or transfer._stat_stamp(current) != transfer._stat_stamp(info):
            raise check.Refusal('restore_conflict')

    unchanged()
    if retry:
        try:
            recovery._publish(output, files, unchanged, digest, resume=True)
            return output.name
        except check.Refusal as exc:
            # The process may have exited after saving the suffix but before mkdir.
            if str(exc) != 'restore_not_found':
                raise
            unchanged()
    recovery._publish(output, files, unchanged, digest, resume=False)
    return output.name
