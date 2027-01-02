"""Install the personal server on Debian or Ubuntu over system OpenSSH.

`preview` reads the server and lists every change. `install` needs the digest
of that list, keeps a copy of the previous files, asks the core to check the
new configuration, and puts the old files back if the service does not start.

The remote command is one fixed line. The program, keys and configuration
travel on standard input, so no process list on either side shows them.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
from contextlib import suppress
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from proxy_workbench.vpn.ssh import port as ssh_port
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.exits import VpnError
from . import server
from ..nodes.model import UnblockError, host as _host, port as _port


_CODE = re.compile('[a-z][a-z0-9_]{0,39}')
_UPLOAD = 256 * 1024
_LINE = 512 * 1024
_SETTINGS = server.CONFIG.rpartition('/')[0]

#: Constants of the remote program. Tests point them at a temporary tree.
_REMOTE = dict(
    ROOT='', PATH='/usr/sbin:/usr/bin:/sbin:/bin', PLATFORM='linux', MACHINE=None, UID=0, START_SECONDS=20,
    DOWNLOAD_SECONDS=540,
    MARK=server.SERVICE, TABLE=server.TABLE, ACCOUNT=server.ACCOUNT, UNIT=server.UNIT, CONFIG=server.CONFIG,
    FIREWALL=server.FIREWALL, PROGRAMS=server.PROGRAMS, STATE=server.STATE, SETTINGS=_SETTINGS,
)

_FIREWALL_MAIN = r'''

if __name__ == '__main__':
    if sys.argv[1:] == ['down']:
        rules = NOTHING
    else:
        with open(ROOT + FIREWALL) as stream:
            rules = json.load(stream)
    sys.exit(0 if firewall_apply(rules) else 1)
'''

_HELPERS = r'''
import base64
import fcntl
import glob
import os
import platform
import shutil
import signal
import stat
import time
import zlib


class Stop(Exception):
    def __init__(self, code, detail=None):
        super().__init__(code)
        self.code, self.detail = code, detail


def say(**row):
    """Whether the other side still listens. A started change is finished without it."""
    try:
        print(json.dumps(row), flush=True)
    except OSError:
        return False
    return True


def require(ok, code, detail=None):
    if not ok:
        raise Stop(code, detail)


def at(path):
    return ROOT + path


def run(code, *args):
    result = tool(*args)
    require(result is not None and result.returncode == 0, code)
    return result.stdout


def digest(path):
    try:
        info = os.lstat(at(path))
    except FileNotFoundError:
        return None
    require(stat.S_ISREG(info.st_mode), 'unsafe_path', path)
    result = hashlib.sha256()
    with open(at(path), 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            result.update(block)
    return result.hexdigest()


def write(path, raw, mode, owner=None):
    temp = at(path) + '.new'
    with contextlib.suppress(FileNotFoundError):
        os.unlink(temp)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        if owner:
            os.fchown(fd, *owner)
        os.fchmod(fd, mode)
        os.fsync(fd)
    os.replace(temp, at(path))


def folder(path, mode, owner=None):
    os.makedirs(at(path), exist_ok=True)
    info = os.lstat(at(path))
    require(stat.S_ISDIR(info.st_mode) and info.st_uid in (UID, owner[0] if owner else UID), 'unsafe_path', path)
    if owner:
        os.chown(at(path), *owner)
    os.chmod(at(path), mode)


def account():
    ids = []
    for flag in ('-u', '-g'):
        result = tool('id', flag, ACCOUNT)
        if result is None or result.returncode:
            return None
        ids.append(int(result.stdout))
    return tuple(ids)


def system():
    release = {}
    with open(at('/etc/os-release')) as stream:
        for line in stream:
            key, _, value = line.strip().partition('=')
            release[key] = value.strip('"\'')
    names = [release.get('ID', '')] + release.get('ID_LIKE', '').split()
    require('debian' in names or 'ubuntu' in names, 'debian_or_ubuntu_required', release.get('ID'))
    require(os.path.isdir(at('/run/systemd/system')), 'systemd_required')
    machine = MACHINE or platform.machine()
    arch = {'x86_64': 'amd64', 'aarch64': 'arm64'}.get(machine)
    require(arch, 'amd64_or_arm64_required', machine)
    target = 'linux-' + arch
    if arch == 'amd64':
        # The standard build needs x86-64-v3, which many rented servers hide.
        with open(at('/proc/cpuinfo')) as stream:
            flags = re.search(r'^flags\s*:(.*)$', stream.read(), re.M)
        if not {'avx2', 'bmi1', 'bmi2', 'f16c', 'fma', 'movbe'} <= set(flags.group(1).split() if flags else ()):
            target += '-compatible'
    return dict(id=release.get('ID'), version=release.get('VERSION_ID'), target=target)


def service():
    result = tool('systemctl', 'show', MARK, '-p', 'MainPID,ActiveState,UnitFileState,NRestarts')
    rows = dict(line.split('=', 1) for line in (result.stdout if result else '').splitlines() if '=' in line)
    return dict(pid=int(rows.get('MainPID') or 0), active=rows.get('ActiveState') == 'active',
                enabled=rows.get('UnitFileState') == 'enabled', restarts=int(rows.get('NRestarts') or 0))


def sockets(protocol):
    found = {}
    for name in (protocol, protocol + '6'):
        with contextlib.suppress(FileNotFoundError), open(at('/proc/net/' + name)) as stream:
            for row in list(stream)[1:]:
                part = row.split()
                if part[3] == ('0A' if protocol == 'tcp' else '07'):
                    found.setdefault(int(part[1].rpartition(':')[2], 16), set()).add(part[9])
    return found


def own_sockets(pid):
    found, base = set(), at('/proc/%d/fd' % pid)
    with contextlib.suppress(OSError):
        for name in os.listdir(base):
            with contextlib.suppress(OSError):
                link = os.readlink(os.path.join(base, name))
                if link.startswith('socket:['):
                    found.add(link[8:-1])
    return found


def saved_rules():
    if digest(FIREWALL) is None:
        return NOTHING
    with open(at(FIREWALL)) as stream:
        return json.load(stream)


def split_ports(ports, state):
    """The ports our service holds, and the ones held by somebody else."""
    ours = own_sockets(state['pid'])
    held = {protocol: sockets(protocol) for protocol in ('tcp', 'udp')}
    mine = [p for p in ports if held[p[0]].get(p[1], set()) & ours]
    return mine, ['%s/%d' % (p[0], p[1]) for p in ports if held[p[0]].get(p[1], set()) - ours]


def core_path():
    return PROGRAMS + '/mihomo-' + VERSION


def inspect(request):
    host, state = system(), service()
    return dict(system=host, service=dict(active=state['active'], enabled=state['enabled']),
                account=account() is not None, files={path: digest(path) for path in request['paths']},
                core=digest(core_path()) == CORES[host['target']]['sha256'],
                busy=split_ports(request['ports'], state)[1],
                firewall=firewall_text(request['firewall']), limited=firewall_limits(), time=time.time())


def download(url, size):
    import http.client
    import urllib.request

    until = time.monotonic() + DOWNLOAD_SECONDS
    for pause in (0, 1, 3):
        if time.monotonic() >= until:
            break
        time.sleep(pause)
        blob, told = b'', -1
        with contextlib.suppress(OSError, ValueError, http.client.HTTPException):
            with urllib.request.urlopen(url, timeout=30) as reply:
                while len(blob) <= size and time.monotonic() < until:
                    if len(blob) >> 20 > told:
                        told = len(blob) >> 20
                        require(say(step='core', done=len(blob), total=size), 'disconnected')
                    block = reply.read1(1 << 16)
                    if not block:
                        break
                    blob += block
        if len(blob) == size:
            return blob
    raise Stop('core_download_failed')


def install_core(target, blob):
    pin, path = CORES[target], core_path()
    if digest(path) == pin['sha256']:
        return False
    if blob is None:
        blob = download(pin['url'], pin['archive_size'])
    require(len(blob) == pin['archive_size'] and hashlib.sha256(blob).hexdigest() == pin['archive_sha256'],
            'core_mismatch')
    raw = zlib.decompressobj(31).decompress(blob, pin['size'] + 1)
    require(len(raw) == pin['size'] and hashlib.sha256(raw).hexdigest() == pin['sha256'], 'core_mismatch')
    write(path, raw, 0o755)
    return True


'''

_WORKER = _HELPERS + r'''
def wait_started(ports):
    until = time.monotonic() + START_SECONDS
    while time.monotonic() < until:
        state = service()
        if state['active'] and len(split_ports(ports, state)[0]) == len(ports):
            return True
        time.sleep(0.2)
    return False


def keep(paths):
    """Bytes for an automatic return, and a private copy for the owner."""
    old = {}
    for path in paths:
        if digest(path) is None:
            old[path] = None
            continue
        info = os.stat(at(path))
        with open(at(path), 'rb') as stream:
            old[path] = stream.read(), stat.S_IMODE(info.st_mode), (info.st_uid, info.st_gid)
    if any(old.values()):
        base = SETTINGS + '/backup'
        folder(base, 0o700)
        name = base + '/' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
        folder(name, 0o700)
        for path, saved in old.items():
            if saved:
                write(name + '/' + os.path.basename(path), saved[0], 0o600)
        for stale in sorted(glob.glob(at(base) + '/*Z'))[:-3]:
            shutil.rmtree(stale)
    return old


def erase():
    """Remove only what this program creates. Anything else stays and is listed."""
    tool('systemctl', 'disable', '--now', MARK)
    firewall_apply(NOTHING)
    marker = SETTINGS + '/installed.json'
    created = digest(marker) is not None
    ours = [CONFIG, FIREWALL, UNIT, marker, PROGRAMS + '/firewall.py']
    paths = [at(path) for path in ours] + glob.glob(at(PROGRAMS) + '/mihomo-v*')
    for path in paths + [path + '.new' for path in paths]:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
    for path in glob.glob(at(SETTINGS) + '/backup/*Z') + [at(STATE)]:
        with contextlib.suppress(FileNotFoundError):
            shutil.rmtree(path)
    left = []
    for path in (SETTINGS + '/backup', SETTINGS, PROGRAMS):
        try:
            os.rmdir(at(path))
        except FileNotFoundError:
            pass
        except OSError:
            left.append(path)
    if created:
        tool('userdel', ACCOUNT)
    tool('systemctl', 'daemon-reload')
    tool('systemctl', 'reset-failed', MARK)
    return left


def apply(request, blob):
    host, before = system(), service()
    files = {row['path']: (base64.b64decode(row['data']), row['mode'], row['private']) for row in request['files']}
    require({path: digest(path) for path in files} == request['before'], 'review_changed')
    busy = split_ports(request['ports'], before)[1]
    require(not busy, 'port_busy', ', '.join(busy))
    fresh = all(value is None for value in request['before'].values())
    try:
        folder(PROGRAMS, 0o755)
        folder(SETTINGS, 0o711)
        owner = account()
        if owner is None:
            say(step='account')
            run('account_failed', 'useradd', '--system', '--user-group', '--no-create-home', '--home-dir',
                '/nonexistent', '--shell', '/usr/sbin/nologin', ACCOUNT)
            write(SETTINGS + '/installed.json', b'{"schema": 1, "account": true}\n', 0o600)
            owner = account()
            require(owner, 'account_failed')
        say(step='core')
        new_core = install_core(host['target'], blob)
        folder(STATE, 0o700, owner)
        say(step='check')
        candidate = CONFIG + '.candidate'
        write(candidate, files[CONFIG][0], 0o600, owner)
        try:
            run('config_rejected', 'runuser', '-u', ACCOUNT, '--', at(core_path()), '-t', '-d', at(STATE),
                '-f', at(candidate))
        finally:
            os.unlink(at(candidate))
        # The last moment when a cancelled installation costs nothing.
        require(say(step='backup'), 'disconnected')
    except Exception:
        if fresh:
            erase()
        raise
    changed = [path for path in files if hashlib.sha256(files[path][0]).hexdigest() != request['before'][path]]
    old = keep(changed)
    try:
        say(step='files')
        for path in changed:
            raw, mode, private = files[path]
            write(path, raw, mode, owner if private else None)
        # Two dozen ufw commands are slow. Here they do not count as the start of the service.
        opened = firewall_apply(request['firewall'])
        run('service_failed', 'systemctl', 'daemon-reload')
        run('service_failed', 'systemctl', 'enable', MARK)
        say(step='start')
        if changed or new_core or not before['active']:
            run('start_failed', 'systemctl', 'restart', MARK)
        require(wait_started(request['ports']), 'start_failed')
    except Exception as error:
        if fresh:
            left = erase()
            raise Stop(getattr(error, 'code', 'server_error'), 'removed' if not left else 'left_files')
        for path, saved in old.items():
            if saved is None:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(at(path))
            else:
                write(path, *saved)
        tool('systemctl', 'daemon-reload')
        restored = tool('systemctl', 'restart' if before['active'] else 'stop', MARK)
        firewall_apply(saved_rules())
        good = restored is not None and restored.returncode == 0 and service()['active'] == before['active']
        raise Stop(getattr(error, 'code', 'server_error'), 'restored' if good else 'restore_failed')
    for path in glob.glob(at(PROGRAMS) + '/mihomo-v*'):
        if path != at(core_path()):
            os.unlink(path)
    return dict(changed=changed, core=new_core, firewall=opened, time=time.time())


def report(request):
    installed = digest(UNIT) is not None
    state, version = service(), None
    if installed:
        with open(at(UNIT)) as stream:
            version = re.search(r'/mihomo-(v[0-9.]+) ', stream.read())
    mine, others = split_ports(request['ports'], state)
    return dict(installed=installed, version=version.group(1) if version else None, active=state['active'],
                enabled=state['enabled'], restarts=state['restarts'], config=digest(CONFIG),
                listening=['%s/%d' % (p[0], p[1]) for p in mine], busy=others,
                firewall=firewall_text(saved_rules()), backups=len(glob.glob(at(SETTINGS) + '/backup/*Z')),
                time=time.time())


def main():
    signal.alarm(900)
    require(sys.platform == PLATFORM, 'linux_required')
    require(os.geteuid() == UID, 'root_required')
    request = json.loads(sys.stdin.buffer.readline())
    blob = None
    if request.get('blob'):
        blob = sys.stdin.buffer.read(request['blob'])
        require(len(blob) == request['blob'], 'transfer_incomplete')
    # From here a lost connection must not stop a half-made change.
    signal.alarm(0)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    os.umask(0o077)
    action = request['action']
    if action in ('inspect', 'status'):
        return inspect(request) if action == 'inspect' else report(request)
    lock = os.open(at('/run/' + MARK + '.lock'), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Stop('busy')
    if action == 'remove':
        present = digest(UNIT) is not None or os.path.isdir(at(SETTINGS)) or os.path.isdir(at(PROGRAMS))
        return dict(removed=present, left=erase() if present else [])
    require(action == 'apply', 'invalid_request')
    return apply(request, blob)


try:
    say(done=main())
except Stop as error:
    say(error=error.code, detail=error.detail)
except Exception as error:
    # A traceback could quote a line of the configuration.
    say(error='server_error', detail=type(error).__name__)
'''


def _cores():
    """Pinned Linux archives. The remote program accepts nothing else."""
    result = {}
    version = server.core_version()
    for target in ('linux-amd64', 'linux-arm64', 'linux-amd64-compatible'):
        pin = vpn_distribution._pins(target)[version]
        result[target] = dict(
            url=f'https://github.com/MetaCubeX/mihomo/releases/download/{version}/{pin.archive}',
            archive_size=pin.archive_size, archive_sha256=pin.archive_sha256, size=pin.size, sha256=pin.sha256)
    return result


def _constants(names=None):
    return ''.join(f'{name} = {value!r}\n' for name, value in _REMOTE.items() if names is None or name in names)


def _program():
    pins = f'VERSION = {server.core_version()!r}\nCORES = {_cores()!r}\n'
    return (_constants() + pins + server.FIREWALL_PROGRAM + _WORKER).encode('ascii')


def _files(plan):
    """What goes where: (path, bytes, mode, readable only by the service)."""
    files = server.render_server(plan)
    program = _constants(('ROOT', 'PATH', 'MARK', 'TABLE', 'FIREWALL')) + server.FIREWALL_PROGRAM + _FIREWALL_MAIN
    return ((server.CONFIG, files['config.yaml'], 0o600, True),
            (server.FIREWALL, files['firewall.json'], 0o600, False),
            (f'{server.PROGRAMS}/firewall.py', program.encode('ascii'), 0o644, False),
            (server.UNIT, files[f'{server.SERVICE}.service'], 0o644, False))


@dataclass(frozen=True)
class Access:
    """An SSH login with the person's own key and a pinned Ed25519 host key.

    `host_key` is the text `ssh-ed25519 AAAA...`. A user other than root needs
    passwordless sudo, as on common cloud images.
    """

    server: str
    user: str
    identity: str = field(repr=False)
    host_key: str = field(repr=False)
    port: int = 22

    def __post_init__(self):
        object.__setattr__(self, 'server', _host(self.server))
        _port(self.port)
        if not re.fullmatch('[a-z_][a-z0-9_-]{0,31}', self.user):
            raise UnblockError('invalid_login')
        object.__setattr__(self, 'host_key', 'ssh-ed25519 ' + base64.b64encode(_key(self.host_key)).decode('ascii'))

    @property
    def fingerprint(self):
        return _fingerprint(_key(self.host_key))


def _key(text):
    fields = text.split() if type(text) is str else []
    try:
        raw = base64.b64decode(fields[1], validate=True) if fields[:1] == ['ssh-ed25519'] else b''
    except (IndexError, ValueError):
        raw = b''
    if not raw.startswith(ssh_port._PREFIX) or len(raw) != len(ssh_port._PREFIX) + 32:
        raise UnblockError('invalid_host_key')
    return raw


def _fingerprint(raw):
    return 'SHA256:' + base64.b64encode(hashlib.sha256(raw).digest()).decode('ascii').rstrip('=')


def _binary(name):
    if sys.platform == 'win32':
        from proxy_workbench.vpn import local_routes as vpn_local_routes

        path = Path(vpn_local_routes._windows_directory()) / 'OpenSSH' / f'{name}.exe'
    else:
        path = Path(ssh_port._SSH).with_name(name)
    if not path.is_file():
        raise UnblockError('openssh_required')
    return str(path)


def _spawn_options(folder):
    if sys.platform == 'win32':
        # Without ProgramData ssh.exe ends at once with code 255 and no word.
        env = {'SystemRoot': os.environ.get('SystemRoot', ''),
               'ProgramData': os.environ.get('ProgramData') or r'C:\ProgramData'}
        return dict(cwd=str(folder), creationflags=0x08000000, env=env)
    env = {'HOME': str(folder), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}
    return dict(cwd=str(folder), start_new_session=True, env=env)


def _identity(path):
    try:
        if sys.platform == 'win32':
            from proxy_workbench.vpn.ssh.port_windows import session

            with session(own_key=True) as windows:
                windows.read(str(path), private=True)
            return Path(path).as_posix()
        ssh_port._input(path, private=True)
    except VpnError as exc:
        raise UnblockError(exc.code) from None
    except OSError:
        raise UnblockError('private_identity_required') from None
    return str(path)


def _command(access, folder, size):
    """The exact argument list. It holds the address and paths, never a secret."""
    name = access.server if access.port == 22 else f'[{access.server}]:{access.port}'
    hosts = folder / 'known_hosts'
    hosts.write_text(f'{name} {access.host_key}\n', encoding='ascii')
    windows = sys.platform == 'win32'
    known = f'"{hosts.as_posix()}"' if windows else str(hosts)
    options = ssh_port._ssh_options(
        argparse.Namespace(user=access.user, ssh_port=access.port, connect_attempts=2),
        _identity(access.identity), known if windows else '/dev/null', known, session=True)
    remote = f"/usr/bin/python3 -I -u -c 'import sys;exec(sys.stdin.buffer.read({size}))'"
    if access.user != 'root':
        remote = 'env LC_ALL=C sudo -n ' + remote       # `_failure` reads its English messages
    return [_binary('ssh'), '-F', 'none' if windows else '/dev/null', *options, access.server, 'exec ' + remote]


def _failure(returncode, errors):
    """A closed code from OpenSSH's own message. The message itself stays here."""
    if 'Host key verification failed' in errors or 'REMOTE HOST IDENTIFICATION HAS CHANGED' in errors:
        return 'host_key_mismatch'
    if 'Permission denied' in errors or 'Too many authentication failures' in errors:
        return 'login_refused'
    # sudo also prints harmless warnings, for example about the server's own name.
    if re.search('sudo: .*(password|askpass)|not in the sudoers|not allowed to execute|env: .sudo', errors):
        return 'sudo_without_password_required'
    if returncode in (126, 127) or 'python3: command not found' in errors:
        return 'python_required'
    return 'ssh_unavailable'


