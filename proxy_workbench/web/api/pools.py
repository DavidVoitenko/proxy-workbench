"""Pool operations for /v1 and the shared helpers used by the CLI and GUI."""
from __future__ import annotations

import json
import sqlite3

from . import v1 as apiv1
from .collections import _close, schema_public_collection
from proxy_workbench.base.i18n import tr


def pool_candidate_source(conn, *, min_success=1.0):
    """The candidate source `pools.refill` asks, served from the local database.

    A pool's candidates are the members of *its own* collection, and the tiers are
    served honestly: the reserve is the pool's own current members, `known` is the
    collection rows that already carry a measurement, and `sources` is the rest --
    offered with ``allowed=False``, which is what puts them in ``recheck_due``
    instead of pretending they work.  The admission verdict is the shared
    contract's, never a second calculation here.

    Nothing is dialled: a candidate is a stored row, and the measurement that
    turns `sources` into `known` is the `pool_recheck` job.
    """
    from proxy_workbench.gateway.rotation import pools as pools_module
    from proxy_workbench.proxies.checks.reputation import result_allowed

    def source(spec, kind, budget, now):
        limit = max(0, int(budget or 0))
        if not limit:
            return []
        try:
            members = {row[0] for row in conn.execute(
                'SELECT endpoint_id FROM pool_member WHERE pool_id=?', (spec.id,)).fetchall()}
        except sqlite3.Error:
            members = set()
        rows = conn.execute(
            'SELECT e.id, e.canonical, r.payload, r.checked_at, r.valid_until'
            ' FROM membership m JOIN endpoints e ON e.id = m.endpoint_id'
            ' LEFT JOIN results r ON r.endpoint_id = e.id AND r.profile_id=?'
            ' WHERE m.collection_id=? ORDER BY e.canonical LIMIT ?',
            (spec.profile_id, spec.collection_id, limit)).fetchall()
        offered = []
        for endpoint_id, canonical, raw_payload, checked_at, valid_until in rows:
            # Read by position, not by column name.  This source is handed
            # whatever connection the caller had, and ``PoolStore.open`` does
            # not promise a ``sqlite3.Row`` factory; indexing a plain tuple by
            # name raised ``TypeError`` inside a background watch, where the
            # pool reported it as "the source failed" and simply never filled.
            is_member = endpoint_id in members
            if kind == pools_module.SOURCE_RESERVE and not is_member:
                continue
            if kind != pools_module.SOURCE_RESERVE and is_member:
                continue
            payload = {}
            if raw_payload:
                try:
                    payload = json.loads(raw_payload)
                except (TypeError, ValueError):
                    payload = {}
            measured = checked_at is not None
            allowed = bool(measured and kind == pools_module.SOURCE_KNOWN
                           and result_allowed(payload, min_success))
            # F14 quotas (country / ASN / exit-IP) are enforced on these three
            # fields.  Without them a pool that asked for five *different*
            # exits could not be filled on the live API path: every candidate
            # arrived with `exit_ip=None`, so the quota was satisfied by zero
            # and the cap it was meant to express never fired.  They come from
            # the row's own payload, which is the only place a measurement of
            # them exists; an address never measured stays `None` and the pool
            # then reports `quota_unknown` instead of guessing.
            anonymity = payload.get('anonymity') if isinstance(payload.get('anonymity'), dict) else {}
            geo = payload.get('geo') if isinstance(payload.get('geo'), dict) else {}
            exit_ip = anonymity.get('exit_ip') or payload.get('exit_ip') or None
            country = payload.get('country') or geo.get('country') or None
            asn = geo.get('asn')
            try:
                asn = int(asn) if asn is not None else None
            except (TypeError, ValueError):
                asn = None
            offered.append(pools_module.Candidate(
                endpoint_id=endpoint_id, canonical=canonical,
                collection_id=spec.collection_id, allowed=allowed,
                admission_reason=(None if allowed or kind == pools_module.SOURCE_RESERVE
                                  else (pools_module.REASON_TIME_MISSING if not measured
                                        else pools_module.REASON_DENIED)),
                checked_at=checked_at, valid_until=valid_until,
                protocol=proxytool_proxy(canonical),
                country=str(country).strip().upper() or None if country else None,
                asn=asn, exit_ip=str(exit_ip).strip() or None if exit_ip else None,
                origin_domain=pools_module.DOMAIN_OWN))
        return offered

    return source


def proxytool_proxy(canonical):
    from proxy_workbench.proxies.checks.engine import proxy_protocol
    try:
        return proxy_protocol(str(canonical))
    except Exception:  # a malformed address is unknown, never an exception here
        return ''


