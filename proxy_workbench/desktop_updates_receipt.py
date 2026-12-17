"""One private record of the last approved handoff. Never authorizes an action."""
from __future__ import annotations

from contextlib import suppress
import json
import os
import re
import secrets

from . import desktop, desktop_updates_macos, desktop_updates_windows
from . import update_preflight as check, vpn_distribution
from .branding import PRODUCT_VERSION

DIRECTORY = '.desktop-install'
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


def save(data, directory, pointer, signer, digest, recheck):
    """Atomically replace only our local record, then read it back before dispatch."""
    from . import corporate_bundle, workspace_transfer as transfer

    path = vpn_distribution._local(data / DIRECTORY / FILE)
    raw = json.dumps(dict(previous=PRODUCT_VERSION, pointer=pointer, signer=signer,
                          recovery_sha256=digest), separators=(',', ':')).encode('ascii')
    if len(raw) > check.MAX_MANIFEST:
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
            if (not os.path.samestat(directory, vpn_distribution._local(path.parent).lstat())
                    or not os.path.samestat(created[name], os.stat(tmp, dir_fd=fd, follow_symlinks=False))):
                raise check.Refusal('changed_during_check')
            os.replace(tmp, FILE if fd is not None else path, src_dir_fd=fd, dst_dir_fd=fd)
            if fd is not None:
                os.fsync(fd)
        except Exception:
            with suppress(OSError):
                if name in created and os.path.samestat(created[name], os.stat(tmp, dir_fd=fd, follow_symlinks=False)):
                    os.unlink(tmp, dir_fd=fd)
            raise
    raw_saved, info = transfer._read_regular_file(path, check.MAX_MANIFEST)
    if raw_saved != raw or not os.path.samestat(created[name], info):
        raise check.Refusal('changed_during_check')
    return path, check._file_stamp(info)


def inspect(data):
    """Authenticate the target independently of the mutable daily catalog cache."""
    path = vpn_distribution._local(data / DIRECTORY / FILE)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    from . import desktop_updates as updates, update_preflight_recovery as recovery

    vpn_distribution._safe(path.parent.lstat(), directory=True)
    vpn_distribution._safe(info)
    stamp, receipt = check._read_pointer(path)
    if (not isinstance(receipt, dict) or set(receipt) != {'previous', 'pointer', 'signer', 'recovery_sha256'}
            or not all(isinstance(receipt[k], str) for k in ('previous', 'signer', 'recovery_sha256'))
            or not recovery._PROGRAM_VERSION.fullmatch(receipt['previous'])
            or not _DIGEST.fullmatch(receipt['recovery_sha256'])):
        raise check.Refusal('invalid_receipt')
    key_path = data / updates.PUBLIC_KEY
    key_stamp, key = updates._read_key(key_path)
    target = check._verify_pointer(receipt['pointer'], key, require_newer=False)
    name = check._target(target.version)
    mac = name.endswith('.dmg')
    signer = receipt['signer']
    if (desktop.compare_versions(target.version, receipt['previous']) <= 0
            or target.url != f'{check.PROJECT_URL}/releases/download/v{target.version}/{name}'
            or not (re.fullmatch('[A-Z0-9]{10}', signer) if mac else _DIGEST.fullmatch(signer))):
        raise check.Refusal('invalid_receipt')

    def recheck():
        check._require_unchanged(path, stamp)
        check._require_unchanged(key_path, key_stamp)

    result = dict(previous=receipt['previous'], expected=target.version, current=PRODUCT_VERSION,
                  recovery_sha256=receipt['recovery_sha256'])
    native = desktop_updates_macos if mac else desktop_updates_windows
    try:
        publisher = native.verify_running(recheck)
    except check.Refusal:
        recheck()
        return dict(result, code='unverified')
    recheck()
    if publisher != signer:
        return dict(result, code='publisher_mismatch')
    if PRODUCT_VERSION == target.version:
        return dict(result, code='installed')
    return dict(result, code='previous' if PRODUCT_VERSION == receipt['previous'] else 'version_mismatch')
