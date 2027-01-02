"""Quality, anti-spoofing, deduplication, 24h stability and reliable-list helpers for fresh_servers.

Every function here is pure or operates only on local files, with no network calls and strict
bounds against hostile or oversized inputs.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import datetime
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.nodes import public_nodes  # noqa: E402
from proxy_workbench.unblock.nodes.model import Node  # noqa: E402

STABILITY_SCHEMA = 1
STABILITY_WINDOW_HOURS = 24
STABILITY_MAX_RUNS = 16
STABILITY_MAX_ENTRIES = 12_000
STABILITY_MAX_BYTES = 480_000

RELIABLE_MAX = 100
RELIABLE_PER_COUNTRY = 5
RELIABLE_PER_SUBNET = 1
RELIABLE_MAX_DELAY_MS = 1500
RELIABLE_OWNER_SHARE = 0.4
MAX_PER_ENDPOINT_CANDIDATES = 2
LATE_BUDGET_SECONDS = 40
MAX_SANE_DELAY_MS = 15_000
BRANCH_MAX_BYTES = 8 * 1024 * 1024
MIN_COUNTRY_LINES = 20

WARP_HOSTS = frozenset({'engage.cloudflareclient.com'})
WARP_NETS = (ipaddress.ip_network('162.159.192.0/21'),)
LOCAL_SUFFIXES = (
    '.localhost', '.localdomain', '.local', '.internal', '.lan', '.home', '.corp', '.home.arpa',
)
_KEY_RE = re.compile(r'^[0-9a-f]{16}$')
_COUNTRY_FILE_RE = re.compile(r'^([A-Z]{2})\.txt$')
_COUNTRY_PROFILE_RE = re.compile(r'^([A-Z]{2})\.(?:json|yaml)$')
_BUCKET_KEYS = ('about_1h', 'about_3h', 'about_6h')


def _neighbour(name: str):
    """Another file of this folder: this one is also loaded by its path."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f'{name}.py'))
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


@dataclass(frozen=True)
class StabilityState:
    """Rolling 24-hour pass/fail bitmasks per hashed server key."""

    run_times: tuple[int, ...] = ()
    entries: dict[str, tuple[int, int]] | None = None
    false_pages: dict[str, int] | None = None       # servers that stay out, see fresh_honest.py

    def __post_init__(self) -> None:
        for name in ('entries', 'false_pages'):
            if getattr(self, name) is None:
                object.__setattr__(self, name, {})


def _is_strict_int(value: object) -> bool:
    return type(value) is int


def _parse_utc(value: object) -> datetime.datetime | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith(('Z', 'z')):
        text = text[:-1] + '+00:00'
    try:
        dt = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


# Anti-spoofing and sanity checks ---------------------------------------------

def is_public_host(value: str) -> bool:
    """True when `value` is a public routable host name or global IP literal."""
    return bool(value) and public_nodes.public_host(value)


def _is_spoofed_host_value(value: str) -> bool:
    """True for local/private IP literals or local-only host names in SNI or Host headers."""
    text = str(value).strip().strip('[]').rstrip('.').lower()
    if not text:
        return False
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return text == 'localhost' or text.endswith(LOCAL_SUFFIXES)
    mapped = getattr(addr, 'ipv4_mapped', None)
    if mapped is not None:
        addr = mapped
    return (
        not addr.is_global
        or addr.is_multicast
        or addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_unspecified
    )


def _transport_hosts(node: Node) -> list[str]:
    found: list[str] = []
    options = node.options
    for section in ('ws-opts', 'http-opts', 'h2-opts', 'xhttp-opts'):
        part = options.get(section)
        if not isinstance(part, dict):
            continue
        host_val = part.get('host')
        if isinstance(host_val, str):
            found.append(host_val)
        elif isinstance(host_val, list):
            found.extend(item for item in host_val if isinstance(item, str))
        headers = part.get('headers')
        if isinstance(headers, dict):
            for key, val in headers.items():
                if isinstance(key, str) and key.lower() == 'host':
                    if isinstance(val, str):
                        found.append(val)
                    elif isinstance(val, list):
                        found.extend(item for item in val if isinstance(item, str))
    return found


