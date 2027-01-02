"""CLI commands for managing proxy pools.

Resolve helpers through proxytool at call time to preserve existing overrides.
"""
from __future__ import annotations

#: Every ``pool`` subcommand.  ``refill`` and ``recheck`` were reachable from
#: ``/v1`` and the GUI while the CLI could only look at a pool, which is the
#: same CLI/API gap F18 asks to close.  ``start``/``pause`` are the pair that
#: owns the watch: a pool started here is watched, a pool paused here is not.
POOL_SUBCOMMANDS = ('list', 'create', 'status', 'members', 'refill', 'recheck',
                    'start', 'pause', 'watch')


def _pool_budget(args):
    """``--max-requests`` as the number ``pools.refill`` counts.

    It used to be wrapped in ``{'max_requests': n}``, which is the shape the
    ``/v1`` route body carries, and handed to a function whose ``budget`` is an
    ``int``: ``pool refill --max-requests 2`` died with a ``TypeError`` and a
    traceback instead of doing a smaller refill.  The limit is applied or the
    command is refused -- there is no third outcome in which the flag is
    accepted, silently ignored, and the whole budget is spent.
    """
    from proxy_workbench.proxies.checks.engine import WorkbenchError, tr

    value = getattr(args, 'max_requests', 0)
    if not value:
        return None          # the flag was not given: the pool's own budget applies
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise WorkbenchError(tr(f'--max-requests должен быть целым: {value!r}',
                                f'--max-requests must be a whole number: {value!r}'),
                             'E_VALIDATION_FIELD') from None
    if limit <= 0:
        raise WorkbenchError(tr('--max-requests должен быть больше нуля',
                                '--max-requests must be greater than zero'),
                             'E_VALIDATION_FIELD')
    return limit


def _pool_watch_text(status):
    """Which pools are being kept filled right now, and for how long."""
    from proxy_workbench.proxies.checks.engine import tr

    watching = status.get('watching') or {}
    if not watching:
        return tr('Ни один пул не наблюдается.', 'no pool is being watched')
    return '\n'.join(
        tr(f"{pool_id}: проверок {item.get('ticks', 0)}", f"{pool_id}: rounds {item.get('ticks', 0)}")
        + (tr(f", ошибка {item['error']}", f", error {item['error']}") if item.get('error') else '')
        for pool_id, item in watching.items())


