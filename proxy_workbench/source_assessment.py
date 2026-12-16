"""Estimate the overlap of a saved public source with a closed Workbench database."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, contextmanager
import json
from pathlib import Path
import sqlite3
import sys
import time

from . import core, db, jobrunner, jobs, orphans, probes, proxytool, quality, source_adapters, source_catalog, sourcedesk
from .i18n import tr
from .redirect_compare import write_new_file


MAX_BYTES = 2 * 1024 * 1024
MAX_RECORDS = 10_000
MAX_CANDIDATES = 30_000
MAX_COMPARE_INPUTS = 4
MAX_HISTORY = 6
INCONCLUSIVE = ('service_unavailable', 'local_network', 'other')
BATCH = 400
BASELINE_BYTES = 64 * 1024
# Report fields of schema version 1. A baseline is another report of this
# command; it must match this methodology before any count is compared.
METHOD_FIELDS = ('schema_version', 'mode', 'source_format', 'profile_revision')
COUNT_FIELDS = ('records', 'rejected_records', 'unique', 'duplicates', 'known', 'new', 'passed', 'failed',
                'expired', 'inconclusive', 'no_result', 'unknown')
CHANGE_FIELDS = ('unique', 'known', 'new', 'passed', 'failed', 'expired', 'inconclusive', 'no_result', 'unknown')


class Refusal(Exception):
    """Fixed diagnostic only. Arguments, paths and source data stay private."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal('invalid_arguments')


def _local(value):
    if not value.strip() or '://' in value or value.replace('\\', '/').startswith('//'):
        raise Refusal('local_path_required')
    path = Path(value).absolute()
    if path.is_symlink():
        raise Refusal('local_path_required')
    return path


def _read(path, kind, budget):
    if not path.is_file():
        raise Refusal('regular_file_required')
    with path.open('rb') as handle:
        raw = handle.read(budget['bytes'] + 1)
    if len(raw) > budget['bytes']:
        raise Refusal('input_limit')
    budget['bytes'] -= len(raw)
    budget['lf'] -= raw.count(b'\n')
    budget['cr'] -= raw.count(b'\r')
    if budget['lf'] < 0 or budget['cr'] < 0:
        raise Refusal('input_limit')
    # One page only. The parser sees neither a URL nor any transport.
    adapter = source_catalog._adapter({'kind': kind}, {})
    if adapter['kind'] == 'line' and any(len(line) > 4096 for line in raw.splitlines()):
        raise Refusal('input_limit')
    try:
        page = source_adapters.parse_page(raw, adapter, limits=dict(
            max_bytes=MAX_BYTES, max_records=budget['records'] + 1, max_depth=32,
            max_nodes=100_000, max_columns=64, max_string=65536))
    except source_adapters.AdapterError as exc:
        raise Refusal('invalid_source') from exc
    rejected = sum(page['rejects'].values())
    records = len(page['records']) + rejected
    if page.get('truncated') or records > budget['records']:
        raise Refusal('input_limit')
    budget['records'] -= records
    addresses = set()
    occurrences = 0
    for record in page['records']:
        values = record['values']
        # A bare address in a legacy HTTPS list names an HTTPS proxy.
        # HTTPS in a structured protocol field means HTTP CONNECT support.
        if kind == 'https' and '://' not in record['value']:
            values = ['https://' + record['value']]
        budget['candidates'] -= len(values)
        if budget['candidates'] < 0:
            raise Refusal('input_limit')
        accepted = False
        for value in values:
            address = proxytool.normalize(value)
            if address:
                accepted = True
                addresses.add(address)
                occurrences += 1
        if not accepted:
            rejected += 1
    counts = dict(records=records, rejected_records=rejected, unique=len(addresses),
                  duplicates=occurrences - len(addresses))
    return counts, addresses


def _read_inputs(paths, kind):
    budget = dict(bytes=MAX_BYTES, lf=2 * MAX_RECORDS, cr=2 * MAX_RECORDS,
                  records=MAX_RECORDS, candidates=MAX_CANDIDATES)
    return [_read(path, kind, budget) for path in paths]


