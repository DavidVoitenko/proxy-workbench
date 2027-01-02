"""Offline redirect-chain report from HAR 1.2 files of the operator's own site.

The operator exports a HAR file (for example from the browser developer
tools) while visiting a site they own, optionally once per region, and runs::

    python -m proxy_workbench.redirect_report --domain example.test \
        --run de path/to/de.har --run fr path/to/fr.har

Only HTTP 301/302/303/307/308 responses that are actually recorded in the
file are followed.  The ``Location`` (or HAR ``redirectURL``) is resolved
against the request URL, and the next hop must be a later recorded request to
exactly that URL.  Loops, the step limit, missing targets, unanswered hops,
requests outside the allowed domain and requests that belong to no chain are
counted.

Nothing is sent anywhere: no request is made, repeated or replayed, nothing is
decrypted or intercepted.  The JSON report contains no URL, host, path,
query, header, cookie, body, IP address, timing or file name: only status
codes, categories, counters, operator region labels and pattern numbers that
are assigned inside one report and mean nothing outside it.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
import hashlib
import ipaddress
import json
import os
import re
import stat
import sys
from urllib.parse import urljoin, urlsplit, urlunsplit

from proxy_workbench.base.route_policy import unique_fields


SCHEMA = 1
REDIRECT_STATUSES = frozenset((301, 302, 303, 307, 308))
SUPPORTED_HAR_VERSIONS = ('1.1', '1.2')
DEFAULT_MAX_STEPS = 10
MAX_STEPS_LIMIT = 50
DEFAULT_MAX_BYTES = 64 * 1024 * 1024
MAX_BYTES_LIMIT = 512 * 1024 * 1024
MAX_ENTRIES = 200_000
MAX_RUNS = 64
MAX_DOMAINS = 16
DEFAULT_REGION = 'unlabeled'

EXIT_CLEAN, EXIT_PROBLEMS, EXIT_INPUT = 0, 1, 2

# Chain outcomes.  ``final`` and ``left_domain`` end normally.
OUTCOMES = ('final', 'left_domain', 'loop', 'step_limit', 'missing_location',
            'invalid_location', 'target_not_observed', 'no_response')
PROBLEM_OUTCOMES = frozenset(OUTCOMES[2:])
# Chain issues that do not end the walk.
ISSUES = ('https_downgrade', 'method_not_preserved', 'final_error_status')

_REGION = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,39}')
_LABEL = re.compile(r'(?!-)[a-z0-9-]{1,63}(?<!-)')
_DEFAULT_PORTS = {'http': 80, 'https': 443}


class InputError(ValueError):
    """A refused input. The message names the run, never file contents."""


# --------------------------------------------------------------------------- inputs

def normalize_domain(value):
    """Return the IDNA host name for an allowed domain or raise InputError."""
    if not isinstance(value, str):
        raise InputError('domain must be text')
    text = value.strip().rstrip('.').lower()
    if not text:
        raise InputError('domain is empty')
    if any(ch in text for ch in '/:@?#*[] '):
        raise InputError('domain must be a bare host name such as example.test (no scheme, port, path or wildcard)')
    try:
        ipaddress.ip_address(text)
    except ValueError:
        pass
    else:
        raise InputError('domain must be a host name, not an IP address')
    try:
        text = text.encode('idna').decode('ascii')
    except UnicodeError:
        raise InputError('domain is not a valid host name') from None
    labels = text.split('.')
    if len(text) > 253 or not all(_LABEL.fullmatch(label) for label in labels):
        raise InputError('domain is not a valid host name')
    return text


def validate_region(value):
    if not isinstance(value, str) or not _REGION.fullmatch(value):
        raise InputError('region label must be 1-40 characters: letters, digits, "_", ".", ":" or "-", '
                         'starting with a letter or digit')
    return value


def read_har(path, max_bytes, name):
    """Read and parse one local HAR file.  ``name`` identifies it in errors."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0))
    except OSError as exc:
        raise InputError(f'{name}: cannot open the HAR file ({exc.strerror or "error"})') from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise InputError(f'{name}: the input is not a regular file')
        if info.st_size > max_bytes:
            raise InputError(f'{name}: the HAR file is larger than --max-bytes ({max_bytes})')
        handle = os.fdopen(fd, 'rb')
    except BaseException:
        os.close(fd)
        raise
    with handle:
        try:
            data = handle.read(max_bytes + 1)
        except OSError as exc:
            raise InputError(f'{name}: cannot read the HAR file ({exc.strerror or "error"})') from None
    if len(data) > max_bytes:
        raise InputError(f'{name}: the HAR file is larger than --max-bytes ({max_bytes})')
    if not data.strip():
        raise InputError(f'{name}: the HAR file is empty')
    try:
        document = json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique_fields,
                              parse_constant=_reject_json_constant)
    except UnicodeDecodeError:
        raise InputError(f'{name}: the HAR file is not UTF-8 text') from None
    except RecursionError:
        raise InputError(f'{name}: the HAR file is nested too deeply') from None
    except json.JSONDecodeError as exc:
        raise InputError(f'{name}: the HAR file is not valid JSON (line {exc.lineno}, column {exc.colno})') from None
    except ValueError as exc:
        if str(exc) == 'duplicate_field':
            raise InputError(f'{name}: the HAR file has duplicate JSON keys') from None
        raise InputError(f'{name}: invalid JSON number') from None
    return document


