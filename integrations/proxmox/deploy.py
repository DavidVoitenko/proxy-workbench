"""Build a sealed offline bundle, or explicitly deploy one to an existing Debian CT."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import zipfile


APP = re.compile(r'proxy_workbench-[0-9][A-Za-z0-9.]{0,40}-py3-none-any\.whl')
HASH = re.compile('[a-f0-9]{64}')
VERIFIER = re.compile(r'proxy_workbench/(?:[a-z_]+/)*portable_wheels\.py')
RECOVERY_ID = re.compile('[a-f0-9]{32}')
MAX = 330 << 20
USER = 'proxy-workbench'
BASE = '/var/lib/proxy-workbench'
MANAGED = ('deploy', 'recover', 'start', 'stop', 'restart', 'status', 'enable', 'disable')

# Runs as root only inside the selected guest. No input from the archive.
CREATE_USER = """
import os, platform, pwd, subprocess, sys
from pathlib import Path
name = 'proxy-workbench'
home = Path('/var/lib/proxy-workbench')
if (sys.version_info < (3, 11) or platform.freedesktop_os_release().get('ID') != 'debian'
        or os.path.lexists(home) or not Path('/run/systemd/system').is_dir()):
    raise SystemExit(1)
try:
    pwd.getpwnam(name)
except KeyError:
    pass
else:
    raise SystemExit(1)
subprocess.run(['/usr/sbin/useradd', '--system', '--user-group', '--no-create-home',
                '--home-dir', str(home), '--shell', '/usr/sbin/nologin', name], check=True)
account = pwd.getpwnam(name)
if not account.pw_uid or not account.pw_gid or account.pw_dir != str(home):
    raise SystemExit(1)