def _scope(conn, collection, profile, revision):
    if not conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL', (collection,)).fetchone():
        raise Refusal('unknown_collection')
    key = f'{profile}@{revision}'
    saved = conn.execute('SELECT id, config, revision, archived_at FROM profiles '
                         'WHERE id IN (?,?) ORDER BY id=? DESC LIMIT 1', (key, profile, key)).fetchone()
    if not saved or saved[2] != revision or saved[3] is not None:
        raise Refusal('unknown_profile_revision')
    config = json.loads(saved[1])
    if not isinstance(config, dict):
        raise Refusal('invalid_profile')
    network = proxytool.snapshot_network(config)
    minimum = jobrunner._saved_min_success(config)
    targets = config.get('targets')
    if saved[0] == key and targets and all(isinstance(t, dict) and 'id' in t and 'url' not in t for t in targets):
        # Service profiles store their rule's binary decision. The worker
        # materializes these targets using the default request profile.
        network = proxytool.profile_digest(proxytool.DEFAULT_REQUEST_PROFILE)
        minimum = 0.0
    policy = core.Policy(min_success=proxytool.policy_min_success(minimum), backfill_legacy_ttl=False,
                         strict=bool((config.get('reputation') or {}).get('strict')))
    return core.Scope(collection, profile, revision, network), policy


def _verdict(row, endpoint, scope, policy, now):
    if (row.get('endpoint_id', endpoint) != endpoint or type(row.get('profile_revision')) is not int
            or type(row.get('access_revision')) is not int):
        return 'inconclusive'
    decision = core.admit(row, scope, proxytool.PUBLIC_ACCESS, policy, now)
    if decision.time_state == core.TIME_EXPIRED:
        return 'expired'
    if decision.time_state != core.TIME_OK:
        return 'inconclusive'
    code = row.get('error_code') or row.get('error')
    if code:
        # A target outage, a local refusal or an unrecognized error is
        # insufficient evidence about the public endpoint.
        # Attribute only explicit, consistent row codes on fresh observations.
        # Neither an arbitrary timeout nor a lone HTTP status establishes an outage.
        if all(row.get(field) in (None, '', code) for field in ('error', 'error_code', 'code')):
            if code in ('TARGET_UNAVAILABLE', 'TARGET_OUTAGE'):
                return 'service_unavailable'
            if code in ('LOCAL_NETWORK_UNAVAILABLE', 'DEVICE_NETWORK_DOWN', 'DEVICE_DNS_FAILURE'):
                return 'local_network'
        if code not in (probes.UNREACHABLE, probes.CONNECT_TIMEOUT, probes.HANDSHAKE_TIMEOUT,
                        probes.HANDSHAKE_PROTOCOL):
            return 'inconclusive'
    elif core.reliability_fraction(row.get('min_target_reliability', row.get('reliability'))) is None:
        return 'inconclusive'
    if sourcedesk.classify_measurement(row, code)[0] == sourcedesk.OUTCOME_UNKNOWN:
        return 'inconclusive'
    if decision.admitted:
        return 'passed'
    if decision.reason_code in ('E_STATE_MEASUREMENT_FAILED', 'E_STATE_MIN_SUCCESS'):
        return 'failed'
    return 'inconclusive'


def _lookup(conn, addresses, scope, policy, now):
    known = set()
    verdicts = {}
    ids = [db.endpoint_id(address) for address in addresses]
    remaining_bytes = quality.BYTE_LIMIT
    access = proxytool.PUBLIC_ACCESS
    for start in range(0, len(ids), BATCH):
        batch = ids[start:start + BATCH]
        marks = ','.join('?' * len(batch))
        # Check payload size before decoding. The primary key of results
        # permits one row per endpoint in this scope.
        members = conn.execute(f"""
            SELECT e.canonical, length(CAST(r.payload AS BLOB))
            FROM membership m JOIN endpoints e ON e.id=m.endpoint_id
            LEFT JOIN results r ON r.endpoint_id=e.id AND r.profile_id=? AND r.profile_revision=?
                AND r.access_id=? AND r.access_revision=? AND r.profile=? AND r.proxy=e.canonical
            WHERE m.collection_id=? AND m.endpoint_id IN ({marks})""",
            (scope.profile_id, scope.profile_revision, access.access_id, access.access_revision,
             scope.profile_id, scope.collection_id, *batch))
        for proxy, size in members:
            if proxy in addresses:
                known.add(proxy)
                remaining_bytes -= size or 0
                if remaining_bytes < 0:
                    raise Refusal('measurement_limit')
        rows = proxytool._scoped_measurements(conn, scope.profile_id, scope, access, policy,
                                              frozen=addresses, compact=True, window=(marks, batch))
        for proxy, row, endpoint, _ in rows:
            verdicts[proxy] = _verdict(row, endpoint, scope, policy, now)
    return known, verdicts


