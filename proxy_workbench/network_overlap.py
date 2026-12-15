"""Aggregate the current private inventory without resolving or exposing endpoints."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import ipaddress
from itertools import combinations, islice
import re
import time

from . import network_facts


MAX_ITEMS = 10_000
MAX_PROVIDERS = 64
MAX_ORGANIZATIONS = 20
MAX_PAIRS = 200
MAX_SECONDS = 1.0

# Only literal IP endpoints qualify. A hostname, a scoped address and a
# credential-bearing URL are all unknown, never inputs to a resolver.
_LITERAL = re.compile(r'(?:(?:https?|socks4|socks5h?)://)?(?:\[([a-f0-9:.]+)\]|([0-9.]+)):(\d{1,5})',
                      re.ASCII | re.IGNORECASE)
_PRIVATE = re.compile(r'[@:/\\?#%=<>]|\d+(?:\.\d+){3}|\bsec_[0-9a-f]{32}\b|\w\.[a-z]{2,}\b', re.IGNORECASE)


def _label(value, limit):
    if not isinstance(value, str) or len(value) > limit or not value.isprintable() or _PRIVATE.search(value):
        return ''
    return value.strip()


def _address(proxy):
    if not isinstance(proxy, str) or len(proxy) > 512:
        return None
    match = _LITERAL.fullmatch(proxy)
    if not match or not 1 <= int(match[3]) <= 65535:
        return None
    try:
        if match[1]:
            ip = ipaddress.IPv6Address(match[1])
            return ip.ipv4_mapped or ip
        return ipaddress.IPv4Address(match[2])
    except ValueError:
        return None


def _lookup(lookup, ip):
    try:
        value = lookup(str(ip)) if lookup else None
        number = value.get('asn') if isinstance(value, dict) else None
        if type(number) is int and 0 < number < 2**32:
            return number, _label(value.get('org'), 200)
    except (OSError, ValueError, TypeError, LookupError, OverflowError, RuntimeError):
        # Keep the prefix evidence even if the optional local index is unreadable.
        pass
    return None, ''


def _facts(lookup, facts, ip):
    asn, org = _lookup(lookup, ip)
    explicit = facts.lookup(ip) if facts else None
    if not explicit:
        # The standard ASN index includes a name-based hosting heuristic.
        # It is never evidence for a network type.
        return asn, org, 'unknown', False
    number = explicit['asn']
    if number and asn and number != asn:
        # Two local sources disagree about this address. Do not mix their
        # owners or silently attach a type to the wrong autonomous system.
        return None, '', 'unknown', True
    if number:
        asn, org = number, _label(explicit['org'], 200) or org
    return asn, org, explicit['network_type'], False


def _weekly(item):
    history = item.get('history')
    if not isinstance(history, dict) or item.get('status') in ('delete_pending', 'unavailable'):
        return None, False
    if 'revision' in item or 'revision' in history:
        # True and 1.0 compare equal to revision 1 in Python. A versioned
        # check is evidence only for the same positive integer revision.
        current, saved = item.get('revision'), history.get('revision')
        if type(current) is not int or current < 1 or type(saved) is not int or current != saved:
            return None, False
    checks, passed = history.get('checks_7d'), history.get('passed_7d')
    trimmed = history.get('truncated') is True
    if type(checks) is int and type(passed) is int and checks > 0 and 0 <= passed <= checks:
        return passed > 0, trimmed
    return None, trimmed


def _families(networks):
    v4 = sum(version == 4 for version, _ in networks)
    return dict(ipv4_24=v4, ipv6_64=len(networks) - v4)


@dataclass
class _Stats:
    items: int = 0
    unknown_family: int = 0
    unknown_asn: int = 0
    unknown_org: int = 0
    history_truncated: int = 0
    unmeasured_items_7d: int = 0
    networks: set = field(default_factory=set)
    measured: set = field(default_factory=set)
    successful: set = field(default_factory=set)
    asns: dict = field(default_factory=lambda: defaultdict(set))
    types: Counter = field(default_factory=Counter)

    def observe(self, network, asn, org, passed, trimmed, kind):
        self.items += 1
        self.types[kind] += 1
        self.history_truncated += int(trimmed)
        if network is None:
            self.unknown_family += 1
            return
        self.networks.add(network)
        if asn is None:
            self.unknown_asn += 1
        else:
            self.asns[asn].add(network)
            self.unknown_org += int(not org)
        if passed is None:
            self.unmeasured_items_7d += 1
        else:
            self.measured.add(network)
            if passed:
                self.successful.add(network)

    def public(self):
        measured = len(self.measured)
        return dict(**_families(self.networks), networks=len(self.networks), unknown_family=self.unknown_family,
                    network_types={key: self.types[key] for key in network_facts.TYPES},
                    asns=len(self.asns), unknown_asn=self.unknown_asn, unknown_org=self.unknown_org,
                    measured_7d=measured, successful_7d=len(self.successful),
                    success_rate_7d=len(self.successful) / measured if measured else None,
                    unmeasured_7d=len(self.networks) - measured, unmeasured_items_7d=self.unmeasured_items_7d,
                    history_truncated=self.history_truncated)


def report(items, asn_db=None, *, facts=None):
    """Count distinct IPv4 /24 and IPv6 /64 prefixes in a bounded local snapshot.

    Success means at least one successful access in a measured prefix. Only
    personal_history's weekly counts qualify. Neither a status string nor
    the current availability of a site establishes a weekly denominator.
    """
    facts, error = network_facts.configured() if facts is None else (facts, None)
    evidence = network_facts.status(facts, error)
    evidence['asn_conflicts'] = 0
    deadline = time.monotonic() + MAX_SECONDS
    lookup = getattr(asn_db, 'lookup', None)
    if not callable(lookup):
        lookup = None
    total = len(items) if hasattr(items, '__len__') else None
    overall = _Stats()
    providers = {}
    cache, names = {}, {}
    reason = None
    for item in islice(items, MAX_ITEMS):
        if time.monotonic() >= deadline:
            reason = 'time_limit'
            break
        if not isinstance(item, dict):
            item = {}
        label = _label(item.get('provider'), 80)
        if label not in providers:
            if label and len(providers) - int('' in providers) >= MAX_PROVIDERS:
                reason = 'provider_limit'
                break
            providers[label] = _Stats()
        ip = _address(item.get('proxy'))
        network, asn, org, kind = None, None, '', 'unknown'
        if ip is not None:
            network = (ip.version, int(ip) >> (8 if ip.version == 4 else 64))
            if ip not in cache:
                cache[ip] = _facts(lookup, facts, ip)
            asn, org, kind, conflict = cache[ip]
            evidence['asn_conflicts'] += int(conflict)
            if asn is not None and org:
                if names.setdefault(asn, org) != org:
                    names[asn] = ''
        passed, trimmed = _weekly(item)
        overall.observe(network, asn, org, passed, trimmed, kind)
        providers[label].observe(network, asn, org, passed, trimmed, kind)
    if not reason and overall.items == MAX_ITEMS and (total is None or total > overall.items):
        reason = 'item_limit'
    if total is None and not reason:
        total = overall.items

    # Count owners once per label, regardless of repeated logins or ports.
    named = sorted(name for name in providers if name)
    network_owners = Counter(net for name in named for net in providers[name].networks)
    asn_owners = Counter(asn for name in named for asn in providers[name].asns)
    shared = {net for net, count in network_owners.items() if count > 1}
    shared_asns = {asn for asn, count in asn_owners.items() if count > 1}
    rows, pairs = [], []
    for name in named + ([''] if '' in providers else []):
        stats = providers[name]
        organizations = sorted(stats.asns, key=lambda n: (-len(stats.asns[n]), n))
        rows.append(dict(provider=name, items=stats.items, **stats.public(),
                         shared_networks=len(stats.networks & shared) if name else 0,
                         shared_asns=len(stats.asns.keys() & shared_asns) if name else 0,
                         organizations_truncated=len(organizations) > MAX_ORGANIZATIONS,
                         organizations=[dict(asn=n, org=names.get(n, ''), networks=len(stats.asns[n]))
                                        for n in organizations[:MAX_ORGANIZATIONS]]))
    for left, right in combinations(named, 2):
        a, b = providers[left], providers[right]
        common = a.networks & b.networks
        common_asns = len(a.asns.keys() & b.asns.keys())
        if common or common_asns:
            pairs.append(dict(left=left, right=right, shared_networks=len(common), shared_asns=common_asns,
                              **_families(common)))
    pairs.sort(key=lambda pair: (-pair['shared_networks'], -pair['shared_asns'], pair['left'], pair['right']))
    unknown = providers[''].items if '' in providers else 0
    truncated = bool(reason or len(pairs) > MAX_PAIRS or any(r['organizations_truncated'] for r in rows))
    incomplete = bool(truncated or error or (facts and overall.types['unknown'])
                      or unknown or overall.unknown_family or overall.unknown_asn or overall.unknown_org
                      or overall.history_truncated or overall.unmeasured_items_7d or '' in names.values())
    return dict(total=total, processed=overall.items, limit=MAX_ITEMS, provider_limit=MAX_PROVIDERS,
                seconds_limit=MAX_SECONDS, stop_reason=reason, truncated=truncated, incomplete=incomplete,
                asn_available=lookup is not None or bool(facts and facts.with_asn), network_facts=evidence,
                unknown_provider=unknown, shared_networks=len(shared),
                shared_asns=len(shared_asns), **overall.public(), providers=rows,
                overlap_count=len(pairs), overlaps=pairs[:MAX_PAIRS])
