"""Small standard-library program sent over the pinned SSH channel.

Each generation has its own two systemd instances. Adding one never restarts
the other. Only the administrator installs files and changes firewall rules.
"""
from proxy_workbench.base.branding import SOURCES_URL
from . import install, server
from .strong_plan import NAME

SETTINGS = '/etc/' + NAME
PROGRAMS = '/usr/local/lib/' + NAME
UNITS = '/etc/systemd/system/'
TIMER = NAME + '-update.timer'


def units():
    before = '+/usr/bin/python3 -I ' + PROGRAMS + '/worker.py firewall'
    result = {}
    for suffix, command in (
        ('', f'mihomo -d /var/lib/{NAME}-%i -f {SETTINGS}/%i.json'),
        ('-awg', f'awg {SETTINGS}/%i.awg'),
    ):
        result[NAME + suffix + '@.service'] = server._unit(
            account=NAME, state=NAME + suffix + '-%i', before=before, command=PROGRAMS + '/' + command).decode()
    result[NAME + '-update.service'] = f'''[Unit]
Description=Check the Proxy Workbench server core
After=network-online.target
[Service]
Type=oneshot
UMask=0077
ProtectHome=yes
PrivateTmp=yes
TimeoutStartSec=20min
ExecStart=/usr/bin/python3 -I {PROGRAMS}/worker.py update
'''
    result[TIMER] = f'''[Unit]
Description=Daily Proxy Workbench server core check
[Timer]
OnCalendar=daily
RandomizedDelaySec=1h
Persistent=true
[Install]
WantedBy=timers.target
'''
    return result


def program():
    settings = dict(install._REMOTE, ACCOUNT=NAME, MARK=NAME, TABLE=NAME.replace('-', '_'),
                    SETTINGS=SETTINGS, PROGRAMS=PROGRAMS, FIREWALL=SETTINGS + '/firewall.json',
                    RECORD=SETTINGS + '/installed.json', UNITS=UNITS, TEMPLATES=units(), TIMER=TIMER,
                    VERSION=server.core_version(), CORES=install._cores(),
                    MANIFEST=SOURCES_URL.rsplit('/', 1)[0] + '/vpn-cores.json')
    constants = ''.join(f'{key} = {value!r}\n' for key, value in settings.items())
    return (constants + server.firewall_program(NAME) + install._HELPERS + _CODE + _MAIN).encode('ascii')


