"""Private HTTPS history. Compare complete job observations, never continuation counters."""
import math

from . import branding, proxytool, target_health as health, target_health_https as https


def _outcomes(row, reasons, reports, targets):
    """Reuse the HTTPS evidence rules. Repetition here comes from distinct jobs."""
    https._check_row(row)
    samples = [[] for _ in targets]
    for sample in row['samples']:
        samples[sample['target']].append(sample)
    outcomes = []
    for index, (report, target, group) in enumerate(zip(reports, targets, samples)):
        if not report['complete'] or target['method'] != 'GET':
            raise ValueError
        if report['finding'] == 'connection':
            signal, _ = health._local_signals(dict(row=row), target, report, minimum=1)
            summary = row['probe_targets'][index]
            code, stage = summary['code'], summary['stage']
            if (signal != 'connection' or not code or not stage or len(report['counts']) != 1
                    or any(s.get('error_code') != code or s.get('error_stage') != stage for s in group)
                    or any(s.get('wire') or s.get('headers_sent') or s.get('bytes') for s in (summary, *group))):
                raise ValueError
            # Keep raw transport markers internal, including when comparing jobs.
            outcomes.append(('connection', code, stage))
        else:
            passed = index in reasons.get('valid', ()) or index in reasons.get('expired', ())
            phase, status = https._path(row, target, 'passed' if passed else None, index, group)
            outcomes.append(None if phase == 'none' else (phase, status))
    return outcomes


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
            values = _outcomes(row, reasons, reports, self.targets)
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


def attach(result, periods, now):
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
    result['history'] = coverage
    for index, service in enumerate(result['services']):
        service['history'] = describe(periods, index)
