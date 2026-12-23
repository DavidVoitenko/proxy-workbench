"""One owner-reviewed TCP service through a pinned SSH server, on local SOCKS5."""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import select
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path

from proxy_workbench.base import browser_origin, paths
from ..wireguard import nm as wireguard_nm, port as wireguard_port, schedule as wireguard_schedule
from ..exits import VpnError

_SSH = '/usr/bin/ssh'
_TICKET = re.compile(r'sp1\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})(?:\.(?P<attempts>[23]))?')
_PREFIX = b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'
_LOOPBACK = '127.0.0.1'
_ZERO = bytes(6)
# Batch status needs the identity binding, never a launch ticket.
_CHECKPOINT_ONLY = object()
# Private supervisor exits after reaping the SSH client.
_SSH_DISCONNECTED = 3
_SSH_NOT_READY = 4


def _require(test, code='invalid_arguments'):
    if not test:
        raise VpnError(code)


def _input(path, *, private):
    path = Path(path)
    _require(
        path.is_absolute()
        and path.resolve(strict=True) == path
        and not any(x in str(path) for x in ('%', '$', '\\', '"', '\n', '\r'))
        and str(path).isprintable(),
        'unsafe_path',
    )
    before = path.lstat()
    _require(
        stat.S_ISREG(before.st_mode)
        and before.st_nlink == 1
        and before.st_uid == os.getuid()
        and 0 < before.st_size <= 65536
        and (stat.S_IMODE(before.st_mode) in (0o400, 0o600) if private else not before.st_mode & 0o022),
        'private_identity_required' if private else 'unsafe_host_key',
    )
    stamp = wireguard_nm._stamp(before)
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        _require(wireguard_nm._stamp(os.fstat(fd)) == stamp, 'review_changed')
        data = stream.read(65537)
        _require(len(data) == before.st_size and wireguard_nm._stamp(os.fstat(fd)) == stamp, 'review_changed')
    return data, stamp


