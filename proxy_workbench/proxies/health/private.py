"""Private HTTPS history. Compare complete job observations, never continuation counters."""
import math
from itertools import groupby

from proxy_workbench.base import branding
from ..checks import engine as proxytool
from . import summary as health, https


class Period:
    """One bounded private job. Keep only signatures, original positions and times."""

    def __init__(self, conn, job, config, rules):
        self.targets = config['targets']
        self.access = {}
        self.positions = {}
        self.failures = [{} for _ in self.targets]
        self.first = self.end = self.newest = self.expires = None
        profile = config.get('request_profile')
        self.valid = (job.terminal and isinstance(profile, str) and profile in branding.REQUEST_PROFILES
                      and config.get('request_profile_digest') == branding.profile_digest(profile))
        if not self.valid:
            return
        # The queue's default access is a consumer identity. Each observation
        # also has a credential-free identity specific to the endpoint.
        rows = conn.execute("""
            SELECT i.endpoint_id, o.access_id, o.access_revision, e.canonical, m.added_at
            FROM job_item i JOIN endpoints e ON e.id=i.endpoint_id
            JOIN membership m ON m.endpoint_id=i.endpoint_id AND m.collection_id=?
            JOIN observations o ON o.id=i.observation_id AND o.job_id=i.job_id AND o.endpoint_id=i.endpoint_id
            WHERE i.job_id=? AND i.state='done' AND i.error_code IS NULL
              AND o.started_at>=? AND o.finished_at<=?""",
            (job.collection_id, job.id, job.created_at, job.finished_at))
        for endpoint, access, revision, address, added in rows:
            if not health._timestamp(added) or added > job.created_at or rules.match(address):
                self.valid = False
                break
            self.access[endpoint] = access, revision

    def add(self, position, row, reasons, reports, finished):
        if not self.valid or position is None:
            return
        try:
            values = https.service_outcomes(row, reports, self.targets, reasons=reasons)
        except (ValueError, KeyError, TypeError, IndexError, OverflowError):
            self.valid = False
            return
        at = row['checked_at']
        if not health._timestamp(finished) or finished < at:
            self.valid = False
            return
        self.first = min(self.first or at, at)
        self.newest = max(self.newest or at, at)
        self.end = max(self.end or finished, finished)
        until = row['valid_until']
        self.expires = min(self.expires or until, until)
        endpoint = row['endpoint_id']
        self.positions[endpoint] = position
        for failures, value in zip(self.failures, values):
            if value:
                failures[endpoint] = value

    def complete(self, report):
        total = report['total']
        return (self.valid and total >= proxytool.TARGET_OUTAGE_HOSTS
                and report['target_hosts'] == len(self.targets)
                and len(self.access) == len(self.positions) == total
                and self.positions.keys() == self.access.keys()
                and len(report['windows']) == 1 and not report['omitted_windows']
                and report['windows'][0]['endpoint_hosts'] == total
                and self.end - self.first <= proxytool.TARGET_OUTAGE_WINDOW_S and self.end < self.expires)

    def timeout_service(self, report):
        """One service timed out on some or all paths. Every other service passed."""
        failed = [i for i, paths in enumerate(self.failures) if paths]
        if len(failed) != 1 or len(self.targets) < 2 or not self.complete(report):
            return None
        index = failed[0]
        if all(value[0] == 'connection' and value[1] in health._PRE_HTTP_TIMEOUTS
               for value in self.failures[index].values()):
            return index + 1

    def signature(self, index):
        failed = self.failures[index]
        if not failed:
            return 'passed'
        if len(set(failed.values())) != 1:
            return 'unknown'
        if len(failed) == 1:
            return 'repeated_path'
        if len(self.targets) > 1 and not any(paths for i, paths in enumerate(self.failures) if i != index):
            return 'repeated_service'
        if len(self.targets) > 1 and all(paths.keys() == self.positions.keys() for paths in self.failures):
            return 'repeated_shared'
        return 'unknown'


_SUMMARIES = {
    'unknown': 'Too few comparable jobs or the failures differ.',
    'passed': 'Every path passed in the compared jobs.',
    'paths_recovered': 'Every path passed after an earlier failure on the same set of paths.',
    'repeated_path': 'The same path repeatedly failed while the other paths passed.',
    'repeated_service': 'This service repeatedly failed on the same paths while other services passed.',
    'repeated_shared': 'All services repeatedly failed on every proxy path.',
}


def describe(periods, index):
    """Newest first. Never bridge a changed path, a missing job or a different refusal."""
    if len(periods) < 2:
        return dict(finding='unknown', summary=_SUMMARIES['unknown'])
    latest = periods[0]
    failures = latest.failures[index]
    kind = latest.signature(index)
    consecutive = 1
    for earlier in periods[1:]:
        if earlier.failures[index] != failures or earlier.signature(index) != kind:
            break
        consecutive += 1
    finding = kind
    if kind == 'passed' and consecutive < len(periods):
        finding = 'paths_recovered' if periods[consecutive].signature(index) != 'unknown' else 'unknown'
    elif consecutive < 2:
        finding = 'unknown'
    result = dict(finding=finding, summary=_SUMMARIES[finding],
                  failed_paths=[len(p.failures[index]) for p in reversed(periods)])
    if finding != 'unknown':
        result['consecutive'] = consecutive
        if finding == 'repeated_path':
            result['failed_item'] = latest.positions[next(iter(failures))]
        if failures:
            failure = next(iter(failures.values()))
            if failure[0] == 'http':
                result['http_status'] = failure[1]
    return result


