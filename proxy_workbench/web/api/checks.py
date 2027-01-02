"""Queue construction and job submission for the /v1 check and collection routes."""
from __future__ import annotations

import json

from . import v1 as apiv1
from proxy_workbench.proxies.checks import engine as proxytool
from .collections import _close, schema_public_collection
from proxy_workbench.base.i18n import tr


def collection_check_queue(conn, collection, *, endpoint=None, limit=None, protocol='all'):
    """Freeze only the requested endpoint IDs, in canonical address order."""
    from proxy_workbench.proxies.jobs.store import QueueItem

    if endpoint is not None:
        row = conn.execute(
            'SELECT e.id FROM endpoints e WHERE e.canonical=? AND EXISTS '
            '(SELECT 1 FROM membership m WHERE m.collection_id=? AND m.endpoint_id=e.id)',
            (endpoint, collection)).fetchone()
        if row is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
        return [QueueItem(endpoint_id=row[0], access_id=proxytool.PUBLIC_ACCESS_ID, access_revision=1)]

    return proxytool.collection_queue(conn, collection, limit=limit, protocol=protocol)


class CheckOperationsMixin:
    """Submit checks and searches to the durable queue."""

    def _op_checks_collect(self, call):
        """Accept a collection run and hand it to the job store.

        The engine runs the work in its own process; what this returns is the
        durable job record, so the same idempotency key can be replayed and a
        client can watch the run without owning it (F11, F29 acceptance 3).
        """
        from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs_module

        body = call.body or {}
        budgets = self._check_job_options(body, 'collect')
        collection_id = str(body.get('collection_id') or schema_public_collection())
        apiv1.require_scope(call.principal, 'collection', collection_id)
        # A collect run still measures something, so the scope names the profile
        # it runs under; the published one is the default rather than a blank.
        profile_id = str(body.get('profile_id') or self.published_profile_id())
        revision = int(body.get('profile_revision') or 1)
        store, conn = self._job_store()
        if store is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                 details={'reason': 'no writable database'},
                                 action=tr('откройте папку данных программы',
                                           'open the program data folder first'))
        try:
            if not conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL',
                                (collection_id,)).fetchone():
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            scope = jobs_module.Scope(collection_id=collection_id, profile_id=profile_id,
                                      profile_revision=revision,
                                      filters={'mode': str(body.get('mode') or 'collect_only'),
                                               'want': int(body.get('want') or 0)}, budgets=budgets)
            job = store.submit('collect', scope, (), idempotency_key=call.idempotency_key)
        except jobs_module.IdempotencyConflict:
            # Nothing is running: waiting, as the next answer advises, would not help.
            raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409,
                                 action=tr('повторите с новым Idempotency-Key',
                                           'repeat with a new Idempotency-Key')) from None
        except jobs_module.JobError as exc:
            raise apiv1.ApiError('E_CONFLICT_BUSY', status=409,
                                 details={'reason': str(exc)},
                                 action=tr('дождитесь окончания текущего задания',
                                           'wait for the running job to finish')) from None
        finally:
            _close(conn)
        jobrunner.notify_queued(self.db_path, job)
        return {'job_id': job.id, 'state': job.state, 'collection_id': collection_id,
                'created_at': job.created_at}

    def _op_checks_recheck(self, call):
        return self._submit_collection_job(call, 'recheck')

    def _op_checks_check(self, call):
        return self._submit_collection_job(call, 'check')

    def _op_checks_plan(self, call):
        from proxy_workbench.proxies.own.search import api as private_find_api
        return private_find_api.plan(self, call)

    def _op_checks_run(self, call):
        body = call.body or {}
        if 'local_input_ids' in body:
            for field in ('collection_id', 'profile_id', 'profile_revision'):
                if not body.get(field) or (field == 'profile_id' and body[field] == 'unprofiled'):
                    raise apiv1.field_error(field, 'select a private collection and a saved profile revision')
            for field in ('no_sources', 'prioritize_sources', 'private_find', 'require_robots'):
                if body.get(field):
                    raise apiv1.field_error(field, 'incompatible with local_input_ids')
        if body.get('require_robots') and (
                not body.get('no_sources') or not body.get('profile_revision')
                or not body.get('profile_id') or body['profile_id'] == 'unprofiled'):
            raise apiv1.field_error('require_robots', 'requires a stored-only run and a pinned revision')
        if body.get('private_find') is True:
            from proxy_workbench.proxies.own.search import api as private_find_api
            return self._with_workbench(lambda workbench: private_find_api.submit(workbench, call, service=self))
        if any(name in body for name in ('plan_id', 'confirm_plan', 'advance_from', 'region', 'confirm_region')):
            raise apiv1.field_error('private_find', 'required to confirm a private search plan')
        if 'countries' in body:
            raise apiv1.field_error('countries', 'requires private_find=true')
        return self._submit_collection_job(call, 'run')

    def _op_checks_quick_test(self, call):
        """A quick test is a job with a budget, not a request that never returns."""
        return self._submit_collection_job(call, 'quick_test')

    def _check_job_options(self, body, kind):
        """Do not accept execution controls the selected worker cannot honour."""
        budgets = dict(body.get('budget') or {})
        if kind == 'run' and body.get('no_sources'):
            for name in ('collection_id', 'profile_id'):
                if not body.get(name):
                    raise apiv1.field_error(name, 'set an explicit value for a stored-only run')
            for name in ('prioritize_sources', 'check_as_collected', 'collect_budget'):
                if body.get(name) or (name == 'collect_budget' and name in body):
                    raise apiv1.field_error(name, 'incompatible with no_sources')
        if 'max_cost' in budgets:
            raise apiv1.field_error('budget.max_cost', 'monetary cost limits are not supported')
        mode = body.get('mode')
        supported = (None, 'collect_only') if kind == 'collect' else (None, 'full')
        if mode not in supported:
            raise apiv1.field_error('mode', 'use collect_only for collection or full for checks')
        if 'count_what' in body and 'want' not in body:
            raise apiv1.field_error('count_what', 'set want to the required number of matches')
        if body.get('cancel_on_goal') and 'want' not in body:
            raise apiv1.field_error('cancel_on_goal', 'set want to the required number of matches')
        for name in ('workers', 'rate'):
            if name in body:
                budgets[name] = body[name]
        if body.get('max_seconds') is not None:
            budgets['max_seconds'] = min(body['max_seconds'], budgets.get('max_seconds', body['max_seconds']))
        return budgets

    def _submit_collection_job(self, call, kind):
        from proxy_workbench.proxies.checks import engine
        from proxy_workbench.proxies.jobs import store as jobs_module
        from proxy_workbench.proxies.jobs import runner as jobrunner

        def action(workbench):
            body = call.body or {}
            budgets = self._check_job_options(body, kind)
            collection = str(body.get('collection_id') or schema_public_collection())
            apiv1.require_scope(call.principal, 'collection', collection)
            conn = workbench.conn
            if not conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL',
                                (collection,)).fetchone():
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            endpoint = None
            if kind == 'quick_test':
                endpoint = engine.normalize_custom(body.get('endpoint'))
                if endpoint is None:
                    raise apiv1.field_error('endpoint', 'a valid credential-free proxy address is required')
            protocol = body.get('protocol', 'all')
            items = [] if kind == 'run' else collection_check_queue(
                conn, collection, endpoint=endpoint, limit=budgets.get('max_items'), protocol=protocol)
            profile_id, revision, raw = jobrunner.resolve_profile(
                workbench, body.get('profile_id') or self.published_profile_id(),
                body.get('profile_revision'), active=kind == 'run')
            if kind == 'run' and body.get('profile_revision', revision) != revision:
                raise apiv1.field_error('profile_revision', 'the requested profile revision is unavailable')
            filters = {'protocol': protocol, 'want': int(body.get('want') or 0)}
            if kind == 'run':
                filters['collect_budget'] = dict(body.get('collect_budget') or {})
                # An omitted or false opt-in must keep the original run digest.
                for name in ('prioritize_sources', 'check_as_collected', 'no_sources'):
                    if body.get(name):
                        filters[name] = True
            for name in ('max_per_host', 'min_host_interval_s', 'count_what', 'cancel_on_goal', 'reuse_fresh'):
                if name in body:
                    filters[name] = body[name]
            digest = profile_id
            if kind == 'run' and 'local_input_ids' in body:
                from proxy_workbench.proxies.jobs import run_inputs
                filters['local_inputs'], counts = run_inputs.selection(workbench, call, collection)
                # Preserve the digest of requests staged before row counts.
                if any(counts):
                    filters['staged_candidates'] = counts
                filters['input_owner'] = run_inputs.owner(call)
                if profile_id != body['profile_id']:
                    raise apiv1.field_error('profile_id', 'select the exact saved profile ID')
                digest = jobrunner._sample_profile_digest(raw)
            if kind == 'run' and body.get('require_robots'):
                from proxy_workbench.integrations.mcp import robots as mcp_robots
                policy_digest = mcp_robots.require(workbench.data, collection, profile_id, revision, raw)
                if policy_digest is not None:
                    filters['robots_digest'] = policy_digest
                digest = jobrunner._sample_profile_digest(raw)
                filters['require_robots'] = True
            scope = jobs_module.Scope(collection_id=collection,
                                      profile_id=profile_id, profile_revision=revision,
                                      profile_digest=digest,
                                      filters=filters, budgets=budgets)
            idem = call.idempotency_key
            if kind == 'run' and idem:
                # The job table has a single namespace, unlike HTTP's
                # per-principal, per-route replay cache. Keep the durable
                # key outside the 128-character range of raw API keys.
                import hashlib
                identity = json.dumps([call.principal.key_id, call.operation, idem])
                idem = 'run:' + hashlib.sha512(identity.encode()).hexdigest()
            try:
                job = workbench.jobs().submit(kind, scope, items, idempotency_key=idem)
            except jobs_module.IdempotencyConflict as exc:
                if kind != 'run':
                    raise
                raise apiv1.ApiError(exc.code, status=409) from None
            jobrunner.notify_queued(self.db_path, job)
            return {'job_id': job.id, 'kind': job.kind, 'state': job.state,
                    'collection_id': collection, 'items': len(items),
                    **({'collect_budget': filters['collect_budget']} if kind == 'run' else {}),
                    **({'check_as_collected': True} if filters.get('check_as_collected') else {}),
                    **({'no_sources': True} if filters.get('no_sources') else {}),
                    **({'inputs_total': len(filters['local_inputs'])} if filters.get('local_inputs') else {}),
                    'budget': budgets}
        return self._with_workbench(action)
