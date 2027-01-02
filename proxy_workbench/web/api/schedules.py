"""Schedule operations for the local /v1 API.

WorkbenchService supplies pagination, database access and error translation.
Resolve the service helpers from api at call time to keep their existing patch
points without importing WorkbenchService while it is being defined.
"""
from __future__ import annotations

from . import v1 as apiv1


class ScheduleOperationsMixin:
    def _scheduler(self, workbench):
        from proxy_workbench.proxies.jobs import schedule as scheduler
        return scheduler.Scheduler(workbench.schedules(), clock=workbench.clock)

    def _op_schedules_list(self, call):
        from .server import _schedule_dict

        def action(workbench):
            engine = self._scheduler(workbench)
            items = [_schedule_dict(spec) for spec in engine.list()
                     if self._schedule_visible(spec, call, workbench)]
            return self._paged(call, items, 'schedules')
        return self._with_workbench(action)

    def _op_schedules_get(self, call):
        from .server import _schedule_dict
        return _schedule_dict(self._find_schedule(call))

    def _schedule_visible(self, spec, call, workbench):
        from .server import _scope_values
        collections = _scope_values(call.principal, 'collections')
        allowed_pools = _scope_values(call.principal, 'pools')
        if allowed_pools is not None and spec.pool_id not in allowed_pools:
            return False
        collection = spec.collection_id
        if not collection and spec.pool_id:
            pool = workbench.pools().get(spec.pool_id)
            collection = pool.collection_id if pool else None
        return collections is None or collection in collections

    def _find_schedule(self, call):
        wanted = str(call.params.get('id') or '')

        def action(workbench):
            for spec in self._scheduler(workbench).list():
                if spec.id == wanted and self._schedule_visible(spec, call, workbench):
                    return spec
            return None
        found = self._with_workbench(action)
        if found is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        return found

    def _op_schedules_create(self, call):
        from .server import _schedule_dict, schema_public_collection

        def action(workbench):
            workbench.conn.execute('BEGIN IMMEDIATE')
            engine = self._scheduler(workbench)
            payload = self._schedule_payload(call)
            if engine.get(payload['id']) is not None:
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                     details={'id': payload['id']})
            if payload.get('pool_id'):
                pool = workbench.pools().require(payload['pool_id'])
                if payload.get('collection_id') not in (None, pool.collection_id):
                    raise apiv1.field_error('collection_id', 'must match the pool collection')
                payload['collection_id'] = pool.collection_id
            else:
                payload['collection_id'] = payload.get('collection_id') or schema_public_collection()
                if workbench.conn.execute('SELECT 1 FROM collections WHERE id=?',
                                          (payload['collection_id'],)).fetchone() is None:
                    # A schedule on a collection that does not exist was
                    # stored and then failed on every run.
                    raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                         details={'field': 'collection_id',
                                                  'collection_id': payload['collection_id']})
            from proxy_workbench.proxies.jobs import schedule as scheduler
            spec = scheduler.ScheduleSpec.from_dict(payload)
            if not self._schedule_visible(spec, call, workbench):
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            spec = engine.add(spec)
            # The plan starts now, as it does for the command line and the window.
            state = engine.state(spec.id)
            state.activated_at = workbench.clock()
            engine.store.save_state(spec.id, state)
            return _schedule_dict(spec)
        return self._with_workbench(action)

    #: The API's schedule vocabulary mapped onto the module's own names.  A
    #: field the module does not know is dropped *here*, on purpose, and never
    #: passed through as if it had been understood.
    SCHEDULE_KINDS = {'check': 'interval', 'refill': 'interval', 'recheck': 'interval',
                      'export': 'interval', 'source': 'interval'}

    def _schedule_payload(self, call, current=None):
        """The route body in the shape the schedule store persists."""
        from proxy_workbench.proxies.jobs import schedule as scheduler
        from .server import _hhmm, tr
        body = dict(call.body or {})
        payload = current.to_dict() if current else {
            'id': str(body.get('name') or '').strip(), 'kind': scheduler.KIND_INTERVAL,
            'timezone': 'UTC', 'action': str(body.get('kind') or 'check')}
        if 'name' in body:
            payload['name'] = str(body['name']).strip()
            if not payload['name']:
                raise apiv1.field_error('name', 'must not be blank')
        for key in ('interval_minutes', 'pool_id', 'collection_id'):
            if key in body:
                payload[key] = body[key]
        for field, key in (('window', 'windows'), ('quiet_hours', 'quiet_hours')):
            value = body.get(field)
            if isinstance(value, dict):
                if value.get('timezone'):
                    payload['timezone'] = value['timezone']
                if value.get('from') or value.get('to'):
                    if not value.get('from') or not value.get('to'):
                        raise apiv1.field_error(field, 'both from and to are required')
                    start, end = _hhmm(value['from']), _hhmm(value['to'])
                    if start == end:
                        raise apiv1.field_error(field, tr('окно не может быть пустым',
                                                          'the window may not be empty'))
                    payload[key] = [scheduler.Window(start, end).to_dict()]
                elif not value:
                    payload[key] = []
        budgets = body.get('budgets')
        if isinstance(budgets, dict):
            payload['budgets'] = {**payload.get('budgets', {}),
                                  **{key.removeprefix('max_'): budgets[key] for key in
                                     ('max_requests', 'max_bytes', 'max_seconds') if key in budgets}}
        if body.get('enabled') is not None:
            payload['enabled'] = bool(body['enabled'])
        return payload

    def _op_schedules_update(self, call):
        from .server import _schedule_dict

        def action(workbench):
            from proxy_workbench.proxies.jobs import schedule as scheduler
            workbench.conn.execute('BEGIN IMMEDIATE')
            current = next((item for item in self._scheduler(workbench).list()
                            if item.id == call.params.get('id')
                            and self._schedule_visible(item, call, workbench)), None)
            if current is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                     details={'id': call.params.get('id')})
            if call.expected_revision is not None and \
                    int(call.expected_revision) != current.revision:
                raise apiv1.ApiError('E_CONFLICT_REVISION',
                                     details={'expected': call.expected_revision,
                                              'stored': current.revision})
            payload = self._schedule_payload(call, current)
            payload['revision'] = current.revision + 1
            merged = scheduler.ScheduleSpec.from_dict(payload)
            workbench.schedules().save_spec(merged)
            return _schedule_dict(merged)
        return self._with_workbench(action)

    def _op_schedules_delete(self, call):
        self._find_schedule(call)
        def action(workbench):
            self._scheduler(workbench).remove(str(call.params.get('id')))
            return {'id': call.params.get('id'), 'deleted': True}
        return self._with_workbench(action)

    def _op_schedules_enable(self, call):
        return self._with_workbench(lambda workbench: self._schedule_flag(workbench, call, True))

    def _op_schedules_disable(self, call):
        return self._with_workbench(lambda workbench: self._schedule_flag(workbench, call, False))

    def _schedule_flag(self, workbench, call, enabled):
        import dataclasses
        from .server import _schedule_dict
        engine = self._scheduler(workbench)
        current = next((item for item in engine.list() if item.id == call.params.get('id')), None)
        if current is None or not self._schedule_visible(current, call, workbench):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': call.params.get('id')})
        current = dataclasses.replace(current, enabled=bool(enabled), revision=current.revision + 1)
        workbench.schedules().save_spec(current)
        if enabled:
            engine.resume(current.id)
        else:
            engine.pause(current.id)
        return _schedule_dict(current)

    def _op_schedules_next_run(self, call):
        found = self._find_schedule(call)

        def action(workbench):
            engine = self._scheduler(workbench)
            plan = engine.plan(found, engine.state(found.id), self.clock())
            return {'id': found.id, 'timezone': found.timezone, 'next_at': plan.next_at,
                    'reason': plan.reason, 'overdue': plan.overdue, 'dst_skipped': plan.dst_skipped}
        return self._with_workbench(action)

    def _op_schedules_counters(self, call):
        found = self._find_schedule(call)

        def action(workbench):
            runs = workbench.schedules().recent_runs(found.id, limit=50)
            return {'id': found.id,
                    'counters': self._scheduler(workbench).state(found.id).counters.to_dict(),
                    'runs': [run.as_dict() if hasattr(run, 'as_dict') else dict(run) for run in runs]}
        return self._with_workbench(action)
