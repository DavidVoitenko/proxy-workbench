"""Compare redirect chains of the operator's own site across saved regional HAR files.

The operator records one HAR 1.2 file per region (2-12 regions, labelled by
the operator) while visiting a site they own, and runs::

    python -m proxy_workbench.redirect_compare --domain example.test \
        --region de exports/de.har --region fr exports/fr.har --output compare.json

Chains are built exactly as in :mod:`proxy_workbench.sites.regions.redirect_report`.  A
chain start is matched across regions only when the request method and the
normalized start URL (scheme, host, port, path and query; host case, default
port and fragment ignored) are identical.  The URL is kept in memory only; the
report names starts ``s1``, ``s2``... and final hosts ``h1``, ``h2``...  If a
region recorded the same start several times with different results, the
start is reported as ambiguous instead of picking one of them.

Nothing is sent anywhere: the tool only reads already saved local files.  No
request is made, repeated or replayed and nothing is intercepted.  The report
contains no URL, path, query, header, cookie, body, IP address, timing or file
name.  Host names of allowed domains appear only with ``--show-hosts``; hosts
outside the allowed domains are never named.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

from proxy_workbench.sites.regions import redirect_report as rr
from proxy_workbench.sites.regions.redirect_report import InputError


SCHEMA = 1
MIN_REGIONS, MAX_REGIONS = 2, 12
DEFAULT_MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_TOTAL_BYTES_LIMIT = 1024 * 1024 * 1024
MAX_STARTS = 5000
RESULTS = ('same', 'different', 'incomplete', 'ambiguous')
DIFF_FIELDS = ('steps', 'hop_status', 'hop_route', 'outcome', 'final_status', 'final_host', 'final_resource',
               'issues')
KNOWN_METHODS = frozenset(('GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'))
EXIT_CLEAN, EXIT_PROBLEMS, EXIT_INPUT = rr.EXIT_CLEAN, rr.EXIT_PROBLEMS, rr.EXIT_INPUT


# --------------------------------------------------------------------------- inputs

def load_regions(pairs, domains, max_bytes=rr.DEFAULT_MAX_BYTES, max_total_bytes=DEFAULT_MAX_TOTAL_BYTES):
    """``pairs`` is a list of ``(label, path)``.  Returns ``[(label, entries, counters)]``.

    Refuses fewer than 2 or more than 12 regions, repeated labels (case
    insensitive), the same file or the same recorded entries for two regions
    and inputs whose sizes add up to more than ``max_total_bytes``."""
    if not MIN_REGIONS <= len(pairs) <= MAX_REGIONS:
        raise InputError(f'give {MIN_REGIONS}-{MAX_REGIONS} regions with --region LABEL HAR (got {len(pairs)})')
    seen_labels, seen_files, total = {}, {}, 0
    for index, (label, path) in enumerate(pairs, 1):
        rr.validate_region(label)
        folded = label.casefold()
        if folded in seen_labels:
            raise InputError(f'region {index} ({label}): the label is already used by region {seen_labels[folded]}')
        seen_labels[folded] = index
        try:
            info = os.stat(path)
        except OSError:
            continue  # read_har reports the error with the region name
        identity = (info.st_dev, info.st_ino)
        if identity in seen_files:
            raise InputError(f'region {index} ({label}): the same HAR file is already given for region '
                             f'{seen_files[identity]}')
        seen_files[identity] = index
        total += info.st_size
        if total > max_total_bytes:
            raise InputError(f'the HAR files together are larger than --max-total-bytes ({max_total_bytes})')
    regions, digests = [], {}
    for index, (label, path) in enumerate(pairs, 1):
        name = f'region {index} ({label})'
        document = rr.read_har(path, max_bytes, name)
        entries, counters = rr.parse_entries(document, domains, name)
        digest = hashlib.sha256(json.dumps(document['log']['entries'], sort_keys=True).encode()).digest()
        if entries and digest in digests:
            raise InputError(f'{name}: the recorded entries are identical to region {digests[digest]}; '
                             'record each region separately')
        digests.setdefault(digest, index)
        regions.append((label, entries, counters))
    return regions


# --------------------------------------------------------------------------- analysis

def _method(value):
    return value if value in KNOWN_METHODS else 'OTHER'


def _chain_observation(chain, entries):
    start = entries[chain['_members'][0]]
    return {'steps': chain['steps'], 'signature': rr.chain_signature(chain), 'outcome': chain['outcome'],
            'final_status': chain['final_status'], 'issues': list(chain['issues']),
            'hops': [dict(hop) for hop in chain['hops']],
            '_start_host': start.host, '_final_host': chain['_final_host'], '_final_url': chain['_final_url']}


def _direct_observation(entry):
    """A start answered without any redirect in this region (zero steps)."""
    answered = entry.status > 0
    return {'steps': 0, 'signature': str(entry.status) if answered else 'no_response',
            'outcome': 'final' if answered else 'no_response',
            'final_status': entry.status if answered else None,
            'issues': ['final_error_status'] if entry.status >= 400 else [], 'hops': [],
            '_start_host': entry.host, '_final_host': entry.host if answered else None,
            '_final_url': entry.url if answered else None}


def observe_region(entries, domains, max_steps):
    """Return ``(starts, direct, chains, broken)``: chain observations and
    stand-alone in-scope responses keyed by ``(method, normalized start URL)``,
    the number of chains and the number of broken chains."""
    chains, related = rr.collect_chains(entries, domains, max_steps)
    starts, direct = {}, {}
    for chain in chains:
        key = (chain['_method'], chain['_start'])
        starts.setdefault(key, []).append(_chain_observation(chain, entries))
    for entry in entries:
        if entry.in_scope and entry.order not in related:
            direct.setdefault((entry.method, entry.url), []).append(_direct_observation(entry))
    broken = sum(chain['outcome'] in rr.PROBLEM_OUTCOMES for chain in chains)
    return starts, direct, len(chains), broken


def _comparable(observation):
    hops = tuple((hop['status'], hop['location'], hop['host'], hop['scheme']) for hop in observation['hops'])
    return (observation['outcome'], observation['final_status'], hops, tuple(observation['issues']),
            observation['_final_url'])


def _first_different_step(reference, other):
    left, right = reference['hops'], other['hops']
    for index in range(max(len(left), len(right))):
        if index >= len(left) or index >= len(right) or left[index] != right[index]:
            return index + 1
    if (reference['outcome'], reference['final_status']) != (other['outcome'], other['final_status']):
        return len(left) + 1
    return None


def _differences(reference, other):
    fields = []
    if reference['steps'] != other['steps']:
        fields.append('steps')
    if [hop['status'] for hop in reference['hops']] != [hop['status'] for hop in other['hops']]:
        fields.append('hop_status')
    route = lambda obs: [(hop['location'], hop['host'], hop['scheme']) for hop in obs['hops']]  # noqa: E731
    if route(reference) != route(other):
        fields.append('hop_route')
    if reference['outcome'] != other['outcome']:
        fields.append('outcome')
    if reference['final_status'] != other['final_status']:
        fields.append('final_status')
    if reference['_final_host'] != other['_final_host']:
        fields.append('final_host')
    if reference['_final_url'] != other['_final_url']:
        fields.append('final_resource')
    if reference['issues'] != other['issues']:
        fields.append('issues')
    return fields


class _Hosts:
    """Per-report aliases: ``hN`` for hosts, ``tN`` for final resources.

    Real names only for allowed hosts on request; final URLs never."""

    def __init__(self, domains, show):
        self.domains, self.show, self.ids, self.resources = domains, show, {}, {}

    def resource(self, url):
        return None if url is None else self.resources.setdefault(url, f't{len(self.resources) + 1}')

    def describe(self, host, start_host):
        if host is None:
            return None
        alias = self.ids.setdefault(host, f'h{len(self.ids) + 1}')
        if host == start_host:
            relation = 'start_host'
        else:
            relation = 'allowed_other' if rr.host_allowed(host, self.domains) else 'outside'
        result = {'id': alias, 'relation': relation}
        if self.show and relation != 'outside':
            result['name'] = host
        return result


def _public(observation, hosts):
    result = {key: value for key, value in observation.items() if not key.startswith('_')}
    result['final_host'] = hosts.describe(observation['_final_host'], observation['_start_host'])
    result['final_resource'] = hosts.resource(observation['_final_url'])
    result['break'] = observation['outcome'] if observation['outcome'] in rr.PROBLEM_OUTCOMES else None
    return result


def compare(regions, domains, max_steps=rr.DEFAULT_MAX_STEPS, baseline=None, show_hosts=False):
    """``regions`` is ``[(label, entries, counters)]`` in the operator's order."""
    labels = [label for label, _, _ in regions]
    baseline = baseline if baseline is not None else labels[0]
    if baseline not in labels:
        raise InputError('--baseline must be one of the --region labels')
    observed, summaries, order = {}, {}, {}
    for label, entries, counters in regions:
        starts, direct, chains, broken = observe_region(entries, domains, max_steps)
        observed[label] = (starts, direct)
        summaries[label] = {key: counters[key] for key in ('entries', 'in_scope', 'out_of_scope', 'not_http',
                                                           'malformed')}
        summaries[label].update(chains=chains, broken_chains=broken)
        order.update(dict.fromkeys(starts))
    if len(order) > MAX_STARTS:
        raise InputError(f'more than {MAX_STARTS} distinct redirect starts; split the recordings')
    hosts = _Hosts(domains, show_hosts)
    rows = []
    for number, key in enumerate(order, 1):
        rows.append(_compare_start(f's{number}', key, labels, baseline, observed, hosts))
    totals = {'regions': len(labels), 'starts': len(rows)}
    totals.update({result: sum(row['result'] == result for row in rows) for result in RESULTS})
    totals['final_host_changes'] = sum(any('final_host' in diff['fields'] for diff in row['differences'].values())
                                       for row in rows)
    totals['break_changes'] = sum(any('outcome' in diff['fields'] for diff in row['differences'].values())
                                  and any(state.get('break') for state in row['regions'].values())
                                  for row in rows)
    totals['starts_with_breaks'] = sum(any(state.get('break') for state in row['regions'].values()) for row in rows)
    return {'schema': SCHEMA, 'kind': 'redirect_compare', 'max_steps': max_steps,
            'allowed_domains': len(domains), 'baseline': baseline, 'host_names_shown': bool(show_hosts),
            'totals': totals, 'regions': summaries, 'starts': rows}


