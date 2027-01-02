"""Run a real ssh-port session through Windows OpenSSH on a disposable machine.

A temporary standard account uses the installed ssh.exe. A second sshd service
with its own configuration, keys and port accepts only that account and only
one destination. Both public-looking addresses are loopback aliases, so the
session never leaves the machine. The regular sshd service is not touched, and
the folder and the registry key that every sshd creates are put back.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_tun import (
    LOCAL, NODE_IP, SERVICE_NAME, TARGET_IP, Authority, CheckFailed, Machine, Service, add_alias, add_trust,
    disposable, fetch, finish, require, wait, windows_tool,
)
from windows_login import child_main, create_account, grant, run_child, stage

SSH_PORT = 22022
SERVICE_PORT = 8443
SESSION_SECONDS = 45
LIMIT = 1500  # the optional Windows component alone can take ten minutes
_CAPABILITY = 'OpenSSH.Server~~~~0.0.1.0'
_SYSTEM, _ADMINS = '*S-1-5-18', '*S-1-5-32-544'
_CREATE_NO_WINDOW = 0x08000000
# sshd adds its default folder, host keys and an empty registry key on every start as a service.
_REMOVE_NEW = ('import pathlib, shutil, sys\nroot, existed, *kept = sys.argv[1:]\nroot = pathlib.Path(root)\n'
               'for path in root.iterdir() if root.exists() else ():\n'
               '    if path.name not in kept:\n'
               '        shutil.rmtree(path) if path.is_dir() else path.unlink()\n'
               'if existed == "new" and root.exists(): root.rmdir()')
_REMOVE_KEY = ('import contextlib, winreg\nwith contextlib.suppress(FileNotFoundError):\n'
               '    winreg.DeleteKeyEx(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\\\OpenSSH", winreg.KEY_WOW64_64KEY)')


# ---------------------------------------------------------------- the server side

def key_pair():
    """An Ed25519 key in the OpenSSH format, and its public half."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
                                serialization.NoEncryption()).decode('ascii')
    public = key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
    return private, public.decode('ascii')


def sshd_config(folder, user, *, address=NODE_IP, port=SSH_PORT, target=f'{TARGET_IP}:{SERVICE_PORT}'):
    base = Path(folder).as_posix()
    return '\n'.join((
        f'Port {port}', f'ListenAddress {address}', f'HostKey {base}/host_key',
        f'AuthorizedKeysFile {base}/authorized_keys', f'AllowUsers {user}', 'PubkeyAuthentication yes',
        'PasswordAuthentication no', 'KbdInteractiveAuthentication no', 'AuthenticationMethods publickey',
        'StrictModes yes', 'PermitTTY no', 'GatewayPorts no', 'AllowTcpForwarding local',
        f'PermitOpen {target}', 'LogLevel VERBOSE', ''))


def _tool(name):
    return Path(windows_tool('OpenSSH')) / name


def install_server(machine):
    """Windows Server 2025 ships sshd. Older images need the optional Windows component."""
    require(_tool('ssh.exe').is_file(), 'ssh_client_missing')
    if _tool('sshd.exe').is_file():
        return 'present'
    dism = [windows_tool('dism.exe'), '/online', '/quiet', '/norestart', f'/capabilityname:{_CAPABILITY}']
    machine.change('server', [*dism, '/add-capability'], [[*dism, '/remove-capability']], seconds=600)
    require(_tool('sshd.exe').is_file(), 'ssh_server_missing')
    return 'installed'


def _banner(address, port):
    with suppress(OSError), socket.create_connection((address, port), timeout=2) as sock:
        return sock.recv(64).startswith(b'SSH-2.0-')


