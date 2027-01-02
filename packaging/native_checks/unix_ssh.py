"""Run a real ssh-port session through the installed OpenSSH on a disposable Linux or macOS machine.

A second sshd with its own configuration, keys and port accepts only the current ordinary user with one key and only
one destination. Both public-looking addresses are loopback aliases, so the session never leaves the machine. The
service of the system is not touched. Only the check itself trusts the certificate of the test service.

    python packaging/native_checks/unix_ssh.py       # as an ordinary user, the helper process asks sudo
"""
from __future__ import annotations

from contextlib import suppress
import getpass
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_tun import (
    NODE_IP, ROOT, SERVICE_NAME, TARGET_IP, Authority, CheckFailed, Machine, Service, add_alias, disposable, finish,
    require, wait,
)
from windows_ssh import SERVICE_PORT, SSH_PORT, Session, _banner, exercise, key_pair, server_log, sshd_config

SSHD = '/usr/sbin/sshd'
SEPARATION = '/run/sshd'                # sshd on Linux does not start without this empty folder.


def ssh_clients():
    """The process numbers of every ssh client of this user."""
    done = subprocess.run(['ps', '-axo', 'pid=,ucomm='], capture_output=True, text=True, timeout=30, check=True)
    return {row.split()[0] for row in done.stdout.splitlines() if row.split()[1:] == ['ssh']}


def private(path, text, mode=0o600):
    path.write_text(text, encoding='ascii')
    path.chmod(mode)
    return path


def server_config(folder, user, platform):
    """The one of Windows, and what a server without a service manager needs."""
    # Accounts of the machine have a locked password. Without PAM sshd on Linux refuses them even with a key.
    return sshd_config(folder, user) + '\n'.join((
        f'PidFile {folder}/sshd.pid', f'UsePAM {"yes" if platform == "linux" else "no"}', ''))


def start_server(machine, folder, user, public, host_private):
    home = folder / 'sshd'
    home.mkdir(mode=0o700)
    private(home / 'host_key', host_private)
    private(home / 'authorized_keys', public + '\n')
    private(home / 'sshd_config', server_config(home, user, sys.platform))
    private(home / 'sshd.log', '')              # The server writes as root and must not own it.
    if sys.platform == 'linux' and not Path(SEPARATION).exists():
        machine.change('separation', ['/bin/mkdir', '-m', '0755', SEPARATION], [['/bin/rmdir', SEPARATION]])
    end = ('pid=$(cat "$1/sshd.pid" 2>/dev/null) || exit 0; kill "$pid" 2>/dev/null || exit 0; '
           'i=0; while [ -e "$1/sshd.pid" ] && [ "$i" -lt 50 ]; do sleep .1; i=$((i+1)); done; '
           'if [ -e "$1/sshd.pid" ]; then kill -9 "$pid" 2>/dev/null || true; fi')
    machine.change('server', [SSHD, '-f', f'{home}/sshd_config', '-E', f'{home}/sshd.log'], [['/bin/sh', '-c', end, '_', str(home)]])
    try:
        wait(lambda: _banner(NODE_IP, SSH_PORT), 'ssh_server_unavailable', 30)
    except CheckFailed as exc:
        exc.detail = server_log(home)
        raise
    return home


def refuse_other_server(command, arguments, other):
    """Another key than the pinned one: no port may open."""
    changed = list(arguments)
    changed[changed.index('--server-key') + 1] = str(other)
    session = Session(command, changed)
    try:
        session.start()
    except CheckFailed as exc:
        require(exc.code == 'port_not_opened' and json.loads(exc.detail).get('code') == 'ssh_unavailable',
                'other_server_wrong_answer', exc.detail)
    else:
        raise CheckFailed('other_server_accepted')
    finally:
        session.close()


def run():
    disposable(('linux', 'darwin'))
    require(os.getuid() != 0, 'ordinary_user_required')
    require(os.access(SSHD, os.X_OK), 'ssh_server_missing')
    os.chdir(ROOT)
    # sshd accepts keys only in folders that nobody else can change, so not in /tmp.
    with tempfile.TemporaryDirectory(prefix='pwb-ssh-check-', dir=Path.home()) as work, Machine() as machine:
        folder, user = Path(work).resolve(), getpass.getuser()
        for address in (NODE_IP, TARGET_IP):
            add_alias(machine, address)
        authority = Authority(folder, (SERVICE_NAME,))
        previous_cert = os.environ.get('SSL_CERT_FILE')
        os.environ['SSL_CERT_FILE'] = str(authority.root)
        try:
            host_private, host_public = key_pair()
            identity, public = key_pair()
            home = start_server(machine, folder, user, public, host_private)
            key = private(folder / 'identity', identity)
            pinned = private(folder / 'host.pub', host_public + '\n', 0o644)
            other = private(folder / 'other.pub', key_pair()[1] + '\n', 0o644)
            arguments = ['ssh-port', '--server', NODE_IP, '--ssh-port', str(SSH_PORT), '--user', user, '--identity', str(key),
                         '--server-key', str(pinned), '--allow', f'{SERVICE_NAME}={TARGET_IP}:{SERVICE_PORT}']
            command = [sys.executable, '-B', '-m', 'proxy_workbench']

            # A key that others can read is not used at all.
            key.chmod(0o644)
            require(Session(command, arguments).once() == (2, {'code': 'private_identity_required'}), 'shared_key_accepted')
            key.chmod(0o600)

            with Service(authority.server, (TARGET_IP, SERVICE_PORT)) as service:
                started, path = time.monotonic(), secrets.token_hex(12)
                try:
                    refuse_other_server(command, arguments, other)
                    report = exercise(command, arguments, str(authority.root),
                                      dict(path=path, body=service.answer('/' + path)), processes=ssh_clients, one_client=True)
                finally:
                    log = server_log(home)
                    print(log, file=sys.stderr)
                # The service saw the built-in GET and ours, both after a login with the key.
                require([row[1] for row in service.seen] == ['/', '/' + path], 'service_requests_wrong')
            logins = log.count(f'Accepted publickey for {user} ')
            require(logins == 2, 'server_login_not_recorded')
        finally:
            if previous_cert is None:
                os.environ.pop('SSL_CERT_FILE', None)
            else:
                os.environ['SSL_CERT_FILE'] = previous_cert
    return dict(ok=True, platform=sys.platform, key_logins=logins, seconds=round(time.monotonic() - started),
                shared_key='refused', other_server='refused', restored=True, **report)


if __name__ == '__main__':
    raise SystemExit(finish('ssh-port through OpenSSH', run))
