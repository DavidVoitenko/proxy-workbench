"""Source settings, catalog, refresh and comparison operations for /v1.

WorkbenchService supplies the database and clock, access checks, workbench
error handling and job recording. The legacy HTTP endpoints share the
catalog selection through the same service.
"""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from . import v1 as apiv1
from proxy_workbench.proxies.checks import engine as proxytool
from .collections import _close, schema_public_collection
from proxy_workbench.base.i18n import tr


#: Where the user's own source list lives.  It is a separate file from the
#: bundled catalog so an update never rewrites a choice the user made.
SOURCE_SETTINGS = 'sources.json'
SOURCE_FORMAT_ALIASES = {'text': 'http', 'json': 'json-records', 'csv': 'fields',
                         'page_json': 'page-json', 'html': 'html-table'}


def read_source_settings(data):
    """The user's own source list plus the ones they switched off."""
    path = Path(data) / SOURCE_SETTINGS
    try:
        stored = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError):
        stored = {}
    if isinstance(stored, list):
        stored = {'sources': stored}
    elif not isinstance(stored, dict):
        stored = {}
    sources = [str(item) for item in (stored.get('sources') or []) if isinstance(item, str)]
    disabled = [str(item) for item in (stored.get('disabled') or []) if isinstance(item, str)]
    return {'sources': sources, 'disabled': disabled}


def write_source_settings(data, settings):
    """Persist the user's source list; an unwritable folder is an error, not a loss."""
    path = Path(data) / SOURCE_SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(dict(settings), ensure_ascii=False, indent=1) + '\n',
                         encoding='utf-8')
    temporary.replace(path)
    return settings


#: The keys of one F21 cohort, in the order ``Workbench.source_cohort`` takes
#: them.  Read from the engine so a rename there cannot leave this building a
#: different window than the one the function documents.
COHORT_KEYS = ('start', 'end', 'profile_id', 'profile_revision', 'collection_id',
               'min_success', 'label')


def _compare_source_ids(call):
    """The publisher ids of a comparison, as the body stated them."""
    body = call.body or {}
    raw = body.get('sources') or []
    if isinstance(raw, str):
        raw = [raw]
    wanted = tuple(dict.fromkeys(str(item).strip() for item in raw if str(item).strip()))
    if not wanted:
        raise apiv1.field_error(
            'sources', tr('нужен хотя бы один источник для сравнения',
                          'at least one source is needed for a comparison'))
    return wanted


def require_named_collections(call):
    """Every collection a comparison names must be inside the key's scope.

    The comparison routes take ``collection_id`` at the top level, inside
    ``cohort`` and inside each of ``cohorts``; none of them was checked, so a
    key limited to one collection could read the numbers of any other.  A
    scoped key that names no collection would compare across all of them, so
    it has to name one of its own.
    """
    body = call.body or {}
    cohorts = [item for item in body.get('cohorts') or () if isinstance(item, dict)]
    named = [body.get('collection_id'), (body.get('cohort') or {}).get('collection_id')]
    named += [item.get('collection_id') for item in cohorts]
    named = [str(value) for value in named if value]
    if not named or (not body.get('collection_id')
                     and any(not item.get('collection_id') for item in cohorts)):
        raise apiv1.field_error(
            'collection_id', tr('ключ ограничен коллекциями: укажите одну из них',
                                'the key is limited to collections: name one of them'))
    for value in named:
        apiv1.require_scope(call.principal, 'collection', value)


