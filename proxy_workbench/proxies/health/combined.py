"""Join local DNS replies to a single saved HTTPS check, without exposing identifiers."""
import time
from urllib.parse import urlsplit

from . import summary as health, dns
from ..checks.engine import TARGET_OUTAGE_WINDOW_S, snapshot_network


_DNS_GAPS = {
    'missing_reply': 'reply is missing',
    'question_mismatch': 'question has a different name or record type',
    'truncated': 'reply was truncated',
    'unapproved_family': 'records have no approval for this network',
    'unapproved_network': 'reply came from a network outside the approval',
    'outside_approval': 'observation falls outside the approval period',
    'incomplete_or_conflicting_records': 'records are incomplete or inconsistent',
    'no_data': 'reply contained no records',
}


_TRANSFER_GAPS = {
    'insufficient_control_times': 'Fewer than two distinct direct check times were recorded.',
    'different_lengths': 'The interrupted reads do not fall within a common byte range.',
    'direct_progress_unconfirmed': 'A longer, complete direct body was not confirmed for every job.',
    'paths_not_comparable': 'The proxy lists could not be matched across jobs.',
    'different_path': 'The interrupted path changed between jobs.',
    'peer_progress_unconfirmed': 'The other paths did not all complete beyond the interrupted reads.',
}


def _transfer(report, records, gaps):
    """Reuse the whole sequence, including controls outside the selected window."""
    review = report['service_review']
    if not review['windows'] or 'min_bytes' not in review['windows'][-1]:
        return None
    latest = review['windows'][-1]
    series = review.get('sequence', latest)
    fields = ('attempts', 'min_bytes', 'max_bytes', 'limit_bytes', 'tolerance_bytes', 'min_completed_bytes')
    facts = {key: series[key] for key in fields if key in series}
    facts.update(paths=report['total'], control_times=series['control_times'], jobs=series.get('jobs', len(latest['rows'])))
    if series['finding'] != 'repeated_threshold':
        if 'sequence' in review:
            reason = series['finding']
        elif latest['finding'] == 'unknown':
            reason = latest['reasons'][0]
            if reason.startswith('direct_'):
                reason = 'direct_progress_unconfirmed'
        else:
            reason = 'insufficient_control_times'
        gaps[reason] = _TRANSFER_GAPS[reason]
    # The sequence refers to the service timeline's own row numbers. Refuse
    # to remap them when a history gap truncated that timeline.
    if review.get('stopped_at'):
        return facts
    group = [records[i - 1] for window in review['windows']
             if window['start_offset_s'] >= series['start_offset_s'] for i in window['rows']]
    if (not latest.get('selected') or len(group) != facts['jobs']
            or not all(job.get('verified_read') for job in group)):
        gaps['coverage'] = 'The saved HTTPS checks cannot be compared reliably.'
    bodies = [job['control'].get('direct_body') for job in group]
    if all(body and body['state'] == 'complete' for body in bodies):
        facts['min_direct_bytes'] = min(body['bytes'] for body in bodies)
    if facts.get('min_direct_bytes', 0) <= facts['max_bytes']:
        gaps['direct_progress_unconfirmed'] = _TRANSFER_GAPS['direct_progress_unconfirmed']
    return facts


