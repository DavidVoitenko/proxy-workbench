"""CLI commands for managing schedules and parsing run windows.

Resolve helpers through proxytool at call time to preserve existing overrides.
"""
from __future__ import annotations

import dataclasses
from datetime import datetime
import math
import time
from zoneinfo import ZoneInfo


def scheduler_error():
    from proxy_workbench.proxies.jobs import schedule as scheduler
    return scheduler.ScheduleError


def parse_window(value):
    """``HH:MM-HH:MM`` as local wall-clock minutes; the module owns the bounds."""
    from proxy_workbench.proxies.jobs import schedule as scheduler
    from proxy_workbench.proxies.checks.engine import _hhmm

    start, _, end = str(value).partition('-')
    return scheduler.Window(_hhmm(start, 'start'), _hhmm(end, 'end'))


def _hhmm(value, label):
    from proxy_workbench.proxies.jobs import schedule as scheduler

    return scheduler.parse_hhmm(str(value), label)


def _proposal(args, schedule_id, now):
    from proxy_workbench.proxies.jobs import schedule as scheduler
    from proxy_workbench.proxies.checks.engine import WorkbenchError, parse_window, tr

    if not math.isfinite(args.interval) or now + args.interval * 60 <= now:
        raise WorkbenchError(tr('Укажите конечный положительный интервал в минутах.',
                                'Use a finite positive interval in minutes.'), 'E_VALIDATION_FIELD')
    windows = ()
    if args.window is not None:
        try:
            windows = (parse_window(args.window),)
        except (ValueError, scheduler.ScheduleError) as exc:
            raise WorkbenchError(tr(f'Окно запуска неверно: {exc}',
                                    f'the run window is invalid: {exc}'), 'E_VALIDATION_FIELD') from None
    return scheduler.ScheduleSpec(
        id=schedule_id, interval_minutes=args.interval, timezone=args.timezone, windows=windows,
        budgets=scheduler.Budgets(requests=args.budget_requests, bytes=args.budget_bytes))


def _forecast(spec, state, now, limit):
    """Replay only this calendar on a detached store. No job or notification leaves it."""
    from proxy_workbench.proxies.jobs import schedule as scheduler

    store = scheduler.InMemoryScheduleStore()
    store.save_spec(spec)
    store.save_state(spec.id, dataclasses.replace(state, counters=dataclasses.replace(state.counters)))
    signal = (scheduler.PowerSignal.unknown() if spec.power == scheduler.PowerPolicy()
              else scheduler.read_system_signal())
    engine = scheduler.Scheduler(store, power_reader=lambda: signal)
    zone = ZoneInfo(spec.timezone)
    runs = []
    reason = None
    reset_at = None
    # A wake-up (window opens, quiet hours end) is a chance to ask the
    # engine again, never evidence of a run. Bound contradictory windows.
    for _ in range(limit * 3 + scheduler.MAX_WINDOW_JUMPS):
        report = engine.tick(now)
        decision = report.decisions[0]
        reason = reason or decision.reason
        if report.run_requests:
            # The job runner, after the calendar, enforces remaining amounts
            # without spending the reserve for already in-flight work.
            budget = engine.ledger(spec.id, spec, now).snapshot()
            axes = (budget.requests, budget.bytes, budget.seconds)
            if any(axis.remaining <= 0 for axis in axes):
                reason = scheduler.REASON_BUDGET_DENIED
                if all(axis.limit != 0 for axis in axes):
                    reset_at = budget.reset_at
                break
            runs.append({'at': now, 'local': datetime.fromtimestamp(now, zone).isoformat()})
            if len(runs) == limit:
                break
        if decision.action == 'run' or decision.reason == scheduler.REASON_NOT_DUE:
            following = decision.next_run_at
        else:
            following = decision.resume_at
        # A DST transition can be returned as an opening even when the
        # local clock skipped the whole window. Ask for a calendar candidate
        # if the boundary cannot advance time, then verify it with tick().
        if decision.reason == scheduler.REASON_WINDOW_CLOSED and (following is None or following <= now):
            following = engine.plan(spec, engine.state(spec.id), now).next_at
        if following is None or following <= now:
            if not runs:
                reason = decision.reason
            break
        now = following
    else:
        if not runs:
            reason = scheduler.REASON_NO_SLOT
    return dict(id=spec.id, timezone=spec.timezone, reason=reason, runs=runs,
                next_at=runs[0]['at'] if runs else None, next_local=runs[0]['local'] if runs else None,
                budget_reset_at=reset_at)


