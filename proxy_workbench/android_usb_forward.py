"""One temporary, transport-pinned ADB forward for the Android USB check."""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import re
import tempfile

from . import mobile_install, offline_kit, vpn_distribution as files
from .vpn_exits import VpnError


def validate(adb, serial, confirmed):
    if not confirmed:
        raise VpnError('confirmation_required')
    if (not serial or not mobile_install._SERIAL.fullmatch(serial)
            or serial.startswith('emulator-') or '_adb-tls-' in serial):
        raise VpnError('invalid_usb_serial')
    if not adb or not adb.is_absolute() or adb.name != ('adb.exe' if os.name == 'nt' else 'adb'):
        raise VpnError('invalid_tool_location')


def _device(tools, serial, expected=None):
    # Unlike APK installation, this operation needs no Android shell access.
    lines = tools.run('adb', 'devices', '-l').splitlines()
    if not lines or lines[0] != 'List of devices attached':
        raise VpnError('unexpected_device_list')
    rows = [line.split() for line in lines[1:] if line.strip()]
    matches = [row for row in rows if row[0] == serial]
    if len(matches) != 1:
        raise VpnError('device_missing_or_ambiguous')
    row = matches[0]
    if len(row) < 3 or row[1] != 'device':
        raise VpnError('device_not_authorized_or_offline')
    ids = [field for field in row if field.startswith('transport_id:')]
    if (len(ids) != 1 or not re.fullmatch('transport_id:[1-9][0-9]{0,18}', ids[0])
            or sum(other.count(ids[0]) for other in rows) != 1):
        raise VpnError('ambiguous_transport')
    transport = ids[0].split(':')[1]
    if expected is not None and transport != expected[0]:
        raise VpnError('device_changed')
    usb = tools.target(transport, 'get-devpath')
    if not re.fullmatch(r'usb:[A-Za-z0-9./:_-]{1,180}', usb):
        raise VpnError('physical_usb_required')
    if (expected is not None and usb != expected[1]) or tools.target(transport, 'get-serialno') != serial:
        raise VpnError('device_changed')
    return transport, usb


def _forwards(tools):
    # The desktop TCP namespace is shared by all transports. Never filter
    # out another serial before checking who currently owns the local port.
    ports = {}
    for line in tools.run('adb', 'forward', '--list').splitlines():
        fields = line.split(None, 2)
        if len(fields) != 3:
            raise VpnError('unexpected_forward_list')
        serial, local, remote = fields
        if local.startswith('tcp:'):
            if not re.fullmatch('tcp:[1-9][0-9]{0,4}', local) or local in ports:
                raise VpnError('unexpected_forward_list')
            ports[local] = serial, remote
    return ports


def _verify(tools, device, local, owner):
    _device(tools, owner[0], device)
    if _forwards(tools).get(local) != owner:
        raise VpnError('usb_forward_changed')


@contextmanager
def temporary(args):
    with offline_kit._errors('android_tools_unavailable'), tempfile.TemporaryDirectory(prefix='pwb-usb-') as tmp:
        adb = files._local(args.adb)
        files._safe(adb.lstat(), private=False)
        if not os.access(adb, os.X_OK):
            raise VpnError('android_tools_unavailable')
        # Reuse the isolated runner and local server protocol check. No
        # inherited server address, password pipe, vendor keys or serial.
        tools = mobile_install._Tools(Path(tmp).resolve(), {'adb': adb})
        device = _device(tools, args.serial)
        before = _forwards(tools)
        owner = args.serial, f'tcp:{args.phone_port}'
        try:
            value = tools.target(device[0], 'forward', '--no-rebind', 'tcp:0', owner[1])
        except (OSError, VpnError):
            # A timed-out client might have allocated a port. Never infer it
            # from a table diff, which could belong to a concurrent client.
            raise VpnError('usb_forward_unconfirmed') from None
        local = f'tcp:{value}'
        if not re.fullmatch('[1-9][0-9]{3,4}', value) or not 1024 <= int(value) <= 65535 or local in before:
            raise VpnError('usb_forward_unconfirmed')
        # Never remove a forward for which ownership was not established.
        try:
            _verify(tools, device, local, owner)
        except (OSError, VpnError) as exc:
            if isinstance(exc, VpnError) and exc.code in ('device_changed', 'usb_forward_changed'):
                raise
            raise VpnError('usb_forward_unconfirmed') from None
        try:
            yield int(value)
        finally:
            try:
                _verify(tools, device, local, owner)
                tools.target(device[0], 'forward', '--remove', local)
                if local in _forwards(tools):
                    raise VpnError('usb_forward_cleanup_unconfirmed')
            except (OSError, VpnError):
                raise VpnError('usb_forward_cleanup_unconfirmed') from None
