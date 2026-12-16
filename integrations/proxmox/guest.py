"""Trusted helper passed directly to the guest's isolated Python interpreter."""
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile


BASE = Path('/var/lib/proxy-workbench')
DIGEST = re.compile('[a-f0-9]{64}')
APP = re.compile(r'proxy_workbench-([0-9][A-Za-z0-9.]{0,40})-py3-none-any\.whl')
UNIT = 'proxy-workbench.service'
SERVICE = """[Unit]
Description=Proxy Workbench local API

[Service]
Type=exec
WorkingDirectory=/var/lib/proxy-workbench
UMask=0077
NoNewPrivileges=yes
Environment=PWB_RELEASE=current
EnvironmentFile=-%t/proxy-workbench.candidate
ExecStart=/usr/bin/flock -n -F /var/lib/proxy-workbench/.lock /var/lib/proxy-workbench/${PWB_RELEASE}/bin/python -I -B -m proxy_workbench serve --data /var/lib/proxy-workbench/data --host 127.0.0.1 --port 8765
ExecStartPost=/usr/bin/rm -f -- %t/proxy-workbench.candidate
Restart=on-failure
RestartSec=5
TimeoutStopSec=30

[Install]
WantedBy=default.target
"""


def environment():
    return dict(PATH='/usr/bin:/bin', HOME=str(BASE), PIP_CONFIG_FILE='/dev/null',
                PIP_NO_INDEX='1', PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_NO_CACHE_DIR='1')


def run(*args):
    subprocess.run(args, cwd=BASE, env=environment(), stdin=subprocess.DEVNULL, capture_output=True,
                   check=True, timeout=180)


def private(folder):
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError('unsafe directory')


def unpack(source, digest, scratch):
    kit = scratch / 'kit'
    kit.mkdir(mode=0o700)
    app = None
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 330 << 20:
            raise ValueError('invalid bundle')
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise ValueError('unexpected bundle')
        with zipfile.ZipFile(stream) as archive:
            entries = archive.infolist()
            if len(entries) > 131 or sum(entry.file_size for entry in entries) > 330 << 20:
                raise ValueError('oversized bundle')
            for entry in entries:
                name = entry.filename
                if (entry.compress_type != zipfile.ZIP_STORED or entry.file_size > 64 << 20
                        or name != entry.orig_filename):
                    raise ValueError('unsupported file')
                if APP.fullmatch(name) and app is None:
                    dest = app = scratch / name
                elif (name in ('requirements.lock', 'requirements.txt') or
                      re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,239}\.whl', name)):
                    dest = kit / name
                else:
                    raise ValueError('unsupported member')
                with dest.open('xb') as handle:
                    handle.write(archive.read(entry))
    if app is None:
        raise ValueError('missing app wheel')
    return app, kit


def install(source, digest, release):
    with tempfile.TemporaryDirectory(dir=BASE) as folder:
        scratch = Path(folder)
        app, kit = unpack(source, digest, scratch)
        # Reuse the standalone verifier from the independently pinned application wheel.
        verifier = scratch / 'verify.py'
        with zipfile.ZipFile(app) as wheel:
            verifier.write_bytes(wheel.read('proxy_workbench/portable_wheels.py'))
        lock = (kit / 'requirements.lock').read_bytes()
        target = f'# target {sys.implementation.cache_tag}-{sys.platform}-{platform.machine()}'
        if lock.decode('ascii').splitlines()[1] != target:
            raise ValueError('wrong wheel target')
        release.mkdir(mode=0o700)
        try:
            # Build in its final location. Moving a virtualenv breaks entry-point paths.
            run('/usr/bin/python3', '-I', '-B', '-m', 'venv', '--copies', release)
            python = release / 'bin/python'
            run(python, '-I', '-B', verifier, '--kit', kit, '--lock-sha256', hashlib.sha256(lock).hexdigest())
            pip = (python, '-I', '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir')
            run(*pip, 'install', '--no-index', '--only-binary=:all:', '--no-deps', app, *sorted(kit.glob('*.whl')))
            run(*pip, 'check')
            (release / '.version').write_text(APP.fullmatch(app.name)[1], encoding='ascii')
            validate(release)
        except BaseException:
            shutil.rmtree(release)
            raise


