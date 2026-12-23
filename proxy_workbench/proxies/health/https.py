"""Compare saved HTTPS paths per service and pair one exact direct control."""

from urllib.parse import urlsplit

from proxy_workbench.base import diagnostics, http_outcomes
from . import summary as health
from ..checks import wire_report
from ..checks.engine import TARGET_OUTAGE_HOSTS, TARGET_OUTAGE_WINDOW_S

_TLS = {'TLS_ERROR': 'tls_negotiation', 'TLS_CERT_INVALID': 'certificate_verification'}
_ADVICE = {
    'tls_negotiation': 'Compare client and service TLS handshake logs and supported protocol versions.',
    'certificate_verification': 'Check the clock, certificate dates, hostname and trust chain. Keep verification enabled.',
    'http': 'Review the recorded status in service and gateway logs for this interval.',
    'none': 'No change is indicated by these checks.',
}
_SCOPE = {
    'path': 'Only one proxy path failed for this service.',
    'proxy_paths': 'Every proxy path failed for this service. The direct check passed.',
    'direct_only': 'Only the direct check failed for this service.',
    'shared': 'The same failure occurred directly and through every proxy.',
    'passed': 'All proxy paths and the direct check passed.',
    'paths_passed': 'All proxy paths passed. Direct success for this service is unconfirmed.',
}


def _unknown(reason, target=0):
    advice = ('No direct check covers this service. Review its saved proxy paths.'
              if reason == 'first_target_only' else
              'Review the saved attempts and paired control before attributing a failure.')
    return dict(target=target, finding='unknown', stage='unknown', reason=reason, recommendation=advice)


def _http(status, target):
    if type(status) is int:
        if 200 <= status < 300 and status in target['statuses']:
            return 'none', status
        if 400 <= status <= 599 and status not in (407, 429) and status not in target['statuses']:
            return 'http', status
    raise ValueError


def _direct(pair, target):
    control = pair['control']
    dns, tcp, probe = control['probes']
    if (not all(p['ok'] and p.get('code') is None and p.get('status') is None for p in (dns, tcp))
            or pair.get('direct_body', {}).get('state') not in (None, 'complete')):
        raise ValueError
    status = probe.get('status')
    code = probe.get('code')
    if status is None and code in _TLS:
        expected = dict(ok=False, code=code)
        observation = _TLS[code], None
    else:
        observation = _http(status, target)
        # Native controls record a 4xx other than 429 as reachable. Apply the
        # saved profile's status rule separately, just as for proxy attempts.
        expected = diagnostics._control_http_status(status)
    if (any(probe.get(k) != v for k, v in expected.items())
            or control.get('code') != expected['code']
            or control['state'] != ('ok' if expected['ok'] else 'target_outage')):
        raise ValueError
    return observation


def _check_tunnel(sample, proxy, target):
    scheme = urlsplit(proxy).scheme
    wire = sample.get('wire', {})
    # A TLS failure on an HTTPS proxy can be on the outer connection.
    # A successful tunnel rules that out but is never an application reply.
    if 'wire' in sample or scheme == 'https':
        if (wire != wire_report.clean(wire, scheme, 'https')
                or not (200 <= wire.get('status', 0) < 300 or wire.get('reply') == [5, 0])):
            raise ValueError
    if 'tls_binding' in sample or 'tls_verified' in sample:
        if (sample.get('tls_verified') is not True or sample.get('status') != 200
                or sample.get('tls_binding') != wire_report.tls_binding(proxy, target['url'])):
            raise ValueError


def _check_row(row):
    """The native plan summary names the first failed target, wherever it occurs."""
    failed = next((item for item in row['probe_targets'] if item['ok'] is not True), None)
    passed = failed is None
    code, stage = (None, None) if passed else (failed['code'], failed['stage'])
    if (row.get('aborted', False) is not False or type(row['requests']) is not int
            or row['requests'] != len(row['samples']) or row.get('status') is not None
            or row['check_passed'] is not passed or row['is_working'] is not passed
            or row['code'] != code or row['stage'] != stage
            or any(row.get(k) not in (None, code) for k in ('error', 'error_code'))
            or row.get('error_stage') not in (None, stage)
            or any(item.get('budget_limited', False) is not False or item.get('tls_verified', True) is not True
                   or item.get('method', 'GET') != 'GET' or item.get('proxy_status') is not None
                   or item.get('socks5_rep') is not None for item in (row, *row['probe_targets'], *row['samples']))):
        raise ValueError


