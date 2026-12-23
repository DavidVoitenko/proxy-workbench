"""Publish a reviewed regional DNS pair on Windows, with a resumable directory swap."""
from __future__ import annotations

import ctypes as c
import hashlib
import os
import re
import stat
from contextlib import ExitStack, contextmanager
from ctypes import wintypes as w
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from . import lab
from . import lab_refresh as dns_lab_refresh
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.workspace import transfer

_PENDING = '.pwb-dns-previous-'
_NAMES = ('device.yaml', 'gateway.json', 'lab-ca.pem', 'mihomo.json')


def fixed_path(value):
    """Reject drive-relative paths, device names, streams and remote drives before any stat."""
    try:
        raw = os.fspath(value)
    except TypeError:
        raise ValueError from None
    if not isinstance(raw, str) or not raw or not raw.isprintable():
        raise ValueError
    path = Path(raw)
    if ('..' in path.parts
            or (path.drive or path.root) and not path.is_absolute()):
        raise ValueError
    from proxy_workbench.base.storage.private_windows import _local

    path = path.absolute()
    if not path.name or not _local(path):
        raise ValueError
    kernel = c.WinDLL('kernel32.dll', winmode=0x800)
    if kernel.GetDriveTypeW(path.anchor) != 3:
        raise ValueError
    return path


@contextmanager
def _parent(target, parent):
    from proxy_workbench.base.storage.private_windows import _Windows

    api = _Windows(target)
    with ExitStack() as stack:
        for directory in reversed(target.parents[:-1]):
            api.directory(stack, directory, create=False, private=False)
        if not os.path.samestat(parent, target.parent.lstat()):
            raise ValueError
        yield api


def _create_file(api, path):
    """Create with the account as owner even if the token defaults to a group."""
    import msvcrt

    with api._attributes(directory=False) as attributes:
        # GENERIC_READ | GENERIC_WRITE, no sharing, CREATE_NEW, OPEN_REPARSE_POINT.
        handle = w.HANDLE(api.kernel.CreateFileW(
            str(path), 0xC0000000, 0, attributes, 1, 0x00200000, None))
    if not handle.value or handle.value == w.HANDLE(-1).value:
        raise OSError('private file creation failed')
    try:
        return msvcrt.open_osfhandle(handle.value, os.O_RDWR | os.O_BINARY)
    except BaseException:
        api.kernel.CloseHandle(handle)
        raise


def _create_directory(api, stage):
    with api._attributes(directory=True) as attributes:
        if not api.kernel.CreateDirectoryW(str(stage), attributes):
            raise OSError('private directory creation failed')


def publish_bundle(target, parent, files, recheck):
    """Use a protected inheritable DACL even where mkdir ignores mode 0700."""
    from proxy_workbench.base import local_files as corporate_bundle

    stage = target.with_name('.pwb-device-' + os.urandom(16).hex())
    with _parent(target, parent) as api:
        _create_directory(api, stage)
        made, created = stage.lstat(), {}
        try:
            with ExitStack() as stack:
                folder = api.directory(stack, stage, create=False, private=True)
                api._inspect(folder, directory=True, private=True, staged=True)
                create = partial(_create_file, api)
                for name, content in files.items():
                    transfer._write_exclusive(create, stage, name, content, created)
                recheck()
                if not os.path.samestat(made, stage.lstat()) or set(os.listdir(stage)) != set(files):
                    raise ValueError
                api._inspect(folder, directory=True, private=True, staged=True)
                for name, content in files.items():
                    path = stage / name
                    reader = api._open(path, directory=False, private=True, staged=True)
                    api._verify(stack, reader, directory=False, private=True, staged=True)
                    with vpn_distribution._read(path) as (stream, info):
                        if (transfer._stat_stamp(info) != transfer._stat_stamp(created[name])
                                or stream.read(len(content) + 1) != content):
                            raise ValueError
            corporate_bundle._publish(None, stage, target)
        except transfer.WorkspaceTransferError:
            raise OSError('private bundle write failed') from None
        finally:
            transfer._cleanup_stage(None, stage, stage, made, created)


