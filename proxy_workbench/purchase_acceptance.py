"""Anonymous opt-in acceptance summary for a purchased proxy batch.

Pure, offline, read-only and deterministic evaluation over a built
``purchase-history/1`` report (and optional non-sensitive timing metadata).
Separates sufficient, disputed, stale, missing and order-mismatch findings per
access and per check type without treating entry IPs, local lists, target
errors or unknown reputation as proof of exit behaviour or provider fault.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timezone

from . import exit_country, personal_history as history


SCHEMA = 'purchase-acceptance/1'
DEFAULT_STALE_HOURS = 24
MAX_STALE_HOURS = 366 * 24
DEFAULT_STALE_SECONDS = DEFAULT_STALE_HOURS * 3600
STATUSES = ('sufficient', 'disputed', 'stale', 'missing', 'order_mismatch')
CHECK_TYPES = ('availability', 'country', 'network_type', 'public_overlap', 'blacklist_overlap')
LIMITATIONS = (
    'entry_ip_not_exit_proof',
    'local_sources_not_fault_proof',
    'site_errors_not_fault_proof',
    'unknown_reputation_not_fault_proof',
    'no_automatic_claims_or_checks',
)
_ENTRY_LOCAL_CHECKS = frozenset({'network_type', 'public_overlap', 'blacklist_overlap'})


class AcceptanceError(ValueError):
    """Fixed error code only; never echoes inputs or secrets."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _dedup(reasons):
    return list(dict.fromkeys(reasons))


def item_detail(access, conditions):
    """Keep the chronology lost by the historical counters, without saving any addresses."""
    first = max(conditions['checks_from'], access['added'])
    end = conditions['checks_until']
    expected = conditions.get('country')
    passes, failures, inconclusive = set(), set(), set()
    matches, mismatches = set(), set()
    countries, country_conflicts = {}, set()
    for event in access['events']:
        if not first <= event.at <= end:
            continue
        if event.status == 'passed':
            passes.add(event.at)
            if expected and event.country is not None and event.origin.startswith('https://'):
                (matches if event.country == expected else mismatches).add(event.at)
                if countries.setdefault(event.at, event.country) != event.country:
                    country_conflicts.add(event.at)
        elif event.status in history.PROXY_FAILURES:
            failures.add(event.at)
        else:
            inconclusive.add(event.at)
    rotated = access['rotated']
    undated = access['revision'] > 1 and (rotated is None or rotated < access['added']
                                          or any(t < rotated for t in passes | failures))
    return dict(
        conflicts=passes & failures,
        last_inconclusive_at=max(inconclusive, default=None),
        country_times=(matches, mismatches, country_conflicts),
        rotation_undated=undated,
    )


def _fallback_detail(item):
    # A standalone report does not associate each country with a timestamp.
    # The latest successful check may have had no country at all.
    last_passed = item['last_passed_at']
    failures = item['access_failure_at']
    last_check = item['last_check_at']
    unknown_order = False
    last_inconclusive = None
    if item['site_failures'] or item['unknown']:
        if last_check != last_passed and last_check not in failures:
            last_inconclusive = last_check
        else:
            # Unless the only inconclusive observation must have been first,
            # it could coincide with the final success or access failure.
            first = item['first_check_at']
            unknown_order = not (item['site_failures'] + item['unknown'] == 1 and item['passed'] <= 1
                                 and first != last_passed and first not in failures)
    conflicts = {last_passed} if last_passed in failures else set()
    if 'timeline' in item:
        # Earlier tied observations can only weaken this assessment. The
        # anonymous timeline cannot establish country or credential history.
        conflicts.update(set(failures).intersection(
            event['at'] for event in item['timeline'] if event['status'] == 'passed'))
    return dict(
        conflicts=conflicts,
        inconclusive_timing_unknown=unknown_order,
        last_inconclusive_at=last_inconclusive,
        country_times=None,
        rotation_undated=item['rotated'],
    )


def _check_entry(status, *, scope, proves_exit, local_source_only, proof_of_fault, needs_recheck, reasons):
    return dict(
        status=status,
        scope=scope,
        proves_exit=proves_exit,
        local_source_only=local_source_only,
        proof_of_fault=proof_of_fault,
        needs_recheck=needs_recheck,
        reasons=_dedup(reasons),
    )


