"""Source catalog, selection, preview and refresh."""
from __future__ import annotations

import asyncio
import copy
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager, suppress

from proxy_workbench.base.branding import SOURCE_CATALOG_URL, SOURCES_URL
from .documents import atomic_write, read_json
from .settings import defaults
from .views import _MISSING


# A source needs this many checked proxies before "no working ones" is trusted.
PRUNE_MIN_CHECKED = 20


def _source_id_flag(payload, flag):
    """A source id and an explicit boolean beside it.

    The flag has to be stated and has to be a boolean.  A pause request that
    omits it used to be read as "pause", and one that sent the string ``"yes"``
    was read as "pause" too: a typo silently switched a source off and the
    answer said it had been asked to.  Both are now refused, and refusal is the
    only honest answer to a request that does not say which way it means.
    """
    payload = payload or {}
    source_id = payload.get('id')
    if not isinstance(source_id, str) or not source_id:
        raise ValueError('Укажите источник.')
    value = payload.get(flag, _MISSING)
    if value is _MISSING:
        raise ValueError(f'Укажите, что делать с источником: {flag}=true или {flag}=false.')
    if not isinstance(value, bool):
        raise ValueError(f'{flag}: ожидается true или false.')
    return source_id, value


def _source_id(payload):
    payload = payload or {}
    source_id = payload.get('id')
    if not isinstance(source_id, str) or not source_id:
        raise ValueError('Укажите источник.')
    return source_id


#: The five support statuses F13 asks of a catalog record.  `support_status`
#: computes them; the names are repeated here only so the filter can reject a
#: typo instead of quietly returning an empty list.
SUPPORT_STATUSES = ('supported', 'needs-auth', 'needs-adapter', 'unsupported', 'experimental')


def _known_source(catalog, settings, source_id):
    from proxy_workbench.proxies.sources import catalog as source_catalog
    if source_catalog.source_by_id(catalog, source_id) is not None:
        return True
    selection = settings.get('source_selection') or {}
    return any(item.get('id') == source_id for item in selection.get('custom_sources', []) if isinstance(item, dict))


def public_source(value, *, keyed=True):
    if not isinstance(value, str):
        return ''
    from proxy_workbench.proxies.checks import engine as core
    parts = value.strip().split(None, 1)
    if len(parts) == 2 and parts[0] in core.SOURCE_KINDS:
        label = parts[0] + ' ' + core.public_url(parts[1])
    else:
        label = core.public_url(value)
    # Paths and query strings are intentionally hidden, but a host-only label
    # is ambiguous for several GitHub/raw mirrors.  A short stable digest lets
    # users identify the exact configured entry without exposing credentials.
    return label + ' [' + core.source_key(value)[:8] + ']' if keyed else label


def public_sources(values, *, keyed=True):
    if not isinstance(values, list) or not values:
        return []
    return [public_source(value, keyed=keyed) for value in values]