@dataclass
class Entry:
    order: int
    method: str
    url: str          # normalized, fragment removed
    scheme: str
    host: str
    status: int       # 0 or negative: no response recorded
    location: str | None
    in_scope: bool
    source_index: int = 0  # zero-based position in log.entries, before sorting


def normalize_url(url):
    """Return ``(normalized_url, scheme, host)`` or ``None`` for non-HTTP URLs."""
    try:
        parts = urlsplit(url.strip())
        scheme = parts.scheme.lower()
        if scheme not in _DEFAULT_PORTS or not parts.hostname:
            return None
        host = parts.hostname.rstrip('.').lower()
        port = parts.port
    except (ValueError, AttributeError):
        return None
    try:
        host = host.encode('idna').decode('ascii')
    except UnicodeError:
        pass
    netloc = f'[{host}]' if ':' in host else host
    if port is not None and port != _DEFAULT_PORTS[scheme]:
        netloc = f'{netloc}:{port}'
    return urlunsplit((scheme, netloc, parts.path or '/', parts.query, '')), scheme, host


def host_allowed(host, domains):
    return any(host == domain or host.endswith('.' + domain) for domain in domains)


def _location(response):
    headers = response.get('headers')
    if isinstance(headers, list):
        for header in headers:
            if (isinstance(header, dict) and isinstance(header.get('name'), str)
                    and header['name'].strip().lower() == 'location' and isinstance(header.get('value'), str)
                    and header['value'].strip()):
                return header['value'].strip()
    value = response.get('redirectURL')
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _started(entry):
    value = entry.get('startedDateTime')
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    return moment.timestamp() if moment.tzinfo else None


def parse_entries(document, domains, name):
    """Validate the HAR structure and return ``(entries, counters)``."""
    if not isinstance(document, dict) or not isinstance(document.get('log'), dict):
        raise InputError(f'{name}: not a HAR file (missing "log" object)')
    log = document['log']
    version = log.get('version')
    if version not in SUPPORTED_HAR_VERSIONS:
        raise InputError(f'{name}: unsupported HAR version (expected 1.2)')
    raw = log.get('entries')
    if not isinstance(raw, list):
        raise InputError(f'{name}: HAR "log.entries" must be a list')
    if len(raw) > MAX_ENTRIES:
        raise InputError(f'{name}: more than {MAX_ENTRIES} HAR entries')
    counters = Counter(entries=len(raw))
    parsed = []
    for position, item in enumerate(raw):
        request = item.get('request') if isinstance(item, dict) else None
        response = item.get('response') if isinstance(item, dict) else None
        url = request.get('url') if isinstance(request, dict) else None
        status = response.get('status') if isinstance(response, dict) else None
        if not isinstance(url, str) or type(status) is not int:
            counters['malformed'] += 1
            continue
        normal = normalize_url(url)
        if normal is None:
            counters['not_http'] += 1
            continue
        method = request.get('method')
        method = method.strip().upper() if isinstance(method, str) and method.strip() else 'GET'
        parsed.append((_started(item), position, Entry(
            0, method, normal[0], normal[1], normal[2], status,
            _location(response), host_allowed(normal[2], domains), position)))
    # HAR writers usually keep start order; sort by time only when every
    # entry carries a usable timestamp, keeping file order for ties.
    if parsed and all(started is not None for started, _, _ in parsed):
        parsed.sort(key=lambda row: (row[0], row[1]))
    entries = []
    for order, (_, _, entry) in enumerate(parsed):
        entry.order = order
        entries.append(entry)
    counters['out_of_scope'] = sum(not entry.in_scope for entry in entries)
    counters['in_scope'] = len(entries) - counters['out_of_scope']
    return entries, counters