async def _send(proc, parts, on_progress):
    total, sent = len(parts[-1]), 0
    # A refused login closes the pipe first. The exit code explains it better.
    with suppress(ConnectionError, OSError):
        for part in parts[:-1]:
            proc.stdin.write(part)
        for start in range(0, total, _UPLOAD):
            proc.stdin.write(parts[-1][start:start + _UPLOAD])
            await proc.stdin.drain()
            sent = min(total, start + _UPLOAD)
            if on_progress:
                on_progress('upload', sent, total)
        await proc.stdin.drain()
        proc.stdin.close()


async def _errors(stream):
    """The end of the error output: OpenSSH gives its reason after a login banner."""
    kept = b''
    while chunk := await stream.read(65536):
        kept = (kept + chunk)[-65536:]
    return kept


async def _receive(proc, on_progress):
    """The final row, or a stand-in when the program had begun and its answer was lost."""
    answer = None
    while line := await proc.stdout.readline():
        try:
            row = json.loads(line)
        except ValueError:
            continue                     # a login banner or a shell profile
        if type(row) is not dict:
            continue
        if 'step' in row:
            answer = dict(error='connection_lost')
            if on_progress and type(row['step']) is str and _CODE.fullmatch(row['step']):
                numbers = (row[key] if type(row.get(key)) is int else None for key in ('done', 'total'))
                on_progress(row['step'], *numbers)
        elif 'done' in row or 'error' in row:
            answer = row
    return answer