def _evaluate_availability(item, detail, *, stale_before, window_stale):
    verdict = item['verdict']
    last_passed = item['last_passed_at']
    failures = item['access_failure_at']
    last = max((t for t in [last_passed, *failures] if t is not None), default=None)
    stale = last is not None and last < stale_before
    conflicting = any(t >= stale_before for t in detail['conflicts'])
    inconclusive = detail['last_inconclusive_at']
    trailing = last is not None and inconclusive is not None and inconclusive >= last
    flags = []
    if item['truncated']:
        flags.append('history_truncated')
    if item['rotated']:
        flags.append('credentials_rotated')

    def availability(status, reasons, *, recheck=True):
        return _check_entry(
            status, scope='saved_checks', proves_exit=False, local_source_only=False,
            proof_of_fault=status == 'order_mismatch', needs_recheck=recheck, reasons=reasons,
        )

    def inconclusive_reasons():
        reasons = []
        if item['site_failures']:
            reasons.append('site_failures_present')
        if item['unknown']:
            reasons.append('inconclusive_outcomes')
        return reasons

    if not item['observations']:
        return availability('missing', ['no_checks_in_window', *flags])
    if last is None:
        reasons = ['site_failures_only'] if not item['unknown'] else inconclusive_reasons()
        reasons.append('no_conclusive_checks')
        if item['last_check_at'] < stale_before:
            reasons.append('checks_stale')
        return availability('disputed', reasons + flags)
    if verdict in ('unconfirmed', 'intermittent'):
        reasons = (['single_access_failure', *inconclusive_reasons()] if verdict == 'unconfirmed'
                   else ['intermittent_access_failures'])
        if conflicting:
            reasons.append('conflicting_same_instant')
        if stale:
            reasons.append('checks_stale')
        return availability('disputed', reasons + flags)
    if stale:
        reasons = ['checks_stale']
        if verdict == 'fault_confirmed':
            reasons.append('stale_fault_requires_recheck')
        if window_stale:
            reasons.append('check_window_stale')
        return availability('stale', reasons + flags)
    if detail['rotation_undated']:
        return availability('disputed', ['credentials_rotation_undated'] +
                            (['history_truncated'] if item['truncated'] else []))
    if conflicting:
        return availability('disputed', ['conflicting_same_instant', *flags])
    if detail.get('inconclusive_timing_unknown'):
        return availability('disputed', ['inconclusive_timing_unknown', *inconclusive_reasons(), *flags])
    if trailing:
        reason = ('trailing_inconclusive_after_failures' if verdict == 'fault_confirmed'
                  else 'trailing_inconclusive_after_success')
        return availability('disputed', [reason, *inconclusive_reasons(), *flags])
    if verdict == 'fault_confirmed':
        # The base verdict counts all attempts in the historical window.
        # Confirmation here needs two distinct recent times after the last pass.
        trailing_times = {t for t in failures if last_passed is None or t > last_passed}
        if len(trailing_times) < 2:
            return availability('disputed', ['same_instant_failures', *flags])
        if sum(t >= stale_before for t in trailing_times) < 2:
            return availability('disputed', ['single_recent_access_failure', 'checks_stale', *flags])
        if flags:
            return availability('disputed', flags)
        return availability('order_mismatch', ['access_fault_confirmed'], recheck=False)
    if flags:
        return availability('disputed', flags, recheck=False)
    return availability('sufficient', [], recheck=False)