def publish_file(target, parent, content, recheck, *, previous_stamp=None):
    """Verify a protected sibling. Only a reviewed sing-box refresh may replace a file."""
    import msvcrt

    from proxy_workbench.base import local_files as corporate_bundle

    stage = target.with_name('.pwb-write-' + os.urandom(16).hex())
    with _parent(target, parent) as api:
        fd = _create_file(api, stage)
        made = None
        try:
            with os.fdopen(fd, 'w+b') as stream:
                made = os.fstat(fd)
                api._inspect(w.HANDLE(msvcrt.get_osfhandle(fd)), directory=False, private=True, staged=True)
                if stream.write(content) != len(content):
                    raise OSError('private file write failed')
                stream.flush()
                os.fsync(fd)
            # Check the final on-disk bytes after Windows has closed the writer.
            with ExitStack() as check:
                reader = api._open(stage, directory=False, private=True, staged=True)
                api._verify(check, reader, directory=False, private=True, staged=True)
                with vpn_distribution._read(stage) as (stream, current):
                    if (not os.path.samestat(made, current) or current.st_size != len(content)
                            or stream.read(len(content) + 1) != content):
                        raise ValueError
                    recheck()
                api._inspect(reader, directory=False, private=True, staged=True)
            if previous_stamp is None:
                corporate_bundle._publish(None, stage, target)
            else:
                if transfer._stat_stamp(target.lstat()) != previous_stamp:
                    raise lab.LabInputError('plan_changed')
                os.replace(stage, target)
        finally:
            if made is not None and os.path.lexists(stage) and os.path.samestat(made, stage.lstat()):
                stage.unlink()


def _canonical(path, kernel):
    """TEMP may use DOS short names. Only expand them after pinning every component."""
    resolved = path.resolve(strict=True)
    if path == resolved:
        return True
    expanded = c.create_unicode_buffer(32768)
    length = kernel.GetLongPathNameW(str(path), expanded, len(expanded))
    return 0 < length < len(expanded) and Path(expanded.value) == resolved


def _private(descriptor, sid):
    # Reject missing/null DACLs, unknown ACEs and grants to other users.
    # OW is OWNER RIGHTS, accepted only with this exact account as owner.
    owner = re.escape(sid)
    ace = rf'\(A;[A-Z]*;[A-Za-z0-9]+;;;(?:{owner}|SY|BA|OW)\)'
    return bool(re.fullmatch(rf'O:{owner}D:[PAIR]*(?:{ace})+', descriptor))


@contextmanager
def _pin(path, *, directory=True):
    """Hold the entire fixed-drive path against rename and the leaf file against writes."""
    from proxy_workbench.vpn.ssh import port_windows as win

    with ExitStack() as stack:
        try:
            path = Path(win._path(str(fixed_path(path))))
            kernel = c.WinDLL('kernel32.dll', winmode=0x800)
            advapi = c.WinDLL('advapi32.dll', winmode=0x800)
            flags = w.DWORD()
            if (not kernel.GetVolumeInformationW(path.anchor, None, 0, None, None, c.byref(flags), None, 0)
                    or not flags.value & 8):  # FILE_PERSISTENT_ACLS
                raise ValueError
            sid = win._user(advapi, kernel)
            kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
            kernel.CreateFileW.restype = w.HANDLE
            for entry in (*reversed(path.parents[:-1]), path):
                folder = entry != path or directory
                # Metadata-only opens do not reliably deny a concurrent rename.
                # Request FILE_TRAVERSE on directories as well as attributes.
                access = 0xA0 if entry != path else (0x200A0 if directory else 0x80000000)
                handle = w.HANDLE(kernel.CreateFileW(
                    str(entry), access, 3 if folder else 1, None, 3,
                    0x02200000 if folder else 0x00200000, None))
                if not handle.value or handle.value == w.HANDLE(-1).value:
                    raise ValueError
                stack.callback(kernel.CloseHandle, handle)
                if kernel.GetFileAttributesW(str(entry)) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise ValueError
                info = entry.lstat()
                vpn_distribution._safe(info, directory=folder, private=False)
                if not info.st_ino:
                    raise ValueError
            acl = win._descriptor(advapi, kernel, handle)
            if not _private(acl, sid) or not _canonical(path, kernel):
                raise ValueError
        except (AttributeError, c.ArgumentError, TypeError, OSError, ValueError, OverflowError):
            raise lab.LabInputError('unsafe_storage') from None
        yield acl