def _compare_start(identifier, key, labels, baseline, observed, hosts):
    method, _url = key
    states, picked, ambiguous, missing = {}, {}, [], []
    for label in labels:
        starts, direct = observed[label]
        occurrences = starts.get(key, []) + direct.get(key, [])
        if not occurrences:
            states[label] = {'status': 'not_recorded'}
            missing.append(label)
            continue
        variants = {}
        for observation in occurrences:
            variants.setdefault(_comparable(observation), observation)
        if len(variants) > 1:
            states[label] = {'status': 'ambiguous', 'occurrences': len(occurrences),
                             'variants': [_public(obs, hosts) for obs in variants.values()]}
            ambiguous.append(label)
            continue
        observation = next(iter(variants.values()))
        picked[label] = observation
        states[label] = {'status': 'observed', 'occurrences': len(occurrences), **_public(observation, hosts)}
    reference = baseline if baseline in picked else next(iter(picked), None)
    differences = {}
    if not ambiguous and reference is not None:
        for label, observation in picked.items():
            if label == reference:
                continue
            fields = _differences(picked[reference], observation)
            if fields:
                differences[label] = {'fields': fields,
                                      'first_different_step': _first_different_step(picked[reference], observation)}
    if ambiguous:
        result = 'ambiguous'
    elif differences:
        result = 'different'
    elif missing:
        result = 'incomplete'
    else:
        result = 'same'
    return {'id': identifier, 'method': _method(method), 'result': result,
            'reference': reference if not ambiguous else None, 'regions': states,
            'differences': differences, 'not_recorded_in': missing, 'ambiguous_in': ambiguous,
            'step_diff': _step_diff(picked) if not ambiguous else []}