def pools_state_for(action, status):
    """The pool state after ``start``/``pause``; the module owns the vocabulary.

    Built with `dataclasses.replace`, not by naming every field: `PoolStatus` grew
    a dozen counters (deficit_reasons, budget_spent, recheck_due, source_errors, …)
    and the hand-written constructor call stopped listing them, so both
    `POST /v1/pools/{id}/start` and `.../pause` answered 500 with
    `missing 12 required positional arguments`.  `replace` carries every field the
    module adds next without a second edit here.
    """
    from dataclasses import replace
    from proxy_workbench.gateway.rotation import pools as pools_module
    if action == 'start':
        return replace(status, state=pools_module.STATE_EMPTY)
    return replace(status, state=status.state, ready_for_clients=False)


def _pool_dict(spec):
    if hasattr(spec, 'as_dict'):
        return spec.as_dict()
    if hasattr(spec, '__dict__'):
        return {k: v for k, v in vars(spec).items()}
    return dict(spec)


def _status_dict(status):
    if hasattr(status, 'as_dict'):
        return status.as_dict()
    return {k: v for k, v in vars(status).items()}


def _member_dict(member):
    """One pool member as JSON; the module's own shape, never a guessed one."""
    if hasattr(member, 'as_dict'):
        return member.as_dict()
    if hasattr(member, '__dict__'):
        return dict(vars(member))
    return dict(member)


def _pool_watch_asked(call):
    """Whether ``start`` was asked to keep the pool filled.

    The default is yes: F14 asks for a pool that *maintains* its size, and a
    loop that a client has to switch on separately is a pool that quietly stops
    being maintained.  ``watch: false`` is the honest way to fill a pool once
    and leave it there.
    """
    body = call.body or {}
    return body.get('watch', True) is not False


def call_budget(call):
    """``budget.max_requests`` as the number ``pools.refill`` counts.

    The route body carries an object because a budget has more than one field
    in other routes; ``pools.refill``'s ``budget`` is a single count of state
    changes, and handing it the object raised ``TypeError`` -- which the
    service layer reported as an unavailable service rather than as a bad
    parameter.  A budget that was asked for is applied, not ignored.
    """
    budget = (call.body or {}).get('budget')
    if not isinstance(budget, dict):
        return None
    limit = budget.get('max_requests')
    if limit is None:
        return None
    return max(0, int(limit))


def _pool_policy(body):
    """The rules of a request body under the names the pool store keeps."""
    policy = dict((body or {}).get('policy') or {})
    if 'cooldown_s' in policy:
        policy['cooldown_seconds'] = policy.pop('cooldown_s')
    return policy or None


