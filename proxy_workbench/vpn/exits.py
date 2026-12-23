"""Private, in-memory exit identities. Only public() may cross a status boundary."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
import hashlib
import json

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import secrets as vaults


class VpnError(ValueError):
    """Fixed codes only. Do not copy parser or subprocess messages into errors."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class Trust(Enum):
    OWN = 'own'
    VERIFIED = 'verified'
    UNTRUSTED = 'untrusted'


class Source(Enum):
    """Decisions of the caller, never strings supplied by a provider or import."""

    OWNER_APPROVED = 'owner_approved'
    ADMITTED_NODE = 'admitted_node'
    IMPORT = 'import'


@dataclass(frozen=True, slots=True)
class Exit:
    """One canonical exit. Identity survives a password change, evidence does not."""

    entry: personal.Entry = field(repr=False)
    source: Source
    id: str = field(init=False)
    udp: bool | None = field(init=False, default=None)
    ipv6: bool | None = field(init=False, default=None)

    def __post_init__(self):
        # The verified-node class is reserved. The personal HTTP/SOCKS parser
        # cannot establish the separate admission required for that class.
        if type(self.source) is not Source or self.source is Source.ADMITTED_NODE:
            raise VpnError('invalid_source')
        entry = self.entry
        if type(entry) is not personal.Entry or type(entry.endpoint) is not vaults.Endpoint:
            raise VpnError('invalid_exit')
        endpoint = entry.endpoint
        if (type(endpoint.scheme) is not str or type(endpoint.host) is not str
                or type(endpoint.port) is not int or len(endpoint.host) > 253):
            raise VpnError('invalid_exit')
        try:
            if personal.parse_entry(endpoint.canonical).endpoint != endpoint:
                raise VpnError('invalid_exit')
            if entry.username is not None or entry.password is not None:
                personal._credential(entry.username, endpoint.scheme, login=True)
                personal._credential(entry.password, endpoint.scheme)
        except (personal.PersonalError, ValueError, UnicodeError):
            raise VpnError('invalid_exit') from None
        identity = json.dumps([endpoint.scheme, endpoint.host, endpoint.port, entry.username, 'tcp'],
                              separators=(',', ':'), ensure_ascii=False).encode()
        object.__setattr__(self, 'id', hashlib.sha256(b'pwb-exit-v1\0' + identity).hexdigest())

    @property
    def trust(self) -> Trust:
        return Trust.OWN if self.source is Source.OWNER_APPROVED else Trust.UNTRUSTED

    def confirmed(self, *, udp=None, ipv6=None) -> Exit:
        """Attach independently measured capabilities for this exact access."""
        if (any(value is not None and type(value) is not bool for value in (udp, ipv6))
                or (udp and not self.entry.endpoint.scheme.startswith('socks5'))):
            raise VpnError('invalid_capability')
        result = replace(self)
        object.__setattr__(result, 'udp', udp)
        object.__setattr__(result, 'ipv6', ipv6)
        return result

    def public(self) -> dict:
        facts = {key: value for key, value in (('udp', self.udp), ('ipv6', self.ipv6)) if value is not None}
        return dict(id=self.id, scheme=self.entry.endpoint.scheme, source=self.source.value,
                    trust=self.trust.value, capabilities=facts)


def from_personal(entry: personal.Entry, *, source: Source) -> Exit:
    return Exit(entry, source)


def parse_exit(text: str, *, source: Source) -> Exit:
    if type(text) is not str:
        raise VpnError('invalid_exit')
    try:
        entry = personal.parse_entry(text)
    except (personal.PersonalError, ValueError, UnicodeError):
        raise VpnError('invalid_exit') from None
    return from_personal(entry, source=source)