def _plan(args, windows=None, *, review_seed=None, connect_attempts=1):
    if windows is None:
        _require(
            sys.platform in ('darwin', 'linux')
            and os.getuid() != 0
            and os.getuid() == os.geteuid()
            and os.getgid() == os.getegid(),
            'ordinary_user_required',
        )
        if review_seed is not _CHECKPOINT_ONLY:
            _require(os.access(_SSH, os.X_OK), 'openssh_required')
    server = browser_origin.public_ipv4(args.server)
    _require(re.fullmatch('[a-z_][a-z0-9_-]{0,31}', args.user) and args.user != 'root')
    _require(
        1 <= args.ssh_port <= 65535
        and (args.port == 0 or 1024 <= args.port <= 65535)
        and 1 <= args.seconds <= 86400
    )
    ((ip, service, label),) = wireguard_port._destinations([args.allow])
    # Never resolve a supplied name at the remote server or reach private networks.
    address = browser_origin.public_ipv4(str(ip))
    _require(not (address == server and service == args.ssh_port), 'invalid_destination')
    read = windows.read if windows else _input
    identity, stamp = read(args.identity, private=True)
    public, host_stamp = read(args.server_key, private=False)
    if windows:
        public = windows.host_key(args, public)
        _require(windows.current(), 'review_changed')
    fields = public.strip().split(maxsplit=2)
    _require(
        len(fields) >= 2 and fields[0] == b'ssh-ed25519' and len(public.strip().splitlines()) == 1,
        'invalid_host_key',
    )
    try:
        key = base64.b64decode(fields[1], validate=True)
    except ValueError:
        raise VpnError('invalid_host_key') from None
    _require(key.startswith(_PREFIX) and len(key) == len(_PREFIX) + 32, 'invalid_host_key')
    _require(
        identity.startswith(b'-----BEGIN OPENSSH PRIVATE KEY-----')
        and identity.rstrip().endswith(b'-----END OPENSSH PRIVATE KEY-----'),
        'invalid_identity',
    )
    plan = {
        'fingerprint': 'SHA256:' + base64.b64encode(hashlib.sha256(key).digest()).decode().rstrip('='),
        'stamps': ((args.identity, stamp), (args.server_key, host_stamp)),
        'windows': windows,
    }
    binding = hashlib.sha256(b'workbench-ssh-review-v1\0' + identity).digest()
    # Compare a completed batch with a fresh interactive review, independent
    # of either short-lived ticket. Keep this value in the reviewing process.
    plan['checkpoint_binding'] = hmac.digest(binding, b'workbench-ssh-checkpoint-v1', 'sha256').hex()
    if review_seed is _CHECKPOINT_ONLY:
        _require(args.confirm is None)
        return plan

    now = int(time.time())
    issued, nonce = review_seed or (now, secrets.token_hex(16))
    if args.confirm is not None:
        match = _TICKET.fullmatch(args.confirm)
        _require(match and 0 <= now - int(match[1]) < 300, 'review_expired')
        issued, nonce = int(match[1]), match[2]
        # Recover the approved limit in both the worker and Unix supervisor.
        # Never trust a separate option supplied on the supervisor pipe.
        connect_attempts = int(match['attempts'] or 1)
    _require(type(connect_attempts) is int and 1 <= connect_attempts <= 3)
    values = (
        server,
        args.ssh_port,
        args.user,
        args.identity,
        stamp,
        args.server_key,
        host_stamp,
        fields[1].decode('ascii'),
        args.allow,
        args.port,
        args.seconds,
        issued,
        nonce,
    )
    if windows:
        values += ('windows-stdio',)
    if hasattr(args, 'host_review'):
        values += ('temporary-host-v1', args.host_review)
        plan['receipt_key'] = hmac.digest(binding, b'workbench-ssh-host-receipt-v1', 'sha256')
    if getattr(args, 'check_https', False):
        values += ('GET / HTTPS 200',)
    if connect_attempts > 1:
        values += ('ssh-connect-attempts', connect_attempts)
    # A confirmation binds the exact review. Keep raw key material out of
    # the confirmation and avoid using an SSH credential as a MAC key.
    signature = hmac.digest(binding, json.dumps(values, separators=(',', ':')).encode(), 'sha256').hex()
    review = f'sp1.{issued}.{nonce}.{signature}'
    if connect_attempts > 1:
        review += f'.{connect_attempts}'
    _require(args.confirm is None or hmac.compare_digest(review, args.confirm), 'review_changed')
    args.connect_attempts = connect_attempts
    plan.update(address=address, service=service, label=label, key=fields[1].decode('ascii'), review=review)
    return plan


def _same(plan):
    if plan.get('windows') and not plan['windows'].current():
        return False
    return all(wireguard_nm._stamp(Path(name).lstat()) == stamp for name, stamp in plan['stamps'])


def _command(args, plan, folder):
    name = args.server if args.ssh_port == 22 else f'[{args.server}]:{args.ssh_port}'
    hosts = folder / 'known_hosts'
    with hosts.open('x', encoding='ascii') as stream:
        stream.write(f'{name} ssh-ed25519 {plan["key"]}\n')
    return [
        _SSH, '-F', '/dev/null', '-n',
        *_ssh_options(args, args.identity, '/dev/null', hosts),
        '-L', f'{folder / "channel"}:{plan["address"]}:{plan["service"]}',
        args.server,
    ]


def _ssh_options(args, identity, global_hosts, hosts, *, session=False):
    # OpenSSH retries only the TCP dial, before host verification and login.
    # Share the usual timeout across dials, leaving room for OpenSSH's pauses
    # inside the supervisor's 15-second startup limit.
    attempts = getattr(args, 'connect_attempts', 1)
    return [
        *([] if session else ['-N']),
        '-T',
        '-a',
        '-x',
        '-o',
        'BatchMode=yes',
        '-o',
        f'ConnectTimeout={10 // attempts}',
        '-o',
        f'ConnectionAttempts={attempts}',
        '-o',
        'IdentityAgent=none',
        '-o',
        'IdentitiesOnly=yes',
        '-o',
        'StrictHostKeyChecking=yes',
        '-o',
        'HostKeyAlgorithms=ssh-ed25519',
        '-o',
        'PreferredAuthentications=publickey',
        '-o',
        'UpdateHostKeys=no',
        '-o',
        f'GlobalKnownHostsFile={global_hosts}',
        '-o',
        f'UserKnownHostsFile={hosts}',
        '-o',
        'ExitOnForwardFailure=yes',
        '-o',
        'ServerAliveInterval=10',
        '-o',
        'ServerAliveCountMax=2',
        '-i',
        identity,
        '-l',
        args.user,
        '-p',
        str(args.ssh_port),
    ]