# --------------------------------------------------------------------------- analysis

def resolve_redirect(entry):
    """Return ``(target, kind)`` for a redirect entry, or ``(None, reason)``."""
    if entry.location is None:
        return None, 'missing_location'
    raw = entry.location
    try:
        if raw.startswith('//'):
            kind = 'scheme_relative'
        elif urlsplit(raw).scheme:
            kind = 'absolute'
        else:
            kind = 'relative'
        target = normalize_url(urljoin(entry.url, raw))
    except ValueError:
        target = None
    if target is None:
        return None, 'invalid_location'
    return target, kind


def _host_relation(source, target_host, domains):
    if target_host == source.host:
        return 'same'
    return 'allowed_other' if host_allowed(target_host, domains) else 'outside'


def _scheme_relation(source, target_scheme):
    if target_scheme == source.scheme:
        return 'same'
    return 'downgrade' if (source.scheme, target_scheme) == ('https', 'http') else 'upgrade'


def analyze_entries(entries, domains, max_steps=DEFAULT_MAX_STEPS):
    """Build redirect chains.  Returns a list of chain dicts with private
    ``_start`` keys (normalized start URL) used only for pattern grouping."""
    chains, related = collect_chains(entries, domains, max_steps)
    for chain in chains:
        for key in _DETAIL_KEYS:
            del chain[key]
    unrelated = sum(entry.in_scope and entry.order not in related for entry in entries)
    return chains, unrelated


# Private per-chain details kept by ``collect_chains`` for in-process callers
# such as ``redirect_compare``; ``analyze_entries`` removes them.
_DETAIL_KEYS = ('_method', '_members', '_final_host', '_final_url')


def collect_chains(entries, domains, max_steps=DEFAULT_MAX_STEPS):
    """Return ``(chains, related_orders)``.

    Each chain additionally carries the private keys ``_start`` (normalized
    start URL), ``_method`` (start request method), ``_members`` (entry orders
    of the chain), ``_final_host`` and ``_final_url`` (host and normalized URL
    of the final response, of the outside target for ``left_domain``, ``None``
    for broken chains).  These
    keys never leave the process.  ``related_orders`` holds every entry order
    that is a chain member or a linked redirect target."""
    redirects = [entry for entry in entries if entry.in_scope and entry.status in REDIRECT_STATUSES]
    if not redirects:
        return [], set()
    # Link each observed redirect to the first later, still unused request
    # for exactly the resolved target.
    by_url = {}
    for entry in entries:
        if entry.in_scope:
            by_url.setdefault(entry.url, []).append(entry.order)
    # Redirects are visited in order. Discarding earlier and assigned
    # candidates once avoids rescanning a busy target for every redirect.
    for orders in by_url.values():
        orders.reverse()
    used, successor = set(), {}
    for entry in redirects:
        target, _ = resolve_redirect(entry)
        if target is None or not host_allowed(target[2], domains):
            continue
        orders = by_url.get(target[0])
        while orders and orders[-1] <= entry.order:
            orders.pop()
        if orders:
            successor[entry.order] = orders.pop()
            used.add(successor[entry.order])

    chains, members = [], set()
    for start in redirects:
        if start.order in used:
            continue
        chain = _walk(start, entries, successor, domains, max_steps)
        members.update(chain['_members'])
        chains.append(chain)
    return chains, members | used


def _walk(start, entries, successor, domains, max_steps):
    hops, issues, members = [], set(), [start.order]
    visited = {(start.method, start.url)}
    current, outcome, final_status, final_host, final_url = start, None, None, None, None
    while outcome is None:
        if current.status not in REDIRECT_STATUSES:
            if current.status <= 0:
                outcome = 'no_response'
            else:
                outcome, final_status = 'final', current.status
                final_host, final_url = current.host, current.url
                if current.status >= 400:
                    issues.add('final_error_status')
            break
        if len(hops) >= max_steps:
            outcome = 'step_limit'
            break
        target, kind = resolve_redirect(current)
        if target is None:
            outcome = kind
            break
        target_url, target_scheme, target_host = target
        scheme = _scheme_relation(current, target_scheme)
        hops.append({'status': current.status, 'location': kind,
                     'host': _host_relation(current, target_host, domains), 'scheme': scheme})
        if scheme == 'downgrade':
            issues.add('https_downgrade')
        if not host_allowed(target_host, domains):
            outcome, final_host, final_url = 'left_domain', target_host, target_url
            break
        following = entries[successor[current.order]] if current.order in successor else None
        # A sent form that returns to its own page with GET is no loop.
        if (following.method if following else current.method, target_url) in visited:
            outcome = 'loop'
        elif following is None:
            outcome = 'target_not_observed'
        else:
            if current.status in (307, 308) and following.method != current.method:
                issues.add('method_not_preserved')
            elif current.status == 303 and following.method not in ('GET', 'HEAD'):
                issues.add('method_not_preserved')
            visited.add((following.method, target_url))
            members.append(following.order)
            current = following
    return {'_start': start.url, '_method': start.method, '_members': members, '_final_host': final_host,
            '_final_url': final_url,
            'steps': len(hops), 'outcome': outcome, 'final_status': final_status,
            'issues': [name for name in ISSUES if name in issues], 'hops': hops}


