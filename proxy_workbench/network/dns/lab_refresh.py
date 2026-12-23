"""Refresh a verified Desktop/Mihomo pair with one atomic directory exchange."""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sys

from proxy_workbench.base import local_files as corporate_bundle
from . import lab, lab_profile as dns_lab_profile
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.workspace import transfer


@dataclass(frozen=True)
class _Previous:
    revision: int
    release: Path
    directory: os.stat_result
    files: dict[str, os.stat_result]
    already_current: bool


def _exchange_operation():
    if sys.platform == 'darwin':
        operation = 'renameatx_np'
    elif sys.platform.startswith('linux'):
        operation = 'renameat2'
    else:
        raise lab.LabInputError('atomic_refresh_unavailable')
    rename = getattr(ctypes.CDLL(None, use_errno=True), operation, None)
    if rename is None:
        raise lab.LabInputError('atomic_refresh_unavailable')
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    return rename


def _exchange(fd, stage, target):
    # Both RENAME_SWAP (Darwin) and RENAME_EXCHANGE (Linux) are 2.
    if _exchange_operation()(fd, os.fsencode(stage), fd, os.fsencode(target), 2):
        raise lab.LabInputError('atomic_refresh_failed')


def check_history(args, release):
    # Old signatures identify the snapshot only. Never select or query the
    # archived release, which can legitimately have expired by now.
    try:
        payload = region_presets._stored(release, args.region_key)
        return payload['countries'][args.region_preset.upper()]['dns_lab']
    except (region_presets.PresetError, KeyError):
        raise lab.LabInputError('invalid_previous_release') from None


def review(args, target, document, inputs, ca, candidate):
    """Match all four old files, including the unredacted login and every non-DNS setting."""
    _exchange_operation()
    revision, binding = args.refresh_desktop_pair[0]
    if (not re.fullmatch('[1-9][0-9]{0,15}', revision) or int(revision) >= args.region_revision
            or not re.fullmatch('[a-fA-F0-9]{64}', binding)):
        raise lab.LabInputError('invalid_previous_pair')
    revision = int(revision)
    try:
        folder = region_presets._directory(args.data)
        release, = folder.glob(f'{revision:016d}-*.json')
    except (ValueError, OSError):
        raise lab.LabInputError('invalid_previous_release') from None

    try:
        directory = target.lstat()
        vpn_distribution._safe(directory, directory=True)
        if args.output and os.path.samefile(Path(args.output).parent, target):
            raise lab.LabInputError('output_unwritable')
        reference = check_history(args, release)
        try:
            _, port, transport, _ = dns_lab_profile._load_selection(
                (target / 'device.yaml', target / 'gateway.json'), target / 'lab-ca.pem',
                confirm_credentials=False, expected_binding=binding.lower())
        except lab.LabInputError as error:
            if error.code != 'lab_binding_mismatch' or not args.region_sha256:
                raise
            # A previous invocation may have completed the exchange and lost
            # its receipt. Only allow a read-only match of ALL candidate files.
            port, transport = candidate
        already_current = bool(args.region_sha256 and (port, transport) == candidate)
        if not already_current and transport != reference['transport']:
            raise lab.LabInputError('dns_transport_mismatch')
        endpoint = f'{lab.HOST}:{port}'
        client = dns_lab_profile._client_bytes(document, endpoint, transport)
        expected = dns_lab_profile._pair_files(client, endpoint, transport, ca, inputs)
        if set(os.listdir(target)) != expected.keys():
            raise ValueError
        files = {}
        for name, content in expected.items():
            with vpn_distribution._read(target / name) as (stream, info):
                if info.st_size != len(content) or stream.read(info.st_size + 1) != content:
                    raise ValueError
                files[name] = info
        return _Previous(revision, release, directory, files, already_current)
    except lab.LabInputError:
        raise
    except (OSError, ValueError):
        raise lab.LabInputError('invalid_previous_pair') from None


def _check_files(fd, expected):
    if set(os.listdir(fd)) != expected.keys():
        raise lab.LabInputError('pair_changed')
    for name, info in expected.items():
        current = os.stat(name, dir_fd=fd, follow_symlinks=False)
        vpn_distribution._safe(current)
        if transfer._stat_stamp(current) != transfer._stat_stamp(info):
            raise lab.LabInputError('pair_changed')


def replace(target, parent, files, recheck, previous):
    """Revalidate both directories under the install lock. Never move the old one aside first."""
    warnings = []
    stage = '.pwb-dns-' + os.urandom(16).hex()
    path = target.parent / stage
    with corporate_bundle._directory(target.parent) as fd:
        if not os.path.samestat(parent, os.fstat(fd)):
            raise lab.LabInputError('pair_changed')
        if previous.already_current:
            recheck()
            with corporate_bundle._directory(target.name, fd) as old:
                if transfer._stat_stamp(os.fstat(old)) != transfer._stat_stamp(previous.directory):
                    raise lab.LabInputError('pair_changed')
                _check_files(old, previous.files)
            return warnings
        os.mkdir(stage, 0o700, dir_fd=fd)
        made = os.stat(stage, dir_fd=fd, follow_symlinks=False)
        created = {}
        try:
            vpn_distribution._safe(made, directory=True)
            with corporate_bundle._directory(stage, fd) as new:
                if not os.path.samestat(made, os.fstat(new)):
                    raise lab.LabInputError('pair_changed')
                for name, content in files.items():
                    transfer._write_exclusive(new, path, name, content, created)
                os.fsync(new)
                recheck()
                vpn_distribution._safe(os.fstat(new), directory=True)
                _check_files(new, created)
                with corporate_bundle._directory(target.name, fd) as old:
                    _check_files(old, previous.files)
                current = os.stat(target.name, dir_fd=fd, follow_symlinks=False)
                if (transfer._stat_stamp(current) != transfer._stat_stamp(previous.directory)
                        or not os.path.samestat(made, os.stat(stage, dir_fd=fd, follow_symlinks=False))
                        or not os.path.samestat(parent, corporate_bundle.local_path(target).parent.lstat())):
                    raise lab.LabInputError('pair_changed')
            _exchange(fd, stage, target.name)
            # After exchange the old pair is private under the random name.
            made, created = previous.directory, previous.files
        except transfer.WorkspaceTransferError:
            raise lab.LabInputError('output_unwritable') from None
        finally:
            # Cleanup checks identities and never removes unrecognized files.
            transfer._cleanup_stage(fd, stage, path, made, created)
        try:
            if os.path.lexists(path):
                warnings.append('previous_pair_retained')
            os.fsync(fd)
        except OSError:
            warnings.append('directory_sync_failed')
    return warnings
