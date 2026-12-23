"""DNS reputation zones, bounded queries and classification of resolver answers."""
from __future__ import annotations

import asyncio
import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .probe_contract import (
    E_VALIDATION_FIELD, NO_DNSBL_ZONES, DNSBL_TIMEOUT, DNSBL_ERROR, DNSBL_ACCESS, BUDGET_EXHAUSTED,
    ProbeError,
)
from .probe_targets import _choice, _reject_unknown


# --------------------------------------------------------------------------
# DNSBL
# --------------------------------------------------------------------------

DNSBL_STATUSES = ('listed', 'clear', 'unknown')


def reverse_ip(address) -> str:
    """The DNSBL query prefix for one address.

    IPv4 is reversed octet by octet.  IPv6 is reversed nibble by nibble as
    ``x.y.z....ip6.arpa``; the old code reversed the ``address.exploded`` string
    with the colons still in it, which can never match a real zone.
    """
    try:
        parsed = ipaddress.ip_address(str(address).strip())
    except ValueError:
        raise ValueError(f'Некорректный адрес для DNSBL: {address!r}') from None
    if parsed.version == 4:
        return '.'.join(reversed(parsed.exploded.split('.'))) + '.'
    # ``IPv6Address.exploded`` keeps the colons ("2001:0db8:0000:…"), which is
    # exactly the trap defect 14 describes: reversing it yields "0:0" labels no
    # zone can answer.  The packed 32-nibble form is what ip6.arpa expects.
    packed = f'{int(parsed):032x}'
    return '.'.join(reversed(packed)) + '.'


def reverse_host(proxy_url) -> str:
    """Reverse prefix for the address inside a proxy URL."""
    try:
        host = urlsplit(str(proxy_url)).hostname
    except ValueError:
        host = None
    if not host:
        raise ValueError(f'Некорректный адрес прокси для DNSBL: {proxy_url!r}')
    return reverse_ip(host)


@dataclass(frozen=True)
class DnsblZone:
    """One DNSBL zone with its own answer contract.

    The defaults are deliberately generic and follow RFC 5782: an answer under
    127.0.0.0/8 means the query matched, NXDOMAIN means the address is not
    listed, and 127.255.255.0/24 means the query itself was blocked.  A generic
    zone cannot know an operator's "this code means the query is unauthorized"
    range, so those are declared per zone instead of guessed at — that is what
    makes the outcome zone-specific rather than a single ``127.*`` guess.
    """

    name: str
    listed_codes: tuple[str, ...] = ()
    listed_prefixes: tuple[str, ...] = ('127.',)
    blocked_codes: tuple[str, ...] = ()
    blocked_prefixes: tuple[str, ...] = ('127.255.255.',)
    policy_codes: tuple[str, ...] = ()
    policy_prefixes: tuple[str, ...] = ()
    nxdomain: str = 'clear'

    def to_public(self) -> dict:
        return {'name': self.name, 'listed_codes': list(self.listed_codes),
                'listed_prefixes': list(self.listed_prefixes), 'blocked_prefixes': list(self.blocked_prefixes),
                'policy_prefixes': list(self.policy_prefixes), 'nxdomain': self.nxdomain}


def generic_zone(name) -> DnsblZone:
    if not isinstance(name, str):
        raise ProbeError(E_VALIDATION_FIELD, f'Некорректная DNSBL-зона: {name!r}')
    name = name.strip().lower().rstrip('.')
    if not name or len(name) > 253 or '..' in name:
        raise ProbeError(E_VALIDATION_FIELD, f'Некорректная DNSBL-зона: {name!r}')
    if not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?', name):
        raise ProbeError(E_VALIDATION_FIELD, f'Некорректная DNSBL-зона: {name!r}')
    return DnsblZone(name=name)


