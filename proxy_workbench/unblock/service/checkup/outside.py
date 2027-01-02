"""Which programs of this person go past the VPN right now. Read once, when he asks.

Every system tells an account about its own open connections, so nobody needs an administrator. The addresses at their other
ends are only compared here: what leaves this module is the name of a program and the place of its file, which a rule needs.
Nothing is written down, and the list of finished jobs does not get it either.

The kinds of connection that can be seen differ. Windows does not tell with whom a program talks over UDP. And a site that
the person has sent past the server himself looks like any other behind the card of the whole computer.
"""
from __future__ import annotations

from collections import namedtuple
from contextlib import suppress
import ipaddress
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys

from ...nodes.model import UnblockError
from ..jobs import blocking, job


#: One open connection. Only this module sees it.
Open = namedtuple('Open', 'pid path here there port')
#: The card of the whole computer gives these addresses to programs, and the core makes up those of sites.
_CARD = tuple(ipaddress.ip_network(item) for item in ('198.18.0.0/15', 'fdfe:dcba:9876::/126', 'fc00::/18', 'fdfe:dcba::/32'))
_APP = re.compile(r'(.*?\.app)/Contents/')
_PAIR = re.compile(r'(?:\[([^]]+)\]|([^:]+)):\d+->(?:\[([^]]+)\]|([^:]+)):(\d+)')
#: Programs of macOS whose file has another name than the one that people know.
_KNOWN = {'com.apple.WebKit.Networking': 'Safari (WebKit)'}


def _address(text):
    with suppress(ValueError):
        found = ipaddress.ip_address(text.partition('%')[0])
        return getattr(found, 'ipv4_mapped', None) or found
    return None


def _in_the_card(address):
    return any(address.version == net.version and address in net for net in _CARD)


def _file(path):
    """A program of macOS is its bundle, as the rules for programs take it."""
    found = _APP.match(path)
    return found[1] if found else path


def _name(path):
    name = re.split(r'[\\/]', path.rstrip('/\\'))[-1]
    name = _KNOWN.get(name, name)
    for end in ('.app', '.exe'):
        if name.lower().endswith(end):
            name = name[:-len(end)]
    return ''.join(char for char in name if char.isprintable())[:80].strip()


def past(rows, *, port=None, device=False, direct=(), only=(), ours=lambda row: False):
    """Programs of these connections that go past the VPN: {name, path, rule}.

    `direct` are the programs that the person has sent past it, `only` those that alone go through it. `rule` is what changes
    that: `remove` or `add` in the list of the person, or None when no rule does.
    """
    found, listed = {}, {os.path.normcase(path) for path in (*direct, *only)}
    for row in rows:
        here, there, path = _address(row.here), _address(row.there), _file(row.path)
        if there is None or there.is_loopback and row.port == port or ours(row) or not _name(path):
            continue
        carded = device and (here is not None and _in_the_card(here) or _in_the_card(there))
        if not carded and not there.is_global:
            continue                            # The printer at home, or another program of this computer.
        rule = None
        if carded:
            inside = os.path.normcase(path) in listed
            if inside == bool(only) or not (direct or only):
                continue                        # It goes to the server.
            rule = 'add' if only else 'remove'
        key = os.path.normcase(path)
        if key not in found or rule is None:
            found[key] = dict(name=_name(path), path=path, rule=rule)
    return sorted(found.values(), key=lambda row: row['name'].lower())


# -- what each system tells ------------------------------------------------------

def _linux_address(text, six):
    raw = bytes.fromhex(text)
    return str(ipaddress.ip_address(struct.pack('>4I', *struct.unpack('<4I', raw)) if six else raw[::-1]))


def _linux_table(text, six=False):
    """{inode: (own address, other address, its port)} of a table in /proc/net: what is open, and what is being opened."""
    found = {}
    for line in text.splitlines()[1:]:
        parts = line.split()
        with suppress(ValueError, IndexError, struct.error):
            (here, _), (there, port) = (item.split(':') for item in parts[1:3])
            if parts[3] in ('01', '02') and int(port, 16):
                found[int(parts[9])] = _linux_address(here, six), _linux_address(there, six), int(port, 16)
    return found


def _linux(proc=Path('/proc'), user=None):
    open_, user = {}, os.getuid() if user is None else user
    for name in ('tcp', 'udp', 'tcp6', 'udp6'):
        with suppress(OSError):
            open_.update(_linux_table((proc / 'net' / name).read_text('ascii', 'replace'), name.endswith('6')))
    for place in proc.iterdir():
        if not place.name.isdigit():
            continue
        with suppress(OSError):                 # It has ended meanwhile.
            if place.stat().st_uid != user:
                continue
            path = None
            for item in (place / 'fd').iterdir():
                with suppress(OSError, ValueError):
                    link = os.readlink(item)
                    if link.startswith('socket:[') and (row := open_.get(int(link[8:-1]))):
                        path = path or os.readlink(place / 'exe').removesuffix(' (deleted)')
                        yield Open(int(place.name), path, *row)


def _mac_path(pid):
    import ctypes
    name = ctypes.create_string_buffer(4096)
    return os.fsdecode(name.value) if ctypes.CDLL(None).proc_pidpath(pid, name, len(name)) > 0 else ''


