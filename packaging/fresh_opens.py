"""Check per exit country which services open right now.

    python packaging/fresh_opens.py --engine BINARY --list DIR/fresh.txt --out-dir DIR --budget 240

The workflow "Fresh public servers" runs this right after `packaging/fresh_servers.py` using
the engine binary built from `native/android-vpn/engine` (`--opens` flag). It takes up to
three servers per country from different subnets when possible and writes only aggregate
per-country counts (`asked`, `opened`, `refused`) to `opens.json` with no server addresses,
IPs or links.

Every selection, parsing, counting and validation decision lives in plain functions with no
network calls.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import datetime
import importlib.util
from itertools import zip_longest
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.proxies.checks import ai_services  # noqa: E402
from proxy_workbench.unblock.nodes import links         # noqa: E402
from proxy_workbench.unblock.nodes.model import Node, UnblockError  # noqa: E402
from proxy_workbench.unblock.service import countries   # noqa: E402


def _load_sibling(name: str, filename: str):
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_servers = _load_sibling('fresh_servers', 'fresh_servers.py')
fresh_history = _load_sibling('fresh_history', 'fresh_history.py')

SCHEMA = 1
AI_IDS = ('chatgpt', 'claude', 'gemini', 'copilot')
SITES = {'instagram': 'Instagram', 'reddit': 'Reddit', 'google_search': 'Google Search'}
SERVICE_IDS = (*AI_IDS, *SITES)
# services.go accepts at most 16 markers and checks them before a branded HTTP 200.
CHALLENGES = (
    'you are human', "you're human", 'are you a robot', 'not a robot',
    'unusual traffic', '/sorry/', 'captcha-form', 'challenge-form',
    '<title>captcha', '<title>just a moment', 'human verification',
    'подтвердите, что вы не робот', 'докажите, что вы человек', 'blocked by network security',
    'whoa there, pardner', 'challenge_required',
)
SITE_REFUSALS = frozenset({'site_refused', 'site_rate_limited', 'site_captcha'})
PER_COUNTRY = 3
LEAST_COUNTRIES = 10
BATCH_SIZE = 48
BUDGET_SECONDS = 240
REFUSED_CODES = frozenset({'site_country'})
MAX_AGE_HOURS = 24
MAX_FILE_BYTES = 1_000_000
_ID_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}$')


@dataclass(frozen=True)
class OpensObservation:
    """One server's service answers grouped by verified exit country (no address stored)."""

    country: str
    answers: dict[str, str]


def load_service_rules(
    service_ids: tuple[str, ...] = AI_IDS,
) -> tuple[list[dict[str, str]], list[dict], str]:
    """Read service metadata, engine `need` rules and trace URL from the desktop catalog."""
    by_id = {preset.preset_id: preset for preset in ai_services.services()}
    meta: list[dict[str, str]] = []
    needs: list[dict] = []
    for sid in service_ids:
        if sid in SITES:
            if sid == 'google_search':
                url, marker = 'https://www.google.com/search?q=weather&hl=en', '<title>weather'
            else:
                probe = ai_services.catalog().preset(sid + '-home').probes[0]
                url, marker = probe.url, probe.contains or SITES[sid]
            meta.append({'id': sid, 'name': SITES[sid]})
            needs.append({
                'ID': sid, 'Decides': False, 'Outside': [],
                'Refusals': [{'Marker': word, 'Code': 'site_captcha'} for word in CHALLENGES],
                'Probes': [{'URL': url, 'Method': 'GET', 'Contains': marker, 'Statuses': [200]}],
            })
            continue
        preset = by_id.get(sid)
        if preset is None:
            raise ValueError(f'Unknown AI service id: {sid!r}')
        meta.append({'id': preset.preset_id, 'name': preset.access.name})
        needs.append({
            'ID': preset.preset_id,
            'Decides': bool(preset.access.outside_decides),
            'Outside': sorted(preset.access.outside),
            'Refusals': [
                {'Marker': item.marker, 'Code': item.code}
                for item in preset.access.refusals
            ],
            'Probes': [
                {
                    'URL': probe.url,
                    'Method': probe.method,
                    'Contains': probe.contains or '',
                    'Statuses': list(probe.statuses),
                }
                for probe in preset.probes
            ],
        })
    trace_url = ai_services.catalog().preset(ai_services.TRACE).probes[0].url
    return meta, needs, trace_url


def load_list_servers(fresh_text: str) -> dict[str, list[Node]]:
    """Parse deduplicated supported nodes from `fresh.txt`, grouped by title country code."""
    if not isinstance(fresh_text, str):
        return {}
    by_country: dict[str, list[Node]] = defaultdict(list)
    seen: set[str] = set()
    for raw in fresh_text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '://' not in line:
            continue
        try:
            node = links.parse_link(line)
        except (UnblockError, ValueError):
            continue
        if node.kind not in fresh_servers.KINDS or node.key in seen:
            continue
        code = fresh_servers.valid_country(countries.from_title(node.name))
        if code is None:
            continue
        seen.add(node.key)
        by_country[code].append(node)
    return {code: by_country[code] for code in sorted(by_country)}


