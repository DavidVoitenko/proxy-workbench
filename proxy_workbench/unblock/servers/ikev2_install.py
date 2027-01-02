"""Install, update, revoke devices on, and remove a personal strongSwan IKEv2 server over SSH.

Reuses the hardened OpenSSH transport from `install.py`: one fixed remote command,
no secrets in arguments or environment, pinned Ed25519 host key, preview-before-apply
digest lock, atomic file writes, backups, rollback on failure and clean removal.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from . import ikev2, install as base_install
from ..nodes.model import UnblockError

Access = base_install.Access
scan_host_key = base_install.scan_host_key

#: Constants embedded in the remote Python worker. Tests redirect ROOT/PATH/UID.
_REMOTE = dict(
    ROOT='',
    PATH='/usr/sbin:/usr/bin:/sbin:/bin',
    PLATFORM='linux',
    UID=0,
    START_SECONDS=20,
    MARK=ikev2.SERVICE,
    TABLE=ikev2.TABLE,
    NAT_TABLE=ikev2.NAT_TABLE,
    CONFIG=ikev2.CONFIG,
    CA_CERT=ikev2.CA_CERT,
    SERVER_CERT=ikev2.SERVER_CERT,
    SERVER_KEY=ikev2.SERVER_KEY,
    SYSCTL=ikev2.SYSCTL,
    LE_HOOK=ikev2.LE_HOOK,
    SETTINGS=ikev2.SETTINGS,
    FIREWALL=ikev2.FIREWALL,
    PROGRAMS=ikev2.PROGRAMS,
    FIREWALL_UNIT=ikev2.UNIT,
    APT_WAIT='-oDPkg::Lock::Timeout=180',
    APT_SECONDS=420,
    PACKAGES=list(ikev2.PACKAGES),
    LE_PACKAGES=list(ikev2.LE_PACKAGES),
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

_WORKER = r'''
import base64
import fcntl
import glob
import os
import shutil
import signal
import stat
import time


class Stop(Exception):
    def __init__(self, code, detail=None):
        super().__init__(code)
        self.code, self.detail = code, detail


def say(**row):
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


def run(code, *args, extra_env=None):
    result = tool(*args, extra_env=extra_env)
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


def write(path, raw, mode):
    parent = os.path.dirname(at(path))
    os.makedirs(parent, exist_ok=True)
    temp = at(path) + '.new'
    with contextlib.suppress(FileNotFoundError):
        os.unlink(temp)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fchmod(fd, mode)
        os.fsync(fd)
    os.replace(temp, at(path))


def folder(path, mode):
    os.makedirs(at(path), exist_ok=True)
    info = os.lstat(at(path))
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == UID, 'unsafe_path', path)
    os.chmod(at(path), mode)


def system():
    release = {}
    with open(at('/etc/os-release')) as stream:
        for line in stream:
            key, _, value = line.strip().partition('=')
            release[key] = value.strip('"\'')
    names = [release.get('ID', '')] + release.get('ID_LIKE', '').split()
    require('debian' in names or 'ubuntu' in names, 'debian_or_ubuntu_required', release.get('ID'))
    require(os.path.isdir(at('/run/systemd/system')), 'systemd_required')
    return dict(id=release.get('ID'), version=release.get('VERSION_ID'))


def detect_unit():
    result = tool('systemctl', 'list-unit-files', '--no-legend', 'strongswan-swanctl.service', 'strongswan.service')
    out = result.stdout if result and result.returncode == 0 else ''
    # Debian also lists strongswan-swanctl.service as an alias. enable refuses aliases.
    for name in ('strongswan-swanctl', 'strongswan'):
        if re.search(r'^' + re.escape(name) + r'\.service\s+(?!alias\b)\S+', out, re.M):
            return name
    return 'strongswan-swanctl'


def service(unit):
    result = tool('systemctl', 'show', unit, '-p', 'MainPID,ActiveState,UnitFileState,NRestarts')
    rows = dict(line.split('=', 1) for line in (result.stdout if result else '').splitlines() if '=' in line)
    return dict(pid=int(rows.get('MainPID') or 0), active=rows.get('ActiveState') == 'active',
                enabled=rows.get('UnitFileState') == 'enabled', restarts=int(rows.get('NRestarts') or 0))


def pkg_installed(name):
    result = tool('dpkg-query', '-W', '-f=${Status}', name)
    return result is not None and result.returncode == 0 and 'install ok installed' in result.stdout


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
    if pid <= 0:
        return set()
    found, base = set(), at('/proc/%d/fd' % pid)
    with contextlib.suppress(OSError):
        for name in os.listdir(base):
            with contextlib.suppress(OSError):
                link = os.readlink(os.path.join(base, name))
                if link.startswith('socket:['):
                    found.add(link[8:-1])
    return found


def split_ports(ports, state):
    ours = own_sockets(state['pid'])
    held = {protocol: sockets(protocol) for protocol in ('tcp', 'udp')}
    mine = [p for p in ports if held[p[0]].get(p[1], set()) & ours]
    return mine, ['%s/%d' % (p[0], p[1]) for p in ports if held[p[0]].get(p[1], set()) - ours]


def ip_forward_value():
    try:
        with open(at('/proc/sys/net/ipv4/ip_forward')) as stream:
            return stream.read().strip()
    except OSError:
        return '0'


def forwarding(value):
    # Minimal Debian systems have /proc/sys but may not have the sysctl binary.
    if ip_forward_value() != value:
        try:
            with open(at('/proc/sys/net/ipv4/ip_forward'), 'w') as stream:
                stream.write(value + '\n')
        except OSError:
            raise Stop('sysctl_failed')
        require(ip_forward_value() == value, 'sysctl_failed')


def saved_rules():
    if digest(FIREWALL) is None:
        return NOTHING
    with open(at(FIREWALL)) as stream:
        return json.load(stream)


def marker_path():
    return SETTINGS + '/installed.json'


def read_marker():
    if digest(marker_path()) is None:
        return None
    with open(at(marker_path())) as stream:
        return json.load(stream)


def le_file(domain, kind):
    # Certbot links live/<domain>/<kind>.pem to archive/<domain>/<kind>N.pem.
    path = at('/etc/letsencrypt/live/' + domain + '/' + kind + '.pem')
    target = os.path.realpath(path)
    if target != path:
        prefix = at('/etc/letsencrypt/archive/' + domain + '/' + kind)
        require(re.fullmatch(re.escape(prefix) + r'[1-9][0-9]*\.pem', target), 'unsafe_path')
    try:
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        require(not os.path.lexists(path), 'letsencrypt_failed')
        return None
    with os.fdopen(fd, 'rb') as stream:
        require(stat.S_ISREG(os.fstat(fd).st_mode), 'unsafe_path')
        data = stream.read((1 << 20) + 1)
    require(0 < len(data) <= 1 << 20, 'letsencrypt_failed')
    return data


def inspect(request):
    host = system()
    unit = detect_unit()
    state = service(unit)
    wanted_pkgs = list(PACKAGES) + (list(LE_PACKAGES) if request.get('cert_mode') == 'letsencrypt' else [])
    missing_pkgs = [pkg for pkg in wanted_pkgs if not pkg_installed(pkg)]
    cert_mode = request.get('cert_mode', 'ca')
    domain = request.get('domain')
    le_present = cert_mode == 'letsencrypt' and le_file(domain, 'fullchain') is not None
    check_ports = [['udp', 500], ['udp', 4500]]
    if cert_mode == 'letsencrypt' and not le_present:
        check_ports.append(['tcp', 80])
    _, busy = split_ports(check_ports, state)
    return dict(
        system=host,
        unit=unit,
        service=dict(active=state['active'], enabled=state['enabled']),
        missing_packages=missing_pkgs,
        files={path: digest(path) for path in request['paths']},
        busy=busy,
        ip_forward=ip_forward_value(),
        firewall=firewall_text(request['firewall']),
        limited=firewall_limits(),
        le_present=le_present,
        time=time.time(),
    )


def parse_sas(text):
    """Only our connection, preferring the authenticated EAP identity to the IKE ID."""
    sessions = []
    for block in re.split(r'(?=^\S)', text or '', flags=re.M):
        head = re.match(re.escape(MARK) + r':\s+#(\d+),', block)
        if not head:
            continue
        remote = re.search(r"^\s+remote '(.+)' @ \S+\[\d+\](?: EAP: '([^']+)')?", block, re.M)
        eap = re.search(r"^\s+remote-eap-id:\s*'?([^'\s]+)", block, re.M)
        identity = eap.group(1) if eap else (remote.group(2) or remote.group(1)) if remote else None
        sessions.append((head.group(1), identity))
    return sessions


def terminate_users(usernames):
    wanted = set(usernames or ())
    if not wanted:
        return []
    listed = tool('swanctl', '--list-sas')
    require(listed is not None and listed.returncode == 0, 'config_rejected')
    terminated = []
    for ike_id, identity in parse_sas(listed.stdout):
        if identity in wanted:
            # A lost phone never confirms. Waiting for it takes minutes, and then the phone would get its access back.
            res = tool('swanctl', '--terminate', '--force', '--ike-id', ike_id)
            require(res is not None and res.returncode == 0, 'config_rejected')
            terminated.append(ike_id)
    return terminated


def wait_started(unit):
    until = time.monotonic() + START_SECONDS
    while time.monotonic() < until:
        state = service(unit)
        mine, _ = split_ports([['udp', 500], ['udp', 4500]], state)
        if state['active'] and len(mine) == 2:
            return True
        time.sleep(0.2)
    return False


def keep(paths):
    old = {}
    for path in paths:
        if digest(path) is None:
            old[path] = None
            continue
        info = os.stat(at(path))
        with open(at(path), 'rb') as stream:
            old[path] = stream.read(), stat.S_IMODE(info.st_mode)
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


def copy_le_certs(domain):
    fullchain = le_file(domain, 'fullchain')
    privkey = le_file(domain, 'privkey')
    chain = le_file(domain, 'chain')
    require(fullchain and privkey, 'letsencrypt_failed')
    write(SERVER_CERT, fullchain, 0o644)
    write(SERVER_KEY, privkey, 0o600)
    if chain is not None:
        write(CA_CERT, chain, 0o644)


def erase():
    """Remove only what this installer created and restore prior forwarding and packages."""
    marker = read_marker()
    unit = (marker or {}).get('unit') or detect_unit()
    tool('swanctl', '--terminate', '--force', '--ike', MARK)
    tool('systemctl', 'disable', '--now', MARK)
    firewall_apply(NOTHING)
    ours = [CONFIG, CA_CERT, SERVER_CERT, SERVER_KEY, SYSCTL, LE_HOOK, FIREWALL, FIREWALL_UNIT,
            PROGRAMS + '/firewall.py', marker_path()]
    for path in ours:
        for candidate in (at(path), at(path) + '.new'):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(candidate)
    if marker and marker.get('prev_ip_forward') in ('0', '1'):
        forwarding(marker['prev_ip_forward'])
    for path in glob.glob(at(SETTINGS) + '/backup/*Z'):
        shutil.rmtree(path, ignore_errors=True)
    left = []
    for path in (SETTINGS + '/backup', SETTINGS, PROGRAMS):
        try:
            os.rmdir(at(path))
        except FileNotFoundError:
            pass
        except OSError:
            left.append(path)
    installed_pkgs = (marker or {}).get('packages') or []
    if 'charon-systemd' in installed_pkgs:
        tool('systemctl', 'disable', '--now', unit)
    else:
        # Installing only an EAP plugin does not give us ownership of the daemon.
        previous = (marker or {}).get('prev_service') or {}
        if previous.get('enabled') is False:
            tool('systemctl', 'disable', unit)
        if previous.get('active') is False:
            tool('systemctl', 'stop', unit)
        else:
            tool('swanctl', '--load-all')
    if installed_pkgs:
        tool('apt-get', 'remove', '-y', APT_WAIT, *installed_pkgs, extra_env={'DEBIAN_FRONTEND': 'noninteractive'},
             timeout=APT_SECONDS)
    tool('systemctl', 'daemon-reload')
    return left


def prepare_install(request, unit, before_state, prior_marker, fresh):
    cert_mode = request.get('cert_mode', 'ca')
    domain = request.get('domain')
    issue = cert_mode == 'letsencrypt' and le_file(domain, 'fullchain') is None
    require(issue == request['issue_certificate'], 'review_changed')
    check_ports = [['udp', 500], ['udp', 4500]]
    if issue:
        check_ports.append(['tcp', 80])
    _, busy = split_ports(check_ports, before_state)
    require(not busy, 'port_busy', ', '.join(busy))

    prev_ip_forward = (prior_marker or {}).get('prev_ip_forward', ip_forward_value())
    prev_packages = list((prior_marker or {}).get('packages') or [])

    wanted_pkgs = list(PACKAGES) + (list(LE_PACKAGES) if cert_mode == 'letsencrypt' else [])
    missing_pkgs = [pkg for pkg in wanted_pkgs if not pkg_installed(pkg)]
    require(missing_pkgs == request['packages'], 'review_changed')
    newly_installed = []

    try:
        folder(PROGRAMS, 0o755)
        folder(SETTINGS, 0o700)
        if missing_pkgs:
            say(step='packages')
            env = {'DEBIAN_FRONTEND': 'noninteractive'}
            tool('apt-get', 'update', '-qq', extra_env=env)
            # A new server installs its own updates first and holds the lock meanwhile.
            res = tool('apt-get', 'install', '-y', '--no-install-recommends', APT_WAIT, *missing_pkgs,
                       extra_env=env, timeout=APT_SECONDS)
            require(res is not None and res.returncode == 0, 'packages_failed')
            newly_installed = list(missing_pkgs)
            unit = detect_unit()
        marker_data = dict(
            schema=1,
            unit=unit,
            prev_ip_forward=prev_ip_forward,
            prev_service=(prior_marker.get('prev_service') if prior_marker else
                          dict(active=before_state['active'], enabled=before_state['enabled'])),
            packages=list(dict.fromkeys(prev_packages + newly_installed)),
            le_domain=domain if cert_mode == 'letsencrypt' else None,
        )
        write(marker_path(), json.dumps(marker_data, indent=1).encode('ascii'), 0o600)

        if issue:
            say(step='certificate')
            require(domain, 'domain_required')
            firewall_apply(request['firewall'])         # Let's Encrypt looks at port 80.
            res = tool(
                'certbot', 'certonly', '--standalone', '--non-interactive', '--agree-tos',
                '--register-unsafely-without-email', '-d', domain,
                '--key-type', 'ecdsa', '--elliptic-curve', 'secp384r1',
            )
            require(res is not None and res.returncode == 0, 'letsencrypt_failed')
        require(say(step='backup'), 'disconnected')
    except Exception:
        if fresh:
            erase()
        elif issue:
            firewall_apply(saved_rules())
        raise
    return unit, newly_installed, issue


def apply(request):
    system()
    unit = detect_unit()
    before_state = service(unit)
    files = {row['path']: (base64.b64decode(row['data']), row['mode']) for row in request['files']}
    require({path: digest(path) for path in files} == request['before'], 'review_changed')
    prior_marker = read_marker()
    fresh = prior_marker is None and all(value is None for value in request['before'].values())
    installing = request['action'] == 'apply'
    if installing:
        unit, newly_installed, issued = prepare_install(request, unit, before_state, prior_marker, fresh)
    else:
        # Revocation and renewal do not authorize a fresh install or changes to the host.
        require(prior_marker and request['before'].get(CONFIG), 'review_required')
        require(set(files) <= {CONFIG, CA_CERT, SERVER_CERT, SERVER_KEY}, 'invalid_request')
        newly_installed, issued = [], False

    changed = [path for path in files if hashlib.sha256(files[path][0]).hexdigest() != request['before'][path]]
    copies = [CA_CERT, SERVER_CERT, SERVER_KEY] if installing and request['cert_mode'] == 'letsencrypt' else []
    old = keep(changed + copies)
    certs_changed = any(path in (CA_CERT, SERVER_CERT, SERVER_KEY) for path in changed)
    try:
        say(step='files')
        for path in changed:
            raw, mode = files[path]
            write(path, raw, mode)
        opened, terminated = True, []
        if installing:
            if request['cert_mode'] == 'letsencrypt':
                copy_le_certs(request['domain'])
            forwarding('1')
            opened = firewall_apply(request['firewall'])
            run('service_failed', 'systemctl', 'daemon-reload')
            run('service_failed', 'systemctl', 'enable', unit)
            run('service_failed', 'systemctl', 'enable', MARK)
        if installing or before_state['active']:
            say(step='start')
            if not before_state['active'] or certs_changed or issued or newly_installed:
                run('start_failed', 'systemctl', 'restart', unit)
            run('config_rejected', 'swanctl', '--load-all')
            terminated = terminate_users(request.get('terminate'))
            require(wait_started(unit), 'start_failed')
    except Exception as error:
        if fresh:
            left = erase()
            raise Stop(getattr(error, 'code', 'server_error'), 'removed' if not left else 'left_files')
        if installing and old.get(FIREWALL_UNIT, b'') is None:
            tool('systemctl', 'disable', MARK)
        for path, saved in old.items():
            if saved is None:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(at(path))
            else:
                write(path, *saved)
        if installing and prior_marker is not None:
            write(marker_path(), json.dumps(prior_marker, indent=1).encode('ascii'), 0o600)
        if installing or before_state['active']:
            tool('swanctl', '--load-all')
            tool('systemctl', 'restart' if before_state['active'] else 'stop', unit)
        if installing:
            firewall_apply(saved_rules())
        good = service(unit)['active'] == before_state['active']
        raise Stop(getattr(error, 'code', 'server_error'), 'restored' if good else 'restore_failed')

    if installing and request['cert_mode'] == 'ca':
        # Left from a certificate of Let's Encrypt, it would put the next one in the place of ours.
        with contextlib.suppress(FileNotFoundError):
            os.unlink(at(LE_HOOK))
    return dict(
        changed=changed,
        packages=newly_installed,
        firewall=opened,
        terminated=terminated,
        time=time.time(),
    )


def report(request):
    unit = detect_unit()
    installed = digest(CONFIG) is not None
    certificate = digest(SERVER_CERT)
    state = service(unit)
    mine, others = split_ports([['udp', 500], ['udp', 4500]], state)
    listed = tool('swanctl', '--list-sas') if state['active'] else None
    sessions = parse_sas(listed.stdout) if listed and listed.returncode == 0 else []
    return dict(
        installed=installed,
        unit=unit,
        active=state['active'],
        enabled=state['enabled'],
        restarts=state['restarts'],
        config=digest(CONFIG),
        certificate=certificate,
        cert_present=certificate is not None and digest(SERVER_KEY) is not None,
        listening=['%s/%d' % (p[0], p[1]) for p in mine],
        busy=others,
        firewall=firewall_text(saved_rules()),
        backups=len(glob.glob(at(SETTINGS) + '/backup/*Z')),
        active_sessions=len(sessions),
        time=time.time(),
    )


def main():
    signal.alarm(900)
    require(sys.platform == PLATFORM, 'linux_required')
    require(os.geteuid() == UID, 'root_required')
    request = json.loads(sys.stdin.buffer.readline())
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
        present = (read_marker() is not None or digest(CONFIG) is not None
                   or os.path.isdir(at(SETTINGS)) or os.path.isdir(at(PROGRAMS)))
        return dict(removed=present, left=erase() if present else [])
    require(action in ('apply', 'sync'), 'invalid_request')
    return apply(request)


try:
    say(done=main())
except Stop as error:
    say(error=error.code, detail=error.detail)
except Exception as error:
    say(error='server_error', detail=type(error).__name__)
'''


def _constants(names=None):
    return ''.join(f'{name} = {value!r}\n' for name, value in _REMOTE.items() if names is None or name in names)


def _program():
    return (_constants() + ikev2.FIREWALL_PROGRAM + _WORKER).encode('ascii')


def _files(plan):
    """`(path, bytes, mode)` tuples to install on the server. CA private key is never sent."""
    rendered = ikev2.render_server(plan)
    fw_script = (
        _constants(('ROOT', 'PATH', 'MARK', 'TABLE', 'NAT_TABLE', 'FIREWALL'))
        + ikev2.FIREWALL_PROGRAM
        + _FIREWALL_MAIN
    ).encode('ascii')
    rows = [
        (ikev2.CONFIG, rendered['swanctl.conf'], 0o600),
        (ikev2.SYSCTL, rendered['sysctl.conf'], 0o644),
        (ikev2.FIREWALL, rendered['firewall.json'], 0o600),
        (f'{ikev2.PROGRAMS}/firewall.py', fw_script, 0o755),
        (ikev2.UNIT, rendered['firewall.service'], 0o644),
    ]
    if plan.cert_mode == 'ca':
        rows += [
            (ikev2.CA_CERT, rendered['ca.pem'], 0o644),
            (ikev2.SERVER_CERT, rendered['server.pem'], 0o644),
            (ikev2.SERVER_KEY, rendered['server.key'], 0o600),
        ]
    else:
        rows.append((ikev2.LE_HOOK, rendered['le-hook'], 0o755))
    return tuple(rows)


async def _remote(access, request, *, on_progress=None, timeout=60):
    program = _program()
    parts = (program, json.dumps(request).encode('ascii') + b'\n')
    with tempfile.TemporaryDirectory(prefix='pwb-ikev2-', ignore_cleanup_errors=True) as temp:
        folder = Path(temp).resolve()
        command = base_install._command(access, folder, len(program))
        proc = await asyncio.create_subprocess_exec(
            *command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            close_fds=True, limit=base_install._LINE, **base_install._spawn_options(folder))
        try:
            async with asyncio.timeout(timeout):
                _, answer, errors = await asyncio.gather(
                    base_install._send(proc, parts, on_progress),
                    base_install._receive(proc, on_progress),
                    base_install._errors(proc.stderr))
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
        raise UnblockError(base_install._failure(proc.returncode, errors.decode('utf-8', 'replace')))
    if 'error' in answer:
        code, detail = answer['error'], answer.get('detail')
        if type(code) is not str or not base_install._CODE.fullmatch(code):
            raise UnblockError('invalid_answer')
        raise UnblockError(code, detail[:200] if type(detail) is str else None)
    if type(answer['done']) is not dict:
        raise UnblockError('invalid_answer')
    return answer['done']


@dataclass(frozen=True)
class Review:
    """Every change `install` will make on the Linux server."""

    changes: tuple
    warnings: tuple
    system: dict
    host_fingerprint: str
    packages: tuple
    confirm: str
    before: dict = field(repr=False)


def _changes(plan, facts, files):
    rows = []
    missing_pkgs = facts.get('missing_packages') or []
    if missing_pkgs:
        rows.append(dict(action='install_packages', packages=list(missing_pkgs)))
    if plan.cert_mode == 'letsencrypt' and not facts.get('le_present'):
        rows.append(dict(action='issue_certificate', domain=plan.domain))
    before = facts['files']
    changed = [(path, mode) for path, raw, mode in files if hashlib.sha256(raw).hexdigest() != before[path]]
    if any(before[path] for path, _ in changed):
        rows.append(dict(action='backup', path=f'{ikev2.SETTINGS}/backup'))
    rows += [
        dict(action='replace' if before[path] else 'create', path=path, mode=f'{mode:04o}')
        for path, mode in changed
    ]
    if facts.get('ip_forward') != '1':
        rows.append(dict(action='enable_forwarding', setting='net.ipv4.ip_forward=1'))
    unit = facts.get('unit') or 'strongswan-swanctl'
    if not facts['service']['enabled']:
        rows.append(dict(action='enable_service', name=unit))
    if not before[ikev2.UNIT]:
        rows.append(dict(action='enable_service', name=ikev2.SERVICE))
    if changed or missing_pkgs or not facts['service']['active']:
        rows.append(dict(
            action='restart_service' if facts['service']['active'] else 'start_service',
            name=unit,
            ports=[f'{proto}/{num}' for proto, num in ikev2.PORTS],
        ))
    rows += [dict(action='firewall', command=line) for line in facts['firewall']]
    return rows


async def preview(access, plan, *, timeout=60) -> Review:
    """Inspect the server without changing anything and return the exact plan digest."""
    files = _files(plan)
    facts = await _remote(
        access,
        dict(
            action='inspect',
            paths=[row[0] for row in files],
            cert_mode=plan.cert_mode,
            domain=plan.domain,
            firewall=ikev2.render_firewall(plan),
        ),
        timeout=timeout,
    )
    try:
        if facts['busy']:
            raise UnblockError('port_busy', ', '.join(map(str, facts['busy']))[:200])
        changes = _changes(plan, facts, files)
        warnings = []
        if abs(facts['time'] - time.time()) > 120:
            warnings.append('clock_skew')
        if not facts['limited']:
            warnings.append('nat_unavailable')
        if plan.cert_mode == 'ca':
            warnings.append('ca_profile_required')
        bound = [
            access.server, access.port, access.user, access.fingerprint,
            changes, facts['files'],
            [hashlib.sha256(raw).hexdigest() for _, raw, _ in files],
        ]
        confirm = hashlib.sha256(json.dumps(bound, sort_keys=True).encode('utf-8')).hexdigest()
        return Review(
            changes=tuple(changes),
            warnings=tuple(warnings),
            system=facts['system'],
            host_fingerprint=access.fingerprint,
            packages=tuple(facts.get('missing_packages') or ()),
            confirm=confirm,
            before=facts['files'],
        )
    except (KeyError, TypeError, IndexError):
        raise UnblockError('invalid_answer') from None


async def _apply(access, plan, review, *, installing, terminate=(), on_progress=None, timeout=600) -> dict:
    result = dict(state='unchanged', changes=0, warnings=list(review.warnings), terminated=[])
    files = _files(plan)
    changes = len(review.changes)
    if not installing:
        allowed = {ikev2.CONFIG, ikev2.CA_CERT, ikev2.SERVER_CERT, ikev2.SERVER_KEY}
        files = [row for row in files if row[0] in allowed]
        changes = sum(hashlib.sha256(raw).hexdigest() != review.before[path] for path, raw, _ in files)
    if changes or terminate:
        rows = [
            dict(path=path, data=base64.b64encode(raw).decode('ascii'), mode=mode)
            for path, raw, mode in files
        ]
        done = await _remote(
            access,
            dict(
                action='apply' if installing else 'sync',
                files=rows,
                before={path: review.before[path] for path, _, _ in files},
                packages=list(review.packages),
                issue_certificate=any(row['action'] == 'issue_certificate' for row in review.changes),
                cert_mode=plan.cert_mode,
                domain=plan.domain,
                firewall=ikev2.render_firewall(plan),
                terminate=list(terminate),
            ),
            on_progress=on_progress,
            timeout=timeout,
        )
        result.update(state='installed', changes=changes, terminated=done.get('terminated') or [])
        if done.get('firewall') is not True:
            result['warnings'].append('firewall_failed')
    return result


async def install(access, plan, *, confirm, terminate=(), on_progress=None, timeout=600) -> dict:
    """Apply a previously reviewed IKEv2 plan. Re-running on an up-to-date server does nothing."""
    review = await preview(access, plan)
    if type(confirm) is not str or confirm != review.confirm:
        raise UnblockError('review_changed')
    return await _apply(access, plan, review, installing=True, terminate=terminate,
                        on_progress=on_progress, timeout=timeout)


async def sync(access, plan, *, terminate=(), on_progress=None, timeout=180) -> dict:
    """Update device credentials on an already installed server and drop revoked sessions."""
    review = await preview(access, plan)
    return await _apply(access, plan, review, installing=False, terminate=terminate,
                        on_progress=on_progress, timeout=timeout)


async def status(access, plan=None, *, timeout=60) -> dict:
    """Query the remote strongSwan service and compare its loaded config to `plan`."""
    done = await _remote(access, dict(action='status'), timeout=timeout)
    result = {
        key: done.get(key)
        for key in ('installed', 'unit', 'active', 'enabled', 'restarts', 'backups',
                    'cert_present', 'active_sessions')
    }
    if plan is not None:
        expected_cfg = hashlib.sha256(ikev2.render_swanctl(plan)).hexdigest()
        # Renewing a private-CA leaf leaves swanctl.conf byte-for-byte unchanged.
        current = done.get('config') == expected_cfg and done.get('cert_present') is True
        if plan.cert_mode == 'ca':
            expected_cert = hashlib.sha256(plan.server_certificate.encode('ascii')).hexdigest()
            current = current and done.get('certificate') == expected_cert
        result.update(
            current=current,
            listening=sorted(done.get('listening') or ()) == ['udp/4500', 'udp/500'],
            busy=done.get('busy') or [],
            firewall=not done.get('firewall'),
        )
    return result


async def uninstall(access, *, timeout=180) -> dict:
    """Terminate sessions and remove everything created by this installer."""
    done = await _remote(access, dict(action='remove'), timeout=timeout)
    left = [str(path)[:200] for path in done.get('left') or []][:16]
    return dict(state='removed' if done.get('removed') else 'absent', left=left)