def start_server(machine, account, folder):
    """A second service. sshd needs the SYSTEM account to sign in another user with a key."""
    home = folder / 'sshd'
    home.mkdir()
    grant(home, f'{_SYSTEM}:(OI)(CI)F', f'{_ADMINS}:(OI)(CI)F')
    host_private, host_public = key_pair()
    private, public = key_pair()
    for name, text, extra in (('host_key', host_private, ()), ('authorized_keys', public + '\n',
                                                              (f'*{account.sid}:R',)),
                              ('sshd_config', sshd_config(home, account.name), ())):
        path = home / name
        path.write_text(text, encoding='ascii', newline='\n')
        # sshd refuses files that somebody else owns or can change.
        grant(path, f'{_SYSTEM}:F', f'{_ADMINS}:F', *extra)
        done = subprocess.run([windows_tool('icacls.exe'), str(path), '/setowner', _ADMINS],
                              capture_output=True, timeout=60)
        require(done.returncode == 0, 'owner_not_set')

    data = Path(os.environ['ProgramData']) / 'ssh'
    kept = ['old', *(path.name for path in data.iterdir())] if data.exists() else ['new']
    machine.change('server_data', [], [[sys.executable, '-c', _REMOVE_NEW, str(data), *kept]], attempts=5)
    key = subprocess.run([windows_tool('reg.exe'), 'query', r'HKLM\SOFTWARE\OpenSSH'], capture_output=True, timeout=30)
    if key.returncode:
        machine.change('server_key', [], [[sys.executable, '-c', _REMOVE_KEY]])
    service, control = 'pwb-sshd-' + secrets.token_hex(3), windows_tool('sc.exe')
    command = f'{_tool("sshd.exe")} -f {home.as_posix()}/sshd_config -E {home.as_posix()}/sshd.log'
    machine.change('service', [control, 'create', service, 'type=', 'own', 'start=', 'demand', 'binPath=', command],
                   [[control, 'delete', service]], attempts=5)
    machine.change('service_run', [control, 'start', service], [[control, 'stop', service]])
    try:
        wait(lambda: _banner(NODE_IP, SSH_PORT), 'ssh_server_unavailable', 30)
    except CheckFailed as exc:
        exc.detail = server_log(home)
        raise
    return home, private, f'[{NODE_IP}]:{SSH_PORT} {host_public}\n'


def server_log(home):
    with suppress(OSError):
        return (home / 'sshd.log').read_bytes()[-6000:].decode('utf-8', 'replace')
    return ''


# ---------------------------------------------------------------- the standard user's side

def _exactly(sock, size):
    data = b''
    while len(data) < size:
        block = sock.recv(size - len(data))
        if not block:
            break
        data += block
    return data


def socks(port, password, host, service):
    """RFC 1928 and 1929 by hand. Return the open socket or the refusal code."""
    sock = socket.create_connection((LOCAL, port), timeout=15)
    try:
        sock.sendall(b'\x05\x01\x02')
        require(_exactly(sock, 2) == b'\x05\x02', 'socks_method')
        user, secret = b'workbench', password.encode('ascii')
        sock.sendall(b'\x01' + bytes([len(user)]) + user + bytes([len(secret)]) + secret)
        status = _exactly(sock, 2)
        if status != b'\x01\x00':
            sock.close()
            return 'login_refused' if status[:1] == b'\x01' else 'socks_closed'
        name = host.encode('ascii')
        sock.sendall(b'\x05\x01\x00\x03' + bytes([len(name)]) + name + struct.pack('!H', service))
        reply = _exactly(sock, 10)
        if reply[:2] != b'\x05\x00':
            sock.close()
            return f'refused_{reply[1]}' if len(reply) > 1 else 'socks_closed'
        return sock
    except BaseException:
        sock.close()
        raise


