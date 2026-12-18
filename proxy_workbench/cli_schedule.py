"""CLI commands for managing schedules and parsing run windows.

Resolve helpers through proxytool at call time to preserve existing overrides.
"""
from __future__ import annotations


def scheduler_error():
    from . import scheduler
    return scheduler.ScheduleError


def parse_window(value):
    """``HH:MM-HH:MM`` as local wall-clock minutes; the module owns the bounds."""
    from . import scheduler
    from .proxytool import _hhmm

    start, _, end = str(value).partition('-')
    return scheduler.Window(_hhmm(start, 'start'), _hhmm(end, 'end'))


def _hhmm(value, label):
    text = str(value).strip()
    hours, _, minutes = text.partition(':')
    if not hours.isdigit() or not minutes.isdigit():
        raise ValueError(f'{label}: ожидается ЧЧ:ММ, получено {text!r}')
    return int(hours) * 60 + int(minutes)


def _cmd_schedule(workbench, args, action):
    """``schedule list|add|remove|enable|disable|next`` -- F15."""
    from . import scheduler
    from .proxytool import WorkbenchError, emit, parse_window, tr

    engine = scheduler.Scheduler(workbench.schedules(), clock=workbench.clock)
    if action in ('', 'list'):
        rows = [{'id': item.id, 'kind': item.kind, 'enabled': item.enabled,
                 'interval_minutes': item.interval_minutes, 'timezone': item.timezone}
                for item in engine.list()]
        return emit(args, rows, '\n'.join(
            f"{row['id']} {row['kind']} каждые {row['interval_minutes']} мин {'вкл' if row['enabled'] else 'выкл'}"
            for row in rows) or tr('Расписаний нет.', 'no schedules'))
    schedule_id = args.name or ((args.items or ['', ''])[1] if len(args.items) > 1 else '')
    if action == 'add':
        if not schedule_id:
            raise WorkbenchError(tr('Укажите имя расписания: --name ИМЯ', 'name the schedule: --name NAME'))
        windows = ()
        if args.window:
            try:
                windows = (parse_window(args.window),)
            except (ValueError, scheduler.ScheduleError) as exc:
                raise WorkbenchError(tr(f'Окно запуска неверно: {exc}',
                                        f'the run window is invalid: {exc}'), 'E_VALIDATION_FIELD') from None
        # The store owns the serialisation: the schedule is given as the plain
        # mapping its schema defines, never as a runtime object.
        payload = {'id': schedule_id, 'kind': 'interval', 'interval_minutes': args.interval,
                   'timezone': args.timezone,
                   'budgets': {'requests': args.budget_requests, 'bytes': args.budget_bytes}}
        if windows:
            payload['windows'] = [window.to_dict() for window in windows]
        spec = engine.add(payload)
        plan = engine.plan(spec, engine.state(spec.id), workbench.clock())
        return emit(args, {'id': spec.id, 'next_at': plan.next_at, 'timezone': spec.timezone},
                    tr(f'Расписание {spec.id}: следующий запуск в {spec.timezone}',
                       f'schedule {spec.id}: next run in {spec.timezone}'))
    if not schedule_id:
        raise WorkbenchError(tr('Укажите расписание: --name ИД', 'name the schedule: --name ID'))
    if action in ('remove', 'delete'):
        engine.remove(schedule_id)
        return emit(args, {'id': schedule_id, 'removed': True}, tr(f'Расписание {schedule_id} удалено.',
                                                                    f'schedule {schedule_id} removed.'))
    if action in ('enable', 'disable'):
        # ``enabled`` is the stored setting; ``pause``/``resume`` are the runtime
        # state.  Disabling a schedule must survive a restart, so it is written
        # to the spec, not only to the in-memory state.
        import dataclasses
        spec = next((item for item in engine.list() if item.id == schedule_id), None)
        if spec is None:
            raise WorkbenchError(tr(f'Расписание не найдено: {schedule_id}',
                                    f'schedule not found: {schedule_id}'))
        enabled = action == 'enable'
        workbench.schedules().save_spec(dataclasses.replace(spec, enabled=enabled))
        if enabled:
            engine.resume(schedule_id)
        else:
            engine.pause(schedule_id)
    elif action == 'next':
        spec = next((item for item in engine.list() if item.id == schedule_id), None)
        if spec is None:
            raise WorkbenchError(tr(f'Расписание не найдено: {schedule_id}',
                                    f'schedule not found: {schedule_id}'))
        plan = engine.plan(spec, engine.state(schedule_id), workbench.clock())
        return emit(args, {'id': schedule_id, 'next_at': plan.next_at, 'reason': plan.reason,
                           'timezone': spec.timezone},
                    tr(f'Следующий запуск: {plan.next_at} ({plan.reason})',
                       f'next run: {plan.next_at} ({plan.reason})'))
    else:
        raise WorkbenchError(tr(f'Неизвестное действие schedule: {action}',
                                f'unknown schedule action: {action}'))
    return emit(args, {'id': schedule_id, 'action': action}, tr(f'Расписание {schedule_id}: {action}',
                                                                  f'schedule {schedule_id}: {action}'))