class SourceCatalogMixin:
    # --- Source catalog: shared between UI, CLI and API ---

    CATALOG_FILE = 'source-catalog.json'
    CATALOG_STATE_FILE = 'source-catalog-state.json'

    def read_source_catalog_cache(self):
        """The validators of the last accepted catalog, for a 304 next time."""
        try:
            state = json.loads((self.data/self.CATALOG_STATE_FILE).read_text(encoding='utf-8'))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {}
        return state if isinstance(state, dict) else {}

    def source_document(self):
        from proxy_workbench.proxies.sources import catalog as source_catalog
        """Last accepted remote catalog, or the bundled one when there is none.

        Named apart from :meth:`catalog` on purpose: that one is the *service*
        catalog, this one is the *source* catalog.  Both were
        called `catalog`, and the later definition silently won, so every
        source page and every source preview was handed the service manifest
        and `source_catalog.source_by_id` raised `KeyError: 'sources'`.
        """
        if self._catalog_cache is not None:
            return self._catalog_cache
        path = self.data/self.CATALOG_FILE
        if path.is_file():
            try:
                self._catalog_cache = source_catalog.load_catalog(path, allow_research=False, allow_unsafe=True)
                bundled = source_catalog.load_bundled()
                if self._catalog_cache['revision'] < bundled['revision']:
                    self._catalog_cache = bundled
                return self._catalog_cache
            except (OSError, ValueError, source_catalog.CatalogError):
                pass
        self._catalog_cache = source_catalog.load_bundled()
        return self._catalog_cache

    def read_db(self):
        """Short read-only connection; never takes the workbench lock."""
        path = self.data/'proxies.sqlite3'
        if not path.is_file():
            return None
        try:
            return sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)
        except sqlite3.Error:
            return None

    @contextmanager
    def source_db(self):
        db = self.read_db()
        try:
            yield db
        finally:
            if db is not None:
                db.close()

    def source_view(self, query=None):
        from proxy_workbench.proxies.sources import abandoned, management as source_management
        """The catalog as the page asks for it, plus a support-status filter.

        `source_management.parse_query` validates the filters it knows and
        ignores the rest, so `support` is applied here.  It is a first-class
        filter and not a decoration: `supported`, `needs-auth`, `needs-adapter`,
        `unsupported` and `experimental` are exactly the questions F13 asks of
        a record, and a paid provider has to be findable under `needs-auth`
        while being visibly inert.  The whole catalog is asked for and the page
        slice is taken here, because the module's own pagination would have cut
        the rows the filter is supposed to choose between.
        """
        query = query or {}
        wanted = self._support_filter(query)
        # `parse_query` reads scalars; `parse_qs` hands over a list for every
        # key, so `?limit=200` reached it as `['200']` and `int(['200'])`
        # refused the request with "limit: expected an integer" -- a catalog
        # page that always sends a page size could never ask for one.  One
        # flattening, before either branch.
        flat = {key: (values[0] if isinstance(values, (list, tuple)) and values else values)
                for key, values in query.items()}
        if wanted:
            flat.pop('support', None)
            flat['limit'] = source_management.MAX_ROWS
            flat['offset'] = 0
        with self.source_db() as db:
            document, settings = self.source_document(), self.settings()
            runtime = source_management.runtime_snapshot(db)
            freshness = abandoned.build_freshness_map(document, settings, self.data, db)
            view = source_management.build_view(document, settings, runtime, flat, db=db,
                                                freshness=freshness)
        view['supports'] = self.support_facets(view['sources'])
        if not wanted:
            return view
        # `support_status` spells the statuses with an underscore
        # (`needs_auth`); the page and the contract say `needs-auth`, so the
        # comparison is on the dash form and the row keeps what the module
        # said.  One spelling, not two answers.
        rows = [row for row in view['sources']
                if str(row.get('support') or '').replace('_', '-') in wanted]
        view['sources_all'] = len(view['sources'])
        view['total'] = len(rows)
        try:
            offset = max(0, int(query.get('offset') or 0))
        except (TypeError, ValueError):
            offset = 0
        try:
            limit = int(query.get('limit') or 200)
        except (TypeError, ValueError):
            limit = 200
        view['offset'] = offset
        view['limit'] = limit
        view['sources'] = rows[offset:offset + limit]
        view['filters']['support'] = ','.join(sorted(wanted))
        return view

    @staticmethod
    def _support_filter(query):
        raw = query.get('support')
        if isinstance(raw, (list, tuple)):
            raw = ','.join(str(item) for item in raw)
        text = str(raw or '').strip()
        if not text:
            return set()
        values = {item.strip().replace('_', '-') for item in text.split(',') if item.strip()}
        unknown = sorted(values - set(SUPPORT_STATUSES))
        if unknown:
            raise ValueError('Неизвестный статус поддержки: ' + ', '.join(unknown))
        return values

    @staticmethod
    def support_facets(rows):
        """How many records carry each support status, for the filter row."""
        counts = {status: 0 for status in SUPPORT_STATUSES}
        for row in rows:
            status = str(row.get('support') or '').replace('_', '-')
            if status in counts:
                counts[status] += 1
        return counts

    def source_row(self, source_id):
        from proxy_workbench.proxies.sources import abandoned, management as source_management
        if not isinstance(source_id, str) or not source_id or len(source_id) > 64:
            raise ValueError('Некорректный ID источника.')
        with self.source_db() as db:
            document, settings = self.source_document(), self.settings()
            runtime = source_management.runtime_snapshot(db, source_ids=[source_id])
            freshness = abandoned.build_freshness_map(document, settings, self.data, db)
            view = source_management.detail_view(document, settings, source_id, runtime, db,
                                                 freshness=freshness)
        if view is None:
            raise ValueError('Такого источника нет в каталоге.')
        return view

    def _save_selection(self, settings):
        return self.save(settings)

    def apply_set(self, payload):
        from proxy_workbench.proxies.sources import management as source_management
        """Opt in to one catalog set.  Nothing is added implicitly."""
        set_id = (payload or {}).get('set')
        if not isinstance(set_id, str) or not set_id:
            raise ValueError('Выберите набор источников.')
        settings = self.settings()
        if set_id not in {item['id'] for item in self.source_document()['sets']}:
            raise ValueError('Неизвестный набор источников.')
        result = source_management.apply_set(settings, set_id, self.source_document())
        saved = self._save_selection(result)
        return dict(settings=saved, set=set_id,
                    members=[value for value in result['source_selection']['selected_ids']],
                    disabled=saved['source_selection']['download_disabled_ids'])

    def toggle_source(self, payload):
        from proxy_workbench.proxies.sources import management as source_management
        """One source: pause or resume its download.  Never changes the set.

        `ids` instead of `id` is a whole group, saved once: pausing leaves the set as it is,
        resuming also takes the missing ones into it.
        """
        if 'ids' in (payload or {}):
            return self._toggle_group(payload)
        source_id, disabled = _source_id_flag(payload, 'disabled')
        settings = self.settings()
        if not _known_source(self.source_document(), settings, source_id):
            raise ValueError('Такого источника нет в каталоге.')
        result = source_management.set_downloads(settings, [source_id], disabled, self.source_document())
        saved = self._save_selection(result)
        return dict(settings=saved, id=source_id, download_disabled=disabled,
                    in_set=source_id in saved['source_selection']['selected_ids'])

    def _toggle_group(self, payload):
        from proxy_workbench.proxies.sources import management as source_management
        ids, disabled = payload['ids'], payload.get('disabled')
        if (not isinstance(ids, list) or not 0 < len(ids) <= source_management.MAX_ROWS
                or not all(isinstance(item, str) and item for item in ids) or 'id' in payload):
            raise ValueError('Укажите источники.')
        if not isinstance(disabled, bool):
            raise ValueError('Укажите, что делать с источниками: disabled=true или disabled=false.')
        settings, document = self.settings(), self.source_document()
        if not all(_known_source(document, settings, item) for item in ids):
            raise ValueError('Такого источника нет в каталоге.')
        ids = list(dict.fromkeys(ids))
        if disabled:
            chosen = set((settings.get('source_selection') or {}).get('selected_ids') or ())
            result = source_management.set_downloads(settings, [item for item in ids if item in chosen], True, document)
        else:
            result = source_management.select_ids(settings, ids, document)
        return dict(settings=self._save_selection(result), ids=ids, download_disabled=disabled)

    def select_source(self, payload):
        from proxy_workbench.proxies.sources import management as source_management
        source_id, selected = _source_id_flag(payload, 'selected')
        settings = self.settings()
        if not _known_source(self.source_document(), settings, source_id):
            raise ValueError('Такого источника нет в каталоге.')
        result = (source_management.select_ids(settings, [source_id], self.source_document()) if selected
                  else source_management.remove_sources(settings, [source_id], self.source_document()))
        saved = self._save_selection(result)
        return dict(settings=saved, id=source_id, selected=selected,
                    in_set=source_id in saved['source_selection']['selected_ids'])

    def remove_source(self, payload):
        from proxy_workbench.proxies.sources import management as source_management
        """Remove a source from the active set.  Cache and history are kept."""
        source_id = _source_id(payload)
        settings = self.settings()
        if not _known_source(self.source_document(), settings, source_id):
            raise ValueError('Такого источника нет в каталоге.')
        result = source_management.remove_sources(settings, [source_id], self.source_document())
        saved = self._save_selection(result)
        return dict(settings=saved, id=source_id, removed=True,
                    in_set=source_id in saved['source_selection']['selected_ids'])

    def add_source_url(self, payload):
        from proxy_workbench.proxies.sources import catalog as source_catalog
        """Add one of the user's own URLs with an explicitly chosen format."""
        payload = payload or {}
        url = payload.get('url')
        kind = payload.get('kind') or 'http'
        if not isinstance(url, str) or not url.strip():
            raise ValueError('Укажите адрес списка.')
        try:
            descriptor = source_catalog.custom_source(url.strip(), kind,
                                                       allow_unsafe=payload.get('allow_private') is True)
        except source_catalog.CatalogError as exc:
            raise ValueError(str(exc)) from None
        settings = self.settings()
        selection = copy.deepcopy(settings.get('source_selection') or {})
        custom = {item.get('id'): item for item in selection.get('custom_sources', []) if isinstance(item, dict)}
        custom[descriptor['id']] = {'id': descriptor['id'], 'url': descriptor['url'],
                                    'name': payload.get('name') or descriptor['url'],
                                    'adapter': descriptor['adapter']}
        selection['custom_sources'] = list(custom.values())
        selection['selected_ids'] = list(dict.fromkeys(list(selection.get('selected_ids', [])) + [descriptor['id']]))
        selection['download_disabled_ids'] = [value for value in selection.get('download_disabled_ids', [])
                                              if value != descriptor['id']]
        selection['catalog_revision'] = self.source_document()['revision']
        settings['source_selection'] = selection
        settings['settings_version'] = 3
        saved = self._save_selection(source_catalog.migrate_settings(settings, self.source_document()))
        return dict(settings=saved, id=descriptor['id'], url=descriptor['url'], kind=kind,
                    adapter=descriptor['adapter']['kind'], added=True)

    def _preview_plan(self, payload, settings):
        from proxy_workbench.proxies.sources import catalog as source_catalog
        """Resolve a preview request to one concrete plan, without writing it."""
        payload = payload or {}
        source_id = payload.get('id')
        url = payload.get('url')
        kind = payload.get('kind') or 'http'
        if isinstance(url, str) and url.strip():
            allow_private = payload.get('allow_private') is True
            try:
                descriptor = source_catalog.custom_source(url.strip(), kind, allow_unsafe=allow_private)
            except source_catalog.CatalogError as exc:
                raise ValueError(str(exc)) from None
            return source_id or descriptor['id'], descriptor['record'], allow_private
        if not isinstance(source_id, str) or not source_id:
            raise ValueError('Укажите источник или адрес списка.')
        catalog = self.source_document()
        selection = settings.get('source_selection') or {}
        custom = {item.get('id'): item for item in selection.get('custom_sources', []) if isinstance(item, dict)}
        item = source_catalog.source_by_id(catalog, source_id)
        if item is None or not item.get('endpoints'):
            item = source_catalog._custom_plan(source_id, custom[source_id], []) if source_id in custom else None
        if item is None:
            raise ValueError('Такого источника нет в каталоге.')
        return source_id, item, payload.get('allow_private') is True

    def preview_source(self, payload, *, proposal=False):
        from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management
        """Availability and format check. Never writes candidates or settings.

        The check runs the collector's own fetch path -- the same destination
        validation, the same redirect rules, the same byte and record budgets
        and the same adapter the profile names -- against a private temporary
        database.  It used to be a second, simpler implementation: a plain
        ``httpx.Client`` that followed redirects to anywhere, read the whole
        body with no budget and parsed it with a default profile.  That made a
        check able to reach a private address the collector would refuse, and
        able to answer for a format the collector cannot read.
        """
        from proxy_workbench.proxies.checks import engine as proxytool
        settings = self.settings()
        source_id, plan, allow_private = self._preview_plan(payload, settings)
        if not source_catalog.collectable_source(plan):
            raise ValueError('Это не список прокси-адресов: формат источника не поддерживается сборщиком.')
        if proposal:
            report = proxytool.run_preview(None, [plan], timeout=self.PREVIEW_TIMEOUT,
                max_source_candidates=proxytool.PREVIEW_CHECK_CANDIDATES,
                sample_limit=proxytool.PREVIEW_CHECK_CANDIDATES, allow_private_sources=False,
                allow_private_endpoints=False)
        else:
            report = self._preview_report(plan, allow_private=allow_private)
        preview = source_management.preview_view(report, source_id, plan.get('name'))
        if proposal and preview['outcome'] in ('available', 'partial', 'limit_exceeded'):
            with suppress(ValueError, OSError, sqlite3.Error):
                preview['review'] = self.proposal_samples.offer(self, payload['kind'], report.get('sample'))
        return preview

    def _preview_report(self, plan, *, allow_private=False):
        """One checked source, through ``proxytool``, writing nothing."""
        # The collector owns a separate TemporaryDirectory per preview. Do
        # not open a second, shared database in data/ merely to pass it along.
        return self._run_preview(plan, None, allow_private=allow_private)

    #: A check is a question, not a collection.  Eight seconds is long enough
    #: for a list on a slow link and short enough that a page waiting on it
    #: stays a page; the collector's own default is four times that.
    PREVIEW_TIMEOUT = 8

    def _run_preview(self, plan, db, *, allow_private=False):
        from proxy_workbench.proxies.checks import engine as proxytool
        return proxytool.run_preview(db, [plan], timeout=self.PREVIEW_TIMEOUT,
                                     max_source_candidates=proxytool.PREVIEW_CHECK_CANDIDATES,
                                     allow_private_sources=allow_private,
                                     allow_private_endpoints=False)

    def refresh_catalog(self, payload=None):
        from .app import threading
        request_id = payload.get('request_id') if isinstance(payload, dict) else None
        if request_id is not None and (not isinstance(request_id, str)
                                       or not re.fullmatch('[a-f0-9]{32}', request_id)):
            raise ValueError('invalid_request')
        with self.mutex:
            if (self.catalog_job.get('running')
                    or request_id is not None and self.catalog_job.get('request_id') == request_id):
                return dict(self.catalog_job)
            self.catalog_job = {'running': True, 'stage': 'starting', 'started_at': time.time(),
                                'added': 0, 'changed': 0, 'retired': 0}
            job = self.catalog_job
            if request_id is not None:
                job['request_id'] = request_id

        def work():
            from proxy_workbench.proxies.checks import engine as proxytool
            from proxy_workbench.proxies.sources import catalog as source_catalog
            url = os.environ.get('PROXY_WORKBENCH_SOURCES_URL', SOURCE_CATALOG_URL)
            try:
                job['stage'] = 'downloading'
                # The catalog is fetched by the same bounded, destination-
                # validated owner as a proxy list, with the stored validators so
                # a publisher with nothing new costs a 304 instead of a body.
                # It used to be a plain ``httpx.Client`` that followed redirects
                # anywhere and read the whole answer with no limit, which made
                # this the one route in the app that could be pointed wherever.
                current = self.source_document()
                state = self.read_source_catalog_cache()
                answer = asyncio.run(proxytool.fetch_catalog(
                    url, current=current, allow_private_sources=False,
                    etag=state.get('etag'), last_modified=state.get('last_modified')))
                if answer.get('state') == 'not_modified':
                    job.update(running=False, stage='done', not_modified=True, error=None)
                    return
                job['stage'] = 'validating'
                incoming = answer['catalog']
                if not isinstance(incoming, dict):
                    raise ValueError('Каталог источников недоступен.')
                diff = source_catalog.catalog_diff(current, incoming)
                atomic_write(self.data/self.CATALOG_FILE, json.dumps(incoming, ensure_ascii=False))
                self._catalog_cache = incoming
                atomic_write(self.data/self.CATALOG_STATE_FILE, json.dumps(
                    {'etag': answer.get('etag'), 'last_modified': answer.get('last_modified'),
                     'body_sha256': answer.get('body_sha256'),
                     'fetched_at': time.time()}, ensure_ascii=False))
                job.update(running=False, stage='done', error=None, **diff)
            except Exception as exc:
                reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                job.update(running=False, stage='error', error=reason or type(exc).__name__)
        try:
            threading.Thread(target=work, daemon=True).start()
        except (RuntimeError, OSError) as exc:
            # There is no worker to clear "running" if the OS refused a thread.
            with self.mutex:
                job.update(running=False, stage='error', error=type(exc).__name__)
        return dict(job)

    def catalog_update_status(self):
        with self.mutex:
            return dict(self.catalog_job)

    def prune_sources(self, payload):
        """Drop sources that delivered only non-working fresh profile checks."""
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.proxies.sources import catalog as source_catalog, management as source_management
        from .app import validate
        settings = validate(payload)
        catalog = self.source_document()
        aliases = source_catalog.legacy_aliases(catalog)
        materialized = source_catalog.migrate_settings(settings, catalog)
        if materialized.get('sources') != settings.get('sources'):
            # A legacy client (or the editable URL list) can submit new URLs
            # alongside an older catalog selection. Honor that explicit list.
            legacy = dict(settings)
            previous_selection = legacy.pop('source_selection', {})
            legacy['download_disabled_ids'] = previous_selection.get('download_disabled_ids', [])
            settings = source_catalog.migrate_settings(legacy, catalog)
        status = read_json(core.export_file(self.data/'exports', 'status.json'), {})
        if status.get('stale') or status.get('state') in ('error', 'stale'):
            quality = {}
        else:
            quality = status.get('source_quality') or {}
        dead = [source for source in settings['sources']
                if (stats := quality.get(aliases.get(source)) or quality.get(core.source_key(source)))
                and stats.get('checked', 0) >= PRUNE_MIN_CHECKED
                and not stats.get('passed')]
        settings['sources'] = [source for source in settings['sources'] if source not in dead]
        dead_ids = [aliases.get(source) or source_catalog.custom_id(source) for source in dead]
        settings = source_management.remove_sources(settings, dead_ids, catalog)
        saved = self.save(settings)
        return dict(settings=saved, removed=[public_source(source) for source in dead])

    def update_sources(self, payload):
        """Add sources that were published after this version; never re-adds removed built-ins."""
        import httpx
        from proxy_workbench.proxies.checks import engine as core
        from .app import validate
        settings = validate(payload)
        try:
            response = httpx.get(os.environ.get('PROXY_WORKBENCH_SOURCES_URL', SOURCES_URL), timeout=20,
                                 follow_redirects=False, trust_env=False)
            response.raise_for_status()
            if len(response.content) > 1_000_000:
                raise ValueError
            latest = response.json()
            if not isinstance(latest, list):
                raise ValueError
            latest = [source for source in latest if isinstance(source, str)]
            for source in latest:
                core.source_spec(source)
        except (httpx.HTTPError, ValueError):
            raise ValueError('Не удалось получить список источников с GitHub.') from None
        bundled = set(defaults()['sources'])
        known = set(settings['sources'])
        added = [source for source in latest if source not in bundled and source not in known]
        settings['sources'] = settings['sources'] + added
        settings['sources_edited'] = True
        saved = self.save(settings)
        return dict(settings=saved, added=[public_source(source) for source in added])