async def _remote(access, request, *, blob=b'', on_progress=None, timeout=60, program=None):
    if program is None:
        program = _program()
    if blob:
        request = dict(request, blob=len(blob))
    parts = program, json.dumps(request).encode('ascii') + b'\n', blob
    with tempfile.TemporaryDirectory(prefix='pwb-server-', ignore_cleanup_errors=True) as temp:
        folder = Path(temp).resolve()
        command = _command(access, folder, len(program))
        proc = await asyncio.create_subprocess_exec(
            *command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True,
            limit=_LINE, **_spawn_options(folder))
        try:
            async with asyncio.timeout(timeout):
                _, answer, errors = await asyncio.gather(
                    _send(proc, parts, on_progress), _receive(proc, on_progress), _errors(proc.stderr))
                await proc.wait()
        except TimeoutError:
            raise UnblockError('server_timeout') from None
        except ValueError:
            raise UnblockError('invalid_answer') from None
        finally:
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
    if answer is None:
        raise UnblockError(_failure(proc.returncode, errors.decode('utf-8', 'replace')))
    if 'error' in answer:
        code, detail = answer['error'], answer.get('detail')
        if type(code) is not str or not _CODE.fullmatch(code):
            raise UnblockError('invalid_answer')
        raise UnblockError(code, detail[:200] if type(detail) is str else None)
    if type(answer['done']) is not dict:
        raise UnblockError('invalid_answer')
    return answer['done']