def chain_signature(chain):
    """Redirect statuses joined by ``>``, ending with the final status or outcome."""
    return _signature(chain)


def _signature(chain):
    codes = [str(hop['status']) for hop in chain['hops']]
    tail = str(chain['final_status']) if chain['outcome'] == 'final' else chain['outcome']
    return '>'.join(codes + [tail])


def build_report(runs, domains, max_steps=DEFAULT_MAX_STEPS):
    """``runs`` is a list of ``(region, entries, counters)``.  Returns the report."""
    patterns = {}
    report_runs, regions = [], {}
    for index, (region, entries, counters) in enumerate(runs, 1):
        chains, unrelated = analyze_entries(entries, domains, max_steps)
        public = []
        for number, chain in enumerate(chains, 1):
            start = chain.pop('_start')
            pattern = patterns.setdefault(start, {'id': f'p{len(patterns) + 1}', 'regions': {}})
            signature = _signature(chain)
            pattern['regions'].setdefault(region, []).append(signature)
            public.append({'id': f'r{index}c{number}', 'pattern': pattern['id'], 'signature': signature, **chain})
        outcomes = Counter(chain['outcome'] for chain in public)
        issues = Counter(issue for chain in public for issue in chain['issues'])
        summary = {
            'entries': counters['entries'], 'in_scope': counters['in_scope'],
            'out_of_scope': counters['out_of_scope'], 'not_http': counters['not_http'],
            'malformed': counters['malformed'], 'unrelated': unrelated, 'chains': len(public),
            'problem_chains': sum(chain['outcome'] in PROBLEM_OUTCOMES for chain in public),
            'max_steps_observed': max((chain['steps'] for chain in public), default=0),
            'outcomes': {name: outcomes[name] for name in OUTCOMES if outcomes[name]},
            'issues': {name: issues[name] for name in ISSUES if issues[name]},
        }
        report_runs.append({'run': f'r{index}', 'region': region, 'summary': summary, 'chains': public})
        group = regions.setdefault(region, {'runs': 0, 'chains': 0, 'problem_chains': 0, 'unrelated': 0,
                                            'out_of_scope': 0, 'outcomes': Counter(), 'issues': Counter()})
        group['runs'] += 1
        for key in ('chains', 'problem_chains', 'unrelated', 'out_of_scope'):
            group[key] += summary[key]
        group['outcomes'].update(outcomes)
        group['issues'].update(issues)

    for group in regions.values():
        group['outcomes'] = {name: group['outcomes'][name] for name in OUTCOMES if group['outcomes'][name]}
        group['issues'] = {name: group['issues'][name] for name in ISSUES if group['issues'][name]}
    pattern_rows = []
    for pattern in patterns.values():
        seen = {region: sorted(set(signatures)) for region, signatures in pattern['regions'].items()}
        distinct = {signature for signatures in seen.values() for signature in signatures}
        pattern_rows.append({'id': pattern['id'], 'regions': seen, 'consistent': len(distinct) == 1,
                             'not_seen_in': [region for region in regions if region not in seen]})
    problems = sum(run['summary']['problem_chains'] for run in report_runs)
    issues = sum(sum(run['summary']['issues'].values()) for run in report_runs)
    return {
        'schema': SCHEMA, 'kind': 'redirect_report', 'max_steps': max_steps,
        'allowed_domains': len(domains),
        'totals': {'runs': len(report_runs), 'chains': sum(run['summary']['chains'] for run in report_runs),
                   'problem_chains': problems, 'chains_with_issues': sum(
                       bool(chain['issues']) for run in report_runs for chain in run['chains']),
                   'issue_count': issues,
                   'inconsistent_patterns': sum(not row['consistent'] for row in pattern_rows)},
        'regions': regions, 'patterns': pattern_rows, 'runs': report_runs,
    }