def validate(release):
    private(release)
    version = (release / '.version').read_text(encoding='ascii')
    if not re.fullmatch(r'[0-9][A-Za-z0-9.]{0,40}', version):
        raise ValueError('invalid version')
    run(release / 'bin/python', '-I', '-B', '-c',
        'import sys,proxy_workbench.api; from importlib.metadata import version; '
        'sys.exit(version("proxy-workbench") != sys.argv[1])', version)


def current_digest():
    current = BASE / 'current'
    if not os.path.lexists(current):
        return None
    match = re.fullmatch(r'releases/([0-9a-f]{64})', os.readlink(current))
    if not match:
        raise ValueError('unexpected pointer')
    return match[1]


def publish(digest):
    with tempfile.TemporaryDirectory(dir=BASE) as folder:
        link = Path(folder) / 'current'
        link.symlink_to('releases/' + digest)
        os.replace(link, BASE / 'current')


def prepare(digest, source=None):
    releases, data = BASE / 'releases', BASE / 'data'
    for folder in (releases, data):
        if source is not None:
            folder.mkdir(mode=0o700, exist_ok=True)
        private(folder)
    release = releases / digest
    if os.path.lexists(release):
        validate(release)
    elif source is not None:
        install(source, digest, release)
    else:
        raise ValueError('missing release')
    return release


def activate(action, digest, source):
    if action not in ('install', 'rollback', 'serve') or not DIGEST.fullmatch(digest):
        raise ValueError('invalid operation')
    private(BASE)
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW
    with os.fdopen(os.open(BASE / '.lock', flags, 0o600), 'r+b') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = current_digest()
        if action == 'serve' and previous != digest:
            raise ValueError('release is not active')
        release = prepare(digest, source if action == 'install' else None)
        if action == 'serve':
            # Keep the switch lock across exec, for the lifetime of the foreground service.
            os.set_inheritable(handle.fileno(), True)
            python = str(release / 'bin/python')
            os.execve(python, [python, '-I', '-B', '-m', 'proxy_workbench', 'serve',
                               '--data', str(BASE / 'data'), '--host', '127.0.0.1', '--port', '8765'], environment())
        if previous == digest:
            return dict(status='unchanged', previous=previous, current=digest)
        publish(digest)
        return dict(status='activated', previous=previous, current=digest)


def unit_file(create):
    directory = BASE
    for name in ('.config', 'systemd', 'user'):
        directory /= name
        if create:
            directory.mkdir(mode=0o700, exist_ok=True)
        elif not os.path.lexists(directory):
            return None
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise ValueError('unsafe unit directory')
    unit = directory / UNIT
    if not os.path.lexists(unit):
        if not create:
            return None
        with tempfile.TemporaryDirectory(dir=directory) as folder:
            staged = Path(folder) / UNIT
            staged.write_text(SERVICE, encoding='ascii')
            os.link(staged, unit)
    info = unit.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
            or info.st_mode & 0o022 or info.st_size != len(SERVICE) or unit.read_bytes() != SERVICE.encode()):
        raise ValueError('unmanaged unit')
    return unit


def control(*args):
    runtime = f'/run/user/{os.geteuid()}'
    env = dict(environment(), XDG_RUNTIME_DIR=runtime, DBUS_SESSION_BUS_ADDRESS='unix:path=' + runtime + '/bus')
    return subprocess.run(['/usr/bin/systemctl', '--user', '--no-pager', *args], env=env, cwd=BASE,
                          stdin=subprocess.DEVNULL, capture_output=True, check=True,
                          text=True, timeout=45).stdout