def _supervise():
    """The CLI owns both pipes. An interrupted or killed CLI also closes the SSH session."""
    from ..wireguard.port_guard import _check_pipe

    _check_pipe(0)
    _check_pipe(1)
    raw = sys.stdin.buffer.readline(32769)
    _require(len(raw) <= 32768 and raw.endswith(b'\n'))
    args = argparse.Namespace(**json.loads(raw))
    _require(args.confirm_owner is True and isinstance(args.confirm, str))
    plan = _plan(args)
    base = '/private/tmp' if sys.platform == 'darwin' else '/tmp'
    with tempfile.TemporaryDirectory(prefix='pwb-ssh-', dir=base) as tmp:
        folder = Path(tmp)
        _require(_same(plan), 'review_changed')
        cmd = _command(args, plan, folder)
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={'HOME': tmp, 'LC_ALL': 'C'},
            close_fds=True,
            start_new_session=True,
            umask=0o077,
        )
        try:
            path = folder / 'channel'
            started = time.monotonic()
            ready = False
            while proc.poll() is None:
                if select.select([0], [], [], 0.1)[0]:
                    return 0
                _require(_same(plan), 'review_changed')
                if not ready:
                    _require(time.monotonic() - started < 15, 'ssh_timeout')
                    if path.exists():
                        info = path.lstat()
                        _require(stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid())
                        print(json.dumps({'path': str(path), 'pid': proc.pid}), flush=True)
                        ready = True
            return _SSH_DISCONNECTED if ready else _SSH_NOT_READY
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(3)


async def _authenticate(reader, writer, password, plan):
    async def take(n):
        return await reader.readexactly(n)

    version, n = await take(2)
    if version != 5 or 2 not in await take(n):
        writer.write(b'\x05\xff')
        return False
    writer.write(b'\x05\x02')
    await writer.drain()
    auth, n = await take(2)
    name = await take(n)
    supplied = await take((await take(1))[0])
    if auth != 1 or name != b'workbench' or not hmac.compare_digest(supplied, password):
        writer.write(b'\x01\x01')
        return False
    writer.write(b'\x01\x00')
    await writer.drain()
    ver, op, reserved, kind = await take(4)
    if (ver, op, reserved) != (5, 1, 0) or kind not in (1, 3):
        writer.write(b'\x05\x07\x00\x01' + _ZERO)
        return False
    if kind == 3:
        host = (await take((await take(1))[0])).lower()
        match = bool(plan['label']) and host == plan['label'].encode('ascii')
    else:
        addr = await take(4)
        match = not plan['label'] and addr == socket.inet_aton(plan['address'])
    port = struct.unpack('!H', await take(2))[0]
    if not match or port != plan['service']:
        writer.write(b'\x05\x02\x00\x01' + _ZERO)
        return False
    return True


async def _client(reader, writer, password, plan, channel, current):
    from proxy_workbench.gateway.server import pipe

    remote = None
    process = None
    try:
        async with asyncio.timeout(6):
            if not await _authenticate(reader, writer, password, plan):
                await writer.drain()
                return
            _require(current(), 'ssh_closed')
            if plan.get('windows'):
                process = await plan['windows'].connect(channel)
                other, remote = process.stdout, process.stdin
                _require(process.returncode is None and current(), 'ssh_closed')
            else:
                other, remote = await asyncio.open_unix_connection(channel['path'])
                sock = remote.get_extra_info('socket')
                _require(
                    wireguard_schedule._same_process(sock, channel['pid']) and current(),
                    'ssh_closed',
                )
            writer.write(b'\x05\x00\x00\x01' + _ZERO)
            await writer.drain()
        async with asyncio.TaskGroup() as work:
            sending = work.create_task(pipe(reader, remote, 60))
            receiving = work.create_task(pipe(other, writer, 60))
            if process:
                # An SSH failure or a departing client ends this dedicated channel.
                _, pending = await asyncio.wait((sending, receiving), return_when=asyncio.FIRST_COMPLETED)
                for task in pending:
                    task.cancel()
    except (OSError, ValueError, asyncio.IncompleteReadError, ExceptionGroup):
        pass
    finally:
        try:
            if remote:
                remote.close()
            writer.close()
        finally:
            if process:
                await plan['windows'].finish(process)