class BatchEvidence:
    """Keep the original timestamps and identities private until the comparison is complete."""

    def __init__(self, document, approved, now):
        # Anonymous DNS Lab summaries cannot establish the question or event.
        if type(document) is not dict or 'history' not in document or 'mode' in document:
            raise ValueError
        self.review = dns.review(document, approved, now=now)
        self.entries = document['history']
        self.approved = approved
        self.now = now

    def _answers(self, key, network, selected, gaps):
        start = selected and selected['start']
        end = selected and selected['https_control_end']
        if start and start < self.approved['valid_from']:
            gaps['approval_not_started'] = 'The service check began before the approval period.'
        if self.now >= self.approved['valid_until']:
            gaps['approval_expired'] = 'The DNS approval has expired.'
        rows = []
        for entry, row in zip(self.entries, self.review['history'], strict=True):
            at = entry['checked_at']
            inside = start and end and start <= at <= end
            if entry.get('job_id') != key:
                # Never pick a favourable reply out of overlapping, ambiguously labelled events.
                if inside:
                    gaps['event_conflict'] = 'A DNS observation in this interval cannot be tied to this job.'
                continue
            rows.append(row['row'])
            if not inside:
                gaps['outside_event'] = 'The DNS and HTTPS observation times could not be matched.'
            if entry['network_id'] != network:
                gaps['network_mismatch'] = 'The DNS and service checks have different network identifiers.'
            for kind in ('A', 'AAAA'):
                answer = row[kind]
                if answer['finding'] == 'unknown':
                    reason = answer['reason']
                    detail = _DNS_GAPS.get(reason, 'lookup returned a DNS error')
                    gaps[f'{kind}_{reason}'] = f'The {kind} {detail}.'
                    continue
                if at + answer['ttl_s'] <= self.now:
                    gaps[f'{kind}_expired'] = f'The {kind} reply has expired.'
                if answer['finding'] == 'different':
                    gaps[f'{kind}_different'] = f'The {kind} reply differs from the approved records.'
                elif answer['cname_hops'] and answer['cname'] == 'unchecked':
                    gaps[f'{kind}_unchecked_alias'] = f'The {kind} reply contains an unverified alias.'
        if not rows:
            gaps['event_unconfirmed'] = 'No DNS observation identifies the selected job.'
        return rows

    def attach(self, report, records, scope, config):
        selected = records[-1] if records else None
        transfer = None
        host = dns._name(self.approved['name'])
        targets = [i for i, target in enumerate(config['targets'])
                   if urlsplit(target['url']).scheme == 'https' and health._comparison_host(target['url']) == host]
        gaps = {}
        rows = self._answers(scope['job_id'], snapshot_network(config), selected, gaps)
        target = targets[0] if len(targets) == 1 else None
        if target is None:
            gaps['service_unconfirmed'] = 'The approved name must identify exactly one saved HTTPS service.'
        elif target == 0 and (transfer := _transfer(report, records, gaps)):
            if not report['service_review']['latest_window_fresh']:
                gaps['service_expired'] = 'The service checks have expired.'
        else:
            service = report['https_comparisons'][target]
            direct, review = service['direct_comparison'], service['review']
            if direct['finding'] == 'unknown':
                reason = direct['reason']
                if reason in ('control_missing', 'first_target_only'):
                    gaps[reason] = 'No saved direct check covers this service.'
                elif reason in ('control_conflict', 'conflicting_paths'):
                    gaps[reason] = 'The direct check and proxy results disagree.'
                else:
                    gaps[reason] = 'The saved direct check and proxy paths could not be paired for this service.'
            if review['finding'] == 'unknown' and review['reason'] not in gaps:
                gaps[review['reason']] = 'The saved HTTPS observations do not establish a consistent result.'
            if (selected and self.now - selected['start'] > TARGET_OUTAGE_WINDOW_S
                    or any(r['finding'] != 'unknown' and not r['latest_window_fresh'] for r in (direct, review))):
                gaps['service_expired'] = 'The service checks have expired.'
        if report['unavailable']:
            gaps['incomplete_queue'] = 'Some queue positions have no usable observation.'
        if report['service_review'].get('stopped_at'):
            gaps['history_gap'] = 'The order of earlier checks is uncertain.'

        report['dns_review'] = self.review
        result = dict(target=target, dns_rows=rows, reasons=sorted(gaps), finding='unknown')
        report['combined_diagnosis'] = result
        if transfer:
            result['transfer'] = transfer
        if gaps:
            result['summary'] = ' '.join(dict.fromkeys(gaps.values()))
            return

        if transfer:
            single = report['service_review']['finding'] == 'path_interruption'
            if single:
                result['failed_item'] = report['service_review']['failed_item']
            where = f"only proxy path {result['failed_item']}" if single else 'every proxy path'
            result.update(finding='path' if single else 'proxy_paths', stage='transfer', http_status=200,
                          summary=f"Service 1 had approved A and AAAA replies in the selected job. "
                                  f"Across {transfer['jobs']} jobs, reads on {where} stopped after "
                                  f"{transfer['min_bytes']}–{transfer['max_bytes']} bytes. "
                                  f"Direct responses completed with at least {transfer['min_direct_bytes']} bytes. "
                                  "Other services passed. The cause remains unknown.",
                          recommendation='Compare these byte counts with the saved service and gateway logs.')
            return

        # Use only the paired result for the selected event. An earlier job's
        # failures or recoveries do not have DNS evidence in this comparison.
        stage, status = direct['stage'], direct['http_status']
        detail = {'none': '', 'http': f' HTTP {status} was returned.',
                  'tls_negotiation': ' The TLS handshake failed.',
                  'certificate_verification': ' Certificate verification failed.'}[stage]
        result.update(finding=direct['finding'], stage=stage, http_status=status,
                      summary=f"Service {target + 1} had approved A and AAAA replies. " + direct['summary'] + detail,
                      recommendation=review['recommendation'])
        if 'failed_item' in direct:
            result['failed_item'] = direct['failed_item']


def desktop(conn, body):
    """Read two bounded UTF-8 documents in memory. Neither field is a path."""
    from . import local_failures, batch as target_health_batch
    from proxy_workbench.vpn.conflicts import MAX_BYTES

    if type(body) is not dict or set(body) != {'job_id', 'dns_history', 'dns_approved'}:
        raise local_failures.LocalFailureError('invalid_request')

    def document(value):
        if type(value) is not str or not 0 < len(value) <= MAX_BYTES:
            raise ValueError
        raw = value.encode('utf-8')
        if len(raw) > MAX_BYTES:
            raise ValueError
        # Keep the original JSON until the CLI decoder checks duplicate keys.
        return health._decode(raw)

    try:
        dns = BatchEvidence(document(body['dns_history']), document(body['dns_approved']), time.time())
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise local_failures.LocalFailureError('invalid_evidence') from None
    report = target_health_batch.desktop(conn, dict(job_id=body['job_id'], batch=True), dns=dns)
    result = report['combined_diagnosis']
    fields = ('finding', 'reasons', 'target', 'dns_rows', 'stage', 'http_status', 'failed_item', 'transfer')
    reply = dict(combined_diagnosis={key: result[key] for key in fields if key in result})
    # A device-wide outage can prevent a direct HTTPS comparison entirely.
    # Keep that independent observation separate from the supplied DNS data.
    job = report['diagnosis']
    if job['latest_window_fresh'] and not report['service_review'].get('stopped_at'):
        if job['finding'] in ('dns_failure', 'internet_connection'):
            reply['network_finding'] = job['finding']
        elif job['finding'] == 'path' and report['service_review']['finding'] == 'path':
            reply['connection_failed_item'] = job['failed_item']
    return reply