async def scan_host_key(address, port=22, *, timeout=10):
    """The key the server presents now, for comparison with the provider's panel.

    Returns `host_key` for `Access` and its `fingerprint`. This proves nothing by
    itself: show the fingerprint to the person and pin the key once they accept.
    """
    address, port = _host(address), _port(port)
    with tempfile.TemporaryDirectory(prefix='pwb-server-') as temp:
        proc = await asyncio.create_subprocess_exec(
            _binary('ssh-keyscan'), '-t', 'ed25519', '-T', str(timeout), '-p', str(port), address,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **_spawn_options(Path(temp)))
        try:
            async with asyncio.timeout(timeout + 5):
                raw, _ = await proc.communicate()
        except TimeoutError:
            raise UnblockError('ssh_unavailable') from None
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
    for line in raw.decode('ascii', 'replace').splitlines():
        if not line.startswith('#') and ' ssh-ed25519 ' in line:
            key = _key(line.split(maxsplit=1)[1])
            return dict(host_key='ssh-ed25519 ' + base64.b64encode(key).decode('ascii'), fingerprint=_fingerprint(key))
    raise UnblockError('ssh_unavailable')


@dataclass(frozen=True)
class Review:
    """Every change `install` would make. An empty list means nothing to do."""

    changes: tuple
    warnings: tuple
    system: dict
    host_fingerprint: str
    target: str
    core_present: bool
    confirm: str
    before: dict = field(repr=False)