_CODE = r'''
def read(path):
    info = os.lstat(at(path))
    require(stat.S_ISREG(info.st_mode) and info.st_uid == UID and info.st_size <= 65536, 'unsafe_path')
    with open(at(path), 'rb') as stream:
        return json.loads(stream.read(65537))


def record():
    try:
        row = read(RECORD)
    except FileNotFoundError:
        return None
    require(type(row) is dict and set(row) == {'sets', 'auto', 'version'}
            and type(row['sets']) is list and 1 <= len(row['sets']) <= 2
            and all(type(pair) is list and len(pair) == 2 and
                    all(type(p) is int and 1 <= p <= 65535 for p in pair) for pair in row['sets'])
            and len({p for pair in row['sets'] for p in pair}) == 2 * len(row['sets'])
            and type(row['auto']) is bool and re.fullmatch(r'v\d{1,5}\.\d{1,5}\.\d{1,5}', row['version']),
            'invalid_plan')
    return row


def save(path, data):
    write(path, json.dumps(data).encode(), 0o600)


def names(pair):
    return [MARK + suffix + '@' + str(pair[0]) + '.service' for suffix in ('', '-awg')]


def files(pair):
    return [SETTINGS + '/' + str(pair[0]) + suffix for suffix in ('.json', '.awg')]


def ready(pair, only_core=False):
    for unit, ports in zip(names(pair), [[('tcp', pair[0]), ('udp', pair[0])], [('udp', pair[1])]]):
        result = tool('systemctl', 'show', '-p', 'MainPID', '--value', unit)
        if not result or result.returncode or not result.stdout.strip().isdigit():
            return False
        pid = int(result.stdout.strip())
        if not pid or len(split_ports(ports, dict(pid=pid))[0]) != len(ports):
            return False
        if only_core:
            break
    return True


def wait_ready(pair, only_core=False):
    end = time.monotonic() + START_SECONDS
    while time.monotonic() < end:
        if ready(pair, only_core):
            return
        time.sleep(0.2)
    raise Stop('start_failed')


def check(pair, binary):
    run('config_rejected', 'runuser', '-u', ACCOUNT, '--', at(binary), '-t',
        '-d', at('/var/lib/' + MARK + '-' + str(pair[0])), '-f', at(files(pair)[0]))


def discard(pair):
    for path in files(pair):
        for suffix in ('', '.new'):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(at(path + suffix))
    for label in ('', '-awg'):
        path = at('/var/lib/' + MARK + label + '-' + str(pair[0]))
        if os.path.isdir(path):
            shutil.rmtree(path)


def remove_files(created):
    paths = [UNITS + name for name in TEMPLATES]
    paths += [FIREWALL, RECORD, '/var/lib/systemd/timers/stamp-' + TIMER]
    paths += [PROGRAMS + '/' + name for name in ('mihomo', 'mihomo.old', 'awg', 'worker.py')]
    if os.path.isdir(at(PROGRAMS)):
        paths += [PROGRAMS + '/' + name for name in os.listdir(at(PROGRAMS))
                  if re.fullmatch(r'mihomo-v[0-9]+\.[0-9]+\.[0-9]+(?:\.new)?', name)]
    if created and account() is not None:
        run('account_failed', 'userdel', ACCOUNT)
    for path in paths:
        for suffix in ('', '.new'):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(at(path + suffix))
    run('service_failed', 'systemctl', 'daemon-reload')
    for folder_name in (PROGRAMS, SETTINGS):
        with contextlib.suppress(FileNotFoundError):
            if not os.listdir(at(folder_name)):
                os.rmdir(at(folder_name))


def apply_firewall(rules):
    require(firewall_limits() and firewall_apply(rules), 'firewall_failed')
    save(FIREWALL, rules)


def timer(enable):
    run('timer_failed', 'systemctl', 'enable' if enable else 'disable', '--now', TIMER)


def fresh_paths():
    require(not any(os.path.lexists(at(path)) for path in
                    [PROGRAMS, SETTINGS] + [UNITS + name for name in TEMPLATES])
            and account() is None, 'already_installed')


def bootstrap(target, request, binary):
    folder(SETTINGS, 0o711)
    folder(PROGRAMS, 0o755)
    install_core(target, None)
    os.replace(at(core_path()), at(PROGRAMS + '/mihomo'))
    require(hashlib.sha256(binary).hexdigest() == request['awg_sha256'], 'core_mismatch')
    write(PROGRAMS + '/awg', binary, 0o755)
    write(PROGRAMS + '/worker.py', request['worker'].encode('ascii'), 0o600)
    for name, body in TEMPLATES.items():
        write(UNITS + name, body.encode('ascii'), 0o644)
    run('service_failed', 'systemctl', 'daemon-reload')


def add(previous, request, binary):
    pair = request['pair']
    require(type(pair) is list and len(pair) == 2 and all(type(p) is int and 1 <= p <= 65535 for p in pair)
            and pair[0] != pair[1] and (not previous or not set(pair).intersection(previous['sets'][0])),
            'port_conflict')
    require(not previous or len(previous['sets']) == 1, 'finish_rotation_first')
    require(not split_ports([('tcp', pair[0]), ('udp', pair[0]), ('udp', pair[1])], dict(pid=0))[1], 'port_busy')
    for path in files(pair) + ['/var/lib/' + MARK + suffix + '-' + str(pair[0]) for suffix in ('', '-awg')]:
        require(not os.path.lexists(at(path)), 'unsafe_path')
    old = read(FIREWALL) if previous else NOTHING
    if not previous:
        fresh_paths()
    created = started = changing_rules = False
    try:
        if not previous:
            bootstrap(request['target'], request, binary)
            run('account_failed', 'useradd', '--system', '--user-group', '--no-create-home',
                '--home-dir', '/nonexistent', '--shell', '/usr/sbin/nologin', ACCOUNT)
            created = True
        owner = account()
        require(owner and owner[0] and owner[1], 'account_failed')
        folder('/var/lib/' + MARK + '-' + str(pair[0]), 0o700, owner)
        for path, data in zip(files(pair), request['configs']):
            write(path, json.dumps(data).encode(), 0o640, (UID, owner[1]))
        check(pair, PROGRAMS + '/mihomo')
        changing_rules = True
        apply_firewall(request['rules'])
        started = True
        run('start_failed', 'systemctl', 'enable', '--now', *names(pair))
        wait_ready(pair)
        row = previous or dict(sets=[], auto=False, version=VERSION)
        save(RECORD, dict(row, sets=[pair] + row['sets']))
    except Exception:
        if started:
            tool('systemctl', 'disable', '--now', *names(pair))
        discard(pair)
        if previous and changing_rules:
            apply_firewall(old)
        if not previous:
            if changing_rules:
                firewall_apply(NOTHING)
            remove_files(created)
        raise


def retire(row, request):
    both = row['sets']
    require(len(both) == 2, 'no_rotation')
    keep, gone = both if request['action'] == 'finish' else reversed(both)
    require(ready(keep), 'start_failed')
    old = read(FIREWALL)
    try:
        run('service_failed', 'systemctl', 'disable', '--now', *names(gone))
        apply_firewall(request['rules'])
        save(RECORD, dict(row, sets=[keep]))
    except Exception:
        try:
            apply_firewall(old)
        finally:
            run('restore_failed', 'systemctl', 'enable', '--now', *names(gone))
        raise
    discard(gone)


def erase(row):
    timer(False)
    for pair in row['sets']:
        run('service_failed', 'systemctl', 'disable', '--now', *names(pair))
    require(firewall_apply(NOTHING), 'firewall_failed')
    for pair in row['sets']:
        discard(pair)
    remove_files(True)


def version(value):
    require(type(value) is str and re.fullmatch(r'v[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}', value), 'invalid_pin')
    return tuple(map(int, value[1:].split('.')))


def new_pin(doc, current, target):
    value = doc['version']
    if version(value) <= version(current):
        return None
    pin = doc['compatible' if target.endswith('-compatible') else 'targets'][target]
    archive = 'mihomo-%s-%s.gz' % (target, value)
    require(pin['archive'] == archive and type(pin['size']) is int and 0 < pin['size'] <= 256 * 1024**2
            and type(pin['archive_size']) is int and 0 < pin['archive_size'] <= 64 * 1024**2
            and all(re.fullmatch('[a-f0-9]{64}', pin[key]) for key in ('sha256', 'archive_sha256')), 'invalid_pin')
    return dict(pin, url='https://github.com/MetaCubeX/mihomo/releases/download/' + value + '/' + archive)


def update(row, target):
    global VERSION, CORES
    if not row or not row['auto']:
        return
    import urllib.request
    with urllib.request.urlopen(MANIFEST, timeout=30) as reply:
        require(reply.geturl() == MANIFEST, 'invalid_pin')
        raw = reply.read(65537)
    require(len(raw) <= 65536, 'invalid_pin')
    doc = json.loads(raw)
    pin = new_pin(doc, row['version'], target)
    if not pin:
        return
    VERSION, CORES = doc['version'], {target: pin}
    active, backup = PROGRAMS + '/mihomo', PROGRAMS + '/mihomo.old'
    try:
        install_core(target, None)
        for pair in row['sets']:
            check(pair, core_path())
        os.link(at(active), at(backup))
        try:
            os.replace(at(core_path()), at(active))
            for pair in row['sets']:
                run('start_failed', 'systemctl', 'restart', names(pair)[0])
                wait_ready(pair, True)
            save(RECORD, dict(row, version=VERSION))
        except Exception:
            os.replace(at(backup), at(active))
            for pair in row['sets']:
                run('restore_failed', 'systemctl', 'restart', names(pair)[0])
                wait_ready(pair, True)
            raise
    finally:
        for path in (core_path(), backup):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(at(path))


def main():
    require(sys.platform == PLATFORM and os.geteuid() == UID, 'linux_root_required')
    os.umask(0o077)
    if sys.argv[1:] == ['firewall']:
        with open(at(FIREWALL), 'rb') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            require(firewall_limits() and firewall_apply(read(FIREWALL)), 'firewall_failed')
        return {}
    target = system()['target']
    if sys.argv[1:] == ['update']:
        request = dict(action='update')
    else:
        signal.alarm(900)
        request = json.loads(sys.stdin.buffer.readline(524289))
    action = request['action']
    if action == 'inspect':
        return dict(target=target, state=record(), limited=firewall_limits())
    binary = b''
    if action == 'install':
        require(0 < request['blob'] <= 32 * 1024**2, 'invalid_request')
        binary = sys.stdin.buffer.read(request['blob'])
        require(len(binary) == request['blob'], 'transfer_incomplete')
    signal.alarm(0)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    lock = at('/run/' + MARK + '.lock')
    fd = os.open(lock, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop('busy')
        row = record()
        if action == 'update':
            update(row, target)
            return {}
        require(request['before'] == row and request['target'] == target, 'review_changed')
        require((row is None) == (action == 'install'), 'invalid_request')
        if action in ('install', 'rotate'):
            add(row, request, binary)
        elif action in ('finish', 'rollback'):
            retire(row, request)
        elif action == 'remove':
            erase(row)
            os.unlink(lock)
        elif action in ('updates-on', 'updates-off'):
            enable = action == 'updates-on'
            timer(enable)
            try:
                save(RECORD, dict(row, auto=enable))
            except Exception:
                timer(row['auto'])
                raise
        else:
            raise Stop('invalid_request')
    return dict(applied=True)
'''

_MAIN = r'''
try:
    say(done=main())
except Exception as error:
    say(error=error.code if isinstance(error, Stop) else 'server_error')
    sys.exit(1)
'''
