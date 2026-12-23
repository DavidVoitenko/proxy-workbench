"""Estimate a durable run from committed counters, never from individual addresses."""
from __future__ import annotations

from collections.abc import Mapping
import math


def _count(value):
    return value if type(value) is int and 0 <= value < 2**63 else None


def _seconds(value):
    return value if type(value) in (int, float) and 0 <= value < 2**63 else None


def _eta(units, rate):
    if rate:
        seconds = units / rate
        if math.isfinite(seconds):
            return round(seconds, 3), None
    return None, 'insufficient_samples'


def _staged_estimate(filters, saved, state, *, goal_met):
    """Estimate time to the last reviewed line, independently of check progress."""
    from .run_inputs import progress

    data = progress(filters['local_inputs'], filters.get('staged_candidates'), saved)
    if data is None:
        return None

    # Only complete files and committed line boundaries advance the numerator.
    # A retry can increase both charged bytes and elapsed time without advancing it.
    remaining = data['bytes_remaining']
    rows = data.get('candidates_saved')
    active = _seconds(saved.get('seconds'))
    rate = row_rate = None
    samples = rows if rows is not None else data['inputs_done']
    if active and samples >= 2:
        rate = data['bytes_saved'] / active
        if not math.isfinite(rate):
            rate = None
        elif rows is not None:
            row_rate = rows / active

    budget = filters.get('collect_budget', {})
    limited = not isinstance(budget, Mapping) or 'max_bytes' in budget
    cap = _count(budget.get('max_bytes')) if isinstance(budget, Mapping) else None
    left = shortfall = None
    if cap is not None:
        spent = _count(saved.get('bytes')) if saved else 0
        balance = saved.get('budget_remaining', {})
        if spent is not None and spent <= cap and isinstance(balance, dict):
            if 'bytes' not in balance or _count(balance['bytes']) == cap - spent:
                left = cap - spent
                shortfall = max(0, remaining - left)

    eta = reason = None
    if not remaining:
        eta = 0
    elif shortfall:
        reason = 'insufficient_byte_budget'
    elif saved.get('stop_reason') in ('E_LIMIT_BUDGET', 'DEADLINE_EXCEEDED'):
        reason = 'budget_exhausted'
    elif state == 'paused':
        reason = 'paused'
    elif state != 'running':
        reason = 'not_running'
    elif saved.get('queue_ready') is True or goal_met:
        reason = 'read_stopped'
    elif limited and left is None:
        reason = 'awaiting_checkpoint'
    elif not rate:
        reason = 'insufficient_samples'
    else:
        # Reserve zero for a confirmed EOF, even for a very short tail.
        eta = max(0.001, round(remaining / rate, 3))

    return dict(data, active_s=active, bytes_per_s=rate, candidates_per_s=row_rate,
                budget_bytes_remaining=left, budget_shortfall_bytes=shortfall,
                eta_read_s=eta, eta_read_reason=reason)


def estimate(job, execution, collection, counts, *, current):
    """Report the last measured active segment totals. Paused wall time never enters the rate."""
    filters = job.scope.filters
    state = job.state
    if job.cli_owned and execution.get('state') in ('running', 'paused', 'succeeded', 'partial'):
        # The persisted job state describes the first batch. A later batch
        # can still be active or paused after that first job succeeded.
        state = execution['state']
    target = _count(filters.get('want')) or None
    unit = filters.get('count_what', 'endpoint')
    if unit not in ('endpoint', 'ip', 'exit'):
        unit = None
    checked = _count(execution.get('checked'))
    pending = _count(execution.get('pending'))
    found = _count(execution.get('found')) if target and unit else None
    remaining = max(0, target - found) if found is not None else None
    active = _seconds(execution.get('seconds'))
    staged = None
    complete = collection.get('queue_ready') is True
    if job.cli_owned:
        complete = execution.get('collection_done') is True
    elif filters.get('local_inputs'):
        # Staged runs have zero remote sources even in the middle of a file.
        staged = _staged_estimate(filters, collection, state, goal_met=current and remaining == 0)
        if filters.get('check_as_collected') is True and staged and not staged['bytes_remaining']:
            complete = True
    elif filters.get('check_as_collected') is True:
        total = _count(collection.get('sources_total'))
        if total is not None and _count(collection.get('sources_done')) == total:
            complete = True
    # Legacy jobs can lack the split. A run that explicitly disabled reuse
    # has no cached verdicts, including in checkpoints from earlier versions.
    new = _count(counts.get('new_checks'))
    reused = _count(counts.get('reused_checks'))
    if checked == 0 or filters.get('reuse_fresh') is False:
        new, reused = checked, 0 if checked is not None else None
    elif new is None or reused is None or new + reused != checked:
        new = reused = None
    rate = new / active if new is not None and active else None
    if rate is not None and not math.isfinite(rate):
        rate = None

    reason = None
    if job.cli_owned and not execution:
        reason = 'cli_batch_journal'
    elif state == 'paused':
        reason = 'paused'
    elif state != 'running':
        reason = 'not_running'
    elif not complete:
        reason = 'collecting'
    elif not current or checked is None or pending is None:
        reason = 'awaiting_checkpoint'
    elif not rate or new < 2:
        reason = 'insufficient_samples'

    queue_eta, queue_reason = None, reason
    if pending == 0 and complete and current:
        queue_eta, queue_reason = 0, None
    elif not reason:
        queue_eta, queue_reason = _eta(pending, rate)

    goal_eta, goal_reason = None, reason
    if not target:
        goal_reason = 'no_goal'
    elif remaining == 0:
        goal_eta, goal_reason = 0, None
    elif not reason:
        if found is None:
            goal_reason = 'awaiting_checkpoint'
        elif remaining > pending:
            goal_reason = 'target_unreachable'
        elif not found:
            goal_reason = 'no_matches'
        else:
            # Yield is the observed number of requested units per verdict.
            goal_eta, goal_reason = _eta(remaining, rate * (found / checked))

    result = dict(state=state, checked=checked, pending=pending, requested=target, count_what=unit,
                  found=found, remaining=remaining, active_s=active, checks_per_s=rate,
                  new_checks=new, reused_checks=reused,
                  new_share=new / checked if checked and new is not None else None,
                  reused_share=reused / checked if checked and reused is not None else None,
                  eta_goal_s=goal_eta, eta_goal_reason=goal_reason,
                  eta_queue_s=queue_eta, eta_queue_reason=queue_reason)
    if staged is not None:
        result['staged'] = staged
    return result


def main(argv=None):
    """Read the same committed estimate as the jobs API without starting a worker."""
    import argparse
    import json
    from pathlib import Path
    from proxy_workbench.web.api import server as api, v1 as apiv1
    from . import store as jobs

    parser = argparse.ArgumentParser(prog='proxy-workbench run-eta', allow_abbrev=False,
                                     description='Inspect saved check and staged TXT read forecasts.')
    parser.add_argument('--data', type=Path, required=True, help='local Workbench data directory')
    parser.add_argument('--job', required=True, help='run job identifier')
    args = parser.parse_args(argv)
    try:
        with api.WorkbenchService(args.data)._job_reader() as store:
            if store is None:
                raise jobs.JobNotFound()
            result = store.run_eta(args.job)
    except (OSError, ValueError, jobs.JobError, apiv1.ApiError):
        print(json.dumps({'error':'run_eta_unavailable'}))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0