def _evaluate_country(item, detail, availability, *, stale_before):
    counts = item['country']
    matched, mismatched, unrecorded = (counts[k] for k in ('matched', 'mismatched', 'unrecorded'))

    def country(status, reasons, *, recheck=True):
        return _check_entry(
            status, scope='saved_https_exit_country', proves_exit=status in ('sufficient', 'order_mismatch'),
            local_source_only=False, proof_of_fault=False, needs_recheck=recheck, reasons=reasons,
        )

    evidence = item.get('country_evidence')
    if evidence:
        conflict = evidence['last_conflict_at']
        if conflict is not None and conflict >= stale_before:
            return country('disputed', ['exit_country_conflict'])
        if evidence['status'] in ('missing', 'error'):
            return country('missing', ['exit_country_unrecorded'])
    if not matched and not mismatched:
        if unrecorded:
            return country('missing', ['exit_country_unrecorded'])
        return country('missing', ['no_passed_checks_for_country'], recheck=not availability['proof_of_fault'])
    partial = ['country_partially_unrecorded'] if unrecorded else []
    if detail['rotation_undated']:
        return country('disputed', ['credentials_rotation_undated', *partial])
    if detail['country_times'] is not None:
        matches, mismatches, conflicts = detail['country_times']
        recent_matches = {t for t in matches if t >= stale_before}
        recent_mismatches = {t for t in mismatches if t >= stale_before}
        if any(t >= stale_before for t in conflicts):
            return country('disputed', ['conflicting_same_instant', *partial])
        matched, mismatched = bool(recent_matches), bool(recent_mismatches)
    elif item['last_passed_at'] < stale_before:
        matched = mismatched = False
    elif (item['first_check_at'] < stale_before and (unrecorded or (matched and mismatched))):
        # The window straddles the cutoff. The report cannot identify which
        # of several different observations was actually recent.
        return country('disputed', ['country_timing_unknown', *partial])
    elif matched and mismatched:
        if item['first_check_at'] == item['last_check_at']:
            return country('disputed', ['conflicting_same_instant', *partial])
        if item['observations'] != 2:
            return country('disputed', ['country_timing_unknown', *partial])
    if not matched and not mismatched:
        return country('stale', ['country_checks_stale', *partial])
    if mismatched:
        reason = 'exit_country_mixed_mismatch' if matched else 'exit_country_mismatch'
        return country('order_mismatch', [reason, *partial], recheck=bool(matched))
    return country('sufficient', partial, recheck=False)


def _evaluate_network_type(item, net_section):
    match = item['network_match']
    cross = item.get('network_crosscheck')
    net_state = net_section['state']
    if match == 'mismatched':
        reasons = ['entry_network_type_mismatch', 'entry_ip_not_exit', 'local_source_only']
        if cross == 'disputed':
            reasons.append('network_crosscheck_disputed')
        return _check_entry(
            'disputed', scope='entry_ip_local', proves_exit=False, local_source_only=True,
            proof_of_fault=False, needs_recheck=False, reasons=reasons,
        )
    if match == 'matched':
        if cross == 'disputed':
            return _check_entry(
                'disputed', scope='entry_ip_local', proves_exit=False, local_source_only=True,
                proof_of_fault=False, needs_recheck=False,
                reasons=['network_crosscheck_disputed', 'entry_ip_not_exit', 'local_source_only'],
            )
        reasons = ['network_crosscheck_uncorroborated'] if cross is not None and cross != 'agreed' else []
        return _check_entry(
            'sufficient', scope='entry_ip_local', proves_exit=False, local_source_only=True,
            proof_of_fault=False, needs_recheck=False, reasons=reasons,
        )
    base = (
        'network_facts_disabled' if net_state == 'disabled'
        else 'network_facts_error' if net_state == 'error'
        else 'entry_network_type_unknown'
    )
    return _check_entry(
        'missing', scope='entry_ip_local', proves_exit=False, local_source_only=True,
        proof_of_fault=False, needs_recheck=False, reasons=[base, 'entry_ip_not_exit', 'local_source_only'],
    )


def _evaluate_public_overlap(item, pub_section):
    val = item['public_overlap']
    pub_state = pub_section['state']
    if val == 'matched':
        return _check_entry(
            'disputed', scope='entry_endpoint_local', proves_exit=False, local_source_only=True,
            proof_of_fault=False, needs_recheck=False,
            reasons=['local_public_overlap_matched', 'entry_ip_not_exit', 'local_source_only'],
        )
    if val == 'not_listed':
        return _check_entry(
            'sufficient', scope='entry_endpoint_local', proves_exit=False, local_source_only=True,
            proof_of_fault=False, needs_recheck=False, reasons=[],
        )
    base = 'public_collection_unavailable' if pub_state != 'ready' else 'endpoint_unavailable'
    return _check_entry(
        'missing', scope='entry_endpoint_local', proves_exit=False, local_source_only=True,
        proof_of_fault=False, needs_recheck=False, reasons=[base, 'entry_ip_not_exit', 'local_source_only'],
    )