home.mkdir(mode=0o700)
os.chown(home, account.pw_uid, account.pw_gid, follow_symlinks=False)
"""


def checked(path, expected, limit):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit or not HASH.fullmatch(expected):
        raise ValueError('invalid input')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('hash mismatch')
    return raw


def build(args):
    """The host never imports Workbench or executes any wheel code."""
    if not APP.fullmatch(args.wheel.name) or args.kit.is_symlink() or not args.kit.is_dir():
        raise ValueError('invalid inputs')
    app = checked(args.wheel, args.app_sha256, 64 << 20)
    with zipfile.ZipFile(io.BytesIO(app)) as package:
        # Its folder depends on the release, its name does not.
        if len([name for name in package.namelist() if VERIFIER.fullmatch(name)]) != 1:
            raise ValueError('missing offline verifier')
    lock = checked(args.kit / 'requirements.lock', args.lock_sha256, 65536)
    lines = lock.decode('ascii').splitlines()
    if (not 5 <= len(lines) <= 259 or len(lines) % 2 != 1
            or lines[0] != '# Proxy Workbench offline wheels 1'
            or not re.fullmatch(r'# target cpython-3(1[1-9]|[2-9][0-9])-linux-(x86_64|aarch64)', lines[1])
            or not lines[2].startswith('# roots-sha256 ')):
        raise ValueError('expected a Linux offline kit')
    members = {'requirements.lock': lock,
               'requirements.txt': checked(args.kit / 'requirements.txt', lines[2][15:], 65536)}
    size = 0
    for header, requirement in zip(lines[3::2], lines[4::2]):
        match = re.fullmatch(r'# ([A-Za-z0-9][A-Za-z0-9._+-]{0,239}\.whl)', header)
        pin = re.fullmatch(r'[A-Za-z0-9._-]+==[A-Za-z0-9.!+_-]+ --hash=sha256:([a-f0-9]{64})', requirement)
        if not match or not pin or match[1] in members or APP.fullmatch(match[1]):
            raise ValueError('invalid wheel list')
        data = checked(args.kit / match[1], pin[1], 64 << 20)
        size += len(data)
        if size > 256 << 20:
            raise ValueError('oversized kit')
        members[match[1]] = data
    if {p.name for p in args.kit.iterdir()} != members.keys():
        raise ValueError('unexpected kit files')
    with args.output.open('xb') as stream:
        with zipfile.ZipFile(stream, 'w') as archive:
            for name, data in [(args.wheel.name, app), *sorted(members.items())]:
                archive.writestr(zipfile.ZipInfo(name), data)
    with args.output.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(status='built', sha256=digest, target=lines[1][9:], dependencies=len(members) - 2)


def pct(*args, foreground=False):
    # pct exec can inherit the operator's environment by default.
    result = subprocess.run(['/usr/sbin/pct', *args], check=True, capture_output=not foreground,
                            env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C.UTF-8'},
                            text=True, timeout=None if foreground else 600)
    return '' if foreground else result.stdout.strip()


def deploy(args):
    rollback = args.action == 'rollback' and args.from_sha256 is not None
    recovery_id = args.recovery_id if args.action == 'recover' else None
    if recovery_id is not None and not RECOVERY_ID.fullmatch(recovery_id):
        raise ValueError('invalid recovery ID')
    if rollback and not HASH.fullmatch(args.from_sha256):
        raise ValueError('invalid current release')
    if not re.fullmatch('[1-9][0-9]{2,8}', args.ctid) or (
            args.action not in ('status', 'snapshot') and not HASH.fullmatch(args.sha256)):
        raise ValueError('invalid CT or hash')
    if args.action in ('install', 'deploy'):
        checked(args.bundle, args.sha256, MAX)
    if not args.apply:
        plan = dict(status='preview', action=args.action, ctid=args.ctid, sha256=args.sha256)
        if args.action == 'deploy' and args.create_user:
            plan['create_user'] = USER
        if rollback:
            plan['from_sha256'] = args.from_sha256
        if recovery_id is not None:
            plan['recovery_id'] = recovery_id
        return plan
    ct = args.ctid
    config = pct('config', ct, '--current', '1').splitlines()
    if ('unprivileged: 1' not in config or 'ostype: debian' not in config
            or any(re.match(r'(?:mp[0-9]+|lxc\.mount\..*|lxc\.idmap|hookscript|lock):', line)
                   for line in config)
            or pct('status', ct) != 'status: running'):
        raise ValueError('expected running unprivileged Debian CT without extra mounts')
    # Only the trusted local helper is code. The ZIP is transferred as data.
    helper = Path(__file__).with_name('guest.py').read_text(encoding='utf-8')
    if args.action == 'deploy' and args.create_user:
        pct('exec', ct, '--', '/usr/bin/python3', '-I', '-B', '-S', '-c', CREATE_USER)
    uploaded = '-'
    if args.action in ('install', 'deploy'):
        uploaded = BASE + '/.incoming-' + secrets.token_hex(16)
        pct('push', ct, str(args.bundle.absolute()), uploaded, '--user', USER, '--perms', '0600')
    guest = ('exec', ct, '--', '/usr/sbin/runuser', '-u', USER, '--',
             '/usr/bin/python3', '-I', '-B', '-c', helper)
    if args.action == 'snapshot':
        data = json.loads(pct(*guest, 'snapshot', '-', '-'))
        fields = ('sampled_at', 'available', 'depth', 'capacity')
        if (not isinstance(data, dict) or set(data) != set(fields)
                or any(type(data[k]) is not int or not 0 <= data[k] <= 2**53 - 1 for k in fields)
                or not data['capacity'] or data['depth'] > data['capacity']):
            raise ValueError('invalid snapshot')
        return dict(status='snapshot', **data)
    if args.action in MANAGED or rollback:
        if args.action == 'deploy':
            # A previous interrupted switch takes precedence over staging another release.
            result = json.loads(pct(*guest, 'stage', args.sha256, uploaded))
            if result == {'staged': args.sha256}:
                # This is the guest's login manager. Never call loginctl on the PVE host.
                pct('exec', ct, '--', '/usr/bin/loginctl', 'enable-linger', USER)
                result = json.loads(pct(*guest, 'deploy', args.sha256, '-'))
            elif not isinstance(result, dict) or result.get('status') not in ('restored', 'recovery_failed'):
                raise ValueError('release not staged')
        elif rollback:
            result = json.loads(pct(*guest, 'rollback-managed', args.sha256, args.from_sha256))
        elif recovery_id is not None:
            # Older helpers ignore the last argument to recover. Fail closed on a mixed pair.
            result = json.loads(pct(*guest, 'recover-bound', args.sha256, recovery_id))
        else:
            result = json.loads(pct(*guest, args.action, args.sha256 or '-', '-'))
        if (not isinstance(result, dict)
                or result.get('status') not in ('active', 'inactive', 'failed', 'activating',
                                                'deactivating', 'absent', 'restored', 'recovery_failed')
                or any(type(result.get(key)) is not bool for key in ('enabled', 'ready'))
                or type(result.get('recovery_pending', False)) is not bool
                or any(value is not None and (not isinstance(value, str) or not HASH.fullmatch(value))
                       for value in (result.get('current'), result.get('previous')))):
            raise ValueError('invalid service response')
        report = {key: result[key] for key in ('status', 'current', 'previous', 'enabled', 'ready')}
        if result.get('recovery_pending') is True:
            report['recovery_pending'] = True
            if args.action == 'status' and 'candidate' in result:
                if not HASH.fullmatch(result['candidate']):
                    raise ValueError('invalid pending candidate')
                report['candidate'] = result['candidate']
                if 'recovery_id' in result:
                    if not RECOVERY_ID.fullmatch(result['recovery_id']):
                        raise ValueError('invalid recovery ID')
                    report['recovery_id'] = result['recovery_id']
        if args.action in ('deploy', 'recover') or rollback:
            # A ready service can belong to a different release after rollback.
            report['requested'] = args.sha256
            selected = (report['status'] == 'active' and report['current'] == args.sha256
                        and report['ready'] and not report.get('recovery_pending'))
            if report['status'] in ('restored', 'recovery_failed') and 'candidate' in result:
                if (not HASH.fullmatch(result['candidate'])
                        or result.get('failure') not in ('start', 'readiness', 'activation', 'pending')):
                    raise ValueError('invalid recovery response')
                report.update(candidate=result['candidate'], failure=result['failure'])
            if rollback:
                report['rolled_back'] = selected and report['previous'] in (args.from_sha256, args.sha256)
            elif args.action == 'recover':
                if recovery_id is not None:
                    if result.get('recovery_id') != recovery_id or type(result.get('replayed')) is not bool:
                        raise ValueError('unconfirmed recovery ID')
                    report.update(recovery_id=recovery_id, replayed=result['replayed'])
                report['recovered'] = (report['status'] == 'restored' and report['current'] == report['previous']
                                       and report.get('candidate') == args.sha256 and report.get('failure') == 'pending'
                                       and not report.get('recovery_pending'))
            else:
                report['deployed'] = selected and report['enabled']
        return report
    command = (*guest, args.action, args.sha256, uploaded)
    if args.action == 'serve':
        pct(*command, foreground=True)
        return dict(status='stopped')
    raw = pct(*command)
    result = json.loads(raw)
    if (not isinstance(result, dict) or result.get('current') != args.sha256
            or result.get('status') not in ('activated', 'unchanged')
            or result.get('previous') is not None and not HASH.fullmatch(result['previous'])):
        raise ValueError('invalid guest response')
    return {key: result[key] for key in ('status', 'previous', 'current')}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='action', required=True)
    pack = commands.add_parser('build', allow_abbrev=False)
    for name in ('wheel', 'kit', 'output'):
        pack.add_argument('--' + name, type=Path, required=True)
    for name in ('app-sha256', 'lock-sha256'):
        pack.add_argument('--' + name, required=True)
    for action in ('install', 'rollback', 'serve', 'snapshot', *MANAGED):
        command = commands.add_parser(action, allow_abbrev=False)
        command.add_argument('--ctid', required=True)
        if action in ('status', 'snapshot'):
            command.set_defaults(sha256=None)
        else:
            command.add_argument('--sha256', required=True)
        command.add_argument('--apply', action='store_true', help='contact the guest, otherwise preview locally')
        if action == 'deploy':
            command.add_argument('--create-user', action='store_true',
                                 help='first install only: create a dedicated account in the guest')
        if action == 'rollback':
            command.add_argument('--from-sha256', help='roll back the running service from this release')
        if action == 'recover':
            command.add_argument('--recovery-id', help='bind to the attempt from status and allow confirmation retries')
        if action in ('install', 'deploy'):
            command.add_argument('--bundle', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        result = build(args) if args.action == 'build' else deploy(args)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, zipfile.BadZipFile):
        print(json.dumps({'status': 'refused', 'action': args.action}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    if args.action != 'build' and args.apply:
        if args.action == 'deploy':
            return int(not result['deployed'])
        if args.action == 'recover':
            return int(not result['recovered'])
        if args.action == 'rollback' and args.from_sha256 is not None:
            return int(not result['rolled_back'])
    return int(result['status'] in ('restored', 'recovery_failed'))


if __name__ == '__main__':
    raise SystemExit(main())