def pick_servers(
    by_country: dict[str, list[Node]],
    *,
    per_country: int = PER_COUNTRY,
) -> list[Node]:
    """Take up to `per_country` servers per country, preferring distinct subnets, interleaved."""
    if per_country <= 0 or not by_country:
        return []
    groups: list[list[Node]] = []
    for code in sorted(by_country):
        nodes = by_country[code]
        seen_subnet: set[str] = set()
        diverse: list[Node] = []
        overflow: list[Node] = []
        for node in nodes:
            near = fresh_servers.subnet(node.server)
            if near not in seen_subnet:
                seen_subnet.add(near)
                diverse.append(node)
            else:
                overflow.append(node)
        chosen = (diverse + overflow)[:per_country]
        if chosen:
            groups.append(chosen)
    if not groups:
        return []
    result: list[Node] = []
    for turn in zip_longest(*groups):
        for node in turn:
            if node is not None:
                result.append(node)
    return result


def _parse_opens_rows(
    raw_output: str,
    batch_len: int,
    service_ids: tuple[str, ...],
) -> list[OpensObservation]:
    """Parse JSON stdout from `engine --opens` into country-keyed observations."""
    parsed = json.loads(raw_output)
    if not isinstance(parsed, list):
        raise ValueError('Engine output must be a JSON list')
    allowed = set(service_ids)
    rows: list[OpensObservation] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        at = item.get('at')
        if type(at) is not int or not 0 <= at < batch_len:
            continue
        code = fresh_servers.valid_country(item.get('country'))
        if code is None:
            continue
        raw_answers = item.get('answers')
        if not isinstance(raw_answers, dict):
            continue
        answers = {
            key: val
            for key, val in raw_answers.items()
            if isinstance(key, str) and key in allowed and isinstance(val, str)
        }
        if answers:
            rows.append(OpensObservation(country=code, answers=answers))
    return rows


def summarize_opens(
    observations: list[OpensObservation],
    services_meta: list[dict[str, str]],
    *,
    checked_at: str | None = None,
) -> dict:
    """Aggregate observations into the published `opens.json` schema."""
    order = [item['id'] for item in services_meta]
    known = set(order)
    tallies: dict[str, dict[str, list[int]]] = {}
    for row in observations:
        code = fresh_servers.valid_country(row.country)
        if code is None:
            continue
        bucket = tallies.setdefault(code, {})
        for sid, answer in row.answers.items():
            if sid not in known or not isinstance(answer, str):
                continue
            counts = bucket.setdefault(sid, [0, 0, 0])
            counts[0] += 1  # asked
            if answer == '':
                counts[1] += 1  # opened
            elif answer in REFUSED_CODES or (sid in SITES and answer in SITE_REFUSALS):
                counts[2] += 1  # refused
    countries_out: dict[str, dict[str, dict[str, int]]] = {}
    for code in sorted(tallies):
        entry = {
            sid: {
                'asked': tallies[code][sid][0],
                'opened': tallies[code][sid][1],
                'refused': tallies[code][sid][2],
            }
            for sid in order
            if sid in tallies[code]
        }
        if entry:
            countries_out[code] = entry
    dt = fresh_history.parse_utc(checked_at) or datetime.datetime.now(datetime.timezone.utc)
    return {
        'schema': SCHEMA,
        'checked_at': fresh_history.format_utc(dt),
        'services': [{'id': item['id'], 'name': item['name']} for item in services_meta],
        'countries': countries_out,
    }


def sanitize_opens(raw: object) -> dict | None:
    """Validate and strip an `opens.json` document to its strict schema."""
    if not isinstance(raw, dict):
        return None
    if type(raw.get('schema')) is not int or raw.get('schema') != SCHEMA:
        return None
    dt = fresh_history.parse_utc(raw.get('checked_at'))
    if dt is None:
        return None
    raw_services = raw.get('services')
    if not isinstance(raw_services, list) or not raw_services:
        return None
    services: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for item in raw_services:
        if not isinstance(item, dict):
            return None
        sid = item.get('id')
        name = item.get('name')
        if not isinstance(sid, str) or not _ID_RE.fullmatch(sid) or sid in seen_ids:
            return None
        if not isinstance(name, str) or not name.strip():
            return None
        seen_ids.add(sid)
        services.append({'id': sid, 'name': name.strip()})
    raw_countries = raw.get('countries')
    if not isinstance(raw_countries, dict) or not raw_countries:
        return None
    service_order = [item['id'] for item in services]
    countries_out: dict[str, dict[str, dict[str, int]]] = {}
    for key, stats in raw_countries.items():
        code = fresh_servers.valid_country(key)
        if code is None or not isinstance(stats, dict):
            continue
        clean_stats: dict[str, dict[str, int]] = {}
        for sid in service_order:
            cell = stats.get(sid)
            if not isinstance(cell, dict):
                continue
            asked = cell.get('asked')
            opened = cell.get('opened')
            refused = cell.get('refused')
            if type(asked) is not int or type(opened) is not int or type(refused) is not int:
                continue
            if asked <= 0 or opened < 0 or refused < 0 or opened + refused > asked:
                continue
            clean_stats[sid] = {'asked': asked, 'opened': opened, 'refused': refused}
        if clean_stats:
            countries_out[code] = clean_stats
    if not countries_out:
        return None
    return {
        'schema': SCHEMA,
        'checked_at': fresh_history.format_utc(dt),
        'services': services,
        'countries': {code: countries_out[code] for code in sorted(countries_out)},
    }