def _evaluate_blacklist_overlap(item, deny_section):
    val = item['blacklist_overlap']
    list_state = deny_section['state']
    if val == 'matched':
        return _check_entry(
            'disputed', scope='local_entry_ip_cidr', proves_exit=False, local_source_only=True,
            proof_of_fault=False, needs_recheck=False,
            reasons=['local_denylist_entry_ip_matched', 'entry_ip_not_exit', 'local_source_only',
                     'exit_reputation_unknown'],
        )
    if val == 'not_listed':
        return _check_entry(
            'sufficient', scope='local_entry_ip_cidr', proves_exit=False, local_source_only=True,
            proof_of_fault=False, needs_recheck=False, reasons=[],
        )
    if val == 'unknown_ip':
        return _check_entry(
            'missing', scope='local_entry_ip_cidr', proves_exit=False, local_source_only=True,
            proof_of_fault=False, needs_recheck=False,
            reasons=['entry_ip_not_literal', 'entry_ip_not_exit', 'local_source_only', 'exit_reputation_unknown'],
        )
    if val == 'no_data':
        base = 'local_denylist_empty' if list_state == 'empty' else 'local_denylist_missing'
        return _check_entry(
            'missing', scope='local_entry_ip_cidr', proves_exit=False, local_source_only=True,
            proof_of_fault=False, needs_recheck=False,
            reasons=[base, 'entry_ip_not_exit', 'local_source_only', 'exit_reputation_unknown'],
        )
    base = 'local_denylist_corrupt' if list_state == 'corrupt' else 'endpoint_incomplete'
    return _check_entry(
        'disputed', scope='local_entry_ip_cidr', proves_exit=False, local_source_only=True,
        proof_of_fault=False, needs_recheck=False,
        reasons=[base, 'entry_ip_not_exit', 'local_source_only', 'exit_reputation_unknown'],
    )


def _combined_status(checks, item):
    statuses = [entry['status'] for entry in checks.values()]
    if 'order_mismatch' in statuses:
        return 'order_mismatch'
    avail_status = checks['availability']['status']
    country_missing = 'country' in checks and checks['country']['status'] == 'missing' and item['passed'] > 0
    if avail_status == 'missing' or country_missing or (avail_status == 'sufficient' and 'missing' in statuses):
        return 'missing'
    if 'disputed' in statuses:
        return 'disputed'
    if 'stale' in statuses:
        return 'stale'
    return 'sufficient'


def _refund_window(refund):
    if refund is None:
        return dict(state='no_deadline', deadline=None, deadline_at=None, remaining_seconds=None, passed=None)
    if refund['passed']:
        return dict(
            state='passed', deadline=refund['deadline'], deadline_at=refund['deadline_at'],
            remaining_seconds=0, passed=True,
        )
    if refund['remaining_seconds'] == 0:
        return dict(
            state='at_deadline', deadline=refund['deadline'], deadline_at=refund['deadline_at'],
            remaining_seconds=0, passed=False,
        )
    return dict(
        state='open', deadline=refund['deadline'], deadline_at=refund['deadline_at'],
        remaining_seconds=refund['remaining_seconds'], passed=False,
    )


def _traffic_limit(traffic):
    limit_bytes = traffic['limit_bytes']
    total_bytes = traffic['total_bytes']
    exceeded = traffic['exceeded']
    lower_bound = traffic['lower_bound']
    if limit_bytes is None:
        state = 'not_set'
        remaining = None
        upper_bound = None
    elif exceeded is True:
        state = 'exceeded'
        remaining = 0
        upper_bound = 0
    elif total_bytes >= limit_bytes:
        state = 'exhausted'
        remaining = 0
        upper_bound = 0
    elif exceeded is None:
        state = 'uncertain_lower_bound'
        remaining = None
        upper_bound = limit_bytes - total_bytes
    else:
        state = 'within_limit'
        remaining = limit_bytes - total_bytes
        upper_bound = remaining
    return dict(
        state=state,
        limit_bytes=limit_bytes,
        total_bytes=total_bytes,
        remaining_bytes=remaining,
        observed_remaining_upper_bound_bytes=upper_bound,
        exceeded=exceeded,
        lower_bound=lower_bound,
    )


