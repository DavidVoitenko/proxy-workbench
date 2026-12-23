"""A computer that is reached from elsewhere: keep the way in while a VPN takes the whole computer.

The kill switch lets nothing past the VPN that goes to a public address, and the answers of the SSH server do go
there. Whoever works over SSH would lock himself out, and after a start with the system nobody could get in at all.
So the ports of the SSH server are found here, and `elevated_linux` lets their answers pass. The address of the
person does not matter: a changed one still gets in.

Whoever comes in through another VPN (WireGuard, Tailscale) is refused: the packets of that VPN itself go to a public
address, usually as UDP, and no port of the SSH server keeps them.

Everything here only reads: the environment, and `/proc` of Linux.
"""
from __future__ import annotations

from contextlib import suppress
import ipaddress
import os
from pathlib import Path
import sys

from ..nodes.model import UnblockError


_SERVERS = ('sshd', 'sshd-session', 'sshd-auth', 'dropbear')
_WORDS = ('SSH_CONNECTION', 'SSH_CLIENT', 'SSH_TTY')
_USUAL = 22


def _login(environ):
    """(address of the client, port and address of this server) as sshd tells its session, or None."""
    words = environ.get('SSH_CONNECTION', '').split()
    with suppress(ValueError, IndexError):
        client, here = (ipaddress.ip_address(words[place].partition('%')[0]) for place in (0, 2))
        if 0 < (port := int(words[3])) < 65536:
            return getattr(client, 'ipv4_mapped', None) or client, port, getattr(here, 'ipv4_mapped', None) or here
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
    """(whether this terminal came over SSH, address of the client, port and address of the server or None for each)."""
    environ = os.environ if environ is None else environ
    if found := _login(environ):
        return True, *found
    over_ssh = any(environ.get(name) for name in _WORDS)
    for number, name in _above(proc, os.getpid()):
        if name in _SERVERS:
            return True, None, None, None
        if found := _login(_environment(proc, number)):
            return True, *found
    return over_ssh, None, None, None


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
    """The ports on which an SSH server of this computer waits. Another person's processes need the administrator.

    Where systemd waits in the place of sshd (`ssh.socket`), only the usual port tells what it is for.
    """
    sockets = _listening(proc)
    found = {_USUAL} & {*sockets.values()}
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


def _tunnelled(address):
    from .elevated import behind_tunnel
    return sys.platform == 'linux' and behind_tunnel(address)


def answers(chosen=(), environ=None, *, platform=None, proc=Path('/proc')):
    """What a connection of the whole computer must keep reachable: (ports, code of a refusal or None).

    `chosen` are the ports that the person has named. A refusal is only for somebody who sits at the other end of an
    SSH session and would lose it.
    """
    over_ssh, client, port, here = login(environ, proc=proc)
    if (platform or sys.platform) != 'linux':
        # Nowhere else can the answers be told apart, and only a client of the same network is safe.
        lost = over_ssh and (client is None or client.is_global)
        return [], 'remote_login_lost' if lost or chosen else None
    if here is not None and _tunnelled(here):
        return [], 'remote_login_tunnel'
    ports = sorted({*chosen, *([port] if port else []), *ssh_ports(proc=proc)})
    return ports, 'remote_port_unknown' if over_ssh and not ports else None


def kept(chosen, closed):
    """The ports that stay reachable behind a VPN of the whole computer. Raises when the person would lose his way in.

    `closed` is the kill switch. Without it the answers of this computer pass anyway, and an unknown port is no harm.
    """
    ports, refusal = answers(chosen)
    if refusal and (closed or refusal != 'remote_port_unknown'):
        raise UnblockError(refusal)
    return ports
