"""Selection, row actions and bulk operations."""
from __future__ import annotations

import argparse
import asyncio
import copy
import hmac
import re
import sqlite3
from contextlib import closing, nullcontext

from proxy_workbench.base import http_outcomes
from .result_pages import PAGE_SIZE_MAX, FRESHNESS_FRESH, in_results
from .result_scope import PAGE_SIZE
from .settings import _settings_lock, _write_imported_settings
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.maintenance import exclusive_lock


# Bulk actions that change stored state can be undone; a scan cannot.
RECOVERABLE_OPS = frozenset({'tag', 'untag', 'note', 'favorite', 'unfavorite', 'exclude', 'include', 'denylist'})
BULK_OPS = frozenset({'recheck', 'export', 'copy', 'tag', 'untag', 'note', 'favorite',
                      'unfavorite', 'exclude', 'include', 'denylist'})
BULK_SCOPES = frozenset({'page', 'selected', 'all_matching'})


class ResultActionsMixin:
    # -- bulk scope -------------------------------------------------------

    def _action_rows(self, payload):
        from proxy_workbench.proxies.checks import engine as core
        """Resolve only signed measurements in the current filtered view."""
        changed = 'Область изменилась: обновите таблицу и повторите действие.'
        values, scope, query = payload.get('proxies'), payload.get('scope'), payload.get('query')
        batch = 'detail_tokens' in payload
        if (scope not in BULK_SCOPES or not isinstance(query, dict) or not isinstance(values, list)
                or not values or (batch and (payload['op'] != 'recheck' or 'detail_token' in payload))
                or (not batch and (scope != 'selected' or len(values) != 1))):
            raise ValueError(changed)
        if len(values) > PAGE_SIZE:
            raise ValueError(tr(f'Не более {PAGE_SIZE} адресов за одну перепроверку.',
                                f'Re-check up to {PAGE_SIZE} addresses at a time.'))
        tokens = payload['detail_tokens'] if batch else [payload.get('detail_token')]
        if (not isinstance(tokens, list) or len(tokens) != len(values)
                or any(not isinstance(t, str) or not re.fullmatch('[0-9a-f]{64}', t) for t in tokens)):
            raise ValueError(changed)
        normalize = core.normalize_custom if payload['op'] == 'copy' else core.normalize
        if any(not isinstance(p, str) or normalize(p) != p for p in values):
            raise ValueError('Нужен публичный IP-адрес, порт и протокол без логина или пароля.')
        selected = dict(zip(values, tokens))
        plan = self.result_plan(self.query_of(query))
        if len(selected) != len(values) or not plan['profile'] or plan['digest'] != payload.get('scope_digest'):
            raise ValueError(changed)
        offset, limit = plan['offset'], plan['limit']
        if batch and scope == 'selected':
            # Explicit selections can span pages. Never widen publication
            # visibility or fetch an unbounded page just to verify 50 rows.
            conn = self.read_connection()
            with closing(conn) if conn is not None else nullcontext():
                if not in_results(conn, plan, selected):
                    raise ValueError(changed)
            plan = dict(plan, only=frozenset(selected))
            offset, limit = 0, PAGE_SIZE_MAX
        elif scope == 'all_matching':
            offset, limit = 0, PAGE_SIZE
        page, total, _, cfg = self.scoped_rows(plan, offset=offset, limit=limit, detail_tokens=True)
        rows = {r['proxy']: r for r in page if r['proxy'] in selected
                and hmac.compare_digest(r['detail_token'], selected[r['proxy']])}
        if (rows.keys() != selected.keys() or (scope != 'selected' and len(page) != len(rows))
                or (scope == 'all_matching' and len(rows) != total)):
            raise ValueError(changed)
        return plan, rows, cfg

    def _recheck_rows(self, plan, rows, cfg, scope, *, pending=None):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        """Run one bounded, frozen queue immediately without publishing an export."""
        from .app import QUICK_TEST_DEADLINE_S
        from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
        changed = 'Область изменилась: обновите таблицу и повторите действие.'
        first = next(iter(rows.values()))
        collection, revision, profile = first.get('collection_id'), first.get('profile_revision'), plan['profile']
        if (not collection or profile == 'unprofiled' or plan['collection'] not in ('', collection)
                or plan['measured_collection'] not in ('', collection)
                or any(row.get('collection_id') != collection or row.get('profile_revision') != revision
                       or row.get('profile_id') != profile or row.get('access_id') != core.PUBLIC_ACCESS_ID
                       or row.get('access_revision') != 1 or row.get('access_ref')
                       or row.get('credentials_state') == 'reference' or row.get('network_id') != core.snapshot_network(cfg)
                       for row in rows.values())):
            raise ValueError(changed)
        # A standalone refresh must not launch direct judge or DNSBL calls or
        # replace a service-specific verdict with an unrelated HTTP verdict.
        if (not cfg.get('targets') or cfg.get('anonymity') or cfg.get('capabilities')
                or cfg.get('mode') not in (None, 'services')
                or not all(isinstance(item, dict) and item.get('url') for item in cfg['targets'])
                or (cfg.get('reputation') or {}).get('dnsbl_enabled')):
            raise ValueError(tr('Для этого профиля запустите полную проверку.',
                                'Run a full check for this profile.'))
        with core.Workbench(self.data) as workbench:
            conn, store = workbench.conn, workbench.jobs()

            def unchanged(proxy):
                endpoint = schema.endpoint_id(proxy)
                active = jobrunner.resolve_profile(workbench, profile, active=True)
                return (active == (profile, revision, cfg)
                        and revision == (plan['status'].get('profile_revision') or 1)
                        and conn.execute('SELECT 1 FROM membership m JOIN collections c ON c.id=m.collection_id '
                                         'JOIN endpoints e ON e.id=m.endpoint_id '
                                         'JOIN results r ON r.endpoint_id=e.id AND r.proxy=e.canonical '
                                         'WHERE m.collection_id=? AND m.endpoint_id=? AND e.canonical=? '
                                         'AND c.archived_at IS NULL AND r.profile_id=? AND r.profile_revision=? '
                                         'AND r.access_id=? AND r.access_revision=1',
                                         (collection, endpoint, proxy, profile, revision, core.PUBLIC_ACCESS_ID)).fetchone()
                        and not conn.execute('SELECT 1 FROM results WHERE profile_id=? AND endpoint_id=? '
                                             'AND access_id=? AND (profile_revision>? OR access_revision>1)',
                                             (profile, endpoint, core.PUBLIC_ACCESS_ID, revision)).fetchone()
                        and self._verified_detail_record(conn, plan, cfg, proxy, rows[proxy]['detail_token']))

            if not all(unchanged(proxy) for proxy in rows):
                raise ValueError(changed)
            if store.jobs(state='running', limit=1):
                raise jobs.Busy()
            denylist = core.load_local_denylist(self.data)
            if denylist.error or any(denylist.match(proxy) for proxy in rows):
                raise ValueError(tr('Проверьте локальный denylist.', 'Check the local denylist.'))
            config = dict(cfg)
            args = argparse.Namespace(attempts=cfg['attempts'], timeout=cfg['timeout'], max_bytes=cfg['max_bytes'])
            config['targets'] = core.validate_targets(copy.deepcopy(cfg['targets']), args,
                                                      request_profile=cfg.get('request_profile'))['targets']
            core.probe_plan(config)
            core.validate_speedtest(config.get('speedtest'))
            minimum = jobrunner._saved_min_success(cfg)
            deadline = QUICK_TEST_DEADLINE_S
            settings = self._read_settings()[0]
            workers = min(4, settings['workers'], len(rows))
            job_id = core.submit_scan_job(workbench, conn, 'recheck', profile=profile, profile_revision=revision,
                                          collection_id=collection, candidates=rows,
                                          filters={'interactive_recheck': True},
                                          budgets={'workers': workers, 'max_seconds': deadline, 'rate': settings['rate']})
            state = {}

            def require_current(address, *, writing=False):
                # Another client can edit a profile or remove a member during
                # I/O. Pin the final validation to the engine's write transaction.
                try:
                    if writing and not conn.in_transaction:
                        conn.execute('BEGIN IMMEDIATE')
                    rules = core.load_local_denylist(self.data)
                    valid = ((pending is None or not pending.cancelled)
                             and address in rows and not rules.error and not rules.match(address)
                             and store.job(job_id).state == 'running' and unchanged(address))
                except (jobs.JobError, ValueError, sqlite3.Error, OSError):
                    valid = False
                if not valid:
                    raise core.MeasurementDeferred('E_CONFLICT_REVISION', changed)

            async def probe(address, config, limiter):
                from proxy_workbench.proxies.checks import pipeline
                budget = pipeline.CURRENT_REQUEST_BUDGET.get() if pending is not None else None
                if budget is not None:
                    check = budget.before_request

                    def before_request():
                        if pending.cancelled:
                            raise core.MeasurementDeferred('E_CONFLICT_REVISION', changed)
                        if check is not None:
                            check()

                    budget.before_request = before_request
                try:
                    require_current(address)
                    result = await core.check_proxy(address, config, limiter)
                    require_current(address, writing=True)
                    return result
                except (core.MeasurementDeferred, pipeline.BudgetExhausted):
                    raise
                except Exception as exc:
                    if pending is None or core.local_os_error(exc) is not None:
                        raise
                    # An internal exception is not evidence that the endpoint failed.
                    raise core.MeasurementDeferred('E_CONFLICT_REVISION', changed) from None
                finally:
                    if budget is not None:
                        budget.before_request = check

            async def screen(address, config):
                return await core.screen_proxy(address, config.get('reputation') or {}, denylist)

            try:
                asyncio.run(core.scan(conn, config, workers=workers, rate=settings['rate'], progress=False, recheck=True,
                                      probe=probe, screen=screen,
                                      profile_id=profile, profile_revision=revision, collection_id=collection,
                                      job_id=job_id, job_store=store, min_success=minimum, denylist=denylist,
                                      max_age_seconds=self.status_max_age(plan['status']),
                                      deadline_s=deadline, run_state=state))
                if state.get('checked') != len(rows) or state.get('store_failures') or state.get('job_item_failures'):
                    state['state'] = 'partial'
                job = store.record_execution(job_id, state)
            except Exception:
                conn.rollback()
                store.fail(job_id, reason_code=jobs.CODE_INTERRUPTED)
                raise ValueError(tr('Проверка прервана.', 'Check interrupted.')) from None
        return dict(op='recheck', scope=scope, count=len(rows), job=dict(id=job_id, state=job.state),
                    stored=job.state == 'succeeded', passed=state.get('passed') == len(rows),
                    checked=state.get('checked', 0), passed_count=state.get('passed', 0),
                    stop_reason=state.get('stop_reason'))

    def _row_action(self, payload):
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.proxies.jobs import store as jobs
        op = payload['op']
        if op == 'copy':
            plan, rows, _ = self._action_rows(payload)
            row = next(iter(rows.values()))
            proxy = row['proxy']
            if (row['freshness'] != FRESHNESS_FRESH or payload.get('format') not in ('uri', 'hostport')
                    or (plan['published'] and proxy not in plan['snapshot'].admitted)):
                raise ValueError('Обновите таблицу и выберите свежие результаты.')
            return dict(op=op, scope='selected', count=1,
                        text=proxy if payload['format'] == 'uri' else proxy.partition('://')[2])
        busy = 'Проверка уже идёт. Сначала остановите её.'
        if op not in ('recheck', 'denylist'):
            raise ValueError('Неизвестная массовая операция.')
        if self.running():
            raise ValueError(busy)
        try:
            with exclusive_lock(self.data / 'workbench.lock'):
                plan, rows, cfg = self._action_rows(payload)
                if self.running():
                    raise ValueError(busy)
                if op == 'recheck':
                    return self._recheck_rows(plan, rows, cfg, payload['scope'])
                proxy = next(iter(rows))
                with self.mutex, self.history.lock, _settings_lock(self.data):
                    (settings, side), _, _ = self._restored_denylist({'removed': []})
                    if not settings['reputation']['local_enabled']:
                        raise ValueError(tr('Включите локальный denylist.', 'Enable the local denylist.'))
                    if core.load_local_denylist(self.data).match(proxy):
                        return dict(op=op, scope='selected', count=0, added=[])
                    text = '\n'.join(filter(None, (settings['denylist'].rstrip(), proxy)))
                    candidate = self._prepare_settings(dict(settings, denylist=text))
                    previous = self._history_document()
                    entry = self.record_history('denylist', 'denylist: 1', {'kind': 'denylist', 'removed': [proxy]},
                                                count=1, document=previous)
                    try:
                        _write_imported_settings(self.data, candidate, True, side)
                    except (OSError, ValueError):
                        self.history.write(previous)
                        raise
                    entry.pop('undo', None)
                    return dict(op=op, scope='selected', count=1, added=[proxy], history=entry)
        except (RuntimeError, jobs.Busy):
            raise ValueError(busy) from None
        except jobs.JobError:
            raise ValueError('Область изменилась: обновите таблицу и повторите действие.') from None

    def resolve_scope(self, payload):
        from proxy_workbench.proxies.checks import engine as core
        """Server-side scope resolution: the browser sends a filter, not rows."""
        from .app import MAX_BULK_SELECTION, MAX_SELECTION
        scope = (payload or {}).get('scope')
        if scope not in BULK_SCOPES:
            raise ValueError('Неизвестная область массовой операции.')
        if scope == 'selected':
            values = (payload or {}).get('proxies')
            if not isinstance(values, list) or not 1 <= len(values) <= MAX_SELECTION:
                raise ValueError(f'Выберите от 1 до {MAX_SELECTION} прокси.')
            query = payload.get('query') or {}
            if not isinstance(query, dict):
                raise ValueError('Некорректные условия выборки.')
            if 'stable_only' in query or any(query.get(key) for key in ('mark', 'tag', 'note_q', 'network_type')):
                current = self.result_plan(self.query_of(query))
                if current['digest'] != payload.get('scope_digest'):
                    raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
            proxies = []
            normalize = (core.normalize_custom if payload.get('op') in ('favorite', 'unfavorite', 'tag', 'untag', 'note')
                         else core.normalize)
            for value in values:
                normalized = normalize(value) if isinstance(value, str) else None
                if normalized and normalized not in proxies:
                    proxies.append(normalized)
            if not proxies:
                raise ValueError('Выбранные адреса не распознаны.')
            if query.get('stable_only') and any(p not in current['stable_members'] for p in proxies):
                raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
            if query.get('network_type') and any(current['network_lookup'](p) != current['network_type'] for p in proxies):
                raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
            return proxies
        plan = self.result_plan(self.query_of((payload or {}).get('query') or {}))
        expected = (payload or {}).get('scope_digest')
        if (expected or plan.get('network_type') or plan.get('stable_only')) and expected != plan['digest']:
            # F19: a selection or an "all matching" action must not silently
            # move to another scope after filters or generation changed.
            raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
        page = scope == 'page'
        rows, _, _, _ = self.scoped_rows(plan, offset=plan['offset'] if page else 0,
                                         limit=plan['limit'] if page else None)
        if (self._network_changed(plan) or self._stability_changed(plan)
                or ('annotation_revision' in plan and self._annotation_snapshot()[2] != plan['annotation_revision'])):
            raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
        proxies = [row['proxy'] for row in rows if row.get('proxy')]
        if len(proxies) > MAX_BULK_SELECTION:
            raise ValueError(f'Слишком много строк ({len(proxies)}). Сузите фильтры.')
        return proxies

    def bulk(self, payload):
        """One bulk action over page / selected / all-matching rows."""
        from .app import MAX_BULK_COPY, MAX_BULK_SELECTION
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        op = payload.get('op')
        if op not in BULK_OPS:
            raise ValueError('Неизвестная массовая операция.')
        if payload.get('network_type') or 'stable_only' in payload:
            raise ValueError('Передайте фильтры в условиях текущей выборки.')
        if 'detail_token' in payload or 'detail_tokens' in payload:
            return self._row_action(payload)
        scope = payload.get('scope', 'selected')
        if scope not in BULK_SCOPES:
            raise ValueError('Неизвестная область массовой операции.')
        proxies = self.resolve_scope(payload)
        if not proxies:
            raise ValueError('В этой области нет строк.')
        common = dict(op=op, scope=scope, count=len(proxies))
        if op in ('recheck', 'export'):
            action = 'recheck' if op == 'recheck' else 'export'
            if op == 'export' and scope != 'selected' and not payload.get('settings'):
                raise ValueError('Для экспорта всей выборки сначала сохраните настройки.')
            body = dict(action=action, selection=proxies, settings=payload.get('settings'))
            if op == 'export':
                body['q'] = payload.get('q', '')
                query = payload.get('query') or {}
                if isinstance(query.get('quick'), str) and (query['quick'] in http_outcomes.ATTEMPT_FILTERS
                                                            or query['quick'] in http_outcomes.REFERENCE_FILTERS):
                    body['quick'] = query['quick']
                if 'country' in query and isinstance(body['settings'], dict):
                    body['settings'] = dict(body['settings'], countries=query['country'])
                    body['country_basis'] = query.get('country_basis', 'endpoint')
                    body['country_unknown'] = query.get('country_unknown', 'exclude')
            job = self.start(body, max_selection=MAX_BULK_SELECTION)
            entry = self.record_history('job', f'{op}: {len(proxies)}', None, count=len(proxies),
                                        scope=scope, job_id=job.get('id'))
            return dict(common, job=job, history=entry)
        if op == 'copy':
            if len(proxies) > MAX_BULK_COPY:
                raise ValueError(f'Слишком много строк для копирования ({len(proxies)}).')
            return dict(common, text='\n'.join(proxies) + '\n', history=None)
        value = None
        if op in ('tag', 'untag'):
            value = str(payload.get('tag') or '').strip()[:40]
            if not value:
                raise ValueError('Укажите тег.')
        elif op == 'note':
            value = str(payload.get('note') or '').strip()[:2000]
        if op == 'denylist':
            added = self.add_denylist(dict(proxies=proxies))
            entry = self.record_history('denylist', f'denylist: {added["count"]}',
                                        {'kind': 'denylist', 'removed': list(added['added'])},
                                        count=added['count'])
            return dict(common, added=added['added'], count=len(added['added']), history=entry)
        with self.history.lock:
            changed, undo = self.set_annotation(proxies, op, value)
            summary = f'{op}: {changed}'
            entry = self.record_history('annotations', summary, undo if op in RECOVERABLE_OPS else None,
                                        count=changed)
        return dict(common, changed=changed, history=entry)