async def _server(accept, port):
    if not hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
        return await asyncio.start_server(accept, _LOOPBACK, port, limit=16384, reuse_address=False)
    # On Windows another process using SO_REUSEADDR could otherwise bind
    # over this listener and receive the internal check's SOCKS credentials.
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((_LOOPBACK, port))
        return await asyncio.start_server(accept, sock=sock, limit=16384)
    except BaseException:
        sock.close()
        raise


async def _listen(args, plan, password, supervisor, channel, stop, alive):
    tasks = set()
    end = wall = 0

    def healthy():
        if windows := plan.get('windows'):
            _require(not windows.failed, 'cleanup_unconfirmed')
            return True
        return supervisor.poll() is None

    def accept(reader, writer):
        if len(tasks) >= 16 or stop:
            writer.close()
            return
        task = asyncio.create_task(_client(reader, writer, password, plan, channel, current))
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    def current():
        return (not stop and time.monotonic() < end and time.time() < wall and alive()
                and healthy() and server.is_serving() and _same(plan))

    checks = plan.get('checks')
    once = getattr(args, 'check_https', False)
    measurement = None
    server = await _server(accept, args.port)
    try:
        _require(alive() and healthy() and _same(plan) and not stop, 'ssh_closed')
        print(
            json.dumps(
                {
                    'state': 'listening',
                    'host': _LOOPBACK,
                    'port': server.sockets[0].getsockname()[1],
                    'username': 'workbench',
                    'seconds': args.seconds,
                    'delivery': 'unverified',
                }
            ),
            flush=True,
        )
        end, wall = time.monotonic() + args.seconds, time.time() + args.seconds
        while not stop and time.monotonic() < end and time.time() < wall and alive():
            _require(healthy() and _same(plan), 'ssh_closed')
            if measurement is not None and measurement.done():
                result = measurement.result()
                measurement = None
                _require(current(), 'ssh_closed')
                print(json.dumps({'state': 'https', 'check': result}), flush=True)
            if measurement is None and (once or (checks and checks.is_set())):
                from .port_check import measure

                once = False
                if checks:
                    checks.clear()
                port = server.sockets[0].getsockname()[1]
                _require(current(), 'ssh_closed')
                measurement = asyncio.create_task(measure(plan, port, password, current))
            await asyncio.sleep(0.2)
    finally:
        # Cancel the internal client before releasing its bound port.
        if measurement is not None:
            measurement.cancel()
            await asyncio.gather(measurement, return_exceptions=True)
        server.close()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await server.wait_closed()


def _start(args, plan, *, alive=None, password=None):
    from ..wireguard.port_runtime import launcher_alive

    if alive is None:
        alive = launcher_alive()
    if password is None:
        password = wireguard_port._password(args.password_stdin)
    _require(wireguard_port._PASSWORD.fullmatch(password), 'invalid_password')
    password = password.encode('ascii')
    _require(_same(plan) and alive(), 'review_changed')
    with wireguard_port._signals() as stop:
        if windows := plan.get('windows'):
            channel = windows.prepare(args, plan, _ssh_options)
            asyncio.run(_listen(args, plan, password, None, channel, stop, alive))
            _require(not windows.failed, 'cleanup_unconfirmed')
        else:
            _start_unix(args, plan, password, stop, alive)
    print(json.dumps({'state': 'closed'}), flush=True)


