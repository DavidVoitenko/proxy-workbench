"""Offline, consent-bound WireGuard keyfile export. Never contact NetworkManager."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
import uuid

from proxy_workbench.base import local_files as corporate_bundle
from . import profile as wg


_TTL = 300
_TOKEN = re.compile(r'v1\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})')
_LOGIN = re.compile(r'[a-z_][a-z0-9_-]{0,31}')
_OUTPUT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.nmconnection')


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_uid, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _read(source):
    if source.suffix != '.conf':
        raise wg.WireGuardProfileError('conf_extension_required')
    before = source.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid()
            or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) not in (0o400, 0o600)):
        raise wg.WireGuardProfileError('private_conf_required')
    if before.st_size > wg.MAX_CONF_BYTES:
        raise wg.WireGuardProfileError('conf_too_large')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(source, flags), 'rb') as handle:
        if _stamp(os.fstat(handle.fileno())) != _stamp(before):
            raise wg.WireGuardProfileError('conf_changed')
        data = handle.read(wg.MAX_CONF_BYTES + 1)
        if (len(data) != before.st_size or _stamp(os.fstat(handle.fileno())) != _stamp(before)
                or _stamp(source.lstat()) != _stamp(before)):
            raise wg.WireGuardProfileError('conf_changed')
    return data, _stamp(before)


def _destination(path):
    target = corporate_bundle.local_path(path)
    if not _OUTPUT.fullmatch(target.name) or '..' in target.name:
        raise wg.WireGuardProfileError('invalid_keyfile_name')
    # Never place key material in an auto-discovery directory, even if its
    # owner has delegated write access to the caller.
    if any(part.casefold() in ('networkmanager', 'system-connections') for part in target.parent.parts):
        raise wg.WireGuardProfileError('offline_folder_required')
    parent = target.parent.lstat()
    if parent.st_uid != os.geteuid() or stat.S_IMODE(parent.st_mode) != 0o700:
        raise wg.WireGuardProfileError('private_folder_required')
    if os.path.lexists(target):
        raise wg.WireGuardProfileError('keyfile_exists')
    return target, parent


def _keyfile(profile, identifier, user):
    # No raw lines, comments, filenames, arbitrary setting names, shell
    # fragments or hooks ever enter the output. The parser normalizes values.
    name = 'pwbwg-' + identifier.hex[:9]
    lines = ['[connection]', 'id=' + name, 'uuid=' + str(identifier), 'type=wireguard',
             'interface-name=' + name, 'autoconnect=false', 'permissions=user:' + user + ':;',
             '', '[wireguard]', 'private-key=' + profile.private_key, 'private-key-flags=0',
             'peer-routes=true']
    if profile.listen_port is not None:
        lines.append('listen-port=' + str(profile.listen_port))
    if profile.mtu is not None:
        lines.append('mtu=' + str(profile.mtu))

    host = profile.endpoint_host
    if ':' in host:
        host = '[' + host + ']'
    lines.extend(['', '[wireguard-peer.' + profile.public_key + ']',
                  f'endpoint={host}:{profile.endpoint_port}',
                  'allowed-ips=' + ';'.join(profile.allowed_ips) + ';'])
    if profile.preshared_key is not None:
        lines.extend(['preshared-key=' + profile.preshared_key, 'preshared-key-flags=0'])
    if profile.persistent_keepalive is not None:
        lines.append('persistent-keepalive=' + str(profile.persistent_keepalive))

    for version in (4, 6):
        addresses = [a for a in profile.addresses if ipaddress.ip_interface(a).version == version]
        servers = [ip for ip in profile.dns_servers if ipaddress.ip_address(ip).version == version]
        routes = [n for n in profile.allowed_ips if ipaddress.ip_network(n).version == version]
        lines.extend(['', f'[ipv{version}]'])
        if not addresses:
            if servers or routes:
                raise wg.WireGuardProfileError('address_family_required')
            lines.append('method=disabled')
            continue
        if version == 6 and profile.mtu is not None and profile.mtu < 1280:
            raise wg.WireGuardProfileError('mtu_below_ipv6_minimum')
        lines.append('method=manual')
        lines.extend(f'address{i}={address}' for i, address in enumerate(addresses, 1))
        if servers:
            lines.append('dns=' + ';'.join(servers) + ';')
        if profile.search_domains:
            lines.append('dns-search=' + ';'.join(profile.search_domains) + ';')
    return ('\n'.join(lines) + '\n').encode('ascii')


def _export(conf, destination, user, confirm):
    if sys.platform != 'darwin' and not sys.platform.startswith('linux'):
        raise wg.WireGuardProfileError('private_export_unsupported')
    if os.getuid() == 0 or os.getuid() != os.geteuid():
        raise wg.WireGuardProfileError('ordinary_user_required')
    if not isinstance(user, str) or not _LOGIN.fullmatch(user) or user == 'root':
        raise wg.WireGuardProfileError('invalid_nm_user')
    source = corporate_bundle.local_path(conf)
    target, parent = _destination(destination)
    raw, source_stamp = _read(source)
    report = wg.audit(raw)
    if not report['ok']:
        return dict(report, written=False, registered=False)
    if 'allowed_ip_host_bits' in report['warnings']:
        raise wg.WireGuardProfileError('noncanonical_allowed_ips')

    now = int(time.time())
    if confirm is None:
        issued, identifier = now, uuid.uuid4()
    else:
        match = _TOKEN.fullmatch(confirm)
        if not match:
            raise wg.WireGuardProfileError('invalid_confirmation')
        issued, identifier = int(match[1]), uuid.UUID(hex=match[2])
        if not 0 <= now - issued < _TTL:
            raise wg.WireGuardProfileError('preview_expired')
        if identifier.version != 4:
            raise wg.WireGuardProfileError('invalid_confirmation')
    payload = _keyfile(wg.parse(raw), identifier, user)
    # Bind approval to the empty destination slot as well as the configuration.
    # The preview creates neither a keyfile nor a reservation on disk.
    scope = json.dumps(['pwb-wg-nm-export-v1', issued, identifier.hex, user, str(source),
                        source_stamp, str(target), _stamp(parent)], separators=(',', ':')).encode()
    mac = hmac.new(hashlib.sha256(raw).digest(), scope + b'\0' + payload, hashlib.sha256)
    token = f'v1.{issued}.{identifier.hex}.{mac.hexdigest()}'
    result = dict(ok=True, scope='offline_keyfile', uuid=str(identifier), autoconnect=False,
                  registered=False, activated=False, summary=report['summary'], warnings=report['warnings'])
    if confirm is None:
        return dict(result, code='preview', written=False, export_preview=token, expires_at=issued + _TTL)
    if not hmac.compare_digest(token, confirm):
        raise wg.WireGuardProfileError('preview_changed')
    current, stamp = _read(corporate_bundle.local_path(conf))
    again, folder = _destination(destination)
    if (current != raw or stamp != source_stamp or again != target or _stamp(folder) != _stamp(parent)
            or not 0 <= int(time.time()) - issued < _TTL):
        raise wg.WireGuardProfileError('preview_changed')
    # Exclusive one-use claim even on filesystems with coarse timestamps.
    # Keep the empty marker if publishing the keyfile fails. A retry then
    # requires a fresh preview instead of reusing an uncertain approval.
    marker = target.parent / ('.pwb-wg-used-' + identifier.hex)
    try:
        corporate_bundle.publish_private_file(marker, b'', expected_parent=parent)
    except FileExistsError:
        raise wg.WireGuardProfileError('confirmation_used') from None
    corporate_bundle.publish_private_file(target, payload, expected_parent=parent)
    return dict(result, code='keyfile_written', written=True)


def export(conf, destination, user, confirm=None):
    """Return sanitized metadata only. Keyfile bytes are never sent to stdout."""
    try:
        return _export(conf, destination, user, confirm)
    except wg.WireGuardProfileError as exc:
        code = exc.code
    except FileExistsError:
        code = 'keyfile_exists'
    except (OSError, ValueError, TypeError, RuntimeError, OverflowError):
        code = 'private_export_refused'
    return dict(ok=False, code=code, written=False, registered=False, activated=False)