def _cmd_pool(workbench, args, action):
    """``pool list|create|status|members|refill|recheck`` -- a steady pool of proxies.

    ``refill`` and ``recheck`` are the two halves of keeping a pool up: the
    first re-admits from what is already measured, the second measures the
    pool's own collection again.  Both were reachable from ``/v1`` and from the
    GUI while the CLI could only look at the pool, which is the same CLI/API gap
    F18 asks to close.
    """
    from proxy_workbench.gateway.rotation import pools
    from proxy_workbench.proxies.checks.engine import (
        POOL_SUBCOMMANDS,
        WorkbenchError,
        _as_json,
        _pool_budget,
        _pool_watch_text,
        _resolve_collection,
        _source_flag,
        active_profile_id,
        emit,
        run_pool_recheck,
        submit_scan_job,
        tr,
    )

    if action and action not in POOL_SUBCOMMANDS:
        raise WorkbenchError(
            tr(f'Неизвестное действие pool: {action}. Возможны: ' + ', '.join(POOL_SUBCOMMANDS),
               f'unknown pool action: {action}. Available: ' + ', '.join(POOL_SUBCOMMANDS)),
            'E_VALIDATION_FIELD')
    store = workbench.pools()
    if action in ('', 'list'):
        rows = []
        for spec in store.list():
            status = store.status(spec.id)
            rows.append({'id': spec.id, 'collection_id': spec.collection_id,
                         'profile_id': spec.profile_id, 'desired': spec.desired,
                         'state': status.state, 'served': status.served,
                         'count_unit': status.count_unit,
                         'ready_for_clients': status.ready_for_clients,
                         'deficit_reason': status.deficit_reason})
        return emit(args, rows, '\n'.join(
            f"{row['id']} {row['state']} {row['served']}/{row['desired']} {row['count_unit']}"
            f" {row['deficit_reason'] or ''}" for row in rows) or tr('Пулов нет.', 'no pools'))
    pool_id = args.name or ((args.items or ['', ''])[1] if len(args.items) > 1 else '')
    if action == 'create':
        if not pool_id:
            raise WorkbenchError(tr('Укажите имя пула: --name ИМЯ', 'name the pool: --name NAME'))
        # A pool is bound to one scope: a collection *and* a profile revision.
        # Both are required, because a pool that could drift to another profile
        # would serve rows the user never asked for.
        profile_id = args.profile_id or active_profile_id(workbench)
        if not profile_id:
            raise WorkbenchError(tr('Пул привязан к профилю проверки: укажите --profile-id '
                                    'или сначала выполните run',
                                    'a pool is bound to a check profile: give --profile-id '
                                    'or run a check first'), 'E_VALIDATION_FIELD')
        spec = store.create(pool_id, collection_id=_resolve_collection(workbench, args.collection),
                            profile_id=profile_id, profile_revision=args.profile_revision or 1,
                            desired=max(1, args.desired),
                            minimum=max(0, args.minimum), reserve=max(0, args.reserve))
        return emit(args, {'id': spec.id, 'desired': spec.desired},
                    tr(f'Пул {spec.id}: держать {spec.desired}, резерв {spec.reserve}',
                       f'pool {spec.id}: keep {spec.desired}, reserve {spec.reserve}'))
    if action == 'watch':
        # A report about every watched pool, so it needs no pool of its own and
        # changes nothing: it is how a person asks "is it still maintained?".
        return emit(args, pools.watch_registry(workbench.data).status(),
                    _pool_watch_text(pools.watch_registry(workbench.data).status()))
    if not pool_id:
        raise WorkbenchError(tr('Укажите пул: --name ИД', 'name the pool: --name ID'))
    if action == 'status':
        status = store.status(pool_id)
        body = {'id': status.pool_id, 'state': status.state,
                'deficit_reason': status.deficit_reason,
                'deficit_reasons': list(status.deficit_reasons or ()),
                'counts': dict(status.counts or {}), 'desired': status.desired,
                'served': status.served, 'count_unit': status.count_unit,
                'find': dict(status.find or {}),
                'minimum': status.minimum, 'reserve': status.reserve,
                'ready_for_clients': status.ready_for_clients,
                'next_attempt_at': status.next_attempt_at}
        return emit(args, body,
                    tr(f'Пул {status.pool_id}: {status.state} {status.deficit_reason or ""}',
                       f'pool {status.pool_id}: {status.state} {status.deficit_reason or ""}'))
    if action == 'members':
        members = [{'endpoint_id': item.endpoint_id, 'state': item.state,
                    'admitted_at': item.admitted_at} for item in store.members(pool_id)]
        return emit(args, members, '\n'.join(
            f"{item['endpoint_id']} {item['state']}" for item in members)
            or tr('В пуле нет участников.', 'the pool has no members'))
    if action == 'refill':
        # The same call `/v1/pools/{id}/refill` makes, with the same budget
        # semantics: a spent budget is an honest "nothing was admitted", not a
        # second implementation with its own rules.
        from proxy_workbench.web.api import server as apisvc
        report = pools.refill(store, pool_id, apisvc.pool_candidate_source(workbench.conn),
                              budget=_pool_budget(args), now=workbench.clock())
        return emit(args, _as_json(report),
                    tr(f'Пул {pool_id}: обслуживает {report.served}'
                       f' из {report.desired} ({report.state})'
                       + (f' — {report.deficit_reason}' if report.deficit_reason else ''),
                       f'pool {pool_id}: serving {report.served}'
                       f' of {report.desired} ({report.state})'
                       + (f' — {report.deficit_reason}' if report.deficit_reason else '')))
    if action in ('start', 'pause', 'watch'):
        # Start, pause and the watch are one thing: the loop belongs to the
        # pool, so the same command that fills it starts watching it and the
        # same command that pauses it stops the loop.  `watch` on its own only
        # reports, so a person can ask "is it still being maintained?" without
        # changing anything.
        from proxy_workbench.web.api import server as apisvc
        registry = pools.watch_registry(workbench.data)
        budget = _pool_budget(args)
        if action == 'pause':
            moved = apisvc.pools_state_for('pause', store.status(pool_id))
            store.save_status(pool_id, moved.state, deficit_reason=moved.deficit_reason,
                              next_attempt_at=moved.next_attempt_at)
            watch = registry.stop(pool_id)
            return emit(args, dict(apisvc._status_dict(store.status(pool_id)), watch=watch),
                        tr(f'Пул {pool_id}: на паузе, наблюдение остановлено '
                           f'({watch["ticks"]} тактов)',
                           f'pool {pool_id}: paused, the watch is stopped '
                           f'({watch["ticks"]} ticks)'))
        started = apisvc.pools_state_for('start', store.status(pool_id))
        store.save_status(pool_id, started.state, deficit_reason=started.deficit_reason,
                          next_attempt_at=started.next_attempt_at)
        report = pools.refill(store, pool_id, apisvc.pool_candidate_source(workbench.conn),
                              budget=budget, now=workbench.clock())
        # A CLI process exits, and a daemon thread dies with it, so this
        # command starts the loop to prove the path works and then stops it
        # rather than leaving a thread that will be killed mid-tick.  The watch
        # that lasts is the one a long-running process owns -- the interface or
        # the API server -- and it is started by the same start and stopped by
        # the same pause.  Saying so is better than a command that looks like
        # it maintains a pool after the shell has exited.
        watch = registry.start(pool_id, source_factory=apisvc.pool_candidate_source,
                               budget=budget)
        registry.stop(pool_id)
        return emit(args, dict(apisvc._status_dict(report), watch=watch),
                    tr(f'Пул {pool_id}: обслуживает {report.served} из {report.desired} '
                       f'({report.state}); наблюдение включается вместе с пулом в постоянном '
                       f'процессе (интерфейс или API) и выключается вместе с ним',
                       f'pool {pool_id}: serving {report.served} of {report.desired} '
                       f'({report.state}); the watch is started with the pool in a long-running '
                       f'process (the interface or the API) and stopped with it'))
    if action == 'recheck':
        spec = store.require(pool_id)
        job_id = submit_scan_job(
            workbench, workbench.conn, 'pool_recheck', profile=spec.profile_id,
            profile_revision=int(spec.profile_revision), collection_id=spec.collection_id,
            candidates=None,
            filters={'protocol': args.protocol or 'all'},
            budgets={'max_seconds': args.deadline or None},
            idempotency_key=_source_flag(args, 'id') or None)
        report = run_pool_recheck(workbench, pool_id, job_id=job_id,
                                  protocol=args.protocol or 'all',
                                  max_seconds=args.deadline or None)
        state = report.get('state') or {}
        return emit(args, _as_json(report),
                    tr(f'Пул {pool_id}: задание {job_id}, проверено {state.get("checked", 0)}, '
                       f'прошло {state.get("passed", 0)} ({report.get("job_state")})',
                       f'pool {pool_id}: job {job_id}, checked {state.get("checked", 0)}, '
                       f'passed {state.get("passed", 0)} ({report.get("job_state")})'))
    raise WorkbenchError(tr(f'Неизвестное действие pool: {action}',
                            f'unknown pool action: {action}'), 'E_VALIDATION_FIELD')