def _summarize(addresses, known, verdicts, diagnostics=False):
    reasons = dict.fromkeys(INCONCLUSIVE, 0)
    counts = dict(known=0, passed=0, failed=0, expired=0, inconclusive=0)
    for address in addresses:
        if address in known:
            counts['known'] += 1
        outcome = verdicts.get(address)
        if outcome in ('service_unavailable', 'local_network', 'inconclusive'):
            reasons['other' if outcome == 'inconclusive' else outcome] += 1
            counts['inconclusive'] += 1
        elif outcome is not None:
            counts[outcome] += 1
    if diagnostics:
        counts['inconclusive_reasons'] = reasons
    measured = counts['passed'] + counts['failed']
    unknown = len(addresses) - measured
    return dict(counts, new=len(addresses) - counts['known'], unknown=unknown,
                no_result=unknown - counts['expired'] - counts['inconclusive'],
                pass_rate=round(counts['passed'] / measured, 4) if measured else None)


def _compare_report(sources, address_sets, union_addresses, known, verdicts, source_format, profile_revision,
                    diagnostics=False):
    passed_sets = [{address for address in addresses if verdicts.get(address) == 'passed'}
                   for addresses in address_sets]
    membership_count = {}
    for addresses in address_sets:
        for address in addresses:
            membership_count[address] = membership_count.get(address, 0) + 1
    inputs = []
    for index, (source, addresses, passed_addresses) in enumerate(zip(sources, address_sets, passed_sets), 1):
        exclusive_unique = sum(1 for address in addresses if membership_count[address] == 1)
        exclusive_passed = sum(1 for address in passed_addresses if membership_count[address] == 1)
        inputs.append(dict(
            input=index,
            **source,
            **_summarize(addresses, known, verdicts, diagnostics),
            exclusive_unique=exclusive_unique,
            exclusive_passed=exclusive_passed,
        ))
    union_source = dict(
        records=sum(source['records'] for source in sources),
        rejected_records=sum(source['rejected_records'] for source in sources),
        unique=len(union_addresses),
        duplicates=sum(source['unique'] + source['duplicates'] for source in sources) - len(union_addresses),
    )
    union_report = dict(**union_source, **_summarize(union_addresses, known, verdicts, diagnostics))
    overlap_matrix = [[len(left & right) for right in address_sets] for left in address_sets]
    passed_overlap_matrix = [[len(left & right) for right in passed_sets] for left in passed_sets]
    return dict(
        schema_version=1,
        mode='saved_results_compare',
        source_format=source_format,
        profile_revision=profile_revision,
        input_count=len(sources),
        inputs=inputs,
        union=union_report,
        overlap_matrix=overlap_matrix,
        passed_overlap_matrix=passed_overlap_matrix,
    )


def _no_duplicate_keys(pairs):
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise Refusal('invalid_baseline')
    return dict(pairs)


def _reject_constant(_):
    raise Refusal('invalid_baseline')


def _count(value):
    return type(value) is int and 0 <= value <= MAX_CANDIDATES


