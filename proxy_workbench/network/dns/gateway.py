"""One fixed upstream name and one verified loopback DNS Lab selection per listener."""
from __future__ import annotations

import asyncio
import ipaddress
import secrets
import time

from . import lab, lab_profile as dns_lab_profile
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.checks import engine
from proxy_workbench.base import route_policy
from proxy_workbench.vpn import core as vpn_core, exits as vpn_exits
from .servers import _build_exchange


def _matches(rows, entry):
    # A redacted export can retain the original username-bound tag. An
    # export created from a bare URI instead has the endpoint-only tag.
    # Clash's 'socks5' alone cannot distinguish SOCKS5H from SOCKS5.
    bare = personal.Entry(entry.endpoint, None, None)
    exits = [vpn_exits.Exit(item, vpn_exits.Source.OWNER_APPROVED) for item in (entry, bare)]
    expected = vpn_core._proxies(exits, include_credentials=False)
    for row in rows:
        if 'username' in row:
            if row['username'] != entry.username or row['name'] != 'exit-' + exits[0].id:
                continue
            row = {k: v for k, v in row.items() if k not in ('username', 'password')}
        if row in expected:
            return True
    return False


def _addresses(data, qid, name, kind):
    message = lab.parse_message(data)
    question = (name, lab.TYPES[kind], lab.CLASS_IN)
    # Require an authoritative, complete NOERROR response to this exact
    # nonrecursive question. Never chase aliases, referrals or other names.
    if (message.id != qid or message.question != question
            or message.flags != lab._QR | lab._AA):
        raise ValueError
    addresses = []
    for owner, rtype, rclass, raw in message.answers:
        if (owner, rtype, rclass) != question or len(raw) != (4 if kind == 'A' else 16):
            raise ValueError
        address = str(ipaddress.ip_address(raw))
        if engine._is_blocked_source_ip(address):
            raise ValueError
        addresses.append(address)
    return addresses


def bind(entry, profile, ca_file, *, confirm_credentials):
    """Snapshot trust at admission. Return a resolver with no free choice of name or server."""
    resolve, _ = prepare(entry, profile, ca_file, confirm_credentials=confirm_credentials)
    return resolve


def prepare(entry, profile, ca_file, *, confirm_credentials, expected_binding=None):
    """Review the same verified inputs shown in Desktop and used by the resolver."""
    endpoint = entry.endpoint
    name = endpoint.host
    # Plain SOCKS5 would perform a separate system lookup for the client's destination.
    try:
        canonical = route_policy._host(name)
    except ValueError:
        raise lab.LabInputError('unsupported_dns_upstream') from None
    if (endpoint.scheme not in ('http', 'https', 'socks5h') or not endpoint.is_hostname
            or '.' not in name or engine._is_blocked_source_hostname(name)
            or canonical != name):
        raise lab.LabInputError('unsupported_dns_upstream')
    document, port, transport, ca = dns_lab_profile._load_selection(
        profile, ca_file, confirm_credentials=confirm_credentials, expected_binding=expected_binding)
    if not _matches(document['proxies'], entry):
        raise lab.LabInputError('dns_upstream_mismatch')
    exchange = _build_exchange(transport, ca)

    async def resolve(selected):
        if selected != endpoint:
            raise ValueError('dns_upstream_mismatch')
        deadline = time.monotonic() + 3
        addresses = []
        try:
            for kind in ('A', 'AAAA'):
                qid = secrets.randbits(16)
                query = lab.build_query(name, kind, qid)
                data = await asyncio.to_thread(exchange, port, query, deadline)
                lab._remaining(deadline)
                addresses.extend(_addresses(data, qid, name, kind))
            if not addresses:
                raise ValueError
        except (ValueError, OSError, lab._DohError, lab._Oversized):
            raise ValueError('upstream_dns_failed') from None
        return addresses[0]

    return resolve, dict(server=f'{lab.HOST}:{port}', transport=transport, ca_sha256=ca.sha256)
