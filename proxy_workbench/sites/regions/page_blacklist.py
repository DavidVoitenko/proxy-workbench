"""On-demand DNSBL blacklist check for the user's own (or specified) public IP address."""
from __future__ import annotations

import asyncio
from contextlib import suppress
import ipaddress
import time

from proxy_workbench.network import line_check
from proxy_workbench.proxies.checks import probe_dnsbl


SPAMHAUS_PBL_CODES = ('127.0.0.10', '127.0.0.11')
GENERAL_STEPS = ('switch_vpn', 'renew_dynamic_ip', 'check_devices_and_delist')

# All zone names are already documented in docs/privacy-technical.md and docs/privacy-technical.ru.md.
ZONE_SPECS = (
    dict(
        zone='dnsbl.dronebl.org',
        label='DroneBL',
        ipv6=True,
        informational=False,
        meaning_key='dronebl',
        delist_key='dronebl',
    ),
    dict(
        zone='bl.spamcop.net',
        label='SpamCop',
        ipv6=False,
        informational=False,
        meaning_key='spamcop',
        delist_key='spamcop',
    ),
    dict(
        zone='bl.blocklist.de',
        label='blocklist.de',
        ipv6=False,
        informational=False,
        meaning_key='blocklist_de',
        delist_key='blocklist_de',
    ),
    dict(
        zone='zen.spamhaus.org',
        label='Spamhaus ZEN',
        ipv6=False,
        informational=False,
        meaning_key='spamhaus',
        delist_key='spamhaus',
    ),
    dict(
        zone=line_check.TOR,
        label='Tor Project',
        ipv6=False,
        informational=True,
        meaning_key='tor',
        delist_key='tor',
    ),
)


def validate_ip(raw):
    """Return canonical public IPv4/IPv6 string, or raise ValueError('invalid_ip')."""
    if not isinstance(raw, str):
        raise ValueError('invalid_ip')
    cleaned = raw.strip()
    if not cleaned or len(cleaned) > 64:
        raise ValueError('invalid_ip')
    public = line_check.public(cleaned)
    if public is None:
        raise ValueError('invalid_ip')
    return public


def _zone_contract(zone_name):
    if zone_name == 'zen.spamhaus.org':
        return probe_dnsbl.DnsblZone(
            name=zone_name,
            listed_prefixes=('127.0.0.',),
            blocked_prefixes=('127.255.255.',),
            policy_codes=(),
            nxdomain='clear',
        )
    return probe_dnsbl.generic_zone(zone_name)


def _classify_zone_answer(spec, outcome):
    """Map probe_dnsbl.ZoneOutcome into user-friendly status, distinguishing Spamhaus PBL."""
    if spec['zone'] == 'zen.spamhaus.org' and outcome.status == 'listed' and outcome.address in SPAMHAUS_PBL_CODES:
        return 'policy', outcome.address, 'pbl'
    if outcome.status == 'listed':
        return 'listed', outcome.address, None
    if outcome.status == 'clear':
        return 'clear', None, None
    return 'unknown', outcome.address, outcome.code or 'DNSBL_ERROR'


async def _query_zone(spec, ip_text, *, resolve_fn, liveness_check):
    zone_name = spec['zone']
    contract = _zone_contract(zone_name)
    if liveness_check:
        try:
            test_report = await probe_dnsbl.check_dnsbl('127.0.0.2', [contract], resolve=resolve_fn)
            if test_report.status != 'listed':
                return dict(
                    zone=zone_name,
                    label=spec['label'],
                    status='unknown',
                    code='DNSBL_UNAVAILABLE',
                    code_address=None,
                    informational=spec['informational'],
                    meaning_key=spec['meaning_key'],
                    delist_key=spec['delist_key'],
                )
        except Exception:
            return dict(
                zone=zone_name,
                label=spec['label'],
                status='unknown',
                code='DNSBL_UNAVAILABLE',
                code_address=None,
                informational=spec['informational'],
                meaning_key=spec['meaning_key'],
                delist_key=spec['delist_key'],
            )
    report = await probe_dnsbl.check_dnsbl(ip_text, [contract], resolve=resolve_fn)
    status, addr, note = _classify_zone_answer(spec, report.zones[0])
    return dict(
        zone=zone_name,
        label=spec['label'],
        status=status,
        code=note,
        code_address=addr,
        informational=spec['informational'],
        meaning_key=spec['meaning_key'],
        delist_key=spec['delist_key'],
    )