def _connection(row, target, report, samples):
    """Require the same pre-HTTP failure in every slot and in its target summary."""
    signal, _ = health._local_signals(dict(row=row), target, dict(report, control='missing'), minimum=1)
    summary = row['probe_targets'][report['target']]
    code, stage = summary['code'], summary['stage']
    if (signal != 'connection' or not code or not stage or len(report['counts']) != 1
            or health._classify_marker(code) != (stage, code)
            or summary.get('error') not in (None, code) or summary.get('error_stage', stage) != stage
            or summary.get('error_code', code) != code
            or any(s['status'] is not None or s.get('wire') or s.get('headers_sent', False) is not False
                   or type(s['bytes']) is not int or s['bytes'] != 0
                   or s.get('outcome', 'transport_error') != 'transport_error' for s in (summary, *samples))):
        raise ValueError
    for sample in samples:
        marker = sample['error']
        # The engine can refine a generic ConnectError using its underlying cause.
        refined = marker == 'ConnectError' and code in ('DNS_ERROR', 'TLS_ERROR', 'TLS_CERT_INVALID')
        if (sample['error_code'] != code or sample['error_stage'] != stage
                or sample.get('code', code) != code or sample.get('stage', stage) != stage
                or not refined and health._classify_marker(marker) != (stage, code)):
            raise ValueError
    return 'connection', code, stage


def service_outcomes(row, reports, targets, *, reasons=None):
    """Check complete native series independently for coverage and private history."""
    _check_row(row)
    if type(row['outcomes']) is not dict or any(type(n) is not int for n in row['outcomes'].values()):
        raise ValueError
    groups = [[] for _ in targets]
    for sample in row['samples']:
        groups[sample['target']].append(sample)
    outcomes = []
    for index, (report, target, group) in enumerate(zip(reports, targets, groups, strict=True)):
        summary = row['probe_targets'][index]
        if (not report['complete'] or target['method'] != 'GET'
                or any(type(summary[k]) is not int for k in ('http_responses', 'successes', 'bytes'))
                or type(summary['reliability']) not in (int, float) or summary['skipped'] is not False
                or type(summary['outcomes']) is not dict
                or any(type(n) is not int for n in summary['outcomes'].values())):
            raise ValueError
        if report['finding'] == 'connection':
            # Raw transport markers stay internal when comparing jobs.
            outcomes.append(_connection(row, target, report, group))
            continue
        if reasons is None:
            signal, _ = health._local_signals(dict(row=row), target, dict(report, control='missing'), minimum=1)
        else:
            passed = index in reasons.get('valid', ()) or index in reasons.get('expired', ())
            signal = 'passed' if passed else None
        phase, status = _path(row, target, signal, index, group)
        outcomes.append(None if phase == 'none' else (phase, status))
    return outcomes


def _path(row, target, signal, index, samples):
    """Require a single observation repeated in every numbered slot for this service."""
    summary = row['probe_targets'][index]
    code, stage, passed = summary['code'], summary['stage'], summary['ok']
    if summary['attempts'] != len(samples):
        raise ValueError
    for sample in samples:
        _check_tunnel(sample, row['proxy'], target)
    if passed is True:
        if (signal != 'passed' or any(s['status'] != summary['status']
                                      or s.get('headers_sent', True) is not True for s in samples)):
            raise ValueError
        return _http(summary['status'], target)

    status = summary.get('status')
    if code in _TLS:
        marker = 'SSLError' if code == 'TLS_ERROR' else 'SSLCertVerificationError'
        if (stage != 'tls' or status is not None
                or any(item.get('headers_sent', False) is not False or item.get('wire')
                       or item.get('tls_verified') is not None for item in (row, summary))
                or any(s.get('error_code') != code or s.get('error') not in (code, marker, 'ConnectError')
                       or s.get('headers_sent', False) is not False for s in samples)):
            raise ValueError
        observation = _TLS[code], None
        outcome = 'transport_error'
    else:
        observation = _http(status, target)
        if (observation[0] != 'http' or stage != 'target' or code != f'HTTP_{status}'
                or any(s.get('error') != code or s.get('headers_sent', True) is not True for s in samples)):
            raise ValueError
        outcome = http_outcomes.classify(samples[0])
    count = len(samples)
    if (passed is not False or summary['skipped'] is not False or summary['successes'] != 0
            or any(type(summary[k]) is not int for k in ('http_responses', 'successes', 'bytes'))
            or any(type(s['bytes']) is not int for s in samples)
            or summary['reliability'] != 0 or summary['http_responses'] != (count if status else 0)
            or summary['outcomes'] != {outcome: count} or summary.get('error') not in (None, code)
            or any(s['ok'] is not False or s.get('status') != status or s['bytes'] != 0
                   or s.get('stage', stage) != stage or s.get('error_stage', stage) != stage
                   or s.get('code', code) != code or s.get('error_code', code) != code
                   or s.get('outcome', outcome) != outcome for s in (summary, *samples))
            or any(s.get('error_stage') != stage or s.get('outcome') != outcome for s in samples)):
        raise ValueError
    return observation