def _validate_timeline(item):
    """Check the optional projection against the counters, preserving tied observations."""
    from .purchase_history import _verdict

    events = item['timeline']
    if not isinstance(events, list) or len(events) != item['observations']:
        raise AcceptanceError('invalid_report')
    statuses = Counter()
    failures, passes, conclusive = [], [], []
    previous = item['first_check_at']
    for event in events:
        if (not isinstance(event, Mapping) or event.keys() != {'at', 'status'}
                or not history._number(event['at']) or event['at'] < previous
                or type(event['status']) is not str or event['status'] not in history.STATUSES):
            raise AcceptanceError('invalid_report')
        previous, status = event['at'], event['status']
        statuses[status] += 1
        if status == 'passed' or status in history.PROXY_FAILURES:
            conclusive.append(status == 'passed')
            (passes if status == 'passed' else failures).append(previous)
    if ((events and events[0]['at'] != item['first_check_at']) or previous != item['last_check_at']
            or (passes[-1] if passes else None) != item['last_passed_at']
            or failures != item['access_failure_at'] or statuses != item['statuses']):
        raise AcceptanceError('invalid_report')
    verdict, trailing = _verdict(conclusive)
    since = failures[-trailing] if verdict == 'fault_confirmed' else None
    if ((verdict is not None and verdict != item['verdict']) or 'failing_since' not in item
            or item['failing_since'] != since or (since is not None and not history._number(item['failing_since']))):
        raise AcceptanceError('invalid_report')
    evidence = item.get('country_evidence')
    if evidence and evidence.get('last_conflict_at') is not None and evidence['last_conflict_at'] not in passes:
        raise AcceptanceError('invalid_report')


def _validate_item(item, index, conditions):
    """Reject impossible counters or dates before attributing an access fault."""
    if (not isinstance(item, Mapping) or type(item.get('item')) is not int or item['item'] != index
            or not history._number(item.get('added_at'))
            or type(item.get('rotated')) is not bool or type(item.get('truncated')) is not bool
            or not isinstance(item.get('access_failure_at'), list)):
        raise AcceptanceError('invalid_report')
    fields = ('observations', 'passed', 'access_failures', 'site_failures', 'unknown')
    if any(type(item.get(k)) is not int or not 0 <= item[k] <= history.MAX_HISTORY for k in fields):
        raise AcceptanceError('invalid_report')
    count, passed, failures, site, unknown = (item[k] for k in fields)
    failure_times = item['access_failure_at']
    if (count != passed + failures + site + unknown or len(failure_times) != failures
            or not {'last_passed_at', 'first_check_at', 'last_check_at'} <= item.keys()):
        raise AcceptanceError('invalid_report')
    first, last, success = item['first_check_at'], item['last_check_at'], item['last_passed_at']
    if count:
        if (not history._number(first) or not history._number(last)
                or not max(item['added_at'], conditions['checks_from']) <= first <= last <= conditions['checks_until']
                or any(not history._number(t) or not first <= t <= last for t in failure_times)):
            raise AcceptanceError('invalid_report')
    elif first is not None or last is not None:
        raise AcceptanceError('invalid_report')
    if ((passed and (not history._number(success) or not first <= success <= last))
            or (not passed and success is not None)):
        raise AcceptanceError('invalid_report')
    statuses = item.get('statuses')
    if (not isinstance(statuses, Mapping)
            or any(k not in history.STATUSES or type(n) is not int or n <= 0 for k, n in statuses.items())
            or sum(statuses.values()) != count or statuses.get('passed', 0) != passed
            or sum(statuses.get(k, 0) for k in history.PROXY_FAILURES) != failures
            or sum(statuses.get(k, 0) for k in history.SITE_FAILURES) != site):
        raise AcceptanceError('invalid_report')
    if not failures and not passed:
        allowed = ('not_attributable',) if count else ('unchecked',)
    elif not failures:
        allowed = ('working',)
    elif not passed:
        allowed = ('fault_confirmed',) if failures >= 2 else ('unconfirmed',)
    else:
        allowed = ('intermittent', 'fault_confirmed') if failures >= 2 else ('intermittent',)
    if item.get('verdict') not in allowed:
        raise AcceptanceError('invalid_report')
    evidence = item.get('country_evidence')
    if evidence is not None:
        if not isinstance(evidence, Mapping):
            raise AcceptanceError('invalid_report')
        try:
            latest = exit_country.Evidence.parse([evidence.get(k) for k in exit_country.Evidence._fields])
        except ValueError:
            raise AcceptanceError('invalid_report') from None
        counts = evidence.get('counts')
        conflict = evidence.get('last_conflict_at')
        if (not isinstance(counts, Mapping)
                or any(type(counts.get(k)) is not int or counts[k] < 0 for k in exit_country.STATES)
                or not counts[latest.status] or sum(counts[k] for k in exit_country.STATES) > passed
                or bool(counts['conflict']) != (conflict is not None)
                or (conflict is not None and (not history._number(conflict) or not first <= conflict <= success))):
            raise AcceptanceError('invalid_report')
    if conditions.get('country') is not None:
        country = item.get('country')
        keys = ('matched', 'mismatched', 'unrecorded')
        if (not isinstance(country, Mapping) or any(type(country.get(k)) is not int or country[k] < 0 for k in keys)
                or sum(country[k] for k in keys) != passed):
            raise AcceptanceError('invalid_report')
        if evidence is not None:
            unrecorded = counts['conflict'] + counts['missing'] + counts['error']
            if (unrecorded > country['unrecorded']
                    or counts['single'] + counts['confirmed'] > passed - country['unrecorded']
                    or (latest.country == conditions['country'] and not country['matched'])
                    or (latest.country and latest.country != conditions['country'] and not country['mismatched'])):
                raise AcceptanceError('invalid_report')

    if ('timeline' in item) != ('include_timeline' in conditions):
        raise AcceptanceError('invalid_report')
    if 'timeline' in item:
        _validate_timeline(item)