def _is_always_disallowed_host(value: str) -> bool:
    """True for loopback, link-local, multicast, unspecified IPs, or local-only domains."""
    text = str(value).strip().strip('[]').rstrip('.').lower()
    if not text:
        return True
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return text == 'localhost' or text.endswith(LOCAL_SUFFIXES)
    mapped = getattr(addr, 'ipv4_mapped', None)
    if mapped is not None:
        addr = mapped
    return addr.is_loopback or addr.is_link_local or addr.is_multicast or addr.is_unspecified


def suspicious_reason(node: Node, *, check_public: bool = True) -> str | None:
    """Return a short drop reason for spoofed/unsafe/WARP/plain nodes, else None."""
    if check_public:
        if not is_public_host(node.server):
            return 'not_public_host'
    elif _is_always_disallowed_host(node.server):
        return 'not_public_host'
    if public_nodes.plain(node):
        return 'plain_transport'
    if node.kind == 'wireguard':
        bare = node.server.strip().strip('[]').rstrip('.').lower()
        if bare in WARP_HOSTS:
            return 'warp_endpoint'
        try:
            addr = ipaddress.ip_address(bare)
        except ValueError:
            addr = None
        if addr is not None and any(addr in net for net in WARP_NETS):
            return 'warp_endpoint'
    sni = node.sni
    if isinstance(sni, str) and _is_spoofed_host_value(sni):
        return 'spoofed_sni'
    for thost in _transport_hosts(node):
        if _is_spoofed_host_value(thost):
            return 'local_transport_host'
    return None


def filter_suspicious_nodes(nodes, *, check_public: bool = True) -> tuple[list[Node], dict[str, int]]:
    """Filter out suspicious nodes and return `(clean_nodes, counts_by_reason)`."""
    clean: list[Node] = []
    dropped: dict[str, int] = defaultdict(int)
    for node in nodes:
        reason = suspicious_reason(node, check_public=check_public)
        if reason is not None:
            dropped[reason] += 1
        else:
            clean.append(node)
    return clean, dict(sorted(dropped.items()))