def _changes(plan, facts, files):
    rows = []
    path, target = f'{server.PROGRAMS}/mihomo-{server.core_version()}', facts['system']['target']
    if not facts['account']:
        rows.append(dict(action='create_user', name=server.ACCOUNT, record=f'{_SETTINGS}/installed.json'))
    if not facts['core']:
        rows.append(dict(action='install_core', path=path, version=server.core_version(), target=target,
                         sha256=_cores()[target]['sha256']))
    before = facts['files']
    changed = [(name, mode) for name, raw, mode, _ in files if hashlib.sha256(raw).hexdigest() != before[name]]
    if any(before[name] for name, _ in changed):
        rows.append(dict(action='backup', path=f'{_SETTINGS}/backup'))
    rows += [dict(action='replace' if before[name] else 'create', path=name, mode=f'{mode:04o}')
             for name, mode in changed]
    if not facts['service']['enabled']:
        rows.append(dict(action='enable_service', name=server.SERVICE))
    if changed or not facts['core'] or not facts['service']['active']:
        rows.append(dict(action='restart_service' if facts['service']['active'] else 'start_service',
                         name=server.SERVICE, ports=[f'{kind}/{number}' for kind, number in server.ports(plan)]))
    return rows + [dict(action='firewall', command=line) for line in facts['firewall']]