@contextmanager
def storage(data, *, desktop=False, inputs=()):
    data = Path(data)
    with ExitStack() as stack:
        stack.enter_context(_pin(data))
        stack.enter_context(_pin(data / 'region-presets'))
        for path in inputs:
            stack.enter_context(_pin(Path(path), directory=False))
        if desktop:
            folder = data / 'dns-region'
            stack.enter_context(_pin(folder))
            for name in ('approval.json', 'cases.json', 'device.yaml', 'gateway.json', 'lab-ca.pem'):
                stack.enter_context(_pin(folder / name, directory=False))
        yield


def pending(target):
    matches = [p for p in target.parent.iterdir() if p.name.lower().startswith(_PENDING)]
    if len(matches) > 1:
        raise lab.LabInputError('invalid_previous_pair')
    return matches[0] if matches else None


def _check(path, expected):
    with _pin(path) as acl, ExitStack() as stack:
        info = path.lstat()
        vpn_distribution._safe(info, directory=True)
        if set(os.listdir(path)) != set(_NAMES):
            raise lab.LabInputError('pair_changed')
        stamp = [transfer._stat_stamp(info), acl]
        for name in _NAMES:
            leaf = path / name
            stamp.append(stack.enter_context(_pin(leaf, directory=False)))
            content = expected[name]
            with vpn_distribution._read(leaf) as (stream, current):
                if current.st_size != len(content) or stream.read(len(content) + 1) != content:
                    raise lab.LabInputError('pair_changed')
                stamp.append(transfer._stat_stamp(current))
        return tuple(stamp)


@dataclass(frozen=True)
class _Previous:
    revision: int
    release: Path
    backup: Path
    resumed: bool
    already_current: bool
    old: dict
    stamp: tuple
    active: tuple | None


def review(args, target, document, inputs, ca, candidate):
    from . import lab_profile as profile
    from proxy_workbench.sites.regions import presets as region_presets

    revision, binding = args.refresh_desktop_pair[0]
    if (not args.region_sha256 or not re.fullmatch('[1-9][0-9]{0,15}', revision)
            or int(revision) >= args.region_revision or not re.fullmatch('[a-fA-F0-9]{64}', binding)):
        raise lab.LabInputError('invalid_previous_pair')
    try:
        release, = region_presets._directory(args.data).glob(f'{int(revision):016d}-*.json')
    except (ValueError, OSError):
        raise lab.LabInputError('invalid_previous_release') from None
    reference = dns_lab_refresh.check_history(args, release)

    def files(port, transport):
        endpoint = f'{lab.HOST}:{port}'
        client = profile._client_bytes(document, endpoint, transport)
        return profile._pair_files(client, endpoint, transport, ca, inputs)

    new = files(*candidate)
    # Bind an interrupted move to the exact approved replacement and old binding.
    key = hashlib.sha256((args.region_sha256.lower() + revision + binding.lower()).encode()
                         + new['gateway.json']).hexdigest()
    backup = target.with_name(_PENDING + key)
    found = pending(target)
    if found is not None and found.name != backup.name:
        raise lab.LabInputError('invalid_previous_pair')
    source = backup if found else target
    if args.output and any(os.path.samefile(Path(args.output).parent, p)
                           for p in (target, backup) if os.path.lexists(p)):
        raise lab.LabInputError('output_unwritable')
    with _pin(source), _pin(source / 'gateway.json', directory=False), \
            _pin(source / 'device.yaml', directory=False), _pin(source / 'lab-ca.pem', directory=False):
        _, port, transport, _ = profile._load_selection(
            (source / 'device.yaml', source / 'gateway.json'), source / 'lab-ca.pem',
            confirm_credentials=False)
        old = files(port, transport)
        stamp = _check(source, old)
    current = old == new and not found
    if not current:
        if transport != reference['transport']:
            raise lab.LabInputError('dns_transport_mismatch')
        digest = hashlib.sha256(inputs['device.yaml']).hexdigest()
        actual = profile._selection(f'{lab.HOST}:{port}', transport, digest, ca)
        if actual['binding_sha256'] != binding.lower():
            raise lab.LabInputError('lab_binding_mismatch')
    active = None
    if found and os.path.lexists(target):
        active = _check(target, new)
        current = True
    return _Previous(int(revision), release, backup, bool(found), current, old, stamp, active)