def _mac_rows(text, path=_mac_path):
    """The fields of `lsof`: a line `p` with the number of a program, then a line `n` for each connection."""
    pid, place = 0, None
    for line in text.splitlines():
        if line.startswith('p') and line[1:].isdigit():
            pid, place = int(line[1:]), None
        elif line.startswith('n') and (found := _PAIR.fullmatch(line[1:])):
            place = place if place is not None else path(pid)
            yield Open(pid, place, found[1] or found[2], found[3] or found[4], int(found[5]))


def _mac():
    # `-a`: all conditions at once. Without it `lsof` lists every open file of the person. `-b`: no disk has to answer.
    done = subprocess.run(['/usr/sbin/lsof', '-nPwb', '-a', '-u', str(os.getuid()), '-i', '-sTCP:ESTABLISHED,SYN_SENT', '-Fpn'],
                          env={'LC_ALL': 'C'}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=30)
    if done.returncode not in (0, 1):           # 1: nothing is open, or something has ended meanwhile.
        raise OSError('lsof')
    return _mac_rows(done.stdout.decode('utf-8', 'replace'))


def _windows():
    import ctypes as c
    from ctypes import wintypes as w
    from ...connection import elevated_windows as win
    kernel, me, seen = win._dll('kernel32'), win.user(), {}
    image = c.WinDLL('kernel32.dll', winmode=win._SYSTEM32).QueryFullProcessImageNameW
    image.argtypes, image.restype = [w.HANDLE, w.DWORD, w.LPWSTR, c.c_void_p], w.BOOL

    def path(pid):
        """Where this program lies, or '' when it is not one of this account."""
        if pid not in seen:
            seen[pid] = ''
            if handle := kernel.OpenProcess(0x1000, False, pid):        # PROCESS_QUERY_LIMITED_INFORMATION
                try:
                    with suppress(OSError):
                        name, size = c.create_unicode_buffer(32768), w.DWORD(32768)
                        if win._sid(c.c_void_p.from_buffer(win._token(handle, 1))) == me and image(handle, 0, name, c.byref(size)):
                            seen[pid] = name.value
                finally:
                    kernel.CloseHandle(handle)
        return seen[pid]

    # State, own address and port, other address and port, program. The one with IPv6 has the state near the end.
    for family, layout, order in ((socket.AF_INET, '=I4sI4sII', (0, 1, 3, 4, 5)),
                                  (socket.AF_INET6, '=16sII16sIIII', (6, 0, 3, 5, 7))):
        size, query = w.DWORD(0), win._dll('iphlpapi').GetExtendedTcpTable
        for _ in range(5):                      # The table may grow between the two calls.
            data = c.create_string_buffer(size.value + 4096)
            size.value = len(data)
            if not (error := query(data, c.byref(size), False, family, 5, 0)):       # TCP_TABLE_OWNER_PID_ALL
                break
        if error:
            raise OSError('tcp table')
        count, = struct.unpack_from('=I', data)
        for index in range(count):
            row = struct.unpack_from(layout, data, 4 + index * struct.calcsize(layout))
            state, here, there, port, pid = (row[place] for place in order)
            if state in (3, 5) and path(pid):   # Being opened, or open.
                yield Open(pid, path(pid), str(ipaddress.ip_address(here)), str(ipaddress.ip_address(there)),
                           socket.ntohs(port & 0xFFFF))


def read():
    """The open connections of this account."""
    return [*{'darwin': _mac, 'win32': _windows}.get(sys.platform, _linux)()]


# -- the question ----------------------------------------------------------------

def _ours(service):
    """What belongs to this application: itself, its core, every helper that lies in its folder, and the core with the
    rights of an administrator, which lies in another one. On Windows that one runs under the account of the person.
    """
    from ...connection.elevated_host import FOLDER
    numbers, programs = {os.getpid()}, {os.path.normcase(os.path.realpath(sys.executable))} if getattr(sys, 'frozen', False) else set()
    with suppress(AttributeError):
        numbers.add(service.connection.session._core.pid)
    folder = os.path.normcase(os.path.realpath(service.data)) + os.sep

    def ours(row):
        path = os.path.normcase(os.path.realpath(row.path))
        return row.pid in numbers or path in programs or path.startswith(folder) or FOLDER in re.split(r'[\\/]', path)
    return ours


@job('outside.check', key='outside', wait=True)
async def outside_check(service, job):
    """Programs of this account with a connection past the VPN at this moment. Only whoever has asked gets the answer."""
    connection = service.connection
    session, view = connection.session, connection.view()
    on = view['phase'] == 'connected'
    loaded = session.loaded if on else None     # What is in force, and not only what was wished for.
    device = connection.captured()
    try:
        rows = await blocking(read) if on else []
    except (OSError, subprocess.SubprocessError):
        raise UnblockError('check_failed') from None
    found = past(rows, port=view['port'], device=device, direct=getattr(loaded, 'direct_apps', ()),
                 only=getattr(loaded, 'apps', ()), ours=_ours(service))
    job.answer = dict(on=on, device=device, can_device=service.capabilities()['device'], programs=found)