def validate_dnsbl_zones(data) -> tuple[DnsblZone, ...]:
    """Accept ``["zone", …]`` or ``{"enabled": true, "zones": […]}``."""
    if data is None:
        return ()
    if isinstance(data, (list, tuple)):
        items = data
    elif isinstance(data, dict):
        _reject_unknown(data, ('enabled', 'zones'), 'DNSBL')
        if data.get('enabled') is False:
            return ()
        items = data.get('zones') or []
    else:
        raise ProbeError(E_VALIDATION_FIELD, 'DNSBL: ожидается список зон или объект с zones.')
    if not isinstance(items, (list, tuple)):
        raise ProbeError(E_VALIDATION_FIELD, 'DNSBL: zones должен быть списком.')
    if len(items) > 12:
        raise ProbeError(E_VALIDATION_FIELD, 'DNSBL: максимум 12 зон.')
    zones = []
    for item in items:
        if isinstance(item, DnsblZone):
            zone = item
        elif isinstance(item, dict):
            _reject_unknown(item, ('name', 'listed_codes', 'listed_prefixes', 'blocked_codes',
                                   'blocked_prefixes', 'policy_codes', 'policy_prefixes', 'nxdomain'), 'DNSBL: зона')
            base = generic_zone(item.get('name'))
            zone = DnsblZone(
                name=base.name,
                listed_codes=tuple(item.get('listed_codes') or ()),
                listed_prefixes=tuple(item.get('listed_prefixes') or ('127.',)),
                blocked_codes=tuple(item.get('blocked_codes') or ()),
                blocked_prefixes=tuple(item.get('blocked_prefixes') or ('127.255.255.',)),
                policy_codes=tuple(item.get('policy_codes') or ()),
                policy_prefixes=tuple(item.get('policy_prefixes') or ()),
                nxdomain=_choice(item.get('nxdomain'), 'DNSBL: nxdomain', ('clear', 'unknown'), default='clear'))
        else:
            zone = generic_zone(item)
        if zone.name not in [value.name for value in zones]:
            zones.append(zone)
    return tuple(zones)


@dataclass(frozen=True)
class DnsAnswer:
    """The answer of one DNSBL query, as the resolver saw it."""

    rcode: str = 'NOERROR'
    addresses: tuple[str, ...] = ()

    @classmethod
    def coerce(cls, value) -> 'DnsAnswer':
        """Accept what a resolver seam is likely to return."""
        if value is None:
            return cls('NXDOMAIN', ())
        if isinstance(value, DnsAnswer):
            return value
        if isinstance(value, str):
            return cls('NOERROR', (value,))
        if isinstance(value, (list, tuple, set)):
            return cls('NOERROR', tuple(str(item) for item in value))
        if isinstance(value, dict):
            return cls(str(value.get('rcode', 'NOERROR')).upper(),
                       tuple(str(item) for item in (value.get('addresses') or ())))
        raise TypeError(f'Непонятный ответ DNSBL: {type(value).__name__}')


def _match_code(zone: DnsblZone, address: str):
    if address in zone.blocked_codes or any(address.startswith(prefix) for prefix in zone.blocked_prefixes):
        return 'blocked'
    if address in zone.policy_codes or any(address.startswith(prefix) for prefix in zone.policy_prefixes):
        return 'policy'
    if address in zone.listed_codes or any(address.startswith(prefix) for prefix in zone.listed_prefixes):
        return 'listed'
    return None


@dataclass(frozen=True)
class ZoneOutcome:
    """One zone's verdict, with the code that explains a non-verdict."""

    zone: str
    status: str
    code: str | None = None
    address: str | None = None
    queried: bool = True

    def to_public(self) -> dict:
        return {'zone': self.zone, 'status': self.status, 'code': self.code,
                'address': self.address, 'queried': self.queried}