def _start_unix(args, plan, password, stop, alive):
    cmd = paths.worker_command('ssh-port', '--supervise')
    env = {k: os.environ[k] for k in ('APPDIR', 'TMPDIR', 'HOME') if k in os.environ}
    if paths.FROZEN:
        env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    proc = subprocess.Popen(
        cmd,
        cwd=paths.PACKAGE.parent,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        close_fds=True,
        start_new_session=True,
        umask=0o077,
    )
    try:
        proc.stdin.write(json.dumps(vars(args)).encode('ascii') + b'\n')
        proc.stdin.flush()
        # A batch deadline or a departing owner can interrupt SSH startup.
        deadline = time.monotonic() + 23
        while not select.select([proc.stdout], [], [], 0.2)[0]:
            if stop or not alive():
                return
            _require(time.monotonic() < deadline, 'ssh_timeout')
        raw = proc.stdout.readline(1024)
        if raw:
            channel = json.loads(raw)
            asyncio.run(_listen(args, plan, password, proc, channel, stop, alive))
    except VpnError as exc:
        # Desktop can report a closed port and keep the saved rows visible
        # only after the listener unwound and the supervisor confirmed cleanup.
        # An unexplained worker exit must still fail closed. CLI reports loss.
        if (exc.code != 'ssh_closed' or plan.get('checks') is None
                or proc.poll() != _SSH_DISCONNECTED):
            raise
        return
    finally:
        with suppress(OSError):
            proc.stdin.close()
        proc.stdout.close()
        try:
            status = proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=3)
            raise VpnError('cleanup_unconfirmed') from None
    if not raw:
        # Only this explicit supervisor exit proves startup failed with a
        # reaped client. The worker can signal closure without a listener.
        if status == _SSH_NOT_READY and plan.get('checks') is not None:
            return
        raise VpnError('ssh_unavailable')
    if status and not stop:
        raise VpnError('ssh_unavailable')


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise VpnError('invalid_arguments')


def _parser():
    parser = _Parser(prog='proxy-workbench ssh-port', allow_abbrev=False, description=__doc__,
                     epilog='See ssh-port check-saved --help for saved profiles or ssh-port estimate --help '
                            'for offline VPS costs or ssh-port host --help to start a temporary private server.')
    parser.add_argument('--server', required=True, metavar='IPV4')
    parser.add_argument('--ssh-port', type=int, default=22)
    parser.add_argument('--user', required=True)
    parser.add_argument('--server-key', required=True, metavar='HOST_ED25519_PUB',
                        help='One Ed25519 host key (single known_hosts entry on Windows).')
    parser.add_argument('--identity', required=True, metavar='PRIVATE_KEY')
    parser.add_argument('--allow', required=True, metavar='[HOST=]IPV4:PORT')
    parser.add_argument('--check-https', action='store_true',
                        help='After confirmation, check HTTPS GET / once through this port (expect 200).')
    parser.add_argument('--seconds', type=int, default=600)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--confirm-owner', action='store_true')
    parser.add_argument('--confirm', metavar='REVIEW')
    parser.add_argument('--password-stdin', action='store_true')
    return parser


def _run(args, windows=None):
    plan = _plan(args, windows)
    if args.confirm is None:
        _require(not args.password_stdin)
        print(
            json.dumps(
                {
                    'state': 'preview',
                    'host_fingerprint': plan['fingerprint'],
                    'port': args.port,
                    'seconds': args.seconds,
                    'confirm': plan['review'],
                    'system_routes': False,
                    **({'check_https': 'GET / HTTPS 200'} if args.check_https else {}),
                }
            )
        )
    else:
        _require(args.confirm_owner, 'owner_confirmation_required')
        _start(args, plan)
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if argv == ['--supervise'] and sys.platform != 'win32':
            return _supervise()
        if argv[:1] == ['host']:
            from . import host as ssh_host
            return ssh_host.run(argv[1:])
        if argv[:1] == ['estimate']:
            from .port_cost import run

            return run(argv[1:])
        if argv[:1] == ['check-saved']:
            from .port_batch import run

            return run(argv[1:])
        args = _parser().parse_args(argv)
        if sys.platform == 'win32':
            from .port_windows import session

            with session() as windows:
                return _run(args, windows)
        return _run(args)
    except VpnError as exc:
        code = exc.code
    except (
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        RecursionError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
    ):
        code = 'unavailable'
    print(json.dumps({'code': code}), file=sys.stderr)
    return 2