def valid_global_exit_ip(value: object) -> str | None:
    """Return canonical IP string iff `value` is a globally routable unicast address."""
    if not isinstance(value, str):
        return None
    text = value.strip().strip('[]')
    if not text:
        return None
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return None
    mapped = getattr(addr, 'ipv4_mapped', None)
    if mapped is not None:
        addr = mapped
    if (
        not addr.is_global
        or addr.is_multicast
        or addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return None
    return addr.compressed


# Endpoint deduplication ------------------------------------------------------

def canonical_host(server: str) -> str:
    """Normalized host string for endpoint equality (lowercased, IPv4-mapped unwrapped)."""
    text = str(server).strip().strip('[]').rstrip('.').lower()
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return text
    mapped = getattr(addr, 'ipv4_mapped', None)
    return (mapped or addr).compressed


def endpoint_id(node: Node) -> tuple[str, str, int]:
    """Identity of one server endpoint ignoring label, credentials, SNI, and fingerprint."""
    return (node.kind, canonical_host(node.server), int(node.port))


def _candidate_preference(node: Node) -> tuple[bool, bool, bool, str]:
    skip_verify = bool(node.options.get('skip-cert-verify'))
    not_443 = int(node.port) != 443
    fp = node.options.get('client-fingerprint')
    random_fp = isinstance(fp, str) and fp.strip().lower() == 'random'
    return (skip_verify, not_443, random_fp, node.key)


def dedupe_candidates(
    nodes,
    max_per_endpoint: int = MAX_PER_ENDPOINT_CANDIDATES,
    known=frozenset(),
) -> tuple[list[Node], int]:
    """Keep up to `max_per_endpoint` variants per `(kind, host, port)` endpoint: those that have answered, then the best."""
    cap = max(1, int(max_per_endpoint))
    grouped: dict[tuple[str, str, int], list[Node]] = defaultdict(list)
    order: list[tuple[str, str, int]] = []
    seen_keys: set[str] = set()
    dropped = 0
    for node in nodes:
        if node.key in seen_keys:
            dropped += 1
            continue
        seen_keys.add(node.key)
        eid = endpoint_id(node)
        if eid not in grouped:
            order.append(eid)
        grouped[eid].append(node)
    kept: list[Node] = []
    for eid in order:
        variants = sorted(grouped[eid], key=lambda node: (node.key[:16] not in known, *_candidate_preference(node)))
        kept.extend(variants[:cap])
        dropped += max(0, len(variants) - cap)
    return kept, dropped


def dedupe_measured(rows, rank_fn, *, by_exit: bool = True) -> tuple[list, int]:
    """Keep at most 1 best-ranked row per endpoint and, `by_exit`, per `(country, exit_ip)` when known."""
    ordered = sorted(rows, key=rank_fn)
    seen_endpoints: set[tuple[str, str, int]] = set()
    seen_exits: set[tuple[str, str]] = set()
    kept: list = []
    dropped = 0
    for row in ordered:
        eid = endpoint_id(row.node)
        if eid in seen_endpoints:
            dropped += 1
            continue
        exit_ip = valid_global_exit_ip(getattr(row, 'exit_ip', '')) if by_exit else None
        if exit_ip is not None:
            exit_key = (str(row.country).upper(), exit_ip)
            if exit_key in seen_exits:
                dropped += 1
                continue
            seen_exits.add(exit_key)
        seen_endpoints.add(eid)
        kept.append(row)
    return kept, dropped


# Double verification with pause ----------------------------------------------

def recheck_survivors(
    pass1_rows: list,
    engine: Path,
    *,
    run_engine_fn,
    wait_seconds: float,
    recheck_budget: float,
    speed_budget: float,
    batch_size: int,
    runner=subprocess.run,
    clock=time.monotonic,
    sleeper=time.sleep,
    again=(),
) -> tuple[list, dict]:
    """Wait `wait_seconds`, re-probe Pass 1 survivors, drop dropouts and exit-country flips.

    `again`: silent servers of countries that have hardly any. They are asked now and, if they answer, once more: in
    the list stands nobody who has not answered twice.
    """
    if wait_seconds <= 0 or not pass1_rows:
        return list(pass1_rows), {}
    pause = max(0.0, float(wait_seconds))
    if pause > 0:
        sleeper(pause)

    # Deduplicate Pass 1 by node key keeping fastest row.
    first_by_key: dict[str, object] = {}
    for row in pass1_rows:
        prev = first_by_key.get(row.node.key)
        if prev is None or row.delay < prev.delay:
            first_by_key[row.node.key] = row

    tested = len(first_by_key)
    late = [node for node in again if node.key not in first_by_key]
    nodes = [row.node for row in first_by_key.values()] + late
    pass2_rows, _, _ = run_engine_fn(
        engine,
        nodes,
        batch_size=batch_size,
        budget=recheck_budget,
        speed_budget=speed_budget,
        runner=runner,
        clock=clock,
    )

    wanted = {node.key for node in late}
    if came := [row for row in pass2_rows if row.node.key in wanted]:
        sleeper(pause / 2)
        third, _, _ = run_engine_fn(engine, [row.node for row in came], batch_size=batch_size, budget=LATE_BUDGET_SECONDS,
                                    speed_budget=0, runner=runner, clock=clock)
        first_by_key.update((row.node.key, row) for row in third)

    country_changed = 0
    confirmed: dict[str, object] = {}
    for row2 in pass2_rows:
        row1 = first_by_key.get(row2.node.key)
        if row1 is None:
            continue
        if row2.country != row1.country:
            country_changed += 1
            continue
        avg_delay = max(1, (int(row1.delay) + int(row2.delay)) // 2)
        kbps = int(row2.kbps) if int(row2.kbps) > 0 else int(row1.kbps)
        exit_ip = getattr(row2, 'exit_ip', '') or getattr(row1, 'exit_ip', '')
        cls = type(row1)
        merged = cls(
            node=row1.node,
            country=row1.country,
            delay=avg_delay,
            kbps=kbps,
            checks=row1.checks,
            life_hours=row1.life_hours,
            passes_24h=getattr(row1, 'passes_24h', 0),
            attempts_24h=getattr(row1, 'attempts_24h', 0),
            exit_ip=exit_ip,
            verified_twice=True,
        )
        prev = confirmed.get(row1.node.key)
        if prev is None or merged.delay < prev.delay:
            confirmed[row1.node.key] = merged

    stats = {
        'wait_s': int(round(pause)),
        'tested': tested,
        'passed': len(confirmed),
        'country_changed': country_changed,
    }
    return list(confirmed.values()), stats


# 24-hour rolling stability tracker -------------------------------------------

def load_stability(path: Path | None, *, now_ts: int | None = None) -> StabilityState:
    """Load and strictly validate stability.json; return empty state when missing or damaged."""
    if path is None:
        return StabilityState((), {})
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 2 * STABILITY_MAX_BYTES:
            return StabilityState((), {})
        doc = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError, RecursionError):
        return StabilityState((), {})
    if not isinstance(doc, dict) or not _is_strict_int(doc.get('schema')) or doc.get('schema') != STABILITY_SCHEMA:
        return StabilityState((), {})

    raw_runs = doc.get('runs')
    raw_entries = doc.get('entries')
    if not isinstance(raw_runs, list) or not isinstance(raw_entries, dict):
        return StabilityState((), {})
    if len(raw_runs) > STABILITY_MAX_RUNS:
        return StabilityState((), {})

    max_ts = (int(now_ts) + 86_400) if now_ts is not None else 4_102_444_800
    runs: list[int] = []
    for item in raw_runs:
        if not _is_strict_int(item) or not (0 <= item <= max_ts):
            return StabilityState((), {})
        runs.append(item)
    # Require strictly descending timestamps so bit positions stay unambiguous.
    if any(runs[i] <= runs[i + 1] for i in range(len(runs) - 1)):
        return StabilityState((), {})

    full_mask = (1 << len(runs)) - 1
    entries: dict[str, tuple[int, int]] = {}
    for key, val in raw_entries.items():
        if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
            continue
        if not isinstance(val, list) or len(val) != 2:
            continue
        mask, first_ts = val
        if not (_is_strict_int(mask) and _is_strict_int(first_ts)):
            continue
        if not (0 < mask <= full_mask):
            continue
        if not (0 <= first_ts <= max_ts):
            continue
        entries[key] = (mask, first_ts)
    return StabilityState(tuple(runs), entries, _neighbour('fresh_honest').clean(doc.get('false_pages'), now_ts))


def _kept_run_indices(run_times: tuple[int, ...], now_ts: int) -> list[int]:
    cutoff = int(now_ts) - STABILITY_WINDOW_HOURS * 3600
    kept: list[int] = []
    for idx, ts in enumerate(run_times):
        if cutoff <= ts < int(now_ts):
            kept.append(idx)
            if len(kept) >= STABILITY_MAX_RUNS - 1:
                break
    return kept


def prospective_24h(state: StabilityState, key: str, now_ts: int) -> tuple[int, int]:
    """Return `(passes_24h, attempts_24h)` if `key` passes the current run at `now_ts`."""
    ts = int(now_ts)
    kept_idx = _kept_run_indices(state.run_times, ts)
    entries = state.entries or {}
    old = entries.get(key)
    if old is None:
        return (1, 1)
    mask, first_ts = old
    passes = 1
    attempts = 1
    for idx in kept_idx:
        run_t = state.run_times[idx]
        if run_t >= first_ts:
            attempts += 1
            if (mask >> idx) & 1:
                passes += 1
    return (passes, max(passes, attempts))


def stability_tier(passes_24h: int, attempts_24h: int) -> int:
    """Coarse 24h stability tier: lower is better."""
    if attempts_24h <= 0:
        return 4
    ratio = passes_24h / attempts_24h
    if passes_24h >= 6 and ratio >= 0.85:
        return 0
    if passes_24h >= 4 and ratio >= 0.80:
        return 1
    if passes_24h >= 2 and ratio >= 0.75:
        return 2
    if passes_24h >= 2:
        return 3
    return 4


def _trim_stability_entries(
    run_times: tuple[int, ...],
    entries: dict[str, tuple[int, int]],
    *,
    max_entries: int,
    max_bytes: int,
    updated_at: str = '',
) -> dict[str, tuple[int, int]]:
    if max_entries <= 0:
        return {}
    if len(entries) <= max_entries and len(
        format_stability(StabilityState(run_times, entries), updated_at).encode('utf-8')
    ) <= max_bytes:
        return dict(sorted(entries.items()))

    ranked = sorted(
        entries.items(),
        key=lambda item: (item[1][0].bit_count(), -item[1][1], item[0]),
    )
    kept = dict(ranked[max(0, len(ranked) - max_entries):])
    while kept and len(format_stability(StabilityState(run_times, kept), updated_at).encode('utf-8')) > max_bytes:
        drop_key = min(kept, key=lambda k: (kept[k][0].bit_count(), -kept[k][1], k))
        del kept[drop_key]
    return dict(sorted(kept.items()))


def update_stability(
    prev: StabilityState,
    passed_keys: set[str],
    now_ts: int,
    *,
    false_marks=(),
    max_entries: int = STABILITY_MAX_ENTRIES,
    max_bytes: int = STABILITY_MAX_BYTES,
) -> StabilityState:
    """Advance rolling 24h stability state by one run and enforce entry and byte bounds."""
    ts = int(now_ts)
    out = _neighbour('fresh_honest').clean({**dict.fromkeys(false_marks, ts), **(prev.false_pages or {})}, ts)
    kept_idx = _kept_run_indices(prev.run_times, ts)
    new_runs = (ts, *(prev.run_times[idx] for idx in kept_idx))
    old_entries = prev.entries or {}
    updated: dict[str, tuple[int, int]] = {}

    for key, (old_mask, first_ts) in old_entries.items():
        if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
            continue
        new_mask = 0
        for new_pos, old_pos in enumerate(kept_idx, start=1):
            if (old_mask >> old_pos) & 1:
                new_mask |= 1 << new_pos
        if key in passed_keys:
            new_mask |= 1
            first_ts = min(first_ts, ts)
        if new_mask:
            updated[key] = (new_mask, first_ts)

    for key in passed_keys:
        if key not in updated and isinstance(key, str) and _KEY_RE.fullmatch(key):
            updated[key] = (1, ts)

    trimmed = _trim_stability_entries(
        new_runs,
        updated,
        max_entries=max_entries,
        max_bytes=max_bytes,
    )
    return StabilityState(new_runs, trimmed, out)


def format_stability(state: StabilityState, updated_at: str = '') -> str:
    """Compact deterministic JSON representation of 24h stability state."""
    entries = state.entries or {}
    payload = {
        'schema': STABILITY_SCHEMA,
        'updated_at': updated_at,
        'runs': list(state.run_times),
        'entries': {
            key: [mask, first_ts]
            for key, (mask, first_ts) in sorted(entries.items())
        },
    }
    if state.false_pages:
        payload['false_pages'] = dict(sorted(state.false_pages.items()))
    return json.dumps(payload, ensure_ascii=True, separators=(',', ':')) + '\n'


def save_stability(path: Path, state: StabilityState, updated_at: str) -> None:
    """Atomically write stability.json."""
    _atomic_write(path, format_stability(state, updated_at))


# Short "most reliable" list --------------------------------------------------

def _subnet_of(server: str) -> str:
    try:
        addr = ipaddress.ip_address(server)
    except ValueError:
        return '.'.join(server.lower().split('.')[-2:])
    return str(ipaddress.ip_network((addr, 24 if addr.version == 4 else 48), strict=False))


def _is_faultless(row, max_delay: int) -> bool:
    """Answered every check of the last day, and there were enough of them. After 2.5 hours 96 of 100 such servers of small
    owners still worked, and only 82 of 100 of those that had missed one."""
    passes = getattr(row, 'passes_24h', 0)
    return passes >= 6 and passes == getattr(row, 'attempts_24h', 0) and _is_primary_reliable(row, max_delay)


def _is_primary_reliable(row, max_delay: int) -> bool:
    if row.delay <= 0 or row.delay > max_delay:
        return False
    if 0 < row.kbps < 1000:
        return False
    attempts = getattr(row, 'attempts_24h', 0)
    passes = getattr(row, 'passes_24h', 0)
    if attempts > 0:
        return passes >= 4 and (passes / attempts) >= 0.85
    return row.checks >= 4


def _is_secondary_reliable(row, max_delay: int) -> bool:
    if row.delay <= 0 or row.delay > max_delay:
        return False
    attempts = getattr(row, 'attempts_24h', 0)
    passes = getattr(row, 'passes_24h', 0)
    if attempts > 0:
        return passes >= 2 and (passes / attempts) >= 0.75
    return row.checks >= 2


def select_reliable(
    rows: list,
    *,
    rank_fn,
    limit: int = RELIABLE_MAX,
    per_country: int = RELIABLE_PER_COUNTRY,
    per_subnet: int = RELIABLE_PER_SUBNET,
    max_delay: int = RELIABLE_MAX_DELAY_MS,
    owner_share: float = RELIABLE_OWNER_SHARE,
    owner_of: dict | None = None,
) -> list:
    """Pick a short, diverse, high-stability list for the very first Connect press.

    The countries take turns. In every turn a country gives its best server, but one owner gets no more than
    `owner_share` of any beginning of the list while others have equally steady servers.
    """
    cap = max(0, int(limit))
    if cap == 0 or not rows:
        return []
    clean = [row for row in rows if row.delay > 0 and suspicious_reason(row.node) is None]
    deduped, _ = dedupe_measured(clean, rank_fn)
    turns = _neighbour('fresh_turns')
    shares = turns.Shares(turns.owners(rows) if owner_of is None else owner_of, owner_share)
    faultless, primary, secondary, others = (
        [r for r in deduped if _is_faultless(r, max_delay)],
        [r for r in deduped if _is_primary_reliable(r, max_delay)],
        [r for r in deduped if _is_secondary_reliable(r, max_delay)],
        [r for r in deduped if r.delay <= max_delay * 2],
    )
    result: list = []
    seen_hosts: set[str] = set()
    seen_subnets: dict[str, int] = defaultdict(int)
    per_code: dict[str, int] = defaultdict(int)
    kinds: dict[str, int] = defaultdict(int)

    def free(row) -> bool:
        host = canonical_host(row.node.server)
        return host not in seen_hosts and seen_subnets[_subnet_of(host)] < per_subnet

    def preference(row):
        # Programs that check certificates on every connection drop the others, so these only fill a gap.
        rank = rank_fn(row)
        return bool(row.node.options.get('skip-cert-verify')), rank[:2], kinds[row.node.kind], rank

    # Within the share first, then whoever is left: a full list of one owner is better than a short one.
    for pool, strict in ((faultless, True), (primary, True), (faultless, False), (primary, False),
                         (secondary, True), (secondary, False), (others, True), (others, False)):
        groups: dict[str, list] = defaultdict(list)
        for row in pool:
            groups[row.country].append(row)
        order = sorted(groups, key=lambda code: (min(rank_fn(row) for row in groups[code]), code))
        moved = True
        while moved and len(result) < cap:
            moved = False
            for code in order:
                if len(result) >= cap:
                    break
                if per_code[code] >= per_country:
                    continue
                groups[code] = [row for row in groups[code] if free(row)]
                fair = [row for row in groups[code] if not shares.over(row)]
                # A country that has no server in the list yet may take one over the share.
                offered = fair or (groups[code] if not strict or not per_code[code] else [])
                if not offered:
                    continue
                row = min(offered, key=preference)
                groups[code].remove(row)
                host = canonical_host(row.node.server)
                seen_hosts.add(host)
                seen_subnets[_subnet_of(host)] += 1
                per_code[code] += 1
                kinds[row.node.kind] += 1
                shares.add(row)
                result.append(row)
                moved = True
    return result


# Honest age-bucketed survival & branch size budget ---------------------------

def _bucket_for_hours(hours: float) -> str | None:
    if 0.25 <= hours < 2.0:
        return 'about_1h'
    if 2.0 <= hours < 4.5:
        return 'about_3h'
    if 4.5 <= hours <= 9.0:
        return 'about_6h'
    return None


def sanitize_survival_buckets(raw: object) -> dict[str, dict[str, int]]:
    """Validate survival-by-age summary dict and recompute rounded percentages."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, int]] = {}
    for key in _BUCKET_KEYS:
        cell = raw.get(key)
        if not isinstance(cell, dict):
            continue
        runs = cell.get('runs')
        tested = cell.get('tested')
        alive = cell.get('alive')
        if not (_is_strict_int(runs) and _is_strict_int(tested) and _is_strict_int(alive)):
            continue
        if runs <= 0 or tested <= 0 or alive < 0 or alive > tested:
            continue
        out[key] = {
            'runs': runs,
            'tested': tested,
            'alive': alive,
            'pct': round(100 * alive / tested),
        }
    return out


def summarize_survival_buckets(history_rows: list[dict]) -> dict[str, dict[str, int]]:
    """Group survival checks from `history.json` rows into about_1h, about_3h, and about_6h buckets."""
    if not isinstance(history_rows, list) or not history_rows:
        return {}
    parsed: list[tuple[datetime.datetime, dict]] = []
    for row in history_rows:
        if not isinstance(row, dict):
            continue
        dt = _parse_utc(row.get('t'))
        if dt is not None:
            parsed.append((dt, row))
    parsed.sort(key=lambda item: item[0])

    totals: dict[str, list[int]] = {}
    for idx, (dt, row) in enumerate(parsed):
        surv = row.get('survival')
        if not isinstance(surv, dict):
            continue
        tested = surv.get('tested')
        alive = surv.get('alive')
        if not (_is_strict_int(tested) and _is_strict_int(alive)):
            continue
        if tested <= 0 or alive < 0 or alive > tested:
            continue
        age_min = surv.get('age_min')
        if _is_strict_int(age_min) and age_min > 0:
            hours = age_min / 60.0
        elif idx >= 1:
            hours = (dt - parsed[idx - 1][0]).total_seconds() / 3600.0
        else:
            continue
        bucket = _bucket_for_hours(hours)
        if bucket is None:
            continue
        acc = totals.setdefault(bucket, [0, 0, 0])
        acc[0] += 1
        acc[1] += tested
        acc[2] += alive

    return sanitize_survival_buckets({
        key: {'runs': acc[0], 'tested': acc[1], 'alive': acc[2]}
        for key, acc in totals.items()
    })


def branch_size_bytes(directory: Path) -> int:
    """Total byte size of regular non-symlink files inside `directory`."""
    total = 0
    if not directory.is_dir():
        return 0
    for path in directory.rglob('*'):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def enforce_branch_budget(
    directory: Path,
    *,
    max_bytes: int = BRANCH_MAX_BYTES,
    min_country_lines: int = MIN_COUNTRY_LINES,
) -> int:
    """Trim largest per-country files from the bottom if total branch size exceeds `max_bytes`."""
    limit = max(0, int(max_bytes))
    size = branch_size_bytes(directory)
    if size <= limit:
        return size
    servers_dir = directory / 'servers'
    if not servers_dir.is_dir():
        return size

    while size > limit:
        candidates: list[tuple[int, Path, list[str]]] = []
        for path in sorted(servers_dir.iterdir()):
            if not path.is_file() or path.is_symlink():
                continue
            if not _COUNTRY_FILE_RE.fullmatch(path.name):
                continue
            try:
                lines = path.read_text(encoding='utf-8').splitlines()
                fsize = path.stat().st_size
            except (OSError, UnicodeError):
                continue
            if len(lines) > min_country_lines:
                candidates.append((fsize, path, lines))
        if not candidates:
            break
        candidates.sort(key=lambda item: (-item[0], item[1].name))
        _, target, lines = candidates[0]
        new_count = max(min_country_lines, (len(lines) * 3) // 4)
        if new_count >= len(lines):
            new_count = max(min_country_lines, len(lines) - 1)
        new_text = '\n'.join(lines[:new_count]) + '\n'
        old_size = target.stat().st_size
        _atomic_write(target, new_text)
        new_size = target.stat().st_size
        if new_size >= old_size:
            break
        size -= (old_size - new_size)
    if size > limit:
        # Remove optional per-country profile pairs (smallest countries first),
        # while always keeping root iphone.json, iphone.yaml, fresh.txt and reliable.txt.
        by_code: dict[str, list[Path]] = defaultdict(list)
        for path in sorted(servers_dir.iterdir()):
            if not path.is_file() or path.is_symlink():
                continue
            match = _COUNTRY_PROFILE_RE.fullmatch(path.name)
            if match is not None:
                by_code[match.group(1)].append(path)
        removable = sorted(
            by_code.items(),
            key=lambda item: (sum(p.stat().st_size for p in item[1]), item[0]),
        )
        for _, paths in removable:
            if size <= limit:
                break
            for path in paths:
                try:
                    fsize = path.stat().st_size
                    path.unlink()
                    size -= fsize
                except OSError:
                    continue
    return branch_size_bytes(directory)
