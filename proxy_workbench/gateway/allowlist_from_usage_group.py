"""Plan and apply an observed subset of one stopped group's existing policy."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import re
import stat

from proxy_workbench.base import local_files as corporate_bundle, route_policy
from proxy_workbench.desktop import host as desktop
from . import group_plan, group_ports
from .group_plan import PlanError
from proxy_workbench.base.maintenance import exclusive_lock


_EVENT = 'allowlist_from_usage.'
_BACKUP = re.compile(r'group-ports-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}(?:-[0-9]{1,2})?\.json')


def _regular(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise PlanError('unsafe_storage')
    return True


def _receipt(data, group, raw, stamp, original):
    # A backup never authorizes an arbitrary import. Bind it to this profile,
    # this group and the exact installed file, including its replacement stamp.
    return group_plan._plan_id(data, raw, dict(operation='usage-undo-v1', group=group, stamp=stamp,
                                              before=hashlib.sha256(original).hexdigest()))


def _undo_source(layout, group, raw, stamp):
    events = desktop.read_journal(layout, limit=desktop.JOURNAL_MAX_RECORDS)
    event = next((item for item in reversed(events) if isinstance(item, dict)
                  and (item.get('event') in (_EVENT + 'apply', _EVENT + 'rollback')
                       or item.get('event') == _EVENT + 'run' and 'receipt' in item)), {})
    name = event.get('backup')
    if (event.get('event') not in (_EVENT + 'apply', _EVENT + 'run')
            or not isinstance(name, str) or not _BACKUP.fullmatch(name)):
        raise PlanError('rollback_unavailable')
    data = layout.data
    path = group_plan._check_folder(data / group_plan.BACKUPS) / name
    if not _regular(path):
        raise PlanError('rollback_unavailable')
    original = path.read_bytes()
    if event.get('receipt') != _receipt(data, group, raw, stamp, original):
        raise PlanError('stale_rollback')
    return name, original


def _previous(layout, group, raw, stamp):
    _, original = _undo_source(layout, group, raw, stamp)
    # Never restore a whole backup or clear a policy. Plan only the old rules.
    previous = group_plan._loads(original)
    for item in previous['groups']:
        if item['id'] == group and 'route_policy' in item:
            return route_policy.Policy(item['route_policy']).document()
    raise PlanError('rollback_unavailable')


def _require_approval(args, report):
    if args.confirm != report['plan_id']:
        raise PlanError('stale_plan')
    if 'policy_id' in report and args.approve_policy is None:
        raise PlanError('policy_confirmation_required')
    if args.approve_policy != report.get('policy_id'):
        raise PlanError('stale_policy')


def _process(layout, command, args, review_usage):
    data, group = layout.data, args.group
    path = data / group_ports.CONFIG
    if not _regular(path):
        raise PlanError('unknown_group')
    stamp = group_ports._config_stamp(path)
    raw, current, held = group_plan._load(data)
    if group not in current:
        raise PlanError('unknown_group')
    # GroupPorts writes the current schema. Do not lose future top-level fields.
    doc = group_plan._loads(raw)
    if type(doc['schema']) is not int or set(doc) - {'schema', 'groups', 'reserved'}:
        raise PlanError('invalid_config')
    if 'route_policy' not in current[group]:
        raise PlanError('existing_policy_required')
    rollback = command.startswith('rollback')
    if rollback:
        review = dict(policy=_previous(layout, group, raw, stamp))
    else:
        policy = route_policy.Policy(current[group]['route_policy'])
        review = review_usage(policy)
        if not review['selected']:
            raise PlanError('selection_required')
        # Check the final policy at the write boundary too. No future review
        # format can silently introduce wildcards, address ranges or new grants.
        rules = route_policy.Policy(review['policy']).rules
        if len(rules) != review['selected'] or any(
                action != 'allow' or not isinstance(host, str) or '*' in host
                or route_policy.dry_run(policy, host, public_gateway=True)['action'] != 'allow'
                for host, action in rules):
            raise PlanError('not_eligible')
        if command == 'run':
            from .allowlist_from_usage_run import run_job
            return run_job(layout, args, current[group], review['policy'], raw, stamp)
    desired = dict(groups=[dict(id=group, destinations=review['policy'])])
    plan, _, _ = group_plan._compute(data, raw, current, desired)
    operation = 'rollback' if rollback else 'apply'
    plan_id = group_plan._plan_id(data, raw, dict(operation='usage-' + operation + '-v1',
                                                  group=group, stamp=stamp, review=review))
    report = dict(state='plan', operation=operation, group=group, port=current[group]['port'],
                  plan_id=plan_id, changes=plan['steps'], policy=review['policy'])
    if not rollback:
        selected = {rule['match'] for rule in review['policy']['rules']}
        counts = [item for item in review['candidates'] if item['host'] in selected]
        report.update(observed=review['observed'], skipped=review['skipped'], min_count=review['min_count'],
                      selected=review['selected'], counts=counts)
    if plan['steps']:
        report['destinations'] = plan['changes'][0]['changes']['destinations']
        report['policy_id'] = hashlib.sha256(b'usage-policy-v1\0' + plan_id.encode('ascii')).hexdigest()
    group_plan._require_stamp(path, stamp)
    if command.endswith('plan'):
        return report
    _require_approval(args, report)
    if (data / group_plan.BACKUPS).exists():
        group_plan._check_folder(data / group_plan.BACKUPS)
    # Reuse the group manager's locked replan, backup, verification and
    # compare-before-restore. Its inner IDs describe precisely this one edit.
    result = group_plan._apply_locked(data, desired, plan['plan_id'], plan.get('policy_id'), None)
    result.update(plan_id=plan_id, operation=operation, group=group)
    if result['applied']:
        fields = {}
        if not rollback:
            after_stamp = group_ports._config_stamp(path)
            after, groups, after_held = group_plan._read_config(data)
            expected = {**current, group: dict(current[group], route_policy=review['policy'])}
            if groups != expected or after_held != held:
                raise PlanError('config_changed')
            group_plan._require_stamp(path, after_stamp)
            fields.update(backup=result['backup'].split('/')[-1],
                          receipt=_receipt(data, group, after, after_stamp, raw))
        event = desktop.journal(layout, _EVENT + operation, **fields)
        try:
            result['journaled'] = event in desktop.read_journal(layout)
        except (ValueError, RecursionError):
            result['journaled'] = False
        result['rollback_available'] = not rollback and result['journaled']
    return result


def run(command, args, review_usage):
    if command in ('apply', 'rollback') and args.confirm is None:
        raise PlanError('confirmation_required')
    data = group_plan._check_folder(corporate_bundle.local_path(args.data))
    layout = desktop.resolve_layout(environ={desktop.DATA_ENV: str(data)})
    lock = data / group_plan.LOCK
    with ExitStack() as stack:
        # A preview on a fresh profile must not create even a lock file.
        if _regular(lock) or not command.endswith('plan'):
            try:
                stack.enter_context(exclusive_lock(lock))
            except RuntimeError:
                raise PlanError('gui_or_manager_busy') from None
        try:
            journal = desktop.journal_path(layout)
            _regular(journal)
            _regular(journal.with_name(journal.name + '.tmp'))
            return _process(layout, command, args, review_usage)
        except OSError:
            raise PlanError('storage_failed') from None
