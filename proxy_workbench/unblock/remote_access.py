"""A computer that is reached from elsewhere: keep the way in while a VPN takes the whole computer.

The kill switch lets nothing past the VPN that goes to a public address, and the answers of the SSH server do go
there. Whoever works over SSH would lock himself out, and after a start with the system nobody could get in at all.
So the ports of the SSH server are found here, and `elevated_linux` lets their answers pass. The address of the
person does not matter: a changed one still gets in.

Everything here only reads: the environment, and `/proc` of Linux.
"""
from __future__ import annotations

from contextlib import suppress
import ipaddress
import os
from pathlib import Path
import sys


_SERVERS = ('sshd', 'sshd-session', 'sshd-auth', 'dropbear')
_WORDS = ('SSH_CONNECTION', 'SSH_CLIENT', 'SSH_TTY')


def _login(environ):
    """(address of the client, port of this server) as sshd tells its session, or None."""
    words = environ.get('SSH_CONNECTION', '').split()
    with suppress(ValueError, IndexError):
        client, port = ipaddress.ip_address(words[0].partition('%')[0]), int(words[3])
        if 0 < port < 65536:
            return getattr(client, 'ipv4_mapped', None) or client, port
    return None


def _environment(proc, number):
    with suppress(OSError):
        rows = (row.partition(b'=') for row in (proc / str(number) / 'environ').read_bytes().split(b'\0'))
        return {name.decode('utf-8', 'replace'): value.decode('utf-8', 'replace') for name, _, value in rows}
    return {}


def _above(proc, number):
    """Every process above this one, as (number, name). `sudo` hides the session of SSH, but not who started it."""
    for _ in range(64):
        try:
            text = (proc / str(number) / 'stat').read_text('utf-8', 'replace')
        except OSError:
            return
        name, _, rest = text.partition('(')[2].rpartition(')')
        yield number, name
        words = rest.split()
        number = int(words[1]) if len(words) > 1 and words[1].isdigit() else 0
        if number < 2:
            return


def login(environ=None, *, proc=Path('/proc')):
    """(whether this terminal came over SSH, address of the client or None, port of the server or None)."""
    environ = os.environ if environ is None else environ
    if found := _login(environ):
        return True, *found
    over_ssh = any(environ.get(name) for name in _WORDS)
    for number, name in _above(proc, os.getpid()):
        if name in _SERVERS:
            return True, None, None
        if found := _login(_environment(proc, number)):
            return True, *found
    return over_ssh, None, None


def _listening(proc):
    """The numbers of the listening TCP sockets of this computer -> the port."""
    found = {}
    for name in ('tcp', 'tcp6'):
        with suppress(OSError):
            for row in (proc / 'net' / name).read_text('ascii', 'replace').splitlines()[1:]:
                words = row.split()
                if len(words) > 9 and words[3] == '0A':
                    with suppress(ValueError):
                        found[words[9]] = int(words[1].rpartition(':')[2], 16)
    return found


def ssh_ports(*, proc=Path('/proc')):
    """The ports on which an SSH server of this computer waits. Another person's processes need the administrator."""
    sockets, found = _listening(proc), set()
    if not sockets:
        return []
    with suppress(OSError):
        for entry in os.scandir(proc):
            if not entry.name.isdigit():
                continue
            with suppress(OSError):
                if (proc / entry.name / 'comm').read_text('utf-8', 'replace').strip() not in _SERVERS:
                    continue
                for link in os.scandir(proc / entry.name / 'fd'):
                    with suppress(OSError):
                        target = os.readlink(link.path)
                        if target.startswith('socket:[') and target[8:-1] in sockets:
                            found.add(sockets[target[8:-1]])
    return sorted(found)


def answers(chosen=(), environ=None, *, platform=None, proc=Path('/proc')):
    """What a connection of the whole computer must keep reachable: (ports, code of a refusal or None).

    `chosen` are the ports that the person has named. A refusal is only for somebody who sits at the other end of an
    SSH session and would lose it.
    """
    over_ssh, client, port = login(environ, proc=proc)
    if (platform or sys.platform) != 'linux':
        # Nowhere else can the answers be told apart, and only a client of the same network is safe.
        lost = over_ssh and (client is None or client.is_global)
        return [], 'remote_login_lost' if lost or chosen else None
    ports = sorted({*chosen, *([port] if port else []), *ssh_ports(proc=proc)})
    return ports, 'remote_port_unknown' if over_ssh and not ports else None