def classify_dnsbl(zone: DnsblZone, answer) -> ZoneOutcome:
    """Map one zone's answer to listed / clear / unknown plus a reason code."""
    value = DnsAnswer.coerce(answer)
    rcode = value.rcode.upper()
    if rcode in ('NXDOMAIN', 'NAMEERROR'):
        status = zone.nxdomain
        return ZoneOutcome(zone=zone.name, status=status, code=None if status == 'clear' else NO_DNSBL_ZONES)
    if rcode in ('SERVFAIL', 'REFUSED'):
        return ZoneOutcome(zone=zone.name, status='unknown', code=DNSBL_ERROR if rcode == 'SERVFAIL' else DNSBL_ACCESS)
    if rcode not in ('NOERROR', 'SUCCESS', ''):
        return ZoneOutcome(zone=zone.name, status='unknown', code=DNSBL_ERROR)
    addresses = [item for item in value.addresses if item]
    if not addresses:
        return ZoneOutcome(zone=zone.name, status='unknown', code=DNSBL_ERROR)
    for address in addresses:
        kind = _match_code(zone, address)
        if kind == 'blocked':
            return ZoneOutcome(zone=zone.name, status='unknown', code=DNSBL_ACCESS, address=address)
        if kind == 'policy':
            return ZoneOutcome(zone=zone.name, status='unknown', code=DNSBL_ACCESS, address=address)
        if kind == 'listed':
            return ZoneOutcome(zone=zone.name, status='listed', address=address)
    return ZoneOutcome(zone=zone.name, status='unknown', code=DNSBL_ERROR, address=addresses[0])


@dataclass(frozen=True)
class DnsblReport:
    """All zones for one address, plus the rolled-up status."""

    address: str
    zones: tuple[ZoneOutcome, ...]
    queries: int = 0
    truncated: bool = False

    @property
    def status(self) -> str:
        statuses = {item.status for item in self.zones}
        if 'listed' in statuses:
            return 'listed'
        if 'unknown' in statuses or not self.zones:
            return 'unknown'
        return 'clear'

    @property
    def listed(self) -> bool:
        return any(item.status == 'listed' for item in self.zones)

    def to_public(self) -> dict:
        return {'address': self.address, 'status': self.status, 'queries': self.queries,
                'truncated': self.truncated, 'zones': [item.to_public() for item in self.zones]}


class DnsQueryError(Exception):
    """A resolver-side failure with a stable code (quota, access, timeout)."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


async def check_dnsbl(address, zones, *, resolve, max_queries=None, timeout_s=None) -> DnsblReport:
    """Query every zone with a caller-supplied resolver.

    ``resolve(query)`` returns answers (anything :meth:`DnsAnswer.coerce`
    accepts) and may raise :class:`DnsQueryError` for a transport failure.  The
    resolver seam is what keeps this testable locally: the module itself never
    opens a socket.  ``timeout_s`` only bounds an awaitable resolver, because
    synchronous code cannot be interrupted from here.
    """
    prefix = reverse_ip(address)
    outcomes = []
    queries = 0
    truncated = False
    for zone in zones:
        if max_queries is not None and queries >= max_queries:
            truncated = True
            outcomes.append(ZoneOutcome(zone=zone.name, status='unknown', code=BUDGET_EXHAUSTED, queried=False))
            continue
        query = prefix + zone.name
        queries += 1
        try:
            raw = resolve(query)
            if hasattr(raw, '__await__'):
                raw = await (asyncio.wait_for(raw, timeout_s) if timeout_s is not None else raw)
            outcomes.append(classify_dnsbl(zone, raw))
        except DnsQueryError as exc:
            outcomes.append(ZoneOutcome(zone=zone.name, status='unknown', code=exc.code))
        except (TimeoutError, asyncio.TimeoutError):
            # Since 3.11 TimeoutError is an OSError, so it has to be caught
            # before the generic network clause below.
            outcomes.append(ZoneOutcome(zone=zone.name, status='unknown', code=DNSBL_TIMEOUT))
        except (OSError, ValueError, TypeError):
            outcomes.append(ZoneOutcome(zone=zone.name, status='unknown', code=DNSBL_ERROR))
    return DnsblReport(address=str(address), zones=tuple(outcomes), queries=queries, truncated=truncated)


def dnsbl_blocks(report, strict=False) -> bool:
    """Whether a DNSBL report forbids the address."""
    if report is None:
        return bool(strict)
    if isinstance(report, dict):
        status = report.get('status')
    else:
        status = report.status
    return status == 'listed' or (strict and status == 'unknown')
