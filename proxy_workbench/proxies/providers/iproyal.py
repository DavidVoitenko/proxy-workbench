"""Read a private IPRoyal Datacenter export. No URL, path or API key from the UI."""
from __future__ import annotations

import hmac
import os
import re
import secrets
import stat

from proxy_workbench.base.paths import snapshot_time_ns
from proxy_workbench.base import local_files as corporate_bundle
from ..own import desk as personal
from . import lists as provider_lists, adapters as providers


PROTOCOLS = ('http', 'socks5')


def binding(protocol):
    if protocol not in PROTOCOLS:
        raise personal.PersonalError('invalid_request')
    # A separate key per approved connection keeps even predictable usernames
    # out of offline dictionary searches against the private SQLite index.
    return protocol + '\n' + secrets.token_hex(32)


def _private(info):
    if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise ValueError


def _snapshot(info):
    _private(info)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, snapshot_time_ns(info)


def _windows_owner_only(acl, sid):
    # Allow inherited private grants. No groups other than local Administrators
    # or SYSTEM may access the file. An unknown or absent DACL fails closed.
    trusted = rf'(?:{re.escape(sid)}|SY|BA)'
    ace = rf'\(A;[A-Z]*;[A-Za-z0-9]+;;;{trusted}\)'
    return bool(re.fullmatch(rf'O:{trusted}D:[PAIR]*(?:{ace})+', acl))


def _windows_read(path):
    import ctypes
    from ..export import events_live_windows as export_events_live_windows
    from proxy_workbench.vpn.wireguard import port_windows as wireguard_port_windows
    from proxy_workbench.desktop.updates.desktop_install import _pin
    from proxy_workbench.delivery.update_preflight import Refusal

    try:
        # Pin the path before reading either ACL. _pin requires a fixed local
        # drive, opens reparse points themselves and refuses concurrent writers.
        with _pin(path):
            sid = export_events_live_windows.current_user_sid(
                ctypes.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True),
                ctypes.WinDLL('advapi32.dll', winmode=0x800, use_last_error=True))
            def protections():
                return tuple(wireguard_port_windows._descriptor(p) for p in (path.parent, path))

            permissions = protections()
            if not all(_windows_owner_only(acl, sid) for acl in permissions):
                raise ValueError
            stamp = _snapshot(path.lstat())
            if stamp[2] > personal.MAX_INPUT:
                raise personal.PersonalError('provider_limit')
            with path.open('rb') as stream:
                raw = stream.read(personal.MAX_INPUT + 1)
                if (len(raw) != stamp[2] or _snapshot(os.fstat(stream.fileno())) != stamp
                        or protections() != permissions):
                    raise ValueError
            return raw
    except (Refusal, AttributeError, ctypes.ArgumentError):
        raise ValueError from None


def _read(data, protocol):
    try:
        path = data / 'private-imports' / f'iproyal-{protocol}.txt'
        if os.name == 'nt':
            return _windows_read(path.absolute())
        path = corporate_bundle.local_path(path)
        folder = path.parent.lstat()
        _private(folder)
        before = path.lstat()
        stamp = _snapshot(before)
        if before.st_size > personal.MAX_INPUT:
            raise personal.PersonalError('provider_limit')
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with corporate_bundle._directory(path.parent) as directory:
            if directory is not None and not os.path.samestat(folder, os.fstat(directory)):
                raise ValueError
            fd = os.open(path if directory is None else path.name, flags, dir_fd=directory)
            with os.fdopen(fd, 'rb') as stream:
                if _snapshot(os.fstat(fd)) != stamp:
                    raise ValueError
                raw = stream.read(personal.MAX_INPUT + 1)
                if (len(raw) != before.st_size or _snapshot(os.fstat(fd)) != stamp
                        or not os.path.samestat(folder, path.parent.lstat()) or _snapshot(path.lstat()) != stamp):
                    raise ValueError
        return raw
    except (ValueError, OSError):
        raise personal.PersonalError('provider_unavailable') from None


def iproyal(token, *, data, cancelled=None):
    protocol, _, key = token.partition('\n')
    if protocol not in PROTOCOLS or not re.fullmatch('[a-f0-9]{64}', key):
        raise personal.PersonalError('provider_conflict')
    signing_key = bytes.fromhex(key)
    raw = _read(data, protocol)
    if not raw:
        raise personal.PersonalError('provider_empty')
    # A truncated final password would otherwise still be a valid credential.
    if not raw.endswith(b'\n'):
        raise personal.PersonalError('provider_format')
    if raw.count(b'\n') > personal.MAX_ROWS:
        raise personal.PersonalError('provider_limit')
    result, seen = [], set()
    try:
        lines = raw.decode('utf-8-sig').replace('\r\n', '\n').removesuffix('\n').split('\n')
    except UnicodeError:
        raise personal.PersonalError('provider_format') from None
    for line in lines:
        if cancelled and cancelled():
            raise personal.PersonalError('unavailable')
        try:
            if len(line) > 4096:
                raise ValueError
            if not personal._FOUR_FIELDS.fullmatch(line) and not line.startswith(protocol + '://'):
                raise ValueError
            parsed = personal.parse_entry(line)
            entry = provider_lists._entry(parsed.endpoint.host, parsed.endpoint.port,
                                          parsed.username, parsed.password, protocol)
        except (ValueError, personal.PersonalError):
            raise personal.PersonalError('provider_format') from None
        # Order and passwords may change. Different logins at one address
        # stay separate. A moved or renamed login needs removal review.
        identity = protocol + '.' + hmac.digest(signing_key, '\0'.join(entry.key).encode(), 'sha256').hex()
        if identity in seen:
            raise personal.PersonalError('provider_format')
        seen.add(identity)
        result.append(providers.Account(identity, entry))
    # Bind this exact export to the approval. Never put its digest in
    # the public preview or the private database.
    proof = hmac.digest(signing_key, raw, 'sha256')

    def require_current():
        if not hmac.compare_digest(proof, hmac.digest(signing_key, _read(data, protocol), 'sha256')):
            raise personal.PersonalError('preview_expired')

    return result, require_current