class _Paths:
    """Retain two signatures and counts per service, independent of queue length."""
    def __init__(self):
        self.reason = self.failure = self.success = None
        self.failed = 0
        self.endpoint = None

    def add(self, position, endpoint, observation):
        if observation[0] == 'none':
            if self.success and self.success != observation:
                self.reason = 'conflicting_or_unsupported_evidence'
            self.success = observation
        else:
            if self.failure and self.failure != observation:
                self.reason = 'conflicting_or_unsupported_evidence'
            self.failure = observation
            self.failed += 1
            self.position = position
            self.endpoint = endpoint

    def result(self, target, total, fresh, reason):
        if reason or self.reason:
            return _unknown(reason or self.reason, target)
        stage, status = self.failure or self.success
        finding = ('passed' if not self.failed else 'one_path' if self.failed == 1 else
                   'all_paths' if self.failed == total else 'some_paths')
        result = dict(target=target, finding=finding, stage=stage, http_status=status,
                      passed_paths=total - self.failed, failed_paths=self.failed,
                      latest_window_fresh=fresh, recommendation=_ADVICE[stage])
        if self.failed == 1:
            result['failed_item'] = self.position
        return result


class Comparison:
    """Compare one complete queue without pooling controls or selecting a subset."""
    def __init__(self, config, now, index=0):
        self.config = config
        self.now = now
        self.paths = [_Paths() for _ in config['targets']]
        self.first = self.latest = self.expires = None
        self.index = index
        self.paired_rows = 0
        self.reason = self.direct_reason = self.direct = None

    def add(self, position, row, reports, pair, signals, finished, started):
        if self.reason:
            return
        at = row['checked_at']
        self.first = self.first or at  # Rows arrive in order of measurement start.
        if not health._timestamp(finished) or not at <= finished <= self.now:
            self.reason = 'inconsistent_times'
            return
        self.latest = max(self.latest or finished, finished)
        self.expires = min(self.expires or row['valid_until'], row['valid_until'])
        targets = self.config['targets']
        try:
            _check_row(row)
        except (ValueError, KeyError, TypeError, OverflowError):
            self.reason = 'conflicting_or_unsupported_evidence'
            return
        groups = [[] for _ in targets]
        for sample in row['samples']:
            groups[sample['target']].append(sample)
        for i, path in enumerate(self.paths):
            if not reports[i]['complete']:
                path.reason = 'incomplete_attempts'
                continue
            try:
                path.add(position, row['endpoint_id'], _path(row, targets[i], signals[i], i, groups[i]))
            except (ValueError, KeyError, TypeError, OverflowError):
                path.reason = 'conflicting_or_unsupported_evidence'

        if self.direct_reason or not pair:
            return
        index = self.index
        if pair.get('target', 0) != index:
            self.direct_reason = 'control_conflict'
            return
        self.paired_rows += 1
        if not health._timestamp(started) or finished > started:
            self.direct_reason = 'inconsistent_times'
        elif not all(r['complete'] for r in reports) or any(s != 'passed' for i, s in enumerate(signals) if i != index):
            self.direct_reason = 'incomplete_or_failed_sibling'
        else:
            try:
                self.direct = _direct(pair, targets[index])
                # Siblings need only be successful 2xx controls. Different
                # accepted statuses need not match for this older comparison.
                for sample in row['samples']:
                    # A paired transfer also needs a clean tunnel on the
                    # interrupted path. _path only classifies complete replies.
                    if sample['target'] != index or signals[index] in ('passed', 'repeated_interruption'):
                        _check_tunnel(sample, row['proxy'], targets[sample['target']])
                        if not 200 <= sample['status'] < 300:
                            raise ValueError
            except (ValueError, KeyError, TypeError, OverflowError):
                self.direct_reason = 'conflicting_or_unsupported_evidence'

    def _coverage(self, report):
        targets = self.config['targets']
        if (report['target_hosts'] != len(targets) or len(targets) < 2
                or self.config.get('tls_verified', True) is not True
                or any(urlsplit(t['url']).scheme != 'https' or t.get('method') != 'GET'
                       or t.get('headers') != {} or t.get('tls_verified', True) is not True for t in targets)):
            return 'incomparable_services'
        if report['unavailable'] or len(report['windows']) != 1 or report['omitted_windows']:
            return 'incomplete_interval'
        window, = report['windows']
        total = report['total']
        if (self.config['attempts'] < 2 or total < TARGET_OUTAGE_HOSTS
                or window['endpoint_hosts'] != total or window['hosts_capped']):
            return 'insufficient_coverage'

    def supports_transfer(self, report):
        """The body comparison supplies the read errors and successful peers."""
        return (not self.index and not self._coverage(report) and not self.reason and not self.direct_reason
                and self.paired_rows == report['total'] and self.direct == ('none', 200))

    def result(self, report):
        reason = self._coverage(report)
        path_reason = reason or self.reason
        if not path_reason and (self.latest - self.first > TARGET_OUTAGE_WINDOW_S or self.latest >= self.expires):
            path_reason = 'inconsistent_times'
        fresh = not path_reason and self.now - self.first <= TARGET_OUTAGE_WINDOW_S and self.now < self.expires
        direct = self._paired(report, reason, fresh)
        services = []
        for i, path in enumerate(self.paths):
            result = path.result(i, report['total'], fresh, path_reason)
            missing = 'control_missing' if self.index else 'first_target_only'
            result['direct_comparison'] = direct if i == self.index else _unknown(missing, i)
            services.append(result)
        return services[0]['direct_comparison'], services

    def _paired(self, report, reason, fresh):
        index = self.index
        if reason:
            return _unknown(reason, index)
        window, = report['windows']
        total = report['total']
        if not index and 'missing' in window['first_target_pairs']:
            return _unknown('control_missing')
        if not index and 'unusable' in window['first_target_pairs']:
            return _unknown('control_unusable')
        path = self.paths[index]
        reason = self.direct_reason or self.reason or path.reason
        if reason or not self.direct or self.paired_rows != total:
            return _unknown(reason or 'control_unusable', index)
        if self.direct[0] == 'none':
            if (path.success and path.success != self.direct) or path.failed not in (0, 1, total):
                return _unknown('conflicting_paths', index)
            finding = 'passed' if not path.failed else 'path' if path.failed == 1 else 'proxy_paths'
        elif not path.failed:
            finding = 'direct_only'
        elif path.failed == total and path.failure == self.direct:
            finding = 'shared'
        else:
            return _unknown('control_conflict', index)
        stage, status = path.failure or self.direct
        result = dict(target=index, finding=finding, stage=stage, http_status=status,
                      direct_stage=self.direct[0], direct_status=self.direct[1],
                      passed_paths=total - path.failed, failed_paths=path.failed,
                      latest_window_fresh=fresh,
                      summary=_SCOPE[finding], recommendation=_ADVICE[stage])
        if finding == 'path':
            result['failed_item'] = path.position
        return result


