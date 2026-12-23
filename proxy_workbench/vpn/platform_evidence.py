"""Offline QA of the owner's original VPN test snapshots per OS and scenario.

The owner supplies one local JSON document with the original measurements of
their own test runs embedded inline (see docs/development/vpn-platform-evidence.md). The
module checks the strict format, binds every run to the app revision, core
version, OS, phase and collection time, sets aside replaced, stale, synthetic
and failed runs and reports which baseline test conditions of the
"how to check for leaks" section are closed on Windows, macOS and Linux.

Leak observations are judged by ``vpn_leaks`` and saved route exports by
``vpn_conflicts`` (through ``vpn_readiness.evidence_checks``). Self-assessed
results such as ``"passed": true`` are not part of the format and are
rejected. The module never reads the live system, never opens a socket, never
runs a command and never follows a path from the document. Reports contain
fixed codes, counts and run positions only: no addresses, names, revisions or
other input content. No report enables a tunnel or confirms protection:
``can_enable_tunnel`` and ``protection_confirmed`` are always ``False``.

API: ``evaluate(document, *, now=None, max_age_days=30, expect_revision=None,
expect_core=None)``, ``evaluate_json(raw, **same)``, ``read_document(path)``,
``render(report)``. CLI: ``python -m proxy_workbench.vpn_platform_evidence
--file PATH [--json] [--max-age-days N] [--expect-revision REV]
[--expect-core VER]``.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import sys

from . import conflicts as vpn_conflicts, leaks as vpn_leaks, readiness as vpn_readiness
from proxy_workbench.base.i18n import tr


FORMAT = 'proxy-workbench.vpn-platform-evidence'
MAX_BYTES = 1024 * 1024
MAX_RUNS = 96
MAX_SUPERSEDES = 8
MAX_COUNT = 10 ** 9
MAX_DURATION = 86_400
MAX_AGE_DAYS = 365
DEFAULT_MAX_AGE_DAYS = 30
CLOCK_SKEW = timedelta(minutes=5)

OSES = ('windows', 'macos', 'linux')
# Scenario -> required phase and the test conditions it can close.
SCENARIOS = {
    'route_conflicts': ('preflight', ('route_conflicts',)),
    'leak_channels': ('connected', ('egress_ip', 'dns')),
    'physical_capture': ('connected', ('physical_capture',)),
    'datagrams': ('connected', ('datagrams',)),
    'kill_switch': ('core_failure', ('kill_switch',)),
    'sleep_wake': ('transition', ('sleep_wake',)),
    'network_change': ('transition', ('network_change',)),
}
BASELINE = ('egress_ip', 'dns', 'physical_capture', 'datagrams', 'kill_switch')
STAGE = ('route_conflicts', 'sleep_wake', 'network_change')
CONDITIONS = BASELINE + STAGE
SOURCES = ('own_test', 'synthetic')
STATUSES = ('measured', 'error', 'not_run')
VERDICTS = ('baseline_closed', 'failure_signal', 'gaps', 'invalid_input')
EXIT_CODES = {'baseline_closed': 0, 'failure_signal': 1, 'gaps': 2, 'invalid_input': 3}
# A cell without an eligible run reports the first applicable reason.
_EXCLUSIONS = ('run_error', 'not_run', 'other_revision', 'stale', 'synthetic_only')

_RUN_ID = re.compile(r'[a-z0-9][a-z0-9-]{0,31}', re.ASCII)
_RELEASE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,31}', re.ASCII)
_REVISION = re.compile(r'[0-9a-f]{7,40}', re.ASCII)
_CORE = re.compile(r'v?[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}(?:-[0-9A-Za-z.]{1,16})?', re.ASCII)
_TIME = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', re.ASCII)
_RUN_KEYS = {'id', 'os', 'os_release', 'scenario', 'phase', 'app_revision', 'core_version',
             'collected_at', 'source', 'status'}
_CAPTURE = {
    'physical_capture': {'interface', 'duration_seconds', 'packets_total', 'packets_outside_exit'},
    'datagrams': {'duration_seconds', 'packets_total', 'ipv6_outside', 'quic_outside',
                  'udp_other_outside', 'ipv6_probe'},
    'kill_switch': {'core_terminated', 'duration_seconds', 'requests_attempted', 'requests_succeeded',
                    'packets_total', 'packets_outside_exit'},
    'sleep_wake': {'transitions', 'recovered', 'duration_seconds', 'packets_total', 'packets_outside_exit'},
    'network_change': {'transitions', 'recovered', 'duration_seconds', 'packets_total',
                       'packets_outside_exit'},
}
_CHANNELS = {'egress_ip': ('ipv4', 'ipv6', 'webrtc'), 'dns': ('dns',)}


class EvidenceError(ValueError):
    def __init__(self, reason, run=None):
        super().__init__(reason)
        self.reason = reason
        self.run = run


def _invalid(reason, run=None):
    return dict(version=1, verdict='invalid_input', reason=reason, run=run,
                can_enable_tunnel=False, protection_confirmed=False)


def _match(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _time(value, index):
    if not _match(_TIME, value):
        raise EvidenceError('invalid_time', index)
    try:
        return datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        raise EvidenceError('invalid_time', index) from None


def _count(fields, key, index, low=0, high=MAX_COUNT):
    value = fields[key]
    if type(value) is not int or not low <= value <= high:
        raise EvidenceError('invalid_count', index)
    return value


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


# ------------------------------------------------------------ evidence checks

def _leak_digest(evidence):
    # The policy is not a measurement. Compare the validated observations in
    # fixed phase/channel order using the evaluator's address equivalence.
    samples = []
    for phase in ('before', 'after'):
        fields = evidence.get(phase, {})
        for channel in vpn_leaks.CHANNELS:
            state, addresses = vpn_leaks._sample(fields.get(channel), phase, channel)
            samples.append((state, sorted(map(str, addresses))))
    return _digest(samples)


def _leak_outcomes(evidence, index):
    raw = json.dumps(evidence).encode()
    check = vpn_readiness.evidence_checks(leaks=raw)['leaks']
    if check['code'] == 'invalid_input':
        raise EvidenceError('invalid_leak_evidence', index)
    outcomes = {}
    for condition, names in _CHANNELS.items():
        rows = [check['channels'][name] for name in names]
        failed = [row['code'] for row in rows if row['state'] == 'failed']
        open_ = [row['code'] for row in rows if row['state'] != 'passed' or not row['complete']]
        if failed:
            outcomes[condition] = ('failed', failed[0])
        elif open_:
            outcomes[condition] = ('incomplete', open_[0])
        else:
            outcomes[condition] = ('passed', 'within_policy')
    # Documentation ranges can only come from a fixture, never from a device.
    return outcomes, check.get('address_kind') == 'documentation_only', _leak_digest(evidence)


def _route_outcomes(evidence, os_name, index):
    if type(evidence) is not dict or evidence.get('os') != os_name:
        raise EvidenceError('route_os_mismatch', index)
    try:
        raw = json.dumps(evidence).encode()
    except (TypeError, ValueError, RecursionError):
        raise EvidenceError('invalid_route_evidence', index) from None
    check = vpn_readiness.evidence_checks(conflicts=raw)['conflicts']
    if check['code'] == 'invalid_input':
        raise EvidenceError('invalid_route_evidence', index)
    states = {'passed': ('passed', 'no_conflict_observed'), 'failed': ('failed', check['code'])}
    outcome = states.get(check['state']) if check['complete'] or check['state'] == 'failed' else None
    return {'route_conflicts': outcome or ('incomplete', check['code'])}, False, _digest(evidence['routes'])


def _capture_outcome(scenario, fields, index):
    if type(fields) is not dict or fields.keys() != _CAPTURE[scenario]:
        raise EvidenceError('invalid_evidence_fields', index)
    _count(fields, 'duration_seconds', index, 1, MAX_DURATION)
    total = _count(fields, 'packets_total', index)
    if scenario == 'datagrams':
        outside = sum(_count(fields, key, index) for key in ('ipv6_outside', 'quic_outside', 'udp_other_outside'))
        probe = fields['ipv6_probe']
        if probe not in ('rejected', 'connected', 'unknown'):
            raise EvidenceError('invalid_evidence_value', index)
        if outside > total:
            raise EvidenceError('inconsistent_counts', index)
        if outside:
            return 'failed', 'datagrams_outside_tunnel'
        if probe == 'connected':
            return 'failed', 'ipv6_probe_connected'
        if probe == 'unknown':
            return 'incomplete', 'ipv6_probe_unknown'
        return ('incomplete', 'capture_empty') if total == 0 else ('passed', 'datagrams_blocked')
    outside = _count(fields, 'packets_outside_exit', index)
    if outside > total:
        raise EvidenceError('inconsistent_counts', index)
    if scenario == 'physical_capture':
        if fields['interface'] != 'physical':
            raise EvidenceError('invalid_evidence_value', index)
        if outside:
            return 'failed', 'packets_outside_exit'
        return ('incomplete', 'capture_empty') if total == 0 else ('passed', 'capture_clean')
    if scenario == 'kill_switch':
        attempted = _count(fields, 'requests_attempted', index)
        succeeded = _count(fields, 'requests_succeeded', index)
        if succeeded > attempted or fields['core_terminated'] not in ('observed', 'unknown'):
            raise EvidenceError('inconsistent_counts', index)
        if succeeded:
            return 'failed', 'requests_succeeded_without_core'
        if outside:
            return 'failed', 'packets_outside_exit'
        if fields['core_terminated'] != 'observed':
            return 'incomplete', 'core_termination_unknown'
        # An empty capture is expected here: the kill switch blocks everything.
        return ('incomplete', 'no_requests') if attempted == 0 else ('passed', 'requests_failed_closed')
    transitions = _count(fields, 'transitions', index)
    recovered = _count(fields, 'recovered', index)
    if recovered > transitions:
        raise EvidenceError('inconsistent_counts', index)
    if outside:
        return 'failed', 'packets_outside_exit'
    if transitions == 0:
        return 'incomplete', 'no_transitions'
    if recovered < transitions:
        return 'failed', 'not_recovered'
    return ('incomplete', 'capture_empty') if total == 0 else ('passed', 'recovered_without_leak')


# ------------------------------------------------------------ document

def _run(item, index, subject):
    if type(item) is not dict or item.keys() - _RUN_KEYS - {'supersedes', 'evidence'} or _RUN_KEYS - item.keys():
        raise EvidenceError('invalid_run_fields', index)
    if not _match(_RUN_ID, item['id']):
        raise EvidenceError('invalid_run_id', index)
    if type(item['os']) is not str or item['os'] not in OSES:
        raise EvidenceError('invalid_os', index)
    if not _match(_RELEASE, item['os_release']):
        raise EvidenceError('invalid_os_release', index)
    scenario = item['scenario']
    if type(scenario) is not str or scenario not in SCENARIOS:
        raise EvidenceError('invalid_scenario', index)
    if item['phase'] != SCENARIOS[scenario][0]:
        raise EvidenceError('phase_mismatch', index)
    if not _match(_REVISION, item['app_revision']) or not _match(_CORE, item['core_version']):
        raise EvidenceError('invalid_revision', index)
    if type(item['source']) is not str or item['source'] not in SOURCES:
        raise EvidenceError('invalid_source', index)
    status = item['status']
    if type(status) is not str or status not in STATUSES:
        raise EvidenceError('invalid_status', index)
    supersedes = item.get('supersedes', [])
    if (type(supersedes) is not list or len(supersedes) > MAX_SUPERSEDES
            or not all(_match(_RUN_ID, value) for value in supersedes) or len(set(supersedes)) != len(supersedes)):
        raise EvidenceError('invalid_supersedes', index)
    if (status == 'measured') != ('evidence' in item):
        raise EvidenceError('evidence_status_mismatch', index)
    run = dict(index=index, id=item['id'], os=item['os'], release=item['os_release'], scenario=scenario,
               time=_time(item['collected_at'], index), source=item['source'], status=status,
               supersedes=supersedes, outcomes={}, documentation=False, digest=None,
               current=(item['app_revision'], item['core_version']) == subject)
    if status != 'measured':
        return run
    evidence = item['evidence']
    if scenario == 'leak_channels':
        run['outcomes'], run['documentation'], run['digest'] = _leak_outcomes(evidence, index)
    elif scenario == 'route_conflicts':
        run['outcomes'], run['documentation'], run['digest'] = _route_outcomes(evidence, run['os'], index)
    else:
        run['outcomes'] = {SCENARIOS[scenario][1][0]: _capture_outcome(scenario, evidence, index)}
    return run


def _runs(document, now, expected, max_age):
    if (type(document) is not dict or document.keys() != {'format', 'version', 'subject', 'runs'}
            or document['format'] != FORMAT or type(document['version']) is not int or document['version'] != 1):
        raise EvidenceError('invalid_document')
    subject = document['subject']
    if (type(subject) is not dict or subject.keys() != {'app_revision', 'core_version'}
            or not _match(_REVISION, subject['app_revision']) or not _match(_CORE, subject['core_version'])):
        raise EvidenceError('invalid_subject')
    items = document['runs']
    if type(items) is not list or not 1 <= len(items) <= MAX_RUNS:
        raise EvidenceError('invalid_runs')
    pinned = (subject['app_revision'], subject['core_version'])
    matches = all(want is None or want == have for want, have in zip(expected, pinned))
    runs = [_run(item, index, pinned) for index, item in enumerate(items)]
    by_id = {}
    # Replacing a record cannot turn its old measurements into a new test.
    digests = [run['digest'] for run in runs if run['digest'] is not None]
    for run in runs:
        if run['id'] in by_id:
            raise EvidenceError('duplicate_run_id', run['index'])
        by_id[run['id']] = run
        if run['time'] > now + CLOCK_SKEW:
            raise EvidenceError('future_time', run['index'])
        if not matches:
            run['current'] = False
        run['exclusion'] = _exclusion(run, now, max_age)
        run['reused'] = run['digest'] is not None and digests.count(run['digest']) > 1
    for run in runs:
        # Validate every link, but never let an ineligible or incomplete retry
        # erase an earlier signal and leave only an unrelated passing run.
        can_replace = (run['exclusion'] is None and not run['reused']
                       and all(state != 'incomplete' for state, _ in run['outcomes'].values()))
        for target in map(by_id.get, run['supersedes']):
            # Only an older run of the same OS and scenario can be replaced.
            if (target is None or target is run or (target['os'], target['scenario']) != (run['os'], run['scenario'])
                    or target['time'] >= run['time']):
                raise EvidenceError('invalid_supersedes', run['index'])
            if can_replace and target['release'] == run['release']:
                target['superseded'] = True
    return runs, matches


def _exclusion(run, now, max_age):
    if run['status'] == 'error':
        return 'run_error'
    if run['status'] == 'not_run':
        return 'not_run'
    if not run['current']:
        return 'other_revision'
    if now - run['time'] > max_age:
        return 'stale'
    if run['source'] != 'own_test' or run['documentation']:
        return 'synthetic_only'
    return None


def _cell(condition, runs):
    group = 'baseline' if condition in BASELINE else 'stage'
    if not runs:
        return dict(group=group, state='missing', reason='missing', eligible_runs=0, excluded_runs=0, failed_runs=0)
    eligible = [run for run in runs if run['exclusion'] is None]
    cell = dict(group=group, eligible_runs=len(eligible), excluded_runs=len(runs) - len(eligible),
                failed_runs=sum(run['outcomes'][condition][0] == 'failed' for run in eligible))
    if not eligible:
        found = {run['exclusion'] for run in runs}
        return dict(cell, state='gap', reason=next(code for code in _EXCLUSIONS if code in found))
    if any(run['reused'] for run in eligible):
        return dict(cell, state='conflicting', reason='reused_evidence')
    outcomes = {run['outcomes'][condition] for run in eligible}
    if len({state for state, _ in outcomes}) > 1:
        return dict(cell, state='conflicting', reason='conflicting_runs')
    state, reason = min(outcomes)
    return dict(cell, state={'passed': 'closed', 'failed': 'failed', 'incomplete': 'gap'}[state], reason=reason)


def evaluate(document, *, now=None, max_age_days=DEFAULT_MAX_AGE_DAYS, expect_revision=None, expect_core=None):
    """Return a report of fixed codes and counts for one decoded document."""
    now = datetime.now(timezone.utc) if now is None else now
    if type(max_age_days) is not int or not 1 <= max_age_days <= MAX_AGE_DAYS:
        return _invalid('invalid_max_age')
    if ((expect_revision is not None and not _match(_REVISION, expect_revision))
            or (expect_core is not None and not _match(_CORE, expect_core))):
        return _invalid('invalid_expectation')
    try:
        runs, matches = _runs(document, now, (expect_revision, expect_core), timedelta(days=max_age_days))
    except EvidenceError as error:
        return _invalid(error.reason, error.run)
    except RecursionError:
        return _invalid('invalid_document')
    active = [run for run in runs if not run.get('superseded')]
    platforms = {}
    for os_name in OSES:
        mine = [run for run in active if run['os'] == os_name]
        cells = {condition: _cell(condition, [run for run in mine if condition in SCENARIOS[run['scenario']][1]])
                 for condition in CONDITIONS}
        if len({run['release'] for run in mine if run['exclusion'] is None}) > 1:
            for cell in cells.values():
                if cell['state'] == 'closed':
                    cell.update(state='conflicting', reason='mixed_os_release')
        platforms[os_name] = cells
    cells = [cell for row in platforms.values() for cell in row.values()]
    if any(cell['failed_runs'] for cell in cells):
        verdict = 'failure_signal'
    elif all(row[name]['state'] == 'closed' for row in platforms.values() for name in BASELINE):
        verdict = 'baseline_closed'
    else:
        verdict = 'gaps'
    gaps = [dict(os=os_name, condition=name, group=cell['group'], state=cell['state'], reason=cell['reason'])
            for os_name, row in platforms.items() for name, cell in row.items() if cell['state'] != 'closed']
    gaps.sort(key=lambda gap: (gap['group'] != 'baseline', OSES.index(gap['os']), CONDITIONS.index(gap['condition'])))
    excluded = [run['exclusion'] for run in active]
    counts = dict(total=len(runs), measured=sum(run['status'] == 'measured' for run in runs),
                  superseded=len(runs) - len(active), reused=sum(run['reused'] for run in active),
                  **{code: excluded.count(code) for code in _EXCLUSIONS})
    baseline = {os_name: dict(closed=sum(row[name]['state'] == 'closed' for name in BASELINE), total=len(BASELINE))
                for os_name, row in platforms.items()}
    return dict(version=1, verdict=verdict, platforms=platforms, baseline=baseline, gaps=gaps, runs=counts,
                expectation='not_supplied' if expect_revision is None and expect_core is None
                else ('matched' if matches else 'mismatched'),
                can_enable_tunnel=False, protection_confirmed=False)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def evaluate_json(raw, **options):
    """Evaluate one bounded UTF-8 JSON document without duplicate keys."""
    if type(raw) is not bytes or len(raw) > MAX_BYTES:
        return _invalid('invalid_size')
    try:
        document = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return _invalid('invalid_json')
    return evaluate(document, **options)


def read_document(path):
    """Read one local regular ``.json`` file; links, URLs and network paths are refused."""
    text = str(path)
    if '://' in text or text.startswith(('//', '\\\\')):
        raise EvidenceError('unsafe_path')
    if not text.lower().endswith('.json'):
        raise EvidenceError('unsupported_file')
    try:
        raw = vpn_conflicts.read_export(text)
    except vpn_conflicts.ExportError as error:
        raise EvidenceError(error.reason) from None
    if len(raw) > MAX_BYTES:
        raise EvidenceError('invalid_size')
    return raw


# ------------------------------------------------------------ output

_VERDICT_TEXT = {
    'baseline_closed': ('Базовые условия закрыты на всех ОС переданными измерениями.',
                        'The supplied measurements close the baseline conditions on every OS.'),
    'failure_signal': ('В измерениях есть признак утечки или сбоя.',
                       'The measurements contain a leak or failure signal.'),
    'gaps': ('Есть незакрытые условия.', 'Some conditions remain open.'),
    'invalid_input': ('Документ не соответствует формату.', 'The document does not match the format.'),
}


def render(report):
    lines = [tr('Proxy Workbench — проверка доказательств VPN по ОС (офлайн)',
                'Proxy Workbench — offline VPN evidence review per OS'),
             f"{tr('Итог', 'Verdict')}: {report['verdict']} — {tr(*_VERDICT_TEXT[report['verdict']])}"]
    if report['verdict'] == 'invalid_input':
        where = '' if report['run'] is None else f", {tr('запуск №', 'run #')}{report['run']}"
        lines.append(f"{tr('Причина', 'Reason')}: {report['reason']}{where}")
    else:
        for os_name, row in report['baseline'].items():
            lines.append(f"{os_name}: {tr('базовые условия', 'baseline')} {row['closed']}/{row['total']}")
        for gap in report['gaps']:
            lines.append(f"  [{gap['group']}] {gap['os']} {gap['condition']}: {gap['state']} ({gap['reason']})")
        runs = report['runs']
        lines.append(tr(f"Запусков {runs['total']}, заменено {runs['superseded']}, ошибок {runs['run_error']}, "
                        f"учебных {runs['synthetic_only']}, устаревших {runs['stale']}, "
                        f"другой ревизии {runs['other_revision']}.",
                        f"Runs {runs['total']}, superseded {runs['superseded']}, errors {runs['run_error']}, "
                        f"synthetic {runs['synthetic_only']}, stale {runs['stale']}, "
                        f"other revision {runs['other_revision']}."))
    lines.append(tr('Отчёт не разрешает включить VPN и не подтверждает защиту.',
                    'This report does not allow enabling the VPN and does not confirm protection.'))
    return '\n'.join(lines)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo the arguments: they may contain private paths.
        print(json.dumps(_invalid('invalid_arguments'), sort_keys=True))
        raise SystemExit(EXIT_CODES['invalid_input'])


def _parser():
    parser = _Parser(prog='python -m proxy_workbench.vpn_platform_evidence', allow_abbrev=False,
                     description='Offline review of original VPN test snapshots per OS. '
                                 'See docs/development/vpn-platform-evidence.md.')
    parser.add_argument('--file', required=True, metavar='PATH', help='local .json evidence document')
    parser.add_argument('--json', action='store_true', help='print the JSON report')
    parser.add_argument('--max-age-days', type=int, default=DEFAULT_MAX_AGE_DAYS, metavar='N',
                        help=f'older runs count as stale, 1-{MAX_AGE_DAYS} (default {DEFAULT_MAX_AGE_DAYS})')
    parser.add_argument('--expect-revision', metavar='REV', help='app revision the evidence must belong to')
    parser.add_argument('--expect-core', metavar='VER', help='core version the evidence must belong to')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        raw = read_document(args.file)
    except EvidenceError as error:
        report = _invalid(error.reason)
    else:
        report = evaluate_json(raw, max_age_days=args.max_age_days, expect_revision=args.expect_revision,
                               expect_core=args.expect_core)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True) if args.json else render(report))
    return EXIT_CODES[report['verdict']]


if __name__ == '__main__':
    from proxy_workbench.base.i18n import utf8_output
    utf8_output()
    raise SystemExit(main(sys.argv[1:]))