def has_problems(report):
    totals = report['totals']
    return bool(totals['problem_chains'] or totals['chains_with_issues'] or totals['inconsistent_patterns'])


# --------------------------------------------------------------------------- desktop

DESKTOP_MIN_REGIONS = 2
DESKTOP_MAX_REGIONS = 12
DESKTOP_MAX_HAR_BYTES = 4 * 1024 * 1024
DESKTOP_MAX_TOTAL_BYTES = 12 * 1024 * 1024
DESKTOP_MAX_ENTRIES = 20_000
DESKTOP_MAX_TOTAL_ENTRIES = 60_000
DESKTOP_MAX_STARTS = 1000
_DESKTOP_KEYS = frozenset(('domains', 'regions', 'baseline', 'max_steps'))
_DESKTOP_REGION_KEYS = frozenset(('label', 'har'))
DESKTOP_ERRORS = frozenset((
    'invalid_request',
    'invalid_domain',
    'invalid_region_count',
    'invalid_region_label',
    'duplicate_region_label',
    'duplicate_har_content',
    'invalid_baseline',
    'invalid_max_steps',
    'har_too_large',
    'invalid_har',
    'too_many_starts',
    'invalid_max_rows',
    'invalid_before',
    'invalid_after',
    'incompatible_hars',
))


def _reject_json_constant(_value):
    raise ValueError('invalid_har')


def desktop(payload):
    """Compare regional HARs or a pair of private Workbench recordings.

    Raises only ``ValueError`` with a fixed code from ``DESKTOP_ERRORS``,
    never accesses the filesystem and never echoes inputs or HAR contents.
    """
    if type(payload) is dict and 'mode' in payload:
        from . import har_report_compare

        return har_report_compare.desktop(payload)
    if type(payload) is not dict or not set(payload).issubset(_DESKTOP_KEYS):
        raise ValueError('invalid_request')

    raw_domains = payload.get('domains')
    if type(raw_domains) is not list or not 1 <= len(raw_domains) <= MAX_DOMAINS:
        raise ValueError('invalid_domain')
    domains = []
    for item in raw_domains:
        try:
            domain = normalize_domain(item)
        except InputError:
            raise ValueError('invalid_domain') from None
        if domain not in domains:
            domains.append(domain)

    if 'max_steps' in payload:
        max_steps = payload['max_steps']
        if type(max_steps) is not int or not 1 <= max_steps <= MAX_STEPS_LIMIT:
            raise ValueError('invalid_max_steps')
    else:
        max_steps = DEFAULT_MAX_STEPS

    raw_regions = payload.get('regions')
    if type(raw_regions) is not list or not DESKTOP_MIN_REGIONS <= len(raw_regions) <= DESKTOP_MAX_REGIONS:
        raise ValueError('invalid_region_count')

    labels = []
    seen_labels = set()
    digests = set()
    parsed_regions = []
    total_bytes = 0
    total_entries = 0

    for item in raw_regions:
        if type(item) is not dict or set(item) != _DESKTOP_REGION_KEYS:
            raise ValueError('invalid_request')
        label = item['label']
        try:
            validate_region(label)
        except InputError:
            raise ValueError('invalid_region_label') from None
        folded = label.casefold()
        if folded in seen_labels:
            raise ValueError('duplicate_region_label')
        seen_labels.add(folded)
        labels.append(label)

        har_text = item['har']
        if type(har_text) is not str:
            raise ValueError('invalid_har')
        if len(har_text) > DESKTOP_MAX_HAR_BYTES:
            raise ValueError('har_too_large')
        try:
            raw = har_text.encode('utf-8')
        except UnicodeEncodeError:
            raise ValueError('invalid_har') from None
        if not raw.strip():
            raise ValueError('invalid_har')
        if len(raw) > DESKTOP_MAX_HAR_BYTES:
            raise ValueError('har_too_large')
        total_bytes += len(raw)
        if total_bytes > DESKTOP_MAX_TOTAL_BYTES:
            raise ValueError('har_too_large')

        try:
            document = json.loads(raw.decode('utf-8-sig'), parse_constant=_reject_json_constant)
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError):
            raise ValueError('invalid_har') from None

        if (isinstance(document, dict) and isinstance(document.get('log'), dict)
                and isinstance(document['log'].get('entries'), list)):
            entry_count = len(document['log']['entries'])
            if entry_count > DESKTOP_MAX_ENTRIES:
                raise ValueError('har_too_large')
            total_entries += entry_count
            if total_entries > DESKTOP_MAX_TOTAL_ENTRIES:
                raise ValueError('har_too_large')

        try:
            entries, counters = parse_entries(document, domains, 'desktop')
        except InputError:
            raise ValueError('invalid_har') from None

        try:
            digest = hashlib.sha256(
                json.dumps(document['log']['entries'], sort_keys=True, allow_nan=False).encode('utf-8')
            ).digest()
        except (RecursionError, TypeError, ValueError):
            raise ValueError('invalid_har') from None
        if entries and digest in digests:
            raise ValueError('duplicate_har_content')
        digests.add(digest)
        parsed_regions.append((label, entries, counters))

    baseline = payload.get('baseline')
    if baseline is not None and (type(baseline) is not str or baseline not in labels):
        raise ValueError('invalid_baseline')

    from proxy_workbench.sites.regions import redirect_compare as rc

    try:
        report = rc.compare(parsed_regions, domains, max_steps=max_steps, baseline=baseline, show_hosts=False)
    except InputError:
        raise ValueError('too_many_starts') from None
    if len(report['starts']) > DESKTOP_MAX_STARTS:
        raise ValueError('too_many_starts')
    return report