async def preview(access, plan, *, timeout=60):
    """Read the server without changing it and list what `install` would do."""
    files = _files(plan)
    facts = await _remote(access, dict(
        action='inspect', paths=[row[0] for row in files], ports=server.ports(plan),
        firewall=json.loads(server.render_server(plan)['firewall.json'])), timeout=timeout)
    try:
        if facts['busy']:
            raise UnblockError('port_busy', ', '.join(map(str, facts['busy']))[:200])
        changes, warnings = _changes(plan, facts, files), []
        # Reality refuses a client whose clock is more than two minutes away.
        if abs(facts['time'] - time.time()) > 60:
            warnings.append('clock_skew')
        if not facts['limited']:
            warnings += ['private_networks_open', *(['cdn_port_open'] if plan.domain else [])]
        bound = [access.server, access.port, access.user, access.fingerprint, changes, facts['files'],
                 [hashlib.sha256(raw).hexdigest() for _, raw, _, _ in files]]
        confirm = hashlib.sha256(json.dumps(bound, sort_keys=True).encode()).hexdigest()
        return Review(tuple(changes), tuple(warnings), facts['system'], access.fingerprint,
                      facts['system']['target'], facts['core'], confirm, facts['files'])
    except (KeyError, TypeError, IndexError):
        raise UnblockError('invalid_answer') from None