class PoolOperationsMixin:
    """Handlers for the /v1/pools routes on WorkbenchService."""

    # -- pools --------------------------------------------------------------

    def _pool_store(self):
        from proxy_workbench.gateway.rotation import pools as pools_module
        conn = self.connection()
        if conn is None:
            return None, None
        try:
            return pools_module.PoolStore(conn), conn
        except (sqlite3.Error, pools_module.PoolError):
            _close(conn)
            return None, None

    def _pools_summary(self):
        store, conn = self._pool_store()
        try:
            return [store.get(spec['id']).__dict__ if hasattr(store.get(spec['id']), '__dict__') else spec
                    for spec in store.list()] if store is not None else []
        except Exception:
            return []
        finally:
            _close(conn)

    def _op_pools_list(self, call):
        store, conn = self._pool_store()
        try:
            items = [_pool_dict(spec) for spec in store.list()] if store is not None else []
        except (sqlite3.Error, Exception):
            items = []
        finally:
            _close(conn)
        return self._paged(call, self._guard_objects(items, call, 'id', 'pools'), 'pools')

    def _op_pools_get(self, call):
        store, conn = self._pool_store()
        try:
            spec = store.get(call.params.get('id')) if store is not None else None
        finally:
            _close(conn)
        if spec is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': call.params.get('id')})
        return self._guard_objects([_pool_dict(spec)], call, 'id', 'pools')[0]

    def _op_pools_status(self, call):
        store, conn = self._pool_store()
        try:
            status = store.status(call.params.get('id')) if store is not None else None
        except Exception:
            status = None
        finally:
            _close(conn)
        if status is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': call.params.get('id')})
        return _status_dict(status)

    def _op_pools_members(self, call):
        pool_id = call.params.get('id')
        store, conn = self._pool_store()
        try:
            spec = store.get(pool_id) if store is not None else None
            # A pool that does not exist, or whose collection the key cannot
            # see, is not found -- it used to answer 200 with an empty list.
            if spec is None or not self._guard_objects([_pool_dict(spec)], call, 'id', 'pools'):
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': pool_id})
            if self._scope_values(call.principal, 'pools') is None and \
                    not self._guard_objects([_pool_dict(spec)], call, 'id', 'jobs'):
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': pool_id})
            # `pools.Member` is a dataclass, not a mapping: `dict(member)` raised
            # `TypeError` and the route answered 500 for every pool, so the
            # membership a refill had just written was never visible over /v1.
            items = [_member_dict(member) for member in store.members(pool_id)]
        finally:
            _close(conn)
        # Members are filtered by the pool, which was checked above; comparing
        # member endpoint ids with allowed pool ids emptied every scoped list.
        return self._paged(call, items, f'pool:{pool_id}')

    # -- pools as jobs ------------------------------------------------------

    def _pool_profile(self, workbench, wanted):
        """The profile a new pool is measured under, and its revision.

        ``profile_id`` is optional on the route; the default is the one the
        GUI uses -- the profile of the last check (``last-profile.txt``).  A
        profile that does not exist is refused here: the pool used to be
        created and then failed on its first recheck.
        """
        from proxy_workbench.proxies.checks import engine
        profile_id = str(wanted or '').strip()
        if not profile_id:
            profile_id = engine.active_profile_id(workbench) or ''
            if not profile_id:
                raise apiv1.field_error(
                    'profile_id', tr('профиль не указан, а проверок ещё не было',
                                     'no profile was given and no check has run yet'),
                    action=tr('укажите profile_id или сначала выполните проверку',
                              'send profile_id, or run a check first'))
            return profile_id, 1
        conn = workbench.conn
        if conn.execute('SELECT 1 FROM profiles WHERE id=?', (profile_id,)).fetchone() is not None:
            return profile_id, 1
        head = conn.execute("SELECT revision FROM profiles WHERE id GLOB ? "
                            'ORDER BY revision DESC LIMIT 1',
                            (profile_id.replace('[', '[[]').replace('*', '[*]')
                             .replace('?', '[?]') + '@*',)).fetchone() \
            if 'revision' in {row[1] for row in conn.execute('PRAGMA table_info(profiles)')} else None
        if head is not None:
            return profile_id, int(head[0] or 1)
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                             details={'field': 'profile_id', 'profile_id': profile_id},
                             action=tr('выберите профиль из GET /v1/profiles',
                                       'pick a profile from GET /v1/profiles'))

    def _op_pools_create(self, call):
        def action(workbench):
            body = call.body or {}
            pool_id = str(body.get('name') or body.get('id') or '').strip()
            if not pool_id:
                raise apiv1.field_error('name', tr('имя пула обязательно', 'a pool needs a name'))
            collection_id = str(body.get('collection_id') or schema_public_collection())
            apiv1.require_scope(call.principal, 'pool', pool_id)
            apiv1.require_scope(call.principal, 'collection', collection_id)
            if workbench.pools().get(pool_id) is not None:
                raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409,
                                     details={'id': pool_id},
                                     action=tr('выберите другое имя', 'choose another name'))
            profile_id, profile_revision = self._pool_profile(workbench, body.get('profile_id'))
            spec = workbench.pools().create(
                pool_id, collection_id=collection_id,
                profile_id=profile_id, profile_revision=profile_revision,
                desired=int(body.get('desired') or 0), minimum=int(body.get('minimum') or 0),
                reserve=int(body.get('reserve') or 0), policy=_pool_policy(body))
            return _pool_dict(spec)
        return self._with_workbench(action)

    def _op_pools_update(self, call):
        def action(workbench):
            store = workbench.pools()
            pool_id = str(call.params.get('id') or '')
            spec = store.get(pool_id)
            if spec is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': pool_id})
            if call.expected_revision is not None and \
                    int(call.expected_revision) != int(getattr(spec, 'revision', 1) or 1):
                raise apiv1.ApiError('E_CONFLICT_REVISION',
                                     details={'expected': call.expected_revision,
                                              'stored': getattr(spec, 'revision', 1)})
            body = call.body or {}
            name = body.get('name')
            if name is not None and str(name).strip() != pool_id:
                # A pool's name is its id: members, leases, schedules and
                # gateway bindings all refer to it.  Renaming it used to be
                # accepted and silently dropped.
                raise apiv1.field_error(
                    'name', tr('имя пула — его идентификатор и не меняется',
                               'the name of a pool is its id and cannot be changed'),
                    action=tr('создайте новый пул с нужным именем',
                              'create a new pool with the name you want'))
            if policy := _pool_policy(body):
                store.set_policy(pool_id, policy)
            if body.get('desired') is not None or body.get('reserve') is not None or \
                    body.get('minimum') is not None:
                store.set_target(pool_id, desired=body.get('desired'), reserve=body.get('reserve'),
                                 minimum=body.get('minimum'))
            return _pool_dict(store.get(pool_id))
        return self._with_workbench(action)

    def _op_pools_start(self, call):
        """Starting a pool means filling it and then keeping it filled.

        `start` used to save `STATE_EMPTY` and return: the pool stayed 0/desired
        until something else refilled it, and nothing else did (F14, §7.13).  The
        save itself was broken too -- it passed a whole `PoolStatus` where
        `save_status` wants the state string and two keywords, so the route
        answered 500.

        The first refill is here, and so is the watch that keeps doing it:
        `pools.watch` was written, tested and started by nobody, so a pool that
        lost members after the first refill stayed lost.  The loop is started by
        the same call that starts the pool and stopped by the same ``pause``,
        which is what makes "watch restores the pool" true rather than a
        function nobody reaches.
        """
        def action(workbench):
            from proxy_workbench.gateway.rotation import pools as pools_module
            pool_id = str(call.params.get('id'))
            store = workbench.pools()
            started = pools_state_for('start', store.status(pool_id))
            store.save_status(pool_id, started.state,
                              deficit_reason=started.deficit_reason,
                              next_attempt_at=started.next_attempt_at)
            body = _status_dict(workbench.pool_refill(
                pool_id, pool_candidate_source(workbench.conn)))
            if _pool_watch_asked(call):
                body['watch'] = pools_module.watch_registry(self.data).start(
                    pool_id, source_factory=pool_candidate_source,
                    budget=call_budget(call))
            else:
                body['watch'] = pools_module.watch_registry(self.data).stop(pool_id)
            body['watching'] = body['watch']['watching']
            return body
        return self._with_workbench(action)

    def _op_pools_pause(self, call):
        def action(workbench):
            body = self._pool_transition(workbench, call.params.get('id'), 'pause')
            # The watch belongs to the pool, so pausing the pool stops it.
            from proxy_workbench.gateway.rotation import pools as pools_module
            body['watch'] = pools_module.watch_registry(self.data).stop(
                str(call.params.get('id')))
            body['watching'] = body['watch']['watching']
            return body
        return self._with_workbench(action)

    def _pool_transition(self, workbench, pool_id, action):
        store = workbench.pools()
        moved = pools_state_for(action, store.status(str(pool_id)))
        store.save_status(str(pool_id), moved.state,
                          deficit_reason=moved.deficit_reason,
                          next_attempt_at=moved.next_attempt_at)
        return _status_dict(store.status(str(pool_id)))

    def _op_pools_refill(self, call):
        """Refill *this* pool and report what it can serve afterwards.

        The route answered 202 and queued a check of whatever collection the body
        named -- by default the public base -- while `call.params['id']`, the pool
        the caller actually asked about, was never read.  `pools.refill` and
        `Workbench.pool_refill` existed and nothing called them, so a pool created
        with `--desired 5` stayed 0/5 and the caller was told "job queued" (F14,
        §7.13 "Maintained N is restored from the reserve/sources").
        """
        def action(workbench):
            status = workbench.pool_refill(
                str(call.params.get('id')),
                pool_candidate_source(workbench.conn))
            body = _status_dict(status)
            body['kind'] = 'pool_refill'
            body['pool_id'] = str(call.params.get('id'))
            return body
        return self._with_workbench(action)

    def _op_pools_recheck(self, call):
        """Measure the pool's own collection, as the job the route promises.

        The route used to create a ``pool_recheck`` job and return its id, and
        nothing in the tree ever ran a job of that kind: the client held a job
        id for work that could not start.  The job is now created *and executed*
        through the one engine, so the observations, the per-item states and the
        events all belong to the job the client was given, and a run that cannot
        start closes the job with its refusal instead of leaving it dangling.
        """
        def action(workbench):
            from proxy_workbench.proxies.checks import engine
            from proxy_workbench.proxies.jobs import store as jobs_module
            pool_id = str(call.params.get('id'))
            spec = workbench.pools().require(pool_id)
            collection = str(spec.collection_id)
            items = self._collection_check_queue(workbench.conn, collection)
            job = workbench.jobs().submit(
                'pool_recheck',
                jobs_module.Scope(collection_id=collection, profile_id=spec.profile_id,
                                  profile_revision=int(spec.profile_revision),
                                  profile_digest=spec.profile_id,
                                  filters={'protocol': (call.body or {}).get('protocol', 'all')},
                                  budgets={'max_seconds': (call.body or {}).get('max_seconds')}),
                items, idempotency_key=call.idempotency_key)
            if job.state in ('succeeded', 'partial', 'cancelled', 'failed'):
                # A replay of the same idempotency key returns the job that
                # request produced, already finished; it must not measure again.
                return {'job_id': job.id, 'kind': 'pool_recheck', 'state': job.state,
                        'pool_id': pool_id, 'collection_id': collection, 'items': len(items),
                        'replayed': True}
            report = engine.run_pool_recheck(
                workbench, pool_id, job_id=job.id,
                protocol=(call.body or {}).get('protocol', 'all'),
                max_seconds=(call.body or {}).get('max_seconds'))
            report.update({'kind': 'pool_recheck', 'items': len(items), 'replayed': False})
            return report
        return self._with_workbench(action)
