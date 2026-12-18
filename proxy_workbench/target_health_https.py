"""Compare the saved first HTTPS GET with the same job's direct check."""

from urllib.parse import urlsplit

from . import diagnostics, http_outcomes, target_health as health, wire_report
from .proxytool import TARGET_OUTAGE_HOSTS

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
}


def _unknown(reason):
    return dict(target=0, finding='unknown', stage='unknown', reason=reason,
                recommendation='Review the saved attempts and paired control before attributing a failure.')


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


def _path(row, targets, signals):
    """Validate the native summary against *each* attempt, including successful siblings."""
    first = row['probe_targets'][0]
    code, stage = first['code'], first['stage']
    passed = first['ok']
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
    for sample in row['samples']:
        _check_tunnel(sample, row['proxy'], targets[sample['target']])
        if sample['target'] and not 200 <= sample['status'] < 300:
            raise ValueError
    samples = [s for s in row['samples'] if s['target'] == 0]
    if passed is True:
        if signals[0] != 'passed' or any(s['status'] != first['status'] for s in samples):
            raise ValueError
        return _http(first['status'], targets[0])

    status = first.get('status')
    if code in _TLS:
        marker = 'SSLError' if code == 'TLS_ERROR' else 'SSLCertVerificationError'
        if (stage != 'tls' or status is not None
                or any(item.get('headers_sent', False) is not False or item.get('wire')
                       or item.get('tls_verified') is not None for item in (row, first))
                or any(s.get('error_code') != code or s.get('error') not in (code, marker, 'ConnectError')
                       or s.get('headers_sent', False) is not False for s in samples)):
            raise ValueError
        observation = _TLS[code], None
        outcome = 'transport_error'
    else:
        observation = _http(status, targets[0])
        if (observation[0] != 'http' or stage != 'target' or code != f'HTTP_{status}'
                or any(s.get('error') != code or s.get('headers_sent', True) is not True for s in samples)):
            raise ValueError
        outcome = http_outcomes.classify(samples[0])
    count = len(samples)
    if (passed is not False or first['skipped'] is not False or first['successes'] != 0
            or any(type(first[k]) is not int for k in ('http_responses', 'successes', 'bytes'))
            or any(type(s['bytes']) is not int for s in samples)
            or first['reliability'] != 0 or first['http_responses'] != (count if status else 0)
            or first['outcomes'] != {outcome: count} or first.get('error') not in (None, code)
            or any(s['ok'] is not False or s.get('status') != status or s['bytes'] != 0
                   or s.get('stage', stage) != stage or s.get('error_stage', stage) != stage
                   or s.get('code', code) != code or s.get('error_code', code) != code
                   or s.get('outcome', outcome) != outcome for s in (first, *samples))
            or any(s.get('error_stage') != stage or s.get('outcome') != outcome for s in samples)):
        raise ValueError
    return observation


class Comparison:
    """One control per selected queue. Never select a subset or pool controls from different jobs."""
    def __init__(self):
        self.reason = None
        self.direct = self.failure = self.success = None
        self.failed = 0

    def add(self, position, row, reports, pair, signals, targets, finished, started):
        if self.reason or not pair:
            return
        if (not health._timestamp(finished) or not health._timestamp(started)
                or not row['checked_at'] <= finished <= started):
            self.reason = 'inconsistent_times'
            return
        if not all(r['complete'] for r in reports) or any(s != 'passed' for s in signals[1:]):
            self.reason = 'incomplete_or_failed_sibling'
            return
        try:
            self.direct = _direct(pair, targets[0])
            observed = _path(row, targets, signals)
            if observed[0] == 'none':
                if self.success and self.success != observed:
                    raise ValueError
                self.success = observed
            else:
                if self.failure and self.failure != observed:
                    raise ValueError
                self.failure = observed
                self.failed += 1
                self.position = position
        except (ValueError, KeyError, TypeError, OverflowError):
            self.reason = 'conflicting_or_unsupported_evidence'

    def result(self, report, config):
        targets = config['targets']
        if (report['target_hosts'] != len(targets) or len(targets) < 2
                or config.get('tls_verified', True) is not True
                or any(urlsplit(t['url']).scheme != 'https' or t.get('method') != 'GET'
                       or t.get('headers') != {} or t.get('tls_verified', True) is not True for t in targets)):
            return _unknown('incomparable_services')
        if report['unavailable'] or len(report['windows']) != 1 or report['omitted_windows']:
            return _unknown('incomplete_interval')
        window, = report['windows']
        total = report['total']
        if (config['attempts'] < 2 or total < TARGET_OUTAGE_HOSTS
                or window['endpoint_hosts'] != total or window['hosts_capped']):
            return _unknown('insufficient_coverage')
        if 'missing' in window['first_target_pairs']:
            return _unknown('control_missing')
        if 'unusable' in window['first_target_pairs']:
            return _unknown('control_unusable')
        if self.reason or not self.direct:
            return _unknown(self.reason or 'control_unusable')
        if self.direct[0] == 'none':
            if (self.success and self.success != self.direct) or self.failed not in (0, 1, total):
                return _unknown('conflicting_paths')
            finding = 'passed' if not self.failed else 'path' if self.failed == 1 else 'proxy_paths'
        elif not self.failed:
            finding = 'direct_only'
        elif self.failed == total and self.failure == self.direct:
            finding = 'shared'
        else:
            return _unknown('control_conflict')
        stage, status = self.failure or self.direct
        result = dict(target=0, finding=finding, stage=stage, http_status=status,
                      direct_stage=self.direct[0], direct_status=self.direct[1],
                      passed_paths=total - self.failed, failed_paths=self.failed,
                      latest_window_fresh=report['diagnosis']['latest_window_fresh'],
                      summary=_SCOPE[finding], recommendation=_ADVICE[stage])
        if finding == 'path':
            result['failed_item'] = self.position
        return result