def _archive(path, target):
    """The verified bytes of a local core archive for this server."""
    pin = vpn_distribution._pins(target)[server.core_version()]
    try:
        return vpn_distribution._local_archive(path, pin).getvalue()
    except VpnError as exc:
        raise UnblockError(exc.code, pin.archive) from None
    except OSError:
        raise UnblockError('archive_unavailable', pin.archive) from None


async def install(access, plan, *, confirm, archive=None, on_progress=None, verify=True, timeout=600):
    """Apply a reviewed list of changes. Repeating it on a finished server does nothing.

    With `archive` this computer sends the core. Otherwise the server downloads
    the pinned release. Both sides compare SHA-256. `on_progress(step, done, total)`.
    """
    review = await preview(access, plan)
    if type(confirm) is not str or confirm != review.confirm:
        raise UnblockError('review_changed')
    result = dict(state='unchanged', changes=0, version=server.core_version(), warnings=list(review.warnings))
    if review.changes:
        blob = b''
        if archive is not None and not review.core_present:
            blob = await asyncio.to_thread(_archive, archive, review.target)
        rows = [dict(path=path, data=base64.b64encode(raw).decode('ascii'), mode=mode, private=private)
                for path, raw, mode, private in _files(plan)]
        done = await _remote(access, dict(
            action='apply', files=rows, before=review.before, ports=server.ports(plan),
            firewall=json.loads(server.render_server(plan)['firewall.json'])),
            blob=blob, on_progress=on_progress, timeout=timeout)
        result.update(state='installed', changes=len(review.changes))
        if done.get('firewall') is not True:
            result['warnings'].append('firewall_failed')
    if verify:
        if on_progress:
            on_progress('outside', None, None)
        result['outside'] = await server.verify_outside(plan)
    return result


async def uninstall(access, *, timeout=120):
    """Stop the service and remove only files, rules and the account this module created."""
    done = await _remote(access, dict(action='remove'), timeout=timeout)
    left = [str(path)[:200] for path in done.get('left') or []][:16]
    return dict(state='removed' if done.get('removed') else 'absent', left=left)


async def status(access, plan=None, *, timeout=60):
    """The service as the server sees it. With a plan, also whether it is the current one."""
    done = await _remote(access, dict(action='status', ports=server.ports(plan) if plan else []), timeout=timeout)
    result = {key: done.get(key) for key in ('installed', 'version', 'active', 'enabled', 'restarts', 'backups')}
    if plan:
        config = server.render_server(plan)['config.yaml']
        expected = [f'{kind}/{number}' for kind, number in server.ports(plan)]
        result.update(current=done.get('config') == hashlib.sha256(config).hexdigest(),
                      listening=done.get('listening') == expected, busy=done.get('busy'),
                      firewall=not done.get('firewall'))
    return result