def inconclusive(reason):
    return dict(finding='unknown', reason=reason, latest_window_fresh=False,
                summary='These checks cannot distinguish a proxy path failure from a service problem.',
                recommendation='Review the saved attempts and direct check for this service before changing any proxy.')


def _signature(job, index):
    """Compare paths by private endpoint identity, never by queue position."""
    service = job['https'][index]
    direct = service['direct_comparison']
    finding = direct['finding']
    if finding == 'unknown':
        # Without a separately confirmed recovery check, a subsequent job
        # can establish only that the original paths are working again.
        checked = job['https'][job['https_index']]['direct_comparison']
        if (direct['reason'] in ('first_target_only', 'control_missing')
                and all(s['finding'] == 'passed' for s in job['https'])
                and checked.get('reason') in (None, 'control_missing')):
            return 'paths_passed', 'none', service['http_status'], None
        return 'unknown', direct['reason'], None, None
    endpoint = job['https_failed'][index] if finding == 'path' else None
    return finding, direct['stage'], direct['http_status'], (endpoint, direct['direct_status'])


def _intervals(records, index):
    intervals = []
    for i, job in enumerate(records):
        end = job['https_end']
        if index == job['https_index'] and job['https_control_end']:
            end = max(end, job['https_control_end'])
        intervals.append((job['start'], end, i))
    return intervals, health._history_windows(intervals, TARGET_OUTAGE_WINDOW_S)


