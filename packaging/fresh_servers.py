"""Build the pre-checked public server list published every few hours on the `servers` branch.

    python packaging/fresh_servers.py --engine BINARY --out-dir DIR

The workflow "Fresh public servers" runs this on a GitHub runner with the engine built from
`native/android-vpn/engine` (`--placed` flag). Every server is asked at most once per run; only
servers that open a page and show a real exit country (without WARP hiding it) are kept.

What our last list had is asked first and is not lost when a list of somebody else does not arrive (fresh_known.py).
Machines and owners take turns (fresh_turns.py), a server that shows false pages leaves (fresh_honest.py), and the
summary says what every open list has given (fresh_sources.py).

Every decision (country names, titles, ordering, per-country limits, rare-country protection,
link rendering and summary JSON) lives in plain functions with no network calls.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict
from dataclasses import dataclass
import datetime
import importlib.util
import ipaddress
from itertools import zip_longest
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.nodes import hosting, links, public_nodes   # noqa: E402
from proxy_workbench.unblock.nodes.model import Node, UnblockError   # noqa: E402
from proxy_workbench.unblock.service import countries           # noqa: E402


def _load_sibling(name: str, filename: str):
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_life = _load_sibling('fresh_life', 'fresh_life.py')
fresh_quality = _load_sibling('fresh_quality', 'fresh_quality.py')
fresh_turns = _load_sibling('fresh_turns', 'fresh_turns.py')
fresh_known = _load_sibling('fresh_known', 'fresh_known.py')
fresh_sources = _load_sibling('fresh_sources', 'fresh_sources.py')
fresh_honest = _load_sibling('fresh_honest', 'fresh_honest.py')
left_out = _load_sibling('left_out', 'left_out.py')

PER_COUNTRY = 100
MAX_TOTAL = 3000
COUNTRY_FILE_LIMIT = 400
PER_SUBNET = 3
#: A country with so many steady machines does not need those that have just appeared or answer every other time.
ENOUGH = 10
STEADY = 2
#: On 2 January 2027 the lists had 12,944 candidates, and one round through all of them took under five minutes.
MAX_CANDIDATES = 16_000
BATCH_SIZE = 1000
BUDGET_SECONDS = 1500
LEAST_SERVERS = 100
KINDS = frozenset({'vless', 'vmess', 'trojan', 'ss', 'hysteria2', 'tuic', 'wireguard', 'anytls'})

#: ISO 3166-1 alpha-2 country and territory codes mapped to neutral, short English names.
#: Non-country codes (XX, T1, AP, EU, UN, ZZ) are intentionally omitted.
COUNTRY_NAMES: dict[str, str] = {
    'AD': 'Andorra',
    'AE': 'United Arab Emirates',
    'AF': 'Afghanistan',
    'AG': 'Antigua and Barbuda',
    'AI': 'Anguilla',
    'AL': 'Albania',
    'AM': 'Armenia',
    'AO': 'Angola',
    'AQ': 'Antarctica',
    'AR': 'Argentina',
    'AS': 'American Samoa',
    'AT': 'Austria',
    'AU': 'Australia',
    'AW': 'Aruba',
    'AX': 'Aland Islands',
    'AZ': 'Azerbaijan',
    'BA': 'Bosnia and Herzegovina',
    'BB': 'Barbados',
    'BD': 'Bangladesh',
    'BE': 'Belgium',
    'BF': 'Burkina Faso',
    'BG': 'Bulgaria',
    'BH': 'Bahrain',
    'BI': 'Burundi',
    'BJ': 'Benin',
    'BL': 'Saint Barthelemy',
    'BM': 'Bermuda',
    'BN': 'Brunei',
    'BO': 'Bolivia',
    'BQ': 'Caribbean Netherlands',
    'BR': 'Brazil',
    'BS': 'Bahamas',
    'BT': 'Bhutan',
    'BV': 'Bouvet Island',
    'BW': 'Botswana',
    'BY': 'Belarus',
    'BZ': 'Belize',
    'CA': 'Canada',
    'CC': 'Cocos Islands',
    'CD': 'DR Congo',
    'CF': 'Central African Republic',
    'CG': 'Congo',
    'CH': 'Switzerland',
    'CI': 'Cote d\'Ivoire',
    'CK': 'Cook Islands',
    'CL': 'Chile',
    'CM': 'Cameroon',
    'CN': 'China',
    'CO': 'Colombia',
    'CR': 'Costa Rica',
    'CU': 'Cuba',
    'CV': 'Cabo Verde',
    'CW': 'Curacao',
    'CX': 'Christmas Island',
    'CY': 'Cyprus',
    'CZ': 'Czechia',
    'DE': 'Germany',
    'DJ': 'Djibouti',
    'DK': 'Denmark',
    'DM': 'Dominica',
    'DO': 'Dominican Republic',
    'DZ': 'Algeria',
    'EC': 'Ecuador',
    'EE': 'Estonia',
    'EG': 'Egypt',
    'EH': 'Western Sahara',
    'ER': 'Eritrea',
    'ES': 'Spain',
    'ET': 'Ethiopia',
    'FI': 'Finland',
    'FJ': 'Fiji',
    'FK': 'Falkland Islands',
    'FM': 'Micronesia',
    'FO': 'Faroe Islands',
    'FR': 'France',
    'GA': 'Gabon',
    'GB': 'United Kingdom',
    'GD': 'Grenada',
    'GE': 'Georgia',
    'GF': 'French Guiana',
    'GG': 'Guernsey',
    'GH': 'Ghana',
    'GI': 'Gibraltar',
    'GL': 'Greenland',
    'GM': 'Gambia',
    'GN': 'Guinea',
    'GP': 'Guadeloupe',
    'GQ': 'Equatorial Guinea',
    'GR': 'Greece',
    'GS': 'South Georgia',
    'GT': 'Guatemala',
    'GU': 'Guam',
    'GW': 'Guinea-Bissau',
    'GY': 'Guyana',
    'HK': 'Hong Kong',
    'HM': 'Heard and McDonald Islands',
    'HN': 'Honduras',
    'HR': 'Croatia',
    'HT': 'Haiti',
    'HU': 'Hungary',
    'ID': 'Indonesia',
    'IE': 'Ireland',
    'IL': 'Israel',
    'IM': 'Isle of Man',
    'IN': 'India',
    'IO': 'British Indian Ocean Territory',
    'IQ': 'Iraq',
    'IR': 'Iran',
    'IS': 'Iceland',
    'IT': 'Italy',
    'JE': 'Jersey',
    'JM': 'Jamaica',
    'JO': 'Jordan',
    'JP': 'Japan',
    'KE': 'Kenya',
    'KG': 'Kyrgyzstan',
    'KH': 'Cambodia',
    'KI': 'Kiribati',
    'KM': 'Comoros',
    'KN': 'Saint Kitts and Nevis',
    'KP': 'North Korea',
    'KR': 'South Korea',
    'KW': 'Kuwait',
    'KY': 'Cayman Islands',
    'KZ': 'Kazakhstan',
    'LA': 'Laos',
    'LB': 'Lebanon',
    'LC': 'Saint Lucia',
    'LI': 'Liechtenstein',
    'LK': 'Sri Lanka',
    'LR': 'Liberia',
    'LS': 'Lesotho',
    'LT': 'Lithuania',
    'LU': 'Luxembourg',
    'LV': 'Latvia',
    'LY': 'Libya',
    'MA': 'Morocco',
    'MC': 'Monaco',
    'MD': 'Moldova',
    'ME': 'Montenegro',
    'MF': 'Saint Martin',
    'MG': 'Madagascar',
    'MH': 'Marshall Islands',
    'MK': 'North Macedonia',
    'ML': 'Mali',
    'MM': 'Myanmar',
    'MN': 'Mongolia',
    'MO': 'Macao',
    'MP': 'Northern Mariana Islands',
    'MQ': 'Martinique',
    'MR': 'Mauritania',
    'MS': 'Montserrat',
    'MT': 'Malta',
    'MU': 'Mauritius',
    'MV': 'Maldives',
    'MW': 'Malawi',
    'MX': 'Mexico',
    'MY': 'Malaysia',
    'MZ': 'Mozambique',
    'NA': 'Namibia',
    'NC': 'New Caledonia',
    'NE': 'Niger',
    'NF': 'Norfolk Island',
    'NG': 'Nigeria',
    'NI': 'Nicaragua',
    'NL': 'Netherlands',
    'NO': 'Norway',
    'NP': 'Nepal',
    'NR': 'Nauru',
    'NU': 'Niue',
    'NZ': 'New Zealand',
    'OM': 'Oman',
    'PA': 'Panama',
    'PE': 'Peru',
    'PF': 'French Polynesia',
    'PG': 'Papua New Guinea',
    'PH': 'Philippines',
    'PK': 'Pakistan',
    'PL': 'Poland',
    'PM': 'Saint Pierre and Miquelon',
    'PN': 'Pitcairn Islands',
    'PR': 'Puerto Rico',
    'PS': 'Palestine',
    'PT': 'Portugal',
    'PW': 'Palau',
    'PY': 'Paraguay',
    'QA': 'Qatar',
    'RE': 'Reunion',
    'RO': 'Romania',
    'RS': 'Serbia',
    'RU': 'Russia',
    'RW': 'Rwanda',
    'SA': 'Saudi Arabia',
    'SB': 'Solomon Islands',
    'SC': 'Seychelles',
    'SD': 'Sudan',
    'SE': 'Sweden',
    'SG': 'Singapore',
    'SH': 'Saint Helena',
    'SI': 'Slovenia',
    'SJ': 'Svalbard and Jan Mayen',
    'SK': 'Slovakia',
    'SL': 'Sierra Leone',
    'SM': 'San Marino',
    'SN': 'Senegal',
    'SO': 'Somalia',
    'SR': 'Suriname',
    'SS': 'South Sudan',
    'ST': 'Sao Tome and Principe',
    'SV': 'El Salvador',
    'SX': 'Sint Maarten',
    'SY': 'Syria',
    'SZ': 'Eswatini',
    'TC': 'Turks and Caicos Islands',
    'TD': 'Chad',
    'TF': 'French Southern Territories',
    'TG': 'Togo',
    'TH': 'Thailand',
    'TJ': 'Tajikistan',
    'TK': 'Tokelau',
    'TL': 'Timor-Leste',
    'TM': 'Turkmenistan',
    'TN': 'Tunisia',
    'TO': 'Tonga',
    'TR': 'Turkey',
    'TT': 'Trinidad and Tobago',
    'TV': 'Tuvalu',
    'TW': 'Taiwan',
    'TZ': 'Tanzania',
    'UA': 'Ukraine',
    'UG': 'Uganda',
    'UM': 'U.S. Outlying Islands',
    'US': 'United States',
    'UY': 'Uruguay',
    'UZ': 'Uzbekistan',
    'VA': 'Vatican City',
    'VC': 'Saint Vincent and the Grenadines',
    'VE': 'Venezuela',
    'VG': 'British Virgin Islands',
    'VI': 'U.S. Virgin Islands',
    'VN': 'Vietnam',
    'VU': 'Vanuatu',
    'WF': 'Wallis and Futuna',
    'WS': 'Samoa',
    'YE': 'Yemen',
    'YT': 'Mayotte',
    'ZA': 'South Africa',
    'ZM': 'Zambia',
    'ZW': 'Zimbabwe',
}


@dataclass(frozen=True)
class Measured:
    """One server that opened a page and showed a country behind it."""

    node: Node
    country: str
    delay: int
    kbps: int = 0
    checks: int = 1
    life_hours: int = 0
    passes_24h: int = 0
    attempts_24h: int = 0
    exit_ip: str = ''
    verified_twice: bool = False
    network: int = 0                    # the number of the network in which the server itself stands, 0: unknown


def life_tier(checks: int) -> int:
    """Coarse survival tier: lower is better (long-living servers first)."""
    if checks >= 17:
        return 0
    if checks >= 9:
        return 1
    if checks >= 5:
        return 2
    if checks >= 2:
        return 3
    return 4


def speed_class(kbps: int) -> int:
    """Coarse download speed class: lower is better. Unmeasured sits before slow (< 1 Mbps)."""
    if kbps >= 10_000:
        return 0
    if kbps >= 3_000:
        return 1
    if kbps >= 1_000:
        return 2
    if kbps <= 0:
        return 3
    return 4


def rank_key(row: Measured) -> tuple[int, int, int, int, int, int, int, int, bool, bool, str]:
    """Ordering key within a country: 24h stability, life tier, speed class, delay, tie-breakers."""
    if row.attempts_24h > 0:
        stab = fresh_quality.stability_tier(row.passes_24h, row.attempts_24h)
        neg_rate = -round(1000 * row.passes_24h / row.attempts_24h)
        neg_passes = -row.passes_24h
        skip_verify = bool(row.node.options.get('skip-cert-verify'))
    else:
        stab = life_tier(row.checks)
        neg_rate = 0
        neg_passes = 0
        skip_verify = False
    return (
        stab,
        neg_rate,
        neg_passes,
        life_tier(row.checks),
        speed_class(row.kbps),
        row.delay,
        -row.checks,
        -row.kbps,
        skip_verify,
        row.node.port != 443,
        row.node.key,
    )


def valid_country(code: str | None) -> str | None:
    """Normalized ISO 3166-1 alpha-2 code if known, else None."""
    if not isinstance(code, str):
        return None
    normalized = code.strip().upper()
    return normalized if normalized in COUNTRY_NAMES else None


def flag(code: str) -> str:
    """Regional-indicator flag emoji for a valid ISO 3166-1 alpha-2 code."""
    normalized = valid_country(code)
    if normalized is None:
        raise ValueError(f'Unknown country code: {code!r}')
    return ''.join(chr(0x1F1E6 + ord(letter) - ord('A')) for letter in normalized)


def country_name(code: str) -> str:
    """Short neutral English name for a valid ISO 3166-1 alpha-2 code."""
    normalized = valid_country(code)
    if normalized is None:
        raise ValueError(f'Unknown country code: {code!r}')
    return COUNTRY_NAMES[normalized]


def format_speed(kbps: int) -> str:
    """Short readable speed mark (e.g. '14 Mbps', '2.5 Mbps', '640 kbps')."""
    value = int(round(kbps))
    if value < 1000:
        return f'{value} kbps'
    if value < 10_000:
        return f'{value / 1000:.1f}'.removesuffix('.0') + ' Mbps'
    return f'{round(value / 1000)} Mbps'


def format_title(code: str, delay_ms: int, *, life_hours: int = 0, kbps: int = 0) -> str:
    """Title format: flag, English country name, delay in ms, optional life and speed marks."""
    delay = max(1, int(round(delay_ms)))
    parts = [f'{flag(code)} {country_name(code)} {delay} ms']
    if int(life_hours) >= 1:
        parts.append(f'{int(life_hours)} h')
    if int(kbps) > 0:
        parts.append(format_speed(kbps))
    return ' · '.join(parts)


def subnet(server: str) -> str:
    """The neighbourhood of an address: IPv4 /24, IPv6 /48, or last two domain labels."""
    try:
        address = ipaddress.ip_address(server)
    except ValueError:
        return '.'.join(server.lower().split('.')[-2:])
    return str(ipaddress.ip_network((address, 24 if address.version == 4 else 48), strict=False))


def upstream_sources(catalog=None) -> tuple:
    """All catalog sources except our own published fresh list."""
    items = public_nodes.catalog() if catalog is None else catalog
    return tuple(source for source in items if source.id != public_nodes.FRESH.id)


def exportable(node: Node) -> bool:
    """True if the node kind is supported and serializes cleanly as a share link."""
    if node.kind not in KINDS:
        return False
    try:
        links.to_link(node)
    except UnblockError:
        return False
    return True


def order_candidates(nodes, limit: int = MAX_CANDIDATES, *, known=frozenset()) -> list[Node]:
    """Filter suspicious nodes, deduplicate endpoints, and test rare claimed countries first.

    `known`: short keys of those that have answered in the last day. They come before all others, whatever the limit is.
    """
    # public_nodes.collect() already enforces public_host() on upstream lists.
    clean_nodes, _ = fresh_quality.filter_suspicious_nodes(
        (node for node in nodes if exportable(node)),
        check_public=False,
    )
    deduped_nodes, _ = fresh_quality.dedupe_candidates(clean_nodes, known=known)
    result = [node for node in deduped_nodes if node.key[:16] in known][:limit]
    if result:
        deduped_nodes = [node for node in deduped_nodes if node.key[:16] not in known]
    groups: dict[str, list[Node]] = defaultdict(list)
    unnamed: list[Node] = []
    for node in deduped_nodes:
        code = valid_country(countries.from_title(node.name))
        if code is not None:
            groups[code].append(node)
        else:
            unnamed.append(node)
    ordered_codes = sorted(groups, key=lambda code: (len(groups[code]), code))
    for turn in zip_longest(*(groups[code] for code in ordered_codes)):
        for node in turn:
            if node is not None:
                if len(result) >= limit:
                    return result
                result.append(node)
    if unnamed and len(result) < limit:
        result.extend(unnamed[:limit - len(result)])
    return result


def choose_for_country(
    rows: list[Measured],
    *,
    limit: int = PER_COUNTRY,
    per_subnet: int = PER_SUBNET,
    owner_of: dict[str, str] | None = None,
) -> list[Measured]:
    """Best servers for one country: every machine once before any second door to it, owners and subnets in turn.

    Of the servers that had answered only once, half were silent three hours later. Where a country has enough steady
    ones they wait until they have answered in the next run as well. Their answers are counted meanwhile.
    """
    best: dict[str, Measured] = {}
    for row in rows:
        if row.delay <= 0:
            continue
        previous = best.get(row.node.key)
        if previous is None or rank_key(row) < rank_key(previous):
            best[row.node.key] = row
    candidates, _ = fresh_quality.dedupe_measured(best.values(), rank_key, by_exit=False)
    steady = [row for row in candidates if rank_key(row)[0] <= STEADY]
    if len({fresh_turns.machine(row) for row in steady}) >= ENOUGH:
        candidates = steady
    return fresh_turns.arrange(candidates, rank_key, near=subnet, owner_of=owner_of, per_subnet=per_subnet)[:max(0, limit)]


def allocate_limits(by_country: dict[str, list[Measured]], *, total: int = MAX_TOTAL) -> dict[str, int]:
    """Water-filling quota so rare countries are never cut in favour of large ones."""
    available = {code: rows for code, rows in by_country.items() if rows}
    quota = dict.fromkeys(available, 0)
    remaining = max(0, int(total))
    while remaining > 0:
        need = [code for code, count in quota.items() if count < len(available[code])]
        if not need:
            break
        if remaining >= len(need):
            for code in need:
                quota[code] += 1
            remaining -= len(need)
        else:
            need.sort(key=lambda code: (len(available[code]), rank_key(available[code][quota[code]]), code))
            for code in need[:remaining]:
                quota[code] += 1
            break
    return quota


def _normalize_measured(row: Measured, code: str) -> Measured:
    return Measured(
        node=row.node,
        country=code,
        delay=int(row.delay),
        kbps=max(0, int(row.kbps)),
        checks=max(1, int(row.checks)),
        life_hours=max(0, int(row.life_hours)),
        passes_24h=max(0, int(row.passes_24h)),
        attempts_24h=max(0, int(row.attempts_24h)),
        exit_ip=row.exit_ip.strip() if isinstance(row.exit_ip, str) else '',
        verified_twice=bool(row.verified_twice),
        network=row.network,
    )


def select_servers(
    measured: list[Measured],
    *,
    per_country: int = PER_COUNTRY,
    total: int = MAX_TOTAL,
    per_subnet: int = PER_SUBNET,
) -> tuple[list[Measured], dict[str, int]]:
    """Choose up to `per_country` per country and `total` overall, interleaved across countries."""
    grouped: dict[str, list[Measured]] = defaultdict(list)
    for row in measured:
        code = valid_country(row.country)
        if code is None or row.delay <= 0:
            continue
        grouped[code].append(_normalize_measured(row, code))
    owner_of = fresh_turns.owners(measured)
    by_country = {
        code: choose_for_country(rows, limit=per_country, per_subnet=per_subnet, owner_of=owner_of)
        for code, rows in grouped.items()
    }
    quota = allocate_limits(by_country, total=total)
    trimmed = {code: by_country[code][:count] for code, count in quota.items() if count > 0}
    counts = {code: len(trimmed[code]) for code in sorted(trimmed)}
    ordered_codes = sorted(
        trimmed,
        key=lambda code: (
            fresh_quality.stability_tier(trimmed[code][0].passes_24h, trimmed[code][0].attempts_24h)
            if trimmed[code][0].attempts_24h > 0 else 0,
            trimmed[code][0].delay,
            code,
        ),
    )
    chosen: list[Measured] = []
    for turn in zip_longest(*(trimmed[code] for code in ordered_codes)):
        for row in turn:
            if row is not None:
                chosen.append(row)
    return chosen, counts


def select_country_files(
    measured: list[Measured],
    *,
    limit: int = COUNTRY_FILE_LIMIT,
    per_subnet: int = PER_SUBNET,
) -> dict[str, list[Measured]]:
    """All answering servers per country up to `limit`, preferring subnet diversity."""
    grouped: dict[str, list[Measured]] = defaultdict(list)
    for row in measured:
        code = valid_country(row.country)
        if code is None or row.delay <= 0:
            continue
        grouped[code].append(_normalize_measured(row, code))
    owner_of = fresh_turns.owners(measured)
    return {
        code: choose_for_country(grouped[code], limit=limit, per_subnet=per_subnet, owner_of=owner_of)
        for code in sorted(grouped)
    }


def render_links(chosen: list[Measured]) -> str:
    """Render one share link per line with readable title and optional life/speed marks."""
    if not chosen:
        return ''
    rendered = []
    for row in chosen:
        # Programs of any age read a title in parts and pass over one that they do not know.
        titled = Node(
            hosting.titled(format_title(row.country, row.delay, life_hours=row.life_hours, kbps=row.kbps), row.network),
            row.node.options,
            'public',
        )
        rendered.append(links.to_link(titled))
    return '\n'.join(rendered) + '\n'


def build_summary(
    chosen: list[Measured],
    *,
    asked: int,
    opened: int,
    answered: int,
    checked_at: str | None = None,
    recheck: dict | None = None,
    reliable: dict | None = None,
    deduped: int = 0,
    spoof_dropped: int = 0,
    sources: dict | None = None,
    honest: dict | None = None,
    carried: int = 0,
) -> dict:
    """Small JSON summary next to fresh.txt: timestamp, counts, and per-country stats."""
    counts: dict[str, int] = defaultdict(int)
    delays: dict[str, list[int]] = defaultdict(list)
    life_vals: dict[str, list[int]] = defaultdict(list)
    speed_vals: dict[str, list[int]] = defaultdict(list)
    machines: dict[str, set[str]] = defaultdict(set)
    for row in chosen:
        code = valid_country(row.country)
        if code is None:
            continue
        counts[code] += 1
        machines[code].add(fresh_turns.machine(row))
        delays[code].append(int(row.delay))
        life_vals[code].append(max(0, int(row.life_hours)))
        if row.kbps > 0:
            speed_vals[code].append(int(row.kbps))
    stamp = checked_at or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    summary = {
        'schema': 1,
        'checked_at': stamp,
        'asked': int(asked),
        'opened': int(opened),
        'answered': int(answered),
        'published': len(chosen),
        'countries': {code: counts[code] for code in sorted(counts)},
        # Several entries can lead to one machine. So many different ones there are.
        'machines': {code: len(machines[code]) for code in sorted(machines)},
        'median_ms': {code: int(round(statistics.median(delays[code]))) for code in sorted(delays)},
        'median_life_h': {code: int(round(statistics.median(life_vals[code]))) for code in sorted(life_vals)},
    }
    if speed_vals:
        summary['median_kbps'] = {
            code: int(round(statistics.median(speed_vals[code])))
            for code in sorted(speed_vals)
        }
    if isinstance(recheck, dict) and recheck:
        summary['recheck'] = recheck
    if isinstance(reliable, dict) and reliable:
        summary['reliable'] = reliable
    if int(deduped) > 0:
        summary['deduped'] = int(deduped)
    if int(spoof_dropped) > 0:
        summary['spoof_dropped'] = int(spoof_dropped)
    if int(carried) > 0:
        summary['carried'] = int(carried)
    if honest:
        summary['false_pages'] = honest
    if sources:
        summary['sources'] = sources
    return summary


def _parse_engine_rows(raw_output: str, batch: list[Node]) -> tuple[list[Measured], int]:
    """Parse JSON stdout from `engine --placed` into (measured_with_country, opened_count)."""
    parsed = json.loads(raw_output)
    if not isinstance(parsed, list):
        raise ValueError('Engine output must be a JSON list')
    measured: list[Measured] = []
    opened = 0
    for item in parsed:
        kbps = 0
        exit_ip = ''
        if isinstance(item, dict):
            if item.get('forged') is True:
                continue
            at, delay, country = item.get('at'), item.get('delay'), item.get('country', '')
            raw_kbps = item.get('kbps', 0)
            if type(raw_kbps) is int and raw_kbps > 0:
                kbps = raw_kbps
            if 'exit' in item and item.get('exit') not in (None, ''):
                validated_exit = fresh_quality.valid_global_exit_ip(item.get('exit'))
                if validated_exit is None:
                    continue
                exit_ip = validated_exit
        elif isinstance(item, list) and len(item) >= 2:
            at, delay = item[0], item[1]
            country = item[2] if len(item) >= 3 else ''
        else:
            continue
        if type(at) is not int or not 0 <= at < len(batch):
            continue
        if type(delay) is not int or not 0 < delay <= fresh_quality.MAX_SANE_DELAY_MS:
            continue
        opened += 1
        code = valid_country(country)
        if code is not None:
            measured.append(Measured(batch[at], code, delay, kbps=kbps, exit_ip=exit_ip))
    return measured, opened


def run_engine(
    engine: Path,
    nodes: list[Node],
    *,
    batch_size: int = BATCH_SIZE,
    budget: float = BUDGET_SECONDS,
    speed_budget: float | None = None,
    runner=subprocess.run,
    clock=time.monotonic,
) -> tuple[list[Measured], int, int]:
    """Ask each candidate once in batches using `engine --placed` within the wall-clock budget."""
    measured: list[Measured] = []
    asked = 0
    opened = 0
    step = max(1, batch_size)
    total_batches = max(1, (len(nodes) + step - 1) // step)
    speed_left = min(240.0, budget * 0.4) if speed_budget is None else max(0.0, float(speed_budget))
    deadline = clock() + budget
    for batch_idx, start in enumerate(range(0, len(nodes), step)):
        remaining = deadline - clock()
        if remaining < 30 and asked > 0:
            break
        batches_after = max(0, total_batches - batch_idx - 1)
        reserve = batches_after * 25.0 + 30.0
        if speed_left <= 0 or remaining <= reserve:
            batch_speed = 0
        else:
            batch_speed = int(min(speed_left, remaining - reserve))
        batch = nodes[start:start + step]
        payload = json.dumps([node.outbound() for node in batch])
        timeout = max(30, min(900, remaining))
        batch_start = clock()
        old_env = os.environ.get('SEEDTOOL_SPEED_BUDGET')
        os.environ['SEEDTOOL_SPEED_BUDGET'] = str(batch_speed)
        try:
            answer = runner(
                [str(engine), '--placed'],
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=True,
            )
        except subprocess.SubprocessError:
            if not measured:
                raise
            break  # What the batches before it have found is still a good list.
        finally:
            if old_env is None:
                os.environ.pop('SEEDTOOL_SPEED_BUDGET', None)
            else:
                os.environ['SEEDTOOL_SPEED_BUDGET'] = old_env
        if batch_speed > 0:
            elapsed = max(0.0, clock() - batch_start)
            speed_left = max(0.0, speed_left - min(float(batch_speed), elapsed))
        batch_measured, batch_opened = _parse_engine_rows(answer.stdout, batch)
        asked += len(batch)
        opened += batch_opened
        measured.extend(batch_measured)
    return measured, asked, opened


def network_numbers(path, *, download=None):
    """address -> number of its network, from the free database of DB-IP. Without it the list only lacks the numbers."""
    from proxy_workbench.proxies.checks.geography import geoip
    if path is None:
        return lambda address: 0
    try:
        if not path.is_file():
            if download is None:
                from proxy_workbench.proxies.checks.engine import download_geoip as download
            path.parent.mkdir(parents=True, exist_ok=True)
            asyncio.run(download(path, url=geoip.ASN_URL, validate=geoip.validate_asn_download))
        database = geoip.AsnDB.from_file(path)
    except Exception as exc:            # Whatever is wrong with somebody else's file, the servers are published.
        print(f'No numbers of networks ({type(exc).__name__}).', file=sys.stderr)
        return lambda address: 0
    return lambda address: (database.lookup(address) or {}).get('asn', 0)


def dialed_address(node):
    """The address that a client connects to, when the list has it as a number. A name can move, and nobody asks for it here."""
    try:
        return str(ipaddress.ip_address(node.server))
    except ValueError:
        return ''


async def collect_upstream(fetch=None, timeout: float = 120.0):
    """Collect nodes from all upstream catalog lists, excluding our own fresh list."""
    return await fresh_sources.collect(fetch, upstream_sources(), timeout=timeout)


def _atomic_write(path: Path, text: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f'.{path.name}.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _look_at_pages(args, rows, prev_life, now_ts, *, runner, clock) -> tuple[list[Measured], set[str], dict]:
    """The servers without those that show false pages, the marks of these, and two numbers for the summary."""
    if args.honest_budget <= 0:
        return rows, set(), {}
    short = {row.node.key for row in fresh_quality.select_reliable(rows, rank_fn=rank_key, limit=args.reliable_limit)}
    # If the time runs out, the short list has been looked at.
    due = sorted((row.node for row in rows if row.node.key in short or fresh_honest.due(row.node.key, prev_life, now_ts)),
                 key=lambda node: node.key not in short)
    false, looked = fresh_honest.look(args.engine, due, budget=args.honest_budget, runner=runner, clock=clock)
    kept, marks = fresh_honest.without(rows, false, fresh_quality.canonical_host)
    return kept, marks, {'looked': looked, 'dropped': len(rows) - len(kept)}


def _poor_lists(prev_dir: Path | None) -> frozenset[str]:
    if prev_dir is None:
        return frozenset()
    try:
        return fresh_sources.poor(json.loads((prev_dir / 'fresh.json').read_text(encoding='utf-8')))
    except (OSError, ValueError, RecursionError):
        return frozenset()


def _parse_now_timestamp(now: str | None) -> tuple[str, int]:
    if now:
        text = now.strip()
        iso = text[:-1] + '+00:00' if text.endswith(('Z', 'z')) else text
        dt = datetime.datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        dt = dt.astimezone(datetime.timezone.utc)
    else:
        dt = datetime.datetime.now(datetime.timezone.utc)
    return dt.strftime('%Y-%m-%dT%H:%M:%SZ'), int(dt.timestamp())


def main(
    argv=None,
    *,
    fetch=None,
    runner=subprocess.run,
    clock=time.monotonic,
    sleeper=time.sleep,
    now: str | None = None,
) -> int:
    """Entry point. Returns 0 on publish, 2 when too few servers answered, 1 on hard failure."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine', type=Path, required=True, help='path to engine binary supporting --placed')
    parser.add_argument('--out-dir', type=Path, required=True, help='directory for fresh.txt and fresh.json')
    parser.add_argument('--prev-dir', type=Path, default=None, help='optional previous servers snapshot for life.json')
    parser.add_argument('--least', type=int, default=LEAST_SERVERS, help='keep previous list if fewer answer')
    parser.add_argument('--per-country', type=int, default=PER_COUNTRY, help='max servers per country')
    parser.add_argument('--total', type=int, default=MAX_TOTAL, help='max servers overall')
    parser.add_argument('--country-limit', type=int, default=COUNTRY_FILE_LIMIT, help='max servers per country file')
    parser.add_argument('--max-candidates', type=int, default=MAX_CANDIDATES, help='max upstream servers to probe')
    parser.add_argument('--batch', type=int, default=BATCH_SIZE, help='servers per engine invocation')
    parser.add_argument('--honest-budget', type=int, default=0, help='seconds for a look at false certificates and pages')
    parser.add_argument('--budget', type=int, default=BUDGET_SECONDS, help='total probe time budget in seconds')
    parser.add_argument('--speed-budget', type=int, default=240, help='max total seconds for speed checks')
    parser.add_argument('--recheck-wait', type=int, default=0, help='seconds to wait before second verification pass')
    parser.add_argument('--recheck-budget', type=int, default=180, help='seconds budget for second verification pass')
    parser.add_argument('--networks', type=Path, default=None, help='DB-IP ASN Lite, downloaded there when it is absent')
    parser.add_argument('--reliable-limit', type=int, default=fresh_quality.RELIABLE_MAX, help='max servers in reliable.txt')
    args = parser.parse_args(argv)

    stamp, now_ts = _parse_now_timestamp(now)
    prev_life = (
        fresh_life.load_life(args.prev_dir / 'life.json', now_ts=now_ts)
        if args.prev_dir is not None else {}
    )
    prev_stability = (
        fresh_quality.load_stability(args.prev_dir / 'stability.json', now_ts=now_ts)
        if args.prev_dir is not None else fresh_quality.StabilityState()
    )

    try:
        collected = asyncio.run(collect_upstream(fetch=fetch))
    except UnblockError as exc:
        print(f'Upstream lists unavailable ({exc.code}): keeping the previous list.', file=sys.stderr)
        return 2

    before = fresh_known.previous(args.prev_dir)
    unlisted, unlisted_keys = fresh_known.carried(before, set(collected.named), prev_life, now_ts)
    if collected.silent:
        print(f'Lists that did not arrive: {", ".join(collected.silent)}.', file=sys.stderr)
    # Servers whose owners asked to be left out are not even asked.
    kept_nodes = left_out.keep_nodes([*collected.nodes, *unlisted])
    stay_out = prev_stability.false_pages
    if stay_out:
        kept_nodes = [node for node in kept_nodes if fresh_honest.mark(fresh_quality.canonical_host(node.server)) not in stay_out]
    # public_nodes.collect() already enforces public_host() on upstream lists.
    clean_nodes, spoof_counts = fresh_quality.filter_suspicious_nodes(kept_nodes, check_public=False)
    spoof_dropped = sum(spoof_counts.values())
    known = fresh_known.answered(prev_life, prev_stability)
    everyone = order_candidates(clean_nodes, limit=len(clean_nodes), known=known)
    candidates = fresh_sources.last(everyone, collected, _poor_lists(args.prev_dir), known)[:max(0, args.max_candidates)]
    asked_keys = {node.key for node in candidates}
    again = [node for node in fresh_known.few(before, countries.from_title) if node.key in asked_keys]
    if not candidates:
        print('No exportable upstream servers found: keeping the previous list.', file=sys.stderr)
        return 2

    recheck_stats: dict = {}
    try:
        if args.recheck_wait > 0:
            pass1_budget = max(60, args.budget - args.recheck_wait - args.recheck_budget)
            measured, asked, opened = run_engine(
                args.engine,
                candidates,
                batch_size=args.batch,
                budget=pass1_budget,
                speed_budget=0,
                runner=runner,
                clock=clock,
            )
            if measured:
                measured, recheck_stats = fresh_quality.recheck_survivors(
                    measured,
                    args.engine,
                    run_engine_fn=run_engine,
                    wait_seconds=args.recheck_wait,
                    recheck_budget=args.recheck_budget,
                    speed_budget=args.speed_budget,
                    batch_size=args.batch,
                    runner=runner,
                    clock=clock,
                    sleeper=sleeper,
                    again=again,
                )
        else:
            measured, asked, opened = run_engine(
                args.engine,
                candidates,
                batch_size=args.batch,
                budget=args.budget,
                speed_budget=args.speed_budget,
                runner=runner,
                clock=clock,
            )
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        print(f'Probe failed ({type(exc).__name__}).', file=sys.stderr)
        return 1

    enriched, network_of = [], network_numbers(args.networks)
    for row in measured:
        key = fresh_life.server_key(row.node)
        checks, _, hours = fresh_life.prospective(prev_life, key, now_ts)
        passes_24h, attempts_24h = fresh_quality.prospective_24h(prev_stability, key, now_ts)
        enriched.append(Measured(
            node=row.node,
            country=row.country,
            delay=row.delay,
            kbps=row.kbps,
            checks=checks,
            life_hours=hours,
            passes_24h=passes_24h,
            attempts_24h=attempts_24h,
            exit_ip=row.exit_ip,
            verified_twice=row.verified_twice,
            network=network_of(dialed_address(row.node)),
        ))

    answered_keys = {row.node.key for row in enriched}
    enriched, false_marks, honest = _look_at_pages(args, enriched, prev_life, now_ts, runner=runner, clock=clock)
    # Two doors to one machine stay two entries, as another protocol can pass where the first one is closed.
    deduped_enriched, deduped_dropped = fresh_quality.dedupe_measured(enriched, rank_key, by_exit=False)
    chosen, counts = select_servers(deduped_enriched, per_country=args.per_country, total=args.total)
    answered = len(deduped_enriched)
    if len(chosen) < args.least:
        print(
            f'Only {len(chosen)} servers answered with a country (need at least {args.least}): '
            'keeping the previous list.',
            file=sys.stderr,
        )
        return 2

    reliable_rows = fresh_quality.select_reliable(
        deduped_enriched,
        rank_fn=rank_key,
        limit=args.reliable_limit,
    )
    reliable_meta = (
        {'published': len(reliable_rows), 'countries': len({row.country for row in reliable_rows})}
        if reliable_rows else None
    )

    text = render_links(chosen)
    summary = build_summary(
        chosen,
        asked=asked,
        opened=opened,
        answered=answered,
        checked_at=stamp,
        recheck=recheck_stats or None,
        reliable=reliable_meta,
        deduped=deduped_dropped,
        spoof_dropped=spoof_dropped,
        sources=fresh_sources.results(collected, {node.key for node in candidates[:asked]}, answered_keys),
        honest=honest,
        carried=sum(row.node.key[:16] in unlisted_keys for row in enriched),
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write(args.out_dir / 'fresh.txt', text)
    if reliable_rows:
        _atomic_write(args.out_dir / 'reliable.txt', render_links(reliable_rows))
    _atomic_write(args.out_dir / 'fresh.json', json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    country_files = select_country_files(deduped_enriched, limit=args.country_limit)
    if country_files:
        servers_dir = args.out_dir / 'servers'
        servers_dir.mkdir(parents=True, exist_ok=True)
        for code, rows in country_files.items():
            if rows:
                _atomic_write(servers_dir / f'{code}.txt', render_links(rows))
    # What answered has passed, also when its country was full or another entry of the same endpoint was better.
    passed = {fresh_life.server_key(row.node) for row in enriched}
    new_life = fresh_life.update_life(prev_life, passed, now_ts, unlisted=unlisted_keys)
    fresh_life.save_life(args.out_dir / 'life.json', new_life, stamp)
    new_stability = fresh_quality.update_stability(prev_stability, passed, now_ts, false_marks=false_marks)
    fresh_quality.save_stability(args.out_dir / 'stability.json', new_stability, stamp)
    print(
        f'asked={asked} opened={opened} answered={answered} '
        f'published={len(chosen)} machines={sum(summary["machines"].values())} reliable={len(reliable_rows)} '
        f'countries={len(counts)} carried={summary.get("carried", 0)} false_pages={len(false_marks)}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