def _plan_text(result, preview):
    from proxy_workbench.proxies.checks.engine import tr

    zone = result['timezone']
    name = result['id']
    heading = tr('Предпросмотр', 'Preview') if preview else tr('Расписание', 'Schedule')
    label = '' if preview and name == 'preview' else f' {name}'
    lines = [f'{heading}{label} ({zone})']
    if result['runs']:
        if result['reason'] == 'window_closed':
            lines.append(tr('Сейчас окно закрыто.', 'The window is currently closed.'))
        elif result['reason'] == 'paused_quiet_hours':
            lines.append(tr('Сейчас тихие часы.', 'Quiet hours are in effect.'))
        if preview:
            lines.extend(f"  {row['local']}" for row in result['runs'])
        else:
            lines.append(tr('Следующий запуск по плану', 'Next planned run') + ' ' + result['next_local'])
    else:
        reasons = {
            'disabled': tr('Расписание выключено.', 'Schedule disabled.'),
            'paused_user': tr('Расписание приостановлено.', 'Schedule paused.'),
            'paused_quiet_hours': tr('Тихие часы.', 'Quiet hours.'),
            'paused_budget': tr('Пауза по бюджету.', 'Paused by budget policy.'),
            'budget_denied': tr('Бюджет исчерпан.', 'Budget exhausted.'),
            'paused_battery': tr('Пауза при работе от батареи.', 'Paused on battery.'),
            'paused_metered': tr('Пауза в лимитной сети.', 'Paused on a metered connection.'),
            'window_closed': tr('Окно закрыто.', 'Window closed.'),
            'no_slot_in_window': tr('В окне не найдено времени запуска.', 'No run found in the window.'),
        }
        lines.append(reasons.get(result['reason'], tr('Время запуска неизвестно.', 'Run time unknown.')))
        if result['budget_reset_at'] is not None:
            stamp = datetime.fromtimestamp(result['budget_reset_at'], ZoneInfo(zone)).isoformat()
            lines.append(tr('Обновление бюджета', 'Budget resets at') + ' ' + stamp)
    return '\n'.join(lines)


def _show_plan(args, spec, state, now, preview=False):
    from proxy_workbench.proxies.checks.engine import WorkbenchError, emit, tr

    limit = (args.limit or 5) if preview else 1
    if not 1 <= limit <= 100:
        raise WorkbenchError(tr('Для --limit укажите от 1 до 100.', 'Use --limit from 1 to 100.'),
                             'E_VALIDATION_FIELD')
    result = _forecast(spec, state, now, limit)
    text = _plan_text(result, preview)
    if preview:
        result['preview'] = True
        if spec.budgets.limited and result['runs']:
            text += tr('\nПлан предполагает достаточный остаток бюджета.',
                       '\nThe plan assumes sufficient remaining budget.')
    else:
        if (state.activated_at is None and state.last_run_at is None and spec.interval_s
                and result['runs']):
            result['assumed_activation_at'] = now
            text += tr('\nРасчёт для активации сейчас.', '\nEstimate assumes activation now.')
        del result['runs']
    return emit(args, result, text)


def _cmd_schedule(workbench, args, action):
    """``schedule list|preview|add|remove|enable|disable|next``."""
    from proxy_workbench.proxies.jobs import schedule as scheduler
    from proxy_workbench.proxies.checks.engine import WorkbenchError, emit, tr

    schedule_id = args.name or (args.items[1] if len(args.items) > 1 else '')
    if action == 'preview':
        now = time.time() if workbench is None else workbench.clock()
        spec = _proposal(args, schedule_id or 'preview', now)
        return _show_plan(args, spec, scheduler.ScheduleState(), now, preview=True)

    engine = scheduler.Scheduler(workbench.schedules(), clock=workbench.clock)
    if action in ('', 'list'):
        rows, lines = [], []
        for item in engine.list():
            rows.append(dict(id=item.id, kind=item.kind, enabled=item.enabled,
                             interval_minutes=item.interval_minutes, timezone=item.timezone))
            status = tr('вкл', 'enabled') if item.enabled else tr('выкл', 'disabled')
            if item.kind == scheduler.KIND_INTERVAL:
                cadence = tr(f'каждые {item.interval_minutes:g} мин', f'every {item.interval_minutes:g} min')
            else:
                cadence = ', '.join(scheduler.format_hhmm(slot.at) for slot in item.slots)
            lines.append(f'{item.id} {cadence} ({item.timezone}) {status}')
        return emit(args, rows, '\n'.join(lines) or tr('Расписаний нет.', 'no schedules'))
    if not schedule_id:
        raise WorkbenchError(tr('Укажите расписание: --name ИД', 'name the schedule: --name ID'),
                             'E_VALIDATION_FIELD')
    if action == 'add':
        now = workbench.clock()
        spec = engine.add(_proposal(args, schedule_id, now))
        state = engine.state(spec.id)
        # Keep the first interval anchored across independent CLI invocations.
        if state.activated_at is None:
            state.activated_at = now
            engine.store.save_state(spec.id, state)
        return _show_plan(args, spec, state, now)
    if action in ('remove', 'delete'):
        if not engine.remove(schedule_id):
            raise WorkbenchError(tr(f'Расписание не найдено: {schedule_id}',
                                    f'schedule not found: {schedule_id}'), 'E_STATE_NOT_FOUND')
        return emit(args, {'id': schedule_id, 'removed': True}, tr(f'Расписание {schedule_id} удалено.',
                                                                    f'schedule {schedule_id} removed.'))
    if action not in ('enable', 'disable', 'next'):
        raise WorkbenchError(tr(f'Неизвестное действие schedule: {action}',
                                f'unknown schedule action: {action}'))
    spec = engine.get(schedule_id)
    if spec is None:
        raise WorkbenchError(tr(f'Расписание не найдено: {schedule_id}',
                                f'schedule not found: {schedule_id}'))
    if action == 'next':
        return _show_plan(args, spec, engine.state(schedule_id), workbench.clock())
    # The stored setting and the runtime pause both survive a restart.
    enabled = action == 'enable'
    engine.store.save_spec(dataclasses.replace(spec, enabled=enabled))
    if enabled:
        engine.resume(schedule_id)
    else:
        engine.pause(schedule_id)
    return emit(args, {'id': schedule_id, 'action': action}, tr(f'Расписание {schedule_id}: {action}',
                                                               f'schedule {schedule_id}: {action}'))
