"""Schedule activation, planning and updates."""
from __future__ import annotations

import time


# When a schedule became active.  `schedules` (migration 7) has no
# `activated_at` column and `SqliteScheduleStore` cannot persist one, so the
# interface keeps the instant it created the schedule here; the next run is
# still computed by `scheduler.Scheduler.plan`, not by this file.
SCHEDULES_FILE = 'gui-schedules.json'


class SchedulesMixin:
    def schedule_activation(self, spec_id, state):
        """Give a schedule the activation instant the store cannot hold.

        ``schedules`` has no ``activated_at`` column and
        ``SqliteScheduleStore.load_state`` cannot restore one, so a schedule
        that has never run has no base instant and ``plan`` answers "not due,
        no next run".  The interface knows when it created the schedule, so it
        hands that instant to the module and lets the module compute the plan.
        """
        if state.activated_at is not None:
            return state
        stored = (self.schedule_activations.read().get('activated') or {}).get(spec_id)
        if stored:
            try:
                state.activated_at = float(stored)
            except (TypeError, ValueError):
                pass
        return state

    def remember_schedule_activation(self, spec_id, at=None):
        document = self.schedule_activations.read()
        activated = dict(document.get('activated') or {})
        activated[spec_id] = time.time() if at is None else float(at)
        self.schedule_activations.write({'activated': activated})

    def schedule_eco(self):
        """Hand this session's eco switch to the schedule runtime of its folder.

        The runtime is the one the job runner and the wake handler of this
        process tick; it only tightens new calendar firings and stores nothing.
        """
        from proxy_workbench.proxies.jobs.schedule_runtime import runtime_for
        enabled = getattr(self, 'eco_enabled', False) is True
        runtime_for(self.data).eco = enabled
        if getattr(self, '_personal', None) is not None:
            self._personal.schedule.eco = enabled
        return enabled

    def schedules_view(self, query=None):
        """Every schedule with its next run, its state and its counters."""
        query = query or {}
        wanted = str((query.get('id') or [''])[0] or '')
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.proxies.jobs import schedule as scheduler_module
        with core.Workbench(self.data) as workbench:
            engine = scheduler_module.Scheduler(workbench.schedules(), clock=time.time)
            rows = []
            for spec in engine.list():
                state = self.schedule_activation(spec.id, engine.state(spec.id))
                plan = engine.plan(spec, state, time.time())
                runs = workbench.schedules().recent_runs(spec.id, limit=5)
                rows.append(dict(id=spec.id, kind=spec.kind, enabled=spec.enabled,
                                 interval_minutes=spec.interval_minutes,
                                 timezone=spec.timezone, pool_id=spec.pool_id,
                                 windows=[item.to_dict() for item in spec.windows],
                                 quiet_hours=[item.to_dict() for item in spec.quiet_hours],
                                 budgets=spec.budgets.to_dict() if hasattr(spec.budgets, 'to_dict') else {},
                                 next_at=getattr(plan, 'next_at', None),
                                 next_reason=getattr(plan, 'reason', None),
                                 overdue=getattr(plan, 'overdue', 0),
                                 paused=state.paused, pause_reason=state.pause_reason,
                                 last_run_at=state.last_run_at, runs=state.runs,
                                 skipped=state.skipped,
                                 counters=state.counters.to_dict() if hasattr(state, 'counters') else {},
                                 recent=[dict(item) for item in runs],
                                 selected=(wanted == spec.id)))
            return dict(schedules=rows, pools=[{'id': item.id} for item in workbench.pools().list()],
                        selected=wanted or None,
                        persistence=engine.persistence(),
                        power=engine.report()['power'],
                        eco=getattr(self, 'eco_enabled', False) is True,
                        detail=next((item for item in rows if item['id'] == wanted), None))

    def schedule_action(self, payload):
        """Add, enable, disable, remove or run one schedule."""
        import dataclasses
        from proxy_workbench.proxies.jobs import schedule as scheduler_module
        payload = payload or {}
        schedule_id = str(payload.get('id') or payload.get('name') or '').strip()
        action = str(payload.get('action') or '').strip()
        if action == 'add' and not schedule_id:
            raise ValueError('Укажите имя расписания.')
        from proxy_workbench.proxies.checks import engine as core
        with core.Workbench(self.data) as workbench:
            engine = scheduler_module.Scheduler(workbench.schedules(), clock=time.time)
            store = workbench.schedules()
            if action == 'add':
                windows = []
                for item in (payload.get('windows') or []):
                    try:
                        windows.append(scheduler_module.Window.parse(item))
                    except (scheduler_module.ScheduleError, ValueError) as exc:
                        raise ValueError('Окно запуска неверно: %s' % exc) from None
                quiet = []
                for item in (payload.get('quiet_hours') or []):
                    try:
                        quiet.append(scheduler_module.Window.parse(item))
                    except (scheduler_module.ScheduleError, ValueError) as exc:
                        raise ValueError('Тихое время задано неверно: %s' % exc) from None
                spec_body = {'id': schedule_id, 'kind': 'interval',
                             'interval_minutes': payload.get('interval_minutes') or 60,
                             'timezone': str(payload.get('timezone') or 'UTC'),
                             'windows': [item.to_dict() for item in windows],
                             'quiet_hours': [item.to_dict() for item in quiet]}
                if payload.get('pool_id'):
                    spec_body['pool_id'] = str(payload['pool_id'])
                budgets = payload.get('budgets')
                if isinstance(budgets, dict) and budgets:
                    spec_body['budgets'] = budgets
                try:
                    spec = engine.add(spec_body)
                except scheduler_module.ScheduleError as exc:
                    raise ValueError(exc.text()) from None
                self.remember_schedule_activation(spec.id)
                self.schedule_activation(spec.id, engine.state(spec.id))
            else:
                spec = next((item for item in engine.list() if item.id == schedule_id), None)
                if spec is None:
                    raise ValueError('Расписание не найдено: ' + schedule_id)
                if action == 'remove':
                    engine.remove(schedule_id)
                    return dict(id=schedule_id, removed=True, action=action)
                if action == 'enable':
                    store.save_spec(dataclasses.replace(spec, enabled=True))
                    engine.resume(schedule_id)
                elif action == 'disable':
                    store.save_spec(dataclasses.replace(spec, enabled=False))
                    engine.pause(schedule_id)
                elif action == 'run-now':
                    run = engine.run_now(schedule_id)
                    if run is None:
                        raise ValueError('Расписание %s сейчас не может запуститься '
                                         '(окно, тихое время или пауза).' % schedule_id)
                    return dict(id=schedule_id, run_id=run.run_id, scheduled_for=run.scheduled_for,
                                reason=run.reason, action=action)
                elif action == 'pause':
                    engine.pause(schedule_id)
                elif action == 'resume':
                    engine.resume(schedule_id)
                else:
                    raise ValueError('Неизвестное действие с расписанием: ' + (action or '—'))
            spec = next((item for item in engine.list() if item.id == schedule_id), spec)
            state = self.schedule_activation(schedule_id, engine.state(schedule_id))
            plan = engine.plan(spec, state, time.time())
        return dict(id=spec.id, enabled=spec.enabled, interval_minutes=spec.interval_minutes,
                    timezone=spec.timezone, next_at=getattr(plan, 'next_at', None),
                    next_reason=getattr(plan, 'reason', None),
                    paused=state.paused, action=action)
