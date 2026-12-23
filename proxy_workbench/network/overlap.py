"""Aggregate the current private inventory without resolving or exposing endpoints."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from itertools import combinations, islice
import ipaddress
import math
import re
import time

from . import facts as network_facts


MAX_ITEMS = 10_000
MAX_PROVIDERS = 64
MAX_ORGANIZATIONS = 20
MAX_PAIRS = 200
MAX_SECONDS = 1.0
WINDOW_SECONDS = 7 * 86400
OUTCOME_SCHEMA = 'network-outcomes/1'
_MAX_TIMESTAMP = 253402300799
_STALE_STATUSES = frozenset({'delete_pending', 'unavailable', 'expired'})
_ACCESS_ID = re.compile(r'acc_[0-9a-f]{24}', re.ASCII)
_STORAGES = frozenset(('session', 'system', 'file'))
_END = object()

_address = network_facts.endpoint_ip
_PRIVATE = re.compile(r'[@:/\\?#%=<>]|\d+(?:\.\d+){3}|\bsec_[0-9a-f]{32}\b|\w\.[a-z]{2,}\b', re.IGNORECASE)


def _label(value, limit):
    if not isinstance(value, str) or len(value) > limit or not value.isprintable() or _PRIVATE.search(value):
        return ''
    return value.strip()


def _facts(lookup, facts, ip):
    asn, org = network_facts.local_asn(lookup, ip)
    org = _label(org, 200)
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


def _validate_now(now):
    if now is None:
        return time.time(), date.today()
    if type(now) not in (int, float) or not 0 <= now <= _MAX_TIMESTAMP or not math.isfinite(now):
        raise ValueError('invalid_time')
    return float(now), datetime.fromtimestamp(now, timezone.utc).date()


def _is_timestamp(value):
    return type(value) in (int, float) and 0 <= value <= _MAX_TIMESTAMP and math.isfinite(value)


def _parse_expiry(value, today):
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value.strip()) < today
        except ValueError:
            return False
    return False


def _record_identity(item, history):
    raw_item_id = item.get('id') if 'id' in item else None
    if raw_item_id is not None and not isinstance(raw_item_id, str):
        return None, True
    item_id = raw_item_id.strip() if isinstance(raw_item_id, str) else ''
    hist_id = ''
    if isinstance(history, dict):
        acc_id = hid = ''
        if 'access_id' in history and history['access_id'] is not None:
            if not isinstance(history['access_id'], str):
                return None, True
            acc_id = history['access_id'].strip()
        if 'id' in history and history['id'] is not None:
            if not isinstance(history['id'], str):
                return None, True
            hid = history['id'].strip()
        if acc_id and hid and acc_id != hid:
            return None, True
        hist_id = acc_id or hid
        if item_id and hist_id and item_id != hist_id:
            return None, True
    record_id = item_id or hist_id
    return (record_id or None), False


def _parse_outcome(raw_item, now, today):
    if not isinstance(raw_item, dict):
        return None, 'invalid_history', None, None
    raw_rev = raw_item.get('revision')
    item_revision = raw_rev if type(raw_rev) is int and raw_rev >= 1 else None
    history = raw_item.get('history')
    record_id, bad_id = _record_identity(raw_item, history)
    if raw_item.get('status') in _STALE_STATUSES or _parse_expiry(raw_item.get('expires'), today):
        return record_id, 'stale_item', item_revision, None
    if bad_id:
        return None, 'invalid_history', item_revision, None
    if history is None:
        if ('access_revision' in raw_item
                and (type(raw_item.get('access_revision')) is not int
                     or raw_item.get('access_revision') != item_revision)):
            return record_id, 'revision_mismatch', item_revision, None
        return record_id, 'unmeasured', item_revision, None
    if not isinstance(history, dict):
        return record_id, 'invalid_history', item_revision, None
    if 'revision' in raw_item or 'access_revision' in raw_item or 'revision' in history:
        cur, saved = raw_item.get('revision'), history.get('revision')
        if type(cur) is not int or cur < 1 or type(saved) is not int or cur != saved:
            return record_id, 'revision_mismatch', item_revision, None
        if 'access_revision' in raw_item:
            acc_rev = raw_item.get('access_revision')
            if type(acc_rev) is not int or acc_rev != cur:
                return record_id, 'revision_mismatch', item_revision, None
    if 'checks_7d' in history or 'passed_7d' in history:
        checks, passed = history.get('checks_7d'), history.get('passed_7d')
        if type(checks) is not int or type(passed) is not int or checks < 0 or not 0 <= passed <= checks:
            return record_id, 'invalid_history', item_revision, None
    else:
        checks, passed = 0, 0
    failed = checks - passed
    if 'unknown_7d' in history:
        unknown = history['unknown_7d']
        if type(unknown) is not int or unknown < 0:
            return record_id, 'invalid_history', item_revision, None
    else:
        unknown = None
    trimmed_raw = history.get('truncated')
    if 'truncated' in history and trimmed_raw is not None and type(trimmed_raw) is not bool:
        return record_id, 'invalid_history', item_revision, None
    trimmed = trimmed_raw is True
    stability = history.get('stability_7d')
    site_failures = inconclusive = unclassified_neutral = 0
    if 'stability_7d' in history and stability is not None:
        if not isinstance(stability, dict):
            return record_id, 'invalid_history', item_revision, None
        if 'access_failures' in stability:
            if type(stability['access_failures']) is not int or stability['access_failures'] != failed:
                return record_id, 'invalid_history', item_revision, None
        if 'site_failures' in stability or 'inconclusive' in stability:
            sf, inc = stability.get('site_failures'), stability.get('inconclusive')
            if type(sf) is not int or type(inc) is not int or sf < 0 or inc < 0:
                return record_id, 'invalid_history', item_revision, None
            if unknown is not None and sf + inc != unknown:
                return record_id, 'invalid_history', item_revision, None
            unknown = sf + inc
            site_failures, inconclusive = sf, inc
        else:
            unknown = unknown or 0
            unclassified_neutral = unknown
        if 'observations' in stability:
            if type(stability['observations']) is not int or stability['observations'] != checks + unknown:
                return record_id, 'invalid_history', item_revision, None
    else:
        unknown = unknown or 0
        unclassified_neutral = unknown
    cutoff = now - WINDOW_SECONDS
    if isinstance(stability, dict):
        if 'last_definite_at' in stability:
            ld = stability['last_definite_at']
            if checks > 0:
                if not _is_timestamp(ld):
                    return record_id, 'invalid_history', item_revision, None
                if ld < cutoff or ld > now:
                    return record_id, 'stale_history', item_revision, None
            elif ld is not None:
                return record_id, 'invalid_history', item_revision, None
        if 'last_check_at' in stability:
            lc = stability['last_check_at']
            if checks + unknown > 0:
                if not _is_timestamp(lc):
                    return record_id, 'invalid_history', item_revision, None
                if lc < cutoff or lc > now:
                    return record_id, 'stale_history', item_revision, None
                if checks > 0 and 'last_definite_at' in stability and stability['last_definite_at'] > lc:
                    return record_id, 'invalid_history', item_revision, None
            elif lc is not None:
                return record_id, 'invalid_history', item_revision, None
    if 'last_ok' in history and history['last_ok'] is not None:
        lo = history['last_ok']
        if not _is_timestamp(lo):
            return record_id, 'invalid_history', item_revision, None
        if lo > now or (passed > 0 and lo < cutoff):
            return record_id, 'stale_history', item_revision, None
    if 'trimmed_at' in history and history['trimmed_at'] is not None:
        ta = history['trimmed_at']
        if not _is_timestamp(ta):
            return record_id, 'invalid_history', item_revision, None
        if ta > now:
            return record_id, 'stale_history', item_revision, None
    if (not isinstance(stability, dict) and checks + unknown > 0
            and 'checked_at' in raw_item and raw_item['checked_at'] is not None):
        ca = raw_item['checked_at']
        if not _is_timestamp(ca):
            return record_id, 'invalid_history', item_revision, None
        if ca < cutoff or ca > now:
            return record_id, 'stale_history', item_revision, None
    return record_id, 'ok', item_revision, (
        checks, passed, failed, unknown, site_failures, inconclusive, unclassified_neutral, trimmed
    )


@dataclass
class _OutcomeRow:
    record_id: str | None
    state: str
    item_revision: int | None
    payload: tuple | None
    provider: str
    ip: object
    network: tuple | None
    asn: int | None
    org: str
    kind: str
    conflict: bool

    def counts(self):
        if self.state == 'ok' and self.payload is not None:
            return self.payload
        return (0, 0, 0, 0, 0, 0, 0, False)


def _deduplicate_rows(rows, excluded):
    groups = defaultdict(list)
    unique = []
    for row in rows:
        if row.record_id is None:
            unique.append(row)
        else:
            groups[row.record_id].append(row)
    for group in groups.values():
        if len(group) == 1:
            unique.append(group[0])
            continue
        revs = [r.item_revision for r in group]
        if all(rev is not None for rev in revs):
            max_rev = max(revs)
            remaining = [r for r in group if r.item_revision == max_rev]
            excluded['stale_items'] += len(group) - len(remaining)
        elif any(rev is not None for rev in revs):
            excluded['conflicting_histories'] += len(group)
            continue
        else:
            remaining = group
        signatures = {(r.provider, r.ip, r.state, r.payload) for r in remaining}
        if len(signatures) == 1:
            excluded['duplicate_histories'] += len(remaining) - 1
            unique.append(remaining[0])
        else:
            excluded['conflicting_histories'] += len(remaining)
    return unique


@dataclass
class _OutcomeBucket:
    items: int = 0
    measured_items: int = 0
    unmeasured_items: int = 0
    neutral_only_items: int = 0
    history_truncated: int = 0
    passed: int = 0
    failed: int = 0
    checks: int = 0
    excluded_neutral: int = 0
    site_failures: int = 0
    inconclusive: int = 0
    unclassified_neutral: int = 0
    addresses: set = field(default_factory=set)
    measured_addresses: set = field(default_factory=set)
    networks: dict = field(default_factory=dict)

    def observe(self, row):
        checks, passed, failed, unknown, sf, inc, uncls, trimmed = row.counts()
        self.items += 1
        if checks > 0:
            self.measured_items += 1
        else:
            self.unmeasured_items += 1
            if unknown > 0:
                self.neutral_only_items += 1
        self.history_truncated += int(trimmed)
        self.passed += passed
        self.failed += failed
        self.checks += checks
        self.excluded_neutral += unknown
        self.site_failures += sf
        self.inconclusive += inc
        self.unclassified_neutral += uncls
        if row.ip is not None:
            self.addresses.add(row.ip)
            if checks > 0:
                self.measured_addresses.add(row.ip)
        if row.network is not None:
            net = self.networks.get(row.network)
            if net is None:
                self.networks[row.network] = [passed, failed, unknown]
            else:
                net[0] += passed
                net[1] += failed
                net[2] += unknown

    def _network_stats(self):
        v4 = sum(version == 4 for version, _ in self.networks)
        total = len(self.networks)
        measured = unmeasured = neutral_only = all_passed = mixed = all_failed = 0
        for p, f, u in self.networks.values():
            if p + f > 0:
                measured += 1
                if f == 0:
                    all_passed += 1
                elif p == 0:
                    all_failed += 1
                else:
                    mixed += 1
            else:
                unmeasured += 1
                if u > 0:
                    neutral_only += 1
        return dict(ipv4_24=v4, ipv6_64=total - v4, networks=total,
                    measured_networks=measured, unmeasured_networks=unmeasured,
                    neutral_only_networks=neutral_only, all_passed_networks=all_passed,
                    mixed_networks=mixed, all_failed_networks=all_failed)

    def public(self):
        return dict(
            items=self.items, measured_items=self.measured_items,
            unmeasured_items=self.unmeasured_items, neutral_only_items=self.neutral_only_items,
            unique_addresses=len(self.addresses), measured_addresses=len(self.measured_addresses),
            **self._network_stats(),
            passed=self.passed, failed=self.failed, checks=self.checks,
            success_rate=self.passed / self.checks if self.checks else None,
            error_rate=self.failed / self.checks if self.checks else None,
            excluded_neutral=self.excluded_neutral, site_failures=self.site_failures,
            inconclusive=self.inconclusive, unclassified_neutral=self.unclassified_neutral,
            history_truncated=self.history_truncated,
        )

    def subset_public(self):
        measured_nets = sum(1 for p, f, _ in self.networks.values() if p + f > 0)
        return dict(
            items=self.items, measured_items=self.measured_items,
            unique_addresses=len(self.addresses), measured_addresses=len(self.measured_addresses),
            networks=len(self.networks), measured_networks=measured_nets,
            passed=self.passed, failed=self.failed, checks=self.checks,
            success_rate=self.passed / self.checks if self.checks else None,
            error_rate=self.failed / self.checks if self.checks else None,
            excluded_neutral=self.excluded_neutral,
            history_truncated=self.history_truncated,
        )

    def comparison_side(self, unknown_asn_items):
        side = self.subset_public()
        side['unknown_asn_items'] = unknown_asn_items
        return side


@dataclass
class _NonIpBucket:
    items: int = 0
    measured_items: int = 0
    unmeasured_items: int = 0
    neutral_only_items: int = 0
    history_truncated: int = 0
    passed: int = 0
    failed: int = 0
    checks: int = 0
    excluded_neutral: int = 0
    site_failures: int = 0
    inconclusive: int = 0
    unclassified_neutral: int = 0

    def observe(self, row):
        checks, passed, failed, unknown, sf, inc, uncls, trimmed = row.counts()
        self.items += 1
        if checks > 0:
            self.measured_items += 1
        else:
            self.unmeasured_items += 1
            if unknown > 0:
                self.neutral_only_items += 1
        self.history_truncated += int(trimmed)
        self.passed += passed
        self.failed += failed
        self.checks += checks
        self.excluded_neutral += unknown
        self.site_failures += sf
        self.inconclusive += inc
        self.unclassified_neutral += uncls

    def public(self):
        return dict(
            items=self.items, measured_items=self.measured_items,
            unmeasured_items=self.unmeasured_items, neutral_only_items=self.neutral_only_items,
            passed=self.passed, failed=self.failed, checks=self.checks,
            success_rate=self.passed / self.checks if self.checks else None,
            error_rate=self.failed / self.checks if self.checks else None,
            excluded_neutral=self.excluded_neutral, site_failures=self.site_failures,
            inconclusive=self.inconclusive, unclassified_neutral=self.unclassified_neutral,
            history_truncated=self.history_truncated,
        )


def _subset_bucket(rows):
    bucket = _OutcomeBucket()
    for row in rows:
        bucket.observe(row)
    return bucket.subset_public()


def _build_outcomes(raw_rows, *, total, processed, stop_reason, asn_available, evidence, facts):
    excluded = dict(
        stale_items=0,
        stale_history=0,
        revision_mismatch=0,
        invalid_history=0,
        duplicate_histories=0,
        conflicting_histories=0,
    )
    rows = _deduplicate_rows(raw_rows, excluded)
    overall = _OutcomeBucket()
    families = dict(ipv4_24=_OutcomeBucket(), ipv6_64=_OutcomeBucket())
    unknown_family = _NonIpBucket()
    asns = defaultdict(_OutcomeBucket)
    asn_orgs = defaultdict(set)
    asn_providers = defaultdict(set)
    missing_asn = _OutcomeBucket()
    missing_asn_conflicts = 0
    providers = {}
    provider_unknown_family = defaultdict(_NonIpBucket)
    provider_missing_asn = defaultdict(_OutcomeBucket)
    provider_missing_conflicts = Counter()
    provider_asns = defaultdict(lambda: defaultdict(_OutcomeBucket))
    provider_rows = defaultdict(list)
    active_items = unknown_org = active_unknown_types = 0

    for row in rows:
        if row.state == 'stale_item':
            excluded['stale_items'] += 1
            continue
        active_items += 1
        if row.state == 'stale_history':
            excluded['stale_history'] += 1
        elif row.state == 'revision_mismatch':
            excluded['revision_mismatch'] += 1
        elif row.state == 'invalid_history':
            excluded['invalid_history'] += 1

        if row.provider not in providers:
            providers[row.provider] = _OutcomeBucket()
        overall.observe(row)
        providers[row.provider].observe(row)
        provider_rows[row.provider].append(row)
        if row.kind == 'unknown':
            active_unknown_types += 1

        if row.ip is None:
            unknown_family.observe(row)
            provider_unknown_family[row.provider].observe(row)
            continue

        families['ipv4_24' if row.ip.version == 4 else 'ipv6_64'].observe(row)
        if row.asn is None:
            missing_asn.observe(row)
            missing_asn_conflicts += int(row.conflict)
            provider_missing_asn[row.provider].observe(row)
            provider_missing_conflicts[row.provider] += int(row.conflict)
        else:
            asns[row.asn].observe(row)
            provider_asns[row.provider][row.asn].observe(row)
            if row.provider:
                asn_providers[row.asn].add(row.provider)
            if row.org:
                asn_orgs[row.asn].add(row.org)
            else:
                unknown_org += 1

    org_names = {n: (next(iter(orgs)) if len(orgs) == 1 else '') for n, orgs in asn_orgs.items()}
    sorted_asns = sorted(asns, key=lambda n: (-asns[n].checks, -len(asns[n].networks), n))
    asn_rows = [
        dict(asn=n, org=org_names.get(n, ''), provider_count=len(asn_providers[n]), **asns[n].public())
        for n in sorted_asns[:MAX_ORGANIZATIONS]
    ]

    named = sorted(name for name in providers if name)
    provider_list = []
    for name in named + ([''] if '' in providers else []):
        p_asns = provider_asns[name]
        p_sorted = sorted(p_asns, key=lambda n: (-p_asns[n].checks, -len(p_asns[n].networks), n))
        p_missing = dict(asn_conflicts=provider_missing_conflicts[name], **provider_missing_asn[name].public())
        provider_list.append(dict(
            provider=name,
            **providers[name].public(),
            unknown_family=provider_unknown_family[name].public(),
            missing_asn=p_missing,
            asn_count=len(p_sorted),
            asns_truncated=len(p_sorted) > MAX_ORGANIZATIONS,
            asns=[
                dict(asn=n, org=org_names.get(n, ''), **p_asns[n].public())
                for n in p_sorted[:MAX_ORGANIZATIONS]
            ],
        ))

    comparisons = []
    for left, right in combinations(named, 2):
        a_bucket, b_bucket = providers[left], providers[right]
        a_asns, b_asns = provider_asns[left], provider_asns[right]
        common_nets = a_bucket.networks.keys() & b_bucket.networks.keys()
        common_asns = a_asns.keys() & b_asns.keys()
        comparable = a_bucket.checks > 0 and b_bucket.checks > 0
        left_side = a_bucket.comparison_side(provider_missing_asn[left].items)
        right_side = b_bucket.comparison_side(provider_missing_asn[right].items)
        partial = bool(stop_reason is not None or a_bucket.history_truncated or b_bucket.history_truncated
                       or a_bucket.unmeasured_items or b_bucket.unmeasured_items)
        if common_nets:
            left_net_sub = _subset_bucket([r for r in provider_rows[left] if r.network in common_nets])
            right_net_sub = _subset_bucket([r for r in provider_rows[right] if r.network in common_nets])
            measured_common_nets = sum(
                1 for net in common_nets
                if (a_bucket.networks[net][0] + a_bucket.networks[net][1]
                    + b_bucket.networks[net][0] + b_bucket.networks[net][1]) > 0
            )
            net_comp = left_net_sub['checks'] > 0 and right_net_sub['checks'] > 0
            on_nets = dict(
                networks=len(common_nets),
                measured_networks=measured_common_nets,
                comparable=net_comp,
                left=left_net_sub,
                right=right_net_sub,
                success_rate_diff=(left_net_sub['success_rate'] - right_net_sub['success_rate']) if net_comp else None,
                error_rate_diff=(left_net_sub['error_rate'] - right_net_sub['error_rate']) if net_comp else None,
            )
        else:
            empty_sub = _subset_bucket(())
            on_nets = dict(
                networks=0, measured_networks=0, comparable=False,
                left=empty_sub, right=dict(empty_sub),
                success_rate_diff=None, error_rate_diff=None,
            )
        if common_asns:
            left_asn_sub = _subset_bucket([r for r in provider_rows[left] if r.asn in common_asns])
            right_asn_sub = _subset_bucket([r for r in provider_rows[right] if r.asn in common_asns])
            asn_comp = left_asn_sub['checks'] > 0 and right_asn_sub['checks'] > 0
            on_asns = dict(
                asns=len(common_asns),
                comparable=asn_comp,
                left=left_asn_sub,
                right=right_asn_sub,
                success_rate_diff=(left_asn_sub['success_rate'] - right_asn_sub['success_rate']) if asn_comp else None,
                error_rate_diff=(left_asn_sub['error_rate'] - right_asn_sub['error_rate']) if asn_comp else None,
            )
        else:
            empty_sub = _subset_bucket(())
            on_asns = dict(
                asns=0, comparable=False,
                left=empty_sub, right=dict(empty_sub),
                success_rate_diff=None, error_rate_diff=None,
            )
        comparisons.append(dict(
            left=left,
            right=right,
            comparable=comparable,
            partial=partial,
            success_rate_diff=(left_side['success_rate'] - right_side['success_rate']) if comparable else None,
            error_rate_diff=(left_side['error_rate'] - right_side['error_rate']) if comparable else None,
            shared_addresses=len(a_bucket.addresses & b_bucket.addresses),
            shared_networks=len(common_nets),
            left_only_networks=len(a_bucket.networks) - len(common_nets),
            right_only_networks=len(b_bucket.networks) - len(common_nets),
            shared_asns=len(common_asns),
            left_only_asns=len(a_asns) - len(common_asns),
            right_only_asns=len(b_asns) - len(common_asns),
            on_shared_networks=on_nets,
            on_shared_asns=on_asns,
        ))
    comparisons.sort(key=lambda pair: (
        not pair['comparable'],
        -pair['shared_networks'],
        -pair['shared_asns'],
        -(pair['on_shared_networks']['left']['checks'] + pair['on_shared_networks']['right']['checks']),
        pair['left'],
        pair['right'],
    ))

    unknown_provider = providers[''].items if '' in providers else 0
    truncated = bool(
        stop_reason
        or len(sorted_asns) > MAX_ORGANIZATIONS
        or len(comparisons) > MAX_PAIRS
        or any(p['asns_truncated'] for p in provider_list)
    )
    incomplete = bool(
        truncated
        or evidence['error']
        or (facts and active_unknown_types)
        or unknown_provider
        or unknown_family.items
        or missing_asn.items
        or unknown_org
        or any(not org_names.get(n, '') for n in asns)
        or overall.history_truncated
        or overall.unmeasured_items
        or any(excluded.values())
    )
    return dict(
        schema=OUTCOME_SCHEMA,
        total=total,
        processed=processed,
        active_items=active_items,
        limit=MAX_ITEMS,
        provider_limit=MAX_PROVIDERS,
        seconds_limit=MAX_SECONDS,
        stop_reason=stop_reason,
        truncated=truncated,
        incomplete=incomplete,
        asn_available=asn_available,
        network_facts=evidence,
        overall=overall.public(),
        families={key: bucket.public() for key, bucket in families.items()},
        unknown_family=unknown_family.public(),
        asn_count=len(sorted_asns),
        asns_truncated=len(sorted_asns) > MAX_ORGANIZATIONS,
        asns=asn_rows,
        missing_asn=dict(asn_conflicts=missing_asn_conflicts, **missing_asn.public()),
        providers=provider_list,
        provider_comparison_count=len(comparisons),
        provider_comparisons_truncated=len(comparisons) > MAX_PAIRS,
        provider_comparisons=comparisons[:MAX_PAIRS],
        excluded=excluded,
    )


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
                    network_types=network_facts.type_counts(self.types),
                    asns=len(self.asns), unknown_asn=self.unknown_asn, unknown_org=self.unknown_org,
                    measured_7d=measured, successful_7d=len(self.successful),
                    success_rate_7d=len(self.successful) / measured if measured else None,
                    unmeasured_7d=len(self.networks) - measured, unmeasured_items_7d=self.unmeasured_items_7d,
                    history_truncated=self.history_truncated)


def _analyze(items, asn_db=None, *, facts=None, include_legacy=True, include_outcomes=False, now=None):
    now_ts = today = None
    if include_outcomes or now is not None:
        now_ts, today = _validate_now(now)
    facts, error = network_facts.configured() if facts is None else (facts, None)
    evidence = network_facts.status(facts, error)
    evidence['asn_conflicts'] = 0
    deadline = time.monotonic() + MAX_SECONDS
    lookup = getattr(asn_db, 'lookup', None)
    if not callable(lookup):
        lookup = None
    total = len(items) if hasattr(items, '__len__') else None
    overall = _Stats() if include_legacy else None
    providers = {} if include_legacy else None
    seen_providers = set()
    cache, names = {}, {}
    outcome_rows = [] if include_outcomes else None
    processed = 0
    reason = None
    for raw_item in islice(items, MAX_ITEMS):
        if time.monotonic() >= deadline:
            reason = 'time_limit'
            break
        item = raw_item if isinstance(raw_item, dict) else {}
        label = _label(item.get('provider'), 80)
        if label not in seen_providers:
            if label and len(seen_providers) - int('' in seen_providers) >= MAX_PROVIDERS:
                reason = 'provider_limit'
                break
            seen_providers.add(label)
            if include_legacy:
                providers[label] = _Stats()
        ip = _address(item.get('proxy'))
        network, asn, org, kind, conflict = None, None, '', 'unknown', False
        if ip is not None:
            network = (ip.version, int(ip) >> (8 if ip.version == 4 else 64))
            if ip not in cache:
                cache[ip] = _facts(lookup, facts, ip)
            asn, org, kind, conflict = cache[ip]
            evidence['asn_conflicts'] += int(conflict)
            if include_legacy and asn is not None and org:
                if names.setdefault(asn, org) != org:
                    names[asn] = ''
        processed += 1
        if include_legacy:
            passed, trimmed = _weekly(item)
            overall.observe(network, asn, org, passed, trimmed, kind)
            providers[label].observe(network, asn, org, passed, trimmed, kind)
        if include_outcomes:
            record_id, state, item_revision, payload = _parse_outcome(raw_item, now_ts, today)
            outcome_rows.append(_OutcomeRow(
                record_id=record_id, state=state, item_revision=item_revision, payload=payload,
                provider=label, ip=ip, network=network, asn=asn, org=org, kind=kind, conflict=conflict,
            ))
    if not reason and processed == MAX_ITEMS and (total is None or total > processed):
        reason = 'item_limit'
    if total is None and not reason:
        total = processed

    asn_available = lookup is not None or bool(facts and facts.with_asn)
    outcomes_payload = None
    if include_outcomes:
        outcomes_payload = _build_outcomes(
            outcome_rows,
            total=total,
            processed=processed,
            stop_reason=reason,
            asn_available=asn_available,
            evidence=dict(evidence),
            facts=facts,
        )
    if not include_legacy:
        return outcomes_payload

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
    result = dict(total=total, processed=overall.items, limit=MAX_ITEMS, provider_limit=MAX_PROVIDERS,
                  seconds_limit=MAX_SECONDS, stop_reason=reason, truncated=truncated, incomplete=incomplete,
                  asn_available=asn_available, network_facts=evidence,
                  unknown_provider=unknown, shared_networks=len(shared),
                  shared_asns=len(shared_asns), **overall.public(), providers=rows,
                  overlap_count=len(pairs), overlaps=pairs[:MAX_PAIRS])
    if include_outcomes:
        result['outcomes'] = outcomes_payload
    return result


def outcome_summary(items, asn_db=None, *, facts=None, now=None):
    """Aggregate exact confirmed check outcomes by subnet, ASN and provider."""
    return _analyze(items, asn_db, facts=facts, include_legacy=False, include_outcomes=True, now=now)


def report(items, asn_db=None, *, facts=None, outcomes=False, now=None):
    """Count distinct IPv4 /24 and IPv6 /64 prefixes in a bounded local snapshot.

    Success means at least one successful access in a measured prefix. Only
    personal_history's weekly counts qualify. Neither a status string nor
    the current availability of a site establishes a weekly denominator.
    """
    return _analyze(items, asn_db, facts=facts, include_legacy=True, include_outcomes=bool(outcomes), now=now)


@dataclass(slots=True)
class _InventoryEntry:
    item_id: str
    storage: str
    revision: int
    prefix: str | None
    asn: int | None
    provider: str
    ip: object
    state: str
    payload: tuple | None


def _valid_identity(raw_item):
    if not isinstance(raw_item, dict):
        return None
    item_id = raw_item.get('id')
    storage = raw_item.get('storage')
    revision = raw_item.get('revision')
    if (type(item_id) is not str or not _ACCESS_ID.fullmatch(item_id)
            or type(storage) is not str or storage not in _STORAGES
            or type(revision) is not int or revision < 1):
        return None
    return item_id, storage, revision


def inventory(items, asn_db=None, *, facts=None, now=None):
    """Return private entry metadata in input order, without resolving hostnames.

    A row belongs to an access revision within one store. Truncation,
    malformed identities and conflicting revisions make the selection unsafe
    to apply. Unlike the pairwise report, this uses linear space and never
    builds a provider matrix.
    """
    now_ts, today = _validate_now(now)
    facts, _ = network_facts.configured() if facts is None else (facts, None)
    lookup = getattr(asn_db, 'lookup', None)
    if not callable(lookup):
        lookup = None

    deadline = time.monotonic() + MAX_SECONDS
    cache = {}
    entries = []
    groups = defaultdict(list)
    truncated = False
    processed = 0

    it = iter(items)
    for raw_item in islice(it, MAX_ITEMS):
        if time.monotonic() >= deadline:
            truncated = True
            break
        processed += 1
        identity = _valid_identity(raw_item)
        if identity is None:
            truncated = True
            entries.append(None)
            continue
        item_id, storage, revision = identity
        provider = _label(raw_item.get('provider'), 80).casefold()
        ip = _address(raw_item.get('proxy'))
        if ip is not None:
            if ip not in cache:
                prefix = str(ipaddress.ip_network((ip, 24 if ip.version == 4 else 64), strict=False))
                asn = _facts(lookup, facts, ip)[0]
                cache[ip] = (prefix, asn if type(asn) is int and 0 < asn < 2**32 else None)
            prefix, asn = cache[ip]
        else:
            prefix = asn = None

        _, state, _, payload = _parse_outcome(raw_item, now_ts, today)
        entry = _InventoryEntry(
            item_id=item_id,
            storage=storage,
            revision=revision,
            prefix=prefix,
            asn=asn,
            provider=provider,
            ip=ip,
            state=state,
            payload=payload,
        )
        entries.append(entry)
        groups[(storage, item_id)].append(entry)

    if not truncated and processed == MAX_ITEMS and next(it, _END) is not _END:
        truncated = True

    first_provider = {}
    shared_networks = set()
    subnet_checks = defaultdict(int)
    subnet_passed = defaultdict(int)

    for group in groups.values():
        if len(group) == 1:
            winner = group[0]
        else:
            max_rev = max(e.revision for e in group)
            remaining = [e for e in group if e.revision == max_rev]
            signatures = {(e.provider, e.ip, e.state, e.payload) for e in remaining}
            if len(signatures) == 1:
                winner = remaining[0]
            else:
                truncated = True
                continue
        if winner.prefix is None:
            continue
        if winner.provider and winner.prefix not in shared_networks:
            prev = first_provider.get(winner.prefix)
            if prev is None:
                first_provider[winner.prefix] = winner.provider
            elif prev != winner.provider:
                shared_networks.add(winner.prefix)
        if winner.state == 'ok' and winner.payload is not None:
            subnet_checks[winner.prefix] += winner.payload[0]
            subnet_passed[winner.prefix] += winner.payload[1]

    rows = []
    for entry in entries:
        if entry is None:
            rows.append(dict(id=None, storage=None, revision=None, prefix=None,
                             asn=None, shared=False, checks=0, passed=0))
            continue
        if entry.prefix is None:
            shared, checks, passed = False, 0, 0
        else:
            shared = entry.prefix in shared_networks
            checks = subnet_checks.get(entry.prefix, 0)
            passed = subnet_passed.get(entry.prefix, 0)
        rows.append(dict(
            id=entry.item_id,
            storage=entry.storage,
            revision=entry.revision,
            prefix=entry.prefix,
            asn=entry.asn,
            shared=shared,
            checks=checks,
            passed=passed,
        ))
    return dict(rows=rows, truncated=truncated)