def _step_diff(picked):
    """One row per redirect step and one ``final`` row with per-region values."""
    if not picked:
        return []
    rows = []
    for index in range(max(observation['steps'] for observation in picked.values())):
        values = {label: (obs['hops'][index]['status'] if index < len(obs['hops']) else None)
                  for label, obs in picked.items()}
        rows.append({'step': index + 1, 'regions': values, 'same': len(set(values.values())) == 1})
    finals = {label: (obs['final_status'] if obs['outcome'] == 'final' else obs['outcome'])
              for label, obs in picked.items()}
    rows.append({'step': 'final', 'regions': finals, 'same': len(set(finals.values())) == 1})
    return rows


def trace_delta(before, after):
    """Compare two anonymous regional observations, including route-only changes."""
    if any(item.get('issue') == 'ambiguous' for item in (before, after)):
        return {'result': 'ambiguous', 'steps': []}
    if any('redirects' not in item for item in (before, after)):
        return {'result': 'incomplete', 'steps': []}
    left, right = before['redirects'], after['redirects']
    steps = []
    for index in range(max(len(left), len(right))):
        if index >= len(left):
            fields = ['added']
        elif index >= len(right):
            fields = ['removed']
        else:
            fields = [key for key in ('status', 'from', 'to', 'page', 'next_page')
                      if left[index].get(key) != right[index].get(key)
                      and 'hidden' not in (left[index].get(key), right[index].get(key))]
        if fields:
            steps.append({'step': index + 1, 'fields': fields})
    final = [key for key in ('http_status', 'code', 'verdict', 'resource', 'break_step', 'page')
             if before['final'].get(key) != after['final'].get(key)
             and 'hidden' not in (before['final'].get(key), after['final'].get(key))]
    if final:
        steps.append({'step': 'final', 'fields': final})
    unknown = before.get('issue') or after.get('issue')
    return {'result': 'different' if steps else 'incomplete' if unknown else 'same',
            'first_different_step': steps[0]['step'] if steps else None, 'steps': steps}


