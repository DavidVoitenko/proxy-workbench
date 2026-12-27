"""Pool status, alerts and member operations."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import closing


class PoolsMixin:
    def pools_store(self, workbench):
        return workbench.pools()

    def pool_alerts_view(self):
        """Read only active counts and recent schedule outcomes, without running a refill or a tick."""
        conn = self.read_connection()
        if conn is None:
            return dict(pools=[], schedules=[])

        def reference(*parts):
            # Local alert history needs a stable comparison key, never a
            # pool name, account, profile or schedule payload.
            value = json.dumps([str(self.data), *parts], separators=(',', ':'))
            return hashlib.sha256(value.encode()).hexdigest()[:24]

        with closing(conn):
            # PoolStatus.served counts only active rows. The primary key
            # starts with pool_id, so unmonitored pools need no member scan.
            pools = [dict(id=name, minimum=minimum, served=served, ref=reference('pool', name, minimum, *scope))
                     for name, minimum, served, *scope in conn.execute(
                         "SELECT p.id,p.minimum,(SELECT count(*) FROM pool_member m "
                         "WHERE m.pool_id=p.id AND m.state='active'),"
                         "p.collection_id,p.profile_id,p.profile_revision,p.policy_json FROM pools p "
                         "WHERE p.minimum>0 ORDER BY p.id")]
            schedules = {name: dict(id=name, ref=reference('schedule', name, *scope), missed=0)
                         for name, *scope in conn.execute(
                             'SELECT id,pool_id,kind,interval_minutes,timezone FROM schedules '
                             'WHERE enabled=1 AND paused=0 ORDER BY id')}
            if schedules:
                # The run log has no time index. Bound the work even when
                # it spans years, and skip unfinished jobs when looking for
                # consecutive unsuccessful runs. A wake-up can merge many
                # missed slots into one request with a single missed count.
                recent = {}
                for name, state, missed in conn.execute(
                        'SELECT schedule_id,state,missed FROM schedule_run ORDER BY rowid DESC LIMIT 512'):
                    if name not in schedules:
                        continue
                    if name not in recent:
                        recent[name] = []
                        schedules[name]['missed'] = missed or 0
                    states = recent[name]
                    if len(states) < 2 and state not in ('requested', 'queued', 'running', 'paused'):
                        states.append(state)
                for name, states in recent.items():
                    if len(states) == 2 and all(s in ('failed', 'skipped', 'timed_out') for s in states):
                        schedules[name]['missed'] = max(2, schedules[name]['missed'])
            return dict(pools=pools, schedules=list(schedules.values()))

    def pools_view(self, query=None):
        query = query or {}
        if query.get('alerts') == ['1']:
            return self.pool_alerts_view()
        wanted = str((query.get('id') or [''])[0] or '')
        from proxy_workbench.proxies.checks import engine as core
        with core.Workbench(self.data) as workbench:
            store = self.pools_store(workbench)
            if wanted:
                from .api import server as api
                spec = store.get(wanted)
                if spec is None:
                    raise ValueError('Пул не найден: ' + wanted)
                status = store.status(wanted)
                return dict(pool=api._pool_dict(spec), status=api._status_dict(status),
                            members=[api._member_dict(item) for item in store.members(wanted)])
            rows = []
            for spec in store.list():
                status = store.status(spec.id)
                # `sum(counts.values())` added `cooldown` and `probation` to
                # the number a client is actually served from: three active,
                # two resting and two on probation read as `served=7` next to
                # `desired=3`.  `PoolStatus.served` is the members in service
                # and is the only number comparable with `desired`; the other
                # phases are reported under their own names, and `count_unit`
                # says what one of them is -- a "5" means five addresses in one
                # pool and five distinct exit addresses in another.
                rows.append(dict(id=spec.id, collection_id=spec.collection_id,
                                 profile_id=spec.profile_id,
                                 profile_revision=spec.profile_revision,
                                 desired=spec.desired, reserve=spec.reserve,
                                 minimum=spec.minimum, state=status.state,
                                 served=status.served, count_unit=status.count_unit,
                                 counts=dict(status.counts or {}),
                                 shortfall=getattr(status, 'shortfall', None),
                                 deficit_reasons=[{'code': code, 'count': count}
                                                  for code, count in (status.deficit_reasons or ())],
                                 ready_for_clients=status.ready_for_clients,
                                 deficit_reason=status.deficit_reason,
                                 next_attempt_at=status.next_attempt_at))
            return dict(pools=rows, collections=self.collection_options(workbench.conn),
                        profiles=self.profile_options(workbench.conn))

    @staticmethod
    def profile_options(conn):
        try:
            return [{'id': row[0]} for row in conn.execute('SELECT id FROM profiles ORDER BY id')]
        except sqlite3.Error:
            return []

    def pool_create(self, payload):
        from .api import server as api
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.gateway.rotation import pools as pools_module
        payload = payload or {}
        pool_id = str(payload.get('id') or payload.get('name') or '').strip()
        if not pool_id:
            raise ValueError('Укажите имя пула.')
        with core.Workbench(self.data) as workbench:
            store = self.pools_store(workbench)
            if store.get(pool_id) is not None:
                raise ValueError('Пул уже есть: ' + pool_id)
            profile_id = str(payload.get('profile_id') or '').strip() or self.active_profile_id()
            if not profile_id:
                raise ValueError('Пул привязан к профилю проверки: сначала выполните проверку '
                                 'или укажите профиль.')
            collection_id = str(payload.get('collection_id') or schema.PUBLIC_COLLECTION_ID)
            try:
                spec = store.create(pool_id, collection_id=collection_id, profile_id=profile_id,
                                    profile_revision=int(payload.get('profile_revision') or 1),
                                    desired=max(1, int(payload.get('desired') or 1)),
                                    minimum=max(0, int(payload.get('minimum') or 0)),
                                    reserve=max(0, int(payload.get('reserve') or 0)))
            except pools_module.PoolError as exc:
                raise ValueError(str(exc) or 'Не удалось создать пул.') from None
            return dict(pool=api._pool_dict(spec), status=api._status_dict(store.status(pool_id)))

    def active_profile_id(self):
        try:
            return (self.data/'last-profile.txt').read_text(encoding='utf-8').strip()
        except (OSError, UnicodeError):
            return ''

    def pool_action(self, payload):
        """Start, pause, refill, retarget or recheck one named pool."""
        from .api import server as api
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.gateway.rotation import pools as pools_module
        payload = payload or {}
        pool_id = str(payload.get('id') or '').strip()
        action = str(payload.get('action') or '').strip()
        if not pool_id:
            raise ValueError('Укажите пул.')
        if action == 'recheck':
            return self.pool_recheck(pool_id, payload)
        with core.Workbench(self.data) as workbench:
            store = self.pools_store(workbench)
            spec = store.get(pool_id)
            if spec is None:
                raise ValueError('Пул не найден: ' + pool_id)
            status = None
            watch = None
            try:
                if action == 'start':
                    started = api.pools_state_for('start', store.status(pool_id))
                    store.save_status(pool_id, started.state, deficit_reason=started.deficit_reason,
                                      next_attempt_at=started.next_attempt_at)
                    status = workbench.pool_refill(pool_id, api.pool_candidate_source(workbench.conn))
                    # Start the pool and start keeping it: this is the same
                    # ``pools.watch`` the /v1 route starts, and ``pause`` below
                    # stops it, so the loop cannot outlive the pool.
                    watch = (pools_module.watch_registry(self.data).stop(pool_id)
                             if payload.get('watch') is False else
                             pools_module.watch_registry(self.data).start(
                                 pool_id, source_factory=api.pool_candidate_source))
                elif action == 'pause':
                    moved = api.pools_state_for('pause', store.status(pool_id))
                    store.save_status(pool_id, moved.state, deficit_reason=moved.deficit_reason,
                                      next_attempt_at=moved.next_attempt_at)
                    watch = pools_module.watch_registry(self.data).stop(pool_id)
                elif action == 'refill':
                    status = workbench.pool_refill(pool_id, api.pool_candidate_source(workbench.conn))
                elif action == 'target':
                    store.set_target(pool_id, desired=payload.get('desired'),
                                     reserve=payload.get('reserve'), minimum=payload.get('minimum'))
                elif action == 'policy':
                    store.set_policy(pool_id, payload.get('policy') or {})
                elif action == 'member-remove':
                    endpoint_id = str(payload.get('endpoint_id') or '')
                    if not store.remove_member(pool_id, endpoint_id):
                        raise ValueError('Участника нет в пуле: ' + endpoint_id)
                elif action == 'member-state':
                    endpoint_id = str(payload.get('endpoint_id') or '')
                    state = str(payload.get('state') or '')
                    if not endpoint_id or not state:
                        raise ValueError('Укажите участника и его состояние.')
                    store.set_member_state(pool_id, endpoint_id, state, admitted_at=time.time(),
                                           released_at=None)
                else:
                    raise ValueError('Неизвестное действие с пулом: ' + (action or '—'))
                return dict(pool=api._pool_dict(store.get(pool_id)),
                            status=api._status_dict(status or store.status(pool_id)),
                            members=[api._member_dict(item) for item in store.members(pool_id)],
                            action=action,
                            watch=watch,
                            watching=bool((watch or {}).get('watching')))
            except pools_module.PoolError as exc:
                raise ValueError(str(exc) or 'Пул отклонил изменение.') from None

    def pool_recheck(self, pool_id, payload):
        from .api import server as api
        from proxy_workbench.proxies.checks import engine as core
        """Queue a measurement of the pool's own collection."""
        from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs_module
        with core.Workbench(self.data) as workbench:
            spec = workbench.pools().require(pool_id)
            items = api.collection_check_queue(workbench.conn, spec.collection_id)
            job = workbench.jobs().submit(
                'pool_recheck',
                jobs_module.Scope(collection_id=spec.collection_id, profile_id=spec.profile_id,
                                  profile_revision=int(spec.profile_revision),
                                  profile_digest=spec.profile_id),
                items, idempotency_key=workbench.clock_ns())
            jobrunner.notify_queued(workbench.db_path, job)
            return dict(pool_id=pool_id, job_id=job.id, state=job.state,
                        collection_id=spec.collection_id, items=len(items), action='recheck')