def _in_order(intervals, groups):
    return len(intervals) - 1 in groups[-1] and all(end <= intervals[-1][1] for _, end, _ in intervals)


def review(records, index):
    """Explain this service in the selected window and compare the immediately preceding window."""
    intervals, groups = _intervals(records, index)
    if not _in_order(intervals, groups):
        return inconclusive('later_observation')
    return _decision(records, index, intervals, groups[-1], groups[-2] if len(groups) > 1 else None)


def service_windows(records, index):
    """Show every interval using exactly the adjacent-window rule from the batch review."""
    intervals, groups = _intervals(records, index)
    if not _in_order(intervals, groups):
        return [dict(finding='unknown', reason='later_observation', rows=[])]
    origin = intervals[groups[0][0]][0]
    windows = []
    previous = None
    for group in groups:
        result = _decision(records, index, intervals, group, previous)
        window = {k: result[k] for k in ('finding', 'reason', 'http_status', 'stage', 'event', 'elapsed_s',
                                         'previous_status', 'latest_window_fresh') if k in result}
        window.update(rows=[i + 1 for i in group], start_offset_s=intervals[group[0]][0] - origin,
                      end_offset_s=max(intervals[i][1] for i in group) - origin)
        # A missing direct measurement leaves the cause open. Keep usable
        # proxy counts per job without pooling statuses across the gap.
        window['paths'] = []
        for i in group:
            service = records[i]['https'][index]
            if service['finding'] != 'unknown':
                window['paths'].append(dict(job=i + 1, passed=service['passed_paths'], failed=service['failed_paths'],
                                            status=service['http_status'], item=service.get('failed_item')))
        if result['finding'] == 'path':
            window['failed_items'] = [dict(job=i + 1, item=records[i]['https'][index]['failed_item']) for i in group]
        windows.append(window)
        previous = group
    return windows


def _decision(records, index, intervals, current, previous):
    def verdict(group):
        if max(intervals[i][1] for i in group) - intervals[group[0]][0] > TARGET_OUTAGE_WINDOW_S:
            return 'unknown', 'extended_window', None, None
        signatures = {_signature(records[i], index) for i in group}
        if len(signatures) != 1:
            return 'unknown', 'inconsistent_observations', None, None
        return signatures.pop()

    finding, stage, status, _ = verdict(current)
    if finding == 'unknown':
        return inconclusive(stage)
    latest = records[max(current)]['https'][index]['direct_comparison']
    fresh = all(records[i]['https'][index]['latest_window_fresh'] for i in current)
    result = dict(finding=finding, stage=stage, http_status=status, jobs=len(current),
                  latest_window_fresh=fresh, summary=_SCOPE[finding], recommendation=_ADVICE[stage])
    if finding == 'path':
        item = latest['failed_item']
        result.update(failed_item=item,
                      summary=f'Only proxy path {item} failed for this service. The direct check and peers passed.',
                      recommendation='Inspect this path in the selected job. ' + _ADVICE[stage])
    elif finding == 'shared' and stage == 'http' and status >= 500:
        result.update(summary=f'HTTP {status} occurred directly and through every proxy. Other services passed.',
                      recommendation='Check service and gateway logs. This evidence does not single out any proxy.')
    if finding not in ('passed', 'paths_passed') or not previous:
        return result

    earlier, phase, code, _ = verdict(previous)
    if earlier != 'shared' or phase != 'http' or code < 500:
        return result
    paths = records[max(current)]['https_paths']
    if not paths or any(records[i]['https_paths'] != paths for i in previous + current):
        return dict(result, event='unconfirmed', reason='paths_not_comparable',
                    summary=result['summary'] + ' The previous proxy list differs. Recovery is unconfirmed.')
    return dict(result, previous_status=code,
                elapsed_s=intervals[current[0]][0] - intervals[previous[0]][0],
                event='recovery' if finding == 'passed' else 'paths_recovered',
                summary=f'The previous window showed a shared HTTP {code}. ' + result['summary'])