def exit_quality_cutoff(conditions, now):
    """Freshness of labels in the original report, independent of later reevaluation."""
    hours = conditions.get('acceptance_stale_hours', DEFAULT_STALE_HOURS)
    if type(hours) is not int or not 1 <= hours <= MAX_STALE_HOURS:
        raise AcceptanceError('invalid_interval')
    return now - hours * 3600


def _validate_exit_quality(item, cutoff):
    labels = item['exit_quality']
    if (not isinstance(labels, Mapping) or labels.keys() != {'network', 'denylist', 'at'}
            or not history._number(labels['at']) or labels['at'] < cutoff
            or labels['at'] != item['last_passed_at'] or labels['at'] != item['last_check_at']
            or labels['at'] in item['access_failure_at'] or item.get('country_evidence') is None
            or (item['observations'] > 1 and item['first_check_at'] == labels['at'])):
        raise AcceptanceError('invalid_report')
    timeline = item.get('timeline')
    if timeline and (timeline[-1]['status'] != 'passed'
                     or (len(timeline) > 1 and timeline[-2]['at'] == labels['at'])):
        raise AcceptanceError('invalid_report')
    try:
        history.ExitQuality.parse((labels['network'], labels['denylist']))
    except ValueError:
        raise AcceptanceError('invalid_report') from None