def _baseline(path, data, *, history=False):
    """Return a validated earlier report, or a fixed reason why its methodology is unknown.

    Nothing from the file is echoed except validated numbers.
    """
    if path.resolve().is_relative_to(data.resolve()):
        raise Refusal('baseline_inside_data')
    if not path.is_file():
        raise Refusal('regular_file_required')
    with path.open('rb') as handle:
        raw = handle.read(BASELINE_BYTES + 1)
    if len(raw) > BASELINE_BYTES:
        raise Refusal('invalid_baseline')
    try:
        report = json.loads(raw.decode('utf-8'), object_pairs_hook=_no_duplicate_keys,
                            parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise Refusal('invalid_baseline') from exc
    if not isinstance(report, dict):
        raise Refusal('invalid_baseline')
    if report.get('schema_version') != 1 or type(report.get('schema_version')) is not int:
        return 'baseline_schema_unknown'
    if report.get('mode') == 'saved_results_compare' and history:
        inputs, count = report.get('inputs'), report.get('input_count')
        if (type(count) is not int or not 2 <= count <= MAX_COMPARE_INPUTS + 1
                or not isinstance(inputs, list) or len(inputs) != count):
            raise Refusal('invalid_baseline')
        for index, item in enumerate(inputs, 1):
            _validate_counts(item, report)
            if type(item.get('input')) is not int or item['input'] != index:
                raise Refusal('invalid_baseline')
        union = report.get('union')
        _validate_counts(union, report)
        for key in ('unique', 'known', 'new', 'passed', 'failed', 'unknown', 'expired', 'inconclusive', 'no_result'):
            values = [item[key] for item in inputs]
            if not max(values) <= union[key] <= sum(values):
                raise Refusal('invalid_baseline')
        return report
    if report.get('mode') != 'saved_results':
        return 'baseline_mode_unknown'
    # Never carry forward nested history or commentary from untrusted input.
    extra = set(report) - set(METHOD_FIELDS) - set(COUNT_FIELDS) - {
        'pass_rate', 'baseline_comparison', 'history_comparison', 'inconclusive_reasons'}
    if extra:
        return 'baseline_fields_unrecognized'
    _validate_counts(report, report)
    return report


def _validate_counts(report, method):
    if not isinstance(report, dict):
        raise Refusal('invalid_baseline')
    counts = [report.get(name) for name in COUNT_FIELDS]
    rate = report.get('pass_rate')
    revision = method.get('profile_revision')
    if (not all(_count(value) for value in counts) or not isinstance(method.get('source_format'), str)
            or type(revision) is not int or not 1 <= revision <= 2**31 - 1 or 'pass_rate' not in report):
        raise Refusal('invalid_baseline')
    r = dict(zip(COUNT_FIELDS, counts))
    measured = r['passed'] + r['failed']
    expected = round(r['passed'] / measured, 4) if measured else None
    if (r['rejected_records'] > r['records'] or r['unique'] != r['known'] + r['new']
            or measured + r['expired'] + r['inconclusive'] > r['known']
            or r['unknown'] != r['unique'] - measured
            or r['unknown'] != r['no_result'] + r['expired'] + r['inconclusive']
            or not (rate is None or type(rate) is float) or rate != expected):
        raise Refusal('invalid_baseline')
    if 'inconclusive_reasons' in report:
        reasons = report['inconclusive_reasons']
        if (not isinstance(reasons, dict) or set(reasons) != set(INCONCLUSIVE)
                or not all(_count(v) for v in reasons.values()) or sum(reasons.values()) != r['inconclusive']):
            raise Refusal('invalid_baseline')


def _coverage(report):
    """Share of unique endpoints with a measured pass or failure."""
    if not report['unique']:
        return None
    return round((report['passed'] + report['failed']) / report['unique'], 4)


def _pair(before, after):
    change = None if before is None or after is None else round(after - before, 4)
    return dict(baseline=before, current=after, change=change)


def _delta(baseline, current):
    """Compare aggregate counts only under the same recorded methodology."""
    # Reports deliberately omit collection, profile and list identity, so
    # those cannot be confirmed here. The caller chooses the baseline file.
    result = dict(status='unknown', reasons=[], scope_verified=False, count_changes=None,
                  coverage=None, pass_rate=None)
    if isinstance(baseline, str):
        return dict(result, reasons=[baseline])
    reasons = [f'{name}_differs' for name in ('source_format', 'profile_revision')
               if baseline[name] != current[name]]
    if reasons:
        return dict(result, status='not_comparable', reasons=reasons)
    return dict(result, status='comparable',
                count_changes={name: current[name] - baseline[name] for name in CHANGE_FIELDS},
                coverage=_pair(_coverage(baseline), _coverage(current)),
                pass_rate=_pair(baseline['pass_rate'], current['pass_rate']))


def _history_series(rows):
    # Signed changes reconcile exactly: passes = unique - failed - expired
    # - no_result - inconclusive. The records cannot identify individual moves.
    changes = []
    for before, after in zip(rows, rows[1:]):
        causes = None
        if 'inconclusive_reasons' in before and 'inconclusive_reasons' in after:
            causes = {key: after['inconclusive_reasons'][key] - before['inconclusive_reasons'][key]
                      for key in INCONCLUSIVE}
        changes.append(dict(count_changes={k: after[k] - before[k] for k in CHANGE_FIELDS},
                            coverage_change=_pair(_coverage(before), _coverage(after))['change'],
                            pass_rate_change=_pair(before['pass_rate'], after['pass_rate'])['change'],
                            inconclusive_changes=causes))
    delta = changes[-1]['count_changes']
    causes = changes[-1]['inconclusive_changes']
    signals = []
    first, last = rows[-2], rows[-1]
    sentences = [tr(f"Подтверждено адресов {first['passed']} → {last['passed']} ({delta['passed']:+d}).",
                    f"Passing addresses {first['passed']} → {last['passed']} ({delta['passed']:+d}).")]
    if delta['passed'] < 0:
        if delta['unique'] < 0:
            signals.append('smaller_list')
            sentences.append(tr(f"Уникальных адресов стало меньше на {-delta['unique']}.",
                                f"The list has {-delta['unique']} fewer unique addresses."))
        if first['unique'] and last['unique'] and first['known'] * last['unique'] > last['known'] * first['unique']:
            signals.append('lower_known_share')
            sentences.append(tr('Доля адресов из коллекции снизилась.', 'Collection membership covers a smaller share.'))
        factors = [
            ('more_failures', delta['failed'], 'Не прошли проверку', 'Failed checks'),
            ('more_expired', delta['expired'], 'Срок проверки истёк', 'Expired checks'),
            ('more_unmeasured', delta['no_result'], 'Нет результата', 'No result'),
        ]
        if causes is None:
            factors.append(('inconclusive_without_breakdown', delta['inconclusive'],
                            'Нет вывода, разбивка причин недоступна', 'Inconclusive without a breakdown'))
        else:
            factors.extend([
                ('more_service_unavailable', causes['service_unavailable'],
                 'Записана недоступность сервиса', 'Service unavailable recorded'),
                ('more_local_network', causes['local_network'],
                 'Записан сбой локальной сети или DNS', 'Local network or DNS failure recorded'),
                ('more_other', causes['other'], 'Иные неопределённые результаты', 'Other inconclusive results'),
            ])
        for label, amount, ru, en in factors:
            if amount > 0:
                signals.append(label)
                sentences.append(f'{tr(ru, en)} (+{amount}).')
    if first['pass_rate'] is None or last['pass_rate'] is None:
        signals.append('insufficient_measurements')
        sentences.append(tr('Недостаточно проверок для сравнения долей успеха.',
                            'Insufficient measurements to compare pass rates.'))
    return dict(passed=[row['passed'] for row in rows], changes=changes,
                latest_passed_change=delta['passed'], signals=signals, summary=' '.join(sentences))


def _history(reports):
    current = reports[-1]
    result = dict(snapshot_count=len(reports), order='supplied_oldest_first', scope_verified=False,
                  status='unknown', reasons=[], inputs=[])
    invalid = [item for item in reports if isinstance(item, str)]
    if invalid:
        return dict(result, reasons=sorted(set(invalid)))
    differences = [key + '_differs' for key in ('mode', 'source_format', 'profile_revision', 'input_count')
                   if any(item.get(key) != current.get(key) for item in reports[:-1])]
    if differences:
        return dict(result, status='not_comparable', reasons=differences)
    result.update(status='comparable', explanation=tr(
        'Изменения рассчитаны по порядку файлов. Признаки описывают последний переход. '
        'По сводкам нельзя установить причину потери конкретных адресов или подтвердить совпадение источников.',
        'Changes follow file order. Signals describe the latest interval. Aggregates cannot identify '
        'the cause of individual losses or verify that source identities match.'))
    if current['mode'] == 'saved_results':
        result['inputs'] = [dict(input=1, **_history_series(reports))]
    else:
        result['inputs'] = [dict(input=i + 1, **_history_series([item['inputs'][i] for item in reports]))
                            for i in range(current['input_count'])]
        result['union'] = _history_series([item['union'] for item in reports])
    return result


@contextmanager
def _saved_snapshot(data):
    """Read one closed current-schema database without creating locks or SQLite sidecars."""
    before = orphans._snapshot(data)
    with ExitStack() as stack:
        orphans._guard_existing_locks(data, stack)
        uri = (data / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1'
        conn = stack.enter_context(closing(sqlite3.connect(uri, uri=True, timeout=0)))
        conn.execute('PRAGMA query_only=ON')
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA temp_store=MEMORY')
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4 * 1024 * 1024)
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise Refusal('unsupported_database')
        yield conn
        if orphans._snapshot(data) != before:
            raise Refusal('database_changed')


def assess(args):
    compare_inputs = list(getattr(args, 'compare_input', None) or [])
    history = getattr(args, 'history', None) or []
    diagnostics = bool(history or getattr(args, 'diagnostics', False))
    if len(history) > MAX_HISTORY:
        raise Refusal('too_many_snapshots')
    if (compare_inputs or history) and getattr(args, 'baseline', None) is not None:
        raise Refusal('baseline_incompatible')
    if len(compare_inputs) > MAX_COMPARE_INPUTS:
        raise Refusal('too_many_inputs')
    data = _local(args.data)
    if not data.is_dir():
        raise Refusal('local_data_required')
    if not (1 <= args.profile_revision <= 2**31 - 1 and 0 < len(args.collection) <= 256
            and 0 < len(args.profile) <= 256 and '@' not in args.profile):
        raise Refusal('invalid_scope')
    paths = [_local(value) for value in (args.input, *compare_inputs)]
    sources, address_sets = zip(*_read_inputs(paths, args.source_format))
    addresses = set().union(*address_sets) if compare_inputs else address_sets[0]
    baseline = None if getattr(args, 'baseline', None) is None else _baseline(_local(args.baseline), data)
    previous = [_baseline(_local(name), data, history=True) for name in history]
    with _saved_snapshot(data) as conn:
        scope, policy = _scope(conn, args.collection, args.profile, args.profile_revision)
        known, verdicts = _lookup(conn, addresses, scope, policy, time.time())
    if compare_inputs:
        report = _compare_report(sources, address_sets, addresses, known, verdicts,
                                 args.source_format, args.profile_revision, diagnostics)
    else:
        counts = _summarize(addresses, known, verdicts, diagnostics)
        report = dict(schema_version=1, mode='saved_results', source_format=args.source_format,
                      profile_revision=args.profile_revision, **sources[0], **counts)
    if previous:
        report['history_comparison'] = _history([*previous, report])
    if baseline is not None:
        report['baseline_comparison'] = _delta(baseline, report)
    return report


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.source_assessment', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, help='closed local Workbench data directory')
    parser.add_argument('--input', required=True, help='one local UTF-8 source file')
    parser.add_argument('--compare-input', action='append', default=[], metavar='FILE',
                        help='additional local UTF-8 source file to compare (up to 4)')
    parser.add_argument('--source-format', choices=source_catalog.USER_SOURCE_FORMATS, default='line')
    parser.add_argument('--collection', required=True, help='collection ID')
    parser.add_argument('--profile', required=True, help='profile ID without a revision suffix')
    parser.add_argument('--profile-revision', type=int, default=1)
    parser.add_argument('--baseline', help='earlier report of this command for the same list, optional')
    parser.add_argument('--diagnostics', action='store_true',
                        help='break down fresh inconclusive results by recorded service and local network errors')
    parser.add_argument('--history', action='append', metavar='FILE', default=[],
                        help='previous aggregate report, oldest first (up to 6, implies --diagnostics)')
    parser.add_argument('--output', help='new report file outside the data directory, default stdout')
    try:
        args = parser.parse_args(argv)
        report = assess(args)
        text = json.dumps(report, sort_keys=True, separators=(',', ':')) + '\n'
        if args.output is None:
            sys.stdout.write(text)
        else:
            path = _local(args.output)
            if path.resolve().is_relative_to(_local(args.data).resolve()):
                raise Refusal('output_inside_data')
            write_new_file(path, text)
        return 0
    except Refusal as exc:
        code = str(exc)
    except orphans.ReportError:
        code = 'closed_database_required'
    except FileExistsError:
        code = 'output_exists'
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError, AttributeError,
            jobs.Validation):
        code = 'cannot_assess'
    print(json.dumps({'error': code}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
