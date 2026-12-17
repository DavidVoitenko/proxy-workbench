"""One conservative, read-only recommendation over saved service comparisons."""
from . import target_health as health, target_health_transfer as transfer
from .proxytool import normalize_custom


_ADVICE = {
    'dns_failure': (
        'Name resolution failed on the device, on direct requests and across all measured paths. '
        'The direct TCP check by IP succeeded.',
        'Review the device DNS settings and resolver logs for that period before changing any proxy.'),
    'target': ('The same gateway error occurred directly and through every measured proxy. Other services passed.',
               'Check the service and its gateway logs. Keep the proxy list unchanged.'),
    'gateway_response': (
        'Every measured proxy received the same gateway error for one service. Other services passed. '
        'The direct check passed for the first service only. The cause remains unknown.',
        'Compare the affected service and gateway logs with the saved status. Keep the proxy list unchanged.'),
    'path': ('One proxy path failed across services. Other paths and the direct check passed.',
             'Review the failed path and its saved recovery history before changing the proxy list.'),
    'possible_internet_connection': (
        'DNS, TCP, the direct request and every proxy path failed. Only one direct check was recorded.',
        'Check the device connection first. Compare independent saved checks before removing any proxy.'),
    'internet_connection': (
        'Repeated failures of DNS, TCP, direct requests and every proxy path suggest a shared connection loss.',
        'Check the device and its network first. Keep the proxy list unchanged.'),
    'passed': ('All measured paths and the direct check passed.', 'No change is indicated by these checks.'),
    'unstable': ('The saved attempts or time windows disagree. There is no single reliable cause.',
                 'Compare the time windows and the latest direct check before changing any address.'),
    'unknown': ('The saved evidence cannot isolate a cause.',
                'Review the gaps and direct checks. Keep the proxy list unchanged.'),
}


def row_conflict(row, targets):
    """Check optional evidence that could contradict an otherwise coherent pattern."""
    samples = row['samples']
    summaries = row.get('probe_targets') or ()
    passed = sum(s['ok'] for s in samples)
    replies = sum(s.get('status') is not None for s in samples)
    for field, value in (('requests', len(samples)), ('successes', passed), ('http_responses', replies)):
        if type(row.get(field, value)) is not int or row.get(field, value) != value:
            return True
    if any(item.get('tls_verified', True) is not True or item.get('budget_limited', False) is not False
           for item in (row, *targets, *summaries, *samples)):
        return True
    all_passed = passed == len(samples)
    if any(row.get(k, all_passed) is not all_passed for k in ('check_passed', 'is_working')):
        return True
    for sample in samples:
        method = targets[sample['target']].get('method', 'GET')
        if sample.get('method', method) != method:
            return True
    if not replies:
        return any(not health._path_failure(item) or item.get('wire') or item.get('headers_sent')
                   or item.get('bytes', 0) != 0 for item in (row, *summaries, *samples))
    if all_passed and any(row.get(k) is not None for k in ('code', 'error', 'error_code', 'stage', 'error_stage')):
        return True
    if any(not transfer.target_response(item) for item in summaries):
        return True
    return any(not transfer.target_response(s) or type(s.get('status')) is not int
               or s['ok'] and not 200 <= s['status'] < 400 for s in samples)