_EPISODE_SUMMARIES = {
    'passed': 'Every saved path passed for this service.',
    'first_failure': 'No earlier recovered pattern is available for comparison.',
    'different_failure': 'This failure differs from the earlier recovered patterns. See changes in the last episode.',
    'recurrence': 'The same failure returned on the same paths after all paths passed for this service.',
    'recovered': 'All paths passed for this service after a consistent failure.',
    'unknown': 'The failures do not establish a single pattern for this interval.',
}


def failure_spans(periods, index):
    """Split at a complete pass. A changing failure invalidates the whole span."""
    # Ordinals follow failed_paths. Path identity is already fixed by the
    # whole-queue access map. Only display positions in the selected queue.
    jobs = enumerate(reversed(periods), 1)
    for failed, group in groupby(jobs, lambda item: bool(item[1].failures[index])):
        if not failed:
            continue
        first, period = next(group)
        failures = period.failures[index]
        kind = period.signature(index)
        last = first
        for last, later in group:
            if later.failures[index] != failures or later.signature(index) != kind:
                kind = 'unknown'
        yield first, last, kind, failures


def _recurrence(periods, index, fresh_jobs, *, desktop=False):
    """Match only uniform failure episodes separated by a complete service pass."""
    if len(periods) < 2:
        return dict(finding='unknown', evidence='insufficient_jobs',
                    summary='At least two comparable jobs are needed to trace failures.')

    episodes = []
    recovered = {}
    previous = None
    finding = 'passed'
    for first, last, kind, failures in failure_spans(periods, index):
        episode = dict(first_job=first, last_job=last)
        episodes.append(episode)
        if kind == 'unknown':
            # Do not link a matching subset through a conflicting interval.
            episode['scope'] = 'mixed'
            recovered.clear()
            previous = None
            finding = 'unknown'
            continue

        outcome = next(iter(failures.values()))
        episode.update(scope=kind.removeprefix('repeated_'), stage=outcome[0], failed_paths=len(failures))
        if kind == 'repeated_path':
            episode['failed_item'] = periods[0].positions[next(iter(failures))]
        if outcome[0] == 'http':
            episode['http_status'] = outcome[1]
        elif desktop and outcome[0] == 'connection' and outcome[1] in health._PRE_HTTP_TIMEOUTS:
            episode['timeout'] = True

        # A known signature requires the same outcome on every failed path.
        identity = kind, frozenset(failures), outcome
        if identity in recovered:
            episode['returned_from'] = recovered[identity]
            finding = 'recurrence'
        elif previous:
            episode['changes'] = [name for name, old, new in zip(('scope', 'paths', 'result'), previous, identity)
                                  if old != new]
            finding = 'different_failure'
        else:
            finding = 'first_failure'
        if last < len(periods):
            # groupby can end a failure span only on a full pass or at the selection.
            episode['recovered_job'] = last + 1
            recovered[identity] = first
            previous = identity
            finding = 'recovered'

    evidence = 'historical' if fresh_jobs < len(periods) else 'proxy_paths'
    summary = _EPISODE_SUMMARIES[finding]
    if evidence == 'historical':
        summary = 'Historical observations. ' + summary
    return dict(finding=finding, evidence=evidence, summary=summary, episodes=episodes,
                recoveries=sum('recovered_job' in e for e in episodes),
                recurrences=sum('returned_from' in e for e in episodes))


def attach(result, periods, now, *, include_recurrence=False, desktop_recurrence=False):
    coverage = dict(jobs=len(periods), paths=result['queue']['total'], direct_confirmed=False)
    if periods:
        coverage.update(oldest_age_s=math.ceil(now - periods[-1].first),
                        newest_age_s=math.floor(now - periods[0].newest),
                        fresh_jobs=sum(now < p.expires and now - p.first <= proxytool.TARGET_OUTAGE_WINDOW_S
                                       for p in periods))
    if len(periods) < 2:
        coverage['summary'] = 'No comparable earlier job. The selected queue totals stand alone.'
    else:
        coverage['summary'] = (f"Compared {len(periods)} saved jobs on the same {coverage['paths']} proxy paths. "
                               "Failed path counts run from oldest to newest. No direct checks confirm a cause.")
    if desktop_recurrence and len(periods) >= 2:
        # The earliest comparison can expire before the selected queue.
        deadline = min(min(p.expires, p.first + proxytool.TARGET_OUTAGE_WINDOW_S) for p in periods)
        coverage['fresh_ms'] = max(0, math.floor(1000 * (deadline - now)))
    result['history'] = coverage
    for index, service in enumerate(result['services']):
        service['history'] = describe(periods, index)
        if include_recurrence or desktop_recurrence:
            service['history']['recurrence'] = _recurrence(
                periods, index, coverage.get('fresh_jobs', 0), desktop=desktop_recurrence)