def _move(source, destination):
    # MoveFileEx without REPLACE_EXISTING or COPY_ALLOWED. Same-volume only.
    kernel = c.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True)
    kernel.MoveFileExW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.DWORD]
    if not kernel.MoveFileExW(str(source), str(destination), 8):  # MOVEFILE_WRITE_THROUGH
        raise OSError('directory move failed')


def publish(target, parent, files, recheck, previous):
    """The install lock acquired by recheck remains held through all moves."""
    stage = target.with_name('.pwb-dns-' + os.urandom(16).hex())
    made, created = None, {}
    try:
        if not previous or not previous.already_current:
            create = None
            if os.name == 'nt':
                from proxy_workbench.base.storage.private_windows import _Windows
                api = _Windows(stage)
                _create_directory(api, stage)
                create = partial(_create_file, api)
            else:
                stage.mkdir(mode=0o700)
            made = stage.lstat()
            with _pin(stage) as acl:
                if not re.search(r'\(A;[A-Z]*OI[A-Z]*;', acl):
                    raise lab.LabInputError('unsafe_storage')
                for name, content in files.items():
                    transfer._write_exclusive(create, stage, name, content, created)
                staged = _check(stage, files)
        recheck()
        with _pin(target.parent):
            if not os.path.samestat(parent, target.parent.lstat()):
                raise lab.LabInputError('pair_changed')
            expected = previous.backup if previous and previous.resumed else None
            if pending(target) != expected:
                raise lab.LabInputError('pair_changed')
            if previous:
                source = expected or target
                if _check(source, previous.old) != previous.stamp:
                    raise lab.LabInputError('pair_changed')
                if previous.already_current:
                    if previous.active and _check(target, files) != previous.active:
                        raise lab.LabInputError('pair_changed')
                    return _retire(target, previous) if expected else []
            if _check(stage, files) != staged:
                raise lab.LabInputError('pair_changed')
            if previous and not expected:
                _move(target, previous.backup)
            try:
                _move(stage, target)
            except OSError:
                # Restore only this invocation's verified original. A collision
                # or a hard stop leaves the backup intact for a confirmed retry.
                if previous and not expected:
                    _check(previous.backup, previous.old)
                    _move(previous.backup, target)
                raise
            # Keep the verified original available for recovery until the
            # published directory and all four private files pass readback.
            active = _check(target, files)
            # Moving a directory can update the directory's own metadata.
            if active[0][:2] != staged[0][:2] or active[1:] != staged[1:]:
                raise lab.LabInputError('pair_changed')
            if previous:
                return _retire(target, previous)
            return []
    except transfer.WorkspaceTransferError:
        raise lab.LabInputError('output_unwritable') from None
    finally:
        if made is not None:
            transfer._cleanup_stage(None, stage, stage, made, created)


def _retire(target, previous):
    # A crash while removing old files must never leave half a
    # pending pair. Detach the complete backup before any cleanup.
    try:
        _check(previous.backup, previous.old)
        old = previous.backup.lstat()
        entries = {name: (previous.backup / name).lstat() for name in _NAMES}
        retired = target.with_name('.pwb-dns-' + os.urandom(16).hex())
        _move(previous.backup, retired)
        transfer._cleanup_stage(None, retired, retired, old, entries)
        if os.path.lexists(retired):
            return ['previous_pair_retained']
    except (ValueError, OSError):
        return ['previous_pair_retained']
    return []
