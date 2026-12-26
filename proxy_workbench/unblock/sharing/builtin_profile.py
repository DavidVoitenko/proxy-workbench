"""One removable iPhone profile for public VPN Gate L2TP/IPsec connections.

Apple device-management, mdm/profiles/com.apple.vpn.managed.yaml: PPP holds
the account and address, IPSec.SharedSecret is data, IPv4.OverridePrimary
is an integer. The public account is documented at vpngate.net/en/howto_l2tp.aspx.
"""
from __future__ import annotations

import ipaddress
import plistlib
import re

from . import ios_profile
from ..nodes.model import UnblockError

MIN_SERVERS = 3
MAX_SERVERS = 10
MAX_BYTES = 32 * 1024
IDENTIFIER = 'org.proxyworkbench.vpngate.l2tp'
TITLE = 'Proxy Workbench · VPN Gate'
PUBLIC_ACCOUNT = 'vpn'


def public_ipv4(value: object) -> bool:
    if type(value) is not str or len(value) > 15:
        return False
    try:
        addr = ipaddress.IPv4Address(value)
    except ValueError:
        return False
    return addr.is_global and not addr.is_multicast and not addr.is_reserved


def build_profile(servers: list[tuple[str, str]]) -> bytes:
    """Accept only addresses and measured country codes, never vendor-provided settings."""
    if type(servers) is not list or not MIN_SERVERS <= len(servers) <= MAX_SERVERS:
        raise UnblockError('invalid_profile', 'count')
    seen = set()
    payloads = []
    for index, row in enumerate(servers, 1):
        if type(row) is not tuple or len(row) != 2:
            raise UnblockError('invalid_profile', 'server')
        address, country = row
        if not public_ipv4(address) or address in seen:
            raise UnblockError('invalid_profile', 'address')
        if type(country) is not str or not re.fullmatch('[A-Z]{2}', country):
            raise UnblockError('invalid_profile', 'country')
        seen.add(address)
        name = f'VPN Gate {index:02} · {country}'
        payloads.append(ios_profile._payload(
            'com.apple.vpn.managed', f'{IDENTIFIER}.{address}', name,
            UserDefinedName=name, VPNType='L2TP',
            PPP=dict(CommRemoteAddress=address, AuthName=PUBLIC_ACCOUNT, AuthPassword=PUBLIC_ACCOUNT),
            IPSec=dict(AuthenticationMethod='SharedSecret', SharedSecret=PUBLIC_ACCOUNT.encode('ascii')),
            IPv4=dict(OverridePrimary=1),
        ))
    return ios_profile._document(
        IDENTIFIER, TITLE, 'Public volunteer servers · www.vpngate.net · L2TP/IPsec', payloads)


def validate_profile(body: bytes) -> list[tuple[str, str]]:
    """Accept only the exact, bounded XML subset emitted here, including numeric types."""
    if type(body) is not bytes or not 0 < len(body) <= MAX_BYTES:
        raise UnblockError('invalid_profile', 'size')
    try:
        doc = plistlib.loads(body, fmt=plistlib.FMT_XML)
        rows = [(vpn['PPP']['CommRemoteAddress'], vpn['UserDefinedName'][-2:])
                for vpn in doc['PayloadContent']]
    except Exception:
        raise UnblockError('invalid_profile', 'plist') from None
    # Regeneration also excludes extra payloads, duplicate fields and on-demand rules.
    if build_profile(rows) != body:
        raise UnblockError('invalid_profile', 'settings')
    return rows
