"""The invitation to one port of another computer, as one piece of text that survives a messenger.

    PWDOOR1- base64url( zlib( {"k": kind, "p": [["tcp", 25565]], "u": end of the access, "l": [links]} ) )

The links are the ones of `friend`: a personal key for the core at home. So whoever has the text has the access
until its time is over. Nothing in it names the person who invites or the one who is invited.
"""
from __future__ import annotations

import base64
from contextlib import suppress
from dataclasses import dataclass, field
import ipaddress
import json
import re
import time
import zlib

from ..nodes import links
from ..nodes.model import UnblockError
from ..servers.portmap import allowed


PREFIX = 'PWDOOR1-'
MAX_PORTS = 12
_TOKEN = re.compile(r'PWDOOR1-([A-Za-z0-9_-]{40,6000})(?![A-Za-z0-9_-])')
_MAX = 8 * 1024
_KIND = re.compile('[a-z_]{1,24}')
_CARRIERS = ('vless', 'hysteria2')          # What a door is made of. Anything else is not our invitation.


@dataclass(frozen=True)
class Invitation:
    kind: str
    ports: tuple                            # (('tcp', 25565), ...)
    until: int
    nodes: tuple = field(repr=False)        # The ways in, the one over TCP first.

    def public(self):
        """What the window shows before anything is opened. No key and no address."""
        return dict(kind=self.kind, until=self.until, ports=[dict(protocol=p, port=n) for p, n in self.ports])


def write(kind, ports, until, texts):
    raw = json.dumps(dict(k=kind, p=[list(item) for item in ports], u=int(until), l=list(texts)),
                     separators=(',', ':')).encode()
    return PREFIX + base64.urlsafe_b64encode(zlib.compress(raw, 9)).rstrip(b'=').decode('ascii')


def _reachable(node):
    """An invitation leads to another home. One that leads into this one is a trick or a mistake."""
    try:
        address = ipaddress.ip_address(node.server)
    except ValueError:
        return '.' in node.server.strip('.')
    return allowed(address)


def _unpacked(token):
    reader = zlib.decompressobj()
    raw = reader.decompress(base64.urlsafe_b64decode(token + '=' * (-len(token) % 4)), _MAX)
    if not reader.eof or reader.unused_data:
        raise ValueError                    # Shortened, or something that unpacks into more than any invitation has.
    value = json.loads(raw)
    ports = tuple((protocol, number) for protocol, number in value['p'])
    if (type(value['k']) is not str or not _KIND.fullmatch(value['k']) or type(value['u']) is not int
            or not 1 <= len(ports) <= MAX_PORTS or len(set(ports)) != len(ports) or not 1 <= len(value['l']) <= 4
            or any(protocol not in ('tcp', 'udp') or type(number) is not int or not 0 < number < 65536
                   for protocol, number in ports)):
        raise ValueError
    nodes = tuple(links.parse_link(line) for line in value['l'])
    if any(node.kind not in _CARRIERS or not _reachable(node) for node in nodes):
        raise ValueError
    return Invitation(value['k'], ports, value['u'], nodes)


def read(text, *, now=None):
    """Find the invitation in whatever was pasted around it. A shortened copy is refused as a whole."""
    text = str(text or '')
    # A messenger may break the long line. The checksum of zlib says which reading is the right one.
    for version in (text, re.sub(r'(?<=[A-Za-z0-9_-])[ \t]*\r?\n[ \t]*(?=[A-Za-z0-9_-])', '', text)):
        if (found := _TOKEN.search(version)) is not None:
            with suppress(UnblockError, ValueError, KeyError, TypeError, zlib.error, RecursionError):
                invitation = _unpacked(found[1])
                if invitation.until <= (time.time() if now is None else now):
                    break
                return invitation
    else:
        raise UnblockError('invalid_invite')
    raise UnblockError('invite_expired')
