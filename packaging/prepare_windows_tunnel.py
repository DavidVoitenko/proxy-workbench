"""Prepare or recheck private Windows tunnel files. Never execute their contents."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.vpn.devices import bundle as device_bundle
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.clients import profile_review as vpn_profile_review
from proxy_workbench.vpn.windows import service as vpn_windows_service
from proxy_workbench.workspace import transfer as workspace_transfer
from proxy_workbench.vpn.exits import VpnError

_MACHINES = {arch: {'amd64': 0x8664, 'arm64': 0xAA64}[native]
             for arch, native in vpn_windows_service.HOST_ARCH.items()}
_LICENSES = (ROOT / 'LICENSE', *(ROOT / 'native/windows-tun' / name
                               for name in ('LICENSE-x-sys', 'LICENSE-wf', 'LICENSE-netipx')))
_SERVICE_LIMIT = 64 * 1024**2
_APPROVAL_LIMIT = 256
_RUNTIME = {'service.exe', 'mihomo.exe', 'profile.json', 'profile.sha256', 'guard.approval'}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _check_pe(data, arch):
    """Check PE32+ console image headers and a file-backed executable entry point."""
    error = VpnError('invalid_windows_executable')
    if len(data) < 64 or data[:2] != b'MZ':
        raise error
    offset, = struct.unpack_from('<I', data, 60)
    if offset < 64 or offset + 24 > len(data) or data[offset:offset+4] != b'PE\0\0':
        raise error
    machine, count, size, flags = struct.unpack_from('<HH12xHH', data, offset + 4)
    optional = offset + 24
    table = optional + size
    end = table + 40 * count
    if (machine != _MACHINES[arch] or not 1 <= count <= 96 or size != 240
            or end > len(data) or not flags & 2 or flags & 0x2000):  # executable, no DLL
        raise error
    magic, entry, subsystem = struct.unpack_from('<H14xI48xH', data, optional)
    if magic != 0x20B or subsystem != 3 or not entry:
        raise error
    found = False
    for pos in range(table, end, 40):
        rva, length, start, attrs = struct.unpack_from('<III12xI', data, pos + 12)
        if length and (start < end or start + length > len(data)):
            raise error
        if attrs & 0x20000000 and rva <= entry < rva + length:
            found = True
    if not found:
        raise error


def _notices(pin):
    project = 'https://github.com/MetaCubeX/mihomo'
    note = (
        'Private ProxyWorkbenchTunnel administrator kit. Contains a sensitive profile.\n'
        'The persistent network guard may leave this machine offline even after a reboot.\n'
        'Keep offline. Never run these files from this folder. See docs/vpn/windows-tunnel-kit.md.\n'
        'Proxy Workbench service (AGPL-3.0-only), golang.org/x/sys, github.com/tailscale/wf and go4.org/netipx.\n'
        f'Mihomo {pin.version} ({pin.target}), GNU General Public License v3\n'
        f'{project}/blob/{pin.version}/LICENSE\n{project}/tree/{pin.version}\n'
        f'Release archive name: {pin.archive}\nArchive SHA-256: {pin.archive_sha256}\n'
        'Review licenses, corresponding source and driver terms before any redistribution.\n'
    )
    notices = {path.name: path.read_bytes().replace(b'\r\n', b'\n') for path in _LICENSES}
    return {**notices, 'NOTICE.txt': note.encode('ascii')}


def _files(args, pin, service, core, profile, approval):
    if _sha(service) != args.service_sha256 or args.service_sha256 == pin.sha256:
        raise VpnError('service_mismatch')
    if pin.target != 'windows-' + args.arch or len(core) != pin.size or _sha(core) != pin.sha256:
        raise VpnError('binary_mismatch')
    _check_pe(service, args.arch)
    _check_pe(core, args.arch)
    if approval != vpn_windows_service.approval_bytes(_sha(profile), pin):
        raise VpnError('profile_mismatch')
    access, _ = vpn_profile_review.approved_default(profile, target='windows', ipv6_tcp=args.confirm_ipv6)
    # Go's canonical JSON encoder escapes these separators, unlike the Python export.
    for value in (access.entry.username, access.entry.password):
        if value and ('\u2028' in value or '\u2029' in value):
            raise VpnError('unsupported_credentials')
    files = {'service.exe': service, 'mihomo.exe': core, 'profile.json': profile,
             'profile.sha256': approval, 'guard.approval': b'pwb-wfp-v1 ' + approval, **_notices(pin)}
    files['SHA256SUMS'] = ''.join(f'{_sha(files[name])}  {name}\n' for name in sorted(files)).encode('ascii')
    return files


def _prepare(args, pin):
    if args.service.name != 'service.exe' or args.archive.name != pin.archive:
        raise VpnError('unexpected_filename')
    target, parent = device_bundle._destination(args.output)
    inputs = [corporate_bundle.local_path(path) for path in
              (args.service, args.archive, args.profile, args.approval)]

    def snapshot():
        return [workspace_transfer._stat_stamp(path.lstat()) for path in inputs]

    before = snapshot()
    with dist._read(inputs[0], private=False) as (stream, info):
        if not 0 < info.st_size <= _SERVICE_LIMIT:
            raise VpnError('invalid_service_size')
        service = stream.read(info.st_size + 1)
    with dist._local_archive(args.archive, pin) as archive, io.BytesIO() as unpacked:
        dist._unpack(archive, pin, unpacked)
        files = _files(args, pin, service, unpacked.getvalue(), device_bundle._read(args.profile, 65536),
                       device_bundle._read(args.approval, _APPROVAL_LIMIT))

    def recheck():
        if before != snapshot():
            raise VpnError('changed_file')

    device_bundle._publish(target, parent, files, recheck)
    return files


def _verify(args, pin):
    folder = corporate_bundle.local_path(args.kit)
    names = _RUNTIME | {p.name for p in _LICENSES} | {'NOTICE.txt', 'SHA256SUMS'}
    before = device_bundle._inventory(folder, names)
    approval = device_bundle._read(args.approval, _APPROVAL_LIMIT)
    if args.approval.samefile(folder / 'profile.sha256'):
        raise VpnError('external_approval_required')
    files = _files(args, pin, device_bundle._read(folder / 'service.exe', _SERVICE_LIMIT),
                   device_bundle._read(folder / 'mihomo.exe', pin.size),
                   device_bundle._read(folder / 'profile.json', 65536), approval)
    # Derive the entire listing from trusted inputs. Never follow names from SHA256SUMS.
    for name in names - {'service.exe', 'mihomo.exe', 'profile.json'}:
        if device_bundle._read(folder / name, len(files[name])) != files[name]:
            raise VpnError('kit_mismatch')
    if before != device_bundle._inventory(folder, names):
        raise VpnError('changed_directory')
    return files


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VpnError('invalid_arguments')


def _arguments(argv):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='operation', required=True)
    prepare = commands.add_parser('prepare', help='write a new private folder', allow_abbrev=False)
    verify = commands.add_parser('verify', help='recheck a complete folder offline', allow_abbrev=False)
    for command in (prepare, verify):
        command.add_argument('--arch', choices=_MACHINES, required=True,
                             help='same target as the windows-service approval, including the x64 variant')
        command.add_argument('--service-sha256', required=True, help='independently approved service digest')
        command.add_argument('--confirm-ipv6', action='store_true',
                             help='require the exact IPv6 TCP export via the approved HTTPS proxy')
        command.add_argument('--approval', type=Path, required=True, help='external profile.sha256')
    for option in ('service', 'archive', 'profile', 'output'):
        prepare.add_argument('--' + option, type=Path, required=True)
    prepare.add_argument('--confirm-owner', action='store_true', required=True,
                         help='authorize a private copy of the reviewed profile and credentials')
    prepare.add_argument('--confirm-network-loss', action='store_true',
                         help='accept that the persistent guard may leave the machine offline after a crash or reboot')
    verify.add_argument('--kit', type=Path, required=True)
    return parser.parse_args(argv)


def main(argv=None):
    try:
        args = _arguments(argv)
        if args.operation == 'prepare' and not args.confirm_network_loss:
            raise VpnError('network_loss_confirmation_required')
        if args.approval.name != 'profile.sha256' or not re.fullmatch('[a-fA-F0-9]{64}', args.service_sha256):
            raise VpnError('invalid_approval')
        args.service_sha256 = args.service_sha256.lower()
        if os.name == 'nt':
            if sys.version_info < (3, 13):
                raise VpnError('private_storage_unavailable')
            from proxy_workbench.vpn.wireguard.port_windows import _identity, _local_paths
            _identity()
            for path in vars(args).values():
                if isinstance(path, Path):
                    _local_paths(path, args.approval)
        pin = next(iter(dist._pins('windows-' + args.arch).values()))
        files = (_prepare if args.operation == 'prepare' else _verify)(args, pin)
        print(json.dumps(dict(ok=True, operation=args.operation, arch=args.arch, core=pin.version,
                              core_bytes=pin.size, core_sha256=pin.sha256,
                              checksums_sha256=_sha(files['SHA256SUMS']), installed=False, executed=False)))
        return 0
    except VpnError as error:
        code = error.code
    except (OSError, ValueError, NotImplementedError):
        code = 'kit_unavailable'
    print(json.dumps(dict(ok=False, error=code)), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