class Session:
    """The installed command line as a separate process, exactly as a user starts it."""

    def __init__(self, command, arguments):
        self.command, self.arguments = command, arguments
        self.password = secrets.token_urlsafe(24)
        self.child = None

    def once(self, *extra):
        done = subprocess.run([*self.command, *self.arguments, *extra], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)
        lines = (done.stdout if done.returncode == 0 else done.stderr).splitlines()
        require(len(lines) == 1, 'cli_output', done.stdout + done.stderr[-1000:])
        return done.returncode, json.loads(lines[0])

    def start(self, *extra):
        code, preview = self.once(*extra)
        require(code == 0 and preview.get('state') == 'preview' and preview.get('system_routes') is False,
                'preview_failed', json.dumps(preview))
        flags = dict(creationflags=_CREATE_NO_WINDOW) if os.name == 'nt' else {}
        self.child = subprocess.Popen(
            [*self.command, *self.arguments, *extra, '--confirm-owner', '--confirm', preview['confirm'],
             '--password-stdin'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, **flags)
        with self.child.stdin as stream:
            stream.write(self.password + '\n')
        event = self.event()
        require(event.get('state') == 'listening' and event.get('host') == LOCAL, 'port_not_opened',
                json.dumps(event))
        return event['port']

    def event(self):
        line = self.child.stdout.readline()
        require(line, 'session_ended')
        return json.loads(line)

    def close(self):
        if self.child is not None:
            if self.child.poll() is None:
                self.child.kill()
            self.child.wait(timeout=15)
            self.child.stdout.close()


def ssh_processes():
    done = subprocess.run([windows_tool('tasklist.exe'), '/fo', 'csv', '/nh', '/fi', 'IMAGENAME eq ssh.exe'],
                          capture_output=True, timeout=30)
    return set(re.findall(rb'"ssh\.exe","(\d+)"', done.stdout))


def _refusal(port, password, host, service):
    reply = socks(port, password, host, service)
    if isinstance(reply, str):
        return reply
    reply.close()
    return 'accepted'


def _approved(session, port):
    sock = socks(port, session.password, SERVICE_NAME, SERVICE_PORT)
    require(not isinstance(sock, str), 'approved_service_refused', str(sock))
    return sock


def _get(session, port, root, answers):
    path = '/' + answers['path']
    with _approved(session, port) as sock:
        status, body = fetch(sock, SERVICE_NAME, root, path)
    require(status.startswith('HTTP/1.1 200') and body == answers['body'], 'wrong_answer', status)


def exercise(command, arguments, root, answers, *, processes=ssh_processes, seconds=SESSION_SECONDS, one_client=False):
    """One complete session and one killed session. Windows starts a client for each connection, the others `one_client`."""
    before = processes()
    session = Session(command, [*arguments, '--seconds', str(seconds)])
    try:
        port = session.start('--check-https')
        measured = session.event()
        require(measured.get('state') == 'https' and measured['check']['result'] == 'passed'
                and measured['check']['status'] == 200, 'built_in_check_failed', json.dumps(measured))
        _get(session, port, root, answers)
        require(_refusal(port, 'x' * 32, SERVICE_NAME, SERVICE_PORT) == 'login_refused', 'wrong_password_accepted')
        require(_refusal(port, session.password, 'other.pwb-check.test', SERVICE_PORT) == 'refused_2',
                'other_name_accepted')
        require(_refusal(port, session.password, SERVICE_NAME, 443) == 'refused_2', 'other_port_accepted')
        if not one_client:
            wait(lambda: processes() <= before, 'ssh_client_left', 15, .3)
        require(session.event().get('state') == 'closed' and session.child.wait(timeout=20) == 0, 'close_failed')
        with suppress(ConnectionRefusedError):
            socket.create_connection((LOCAL, port), timeout=10).close()
            raise CheckFailed('port_left_open')
        wait(lambda: processes() <= before, 'ssh_client_left', 15, .3)
    finally:
        session.close()

    # A killed command line must not leave an SSH connection behind.
    session = Session(command, [*arguments, '--seconds', '120'])
    try:
        port = session.start()
        with _approved(session, port):
            wait(lambda: processes() - before, 'ssh_client_not_seen', 15, .3)
            session.child.kill()
            wait(lambda: processes() <= before, 'ssh_client_survived', 15, .3)
    finally:
        session.close()
    return dict(built_in_check='passed', https=200, wrong_password='refused', other_name='refused',
                other_port='refused', closed_on_time=True, children_after_kill=0)


def remove(path, *sids):
    done = subprocess.run([windows_tool('icacls.exe'), str(path), '/remove:g', *sids], capture_output=True, timeout=60)
    require(done.returncode == 0, 'access_list_failed', done.stdout[-300:].decode('utf-8', 'replace'))


def private_file(path, text, sid):
    """The documented permissions: the user owns the file and is its only entry."""
    path.write_text(text, encoding='ascii', newline='\n')
    grant(path, f'*{sid}:F')
    # A new profile gives its files entries of their own for these two, and `/inheritance:r` leaves them.
    remove(path, _SYSTEM, _ADMINS)


def as_user(request):
    # Keep private files in the standard account's own profile.
    keys = Path(os.environ['USERPROFILE']) / 'pwb-keys'
    keys.mkdir()
    identity, known = keys / 'identity', keys / 'known_hosts'
    try:
        private_file(identity, request['identity'], request['sid'])
        private_file(known, request['known_hosts'], request['sid'])
        arguments = ['ssh-port', '--server', NODE_IP, '--ssh-port', str(SSH_PORT), '--user', request['user'],
                     '--identity', str(identity), '--server-key', str(known),
                     '--allow', f'{SERVICE_NAME}={TARGET_IP}:{SERVICE_PORT}']
        command = [sys.executable, '-B', '-m', 'proxy_workbench']

        # Real access lists: one additional reader makes the key unusable.
        probe = Session(command, arguments)
        grant(identity, '*S-1-1-0:R', reset=False)
        require(probe.once() == (2, {'code': 'private_identity_required'}), 'shared_key_accepted')
        identity.unlink()
        private_file(identity, request['identity'], request['sid'])

        return dict(ok=True, shared_key='refused',
                    **exercise(command, arguments, request['root'], request['answers']))
    finally:
        # These ACLs exclude both administrators and SYSTEM. Remove the files as their owner.
        identity.unlink(missing_ok=True)
        known.unlink(missing_ok=True)


# ---------------------------------------------------------------- the check

def run():
    disposable(('win32',))
    require(sys.version_info >= (3, 13), 'python_313_required')
    with tempfile.TemporaryDirectory(prefix='pwb-') as work, Machine(limit=LIMIT) as machine:
        server = install_server(machine)
        for address in (NODE_IP, TARGET_IP):
            add_alias(machine, address)
        authority = Authority(work, (SERVICE_NAME,))
        add_trust(machine, authority)
        account = create_account(machine)
        folder = stage(machine, account)
        home, identity, known = start_server(machine, account, folder)
        root = folder / 'root.pem'
        root.write_text(authority.root_pem, encoding='ascii')
        with Service(authority.server, (TARGET_IP, SERVICE_PORT)) as service:
            path = secrets.token_hex(12)
            fields = dict(user=account.name, identity=identity, known_hosts=known, root=str(root),
                          answers=dict(path=path, body=service.answer('/' + path)))
            started = time.monotonic()
            try:
                report = run_child(account, folder, Path(__file__).name, fields, 300)
            finally:
                log = server_log(home)
                print(log, file=sys.stderr)
            # The service saw the built-in GET and ours, both after a key login.
            require([row[1] for row in service.seen] == ['/', '/' + path], 'service_requests_wrong')
        logins = log.count(f'Accepted publickey for {account.name} ')
        require(logins >= 2 or not log, 'server_login_not_recorded')
        report.pop('ok')
    return dict(ok=True, platform='windows', server=server, key_logins=logins,
                seconds=round(time.monotonic() - started), restored=True, **report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--as-user', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.as_user:
        return child_main(args.as_user, as_user)
    return finish('ssh-port through Windows OpenSSH', run)


if __name__ == '__main__':
    raise SystemExit(main())
