"""Read-only companion to Test-WindowsTunnel.ps1. Never run a kit executable."""
from __future__ import annotations

import ctypes
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import struct
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
if __name__ == '__main__':
    # Called with -I -B. Only import code from the trusted checkout and environment.
    sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]

import prepare_windows_tunnel as kit
from proxy_workbench import vpn_windows_service as service, vpn_windows_status as ip
from proxy_workbench import wireguard_port_windows as local
from proxy_workbench.vpn_exits import VpnError


# Offset, signed image length (including certificate table), SHA-256 in the
# pinned v1.19.35 cores. The x64 image also contains nested ARM64 PEs.
# Review each slice again on pin changes. Never search for or load a sidecar.
_WINTUN = {
    'amd64': (52927616, 427552, 'e5da8447dc2c320edc0fc52fa01885c103de8c118481f683643cacc3220dafce'),
    'amd64-compatible': (52983936, 427552, 'e5da8447dc2c320edc0fc52fa01885c103de8c118481f683643cacc3220dafce'),
    'arm64': (48352608, 222488, 'f7ba89005544be9d85231a9e0d5f23b2d15b3311667e2dad0debd344918a3f80'),
}


def _wintun(core, arch):
    start, length, digest = _WINTUN[arch]
    dll = core[start:start + length]
    if len(dll) != length or hashlib.sha256(dll).hexdigest() != digest:
        raise VpnError('wintun_mismatch')
    pe, = struct.unpack_from('<I', dll, 60)
    signature, machine, flags, magic = struct.unpack_from('<4sH16xHH', dll, pe)
    if (dll[:2] != b'MZ' or signature != b'PE\0\0' or machine != kit._MACHINES[arch]
            or flags & 0x2002 != 0x2002 or magic != 0x20B or b'wintun.dll\0' not in dll
            or b'WintunCreateAdapter\0' not in dll or b'WintunStartSession\0' not in dll):
        raise VpnError('invalid_wintun_image')


def _verify(arch, folder, approval, service_hash, listing_hash, *, confirm_ipv6=False):
    if (approval.name != 'profile.sha256' or not re.fullmatch('[a-fA-F0-9]{64}', service_hash)
            or not re.fullmatch('[a-fA-F0-9]{64}', listing_hash)):
        raise VpnError('invalid_approval')
    args = SimpleNamespace(arch=arch, kit=folder, approval=approval, service_sha256=service_hash.lower(),
                           confirm_ipv6=confirm_ipv6)
    pin = next(iter(kit.dist._pins('windows-' + arch).values()))
    try:
        files = kit._verify(args, pin)
    except VpnError as error:
        # The shared bounded reader uses this code even for oversized EXEs.
        if error.code == 'invalid_profile_size':
            raise VpnError('invalid_kit_file_size') from None
        raise
    if hashlib.sha256(files['SHA256SUMS']).hexdigest() != listing_hash.lower():
        raise VpnError('checksums_mismatch')
    _wintun(files['mihomo.exe'], arch)
    # _verify returned the same bytes it validated as a canonical Windows profile.
    return ipaddress.IPv4Address(json.loads(files['profile.json'])['proxies'][0]['server'])


def _registration():
    # Enumeration can omit inaccessible services. Require explicit not-found.
    api = service._bind()
    manager = api.OpenSCManagerW(None, None, 1)  # SC_MANAGER_CONNECT
    if not manager:
        raise VpnError('service_query_failed')
    try:
        handle = api.OpenServiceW(manager, service._NAME, 4)  # SERVICE_QUERY_STATUS
        if handle:
            api.CloseServiceHandle(handle)
            raise VpnError('service_exists')
        if ctypes.GetLastError() != 1060:  # ERROR_SERVICE_DOES_NOT_EXIST
            raise VpnError('service_query_failed')
    finally:
        api.CloseServiceHandle(manager)


def _network(proxy):
    adapters, best = ip._api()
    before = ip._adapter(adapters)
    if before.state in ('up', 'inactive'):
        raise VpnError('adapter_exists')
    if before.state != 'missing':
        raise VpnError('adapter_query_failed')
    # Sample only. The native service performs the full metric/tie check.
    first = ip._route(best, proxy), ip._route(best, ip._V4)
    second = ip._route(best, proxy), ip._route(best, ip._V4)
    if first != second or ip._adapter(adapters) != before:
        raise VpnError('network_changed')
    if 'unknown' in first:
        raise VpnError('route_query_failed')
    if 'no_route' in first:
        raise VpnError('missing_ipv4_route')
    if first[0] != first[1]:
        raise VpnError('conflicting_ipv4_routes')


def check(arch, folder, approval, service_hash, listing_hash, *, confirm_ipv6=False):
    if sys.platform != 'win32' or sys.version_info < (3, 13) or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise VpnError('windows_python_required')
    local._identity()
    native = kit.dist._windows_machine()
    if not native:
        raise VpnError('unsupported_windows_arch')
    if native != service.HOST_ARCH.get(arch):
        raise VpnError('windows_arch_mismatch')
    local._local_paths(folder, approval)
    proxy = _verify(arch, folder, approval, service_hash, listing_hash, confirm_ipv6=confirm_ipv6)
    _registration()
    _network(proxy)


def main(argv):
    try:
        confirm_ipv6 = len(argv) == 6 and argv[-1] == '--confirm-ipv6'
        arch, folder, approval, service_hash, listing_hash = argv[:-1] if confirm_ipv6 else argv
        check(arch, Path(folder), Path(approval), service_hash, listing_hash, confirm_ipv6=confirm_ipv6)
    except VpnError as error:
        print(error.code)
        return 2
    except (OSError, ValueError, TypeError, AttributeError, ctypes.ArgumentError, OverflowError):
        print('preflight_unavailable')
        return 2
    print('verified')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
