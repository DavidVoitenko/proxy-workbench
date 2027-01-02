"""Whether this computer prints on something in its home network, and how it finds that printer.

Reads the settings of the system and sends nothing. Names and addresses of printers never leave this file.
"""
from __future__ import annotations

from contextlib import suppress
import ipaddress
import os
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit


ADDRESS, NAME = 'address', 'name'
_KEEP = 60.0                            # Seconds. The page asks more often than people buy printers.
_known = (float('-inf'), frozenset())


def way(uri):
    """`address` when the printer stands in the settings with its number, `name` when it is looked for each time, or None.

    A name is asked for in the network itself, by the announcements of the devices or from the router.
    """
    with suppress(ValueError):
        parts = urlsplit(uri)
        if parts.scheme == 'dnssd':
            return NAME
        if parts.scheme not in ('ipp', 'ipps', 'http', 'https', 'socket', 'lpd', 'smb') or not parts.hostname:
            return None
        try:
            return None if ipaddress.ip_address(parts.hostname).is_loopback else ADDRESS
        except ValueError:
            return None if parts.hostname == 'localhost' else NAME
    return None


def _cups():
    tool = shutil.which('lpstat', path='/usr/bin:/bin:/usr/sbin')
    if tool is None:
        return
    with suppress(OSError, subprocess.SubprocessError):
        done = subprocess.run([tool, '-v'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=3, env=dict(os.environ, LC_ALL='C'))
        for line in done.stdout[:65536].decode('utf-8', 'replace').splitlines():
            if found := re.search(r': ([a-z]+:/\S+)$', line.strip()):
                yield way(found[1])


def _windows():
    import winreg
    base = r'SYSTEM\CurrentControlSet\Control\Print\Monitors'
    with suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base + r'\Standard TCP/IP Port\Ports') as ports:
        for place in range(min(winreg.QueryInfoKey(ports)[0], 64)):
            with suppress(OSError), winreg.OpenKey(ports, winreg.EnumKey(ports, place)) as port:
                host = str(winreg.QueryValueEx(port, 'HostName')[0] or winreg.QueryValueEx(port, 'IPAddress')[0])
                yield way('socket://' + (f'[{host}]' if ':' in host else host))
    with suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base + r'\WSD Port\Ports') as ports:
        if winreg.QueryInfoKey(ports)[0]:
            yield NAME


def ways():
    """How the printers of this computer are found: a set of `address` and `name`. Blocks for a moment."""
    global _known
    at, found = _known
    if time.monotonic() - at > _KEEP:
        found = frozenset(filter(None, _windows() if sys.platform == 'win32' else _cups()))
        _known = time.monotonic(), found
    return found