def service_info(unit):
    output = control('show', UNIT, '--property=ActiveState,MainPID,UnitFileState,FragmentPath,DropInPaths')
    fields = dict(line.split('=', 1) for line in output.splitlines() if '=' in line)
    if (fields.get('FragmentPath') != str(unit) or fields.get('DropInPaths')
            or fields.get('UnitFileState') not in ('enabled', 'disabled')
            or fields.get('ActiveState') not in ('active', 'inactive', 'failed', 'activating', 'deactivating')):
        raise ValueError('unexpected user unit')
    return fields['ActiveState'], fields['UnitFileState'] == 'enabled', int(fields['MainPID'])


def owns_listener(pid):
    """Do not accept a reply from an unrelated process already using the API port."""
    proc = Path('/proc') / str(pid)
    address = f'0100007F:{8765:04X}'
    with (proc / 'net/tcp').open(encoding='ascii') as table:
        sockets = {f'socket:[{parts[9]}]' for row in table if len(parts := row.split()) > 9
                   and parts[1] == address and parts[3] == '0A'}
    return bool(sockets) and any(os.readlink(fd) in sockets for fd in (proc / 'fd').iterdir())


def ready(digest, pid):
    """Require the selected venv process as well as a readable loopback API."""
    if digest is None or pid <= 0:
        return False
    client = http.client.HTTPConnection('127.0.0.1', 8765, timeout=1)
    try:
        executable = BASE / 'releases' / digest / 'bin/python'
        if not os.path.samefile(f'/proc/{pid}/exe', executable) or not owns_listener(pid):
            return False
        client.request('GET', '/v1/health', headers={'Connection': 'close'})
        with client.getresponse() as response:
            if response.status != 200 or not 1 <= int(response.getheader('Content-Length', '0')) <= 16384:
                return False
            health = json.loads(response.read(16385))
        return (isinstance(health, dict) and health.get('state') == 'ok'
                and health.get('reader_state') in ('ok', 'missing', 'legacy')
                and type(health.get('available')) is int and health['available'] >= 0
                and os.path.samefile(f'/proc/{pid}/exe', executable) and owns_listener(pid))
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        return False
    finally:
        client.close()


def wait_ready(unit, digest):
    deadline = time.monotonic() + 30
    last = None
    while time.monotonic() < deadline:
        state, _, pid = service_info(unit)
        if state == 'active' and ready(digest, pid):
            if last == pid:
                return
            last = pid
        else:
            last = None
        time.sleep(0.5)
    raise TimeoutError('service not ready')


def managed(action, digest):
    previous = current_digest()
    if action not in ('status', 'deploy') and previous != digest:
        raise ValueError('release changed')
    unit = unit_file(action == 'deploy')
    if unit is None:
        if action == 'status':
            return dict(status='absent', current=previous, previous=None, enabled=False, ready=False)
        raise ValueError('deploy first')
    runtime = Path('/run/user') / str(os.geteuid())
    deadline = time.monotonic() + 10
    while action == 'deploy' and not (runtime / 'bus').is_socket() and time.monotonic() < deadline:
        time.sleep(0.25)
    private(runtime)
    if action == 'deploy':
        control('daemon-reload')
    state, enabled, pid = service_info(unit)

    def report(status=None):
        current = current_digest()
        active, autostart, main_pid = service_info(unit)
        return dict(status=status or active, current=current, previous=previous, enabled=autostart,
                    ready=active == 'active' and ready(current, main_pid))

    if action == 'status':
        return report()
    if action in ('stop', 'enable', 'disable'):
        control(action, UNIT)
        return report()
    prepare(digest)
    if action in ('start', 'restart'):
        control(action, UNIT)
        wait_ready(unit, digest)
        return report()
    if action != 'deploy' or state in ('activating', 'deactivating'):
        raise ValueError('unstable service state')
    if previous == digest and state == 'active' and ready(digest, pid):
        if not enabled:
            control('enable', UNIT)
        return report()
    if previous and previous != digest:
        prepare(previous)
    # The candidate is consumed by ExecStartPost. Until readiness succeeds,
    # the durable pointer (including the next boot) still selects the old code.
    candidate = runtime / 'proxy-workbench.candidate'
    with candidate.open('x', encoding='ascii') as stream:
        stream.write(f'PWB_RELEASE=releases/{digest}\n')
    try:
        control('restart', UNIT)
        wait_ready(unit, digest)
        if not enabled:
            control('enable', UNIT)
        publish(digest)
        result = report()
        if not result['ready'] or not result['enabled']:
            raise ValueError('activation failed')
        return result
    except (OSError, ValueError, subprocess.SubprocessError):
        candidate.unlink(missing_ok=True)
        try:
            if current_digest() != previous:
                if previous is None:
                    (BASE / 'current').unlink()
                else:
                    publish(previous)
            control('stop', UNIT)
            if not enabled:
                control('disable', UNIT)
            if state == 'active' and previous:
                control('start', UNIT)
                wait_ready(unit, previous)
            return report('restored')
        except (OSError, ValueError, subprocess.SubprocessError):
            return dict(status='recovery_failed', current=current_digest(), previous=previous,
                        enabled=False, ready=False)
    finally:
        candidate.unlink(missing_ok=True)