def load_opens(path: Path | None) -> dict | None:
    """Load and validate `opens.json`; return None when missing, oversized or damaged."""
    if path is None:
        return None
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError, RecursionError):
        return None
    return sanitize_opens(raw)


def format_opens(doc: dict) -> str:
    """Serialize a validated `opens.json` document deterministically."""
    return json.dumps(doc, ensure_ascii=False, indent=2) + '\n'


def run_opens_engine(
    engine: Path,
    nodes: list[Node],
    needs: list[dict],
    trace: str,
    service_ids: tuple[str, ...],
    *,
    batch_size: int = BATCH_SIZE,
    budget: float = BUDGET_SECONDS,
    runner=subprocess.run,
    clock=time.monotonic,
) -> tuple[list[OpensObservation], int]:
    """Run `engine --opens` in interleaved batches within the wall-clock budget."""
    observations: list[OpensObservation] = []
    asked = 0
    step = max(1, batch_size)
    started = clock()
    for start in range(0, len(nodes), step):
        # Adding the budget to a fractional clock reading can round the deadline up.
        remaining = budget - (clock() - started)
        if remaining < 30 and asked > 0:
            break
        batch = nodes[start:start + step]
        payload = json.dumps({
            'nodes': [node.outbound() for node in batch],
            'needs': needs,
            'trace': trace,
        })
        timeout = max(30, min(600, remaining))
        try:
            answer = runner(
                [str(engine), '--opens'],
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=True,
            )
        except subprocess.SubprocessError:
            if not observations:
                raise
            break  # Keep observations already collected from earlier batches.
        observations.extend(_parse_opens_rows(answer.stdout, len(batch), service_ids))
        asked += len(batch)
    return observations, asked


def main(
    argv=None,
    *,
    runner=subprocess.run,
    clock=time.monotonic,
    now: str | None = None,
) -> int:
    """Entry point. Returns 0 written, 2 too few answers, 1 real error."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine', type=Path, required=True, help='path to engine binary supporting --opens')
    parser.add_argument('--list', dest='list_path', type=Path, required=True, help='path to fresh.txt from this run')
    parser.add_argument('--out-dir', type=Path, required=True, help='directory for opens.json')
    parser.add_argument('--budget', type=int, default=BUDGET_SECONDS, help='total probe time budget in seconds')
    parser.add_argument('--per-country', type=int, default=PER_COUNTRY, help='max servers checked per country')
    parser.add_argument('--least', type=int, default=LEAST_COUNTRIES, help='require at least this many countries')
    parser.add_argument('--batch', type=int, default=BATCH_SIZE, help='servers per engine invocation')
    parser.add_argument('--sites', action='store_true', help='also check Instagram, Reddit and Google Search')
    args = parser.parse_args(argv)
    service_ids = SERVICE_IDS if args.sites else AI_IDS

    try:
        with args.list_path.open('rb') as stream:
            raw = stream.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            return 2
        fresh_text = raw.decode('utf-8')
    except (OSError, UnicodeError):
        print('Cannot read server list for opens.json.', file=sys.stderr)
        return 2
    if not fresh_text.strip():
        print('Server list is empty for opens.json.', file=sys.stderr)
        return 2

    candidates = pick_servers(load_list_servers(fresh_text), per_country=args.per_country)
    if not candidates:
        print('No eligible servers found for opens.json.', file=sys.stderr)
        return 2

    try:
        services_meta, needs, trace = load_service_rules(service_ids)
        observations, asked = run_opens_engine(
            args.engine,
            candidates,
            needs,
            trace,
            service_ids,
            batch_size=args.batch,
            budget=args.budget,
            runner=runner,
            clock=clock,
        )
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        print(f'Service openness probe failed ({type(exc).__name__}).', file=sys.stderr)
        return 1

    doc = summarize_opens(observations, services_meta, checked_at=now)
    if len(doc['countries']) < args.least:
        print(
            f"Only {len(doc['countries'])} countries answered for opens.json "
            f'(need at least {args.least}).',
            file=sys.stderr,
        )
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    fresh_servers._atomic_write(args.out_dir / 'opens.json', format_opens(doc))
    print(f"asked={asked} answered={len(observations)} countries={len(doc['countries'])}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
