"""Offline before/after comparison of two saved HAR files for your own site."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import re
import sys

from proxy_workbench.sites import owner_fetch_har as owner
from proxy_workbench.sites.regions import redirect_report as rr
from proxy_workbench.sites.regions.redirect_compare import write_new_file
from proxy_workbench.base.route_policy import unique_fields


PHASES = ('blocked', 'dns', 'connect', 'ssl', 'send', 'wait', 'receive')
TIMINGS = ('total', *PHASES, 'connect_without_ssl')
MAX_ROWS = 5000
DEFAULT_ROWS = 200
_DESKTOP_LIMITS = {
    'signed': owner.MAX_HAR_BYTES,
    'diagnostics': owner.MAX_HAR_BYTES,
    'timeline': owner.MAX_HAR_BYTES * owner.MAX_TIMELINE_ENTRIES,
    'regional': rr.DESKTOP_MAX_HAR_BYTES,
}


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

    def timings(self):
        # HAR connect already includes SSL. An unmeasured handshake is not a zero.
        connect, ssl = self.phases[PHASES.index('connect')], self.phases[PHASES.index('ssl')]
        rest = round(connect - ssl, 3) if connect is not None and ssl is not None and ssl <= connect else None
        return (self.time, *self.phases, rest)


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


def _diagnostics():
    return {
        'timings': {name: dict(measured=0, unknown=0, slower=0, faster=0, largest_increase=None)
                    for name in TIMINGS},
        'failures': {name: dict(count=0, first=None)
                     for name in ('new', 'persistent', 'recovered', 'added', 'removed')},
    }


def _phase_deltas(earlier, later):
    return {phase: round(b - a, 3) if a is not None and b is not None else None
            for phase, a, b in zip(TIMINGS[1:], earlier[1:], later[1:])}


def _observe_timings(timings, left, right):
    """Track independent maxima over all matched pairs, even beyond the detail limit."""
    earlier, later = left.timings(), right.timings()
    for name, old, new in zip(TIMINGS, earlier, later):
        row = timings[name]
        if old is None or new is None:
            row['unknown'] += 1
            continue
        row['measured'] += 1
        if new < old:
            row['faster'] += 1
        elif new > old:
            row['slower'] += 1
            delta = round(new - old, 3)
            peak = row['largest_increase']
            if peak is None or delta > peak['delta_ms']:
                peak = dict(before_entry=left.index, after_entry=right.index,
                            before_ms=old, after_ms=new, delta_ms=delta)
                if name == 'total':
                    # Individual phase maxima may be from completely different requests.
                    peak['phase_delta_ms'] = _phase_deltas(earlier, later)
                row['largest_increase'] = peak


def _changes(before, after, max_rows):
    """Match the nth occurrence across captures, keeping bounded detail."""
    totals = dict(added=0, removed=0, changed=0, unchanged=0, status_changes=0, redirect_changes=0)
    main_rows, timing_rows = [], []
    diagnostics = _diagnostics()

    def failure(kind, left, right):
        row = diagnostics['failures'][kind]
        row['count'] += 1
        if row['first'] is None:
            row['first'] = {'before': left.public() if left else None, 'after': right.public() if right else None}
            if left and right:
                row['first']['phase_delta_ms'] = _phase_deltas(left.timings(), right.timings())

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
            if left.failure:
                failure('removed', left, None)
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
        if right.failure:
            failure('persistent' if left.failure else 'new', left, right)
        elif left.failure:
            failure('recovered', left, right)
        _observe_timings(diagnostics['timings'], left, right)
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
        if right.failure:
            failure('added', None, right)
        record(None, right, ['added'])
    time = diagnostics['timings']['total']
    totals.update(new_failures=diagnostics['failures']['new']['count'],
                  recovered=diagnostics['failures']['recovered']['count'],
                  slower=time['slower'], faster=time['faster'], missing_time_pairs=time['unknown'])
    rows = main_rows + timing_rows[:max_rows - len(main_rows)]
    totals['omitted'] = totals['removed'] + totals['added'] + totals['changed'] - len(rows)
    return totals, rows, diagnostics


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
    totals, rows, diagnostics = _changes(left, right, max_rows)
    review = any(totals[key] for key in ('changed', 'added', 'removed'))
    warnings = ('malformed', 'broken_chains', 'no_response', 'http_error', 'missing_time')
    for side in (first, last):
        if not side['in_scope'] or side.get('transfer_errors') or any(side[key] for key in warnings):
            review = True
    return {'schema': 1, 'kind': 'har_report_compare', 'review_required': review,
            'before': first, 'after': last, 'totals': totals, 'diagnostics': diagnostics, 'changes': rows}


def _desktop_sample(text, side, mode, max_steps):
    """Keep uploaded text intact until duplicate-key and recorder layout checks."""
    try:
        limit = _DESKTOP_LIMITS[mode]
        if type(text) is not str or not 0 < len(text) <= limit or len(text.encode('utf-8')) > limit:
            raise ValueError
        document = json.loads(text, object_pairs_hook=unique_fields, parse_constant=rr._reject_json_constant)
        log = document['log']
        entries = log['entries']
        if type(entries) is not list or not 1 <= len(entries) <= rr.DESKTOP_MAX_ENTRIES:
            raise ValueError
        if mode == 'regional':
            from . import har_report_export

            countries = har_report_export.check_layout(document)
            return analyze(document, side, {'trace.invalid'}, max_steps), countries
        comments = {'signed': owner.COMMENT, 'diagnostics': owner.DIAGNOSTIC_COMMENT,
                    'timeline': owner.TIMELINE_COMMENT}
        if log['comment'] != comments[mode]:
            raise ValueError
        # analyze checks the complete diagnostic and timeline layouts. The
        # CLI also accepts fixtures for single GETs, so require a plain one here.
        if mode == 'signed':
            owner.check_layout(document)
        return analyze(document, side, {'owner.invalid'}, max_steps), None
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError, OSError):
        raise ValueError('invalid_' + side) from None


def desktop(payload):
    """Read exactly two in-memory Workbench exports with no user-selected domains."""
    if (type(payload) is not dict or set(payload) - {'mode', 'before', 'after', 'max_rows', 'max_steps'}
            or type(payload.get('mode')) is not str or payload['mode'] not in _DESKTOP_LIMITS):
        raise ValueError('invalid_request')
    mode = payload['mode']
    max_rows = payload.get('max_rows', DEFAULT_ROWS)
    if type(max_rows) is not int or not 1 <= max_rows <= MAX_ROWS:
        raise ValueError('invalid_max_rows')
    max_steps = payload.get('max_steps', rr.DEFAULT_MAX_STEPS)
    if type(max_steps) is not int or not 1 <= max_steps <= rr.MAX_STEPS_LIMIT:
        raise ValueError('invalid_max_steps')
    left, countries = _desktop_sample(payload.get('before'), 'before', mode, max_steps)
    right, other = _desktop_sample(payload.get('after'), 'after', mode, max_steps)
    if countries != other:
        raise ValueError('incompatible_hars')
    try:
        return compare_samples(left, right, max_rows)
    except rr.InputError:
        raise ValueError('incompatible_hars') from None


def _entry_label(side):
    if side is None:
        return '-'
    parts = [f"#{side['entry']}", str(side['status'] or 'no_response')]
    if side.get('source'):
        parts.append(side['source'])
    if side['failure'] == 'transfer_error':
        parts.append('transfer_error')
    if side.get('result') in owner.TRANSFER_ERRORS:
        parts.append(side['result'])
    if side['chain_outcome']:
        parts.append(side['chain_outcome'])
    return ' '.join(parts)


def _pair_label(pair):
    return f"{_entry_label(pair['before'])} -> {_entry_label(pair['after'])}"


def _signed(ms):
    return '?' if ms is None else f'{ms:+.3f}'


def _phase_text(pair):
    return '  '.join(f'{key} {_signed(value)}' for key, value in pair['phase_delta_ms'].items())


def format_text(report):
    """Render only the public comparison, using the original 1-based entry positions."""
    lines = ['HAR comparison | ' + ('review required' if report['review_required'] else 'clean')]
    for name in ('before', 'after'):
        side = report[name]
        lines.append(f"{name:6}  in scope {side['in_scope']}  malformed {side['malformed']}  "
                     f"broken chains {side['broken_chains']}  missing time {side['missing_time']}")
    counts = report['totals']
    lines.append('  '.join(f'{key} {counts[key]}' for key in ('changed', 'unchanged', 'added', 'removed')))
    diagnostics = report['diagnostics']
    lines.extend(['', 'Failures (first example, before -> after, phase changes in ms, ? = unknown)'])
    for name, row in diagnostics['failures'].items():
        example = '  ' + _pair_label(row['first']) if row['first'] else ''
        lines.append(f"{name:12} {row['count']:6}{example}")
        if row['first'] and 'phase_delta_ms' in row['first']:
            lines.append('  ' + _phase_text(row['first']))
    lines.extend(['', 'Timing (ms)           measured  unknown   slower   faster  largest increase'])
    for name, row in diagnostics['timings'].items():
        peak = row['largest_increase']
        label = (f"{_signed(peak['delta_ms'])}  #{peak['before_entry']} -> #{peak['after_entry']}"
                 if peak else '-')
        lines.append(f"{name:21} {row['measured']:8} {row['unknown']:8} {row['slower']:8} {row['faster']:8}  {label}")
    lines.append('connect includes ssl. Each row has its own maximum.')
    worst = diagnostics['timings']['total']['largest_increase']
    if worst:
        lines.append(f"Largest total increase (#{worst['before_entry']} -> #{worst['after_entry']}, ms)")
        lines.append(_phase_text(worst))
    lines.extend(['', 'Changes (before -> after, ? = unknown, - = absent)'])
    for row in report['changes']:
        detail = ', '.join(row['fields'])
        if row['before'] and row['after']:
            detail += f"  total {_signed(row['delta_ms'])} ms"
        lines.append(f"{_pair_label(row)}  {detail}")
        if row['phase_changes_ms']:
            lines.append('  ' + '  '.join(
                f"{key} {values['before'] if values['before'] is not None else '?'}"
                f" -> {values['after'] if values['after'] is not None else '?'} ms"
                for key, values in row['phase_changes_ms'].items()))
    lines.append(f"Changes omitted {counts['omitted']}")
    return '\n'.join(lines) + '\n'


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
    parser.add_argument('--format', choices=('json', 'text'), default='json',
                        help='JSON (default) or a text table of timing changes and failures')
    parser.add_argument('--output', metavar='FILE', help='save report to a new private file instead of stdout')
    return parser


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
        report = compare(args.before, args.after, args.domain, max_bytes=args.max_bytes,
                         max_steps=args.max_steps, max_rows=args.max_rows)
        text = format_text(report) if args.format == 'text' else json.dumps(report, indent=2, allow_nan=False) + '\n'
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