def has_problems(report):
    totals = report['totals']
    return bool(totals['different'] or totals['incomplete'] or totals['ambiguous'] or totals['starts_with_breaks'])


# --------------------------------------------------------------------------- output

def render_text(report):
    totals = report['totals']
    lines = [f"redirect compare: {totals['starts']} starts in {totals['regions']} regions, "
             f"baseline {report['baseline']}; same {totals['same']}, different {totals['different']}, "
             f"incomplete {totals['incomplete']}, ambiguous {totals['ambiguous']}, "
             f"final host changes {totals['final_host_changes']}, starts with breaks {totals['starts_with_breaks']}"]
    for row in report['starts']:
        parts = []
        for label, state in row['regions'].items():
            if state['status'] == 'observed':
                host = state['final_host']
                where = f" {host.get('name', host['id'])}/{host['relation']}" if host else ''
                parts.append(f"{label} {state['signature']}{where}")
            else:
                parts.append(f"{label} {state['status']}")
        line = f"{row['id']} {row['method']} {row['result']}: " + ' | '.join(parts)
        for label, diff in row['differences'].items():
            line += f"; {label}: {', '.join(diff['fields'])}"
            if diff['first_different_step'] is not None:
                line += f" (from step {diff['first_different_step']})"
        lines.append(line)
    return '\n'.join(lines) + '\n'


def write_new_file(path, text):
    """Create ``path`` with owner-only permissions; never overwrite."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(text)


# --------------------------------------------------------------------------- CLI

def _parser():
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.redirect_compare',
        description='Compare redirect chains of your own site across 2-12 saved regional HAR 1.2 files. '
                    'Reads local files only; the report contains no URLs, paths, queries, headers, cookies, '
                    'bodies or IP addresses.')
    parser.add_argument('--domain', action='append', required=True, metavar='HOST',
                        help='allowed domain (also covers its subdomains); repeat for several')
    parser.add_argument('--region', action='append', nargs=2, default=[], metavar=('LABEL', 'HAR'),
                        help=f'a saved HAR file and your label for its region; {MIN_REGIONS}-{MAX_REGIONS} times')
    parser.add_argument('--baseline', metavar='LABEL', help='region the others are compared with (default: first)')
    parser.add_argument('--max-steps', type=int, default=rr.DEFAULT_MAX_STEPS,
                        help=f'redirects to follow per chain, 1-{rr.MAX_STEPS_LIMIT} (default {rr.DEFAULT_MAX_STEPS})')
    parser.add_argument('--max-bytes', type=int, default=rr.DEFAULT_MAX_BYTES,
                        help=f'largest accepted HAR file in bytes (default {rr.DEFAULT_MAX_BYTES})')
    parser.add_argument('--max-total-bytes', type=int, default=DEFAULT_MAX_TOTAL_BYTES,
                        help=f'largest accepted size of all HAR files together (default {DEFAULT_MAX_TOTAL_BYTES})')
    parser.add_argument('--show-hosts', action='store_true',
                        help='name final hosts inside the allowed domains (never paths; outside hosts stay unnamed)')
    parser.add_argument('--format', choices=('json', 'text'), default='json', help='report format (default json)')
    parser.add_argument('--output', metavar='FILE', help='write the report to a new local file instead of stdout')
    return parser


def run_cli(args):
    domains = []
    for value in args.domain:
        domain = rr.normalize_domain(value)
        if domain not in domains:
            domains.append(domain)
    if len(domains) > rr.MAX_DOMAINS:
        raise InputError(f'at most {rr.MAX_DOMAINS} --domain values')
    if not 1 <= args.max_steps <= rr.MAX_STEPS_LIMIT:
        raise InputError(f'--max-steps must be between 1 and {rr.MAX_STEPS_LIMIT}')
    if not 1 <= args.max_bytes <= rr.MAX_BYTES_LIMIT:
        raise InputError(f'--max-bytes must be between 1 and {rr.MAX_BYTES_LIMIT}')
    if not 1 <= args.max_total_bytes <= MAX_TOTAL_BYTES_LIMIT:
        raise InputError(f'--max-total-bytes must be between 1 and {MAX_TOTAL_BYTES_LIMIT}')
    regions = load_regions([tuple(pair) for pair in args.region], domains, args.max_bytes, args.max_total_bytes)
    return compare(regions, domains, args.max_steps, args.baseline, args.show_hosts)


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        report = run_cli(args)
    except InputError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return EXIT_INPUT
    if args.format == 'text':
        text = render_text(report)
    else:
        text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        try:
            write_new_file(args.output, text)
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