# --------------------------------------------------------------------------- CLI

def _parser():
    parser = argparse.ArgumentParser(
        prog='proxy-workbench redirect-report',
        description='Offline redirect-chain report from local HAR 1.2 files of your own site. '
                    'No network access; the report contains no URLs, headers, cookies, bodies or IP addresses.')
    parser.add_argument('--domain', action='append', required=True, metavar='HOST',
                        help='allowed domain (also covers its subdomains); repeat for several')
    parser.add_argument('--run', action='append', nargs=2, default=[], metavar=('REGION', 'HAR'),
                        help='a HAR file recorded for the given region label; repeatable')
    parser.add_argument('--input', action='append', default=[], metavar='HAR',
                        help=f'a HAR file without region label (grouped as "{DEFAULT_REGION}"); repeatable')
    parser.add_argument('--max-steps', type=int, default=DEFAULT_MAX_STEPS,
                        help=f'redirects to follow per chain, 1-{MAX_STEPS_LIMIT} (default {DEFAULT_MAX_STEPS})')
    parser.add_argument('--max-bytes', type=int, default=DEFAULT_MAX_BYTES,
                        help=f'largest accepted HAR file in bytes (default {DEFAULT_MAX_BYTES})')
    parser.add_argument('--output', metavar='FILE', help='write the JSON report to a new file instead of stdout')
    return parser


def run_cli(args):
    domains = []
    for value in args.domain:
        domain = normalize_domain(value)
        if domain not in domains:
            domains.append(domain)
    if len(domains) > MAX_DOMAINS:
        raise InputError(f'at most {MAX_DOMAINS} --domain values')
    if not 1 <= args.max_steps <= MAX_STEPS_LIMIT:
        raise InputError(f'--max-steps must be between 1 and {MAX_STEPS_LIMIT}')
    if not 1 <= args.max_bytes <= MAX_BYTES_LIMIT:
        raise InputError(f'--max-bytes must be between 1 and {MAX_BYTES_LIMIT}')
    sources = [(validate_region(region), path) for region, path in args.run]
    sources += [(DEFAULT_REGION, path) for path in args.input]
    if not sources:
        raise InputError('give at least one local HAR file with --run REGION HAR or --input HAR')
    if len(sources) > MAX_RUNS:
        raise InputError(f'at most {MAX_RUNS} HAR files per report')
    runs = []
    for index, (region, path) in enumerate(sources, 1):
        name = f'run r{index} ({region})'
        entries, counters = parse_entries(read_har(path, args.max_bytes, name), domains, name)
        runs.append((region, entries, counters))
    return build_report(runs, domains, args.max_steps)


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        report = run_cli(args)
    except InputError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return EXIT_INPUT
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        try:
            with open(args.output, 'x', encoding='utf-8') as handle:
                handle.write(text)
        except FileExistsError:
            print('error: --output file already exists; choose a new name', file=sys.stderr)
            return EXIT_INPUT
        except OSError as exc:
            print(f'error: cannot write --output ({exc.strerror or "error"})', file=sys.stderr)
            return EXIT_INPUT
    else:
        sys.stdout.write(text)
    return EXIT_PROBLEMS if has_problems(report) else EXIT_CLEAN


if __name__ == '__main__':
    sys.exit(main())