def snapshot():
    unit = unit_file(False)
    digest = current_digest()
    if not unit or not digest:
        raise ValueError('deploy first')
    state, _, pid = service_info(unit)
    if state != 'active' or not ready(digest, pid):
        raise ValueError('service unavailable')

    def read(path):
        client = http.client.HTTPConnection('127.0.0.1', 8765, timeout=3)
        try:
            client.request('GET', path, headers={'Connection': 'close'})
            with client.getresponse() as response:
                if response.status != 200 or not 1 <= int(response.getheader('Content-Length', '0')) <= 65536:
                    raise ValueError('API unavailable')
                return json.loads(response.read(65537))
        finally:
            client.close()

    sampled = int(time.time())
    health = read('/v1/health')
    # /v1/queue requires an API key. Under the service account, use the same
    # read-only queue implementation from the running release, without a key.
    python = BASE / 'releases' / digest / 'bin/python'
    queue = json.loads(subprocess.run(
        [python, '-I', '-B', '-c',
         'import json,sys; from proxy_workbench.api import WorkbenchService; '
         'print(json.dumps(WorkbenchService(sys.argv[1]).queue_state()))', str(BASE / 'data')],
        cwd=BASE, env=environment(), stdin=subprocess.DEVNULL, capture_output=True,
        check=True, timeout=15).stdout)
    if (health.get('state') != 'ok' or health.get('reader_state') not in ('ok', 'legacy')
            or current_digest() != digest or service_info(unit)[2] != pid or not owns_listener(pid)):
        raise ValueError('no stable publication')
    return dict(sampled_at=sampled, available=health['available'],
                depth=queue['depth'], capacity=queue['capacity'])


def dispatch(action, digest, source):
    if action not in ('status', 'snapshot') and not DIGEST.fullmatch(digest):
        raise ValueError('invalid digest')
    private(BASE)
    if action == 'status':
        return managed(action, digest)
    if action == 'snapshot':
        return snapshot()
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW
    with os.fdopen(os.open(BASE / '.management.lock', flags, 0o600), 'r+b') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == 'stage':
            prepare(digest, source)
            return {'staged': digest}
        if action in ('install', 'rollback', 'serve'):
            return activate(action, digest, source)
        return managed(action, digest)


if __name__ == '__main__':
    os.umask(0o077)
    if (os.geteuid() == 0 or sys.version_info < (3, 11) or platform.freedesktop_os_release().get('ID') != 'debian'
            or pwd.getpwuid(os.geteuid()).pw_name != 'proxy-workbench'):
        raise SystemExit(1)
    action, digest, filename = sys.argv[1:]
    if action not in ('install', 'rollback', 'serve') and Path(pwd.getpwuid(os.geteuid()).pw_dir) != BASE:
        raise SystemExit(1)
    source = Path(filename)
    if action in ('install', 'stage') and (source.parent != BASE or not re.fullmatch(r'\.incoming-[a-f0-9]{32}', source.name)):
        raise SystemExit(1)
    try:
        print(json.dumps(dispatch(action, digest, source)))
    finally:
        if action in ('install', 'stage'):
            source.unlink(missing_ok=True)