class SourceOperationsMixin:
    """Source operations dispatched by WorkbenchService.invoke."""

    # -- sources ------------------------------------------------------------

    def _source_settings(self):
        """The user's own source list, stored next to the data it feeds.

        It is a separate file from the bundled catalog on purpose: a catalog is
        read-only research, this file is the user's choice, and neither is
        rewritten by an update.
        """
        return read_source_settings(self.data)

    def _write_source_settings(self, settings):
        write_source_settings(self.data, settings)
        return settings

    def _catalog(self):
        return proxytool.sources_catalog(self.data)

    def _op_sources_catalog(self, call):
        """The versioned source catalog with its honest evidence states.

        The rows come from ``source_management.build_view`` -- the same view the
        CLI and the GUI get -- so every row carries the derived fields F13 asks
        for: ``support`` (supported / needs_adapter / needs_auth /
        experimental / unsupported) and ``dataset_group``, the key that tells
        "the same list published twice" from "two independent publishers".  The
        old handler returned the raw manifest, which has neither, and filtered
        by scanning the whole JSON of every row.
        """
        view = self._source_view(call)
        rows = view.get('sources') or []
        end = view.get('offset', 0) + len(rows)
        # One read of the catalog for the three header fields: an accepted
        # catalog in the data folder is ~650 KB of JSON that ``_catalog`` parses
        # and validates on every call, and this used to be done three times.
        catalog = self._catalog()
        return {'items': self._guard_objects(rows, call, 'id', 'sources'),
                'stream_id': 'sources-catalog',
                'next_seq': end if end < view.get('total', len(rows)) else None,
                'total': view.get('total', len(rows)),
                'offset': view.get('offset', 0),
                'limit': view.get('limit', len(rows)),
                'filters': view.get('filters'),
                'facets': view.get('facets'),
                'access_groups': view.get('access_groups'),
                'sets': view.get('sets'),
                'schema_version': catalog.get('schema_version'),
                'published_at': catalog.get('published_at'),
                'revision': catalog.get('revision')}

    def _source_view(self, call, *, source_ids=None, query=None):
        """``source_management.build_view`` over the local database."""
        from proxy_workbench.proxies.sources import management as source_management
        db = self._connection_ro()
        catalog = self._catalog()
        settings = source_management.selection_of(self._catalog_settings())
        runtime = source_management.runtime_snapshot(db, now=self.clock(), source_ids=source_ids)
        try:
            filters = source_management.parse_query(query) if query else {}
            filters.update({key: value for key, value in (call.query or {}).items()
                            if key in ('q', 'set', 'category', 'protocol', 'format', 'access',
                                       'state', 'sort', 'limit', 'offset')})
            for name, known in (('state', source_management.FILTER_STATES), ('sort', source_management.SORT_KEYS)):
                if filters.get(name) and filters[name] not in known:
                    raise apiv1.field_error(name, ', '.join(sorted(known)))
            if call.query.get('cursor_seq') is not None:
                filters['offset'] = call.query['cursor_seq']
            if call.query.get('query') and not filters.get('q'):
                filters['q'] = call.query['query']
            return source_management.build_view(
                catalog, settings, runtime=runtime,
                query=filters,
                redact=not self._principal_can_read_secrets(call), now=self.clock(), db=db)
        finally:
            _close(db)

    def _principal_can_read_secrets(self, call):
        principal = getattr(call, 'principal', None)
        return bool(principal is not None and getattr(principal, 'include_secrets', False))

    def _connection_ro(self):
        try:
            return self.connection()
        except sqlite3.Error:
            return None

    def _catalog_settings(self):
        """The catalog selection document, migrated from whatever is on disk.

        The API used to work on a *separate* flat URL list (``sources.json``),
        which meant an id from ``/v1/sources/catalog`` could not be enabled,
        disabled or refreshed at all: two different notions of "a source" in
        one product.  Both are migrated into one document here.
        """
        from proxy_workbench.proxies.sources import catalog as source_catalog
        if proxytool._source_settings_path(self.data).exists():
            return proxytool.source_catalog_for(self.data)
        settings = self._source_settings()
        return source_catalog.migrate_settings(
            {'sources': settings['sources'], 'download_disabled_ids': settings['disabled']},
            self._catalog())

    def _write_catalog_settings(self, settings):
        return proxytool.write_source_settings(self.data, settings)

    def _op_sources_list(self, call):
        """The user's selection with what the last collection actually saw.

        One row per *catalog source*, not per raw URL: the id a client holds
        from ``/v1/sources/catalog`` is the id it can act on here, and every
        row carries the runtime snapshot the tables recorded.
        """
        view = self._source_view(call)
        items = []
        for row in view.get('sources') or []:
            item = dict(row)
            runtime = item.get('runtime') or {}
            item['addressed'] = int(runtime.get('accepted') or 0)
            item['seen'] = int(runtime.get('received') or 0)
            item['http_state'] = runtime.get('http_state')
            item['last_attempt_at'] = runtime.get('last_attempt_at')
            items.append(item)
        selection = view.get('selection') or {}
        end = view.get('offset', 0) + len(items)
        return {'items': self._guard_objects(items, call, 'id', 'sources'),
                'stream_id': 'sources', 'next_seq': end if end < view.get('total', len(items)) else None,
                'total': view.get('total', len(items)),
                'offset': view.get('offset', 0), 'limit': view.get('limit'),
                'selected': list(selection.get('selected_ids', ())),
                'disabled': list(selection.get('download_disabled_ids', ())),
                'custom': [item.get('id') for item in selection.get('custom_sources', ())]}

    def _op_sources_get(self, call):
        from proxy_workbench.proxies.sources import management as source_management
        wanted = str(call.params.get('id') or '')
        db = self._connection_ro()
        try:
            detail = source_management.detail_view(
                self._catalog(), self._catalog_settings(), wanted,
                runtime=source_management.runtime_snapshot(db, now=self.clock(),
                                                          source_ids=[wanted]),
                db=db, now=self.clock(),
                redact=not self._principal_can_read_secrets(call))
        finally:
            _close(db)
        if detail is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        if not self._guard_objects([detail], call, 'id', 'sources'):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        return detail

    def _op_sources_create(self, call):
        from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management
        body = call.body or {}
        self._source_override_fields(body)
        url = str(body.get('url') or '').strip()
        if not url:
            raise apiv1.field_error('url', tr('нужен URL источника', 'a source URL is required'))
        settings = self._catalog_settings()
        selection = settings.setdefault('source_selection', {})
        try:
            kind = SOURCE_FORMAT_ALIASES.get(body.get('format'), body.get('format') or 'http')
            custom = source_catalog.custom_source(url, kind)
        except ValueError as exc:
            raise apiv1.field_error('url', str(exc)) from None
        if custom['id'] in set(selection.get('selected_ids', ())):
            raise apiv1.ApiError('E_CONFLICT_REVISION', status=409, details={'url': url},
                                 message=tr('источник уже добавлен', 'the source is already added'))
        selection.setdefault('custom_sources', []).append(source_catalog.normalize_custom(custom))
        selection.setdefault('selected_ids', []).append(custom['id'])
        changed = source_management.select_ids(settings, [custom['id']], self._catalog())
        self._write_catalog_settings(changed)
        return {'id': custom['id'], 'url': custom['url'], 'enabled': True, 'created': True,
                'custom': True, 'format': kind,
                'sources': len(changed.get('source_selection', {}).get('selected_ids', []))}

    def _op_sources_update(self, call):
        """Re-point a *custom* source at a new URL; a catalog entry is not editable.

        Silently editing a catalog record would be a lie about what the
        publisher serves, so only a source the user added themselves can move.
        """
        from proxy_workbench.proxies.sources import catalog as source_catalog
        wanted = str(call.params.get('id') or '')
        body = call.body or {}
        self._source_override_fields(body)
        settings = self._catalog_settings()
        selection = settings.get('source_selection', {})
        customs = selection.get('custom_sources') or []
        for index, item in enumerate(customs):
            if isinstance(item, dict) and item.get('id') == wanted:
                try:
                    url = str(body.get('url') or item.get('url') or '').strip()
                    adapter = item.get('adapter') or {}
                    kind = (SOURCE_FORMAT_ALIASES.get(body.get('format'), body.get('format'))
                            if body.get('format') else
                            (adapter.get('config') or {}).get('legacy_kind') or adapter.get('kind') or 'http')
                    replacement = source_catalog.custom_source(url, kind)
                    if item.get('name'):
                        replacement['name'] = item['name']
                except ValueError as exc:
                    raise apiv1.field_error('url', str(exc)) from None
                customs[index] = source_catalog.normalize_custom(replacement)
                selection['selected_ids'] = [
                    replacement['id'] if value == wanted else value
                    for value in selection.get('selected_ids', [])]
                selection['download_disabled_ids'] = [
                    replacement['id'] if value == wanted else value
                    for value in selection.get('download_disabled_ids', [])]
                selection.get('specs', {}).pop(wanted, None)
                self._write_catalog_settings(settings)
                return {'id': replacement['id'], 'url': replacement['url'], 'updated': True,
                        'custom': True, 'format': kind}
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted},
                             message=tr('изменить можно только свой источник; запись каталога '
                                        'описывает опубликованный список',
                                        'only your own source can be changed; a catalog record '
                                        'describes a published list'))

    @staticmethod
    def _source_override_fields(body):
        """Reject knobs this selection document cannot persist or execute."""
        for field in ('interval_minutes', 'max_bytes'):
            if body.get(field) not in (None, 0):
                raise apiv1.field_error(field, tr(
                    'У источника нет своего интервала: задайте interval_minutes расписанию в /v1/schedules.',
                    'A source has no interval of its own: set interval_minutes on a schedule in /v1/schedules.')
                    if field == 'interval_minutes' else tr(
                    'У источника нет своего лимита: задайте budget.max_bytes заданию сбора.',
                    'A source has no limit of its own: set budget.max_bytes on the collection job.'))

    def _op_sources_enable(self, call):
        return self._source_flag(call, enabled=True)

    def _op_sources_disable(self, call):
        return self._source_flag(call, enabled=False)

    def _source_flag(self, call, *, enabled):
        from proxy_workbench.proxies.sources import management as source_management
        wanted = str(call.params.get('id') or '')
        settings = self._catalog_settings()
        selection = settings.get('source_selection', {})
        known = set(selection.get('selected_ids', ())) | set(selection.get('download_disabled_ids', ()))
        if wanted not in known:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        changed = source_management.set_downloads(settings, [wanted], not enabled, self._catalog())
        self._write_catalog_settings(changed)
        result = changed.get('source_selection', {})
        return {'id': wanted, 'enabled': bool(enabled),
                'disabled': sorted(result.get('download_disabled_ids', ())),
                'selected': list(result.get('selected_ids', ()))}

    def _op_sources_refresh_preview(self, call):
        """What a refresh would decide, with its own reasons.

        The decision comes from ``sourcedesk`` and the *state* comes from the
        ``source_feed`` row the last collection wrote.  The old handler
        synthesized a ``FeedState`` out of the last report and therefore always
        described a source that had never been fetched.
        """
        return self._source_refresh_state(call, refresh=False)

    def _op_sources_refresh(self, call):
        """The refresh decision, reported under a job id as the route promises.

        The route is an async job and the transport requires a ``job_id``; the
        handler returned the plan without one, so every call answered
        ``503 E_SERVICE_UNAVAILABLE``.  The decision is recorded as a finished
        job, the same way imports report, so a client can follow it.
        """
        collection_id = str((call.body or {}).get('collection_id') or schema_public_collection())
        apiv1.require_scope(call.principal, 'collection', collection_id)
        body = self._source_refresh_state(call, refresh=True, collection_id=collection_id)

        def action(workbench):
            self._collection_row(workbench.conn, collection_id)
            return self._record_job(workbench, 'source_refresh', collection_id, 0)
        body['job_id'] = self._with_workbench(action)
        return body

    def _known_source(self, source_id):
        """Whether a source id names a catalog entry or one of the user's own."""
        catalog = self._catalog()
        if any(isinstance(item, dict) and item.get('id') == source_id
               for item in catalog.get('sources') or ()):
            return True
        selection = self._catalog_settings().get('source_selection', {})
        known = set(selection.get('selected_ids', ())) | set(selection.get('download_disabled_ids', ()))
        known |= {item.get('id') for item in selection.get('custom_sources') or ()
                  if isinstance(item, dict)}
        return source_id in known

    def _feed_state_of(self, source_id, collection_id):
        """The real ``source_feed`` row of one source, or a state that says so."""
        from proxy_workbench.proxies.sources import desk as sourcedesk
        state = sourcedesk.FeedState(source_id=source_id, collection_id=collection_id)
        conn = self._connection_ro()
        if conn is None:
            return state
        try:
            row = conn.execute('SELECT * FROM source_feed WHERE source_id=? AND collection_id=?',
                               (source_id, collection_id)).fetchone()
        except sqlite3.Error:
            row = None
        finally:
            _close(conn)
        if row is None:
            return state
        record = dict(row)

        def listed(name):
            try:
                return tuple(json.loads(record.get(name) or '[]'))
            except (TypeError, ValueError):
                return ()

        return sourcedesk.FeedState(
            source_id=source_id, collection_id=collection_id,
            mode=record.get('mode') or 'replace',
            active=listed('active_json'), last_good=listed('last_good_json'),
            last_attempt_at=record.get('last_attempt_at'),
            last_success_at=record.get('last_success_at'),
            last_good_at=record.get('last_good_at'),
            last_validated_at=record.get('last_validated_at'),
            expires_at=record.get('expires_at'),
            next_attempt_at=record.get('next_attempt_at'),
            quarantine_until=record.get('quarantine_until'),
            consecutive_failures=int(record.get('consecutive_failures') or 0),
            last_outcome=record.get('last_outcome'),
            last_error=record.get('last_error'),
            etag=record.get('etag'), last_modified=record.get('last_modified'),
            body_sha256=record.get('body_sha256'),
            retry_after=record.get('retry_after'),
            access_id=record.get('access_id'),
            access_revision=int(record.get('access_revision') or 1))

    def _source_refresh_state(self, call, *, refresh, collection_id=None):
        from proxy_workbench.proxies.sources import desk as sourcedesk
        wanted = str(call.params.get('id') or '')
        if not self._known_source(wanted):
            # An unknown id used to get a plan of its own ("never fetched").
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        state = self._feed_state_of(wanted, collection_id or schema_public_collection())
        fetched = bool(state.active or state.last_good or state.last_attempt_at)
        if not fetched:
            # A source that has never been fetched has no refresh plan, and
            # inventing one is what the old handler did: it synthesised a state
            # out of the last collect report and answered "ok, nothing to do"
            # for a source nothing had ever asked.  The honest answer names the
            # absence and says what would create it.
            return {'source_id': wanted, 'mode': None, 'outcome': 'never_fetched',
                    'reason_code': None, 'applied': False, 'next_attempt_at': None,
                    'has_feed_row': False,
                    'feed': {'active': [], 'last_good': [], 'expires_at': None, 'etag': None,
                             'last_outcome': None, 'last_error': None,
                             'consecutive_failures': state.consecutive_failures,
                             'quarantine_until': state.quarantine_until,
                             'next_attempt_at': state.next_attempt_at},
                    'diagnostics': [{'code': 'SOURCE_NEVER_FETCHED',
                                     'detail': tr('источник ещё ни разу не загружался; '
                                                  'строки source_feed нет',
                                                  'this source has never been fetched; there is '
                                                  'no source_feed row')}]}
        result = sourcedesk.FeedResult(
            outcome=state.last_outcome or 'ok',
            fetched_at=state.last_attempt_at or 0.0,
            entries=state.active,
            etag=state.etag, last_modified=state.last_modified,
            body_sha256=state.body_sha256, retry_after=state.retry_after)
        plan = sourcedesk.plan_refresh(state, result, now=self.clock())
        diagnostics = sourcedesk.feed_diagnostics(state, now=self.clock())
        return {'source_id': wanted, 'mode': plan.mode, 'outcome': plan.outcome,
                'reason_code': plan.reason_code, 'applied': bool(refresh and plan.applied),
                'next_attempt_at': plan.next_attempt_at,
                'has_feed_row': True,
                'feed': {'active': list(state.active), 'last_good': list(state.last_good),
                         'expires_at': state.expires_at, 'etag': state.etag,
                         'last_outcome': state.last_outcome, 'last_error': state.last_error,
                         'consecutive_failures': state.consecutive_failures,
                         'quarantine_until': state.quarantine_until,
                         'next_attempt_at': state.next_attempt_at},
                'diagnostics': [{'code': item.code, 'detail': item.detail} for item in diagnostics]}

    def _op_sources_refresh_status(self, call):
        from proxy_workbench.proxies.sources import desk as sourcedesk
        wanted = str(call.params.get('id') or '')
        if not self._known_source(wanted):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        job_id = str(call.params.get('job_id') or '')
        with self._job_reader() as store:
            # An invented id, or a job of another kind, used to be echoed back as if it were this one.
            job = self._read_job(store, call, job_id)
        if job.kind != 'source_refresh':
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': job_id})
        state = self._feed_state_of(wanted, job.scope.collection_id)
        diagnostics = sourcedesk.feed_diagnostics(state, now=self.clock())
        return {'source_id': wanted, 'job_id': job_id, 'state': job.state,
                'outcome': state.last_outcome, 'has_feed_row': bool(state.last_attempt_at),
                'feed': {'active': list(state.active), 'last_good': list(state.last_good),
                         'expires_at': state.expires_at, 'etag': state.etag,
                         'last_error': state.last_error,
                         'consecutive_failures': state.consecutive_failures,
                         'quarantine_until': state.quarantine_until},
                'diagnostics': [{'code': item.code, 'detail': item.detail} for item in diagnostics]}

    def _last_collect_report(self):
        path = self.data / 'sources-report.json'
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            return None

    # -- source comparison --------------------------------------------

    def _op_sources_compare(self, call):
        self._require_compare_scope(call)
        return self._with_workbench(lambda workbench: self._compare_sources(workbench, call))

    def _op_sources_compare_suppliers(self, call):
        self._require_compare_scope(call)
        return self._with_workbench(lambda workbench: self._compare_suppliers(workbench, call))

    def _op_sources_compare_cohorts(self, call):
        self._require_compare_scope(call)
        return self._with_workbench(lambda workbench: self._compare_cohorts(workbench, call))

    def _comparison_cohort(self, workbench, call, sources, *, default_label=''):
        """The one cohort these three routes share, built from the same numbers.

        A comparison is only meaningful inside a window, one profile revision
        and one admission threshold.  Without them a client would be asking
        two different questions and reading one answer, so the window defaults
        to the span of the observations that actually exist and a database
        with none is refused instead of compared over an invented window.
        """
        body = call.body or {}
        spec = dict(body.get('cohort') or {})
        for name in ('start', 'end', 'profile_id', 'profile_revision', 'collection_id',
                     'min_success', 'label'):
            if body.get(name) is not None:
                spec[name] = body[name]
        spec.setdefault('label', default_label)
        return workbench.source_cohort(sources, **spec)

    def _comparison_criterion(self, call):
        body = call.body or {}
        return {name: body[name] for name in ('family_jaccard', 'sample_floor')
                if body.get(name) is not None}

    def _comparison_survival(self, workbench, sources, cohort, call):
        body = call.body or {}
        windows = body.get('survival_windows')
        if not body.get('survival') and not windows:
            return []
        from proxy_workbench.proxies.sources import desk as sourcedesk
        steps = sourcedesk.survival_across_windows(
            workbench.conn, sources=tuple(sorted(sources)),
            profile_id=cohort.profile_id, profile_revision=cohort.profile_revision,
            collection_id=cohort.collection_id, min_success=cohort.min_success,
            start=cohort.start, end=cohort.end, count=max(2, int(windows or 3)))
        return [step.as_dict() for step in steps]

    def _compare_sources(self, workbench, call):
        sources = _compare_source_ids(call)
        cohort = self._comparison_cohort(workbench, call, sources, default_label='window-1')
        report = workbench.source_comparison(sources, cohort=cohort, **self._comparison_criterion(call))
        body = report.as_dict()
        body['survival'] = self._comparison_survival(workbench, sources, cohort, call)
        return body

    def _compare_suppliers(self, workbench, call):
        body = call.body or {}
        left, right = str(body.get('left') or ''), str(body.get('right') or '')
        _compare_source_ids(call)  # Validate the shared request fields before using the supplier pair.
        cohort = self._comparison_cohort(workbench, call, (left, right), default_label='suppliers')
        report = workbench.source_supplier_comparison(
            left, right, cohort=cohort, **self._comparison_criterion(call))
        answer = report.as_dict()
        answer['survival'] = self._comparison_survival(workbench, (left, right), cohort, call)
        return answer

    def _compare_cohorts(self, workbench, call):
        body = call.body or {}
        sources = _compare_source_ids(call)
        specs = [item for item in (body.get('cohorts') or ()) if isinstance(item, dict)]
        # What the body says once counts for every window. It used to be dropped:
        # the key was checked against a collection the comparison did not use.
        shared = {name: body[name] for name in ('profile_id', 'profile_revision', 'collection_id',
                                                'min_success') if body.get(name) is not None}
        cohorts = []
        for index, item in enumerate(specs):
            # A window given in the body is used as it stands; one that is not
            # falls back to the span of the observations, so a client that only
            # says "the two periods I care about" still gets a real window.
            spec = dict(shared, **{name: item[name] for name in COHORT_KEYS if item.get(name) is not None})
            spec.setdefault('label', f'window-{index + 1}')
            cohorts.append(workbench.source_cohort(sources, **spec))
        # ``compare_cohorts`` refuses to average windows that are not
        # comparable and says why; the breakdowns still come back, so a client
        # can show the per-window rows next to the reason.
        answer = workbench.source_cohort_comparison(
            sources, tuple(cohorts), **self._comparison_criterion(call))
        for comparison in answer['cohorts']:
            comparison['survival'] = self._comparison_survival(
                workbench, sources,
                workbench.source_cohort(sources, **{
                    name: comparison['cohort'][name] for name in COHORT_KEYS
                    if comparison['cohort'].get(name) is not None}),
                call)
        return answer
