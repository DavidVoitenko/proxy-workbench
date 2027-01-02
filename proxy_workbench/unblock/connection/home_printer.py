"""Whether this computer prints on something in its home network.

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


_KEEP = 60.0                            # Seconds. The page asks more often than people buy printers.
_known = (float('-inf'), False)


def at_home(uri):
    """Whether CUPS reaches a printer with this address over the network."""
    with suppress(ValueError):
        parts = urlsplit(uri)
        if parts.scheme == 'dnssd':
            return True
        if parts.scheme not in ('ipp', 'ipps', 'http', 'https', 'socket', 'lpd', 'smb') or not parts.hostname:
            return False
        try:
            return not ipaddress.ip_address(parts.hostname).is_loopback
        except ValueError:
            return parts.hostname != 'localhost'
    return False


def _cups():
    tool = shutil.which('lpstat', path='/usr/bin:/bin:/usr/sbin')
    if tool is None:
        return False
    with suppress(OSError, subprocess.SubprocessError):
        done = subprocess.run([tool, '-v'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=3, env=dict(os.environ, LC_ALL='C'))
        rows = done.stdout[:65536].decode('utf-8', 'replace').splitlines()
        return any(at_home(found[1]) for found in (re.search(r': ([a-z]+:/\S+)$', row.strip()) for row in rows) if found)
    return False


def _windows():
    import winreg
    base = r'SYSTEM\CurrentControlSet\Control\Print\Monitors'
    for ports in (r'\Standard TCP/IP Port\Ports', r'\WSD Port\Ports'):
        with suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base + ports) as key:
            if winreg.QueryInfoKey(key)[0]:
                return True
    return False


def found():
    """Blocks for a moment, and remembers the answer."""
    global _known
    at, seen = _known
    if time.monotonic() - at > _KEEP:
        seen = _windows() if sys.platform == 'win32' else _cups()
        _known = time.monotonic(), seen
    return seen