def _validate_report(report, item_details):
    if (not isinstance(report, Mapping) or report.get('schema') != 'purchase-history/1'
            or not history._number(report.get('generated_at'))
            or not isinstance(report.get('conditions'), Mapping)
            or not isinstance(report.get('traffic'), Mapping)
            or not isinstance(report.get('items'), list)):
        raise AcceptanceError('invalid_report')
    conditions = report['conditions']
    now = report['generated_at']
    if 'include_timeline' in conditions and conditions['include_timeline'] is not True:
        raise AcceptanceError('invalid_report')
    if (not history._number(conditions.get('checks_from')) or not history._number(conditions.get('checks_until'))
            or not conditions['checks_from'] < conditions['checks_until'] <= now):
        raise AcceptanceError('invalid_report')
    deadline = conditions.get('refund_until')
    refund = report.get('refund')
    if deadline is None:
        if refund is not None:
            raise AcceptanceError('invalid_report')
    elif (not history._number(deadline) or not isinstance(refund, Mapping)
          or refund.get('deadline_at') != deadline or refund.get('passed') is not (now > deadline)
          or refund.get('remaining_seconds') != max(0, deadline - now)
          or refund.get('deadline') != datetime.fromtimestamp(deadline, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')):
        raise AcceptanceError('invalid_report')
    traffic = report['traffic']
    limit = traffic.get('limit_bytes')
    if (type(traffic.get('total_bytes')) is not int or traffic['total_bytes'] < 0
            or type(traffic.get('lower_bound')) is not bool or 'limit_bytes' not in traffic
            or (limit is not None and (type(limit) is not int or limit <= 0))):
        raise AcceptanceError('invalid_report')
    expected = None if limit is None or (traffic['lower_bound'] and traffic['total_bytes'] <= limit) else (
        traffic['total_bytes'] > limit)
    if 'exceeded' not in traffic or traffic['exceeded'] is not expected:
        raise AcceptanceError('invalid_report')
    items = report['items']
    if item_details is not None and (not isinstance(item_details, (tuple, list)) or len(item_details) != len(items)):
        raise AcceptanceError('invalid_report')
    for index, item in enumerate(items, 1):
        _validate_item(item, index, conditions)
        if 'exit_quality' in item:
            _validate_exit_quality(item, exit_quality_cutoff(conditions, now))
    for check, section, field in (('network_type', 'network', 'network_match'),
                                  ('public_overlap', 'public_overlap', 'public_overlap'),
                                  ('blacklist_overlap', 'blacklist_overlap', 'blacklist_overlap')):
        if conditions.get(check) and (not isinstance(report.get(section), Mapping)
                                      or 'state' not in report[section] or any(field not in item for item in items)):
            raise AcceptanceError('invalid_report')


def evaluate(report, *, stale_after_seconds=None, item_details=None):
    """Evaluate at generated_at, using the report freshness setting unless explicitly overridden."""
    _validate_report(report, item_details)
    conditions = report['conditions']
    if stale_after_seconds is None:
        hours = conditions.get('acceptance_stale_hours', DEFAULT_STALE_HOURS)
        if type(hours) is not int or not 1 <= hours <= MAX_STALE_HOURS:
            raise AcceptanceError('invalid_interval')
        stale_after_seconds = hours * 3600
    if type(stale_after_seconds) is not int or not 1 <= stale_after_seconds <= MAX_STALE_HOURS * 3600:
        raise AcceptanceError('invalid_interval')
    now = report['generated_at']
    stale_before = max(0, now - stale_after_seconds)
    window_stale = conditions['checks_until'] < stale_before

    active_checks = ['availability']
    has_country = conditions.get('country') is not None
    has_network = bool(conditions.get('network_type'))
    has_public = conditions.get('public_overlap') is True
    has_blacklist = conditions.get('blacklist_overlap') is True
    if has_country:
        active_checks.append('country')
    if has_network:
        active_checks.append('network_type')
    if has_public:
        active_checks.append('public_overlap')
    if has_blacklist:
        active_checks.append('blacklist_overlap')

    items = report['items']
    details = item_details if item_details is not None else [_fallback_detail(item) for item in items]

    refund_window = _refund_window(report.get('refund'))
    traffic_limit = _traffic_limit(report['traffic'])

    candidate_blocked = []
    if refund_window['state'] == 'passed':
        candidate_blocked.append('refund_deadline_passed')
    elif refund_window['state'] == 'at_deadline':
        candidate_blocked.append('refund_deadline_reached')
    if traffic_limit['state'] == 'exceeded':
        candidate_blocked.append('traffic_limit_exceeded')
    elif traffic_limit['state'] == 'exhausted':
        candidate_blocked.append('traffic_limit_exhausted')

    candidate_caution = []
    if refund_window['state'] == 'no_deadline':
        candidate_caution.append('refund_deadline_not_set')
    if traffic_limit['state'] == 'uncertain_lower_bound':
        candidate_caution.append('traffic_limit_lower_bound')

    evaluated_items = []
    recheck_items = []
    check_counters = {name: Counter() for name in active_checks}
    check_reasons = {name: Counter() for name in active_checks}
    recheck_check_items = {name: [] for name in active_checks}
    recheck_check_reasons = {name: Counter() for name in active_checks}
    overall_counts = Counter()

    for item, detail in zip(items, details, strict=True):
        checks = {
            'availability': _evaluate_availability(item, detail, stale_before=stale_before, window_stale=window_stale),
        }
        if has_country:
            checks['country'] = _evaluate_country(
                item, detail, checks['availability'], stale_before=stale_before,
            )
        if has_network:
            checks['network_type'] = _evaluate_network_type(item, report['network'])
        if has_public:
            checks['public_overlap'] = _evaluate_public_overlap(item, report['public_overlap'])
        if has_blacklist:
            checks['blacklist_overlap'] = _evaluate_blacklist_overlap(item, report['blacklist_overlap'])

        combined = _combined_status(checks, item)
        overall_counts[combined] += 1
        reasons_by_check = {}
        all_reasons = []
        for name in active_checks:
            entry = checks[name]
            check_counters[name][entry['status']] += 1
            for code in entry['reasons']:
                check_reasons[name][code] += 1
                all_reasons.append(code)
            if entry['needs_recheck']:
                reasons_by_check[name] = list(entry['reasons'])
                recheck_check_items[name].append(item['item'])
                for code in entry['reasons']:
                    recheck_check_reasons[name][code] += 1

        needed = bool(reasons_by_check)
        if needed:
            recheck_items.append(item['item'])

        evaluated_items.append(dict(
            item=item['item'],
            status=combined,
            proof_of_fault=checks['availability']['proof_of_fault'],
            order_mismatch=combined == 'order_mismatch',
            evidence_sufficient=combined == 'sufficient' or (combined == 'order_mismatch' and not needed),
            reasons=_dedup(all_reasons),
            recheck=dict(
                needed=needed,
                status='not_needed',
                reasons_by_check=reasons_by_check,
            ),
            checks=checks,
        ))

    if not items:
        recheck_status = 'no_items'
        before_deadline = False
        blocked_reasons = []
        caution_reasons = []
    elif not recheck_items:
        recheck_status = 'not_needed'
        before_deadline = False
        blocked_reasons = []
        caution_reasons = []
    elif candidate_blocked:
        recheck_status = 'blocked'
        before_deadline = False
        blocked_reasons = candidate_blocked
        caution_reasons = candidate_caution
    elif candidate_caution:
        recheck_status = 'needed_with_caution'
        before_deadline = True if refund_window['state'] == 'open' else None
        blocked_reasons = []
        caution_reasons = candidate_caution
    else:
        recheck_status = 'recommended'
        before_deadline = True
        blocked_reasons = []
        caution_reasons = []

    if recheck_items:
        for entry in evaluated_items:
            if entry['recheck']['needed']:
                entry['recheck']['status'] = recheck_status

    summary = dict(
        items=len(items),
        **{status: overall_counts[status] for status in STATUSES},
        proof_of_fault=sum(entry['proof_of_fault'] for entry in evaluated_items),
        evidence_sufficient=sum(entry['evidence_sufficient'] for entry in evaluated_items),
        recheck_needed=len(recheck_items),
    )

    by_check_type = {}
    recheck_by_check_type = {}
    for name in active_checks:
        counts = check_counters[name]
        by_check_type[name] = dict(
            **{status: counts[status] for status in STATUSES},
            reasons=dict(sorted(check_reasons[name].items())),
        )
        recheck_by_check_type[name] = dict(
            proxy_recheck_applicable=name not in _ENTRY_LOCAL_CHECKS,
            recheck_needed=len(recheck_check_items[name]),
            items=recheck_check_items[name],
            reasons=dict(sorted(recheck_check_reasons[name].items())),
        )

    return dict(
        schema=SCHEMA,
        generated_at=now,
        freshness=dict(
            stale_after_seconds=stale_after_seconds,
            stale_before=stale_before,
            window_stale=window_stale,
        ),
        summary=summary,
        recheck=dict(
            needed=bool(recheck_items),
            status=recheck_status,
            before_refund_deadline=before_deadline,
            blocked_reasons=blocked_reasons,
            caution_reasons=caution_reasons,
            refund_window=refund_window,
            traffic_limit=traffic_limit,
            items=recheck_items,
            by_check_type=recheck_by_check_type,
        ),
        by_check_type=by_check_type,
        items=evaluated_items,
        limitations=list(LIMITATIONS),
    )
