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
MAX = 330 << 20
USER = 'proxy-workbench'
BASE = '/var/lib/proxy-workbench'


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
        if 'proxy_workbench/portable_wheels.py' not in package.namelist():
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
    result = subprocess.run(['/usr/sbin/pct', *args], check=True, capture_output=not foreground,
                            text=True, timeout=None if foreground else 600)
    return '' if foreground else result.stdout.strip()


def deploy(args):
    if not re.fullmatch('[1-9][0-9]{2,8}', args.ctid) or not HASH.fullmatch(args.sha256):
        raise ValueError('invalid CT or hash')
    if args.action == 'install':
        checked(args.bundle, args.sha256, MAX)
    if not args.apply:
        return dict(status='preview', action=args.action, ctid=args.ctid, sha256=args.sha256)
    ct = args.ctid
    config = pct('config', ct, '--current', '1').splitlines()
    if ('unprivileged: 1' not in config or 'ostype: debian' not in config
            or any(re.match(r'(?:mp[0-9]+|lxc\.mount\..*|lxc\.idmap|hookscript|lock):', line)
                   for line in config)
            or pct('status', ct) != 'status: running'):
        raise ValueError('expected running unprivileged Debian CT without extra mounts')
    # Only the trusted local helper is code. The ZIP is transferred as data.
    helper = Path(__file__).with_name('guest.py').read_text(encoding='utf-8')
    uploaded = '-'
    if args.action == 'install':
        uploaded = BASE + '/.incoming-' + secrets.token_hex(16)
        pct('push', ct, str(args.bundle.absolute()), uploaded, '--user', USER, '--perms', '0600')
    command = ('exec', ct, '--', '/usr/sbin/runuser', '-u', USER, '--',
               '/usr/bin/python3', '-I', '-B', '-c', helper, args.action, args.sha256, uploaded)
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
    for action in ('install', 'rollback', 'serve'):
        command = commands.add_parser(action, allow_abbrev=False)
        command.add_argument('--ctid', required=True)
        command.add_argument('--sha256', required=True)
        command.add_argument('--apply', action='store_true', help='allow guest writes, otherwise preview locally')
        if action == 'install':
            command.add_argument('--bundle', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        result = build(args) if args.action == 'build' else deploy(args)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, zipfile.BadZipFile):
        print(json.dumps({'status': 'refused', 'action': args.action}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