class Diagnosis:
    """Track changes even across windows that roll out of the detailed batch report."""
    def __init__(self):
        self.last = None
        self.pattern = None
        self.changed = False
        self.gap = None

    def add(self, pattern, finding, reason, **details):
        if pattern is not None:
            if self.pattern is not None and self.pattern != pattern:
                self.changed = True
            self.pattern = pattern
        # A complete DNS observation still needs a second job's control.
        if finding == 'unknown' and not self.gap and not details.get('control_times'):
            self.gap = reason
        if finding == 'unstable':
            self.changed = True
        self.last = dict(finding=finding, reason=reason, **details)

    def batch(self, window, blocker, *, dns_only=False):
        finding = window['finding']
        pairs = window['first_target_pairs']
        pattern = finding
        details = {}
        if finding == 'target':
            index, = window['failed_targets']
            status = next(iter(window['targets'][index]['counts']))
            pattern = (finding, index, status)
            details = dict(target=index, status=int(status[5:]))
        elif finding == 'single_address':
            pattern = (finding, window['failed_item'])
            details = dict(failed_item=window['failed_item'])

        if finding == 'unknown':
            self.add(None, 'unknown', window['reasons'][0])
        elif finding == 'unstable':
            self.add(None, 'unstable', 'inconsistent_observations')
        elif finding in ('multiple_targets', 'similar_interruptions', 'different_lengths'):
            self.add(pattern, 'unknown', finding)
        elif blocker:
            self.add(pattern, 'unknown', blocker)
        elif window['cause'] == 'device_network' and dns_only:
            self.add(pattern, 'unknown', 'insufficient_control_times', control_times=1)
        elif window['cause'] == 'device_network':
            self.add(pattern, 'possible_internet_connection', 'insufficient_control_times', control_times=1)
        elif window['cause'] in ('target', 'path'):
            self.add(pattern, window['cause'], 'direct_and_peers_agree', control_times=1, **details)
        elif finding == 'target' and details['target'] != 0 and pairs == {'passed': window['rows']}:
            # One bound GET of the first URL can verify a healthy comparator,
            # never a refusal on a different URL.
            self.add(pattern, 'gateway_response', 'target_control_missing', control_times=1, **details)
        elif finding == 'passed' and pairs == {'passed': window['rows']}:
            self.add(pattern, 'passed', 'all_paths_passed', control_times=1)
        else:
            reason = ('control_missing' if 'missing' in pairs else 'control_unusable' if 'unusable' in pairs
                      else 'control_conflict' if 'conflict' in pairs else 'unconfirmed')
            self.add(pattern, 'unknown', reason)

    def result(self, *, untimed=0):
        if untimed or not self.last:
            result = dict(finding='unknown', reason='untimed_items' if untimed else 'no_observations')
        elif self.changed or self.gap:
            result = dict(finding='unstable' if self.changed else 'unknown',
                          reason='inconsistent_observations' if self.changed else self.gap,
                          latest_finding=self.last['finding'])
        else:
            result = self.last
        summary, recommendation = _ADVICE[result['finding']]
        return dict(result, summary=summary, recommendation=recommendation)


def from_history(config, history, comparisons, connectivity):
    review = Diagnosis()
    for comparison, window in zip(comparisons, connectivity['windows'], strict=True):
        finding = window['finding']
        if finding == 'unknown':
            review.add(None, finding, window['reasons'][0])
            continue
        entries = [history[i - 1] for i in window['rows']]
        rows = [entry['row'] for entry in entries]
        # The saved independent HTTP control is a GET without custom headers.
        probes = [p for entry in entries for p in entry['control']['probes'] if p['kind'] == 'http']
        checked = {p['target'] for p in probes}
        profiles = [t for t in config['targets'] if t['url'] in checked]
        if any(item.get('method', 'GET') != 'GET' or item.get('headers') for item in (*profiles, *probes)):
            review.add(None, 'unknown', 'control_mismatch')
            continue
        if any(row_conflict(row, config['targets']) for row in rows):
            review.add(None, 'unknown', 'summary_conflict')
            continue
        pattern = finding
        details = dict(control_times=window['control_times'])
        if finding == 'target':
            index = comparison['target']
            status = next(s['status'] for s in rows[0]['samples'] if s['target'] == index)
            pattern = (finding, index, status)
            details.update(target=index, status=status)
        elif finding == 'path':
            failed = comparison['failed_rows']
            host = health._comparison_host(normalize_custom(history[failed[0] - 1]['row']['proxy']))
            pattern = (finding, host)
            details.update(failed_rows=failed)
        reason = 'dns_failed_tcp_passed' if finding == 'dns_failure' else 'direct_and_peers_agree'
        review.add(pattern, finding, reason, **details)
    return review.result()


def with_connectivity(selected, result):
    """Explain the selected job, preserving any earlier incidents in the timeline."""
    window = next(w for w in result['windows'] if w.get('selected'))
    return dict(_selected(selected, window), latest_window_fresh=window['latest_window_fresh'])


def _selected(selected, window):
    if window['finding'] in ('dns_failure', 'internet_connection'):
        review = Diagnosis()
        details = dict(control_times=window['control_times'])
        if window['finding'] == 'internet_connection':
            details.update(event=window['event'], control_times=window['supporting_control_times'])
        review.add(None, window['finding'], window['reasons'][0], **details)
        return review.result()
    if window['finding'] in ('target', 'gateway_response'):
        return dict(selected, control_times=window['control_times'])
    if window['event'] == 'recovery':
        return dict(selected, event='recovery', reason='all_paths_recovered',
                    summary='All measured paths and the direct check passed after a shared connection loss.')
    if window['finding'] == 'unknown' and (
            len(window['rows']) > 1 or 'unpaired_observations' in window['reasons']):
        reason = window['reasons'][0]
        if reason != 'insufficient_control_times':
            review = Diagnosis()
            review.add(None, 'unstable' if reason == 'inconsistent_observations' else 'unknown', reason)
            return review.result()
    return selected
