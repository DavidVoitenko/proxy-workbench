"""Read-only positions for a saved queue and uncovered checks after a recovery."""
from collections import defaultdict

from . import target_health as health, target_health_diagnosis as diagnosis
from .proxytool import row_fresh


MAX_ITEMS = 4096


class Queue:
    """Keep only bounded position and reason codes. Never retain a row or a URL."""

    def __init__(self, targets, now):
        self.targets = targets
        self.now = now
        self.groups = defaultdict(list)

    def gap(self, position, reason):
        if position <= MAX_ITEMS:
            self.groups[reason, tuple(range(len(self.targets)))].append(position)

    def reasons(self, row, signals, reports):
        """Classify a saved entry independently of which queue made the requests."""
        reasons = defaultdict(list)
        conflict = diagnosis.row_conflict(row, self.targets, reports=reports)
        for index, (signal, report) in enumerate(zip(signals, reports)):
            if signal == 'incomplete' and report['complete'] and report['planned'] == 1:
                signal = 'insufficient_attempts'
            # One full, successful attempt can still be in date. It cannot
            # corroborate an outage or supply the repeat required for recovery.
            if signal == 'insufficient_attempts' and report['finding'] == 'passed':
                try:
                    signal, _ = health._local_signals(dict(row=row), self.targets[index],
                                                      dict(report, control='missing'), minimum=1)
                except (ValueError, KeyError, TypeError, OverflowError):
                    signal = 'conflict'
            if report['finding'] == 'http_4xx' and all(
                    s.get('status') == 403 for s in row['samples'] if s['target'] == index):
                signal = 'http_403'
            elif report['finding'] == 'rate_limit':
                signal = 'rate_limit'
            elif signal == 'passed':
                if conflict:
                    signal = 'summary_conflict'
                else:
                    signal = 'valid' if row_fresh(row, self.now) else 'expired'
            reasons[signal].append(index)
        return reasons

    def add(self, position, row, signals, reports, *, digest=None, finished=None):
        if position > MAX_ITEMS and digest is None:
            return
        reasons = self.reasons(row, signals, reports)
        if digest is not None:
            digest.add(position, row, reasons, reports, finished)
        if position > MAX_ITEMS:
            return
        for reason, targets in reasons.items():
            self.groups[reason, tuple(targets)].append(position)

    def result(self, report, records, stop):
        selected = []
        for (reason, targets), items in sorted(self.groups.items()):
            if reason == 'pending' and not stop:
                reason = 'untimed'
            if reason == 'pending' and stop in ('E_LIMIT_BUDGET', 'DEADLINE_EXCEEDED'):
                reason = 'budget'
            selected.append(dict(reason=reason, targets=list(targets), items=sorted(items)))
        status, recheck = _after_recovery(report, records, len(self.targets))
        return dict(selected=selected, omitted_items=max(0, report['total'] - MAX_ITEMS),
                    recovery=status, recheck=recheck, checks=sum(len(g['items']) * len(g['targets']) for g in recheck))


def _after_recovery(report, records, width):
    """A positive recommendation requires unbroken, comparable whole-job evidence."""
    history = report.get('connectivity')
    if not history:
        return 'not_compared', []
    windows = history['windows']
    latest = windows[-1]
    if history.get('stopped_at') or not latest.get('selected'):
        return 'ambiguous', []
    if latest['finding'] != 'passed':
        return 'unconfirmed', []
    if not latest['latest_window_fresh']:
        return 'stale', []

    # Read backwards. Every qualifying job covers every service through
    # every endpoint in its queue. Its most recent occurrence therefore
    # supersedes older failures even if its queue position has changed.
    seen = set()
    groups = []
    previous = None
    for window in reversed(windows):
        cause = window['finding']
        if cause == 'passed':
            previous = None
        elif cause in ('internet_connection', 'dns_failure', 'target'):
            signature = cause, window.get('target'), window.get('status')
            if previous and previous != signature:
                return 'ambiguous', []
            previous = signature
        else:
            return 'ambiguous', []
        for job in reversed(window['rows']):
            record = records[job - 1]
            positions = record.get('positions')
            if not positions or not record['direct']:
                return 'ambiguous', []
            items = sorted(position for endpoint, position in positions.items() if endpoint not in seen)
            seen.update(positions)
            if len(seen) > MAX_ITEMS:
                return 'too_many', []
            if items and cause != 'passed':
                targets = [window['target']] if cause == 'target' else list(range(width))
                groups.append(dict(job=job, recent=record['recent'], items=items, targets=targets, reason=cause))
    if all(window['finding'] == 'passed' for window in windows):
        return 'no_failure', []
    return ('uncovered' if groups else 'covered'), groups
