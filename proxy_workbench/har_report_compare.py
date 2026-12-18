"""Offline before/after comparison of two saved HAR files for your own site."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import re
import sys

from proxy_workbench import owner_fetch_har as owner, redirect_report as rr
from proxy_workbench.redirect_compare import write_new_file


PHASES = ('blocked', 'dns', 'connect', 'ssl', 'send', 'wait', 'receive')
MAX_ROWS = 5000
DEFAULT_ROWS = 200


def _ms(value):
    # HAR uses -1 for unavailable measurements. Keep real zeroes and
    # exclude booleans, infinities and values outside the JSON-safe range.
    if type(value) in (float, int) and 0 <= value <= 2**53 - 1:
        return round(value, 3)
    return None


@dataclass(slots=True)
class _Sample:
    index: int
    status: int | None
    target: str | None  # private, used only for equality
    chain: str | None
    time: int | float | None
    phases: tuple
    owner_metrics: dict | None

    @property
    def failure(self):
        if self.status is None:
            return 'no_response'
        if self.status >= 400:
            return 'http_error'
        if self.owner_metrics and self.owner_metrics['result'] in owner.TRANSFER_ERRORS:
            return 'transfer_error'
        return None

    def public(self):
        return {'entry': self.index, 'status': self.status, 'failure': self.failure,
                'chain_outcome': self.chain, 'time_ms': self.time, **(self.owner_metrics or {})}


def _owner_capture(document, entries, domains, name):
    """The required placeholder URL alone can never identify a signed GET."""
    log = document['log']
    raw = log['entries']
    timeline = log.get('comment') == owner.TIMELINE_COMMENT
    diagnostics = log.get('comment') == owner.DIAGNOSTIC_COMMENT
    if owner.SCOPE_FIELD not in log:
        if timeline or diagnostics or log.get('comment') == owner.COMMENT or any(
                entry.url == owner.PLACEHOLDER and '_result' in raw[entry.source_index] for entry in entries):
            raise rr.InputError(f'{name}: missing signed GET scope, record again')
        return None, None
    scope = log[owner.SCOPE_FIELD]
    invalid = rr.InputError(f'{name}: invalid signed GET recording')
    if (type(scope) is not str or not re.fullmatch('[a-f0-9]{64}', scope)
            or '_workbenchAliasSet' in log or len(raw) != len(entries)
            or not timeline and len(raw) != 1):
        raise invalid
    if domains != {'owner.invalid'}:
        raise rr.InputError('use --domain owner.invalid for signed GET recordings')
    if timeline or diagnostics:
        try:
            if diagnostics:
                owner.check_layout(document, diagnostics=True)
            else:
                owner.check_timeline(document)
        except (ValueError, KeyError, TypeError, RecursionError):
            raise invalid from None
    return scope, [_owner_metrics(item, invalid, diagnostics) for item in raw]


def _owner_metrics(item, invalid, diagnostics):
    request, response = item['request'], item['response']
    status = response['status']
    result = item.get('_result')
    received = response.get('_receivedBytes')
    sent = request.get('headersSize')
    size = response.get('bodySize')
    proxy = diagnostics and request.get('method') == 'CONNECT'
    if (not proxy and request.get('method') != 'GET' or request['url'] != owner.PLACEHOLDER
            or status != 0 and not 100 <= status <= 599
            or type(result) is not str
            or result not in owner.TRANSFER_ERRORS and (not status or result != owner.result_for_status(status))
            or type(received) is not int or not 0 <= received <= 2**53 - 1
            or type(sent) is not int or not proxy and not 0 < sent <= 2**53 - 1
            or type(size) is not int or size != (received if result == 'success' else -1)):
        raise invalid
    try:
        sizes = owner.response_sizes(response)
    except (KeyError, ValueError):
        raise invalid from None
    metrics = dict(result=result, request_header_bytes=sent, received_bytes=received, body_bytes=size, **sizes)
    if diagnostics:
        metrics.update(owner.diagnosis(item))
    return metrics


def _load(path, name, domains, max_bytes, max_steps):
    document = rr.read_har(path, max_bytes, name)
    return analyze(document, name, domains, max_steps)


def analyze(document, name, domains, max_steps=rr.DEFAULT_MAX_STEPS):
    """Build a private comparison sample from one in-memory HAR document."""
    entries, counts = rr.parse_entries(document, domains, name)
    scope, owner_rows = _owner_capture(document, entries, domains, name)
    raw = document['log']['entries']
    namespace = document['log'].get('_workbenchAliasSet')
    if namespace is not None and (type(namespace) is not str or len(namespace) != 32):
        raise rr.InputError(f'{name}: invalid HAR alias set')
    chains, related = rr.collect_chains(entries, domains, max_steps)
    outcomes = {chain['_members'][0]: chain['outcome'] for chain in chains}
    del chains, related
    summary = {k: counts[k] for k in ('entries', 'in_scope', 'out_of_scope', 'not_http', 'malformed')}
    summary.update(redirects=0, no_response=0, http_error=0, missing_time=0,
                   broken_chains=sum(value in rr.PROBLEM_OUTCOMES for value in outcomes.values()))
    if owner_rows:
        summary['transfer_errors'] = sum(row['result'] in owner.TRANSFER_ERRORS for row in owner_rows)
    repeats = Counter()
    samples = {}
    for entry in entries:
        if not entry.in_scope:
            continue
        if entry.status > 0 and not 100 <= entry.status <= 599:
            raise rr.InputError(f'{name}: invalid HTTP status')
        item = raw[entry.source_index]
        metrics = owner_rows[entry.source_index] if owner_rows else None
        # Regional HAR exports use placeholders for required duration fields.
        unavailable = item.get('_timingsUnavailable') is True
        timings = None if unavailable else item.get('timings')
        if not isinstance(timings, dict):
            timings = {}
        target = None
        if entry.status in rr.REDIRECT_STATUSES:
            summary['redirects'] += 1
            resolved, kind = rr.resolve_redirect(entry)
            target = resolved[0] if resolved else kind
        sample = _Sample(entry.source_index + 1, entry.status if entry.status > 0 else None,
                         target, outcomes.get(entry.order), None if unavailable else _ms(item.get('time')),
                         tuple(_ms(timings.get(key)) for key in PHASES), metrics)
        if sample.failure in ('no_response', 'http_error'):
            summary[sample.failure] += 1
        if sample.time is None:
            summary['missing_time'] += 1
        key = (entry.method, entry.url)
        repeats[key] += 1
        samples[(*key, repeats[key])] = sample
    return summary, samples, namespace, scope


def _changes(before, after, max_rows):
    """Match the nth occurrence across captures, keeping bounded detail."""
    totals = dict(added=0, removed=0, changed=0, unchanged=0, status_changes=0, redirect_changes=0,
                  new_failures=0, recovered=0, slower=0, faster=0, missing_time_pairs=0)
    main_rows, timing_rows = [], []

    def record(left, right, fields):
        bucket = timing_rows if fields[0] in ('time', 'phases') else main_rows
        if len(bucket) >= max_rows:
            return
        delta = None
        phases = {}
        if left and right:
            if left.time is not None and right.time is not None:
                delta = round(right.time - left.time, 3)
            for phase, old, new in zip(PHASES, left.phases, right.phases):
                if old != new:
                    phases[phase] = {'before': old, 'after': new}
        bucket.append({'fields': fields, 'before': left.public() if left else None,
                       'after': right.public() if right else None,
                       'redirect_target_changed': left.target != right.target if left and right else None,
                       'delta_ms': delta, 'phase_changes_ms': phases})

    for key, left in before.items():
        right = after.pop(key, None)
        if right is None:
            totals['removed'] += 1
            record(left, None, ['removed'])
            continue
        fields = []
        if left.status != right.status:
            fields.append('status')
            totals['status_changes'] += 1
        if left.target != right.target or left.chain != right.chain or (
                left.target is not None and left.status != right.status):
            fields.append('redirect')
            totals['redirect_changes'] += 1
        if left.owner_metrics:
            fields.extend(key for key, old in left.owner_metrics.items() if old != right.owner_metrics[key])
        if not left.failure and right.failure:
            totals['new_failures'] += 1
        elif left.failure and not right.failure:
            totals['recovered'] += 1
        if left.time is None or right.time is None:
            totals['missing_time_pairs'] += 1
        elif left.time != right.time:
            totals['slower' if right.time > left.time else 'faster'] += 1
        if left.time != right.time:
            fields.append('time')
        if left.phases != right.phases:
            fields.append('phases')
        if fields:
            totals['changed'] += 1
            record(left, right, fields)
        else:
            totals['unchanged'] += 1
    totals['added'] = len(after)
    for right in after.values():
        record(None, right, ['added'])
    rows = main_rows + timing_rows[:max_rows - len(main_rows)]
    totals['omitted'] = totals['removed'] + totals['added'] + totals['changed'] - len(rows)
    return totals, rows


def compare(before, after, domains, *, max_bytes=rr.DEFAULT_MAX_BYTES, max_steps=rr.DEFAULT_MAX_STEPS,
            max_rows=DEFAULT_ROWS):
    """Read each local file separately. Only the public summaries and changed rows leave this function."""
    if not 1 <= len(domains) <= rr.MAX_DOMAINS:
        raise rr.InputError(f'give 1-{rr.MAX_DOMAINS} --domain values')
    allowed = {rr.normalize_domain(value) for value in domains}
    for option, value, limit in (('max-bytes', max_bytes, rr.DEFAULT_MAX_BYTES),
                                 ('max-steps', max_steps, rr.MAX_STEPS_LIMIT), ('max-rows', max_rows, MAX_ROWS)):
        if type(value) is not int or not 1 <= value <= limit:
            raise rr.InputError(f'--{option} must be between 1 and {limit}')
    earlier = _load(before, 'before', allowed, max_bytes, max_steps)
    later = _load(after, 'after', allowed, max_bytes, max_steps)
    return compare_samples(earlier, later, max_rows)


def compare_samples(earlier, later, max_rows=DEFAULT_ROWS):
    """Compare two analyzed samples once, without reopening either input."""
    first, left, before_set, before_scope = earlier
    last, right, after_set, after_scope = later
    if before_scope != after_scope:
        raise rr.InputError('incompatible signed GET recordings, check page, group, signer and request preset')
    if before_scope and left and right and (
            next(iter(left.values())).owner_metrics.keys() != next(iter(right.values())).owner_metrics.keys()):
        raise rr.InputError('incompatible signed GET recording modes')
    if before_set != after_set:
        raise rr.InputError('incompatible aliases, export both regional runs together using har-export --after')
    totals, rows = _changes(left, right, max_rows)
    review = any(totals[key] for key in ('changed', 'added', 'removed'))
    warnings = ('malformed', 'broken_chains', 'no_response', 'http_error', 'missing_time')
    for side in (first, last):
        if not side['in_scope'] or side.get('transfer_errors') or any(side[key] for key in warnings):
            review = True
    return {'schema': 1, 'kind': 'har_report_compare', 'review_required': review,
            'before': first, 'after': last, 'totals': totals, 'changes': rows}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes paths or other rejected argument values.
        raise rr.InputError('invalid arguments, see --help')


def _parser():
    parser = _Parser(prog='proxy-workbench har-compare', description=__doc__,
                     allow_abbrev=False)
    parser.add_argument('--domain', action='append', required=True, metavar='HOST',
                        help='allowed domain and its subdomains, repeatable')
    parser.add_argument('--before', required=True, metavar='HAR', help='earlier local HAR file')
    parser.add_argument('--after', required=True, metavar='HAR', help='later local HAR file')
    parser.add_argument('--max-rows', type=int, default=DEFAULT_ROWS,
                        help=f'limit detail to 1-{MAX_ROWS} changes (default {DEFAULT_ROWS})')
    parser.add_argument('--max-steps', type=int, default=rr.DEFAULT_MAX_STEPS,
                        help=f'redirects followed per chain (default {rr.DEFAULT_MAX_STEPS})')
    parser.add_argument('--max-bytes', type=int, default=rr.DEFAULT_MAX_BYTES,
                        help=f'lower the per-file byte limit (default {rr.DEFAULT_MAX_BYTES})')
    parser.add_argument('--output', metavar='FILE', help='save JSON to a new private file instead of stdout')
    return parser


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
        report = compare(args.before, args.after, args.domain, max_bytes=args.max_bytes,
                         max_steps=args.max_steps, max_rows=args.max_rows)
        text = json.dumps(report, indent=2, allow_nan=False) + '\n'
        if args.output is None:
            sys.stdout.write(text)
        else:
            write_new_file(args.output, text)
    except rr.InputError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return rr.EXIT_INPUT
    except FileExistsError:
        print('error: --output file already exists', file=sys.stderr)
        return rr.EXIT_INPUT
    except OSError:
        print('error: cannot read or write local file', file=sys.stderr)
        return rr.EXIT_INPUT
    return rr.EXIT_PROBLEMS if report['review_required'] else rr.EXIT_CLEAN


if __name__ == '__main__':
    sys.exit(main())
