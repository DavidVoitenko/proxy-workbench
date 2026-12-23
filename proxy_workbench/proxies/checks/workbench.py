"""Shared service adapter and error boundary for the CLI, API and desktop app."""
from __future__ import annotations

import json
from pathlib import Path

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db as schema
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.i18n import tr


class Workbench:
    """The one service layer behind the CLI, the API and the GUI.

    Every module built in this wave -- ``jobs``, ``importer``, ``profiles``,
    ``probes``, ``pools``, ``scheduler``, ``sourcedesk``, ``geo``, ``pipeline``,
    ``secrets``, ``servicecatalog``, ``apikeys`` -- is reached through this
    object.  A module that only its own tests import is dead code, so each
    store below is a named method rather than an import in a test file: the
    command, the route and the GUI all arrive here.

    The layer owns no second engine.  It opens the database through
    :func:`open_db` (one migrator, one writer), hands out the module stores and
    translates their contract errors into :class:`WorkbenchError`, which the
    CLI prints and the API turns into a stable ``E_*`` code.  No public
    exception of a module leaks past this boundary.
    """

    def __init__(self, data, *, db_path=None, clock=None, conn=None):
        from .engine import time

        self.data = Path(data)
        self.db_path = Path(db_path) if db_path else self.data / 'proxies.sqlite3'
        self.clock = clock or time.time
        # A caller that already holds the migrated connection (the scan) lends
        # it: a second writer on the same file would wait on the scan's open
        # batch for the whole busy timeout, with the event loop blocked.
        self._conn = conn
        self._owns_conn = conn is None
        self._report = None
        self._stores = {}
        self._counter = 0

    # -- database ----------------------------------------------------------

    def connect(self):
        """Open (and migrate) the workbench database, once per object."""
        from .engine import open_db_with_report

        if self._conn is None:
            self._conn, self._report = open_db_with_report(self.db_path, app_version=PRODUCT_VERSION)
        return self._conn

    @property
    def conn(self):
        return self.connect()

    def clock_ns(self):
        """A value no two calls in one run return twice (an idempotency key)."""
        self._counter += 1
        return f'{int(self.clock() * 1000)}-{self._counter}'

    @property
    def migration_report(self):
        self.connect()
        return self._report

    def close(self):
        conn, self._conn = self._conn, None
        self._stores.clear()
        owned, self._owns_conn = self._owns_conn, True
        if conn is not None and owned:
            try:
                conn.commit()
            finally:
                conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def _store(self, name, factory):
        store = self._stores.get(name)
        if store is None:
            store = factory()
            self._stores[name] = store
        return store

    # -- module stores -----------------------------------------------------

    def jobs(self):
        """Persistent job and item lifecycle (``jobs.JobStore``)."""
        from ..jobs import store as jobs
        return self._store('jobs', lambda: jobs.JobStore(self.conn))

    def pools(self):
        from proxy_workbench.gateway.rotation import pools
        return self._store('pools', lambda: pools.PoolStore(self.conn))

    def schedules(self):
        """Schedules, quiet hours and budgets (``scheduler.SqliteScheduleStore``)."""
        from ..jobs import schedule as scheduler
        return self._store('schedules', lambda: scheduler.SqliteScheduleStore(self.conn))

    def keys(self):
        """API keys, permissions and audit (``apikeys.ApiKeyManager``)."""
        from proxy_workbench.web.api import keys as apikeys
        apikeys.ensure_schema(self.conn)
        return self._store('keys', lambda: apikeys.ApiKeyManager(self.conn))

    def profiles(self):
        from . import profiles
        # ``open_store`` accepts a path and a live connection; the connection is
        # already migrated by :func:`open_db`, so nothing is migrated twice.
        return self._store('profiles', lambda: profiles.ProfileStore(self.conn, verify=True))

    def accesses(self, vault=None):
        """Secret store and access identities (``secrets.AccessStore``)."""
        from proxy_workbench.base import secrets as secretstore
        if vault is not None:
            return secretstore.AccessStore(self.conn, vault)
        return self._store('accesses', lambda: secretstore.AccessStore(
            self.conn, secretstore.vault_for_database(self.conn)))

    def sources(self):
        """User sources, subscriptions and feed lifecycle (``sourcedesk``)."""
        from ..sources import desk as sourcedesk
        return self._store('sources', lambda: sourcedesk.SourceDesk(self.conn))

    # -- source comparison -------------------------------------------

    def source_dataset_groups(self, source_ids):
        """``{source_id: dataset group}`` the catalog already records.

        The research pass compared full snapshots and found that some
        publishers serve byte-identical payloads under different ids
        (``hookzof`` and ``proxifly``, 21 036 identical SOCKS5 endpoints).  That verdict is in
        the catalog, so the comparison does not have to rediscover it by
        downloading and comparing two lists again -- and an uncollected pair
        still reads as one dataset rather than as a second opinion.
        """
        from .engine import sources_catalog
        from ..sources import catalog as source_catalog
        return source_catalog.dataset_groups(sources_catalog(self.data), source_ids)

    def source_cohort(self, sources, *, start=None, end=None, profile_id='',
                      profile_revision=1, collection_id='', min_success=2 / 3,
                      label=''):
        """One comparable unit of observation, built the same way everywhere.

        A comparison is only meaningful inside one cohort, so the window, the
        profile revision and the admission threshold are decided once and the
        three surfaces pass the same numbers in.  With no explicit window the
        span of the observations that actually exist is used -- an honest
        answer to "over what we measured" -- and a database with no
        measurement is refused instead of compared over an invented window.
        """
        from ..sources import desk as sourcedesk
        first, last = self.observation_span(sources)
        low = float(start) if start is not None else first
        high = float(end) if end is not None else last
        if low is None or high is None:
            raise WorkbenchError(
                tr(f'Нет ни одного измерения для {", ".join(sources) or "источников"}: '
                   'сравнивать нечего. Сначала выполните проверку (run/scan).',
                   f'no measurement exists for {", ".join(sources) or "the sources"}: '
                   'there is nothing to compare. Run a check (run/scan) first.'),
                'E_STATE_NO_SNAPSHOT')
        return sourcedesk.Cohort(low, high, profile_id=profile_id,
                                 profile_revision=int(profile_revision),
                                 collection_id=collection_id, min_success=min_success,
                                 label=label)

    def observation_span(self, sources):
        """The first and last observation these sources were part of."""
        ids = tuple(sorted({str(item) for item in (sources or ()) if str(item)}))
        if not ids:
            return None, None
        marks = ','.join('?' * len(ids))
        row = self.conn.execute(
            f'SELECT min(o.started_at), max(o.finished_at) FROM observations o '
            f'JOIN candidate_seen s ON s.endpoint_id = o.endpoint_id '
            f'WHERE s.source IN ({marks})', ids).fetchone()
        if row is None:
            return None, None
        low, high = row[0], row[1]
        if low is None or high is None or float(high) <= float(low):
            return None, None
        return float(low), float(high)

    def source_comparison(self, sources, *, cohort, family_jaccard=None, sample_floor=None,
                          with_survival=False, dataset_groups=None):
        """Publishers compared on observed measurements (F21, ``compare_sources``).

        Overlap, a unique contribution per family, cost per admitted address
        and every named bias come back together, because a pass rate read
        without them is the number this function exists to qualify.
        """
        from ..sources import desk as sourcedesk
        wanted = tuple(str(item) for item in (sources or ()) if str(item))
        kwargs = {'dataset_groups': (dataset_groups if dataset_groups is not None
                                     else self.source_dataset_groups(wanted)),
                  'with_survival': bool(with_survival)}
        if family_jaccard is not None:
            kwargs['family_jaccard'] = family_jaccard
        if sample_floor is not None:
            kwargs['sample_floor'] = sample_floor
        return sourcedesk.compare_sources(self.conn, sources=wanted, cohort=cohort, **kwargs)

    def source_supplier_comparison(self, left, right, *, cohort, **kwargs):
        """Two of the user's own suppliers on identical terms (``compare_suppliers``)."""
        from ..sources import desk as sourcedesk
        return sourcedesk.compare_suppliers(self.conn, left, right, cohort=cohort, **kwargs)

    def source_cohort_comparison(self, sources, cohorts, **kwargs):
        """Several windows side by side, with why they are not one number.

        ``compare_cohorts`` returns the per-cohort breakdowns *and* the reason
        the comparison must not be averaged, so a caller cannot accidentally
        present two different experiments as one number.
        """
        from ..sources import desk as sourcedesk
        breakdowns, warnings = sourcedesk.compare_cohorts(
            self.conn, sources=tuple(str(item) for item in sources), cohorts=tuple(cohorts),
            **kwargs)
        return {'cohorts': [item.as_dict() for item in breakdowns], 'warnings': list(warnings)}

    def catalog(self, path=None):
        """Versioned service presets (``servicecatalog``)."""
        from . import service_catalog as servicecatalog
        return self._store('catalog', lambda: servicecatalog.load_catalog(path))

    def geo_resolver(self, country_db=None, provider_db=None, declared=None):
        from .geography import geo
        return geo.Resolver(country_db=country_db, provider_db=provider_db,
                            declared=declared, now=self.clock())

    # -- country criterion (geo) -------------------------------------------

    def country_criterion(self, include=(), exclude=(), basis='endpoint',
                          unknown='exclude', max_age_seconds=None):
        """One country criterion for CLI, GUI and API (F08, geo.CountryCriterion).

        The three surfaces build the same object through this method, so a
        country chosen by name and ``unknown`` behave identically everywhere
        and one filter answers for all of them.
        """
        from .geography import geo
        return geo.CountryCriterion(include=tuple(include or ()), exclude=tuple(exclude or ()),
                                    basis=basis, unknown=unknown,
                                    max_age_seconds=max_age_seconds)

    def filter_by_country(self, rows, criterion, resolver=None, now=None):
        """The GUI list, the read-only API and the export, one country rule.

        This method had no caller: each of the three surfaces had written its
        own include-only ``row['country'] in wanted`` test, so none of them
        could say "not this country", compare the exit country, or report what
        an unknown country did to the row.  They all come here now, and the
        rule is :func:`filter_by_country` below -- the same one the export
        reaches through ``core._country_criterion_reason``.
        """
        from .engine import filter_by_country

        return filter_by_country(rows, criterion, resolver=resolver,
                                 now=self.clock() if now is None else now)

    # -- import (importer + sourcedesk) ------------------------------------

    def import_source(self, data, name=None, channel='file'):
        """A named import source for the transactionally committing importer."""
        from ..sources import importer
        if isinstance(data, (str, Path)) and Path(data).is_file():
            return importer.ImportSource.from_path(Path(data), channel=channel)
        return importer.ImportSource.from_text(str(data), name=name or 'clipboard', channel=channel)

    def import_preview(self, source, collection_id, mode='merge', fmt=None, policy=None,
                       idempotency_key=None):
        from ..sources import importer
        return importer.preview(self.conn, source, collection_id=collection_id, mode=mode,
                                fmt=fmt, policy=policy, idempotency_key=idempotency_key,
                                now=self.clock())

    def import_commit(self, plan, *, allow_partial=False, busy=None, should_cancel=None):
        """Commit a preview, deferring while the collection is being checked.

        ``busy`` answers with a reason while a job is still measuring that
        collection: the commit is refused with ``E_CONFLICT_BUSY`` instead of
        writing membership underneath a running scan (defect: R1).
        """
        from ..sources import importer
        return importer.commit(self.conn, plan, allow_partial=allow_partial, busy=busy,
                               should_cancel=should_cancel, now=self.clock())

    def import_client_config(self, document, fmt, *, policy=None, limits=None):
        """Endpoints of a Clash/sing-box/subscription document (``sourcedesk``).

        This is the *format* half of an import: ``importer`` owns plain lists
        (TXT, URI, CSV, JSON) and this path owns proxy-client documents, so the
        two never become a second normalizer for the same input.  Credentials in
        a document are refused here exactly as they are in a flat list.
        """
        from .engine import normalize_custom
        from ..sources import desk as sourcedesk
        if fmt == 'clash':
            return sourcedesk.import_clash(document, normalize=normalize_custom, limits=limits)
        if fmt == 'singbox':
            return sourcedesk.import_singbox(document, normalize=normalize_custom, limits=limits)
        raise WorkbenchError(tr(f'Неизвестный формат конфигурации: {fmt}',
                                f'unknown configuration format: {fmt}'))

    def add_members(self, collection_id, canonical_values, origin='import'):
        """Add canonical addresses to a collection through the one membership writer."""
        from .engine import upsert_endpoint

        added = 0
        for value in canonical_values:
            endpoint = upsert_endpoint(self.conn, value)
            schema.add_member(self.conn, collection_id, endpoint, origin=origin, now=self.clock())
            self.conn.execute('INSERT OR IGNORE INTO candidates(proxy, endpoint_id) VALUES (?, ?)',
                              (value, endpoint))
            added += 1
        self.conn.commit()
        return added

    # -- profiles and presets ----------------------------------------------

    def profile_list(self):
        return list(self.profiles().list())

    def presets(self, query='', category=None, capability=None):
        from . import service_catalog as servicecatalog
        return servicecatalog.search_presets(self.catalog(), query, category, capability)

    # -- pools -------------------------------------------------------------

    def pool_status(self, pool_id):
        return self.pools().status(pool_id)

    def pool_refill(self, pool_id, source, budget=None, now=None):
        from proxy_workbench.gateway.rotation import pools
        return pools.refill(self.pools(), pool_id, source, budget=budget,
                            now=now if now is not None else self.clock())

    # -- schedules ---------------------------------------------------------

    def schedule_plan(self, spec_id, now=None):
        """Next run of one schedule, with its timezone and window."""
        from ..jobs import schedule as scheduler
        engine = scheduler.Scheduler(self.schedules(), clock=self.clock)
        spec = next((item for item in engine.list() if item.id == spec_id), None)
        if spec is None:
            raise WorkbenchError(tr(f'Расписание не найдено: {spec_id}',
                                    f'schedule not found: {spec_id}'))
        moment = self.clock() if now is None else now
        return engine.plan(spec, engine.state(spec.id), moment)

    # -- probes ------------------------------------------------------------

    def probe_options(self, **fields):
        from . import probes
        return probes.validate_options(fields)

    def probe_one(self, proxy, targets, options, transport):
        """Check one endpoint with the modes-and-evidence probe (``probes``).

        ``transport`` is the caller-owned callable that opens a connection
        through ``proxy``; the engine supplies it, so this module never becomes
        a second network entry point.
        """
        from . import probes
        return probes.check_targets(transport, tuple(targets), options)

    def probe_mode(self, name, base=None, monitoring=False):
        from . import probes
        return probes.resolve_mode(name, base=base, monitoring=monitoring)

    # -- pipeline ----------------------------------------------------------

    def pipeline_priors(self, collection_id, profile_id, max_age_s):
        """Known-good results for the current profile revision and public access."""
        from .engine import (
            PUBLIC_ACCESS, _require_readable_denylist, _scoped_measurements, exit_address_of,
            load_local_denylist, policy_min_success, snapshot_network,
        )
        from ..jobs import runner as jobrunner
        from . import pipeline
        now = self.clock()
        # A named revision can coexist with the unversioned configuration
        # saved by scan. In a tie prefer the named profile's rules.
        record = self.conn.execute(
            "SELECT id, revision, config FROM profiles WHERE id=? OR id=(? || '@' || revision) "
            "ORDER BY revision DESC, id DESC LIMIT 1", (profile_id, profile_id)).fetchone()
        if record is None:
            return pipeline.PriorIndex(now=now, max_age_s=max_age_s)
        config = json.loads(record[2])
        if record[0] != profile_id:
            config, _, _ = jobrunner._scan_config(self, config)
        scope = core.Scope(collection_id, profile_id, record[1], snapshot_network(config))
        reputation = config.get('reputation') or {}
        denylist = load_local_denylist(self.data) if reputation.get('local_enabled', True) else None
        _require_readable_denylist(denylist)
        policy = core.Policy(min_success=policy_min_success(jobrunner._saved_min_success(config)),
                             strict=bool(reputation.get('strict')), backfill_legacy_ttl=False,
                             deny_match=denylist.match if denylist is not None else None)

        def admitted():
            rows = _scoped_measurements(self.conn, profile_id, scope, PUBLIC_ACCESS, policy, compact=True)
            for proxy, row, _, _ in rows:
                decision = core.admit(row, scope, PUBLIC_ACCESS, policy, now)
                if decision.admitted:
                    # Reliability is the ranking signal. The expiration
                    # timestamp only bounds reuse, even across a pause.
                    reliability = row.get('min_target_reliability', row.get('reliability'))
                    yield pipeline.PriorItem(proxy, decision.checked_at, value=core.reliability_fraction(reliability),
                                             exit_ip=exit_address_of(row) or None, valid_until=decision.valid_until)

        return pipeline.PriorIndex(admitted(), now=now, max_age_s=max_age_s)

    # -- keys --------------------------------------------------------------

    def key_bootstrap(self, name='administrator', permissions=None, ttl_s=None):
        """Issue the first administrative key through a local trusted bootstrap.

        This is the only way an administrator comes into existence, and it needs
        a locally trusted caller, not a secret from the network.

        The default permission set is *this machine's* administrator: key
        administration plus every write the control API offers.  Anything less
        would hand the user a key that cannot create a collection, import a
        list, submit a check or export -- the key would exist and still answer
        403 for everything they asked it for.
        """
        from .engine import local_admin_permissions

        return self.keys().bootstrap_admin(local_trusted=True, name=name,
                                           permissions=permissions or local_admin_permissions(),
                                           ttl_s=ttl_s)

    def key_admin(self, secret):
        """The administrative identity a presented secret resolves to, or ``None``."""
        from proxy_workbench.web.api import keys as apikeys
        try:
            return self.keys().authenticate(secret, permission='admin.keys')
        except apikeys.ApiKeyError:
            return None

    def key_actor(self, secret):
        return self.keys().authenticate(secret)

    # -- backups and layout (desktop) --------------------------------------

    def layout(self):
        from proxy_workbench.desktop import host as desktop
        return desktop.resolve_layout()

    def backup_create(self, reason='manual', name=None):
        """A technical backup of the database with its manifest and checksum."""
        if not self.db_path.is_file():
            raise WorkbenchError(tr('Нет базы данных для резервной копии.',
                                    'there is no database to back up'))
        return schema.create_backup(self.db_path, self.backup_dir, reason=reason, name=name,
                                    app_version=PRODUCT_VERSION, now=self.clock())

    @property
    def backup_dir(self):
        """Where backups live: inside the data folder the desktop layout names."""
        return self.data / 'backups'

    def backup_list(self):
        """Existing backups with their manifest, newest first."""
        target = self.backup_dir
        if not target.is_dir():
            return []
        found = []
        for path in sorted(target.iterdir(), reverse=True):
            if not path.is_file() or path.name.endswith(schema.MANIFEST_SUFFIX):
                continue
            manifest = path.with_name(path.name + schema.MANIFEST_SUFFIX)
            info = {'name': path.name, 'path': str(path), 'manifest': str(manifest),
                    'present': path.is_file(), 'size': path.stat().st_size}
            if manifest.is_file():
                try:
                    info['manifest_data'] = schema.as_manifest(manifest)
                except (OSError, UnicodeError, ValueError, schema.DbError):
                    info['manifest_data'] = None
            found.append(info)
        return found


def local_admin_permissions():
    """What an administrator of *this* installation may do.

    Key administration on its own is not administration: a key that may only
    read keys cannot create a collection, import a list, submit a check or
    export, and the user would see 403 for every action they took it for.
    """
    from proxy_workbench.web.api import keys as apikeys
    return tuple(sorted(set(apikeys.ADMIN_PERMISSIONS) | set(apikeys.WRITE_PERMISSIONS)
                        | set(apikeys.READ_PERMISSIONS)))


class WorkbenchError(RuntimeError):
    """A management operation refused; the CLI prints it, the API codes it.

    Module exceptions stay inside :class:`Workbench`; this is the single
    boundary both surfaces share, so a refusal reads the same in a terminal and
    in a JSON body.
    """

    def __init__(self, message, code='E_STATE_SNAPSHOT_STATIC'):
        super().__init__(message)
        self.code = code


class _PublicRefusal(WorkbenchError):
    """A fixed localized instruction containing no input, paths or exception text."""
