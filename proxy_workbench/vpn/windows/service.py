"""Private handoff and non-elevated controls for one manually installed Windows TUN service."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes as c
import hashlib
import hmac
import json
import ntpath
from pathlib import Path
import re
import secrets
import sys
import threading
import time
import uuid

from ..devices import bundle as device_bundle
from .. import distribution as vpn_distribution
from ..clients import profile_review as vpn_profile_review
from ..exits import VpnError
from ..wake import NETWORK_HOLDS


_NAME = 'ProxyWorkbenchTunnel'
_PROGRAM_FILES = uuid.UUID('905e63b6-c1bf-494e-b29c-65b732d3d21a')
_SYSTEM32 = 0x800
_QUERY = 0x01 | 0x04  # SERVICE_QUERY_CONFIG | SERVICE_QUERY_STATUS
_RIGHTS = {'status':0, 'start':0x10, 'stop':0x20}
_STATE = {1:'stopped', 2:'transition', 3:'transition', 4:'active'}
HOST_ARCH = {'amd64': 'amd64', 'arm64': 'arm64', 'amd64-compatible': 'amd64'}


def approval_bytes(digest, pin):
    """Keep the original single-line approvals exclusive to the standard builds."""
    receipt = digest + '\n'
    if pin.target == 'windows-amd64-compatible':
        receipt += f'pwb-core-v1 {pin.target} {pin.size} {pin.sha256}\n'
    return receipt.encode('ascii')


def prepare(profile, output, arch, *, confirm_owner=False, confirm_ipv6=False, confirm=None):
    """Approve an exported Windows profile and the selected pinned core."""
    if confirm_owner is not True:
        raise VpnError('confirmation_required')
    if type(arch) is not str or arch not in HOST_ARCH:
        raise VpnError('invalid_target')
    if sys.platform == 'win32':
        from ..wireguard.port_windows import _identity, _local_paths
        _identity()
        _local_paths(output, profile)
    dest, parent = device_bundle._destination(output)
    raw = device_bundle._read(profile, 65536)
    exit_, _ = vpn_profile_review.approved_default(raw, target='windows', ipv6_tcp=confirm_ipv6)
    for text in (exit_.entry.username, exit_.entry.password):
        if text and ('\u2028' in text or '\u2029' in text):
            raise VpnError('unsupported_credentials')
    pin = next(iter(vpn_distribution._pins('windows-' + arch).values()))
    digest = hashlib.sha256(raw).hexdigest()
    info = dict(service=_NAME, arch=arch, core=pin.version, core_sha256=pin.sha256, core_bytes=pin.size,
                profile_sha256=digest, contains_credentials=exit_.entry.password is not None,
                persistent_guard_required=True, network_loss_possible=True,
                installed=False, applied=False, protection_verified=False)
    if confirm_ipv6:
        info.update(ipv6_tcp='via_approved_https', direct_ipv6=False, udp='blocked_except_intercepted_dns')
    scope = ['windows-tun-handoff-v1',info,str(Path(profile).absolute()),str(dest),parent.st_dev,parent.st_ino]
    token = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    if confirm is None:
        return dict(info, written=False, confirmation=token)
    if type(confirm) is not str or not confirm.isascii() or not hmac.compare_digest(token, confirm):
        raise VpnError('plan_changed')

    def check():
        if not hmac.compare_digest(device_bundle._read(profile, 65536), raw):
            raise VpnError('plan_changed')

    device_bundle._publish(dest, parent, {'profile.sha256':approval_bytes(digest, pin)}, check)
    return dict(info, written=True)


_DWORD = c.c_uint32
_PTR = c.c_void_p


class _Config(c.Structure):
    _fields_ = [('kind',_DWORD),('start',_DWORD),('error',_DWORD),('path',c.c_wchar_p),
                ('group',c.c_wchar_p),('tag',_DWORD),('requires',_PTR),('account',c.c_wchar_p),
                ('display',c.c_wchar_p)]


class _Status(c.Structure):
    _fields_ = [(name,_DWORD) for name in ('kind','state','accepted','error','specific','checkpoint',
                                            'hint','pid','flags')]


def _service_path():
    # Use the same Windows known folder as the native service. Never
    # expand a directory supplied in the environment or by the browser.
    shell = c.WinDLL('shell32.dll', winmode=_SYSTEM32)
    ole = c.WinDLL('ole32.dll', winmode=_SYSTEM32)
    lookup = shell.SHGetKnownFolderPath
    lookup.argtypes, lookup.restype = [_PTR,_DWORD,_PTR,c.POINTER(_PTR)], c.c_int32
    free = ole.CoTaskMemFree
    free.argtypes, free.restype = [_PTR], None
    folder = _PTR()
    guid = (c.c_uint8 * 16).from_buffer_copy(_PROGRAM_FILES.bytes_le)
    if lookup(c.byref(guid), 0, None, c.byref(folder)) or not folder:
        raise VpnError('unavailable')
    try:
        root = c.wstring_at(folder)
    finally:
        free(folder)
    if not re.fullmatch(r'[A-Za-z]:\\[^"\r\n]+',root):
        raise VpnError('unavailable')
    return '"' + ntpath.join(root,_NAME,'service.exe') + '"'


def _bind():
    api = c.WinDLL('advapi32.dll', winmode=_SYSTEM32)
    for name, result, args in (
        ('OpenSCManagerW', _PTR, [c.c_wchar_p,c.c_wchar_p,_DWORD]),
        ('OpenServiceW', _PTR, [_PTR,c.c_wchar_p,_DWORD]),
        ('QueryServiceConfigW', c.c_int, [_PTR,_PTR,_DWORD,c.POINTER(_DWORD)]),
        ('QueryServiceStatusEx', c.c_int, [_PTR,_DWORD,_PTR,_DWORD,c.POINTER(_DWORD)]),
        ('StartServiceW', c.c_int, [_PTR,_DWORD,_PTR]),
        ('ControlService', c.c_int, [_PTR,_DWORD,_PTR]),
        ('CloseServiceHandle', c.c_int, [_PTR])):
        func = getattr(api,name)
        func.argtypes, func.restype = args,result
    return api


@contextmanager
def _service(action):
    if (sys.platform != 'win32' or c.sizeof(_PTR) != 8 or sys.version_info < (3,13)
            or action not in _RIGHTS):
        raise VpnError('unsupported_platform')
    from ..wireguard.port_windows import _identity
    _identity()
    api = _bind()
    manager = api.OpenSCManagerW(None,None,1)
    if not manager:
        raise VpnError('unavailable')
    try:
        handle = api.OpenServiceW(manager,_NAME,_QUERY | _RIGHTS[action])
        if not handle:
            raise VpnError('unavailable')
        try:
            yield api, handle
        finally:
            api.CloseServiceHandle(handle)
    finally:
        api.CloseServiceHandle(manager)


def _observe(api, handle):
    buf, needed = c.create_string_buffer(8192), _DWORD()
    if not api.QueryServiceConfigW(handle, buf, len(buf), c.byref(needed)):
        raise VpnError('unavailable')
    config = _Config.from_buffer(buf)
    if (config.kind != 0x10 or config.start != 3 or config.account != 'LocalSystem'
            or config.path != _service_path()):
        raise VpnError('untrusted_installation')
    state = _Status()
    if (not api.QueryServiceStatusEx(handle, 0, c.byref(state), c.sizeof(state), c.byref(needed))
            or state.kind != config.kind or state.state not in _STATE):
        raise VpnError('unavailable')
    if (state.state == 4 and state.pid <= 1) or (state.state == 1 and state.pid):
        raise VpnError('unavailable')
    return (_STATE[state.state],state.pid,state.accepted,state.error,state.specific,config.path)


def _request(api, handle, action, *, resume=False):
    if action == 'start' and resume:
        # A fixed SCM argument, never a profile, path or browser-supplied string.
        args = (c.c_wchar_p * 1)('--resume-guard')
        ok = api.StartServiceW(handle, 1, args)
    elif action == 'start':
        ok = api.StartServiceW(handle, 0, None)
    elif action == 'stop':
        ok = api.ControlService(handle, 1, c.byref(_Status()))
    else:
        raise VpnError('invalid_request')
    if not ok:
        raise VpnError('unavailable')


class Panel:
    """Grant a single local decision for one observed service state."""

    def __init__(self):
        self.lock = threading.Lock()
        self.pending = None

    def execute(self, host, preview, body):
        with self.lock:
            review, self.pending = self.pending, None
            action = body.get('action')
            if type(action) is not str or action not in _RIGHTS:
                raise VpnError('invalid_request')
            if action == 'status':
                if set(body) != {'action'}:
                    raise VpnError('invalid_request')
            elif (set(body) != {'action','confirm','token'} or body['confirm'] is not True
                    or type(body['token']) is not str or not body['token'].isascii() or not review
                    or not secrets.compare_digest(review[0], body['token']) or action not in review[2]
                    or time.monotonic() >= review[1]):
                raise VpnError('preview_expired')
            if host._quitting or preview.closed:
                raise VpnError('unavailable')
            delivery = preview.delivery.state()
            with _service(action) as (api, handle):
                observed = _observe(api, handle)
                state, _, accepts, error, specific, _ = observed
                choices = []
                if state == 'active' and accepts & 1:
                    choices.append('stop')
                # The native supervisor can exhaust retries only after guard
                # installation. Like a process crash, this can leave Windows
                # offline. Only the service may authenticate the saved guard.
                crashed = error == 1067 and specific == 0
                exhausted = error == 1066 and specific in (5, 6, 10)
                resume = (state == 'stopped' and (crashed or exhausted)
                          and delivery['network_online'] is False
                          and delivery['network_state'] in ('network_limited', 'offline'))
                normal = delivery['network_online'] is not False and delivery['network_state'] not in NETWORK_HOLDS
                if state == 'stopped' and not delivery['sleeping'] and (resume or normal):
                    choices.append('start')
                # Connectivity can change without rotating the delivery revision.
                binding = observed, delivery
                if host._quitting or preview.closed or not preview.delivery.matches_revision(delivery['revision']):
                    raise VpnError('preview_expired')
                if action == 'status':
                    token = secrets.token_hex(32)
                    now = time.monotonic()
                    # Compare only adjacent reads. Never send process identity, the
                    # service path or Desktop network details to the browser.
                    unchanged = (review is not None and now < review[1] and review[3] == binding
                                 and preview.delivery.state() == delivery)
                    self.pending = (token, now+60, tuple(choices), binding)
                    # SCM reports ERROR_SERVICE_SPECIFIC_ERROR for the service's own codes.
                    code = specific if state == 'stopped' and error == 1066 and 1 <= specific <= 10 else None
                    return dict(state=state, actions=choices, token=token, protection_verified=False,
                                unchanged=unchanged, resume=resume, crashed=state == 'stopped' and crashed,
                                service_code=code, failed=state=='stopped' and bool(error or specific))
                if (review[3] != binding or time.monotonic() >= review[1] or action not in choices
                        or _observe(api, handle) != observed or preview.delivery.state() != delivery
                        or not preview.delivery.matches_revision(delivery['revision'])
                        or host._quitting or preview.closed or time.monotonic() >= review[1]):
                    raise VpnError('preview_expired')
                _request(api, handle, action, resume=resume)
                return dict(queued=action)


def handler(app, payload):
    try:
        return app._windows_tun_panel.execute(app._desktop_host, app.vpn_preview, payload)
    except (OSError, c.ArgumentError, UnicodeError, AttributeError, OverflowError):
        raise VpnError('unavailable') from None