async def _run_check(ip='', *, resolver=None, way_factory=None, check_liveness=None):
    target_ip = ''
    if ip and str(ip).strip():
        target_ip = validate_ip(str(ip))

    factory = way_factory or line_check.client
    liveness = (resolver is None) if check_liveness is None else bool(check_liveness)

    if resolver is not None and target_ip:
        network = None
        async def resolve_fn(query):
            value = resolver(query)
            if asyncio.iscoroutine(value):
                value = await value
            return value
        return await _finish_check(target_ip, network, resolve_fn, liveness)

    async with factory() as way:
        if not target_ip:
            seen_ip, _ = await line_check.seen(way)
            if not seen_ip or line_check.public(str(seen_ip)) is None:
                return dict(
                    status='ip_unavailable',
                    verdict='unknown',
                    ip='',
                    ip_version=None,
                    ipv6_limited=False,
                    asn=None,
                    network=None,
                    zones=[],
                    listed_zones=[],
                    policy_zones=[],
                    tor_exit=False,
                    general_steps=list(GENERAL_STEPS),
                    checked_at=int(time.time()),
                )
            target_ip = str(seen_ip)
        network = None
        with suppress(Exception):
            asn, name = await line_check.owner(way, target_ip)
            if asn is not None or name:
                network = (asn, name)

        async def resolve_fn(query):
            if resolver is not None:
                value = resolver(query)
                if asyncio.iscoroutine(value):
                    value = await value
                return value
            code, rows = await line_check.ask(way, query)
            return dict(rcode=code, addresses=rows)

        return await _finish_check(target_ip, network, resolve_fn, liveness)


async def _finish_check(target_ip, network, resolve_fn, liveness):
    parsed = ipaddress.ip_address(target_ip)
    is_v6 = parsed.version == 6
    tasks = []
    applicable_specs = []
    skipped = []
    for spec in ZONE_SPECS:
        if is_v6 and not spec['ipv6']:
            skipped.append(dict(
                zone=spec['zone'],
                label=spec['label'],
                status='not_applicable',
                code='IPV4_ONLY',
                code_address=None,
                informational=spec['informational'],
                meaning_key=spec['meaning_key'],
                delist_key=spec['delist_key'],
            ))
        else:
            applicable_specs.append(spec)
            tasks.append(_query_zone(spec, target_ip, resolve_fn=resolve_fn, liveness_check=liveness))
    queried = list(await asyncio.gather(*tasks))
    zones = queried + skipped

    abuse_rows = [row for row in queried if not row['informational']]
    listed_zones = [row['zone'] for row in abuse_rows if row['status'] == 'listed']
    policy_zones = [row['zone'] for row in abuse_rows if row['status'] == 'policy']
    clear_count = sum(1 for row in abuse_rows if row['status'] == 'clear')
    tor_row = next((row for row in queried if row['zone'] == line_check.TOR), None)
    tor_exit = bool(tor_row and tor_row['status'] == 'listed')

    min_clear = 1 if is_v6 else line_check.SOURCES
    if listed_zones:
        verdict = 'listed'
    elif clear_count >= min_clear:
        verdict = 'clean'
    else:
        verdict = 'unknown'

    return dict(
        status='ok',
        verdict=verdict,
        ip=target_ip,
        ip_version=parsed.version,
        ipv6_limited=is_v6,
        asn=network[0] if network else None,
        network=network[1] if network else None,
        zones=zones,
        listed_zones=listed_zones,
        policy_zones=policy_zones,
        tor_exit=tor_exit,
        general_steps=list(GENERAL_STEPS),
        checked_at=int(time.time()),
    )


def check_blacklist(ip='', *, resolver=None, way_factory=None, check_liveness=None):
    """Synchronous entry point for desktop API and CLI. Runs only on explicit call."""
    if ip is not None and not isinstance(ip, str):
        raise ValueError('invalid_ip')
    return asyncio.run(_run_check(ip or '', resolver=resolver, way_factory=way_factory,
                                  check_liveness=check_liveness))
