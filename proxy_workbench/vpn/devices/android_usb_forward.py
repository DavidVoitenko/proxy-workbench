"""One temporary, transport-pinned ADB forward for the Android USB check."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from . import mobile_install
from proxy_workbench.delivery import offline_kit
from proxy_workbench.base import paths
from .. import distribution as files
from ..exits import VpnError

WINDOWS = os.name == 'nt'


def validate(adb, serial, confirmed):
    if not confirmed:
        raise VpnError('confirmation_required')
    if (not serial or not mobile_install._SERIAL.fullmatch(serial)
            or serial.startswith('emulator-') or '_adb-tls-' in serial):
        raise VpnError('invalid_usb_serial')
    if not adb or not adb.is_absolute() or adb.name != ('adb.exe' if WINDOWS else 'adb'):
        raise VpnError('invalid_tool_location')


def verify_adb(path, digest, output=None):
    """Check the selected local executable, optionally copying the exact verified bytes."""
    from proxy_workbench.delivery.offline_delivery import _file_stamp
    from ..lab_inputs import _local_volume

    try:
        if (sys.platform not in ('darwin', 'linux') or not os.getuid() or os.getuid() != os.geteuid()
                or not path.is_absolute() or path.name != 'adb' or not str(path).isprintable()
                or not re.fullmatch('[a-f0-9]{64}', digest)):
            raise ValueError
        with files._read(files._local(path), private=False) as (source, info):
            if (info.st_uid not in (0, os.geteuid()) or info.st_mode & 0o6022
                    or not 0 < info.st_size <= 128 << 20 or not os.access(path, os.X_OK)
                    or not _local_volume(source.fileno())):
                raise ValueError
            files._verify(source, info.st_size, digest, 'android_tools_changed', output)
            return _file_stamp(info)
    except (OSError, ValueError, TypeError, AttributeError):
        raise VpnError('android_tools_changed') from None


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
def _tools(args):
    if WINDOWS and getattr(args, 'adb_sha256', None) is not None:
        from .android_usb_windows import staged
        with staged(args) as (work, adb):
            yield mobile_install._Tools(work, {'adb': adb})
        return
    with tempfile.TemporaryDirectory(prefix='pwb-usb-') as tmp:
        adb = files._local(args.adb)
        files._safe(adb.lstat(), private=False)
        if not os.access(adb, os.X_OK):
            raise VpnError('android_tools_unavailable')
        if getattr(args, 'adb_sha256', None) is not None:
            # Never exec by looking up the reviewed source path again. The
            # private copy also keeps cleanup independent of later updates.
            from ..lab_inputs import _directory
            directory = files._local(Path(tmp).resolve())
            with ExitStack() as stack:
                folder = _directory(directory, stack)
                fd = os.open('adb', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o500, dir_fd=folder)
                with os.fdopen(fd, 'wb') as output:
                    verify_adb(adb, args.adb_sha256, output)
            adb = directory / 'adb'
        # Reuse the isolated runner and local server protocol check. No
        # inherited server address, password pipe, vendor keys or serial.
        yield mobile_install._Tools(Path(tmp).resolve(), {'adb': adb})


@contextmanager
def _owned(args):
    with offline_kit._errors('android_tools_unavailable'), _tools(args) as tools:
        device = _device(tools, args.serial)
        before = _forwards(tools)
        owner = args.serial, f'tcp:{args.phone_port}'
        if WINDOWS and getattr(args, 'adb_sha256', None) is not None:
            from .android_usb_approval import check_expiry
            check_expiry(args.wall, args.mono)
        try:
            value = tools.target(device[0], 'forward', '--no-rebind', 'tcp:0', owner[1])
        except (OSError, VpnError):
            # A timed-out client might have allocated a port. Never infer it
            # from a table diff, which could belong to a concurrent client.
            raise VpnError('usb_forward_unconfirmed') from None
        local = f'tcp:{value}'
        if (not re.fullmatch('[1-9][0-9]{3,4}', value) or not 1024 <= int(value) <= 65535
                or value == '5037' or local in before):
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


def worker(argv):
    """Own the ADB allocation until the caller closes its private pipe, even on a crash."""
    if argv == ['--desktop-once']:
        if not all(stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in (0, 1)):
            return 2
        try:
            raw = sys.stdin.buffer.readline(16384)
            request = json.loads(raw)
            if type(request) is not list or len(request) != (9 if WINDOWS else 4):
                return 2
            path, serial, port, digest = request[:4]
            if (not raw.endswith(b'\n') or type(path) is not str or type(serial) is not str
                    or type(port) is not int or not 1024 <= port <= 65535
                    or type(digest) is not str or not re.fullmatch('[a-f0-9]{64}', digest)):
                return 2
            args = SimpleNamespace(adb=Path(path), serial=serial, phone_port=port, adb_sha256=digest)
            if WINDOWS:
                api, usb, args.stamp, args.wall, args.mono = request[4:]
                if (type(args.wall) is not int or type(args.mono) is not int or type(args.stamp) is not list
                        or not all(type(pin) is str and re.fullmatch('[a-f0-9]{64}', pin) for pin in (api, usb))):
                    return 2
                args.dlls = (api, usb)
        except (ValueError, TypeError, RecursionError):
            return 2
    else:
        if len(argv) != 4 or argv[0] != '--confirm-forward' or not re.fullmatch('[1-9][0-9]{3,4}', argv[3]):
            return 2
        args = SimpleNamespace(adb=Path(argv[1]), serial=argv[2], phone_port=int(argv[3]))
        if (not 1024 <= args.phone_port <= 65535
                or not all(stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in (0, 1))
                or sys.stdin.buffer.read(1) != b'F'):
            return 2
    announced = False
    try:
        validate(args.adb, args.serial, True)
        if WINDOWS and argv == ['--desktop-once']:
            from .android_usb_approval import check_expiry
            check_expiry(args.wall, args.mono)
        with _owned(args) as port:
            sys.stdout.buffer.write(f'{port}\n'.encode('ascii'))
            sys.stdout.buffer.flush()
            announced = True
            sys.stdin.buffer.read(1)
    except VpnError as exc:
        if not announced:
            sys.stdout.buffer.write(f'{exc.code}\n'.encode('ascii'))
            sys.stdout.buffer.flush()
        return 3
    return 0


@contextmanager
def temporary(args):
    # ADB forwards belong to the server, not the process that requested them.
    # A separate owner can verify and remove its mapping on EOF, including
    # SIGKILL during creation. It receives no password, hostname or service IP.
    validate(args.adb, args.serial, args.confirm_forward)
    options = (dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
               if WINDOWS else dict(start_new_session=True))
    if paths.FROZEN:
        command = [sys.executable, '--android-usb-guard']
        options['env'] = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
        directory = Path(sys.executable).parent
    else:
        command = [sys.executable, '-B', '-m', 'proxy_workbench.android_usb_forward']
        directory = paths.PACKAGE.parent
    if getattr(args, 'adb_sha256', None) is not None:
        command.append('--desktop-once')
        fields = [str(args.adb), args.serial, args.phone_port, args.adb_sha256]
        if WINDOWS:
            fields.extend([*args.dlls, args.stamp, args.wall, args.mono])
        request = json.dumps(fields).encode('ascii') + b'\n'
    else:
        command.extend(['--confirm-forward', str(args.adb), args.serial, str(args.phone_port)])
        request = b'F'
    try:
        child = subprocess.Popen(command, cwd=directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, close_fds=True, bufsize=0, **options)
    except OSError:
        raise VpnError('android_tools_unavailable') from None
    with child:
        try:
            if child.stdin.write(request) != len(request):
                raise VpnError('usb_forward_unconfirmed')
            answer = child.stdout.readline(96)
        except OSError:
            raise VpnError('usb_forward_unconfirmed') from None
        if re.fullmatch(rb'[a-z][a-z0-9_]{1,80}\n', answer):
            raise VpnError(answer[:-1].decode('ascii'))
        if (not re.fullmatch(rb'[1-9][0-9]{3,4}\n', answer) or not 1024 <= int(answer) <= 65535
                or child.poll() is not None):
            raise VpnError('usb_forward_unconfirmed')
        try:
            yield int(answer)
        finally:
            child.stdin.close()
            if child.wait() != 0:
                raise VpnError('usb_forward_cleanup_unconfirmed')


if __name__ == '__main__':
    raise SystemExit(worker(sys.argv[1:]))
