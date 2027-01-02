#!/usr/bin/env python3
"""Loopback-only browser interface; no external server or frontend dependencies."""
from __future__ import annotations

import argparse
import base64 as base64
import re
import copy as copy
import asyncio as asyncio
import dataclasses as dataclasses
import gzip as gzip
import hashlib as hashlib
import hmac as hmac
import json
import math
import os
import threading
import time as time
from array import array
from bisect import bisect_right as bisect_right
from contextlib import closing, contextmanager, nullcontext as nullcontext, suppress
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import secrets
from socketserver import TCPServer
import sqlite3
import subprocess
import sys
from urllib.parse import parse_qs, quote as quote, urlsplit
import webbrowser
import weakref as weakref

from proxy_workbench.base.branding import (PRODUCT_ID, PRODUCT_NAME, PRODUCT_VERSION, REQUEST_PROFILES as REQUEST_PROFILES,
                        SOURCE_CATALOG_URL as SOURCE_CATALOG_URL, SOURCES_URL as SOURCES_URL)
from proxy_workbench.base.maintenance import clear_runtime as clear_runtime, exclusive_lock as exclusive_lock
from proxy_workbench.base import http_outcomes as http_outcomes
from proxy_workbench.network import facts as network_facts
from proxy_workbench.base.local_network import BoundedLocalHTTPServer, LocalHTTPServer
from proxy_workbench.base import admission
from proxy_workbench.gateway import recovery as gateway_recovery
from . import rechecks as gui_rechecks
from proxy_workbench.base.i18n import tr, utf8_output, state_detail_text as state_detail_text
from proxy_workbench.base import offers, paths
from proxy_workbench.base import project_sign
from proxy_workbench.desktop.updates import desktop as desktop_updates
from proxy_workbench.base import startup_help
from . import live as gui_live
from .collections import CollectionsMixin, ImportPreviewChanged as ImportPreviewChanged
from .maintenance import MaintenanceMixin
from .result_pages import (
    ResultPagesMixin, _PageReader, _CountryIndex, _CountryDirectory, _FailureIndex,
    PAGE_SIZE_MAX, RESULT_VIEWS as RESULT_VIEWS, FRESHNESS_FRESH as FRESHNESS_FRESH,
    _DETAIL_ROW as _DETAIL_ROW, freshness_of as freshness_of,
    # Preserve the existing names callers import from gui.
    FRESHNESS_STALE as FRESHNESS_STALE, FRESHNESS_FAILED as FRESHNESS_FAILED,
    FRESHNESS_UNKNOWN as FRESHNESS_UNKNOWN, FRESHNESS_REJECTED as FRESHNESS_REJECTED,
    _set_reference_state as _set_reference_state,
)
from .views import (
    ALL_COLUMNS, COMPACT_COLUMNS, SavedViewsMixin, ViewManagementError, _MISSING,
    VIEW_FILTERS as VIEW_FILTERS, ViewsImportChanged as ViewsImportChanged,
    # Keep existing imports from gui working, including portable settings transfers.
    INVALID_VIEWS_FILE as INVALID_VIEWS_FILE, VIEWS_KIND as VIEWS_KIND,
    _Missing as _Missing, _view_plan as _view_plan,
)

# App and Handler compose the Desktop features here. Keep the existing gui
# imports available to the CLI, desktop host and callers of the Python API.
from .actions import (
    ResultActionsMixin, BULK_OPS as BULK_OPS, BULK_SCOPES as BULK_SCOPES,
    RECOVERABLE_OPS as RECOVERABLE_OPS,
)
from .annotations import (
    AnnotationsMixin, HISTORY_FILE, HISTORY_LIMIT, AnnotationChanged as AnnotationChanged,
    UndoBlocked as UndoBlocked, _INVALID_MARKS as _INVALID_MARKS, _MARKS_CHANGED as _MARKS_CHANGED,
)
from .assets import (
    ROOT, UI_ASSETS, append_source_compare_script, inject_source_compare, DEMO_DIR as DEMO_DIR,
    SOURCE_COMPARE_ANCHOR as SOURCE_COMPARE_ANCHOR, SOURCE_COMPARE_MARKER as SOURCE_COMPARE_MARKER,
    SOURCE_COMPARE_SECTION as SOURCE_COMPARE_SECTION,
)
from .desktop import DesktopHostMixin
from .diagnostics import DiagnosticsMixin
from .documents import (
    Sidecar, atomic_write, loaded_errors, read_json, _decode_measurement,
    dataclass_as_dict as dataclass_as_dict,
    digest_of as digest_of, _MEASUREMENT_JSON as _MEASUREMENT_JSON,
    _invalid_constant as _invalid_constant, _measurement_float as _measurement_float,
    _measurement_int as _measurement_int,
)
from .events import EVENTS_FILE, EventLogMixin, EVENT_RETENTION as EVENT_RETENTION
from .local_gateway import GATEWAY_CONFIG_FILE, GatewayMixin
from .http import BrowserSessionMixin, MAX_BODY as MAX_BODY, _GUI_CSP as _GUI_CSP
from .static_cache import PageCache, StaticTags, read_asset
from .jobs import JobsMixin, jobs_state_names as jobs_state_names
from . import later
from .keys import KeyManagementMixin
from .measurements import (
    MeasurementsMixin, CurrentResultsChanged as CurrentResultsChanged,
    MeasurementChanged as MeasurementChanged,
)
from .panels import (
    OwnerPanelsMixin, _OWNER_JSON_LIMITS as _OWNER_JSON_LIMITS, _OWNER_PANELS as _OWNER_PANELS,
)
from .pools import PoolsMixin
from .post import PostRoutesMixin
from .publication import (
    DOWNLOADS, EMPTY_SAFE_DOWNLOADS, PublicationMixin, read_snapshot,
    SNAPSHOT_BROKEN as SNAPSHOT_BROKEN, SNAPSHOT_LEGACY as SNAPSHOT_LEGACY,
    SNAPSHOT_MISSING as SNAPSHOT_MISSING, SNAPSHOT_OK as SNAPSHOT_OK, Snapshot as Snapshot,
    _Publication as _Publication, _snapshot_country_filter as _snapshot_country_filter,
)
from .result_scope import (
    PAGE_SIZE, ResultScopeMixin, RESULT_ORDERS as RESULT_ORDERS,
    normalize_hosting_filter as normalize_hosting_filter,
)
from .schedules import SCHEDULES_FILE, SchedulesMixin
from .service_sets import (
    SERVICE_SETS_FILE, ServiceSetsMixin, SERVICE_SET_LIMIT as SERVICE_SET_LIMIT,
    SERVICE_SET_PAGE as SERVICE_SET_PAGE,
)
from .settings import (
    SettingsMixin, defaults, INVALID_SETTINGS_FILE as INVALID_SETTINGS_FILE,
    SettingsImportChanged as SettingsImportChanged, save_settings as save_settings,
    validate as validate, _settings_changes as _settings_changes, _settings_lock as _settings_lock,
    _valid_target_list as _valid_target_list, _write_imported_settings as _write_imported_settings,
)
from .source_scope import (
    SCOPE_EXCLUSIONS_FILE, SourceScopeMixin, SCOPE_EXCLUSION_LIMIT as SCOPE_EXCLUSION_LIMIT,
)
from .sources import (
    SourceCatalogMixin, public_sources, PRUNE_MIN_CHECKED as PRUNE_MIN_CHECKED,
    SUPPORT_STATUSES as SUPPORT_STATUSES, public_source as public_source,
    _known_source as _known_source, _source_id as _source_id, _source_id_flag as _source_id_flag,
)
from .strict_post import (
    StrictPostMixin, _ENCRYPTED_VIEWS as _ENCRYPTED_VIEWS, _INVALID_SELECTION as _INVALID_SELECTION,
    _INVALID_TARGET_QUERY as _INVALID_TARGET_QUERY, _MARK_ROUTES as _MARK_ROUTES,
    _PLAN_ERRORS as _PLAN_ERRORS, _PLAN_FIELDS as _PLAN_FIELDS, _SELECTION_ROUTES as _SELECTION_ROUTES,
    _TARGET_FIELDS as _TARGET_FIELDS, _invalid_plan as _invalid_plan,
    _plan_error_location as _plan_error_location,
)
from .worker import MAX_SELECTION, WorkerMixin


# A bulk action over "all matching" runs on the server: the browser sends the
# filter, not the rows, so a 100k-row scope never has to reach the page.
MAX_BULK_SELECTION = 200_000
MAX_BULK_COPY = 50_000
MAX_INDEXED_RESULTS = 200_000
MAX_INDEXED_ADDRESS_CHARS = 16 * 1024 * 1024
MAX_DEFERRED_RECHECKS = PAGE_SIZE
# A quick row test is diagnostic.  It gets its own whole-call deadline so one
# click cannot run for minutes.
QUICK_TEST_DEADLINE_S = 45.0
QUICK_TEST_TIMEOUT_CAP_S = 10.0
QUICK_TEST_MAX_BYTES = 1024 * 1024
# Sidecar files of the interface: user-authored, never touched by the worker.
ANNOTATIONS_FILE = 'gui-annotations.json'
VIEWS_FILE = paths.VIEWS_FILE
# One paste into a personal list is bounded: the interface never reads a file
# the size of a public source dump on behalf of a membership edit.
MAX_COLLECTION_MEMBERS = 20_000
#: The country criterion the table applies.  These are the values the
#: CLI already accepts in ``--country-basis`` / ``--country-unknown``; the page
#: takes them in the query so a link to a scoped table can be shared.
COUNTRY_BASES = ('endpoint', 'exit', 'either')
COUNTRY_UNKNOWNS = ('exclude', 'include_unverified', 'require_measurement')
#: How many publishers one comparison may name.  The overlap matrix is
#: quadratic, so a page that let a whole catalog through would answer a
#: question nobody asked with a request that never finishes.
SOURCE_COMPARE_LIMIT = 24
# One preview is kept in memory so the commit button acts on exactly the plan
# that was shown.  A few plans, not all of them: the list is a menu of pending
# imports, not a cache of every file the user ever opened.
IMPORT_PLANS = 6
DOWNLOAD_CHUNK = 65536


# The UI translates the scanner's log itself, so the scanner always writes Russian here.
CHILD_ENV = dict(os.environ, PROXY_WORKBENCH_LANG='ru', PYTHONUNBUFFERED='1', PYTHONUTF8='1', PYTHONIOENCODING='utf-8')


_UNSET = object()

_LAZY_EXPORTS = {
    'api': ('.api.server', None),
    'gateway': ('proxy_workbench.gateway.server', None),
    'gateway_password': ('proxy_workbench.gateway.password', None),
    'servicecatalog': ('proxy_workbench.proxies.checks.service_catalog', None),
    'httpx': ('httpx', None),
    'core': ('proxy_workbench.proxies.checks.engine', None),
    'CLASH_TYPES': ('proxy_workbench.proxies.export.formats', 'CLASH_TYPES'),
    'normalize_zones': ('proxy_workbench.proxies.checks.reputation', 'normalize_zones'),
    'anonymity': ('proxy_workbench.proxies.checks.anonymity', None),
    'annotation_transfer': ('proxy_workbench.proxies.results.annotation_transfer', None),
    'bulk_marks': ('proxy_workbench.proxies.results.bulk_marks', None),
    'check_plan': ('proxy_workbench.proxies.checks.check_plan', None),
    'mark_scope': ('proxy_workbench.proxies.results.mark_scope', None),
    'apikeys': ('.api.keys', None),
    'exportsvc': ('proxy_workbench.proxies.export.service', None),
    'personal': ('proxy_workbench.proxies.own.desk', None),
    'geoip': ('proxy_workbench.proxies.checks.geography.geoip', None),
    'importer': ('proxy_workbench.proxies.sources.importer', None),
    'import_history': ('proxy_workbench.proxies.sources.import_history', None),
    'quality': ('proxy_workbench.proxies.results.quality', None),
    'selection_collection': ('proxy_workbench.proxies.own.search.selection_collection', None),
    'target_health': ('proxy_workbench.proxies.health.summary', None),
    'source_catalog': ('proxy_workbench.proxies.sources.catalog', None),
    'source_management': ('proxy_workbench.proxies.sources.management', None),
    'schema': ('proxy_workbench.base.storage.db', None),
    'diagnostic_read': ('proxy_workbench.reports.diagnostic_read', None),
}


def __getattr__(name):
    # Older callers import and patch these through gui.
    spec = _LAZY_EXPORTS.get(name)
    if spec is None:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    import importlib
    module_name, attr = spec
    module = importlib.import_module(module_name, __package__)
    value = getattr(module, attr) if attr is not None else module
    globals()[name] = value
    return value


def _write_settings(data, settings):
    atomic_write(Path(data) / 'gui-settings.json',
                 json.dumps(settings, ensure_ascii=False, indent=2) + '\n')


def read_settings(data, *, persist_migration=True):
    """Current settings without a running server; ``None`` when unreadable.

    ``source_management`` and the CLI use this to answer "what has the user
    chosen" without booting the interface, so the migration in :func:`validate`
    runs on the same path a running server would take.
    """
    app = App.__new__(App)
    app.data = Path(data).resolve()
    try:
        return app.settings() if persist_migration else app._read_settings()[0]
    except (OSError, ValueError):
        return None


class _CountryPages(_CountryIndex):
    """Apply the same index limit as the GUI publication cache."""

    @property
    def max_results(self):
        return MAX_INDEXED_RESULTS

    def new_directory(self, plan, version):
        return _CountryDirectory(plan, version, self.capacity)


class App(
    SavedViewsMixin, ResultPagesMixin, CollectionsMixin, MaintenanceMixin,
    SettingsMixin, SourceCatalogMixin, SourceScopeMixin, PublicationMixin,
    GatewayMixin, ResultScopeMixin, WorkerMixin, ServiceSetsMixin,
    MeasurementsMixin, ResultActionsMixin, AnnotationsMixin, EventLogMixin,
    KeyManagementMixin, PoolsMixin, SchedulesMixin, DiagnosticsMixin,
    JobsMixin, DesktopHostMixin,
):
    # The desktop host offers these at the start and they are built when somebody needs them.
    _unblock, _node_port, _ssh_port, _wireguard_port = offers.Later(), offers.Later(), offers.Later(), offers.Later()

    def __init__(self, data, *, execute_jobs=False, defer_start=False):
        #: The page of this application opens first, and `finish_start` does what works behind it.
        self.start_deferred, self._execute_jobs, self.when_started = defer_start, execute_jobs, None
        self.data = data.resolve()
        project_sign.use(self.data)
        self.data.mkdir(parents=True, exist_ok=True)
        from . import project_desk
        project_desk.arrive(self.data)
        self.instance_lock = (self.data/'gui-instance.lock').open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.instance_lock.write(b'0'); self.instance_lock.flush(); self.instance_lock.seek(0)
                msvcrt.locking(self.instance_lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.instance_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.instance_lock.close()
            raise OSError('GUI already running') from None
        from proxy_workbench.base.damaged_files import put_aside
        self.damaged_files = put_aside(self.data)
        if self.damaged_files:
            names = ', '.join(self.damaged_files)
            print(tr(f'Эти файлы были повреждены, приложение начало с новых: {names}. Старые сохранены рядом.',
                     f'These files were damaged, so the application started new ones: {names}. '
                     'The old ones are kept next to them.'), flush=True)
        self.token = secrets.token_urlsafe(32)
        self.mutex = threading.RLock()
        self._personal = None
        self._home_maintenance = None
        self._replacement_schedule = None
        if not defer_start:
            self._start_replacements()
        self.owner_fetch = None
        if os.environ.get('PROXY_WORKBENCH_FETCH_URL'):
            from proxy_workbench.sites.owner_fetch import OwnerFetch
            self.owner_fetch = OwnerFetch.configured(self.data)
        self._proposal_samples = _UNSET
        self._vpn_session_lock = threading.Lock()
        self._vpn_session_start = None
        self._tun_session = None
        self.vpn_preview = None
        if os.environ.get('PROXY_WORKBENCH_VPN_PREVIEW') == '1':
            from proxy_workbench.vpn.preview import Preview
            self.vpn_preview = Preview(self.personal)
            from proxy_workbench.network import trust_panel as network_trust_panel
            network_trust_panel.attach(self)
        self.group_ports = None
        self._group_lab = None
        self.version_notice = desktop_updates.DesktopUpdates(self.data)
        self.settings_import_key = secrets.token_bytes(32)
        # One memory-hard transfer at a time. Never hold the view lock during scrypt.
        self._view_transfer = threading.Lock()
        self._redirect_review = threading.Lock()
        self._local_explanation = threading.Lock()
        self._direct_control = None
        self._annotation_key = secrets.token_bytes(32)
        self._import_recovery_key = secrets.token_bytes(32)
        self._view_key = secrets.token_bytes(32)
        self._detail_key = secrets.token_bytes(32)
        self._selection_collection_key = secrets.token_bytes(32)
        # The gateway password is a separate secret: the GUI session token must
        # never travel into a QR code or a phone profile.
        self._gateway_token = _UNSET
        self.gateway_password_given = False
        self.geo_cache = (None, None)
        self.asn_cache = (None, None)
        from proxy_workbench.network import system_proxy_runtime
        from proxy_workbench.vpn import lab_runtime as vpn_lab_runtime
        self.system_proxy = system_proxy_runtime.configured(self)
        self.vpn_lab = vpn_lab_runtime.configured()
        self.process = None
        self._wait_thread = None
        self._pending_rechecks = gui_rechecks.PendingRechecks()
        self.live_state = gui_live.LiveState()
        self.log_handle = None
        self.job = read_json(self.data/'gui-job.json', {})
        self._export_reader = None
        self.stop_path = self.data/'gui-stop'
        self.progress_path = self.data/'gui-progress.json'
        self.annotations = Sidecar(self.data/ANNOTATIONS_FILE, {'entries': {}})
        self._annotation_cache = None
        self.views = Sidecar(self.data/VIEWS_FILE, {'views': []})
        self.history = Sidecar(self.data/HISTORY_FILE, {'entries': []})
        self._history_cache = None
        self.service_sets = Sidecar(self.data/SERVICE_SETS_FILE, {'sets': {}, 'pinned': None})
        self.scope_exclusions_doc = Sidecar(self.data/SCOPE_EXCLUSIONS_FILE, {'exclusions': []})
        # One-time move of the exclusions a previous build kept in the sidecar
        # into `db.candidate_scope_exclusion`.  The sidecar is not deleted --
        # it is the user's document and the import is idempotent -- but nothing
        # reads it again once the flag is set.
        self._scope_sidecar_imported = False
        self.gateway_config = Sidecar(self.data/GATEWAY_CONFIG_FILE, {})
        self.schedule_activations = Sidecar(self.data/SCHEDULES_FILE, {'activated': {}})
        self.events_path = self.data/EVENTS_FILE
        self.event_seq = {}
        self.event_floor = 0
        self.event_seen = set()
        self.event_mark = 0.0
        self.events_loaded = False
        self.event_backfilled = False
        self._publication_lock = threading.Lock()
        self._publication_cache = (None, None)
        self._country_pages = _CountryPages()
        self._stability_pages = _PageReader()
        self._failure_pages = _FailureIndex()
        self._catalog_cache = None
        self._service_catalog = None
        self.catalog_job = {'running': False, 'stage': 'idle', 'added': 0, 'changed': 0, 'retired': 0}
        # The API key manager opens its own connection over the workbench
        # database; it is built on first use and closed with the app.
        self._key_manager = None
        # Previews waiting for their commit button, newest last.  A preview is a
        # frozen plan, not a document: it cannot be rebuilt from JSON, so the
        # page's "apply" acts on the exact object the page was shown.
        self._import_plans = []
        self._job_runner = None
        if execute_jobs and not defer_start:
            self._start_jobs()

    def _start_replacements(self):
        if (self.data / paths.PRIVATE_DB).is_file():
            from proxy_workbench.proxies.providers.replacement_schedule import ReplacementSchedule
            self._replacement_schedule = ReplacementSchedule(self.data)

    def _start_jobs(self):
        from proxy_workbench.proxies.jobs.runner import runner_for
        self._job_runner = runner_for(self.data)
        self._job_runner.start()

    def _start_sync(self):
        if (self.data / paths.PRIVATE_DB).is_file():
            from proxy_workbench.proxies.own.desk import PersonalError
            with suppress(PersonalError, sqlite3.Error, OSError):
                self.personal.sync.start()

    def finish_start(self):
        """What a deferred start has left: the same parts in the same order as without a delay."""
        if not self.start_deferred:
            return
        self._start_replacements()
        if self._execute_jobs:
            self._start_jobs()
        self._start_sync()
        if offers.seen(self, '_unblock') is not None:
            self._unblock                       # Reading it builds it. A connection from before a crash comes back now.
        self.start_deferred = False
        if self.when_started is not None:
            self.when_started()

    @property
    def personal(self):
        with self.mutex:
            if self._personal is None:
                from proxy_workbench.proxies.own.desk import PersonalDesk
                self._personal = PersonalDesk(self.data)
            return self._personal

    @personal.setter
    def personal(self, value):
        self._personal = value

    @personal.deleter
    def personal(self):
        self._personal = None

    @property
    def home_maintenance(self):
        with self.mutex:
            if self._home_maintenance is None:
                from proxy_workbench.proxies.providers.allowlist_desktop import HomeMaintenance
                self._home_maintenance = HomeMaintenance(self.personal)
            return self._home_maintenance

    @home_maintenance.setter
    def home_maintenance(self, value):
        self._home_maintenance = value

    @home_maintenance.deleter
    def home_maintenance(self):
        self._home_maintenance = None

    @property
    def replacement_schedule(self):
        with self.mutex:
            if self._replacement_schedule is None:
                from proxy_workbench.proxies.providers.replacement_schedule import ReplacementSchedule
                self._replacement_schedule = ReplacementSchedule(self.data)
            return self._replacement_schedule

    @replacement_schedule.setter
    def replacement_schedule(self, value):
        self._replacement_schedule = value

    @replacement_schedule.deleter
    def replacement_schedule(self):
        self._replacement_schedule = None

    @property
    def proposal_samples(self):
        with self.mutex:
            if self._proposal_samples is _UNSET:
                from proxy_workbench.proxies.sources.proposal_sample import Proposals
                self._proposal_samples = Proposals()
            return self._proposal_samples

    @proposal_samples.setter
    def proposal_samples(self, value):
        self._proposal_samples = value

    @proposal_samples.deleter
    def proposal_samples(self):
        self._proposal_samples = _UNSET

    @property
    def direct_control(self):
        with self.mutex:
            if self._direct_control is None:
                from proxy_workbench.proxies.health.local_failures import DirectControl
                self._direct_control = DirectControl()
            return self._direct_control

    @direct_control.setter
    def direct_control(self, value):
        self._direct_control = value

    @direct_control.deleter
    def direct_control(self):
        self._direct_control = None

    @property
    def gateway_token(self):
        with self.mutex:
            if self._gateway_token is _UNSET:
                from proxy_workbench.gateway import password as gateway_password
                self._gateway_token = gateway_password.load(self.data)
            return self._gateway_token

    @gateway_token.setter
    def gateway_token(self, value):
        self._gateway_token = value

    @gateway_token.deleter
    def gateway_token(self):
        self._gateway_token = _UNSET

    @property
    def export_reader(self):
        with self.mutex:
            if self._export_reader is None:
                from .api.server import Exports
                self._export_reader = Exports(self.data/'exports')
            return self._export_reader

    # -- source comparison --------------------------------------------

    def source_comparison(self, payload):
        """Publishers compared on what was actually measured.

        The sources page is where the catalog lives, so it is also where the
        question "which of these actually adds anything?" is asked.  The
        comparison itself is ``sourcedesk``'s and is reached through the one
        ``Workbench`` the CLI and the API also use, so the number on this page
        and the number in a terminal cannot disagree.

        Nothing is collected and no address is contacted: the rows already in
        the database are read.  A database with no measurement therefore
        answers "there is nothing to compare" instead of an empty table that
        would read as "nothing passed".
        """
        payload = payload or {}
        wanted = [part.strip() for part in
                  str(payload.get('sources') or '').replace(',', ' ').split() if part.strip()]
        if not wanted:
            raise ValueError('Выберите хотя бы один источник для сравнения.')
        if len(wanted) > SOURCE_COMPARE_LIMIT:
            raise ValueError(f'Сравнивать можно не больше {SOURCE_COMPARE_LIMIT} источников.')
        windows = int(payload.get('survival_windows') or 0)
        from proxy_workbench.proxies.checks import engine as core
        try:
            return self._source_comparison(wanted, payload, windows)
        except core.WorkbenchError as exc:
            # ``WorkbenchError`` is a ``RuntimeError``, which the GET handler
            # does not name -- it escaped, the worker thread died mid-response
            # and the page saw a dropped connection instead of the sentence the
            # refusal carries.  A rejected control is a message.
            raise ValueError(str(exc)) from None

    def _source_comparison(self, wanted, payload, windows):
        from proxy_workbench.proxies.checks import engine as core
        with core.Workbench(self.data) as workbench:
            cohort = workbench.source_cohort(
                wanted, label='sources-page',
                start=payload.get('start'), end=payload.get('end'),
                profile_id=str(payload.get('profile_id') or ''),
                profile_revision=int(payload.get('profile_revision') or 1),
                collection_id=str(payload.get('collection_id') or ''),
                min_success=float(payload.get('min_success') or 2 / 3))
            report = workbench.source_comparison(
                wanted, cohort=cohort,
                family_jaccard=payload.get('family_jaccard'),
                sample_floor=payload.get('sample_floor'))
            body = report.as_dict()
            if payload.get('survival') or windows:
                from proxy_workbench.proxies.sources import desk as sourcedesk
                body['survival'] = [step.as_dict() for step in sourcedesk.survival_across_windows(
                    workbench.conn, sources=tuple(sorted(wanted)),
                    profile_id=cohort.profile_id, profile_revision=cohort.profile_revision,
                    collection_id=cohort.collection_id, min_success=cohort.min_success,
                    start=cohort.start, end=cohort.end, count=max(2, windows or 3))]
            if len(wanted) == 2:
                # Two sources are also the supplier question, and the same
                # cohort answers it -- so the page can say whether the two are
                # really independent publishers.
                body['suppliers'] = workbench.source_supplier_comparison(
                    wanted[0], wanted[1], cohort=cohort).as_dict()
        return body

    def snapshot(self, now=None):
        """The pinned current generation, read without the writer lock."""
        return read_snapshot(self.data, now=now)

    def state(self):
        with self.mutex:
            active = self.running()
            export = self.export_status()
            urls = read_json(self.data/'gui-sources.json', [])
            url_strings = [url for url in urls if isinstance(url, str)]
            if url_strings:
                from proxy_workbench.proxies.checks import engine as core
                source_keys = [core.source_key(url) for url in url_strings]
            else:
                source_keys = []
            exports_dir = self.data/'exports'
            if exports_dir.is_dir():
                from proxy_workbench.proxies.export.files import export_file
                diagnostic = read_json(export_file(exports_dir, 'status.json', pointer='diagnostic.json'), {})
            else:
                diagnostic = {}
            state = dict(running=active, job=dict(self.job),
                         pending_rechecks=self._pending_rechecks.summary(),
                         progress=read_json(self.progress_path, {}),
                         sources=read_json(self.data/'sources-report.json', {}),
                         source_urls=public_sources(urls, keyed=True),
                         source_keys=source_keys,
                         export=export,
                         diagnostic=diagnostic,
                         api=getattr(self, 'api_url', None),
                         gateway=self.gateway_state(published=export),
                         gateway_recovery=getattr(self, '_gateway_recovery', None),
                         downloads=self.export_downloads(export),
                         tags=self.tags_in_use(),
                         views=self.saved_views(),
                         history=self.public_history(10),
                         columns=list(COMPACT_COLUMNS),
                         all_columns=list(ALL_COLUMNS))
            if getattr(self, 'system_proxy', None) is not None:
                state['system_proxy'] = self.system_proxy.status()
            if offers.seen(self, '_unblock') is not None:
                state['line_check'] = True          # Speed and cleanliness of proxies are measured by that service.
            if getattr(self, 'damaged_files', None):
                state['damaged_files'] = list(self.damaged_files)
            if not active and self.job.get('exit_code', 0) not in (0, 130):
                state['progress']['phase'] = 'error'
            elif not active and state['progress'].get('phase') in ('starting', 'scanning', 'collecting', 'exporting', 'waiting'):
                state['progress']['phase'] = 'interrupted'
            try:
                with (self.data/'gui-run.log').open('rb') as handle:
                    handle.seek(0, 2)
                    handle.seek(max(0, handle.tell()-12000))
                    state['log'] = handle.read().decode('utf-8', errors='replace')
            except OSError:
                state['log'] = ''
            return state

    # Collection and import requests use the current desktop limits, including
    # overrides made after App was created.
    @property
    def _collection_page_limits(self):
        return PAGE_SIZE, PAGE_SIZE_MAX

    @property
    def _collection_member_limit(self):
        return MAX_COLLECTION_MEMBERS

    @property
    def _selection_limit(self):
        return MAX_SELECTION

    @property
    def _import_plan_limit(self):
        return IMPORT_PLANS

    @staticmethod
    def _new_issue_positions():
        return array('I')

    def writable_connection(self):
        """A writing connection under the data lock; never used by a read path.

        The file is created through the one migrator the worker uses, so a
        personal list can be prepared before the first collection instead of
        being refused for a database that does not exist yet.
        """
        if self.running():
            raise ValueError('Проверка идёт и держит базу. Дождитесь окончания или остановите её.')
        from proxy_workbench.base.storage import db as schema
        try:
            conn, _report = schema.open_db(self.data/'proxies.sqlite3',
                                           app_version=PRODUCT_VERSION)
        except schema.DbError as exc:
            raise ValueError(f'Не удалось открыть локальную базу: {exc}') from None
        return closing(conn)

    @contextmanager
    def collection_write(self):
        """Membership writes take the same lock a check takes, never a side door."""
        with self.data_lock():
            with self.writable_connection() as conn:
                yield conn

    def result_policy(self, plan, cfg, *, denylist, geo=_MISSING, country_of=_MISSING):
        """The admission policy of this read, assembled in one place."""
        from proxy_workbench.proxies.checks import engine as core
        reputation = cfg.get('reputation', {}) if isinstance(cfg, dict) else {}
        strict = bool(reputation.get('strict', False))
        if not (cfg or {}).get('anonymity'):
            plan = dict(plan, min_anonymity='any')
        max_age = self.status_max_age(plan['status']) if plan.get('status') else admission.DEFAULT_MAX_AGE_SECONDS
        if country_of is _MISSING:
            country_of = self._result_country_lookup(geo)

        def exit_country_of(address):
            # Admission supplies a raw judge address. Reuse the local adapter
            # that formats both IPv4 and bracketed IPv6 for the country DB.
            return core.exit_country({'anonymity': {'exit_ip': address}}, country_of)

        return admission.Policy(max_age_seconds=max_age, min_success=max(plan['min_success'], 1e-9),
                                min_anonymity=plan['min_anonymity'], strict=strict,
                                protocol=plan['protocol'],
                                country_criterion=core.country_criterion(
                                    sorted(plan['countries']), basis=plan.get('country_basis', 'endpoint'),
                                    unknown=plan.get('country_unknown', 'exclude')),
                                countries=plan['countries'] if plan['countries'] else frozenset(),
                                exclude_hosting=plan['hide_hosting'],
                                denied=frozenset(denylist.proxies) if denylist else frozenset(),
                                max_latency_ms=plan['max_latency'] or None,
                                allow_missing_identity=True,
                                deny_match=(denylist.match if denylist else None),
                                protocol_of=core.proxy_protocol,
                                country_of=country_of, exit_country_of=exit_country_of,
                                hosting_of=(lambda proxy: core.is_hosting(proxy, self.provider_resolver())))

    def status_max_age(self, status):
        try:
            value = float((status or {}).get('max_age_seconds'))
        except (TypeError, ValueError):
            return admission.DEFAULT_MAX_AGE_SECONDS
        return value if math.isfinite(value) and value > 0 else admission.DEFAULT_MAX_AGE_SECONDS

    def read_connection(self):
        """A read-only SQLite snapshot: WAL readers never need the writer lock."""
        path = self.data/'proxies.sqlite3'
        if not path.is_file():
            return None
        conn = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)
        try:
            conn.execute('BEGIN')
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def read_rows_connection(self):
        """The same snapshot, but with rows as mappings.

        `db.scope_exclusions` and the other storage readers build `dict(row)`,
        which needs `sqlite3.Row`; `read_connection` hands out tuples for the
        readers that index by position, so the two cannot be one method.
        """
        conn = self.read_connection()
        if conn is not None:
            conn.row_factory = sqlite3.Row
        return conn

    def profile_config(self, conn, profile, *, required=False):
        if not profile or conn is None:
            return {}
        try:
            record = conn.execute('SELECT config FROM profiles WHERE id=?', (profile,)).fetchone()
            cfg = json.loads(record[0]) if record else None
        except (sqlite3.Error, TypeError, ValueError):
            cfg = None
        if isinstance(cfg, dict):
            return cfg
        if required:
            raise ViewManagementError('snapshot_unavailable')
        return {}

    # Page reads and individual measurements share the GUI decoder and export limit.
    @property
    def _measurement_decoder(self):
        return _decode_measurement

    @property
    def _bulk_copy_limit(self):
        return MAX_BULK_COPY

    def expire_owner_receipts(self):
        if self.owner_fetch is not None:
            self.owner_fetch.expire_receipts()

    def close(self):
        if hasattr(self, '_vpn_session_lock'):
            with self._vpn_session_lock:
                self._vpn_session_start = None
                self._tun_session = None
        if offers.seen(self, '_unblock') is not None:
            # First of all: the system proxy must not outlive the port it points to.
            offers.seen(self, '_unblock').close()
        if getattr(self, '_home_maintenance', None) is not None:
            self._home_maintenance.close()
        if getattr(self, '_replacement_schedule', None) is not None:
            self._replacement_schedule.close()
        if getattr(self, '_host_vpn_holder', None) is not None:
            from proxy_workbench.vpn import host_vpn_panel
            host_vpn_panel.close(self)
        else:
            with self.mutex:
                self._host_vpn_closed = True
                self._wireguard_review = None
                self._host_vpn_review = None
        for name in ('_wireguard_port', '_node_port', '_ssh_port'):
            if offers.seen(self, name) is not None:
                offers.seen(self, name).close()
        if getattr(self, '_network_trust', None) is not None:
            from proxy_workbench.network import trust_panel as network_trust_panel
            network_trust_panel.close(self)
        if getattr(self, 'vpn_lab', None) is not None:
            self.vpn_lab.close()
        if getattr(self, 'system_proxy', None) is not None:
            self.system_proxy.close()
        self.live_state.close()
        if getattr(self, '_country_pages', None) is not None:
            self._country_pages.close()
        if getattr(self, '_stability_pages', None) is not None:
            self._stability_pages.close()
        if getattr(self, '_failure_pages', None) is not None:
            self._failure_pages.close()
        with self.mutex:
            self._gateway_closing = True
            self._pending_rechecks.cancel()
            lab, self._group_lab = getattr(self, '_group_lab', None), None
            if lab is not None:
                lab.close()
            groups, self.group_ports = getattr(self, 'group_ports', None), None
            if groups is not None:
                groups.close()
            if getattr(self, 'gateway', None) is not None:
                with suppress(ValueError):
                    self.stop_gateway()
        if getattr(self, 'version_notice', None) is not None:
            self.version_notice.close()
        if getattr(self, 'vpn_preview', None) is not None:
            self.vpn_preview.close()
        if getattr(self, '_personal', None) is not None:
            self._personal.close()
        self.stop()
        if self._job_runner is not None:
            self._job_runner.stop()
            self._job_runner = None
        if self._key_manager is not None:
            with suppress(sqlite3.Error, OSError):
                self._key_manager.conn.close()
            self._key_manager = None
        self._import_plans = []
        with self._publication_lock:
            self._publication_cache = (None, None)
        process = self.process
        if process and hasattr(process, 'wait'):
            try:
                process.wait(timeout=30)
            except (subprocess.TimeoutExpired, OSError):
                if hasattr(process, 'terminate'):
                    with suppress(OSError):
                        process.terminate()
                try:
                    process.wait(timeout=10)
                except (subprocess.TimeoutExpired, OSError):
                    # A worker stuck in native I/O must not keep the GUI lock forever.
                    if hasattr(process, 'kill'):
                        with suppress(OSError):
                            process.kill()
                        with suppress(subprocess.TimeoutExpired, OSError):
                            process.wait(timeout=5)
        # A terminated process can still have a pending completion callback.
        # Let it write the job record before another instance opens this folder.
        if self._wait_thread is not None and self._wait_thread is not threading.current_thread():
            self._wait_thread.join(timeout=5)
        with suppress(OSError):
            (self.data/'gui-selection.json').unlink(missing_ok=True)
        self.instance_lock.close()


class Handler(
    BrowserSessionMixin, OwnerPanelsMixin, StrictPostMixin, PostRoutesMixin, BaseHTTPRequestHandler,
):
    server_version = f'{PRODUCT_ID}/{PRODUCT_VERSION}'

    def do_GET(self):
        path = urlsplit(self.path)
        # Language packs are public static strings (no user data) and are loaded
        # via a plain <script> tag, which cannot carry the session header.
        public = (path.path in ('/', '/app.js', '/style.css', '/favicon.ico', '/connection-review-frame', '/licences.txt', '/guide')
                  or path.path in UI_ASSETS or path.path.startswith(('/i18n/', '/guide/', '/guide-data/')))
        if not self.allowed(auth=not public):
            return
        self.wait_for_start(path.path)
        try:
            if path.path == '/connection-review-frame':
                from proxy_workbench.sites.connection_review import serve_frame
                return serve_frame(self)
            if path.path == '/guide' or path.path.startswith(('/guide/', '/guide-data/')):
                from . import guides
                return guides.serve(self, path)
            if path.path == '/':
                try:
                    style_v = str(int((ROOT/'ui/style.css').stat().st_mtime))
                    js_v = str(int((ROOT/'ui/app.js').stat().st_mtime))
                except OSError:
                    style_v = js_v = PRODUCT_VERSION
                loopback = self.server.server_address[0] == '127.0.0.1'
                node_port = self._node_port_enabled()
                ssh_port = self._ssh_port_enabled()
                wg_port = self._wireguard_port_enabled()
                host_vpn = self._host_vpn_enabled()
                vpn_lab = getattr(self.app, 'vpn_lab', None) is not None
                sys_proxy = getattr(self.app, 'system_proxy', None) is not None
                session = getattr(self.app, '_tun_session', None)
                tun_session = bool(session and session.matches(self.app, self.server, sys.platform)
                                   and not session.enabled(self.app, self.server, sys.platform))
                mac_tun = self._macos_tun_enabled()
                win_tun = self._windows_tun_enabled()
                lin_tun = self._linux_tun_enabled()
                unblock = self._unblock_enabled()
                vpn_preview = self.app.vpn_preview is not None
                vpn_session_enable = (not vpn_preview
                                      and getattr(self.app, '_vpn_session_start', None) is not None
                                      and loopback)
                key_parts = (style_v, js_v, PRODUCT_VERSION, loopback, node_port, ssh_port, wg_port,
                             host_vpn, sys.platform, vpn_lab, sys_proxy, tun_session,
                             mac_tun, win_tun, lin_tun, unblock, vpn_preview, vpn_session_enable)

                def _build_page(content):
                    content = content.replace('__PRODUCT_VERSION__', PRODUCT_VERSION)
                    content = inject_source_compare(content)
                    content = append_source_compare_script(content)
                    content = content.replace('<script src="/personal.js" defer></script>',
                                              '<script src="/provider-replacement.js" defer></script>'
                                              '<script src="/personal.js" defer></script>')
                    content = content.replace('</head>', '<script src="/asset-review.js" defer></script></head>')
                    if loopback:
                        content = content.replace('</head>', '<script src="/device-bundle.js" defer></script></head>')
                    if node_port:
                        content = content.replace('</head>', '<script src="/node-port.js" defer></script></head>')
                    if ssh_port:
                        content = content.replace('</head>', '<script src="/ssh-port.js" defer></script></head>')
                    if wg_port:
                        content = content.replace('</head>', '<script src="/wireguard-port.js" defer></script></head>')
                    if host_vpn:
                        content = content.replace('</head>', f'<script src="/host-vpn.js" data-host-vpn-platform="{sys.platform}" defer></script></head>')
                        if sys.platform == 'linux':
                            content = content.replace('</head>', '<script src="/wireguard-panel.js" defer></script></head>')
                            content = content.replace('</head>', '<script src="/tailnet-panel.js" defer></script></head>')
                    if vpn_lab:
                        content = content.replace('</head>', '<script src="/vpn-lab.js" defer></script></head>')
                    if sys_proxy:
                        content = content.replace('</head>', '<script src="/system-proxy.js" defer></script></head>')
                    if tun_session:
                        content = content.replace('<section class="card" id="personal-providers">',
                                                  '<section class="card" id="personal-providers" data-tun-session="1">')
                    if mac_tun:
                        content = content.replace('<section class="card" id="personal-providers">',
                                                  '<section class="card" id="personal-providers" data-macos-tun="1">')
                    if win_tun:
                        content = content.replace('<section class="card" id="personal-providers">',
                                                  '<section class="card" id="personal-providers" data-windows-tun="1">')
                    if lin_tun:
                        content = content.replace('<section class="card" id="personal-providers">',
                                                  '<section class="card" id="personal-providers" data-linux-tun="1">')
                    if not unblock:
                        # Only the desktop host can run a connection, so without it the menu does not offer one.
                        content = content.replace('<button class="nav" data-tab="unblock"',
                                                  '<button class="nav" data-tab="unblock" data-unavailable hidden', 1)
                    if vpn_preview:
                        content = content.replace('</head>', '<script src="/device-invite.js" defer></script>'
                                                  '<script src="/rtc-review.js" defer></script>'
                                                  '<script src="/reachability.js" defer></script>'
                                                  '<script src="/vpn-preview.js" defer></script>'
                                                  '<script src="/vpn-trust.js" defer></script>'
                                                  '<script src="/phone-control.js" defer></script>'
                                                  '<script src="/grants-panel.js" defer></script>'
                                                  '<script src="/observe-panel.js" defer></script>'
                                                  '<script src="/device-replacement.js" defer></script>'
                                                  '<script src="/network-trust.js" defer></script></head>')
                    elif vpn_session_enable:
                        anchor = '<section class="card" id="personal-providers"></section>'
                        content = content.replace(anchor, anchor +
                                                  '<button type="button" class="button light" id="vpn-session-enable" '
                                                  'data-i18n="workspace.vpnSession.enable"></button>')
                    # Asset URLs carry their file mtime: a changed style.css/app.js
                    # produces a new URL, so browsers never serve a stale copy.
                    return content.replace('__STYLE_V__', style_v).replace('__JS_V__', js_v)

                cache = getattr(self.server, 'page_cache', None)
                if cache is None:
                    cache = PageCache()
                return self.respond(200, cache.render(ROOT/'ui/index.html', key_parts, _build_page),
                                    'text/html; charset=utf-8')
            if path.path in UI_ASSETS:
                source, mime = UI_ASSETS[path.path]
                return self.serve_static(source, mime if mime.startswith('image/') else mime + '; charset=utf-8')
            if path.path.startswith('/i18n/'):
                # Lazy-loaded UI language packs: ui/i18n/<code>.js, and keys.js with the keys that the compressed ones share.
                # The code is validated strictly, so no path parts can escape ui/i18n.
                code = path.path[len('/i18n/'):-3] if path.path.endswith('.js') else ''
                if not re.fullmatch(r'[a-z]{2,3}(-[A-Za-z]{2,4})?|keys', code or ''):
                    return self.respond(404, dict(error='Нет такого языкового пакета.'))
                pack = ROOT/'ui'/'i18n'/(code + '.js')
                if not pack.is_file():
                    return self.respond(404, dict(error='Нет такого языкового пакета.'))
                return self.serve_static(pack, 'text/javascript; charset=utf-8')
            if path.path == '/app.js':
                return self.serve_static(ROOT/'ui'/'app.js', 'text/javascript; charset=utf-8',
                                         substitutions=(('__PRODUCT_VERSION__', PRODUCT_VERSION),))
            if path.path == '/style.css':
                return self.serve_static(ROOT/'ui'/'style.css', 'text/css; charset=utf-8')
            if path.path == '/favicon.ico':
                return self.respond(204, b'')
            if path.path == '/api/settings':
                return self.respond(200, self.app.settings())
            if path.path == '/api/geoip':
                return self.respond(200, self.app.geo_status())
            if path.path == '/api/defaults':
                return self.respond(200, defaults())
            if path.path == '/api/state/stream':
                return self.app.live_state.serve(self)
            if path.path == '/api/state':
                etag, payload = gui_live.encode_state(self.app.state())
                return self.respond(200, payload, etag=etag)
            query = parse_qs(path.query)
            if path.path in ('/api/results', '/api/results/matrix'):
                # Preserve blank duplicates on strict single-value fields.
                for key, values in parse_qs(path.query, keep_blank_values=True).items():
                    if key in ('network_type', 'stable_only'):
                        query[key] = values
            if path.path == '/api/quality':
                from proxy_workbench.proxies.results import quality
                return self.respond(200, quality.dashboard(self.app, query))
            if path.path == '/api/results':
                return self.respond(200, self.app.results(query))
            if path.path == '/api/results/matrix':
                return self.respond(200, self.app.matrix(query))
            if path.path == '/api/exports/reports':
                from proxy_workbench.proxies.export import service as exportsvc
                return self.respond(200, dict(reports=exportsvc.list_export_reports(self.app.data / 'exports')))
            if path.path == '/api/exports/compare':
                from proxy_workbench.proxies.export import service as exportsvc
                pair = self.query_body(parse_qs(path.query, keep_blank_values=True))
                result = exportsvc.compare_export_reports(self.app.data / 'exports',
                                                          pair.get('before', ''), pair.get('after', ''))
                if result is None:
                    return self.respond(404, dict(error=tr('Отчёт экспорта недоступен.',
                                                            'An export report is unavailable.')))
                return self.respond(200, result)
            if path.path == '/api/events':
                return self.respond(200, self.app.events(query))
            if path.path == '/api/annotations':
                return self.respond(200, dict(entries=self.app.annotation_state(),
                                              tags=self.app.tags_in_use()))
            if path.path == '/api/views':
                return self.respond(200, dict(views=self.app.saved_views()))
            if path.path == '/api/views/manage':
                if path.query:
                    return self.respond(400, dict(error='Для списка представлений параметры не нужны.'))
                return self._manage_views()
            if path.path == '/api/history':
                # The undo descriptor is internal: the page needs to know that
                # an action can be reversed, not how.
                limits = parse_qs(path.query, keep_blank_values=True).get('limit')
                if limits is not None:
                    if (len(limits) != 1 or not re.fullmatch(r'[0-9]+', limits[0])
                            or not 1 <= int(limits[0]) <= HISTORY_LIMIT):
                        raise ValueError(f'Размер журнала должен быть от 1 до {HISTORY_LIMIT}.')
                    limit = int(limits[0])
                    return self.respond(200, dict(entries=self.app.public_history(limit), limit=limit))
                return self.respond(200, dict(entries=self.app.public_history(20)))
            if path.path == '/api/result-detail':
                proxy = query.get('proxy', [''])[0]
                return self.respond(200, self.app.detail(proxy))
            if path.path == '/api/source-catalog':
                return self.respond(200, self.app.source_view(query))
            if path.path == '/api/collections':
                return self.respond(200, self.app.collections(query))
            if path.path == '/api/collections/compare':
                options = parse_qs(path.query, keep_blank_values=True)
                return self.respond(200, self.app.compare_collections(options))
            if path.path == '/api/collections/members':
                options = parse_qs(path.query, keep_blank_values=True)
                if any(len(options.get(key, ())) > 1 for key in ('limit', 'offset', 'q', 'overlap')):
                    raise ValueError('Укажите каждый параметр страницы только один раз.')
                return self.respond(200, self.app.collection_members(
                    {key: values[0] for key, values in options.items()}))
            if path.path == '/api/service-catalog':
                return self.respond(200, self.app.catalog(query))
            if path.path == '/api/service-catalog/set':
                return self.respond(200, self.app.service_set_detail(
                    {'set': query.get('set', [''])[0]}))
            if path.path.startswith('/api/source-catalog/'):
                source_id = path.path[len('/api/source-catalog/'):]
                return self.respond(200, self.app.source_row(source_id))
            if path.path == '/api/sources/scope':
                return self.respond(200, self.app.scope_exclusions(query))
            if path.path == '/api/sources/compare':
                return self.respond(200, self.app.source_comparison(self.query_body(query)))
            if path.path == '/api/sources/update-status':
                return self.respond(200, self.app.catalog_update_status())
            if path.path == '/api/api-keys':
                # The administrator secret never travels in a URL: the page
                # posts it to /api/api-keys/list.  A GET lists what needs no key.
                return self.respond(200, self.app.keys_view({}))
            if path.path == '/api/import/batches':
                return self.respond(200, self.app.import_batches(query))
            if path.path in ('/api/import/history', '/api/import/history/report',
                             '/api/import/history/rejections.csv'):
                options = parse_qs(path.query, keep_blank_values=True)
                if path.path.endswith('.csv'):
                    content, count = self.app.import_history(options, csv=True)
                    return self.respond(200, content, 'text/csv; charset=utf-8',
                                        attachment='import-issues.csv', result_count=count)
                return self.respond(200, self.app.import_history(options, report=path.path.endswith('/report')))
            if path.path == '/api/pools':
                return self.respond(200, self.app.pools_view(query))
            if path.path == '/api/schedules':
                return self.respond(200, self.app.schedules_view(query))
            if path.path == '/api/gateway/options':
                return self.respond(200, self.app.gateway_options())
            if path.path == '/api/gateway/traffic':
                return self.respond(200, self.app.gateway_traffic())
            if path.path == '/api/group-ports':
                return self.respond(200, self.app.groups().status(include_dns=True))
            if path.path == '/api/version-notice':
                return self.respond(200, self.app.version_notice.status())
            if path.path in ('/api/licences', '/licences.txt'):
                from proxy_workbench.base import licences
                if path.path == '/licences.txt':
                    return self.respond(200, licences.text().encode('utf-8'), 'text/plain; charset=utf-8')
                return self.respond(200, licences.report())
            if path.path == '/api/diagnostics':
                return self.respond(200, self.app.diagnostics_view(query))
            if path.path == '/api/jobs/forecast':
                query = parse_qs(path.query, keep_blank_values=True)
                ids = query.get('ids', [])
                single = set(query) == {'id'} and len(query['id']) == 1
                if not single and (set(query) != {'ids'} or not 2 <= len(ids) <= 8
                                   or len(set(ids)) != len(ids) or any(not key or len(key) > 128 for key in ids)):
                    return self.respond(400, dict(code='invalid_request'))
                try:
                    data = self.app.run_forecast(query['id'][0]) if single else self.app.compare_run_forecasts(ids)
                except ValueError:
                    return self.respond(404, dict(code='not_found'))
                return self.respond(200, data)
            if path.path == '/api/jobs':
                return self.respond(200, self.app.jobs_view(query))
            if path.path == '/api/desktop':
                return self.respond(200, self.app.desktop_view())
            if path.path == '/api/maintenance/cleanup-preview':
                return self.respond(200, self.app.cleanup_preview_view())
            if path.path == '/api/maintenance/retention-preview':
                return self.respond(200, self.app.retention_preview_view(self.query_body(query)))
            if path.path == '/api/export-program':
                from proxy_workbench.proxies.export import programs
                fmt = (query.get('format') or [''])[0].strip()
                catalog = programs.list_programs()
                if not fmt:
                    return self.respond(200, dict(formats=catalog))
                result, err = self.app.program_export(fmt)
                if err is not None:
                    status, body = err
                    return self.respond(status, body)
                meta = result.meta()
                meta['format'] = meta.pop('key')
                meta['formats'] = catalog
                return self.respond(200, meta)
            if path.path.startswith('/api/download/program/'):
                fmt = path.path.rsplit('/', 1)[1].strip()
                result, err = self.app.program_export(fmt)
                if err is not None:
                    status, body = err
                    return self.respond(status, body)
                raw = result.content.encode('utf-8')
                try:
                    self.send_response(200)
                    self.send_header('Content-Type', result.content_type)
                    self.send_header('Content-Length', str(len(raw)))
                    self.send_header('Content-Disposition', f'attachment; filename="{result.filename}"')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('X-Export-Included', str(result.included))
                    self.send_header('X-Export-Skipped', str(result.skipped))
                    self.end_headers()
                    self.wfile.write(raw)
                except ConnectionError:
                    self.close_connection = True
                return
            if path.path.startswith('/api/download/'):
                name = path.path.rsplit('/', 1)[1]
                if name not in DOWNLOADS:
                    return self.respond(404, dict(error='Файл не найден.'))
                # Stream exports so a large JSON does not fill server memory.
                # Defect 5: no writer lock here.  The generation is resolved once
                # and the file is immutable, so a concurrent publication cannot
                # mix two snapshots and a running scan cannot block the download.
                snapshot, status = self.app._publication()
                if not status or not status.get('published'):
                    return self.respond(409, dict(error='Нет опубликованного снимка экспорта.'))
                if status.get('state') == 'error':
                    return self.respond(409, dict(error='Снимок экспорта завершился ошибкой.'))
                empty_at_publish = (status.get('empty_export') is True and status.get('exported') == 0)
                if status.get('stale') and not (empty_at_publish and name in EMPTY_SAFE_DOWNLOADS):
                    return self.respond(410, dict(error='Снимок экспорта устарел; выполните перепроверку.'))
                kinds = (status.get('breakdown') or {}).get('protocols') or {}
                if name == 'clash.yaml' and kinds:
                    from proxy_workbench.proxies.export.formats import CLASH_TYPES
                    if not kinds.keys() & CLASH_TYPES.keys():
                        # Such a file would block everything in Clash.
                        return self.respond(409, dict(code='clash_unsupported', error=(
                            'Clash понимает только HTTP и SOCKS5, а среди найденных таких прокси нет. '
                            'Выберите протокол SOCKS5 или HTTP и повторите поиск.')))
                try:
                    from proxy_workbench.proxies.export.files import export_file
                    target = export_file(self.app.data/'exports', name, generation=snapshot.generation)
                    with target.open('rb') as handle:
                        self.send_response(200)
                        self.send_header('Content-Type', 'application/octet-stream')
                        self.send_header('Content-Length', str(os.fstat(handle.fileno()).st_size))
                        self.send_header('Content-Disposition', f'attachment; filename="{name}"')
                        self.send_header('Cache-Control', 'no-store')
                        self.end_headers()
                        while chunk := handle.read(DOWNLOAD_CHUNK):
                            self.wfile.write(chunk)
                except ConnectionError:
                    self.close_connection = True
                except OSError:
                    return self.respond(409, dict(error='Файл снимка недоступен; выполните проверку заново.'))
                return
            self.respond(404, dict(error='Не найдено.'))
        except ValueError as exc:
            # A rejected control is a message with an action in it, not a
            # generic "try again".
            message = str(exc) if str(exc) and not str(exc).startswith(('0x', 'not')) else \
                'Неверные параметры запроса.'
            self.respond(400, dict(error=message))
        except (OSError, sqlite3.Error):
            self.respond(400, dict(error='Не удалось прочитать данные. Повторите после завершения операции.'))
        except loaded_errors(
                ('proxy_workbench.web.api.keys', 'ApiKeyError'),
                ('proxy_workbench.base.storage.db', 'DbError')) as exc:
            self.respond(400, dict(error=str(exc) or 'Операция отклонена.'))
        except (KeyError, TypeError, AttributeError, IndexError, RecursionError,
                OverflowError) as exc:
            # A row the reader could not build is a reported error, not a
            # dropped connection.  The GET handler named only ValueError, so a
            # stored NULL or a malformed field raised past every handler, the
            # thread died mid-response and the client saw a protocol error
            # instead of a sentence it could show.
            self.respond(400, dict(error='Не удалось прочитать данные: %s'
                                   % (type(exc).__name__,)))


class _GuiHTTPServer(BoundedLocalHTTPServer):
    max_connections = 64
    client_timeout = 15
    #: Set while the page is served already and the rest of the application is still on its way.
    gate = None
    _early = None
    _stopped = False

    def serve_early(self):
        """Serve the page from a thread until the main thread is free for `serve_forever`."""
        def serve():
            with suppress(_RequestedStop):          # The main thread sees the same request and ends the start.
                TCPServer.serve_forever(self, .05)
        self.gate = later.Gate()
        self._early = threading.Thread(target=serve, name='first-page', daemon=True)
        self._early.start()

    def end_early(self):
        """End the early loop. Requests that still wait at the gate get no answer when the application ends here."""
        early, self._early = self._early, None
        if early is not None and early.is_alive():
            super().shutdown()

    def start_is_over(self):
        """Let the waiting requests in. False when somebody has closed the application meanwhile."""
        self.gate.open()
        self.end_early()
        return not self._stopped

    def shutdown(self):
        self._stopped = True            # Remembered: the early loop must not swallow the end of the application.
        super().shutdown()


def make_server(data, port=0, *, execute_jobs=False, defer_updates=False, defer_start=False):
    server = _GuiHTTPServer(('127.0.0.1', port), Handler, bind_and_activate=False)
    server.static_tags = StaticTags()
    server.page_cache = PageCache()
    server.daemon_threads = True
    try:
        if port and sys.platform == 'win32':
            # Windows SO_REUSEADDR can share an occupied port with a different
            # application. Ask for a single owner before binding the fixed port.
            import socket
            server.allow_reuse_address = False
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                server.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        server.server_bind()
        server.server_activate()
        server.app = App(data, execute_jobs=execute_jobs, defer_start=defer_start)
        # BaseServer polls even when idle. No expiry worker may survive
        # shutdown and block the installer's single-process handoff.
        server.service_actions = server.app.expire_owner_receipts
        server.app._gui_port = server.server_port
        if not defer_updates:
            server.app.version_notice.start()
        if not defer_start:
            server.app._start_sync()
    except Exception:
        server.server_close()
        raise
    return server


def _last_port(data):
    """The port of the previous start, or 0.

    A browser keeps the language, the theme and the start page for one address.
    A new port at every start would silently forget them.
    """
    try:
        port = json.loads((data / 'gui-address.json').read_text(encoding='utf-8'))['port']
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return 0
    return port if type(port) is int and 1024 <= port <= 65535 else 0


def _start_gui(args):
    from proxy_workbench.desktop import host as desktop
    port = args.port
    previous = 0 if port else _last_port(args.data)
    while True:
        try:
            return make_server(args.data, previous or port, execute_jobs=True, defer_start=True)
        except OSError as exc:
            if startup_help.disk_full(exc):
                raise                       # The launcher tells what to do.
            # An old gui-address.json alone does not establish that a failed
            # bind belongs to this user or even to this application.
            if (args.data / 'gui-instance.lock').exists() and desktop.interface_holder(args):
                url = desktop.published_url(args)
                if not url:
                    message = desktop.unverified_gui()
                    if args.port:
                        message += tr('\nКогда папка освободится, --port 0 выберет свободный порт.',
                                      '\nOnce the folder is free, --port 0 selects an available port.')
                    raise SystemExit(message) from None
                print(tr(f'Приложение уже запущено: {url}',
                         f'The application is already running: {url}'), flush=True)
                if not args.no_browser:
                    webbrowser.open(url)
                return None
            if previous:
                previous = 0  # Somebody else uses it now. Nobody asked for this port.
                continue
            reserved = getattr(exc, 'winerror', None) == 10013
            if not reserved and not gateway_recovery.port_busy(exc):
                raise SystemExit(tr(f'Не удалось запустить интерфейс на 127.0.0.1, порт {port}. '
                                    'Проверьте права на папку данных и разрешение на открытие порта.',
                                    f'Could not start the interface on 127.0.0.1, port {port}. '
                                    'Check access to the data folder and permission to bind the port.')) from None
            if not port:
                raise SystemExit(tr('Система не смогла выделить свободный порт интерфейса на 127.0.0.1.',
                                    'The system could not allocate a free interface port on 127.0.0.1.')) from None
            reason = (tr(f'Система запретила открытие порта интерфейса {port} на 127.0.0.1.',
                         f'The system denied access to interface port {port} on 127.0.0.1.')
                      if reserved else tr(f'Порт интерфейса {port} на 127.0.0.1 занят.',
                                          f'Interface port {port} on 127.0.0.1 is in use.'))
            message = reason + tr(
                f' Освободите порт и повторите запуск с --port {port} или укажите --port 0, '
                'чтобы система выбрала свободный порт.',
                f' Free the port and retry with --port {port} or use --port 0 to let the system choose '
                'an available port.')
            choice = None if args.no_browser else desktop.choose_gui_port(message)
            if choice == 'cancel':
                return None
            if choice == 'free':
                port = 0
            elif choice != 'retry':
                raise SystemExit(message) from None


class _RequestedStop(Exception):
    """Raised only between requests, outside database and listener startup."""


@contextmanager
def _termination_request():
    """Defer POSIX termination to the server loop. Leave embedding applications in control."""
    import signal

    if (os.name != 'posix' or threading.current_thread() is not threading.main_thread()
            or signal.getsignal(signal.SIGTERM) != signal.SIG_DFL):
        yield None
        return
    requested = False

    def remember(number, frame):
        nonlocal requested
        requested = True

    previous = signal.signal(signal.SIGTERM, remember)
    try:
        yield lambda: requested
    finally:
        if signal.getsignal(signal.SIGTERM) is remember:
            signal.signal(signal.SIGTERM, previous)


def main(argv=None):
    import sys as _sys
    utf8_output()
    api_mod = _sys.modules.get('proxy_workbench.web.api.server')
    gateway_mod = _sys.modules.get('proxy_workbench.gateway.server')
    default_api_port = getattr(api_mod, 'DEFAULT_PORT', 8765)
    default_gateway_port = getattr(gateway_mod, 'DEFAULT_PORT', 8899)
    parser = argparse.ArgumentParser(description=tr(f'Локальный интерфейс {PRODUCT_NAME}', f'{PRODUCT_NAME} local interface'))
    parser.add_argument('--version', action='version', version=f'{PRODUCT_NAME} {PRODUCT_VERSION}')
    parser.add_argument('--data', type=Path, default=paths.default_data())
    parser.add_argument('--port', type=int, default=0,
                        help=tr('порт интерфейса на 127.0.0.1. По умолчанию 0 — выбрать свободный порт',
                                'interface port on 127.0.0.1. Default 0 selects an available port'))
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--api-port', type=int, default=default_api_port,
                        help=tr('порт локального API для своих программ (только этот компьютер)', 'port of the local API for your programs (this computer only)'))
    parser.add_argument('--no-api', action='store_true', help=tr('не запускать локальное API', 'do not start the local API'))
    parser.add_argument('--gateway-port', type=int, default=default_gateway_port,
                        help=tr('порт ротирующего прокси (только этот компьютер)', 'port of the rotating proxy (this computer only)'))
    parser.add_argument('--gateway-host', default=os.environ.get('PROXY_WORKBENCH_GATEWAY_HOST', '127.0.0.1'),
                        help=tr('адрес ротирующего прокси; по умолчанию только этот компьютер',
                                'rotating proxy bind address; this computer only by default'))
    parser.add_argument('--lan', action='store_true',
                        help=tr('открыть ротирующий прокси в локальной сети для телефона (явное действие)',
                                'expose the rotating proxy on the local network for a phone (explicit opt-in)'))
    parser.add_argument('--gateway-interface', default=os.environ.get('PROXY_WORKBENCH_GATEWAY_INTERFACE'),
                        help=tr('адрес LAN-адаптера для --lan; без --lan он отвергается, а не игнорируется',
                                'LAN adapter address for --lan; without --lan it is refused, not ignored'))
    parser.add_argument('--gateway-token', default=os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN'),
                        help=tr('пароль ротирующего прокси; без параметра приложение само создаёт его и сохраняет',
                                'rotating proxy password; without it the application makes one and keeps it'))
    parser.add_argument('--no-gateway', action='store_true', help=tr('не запускать ротирующий прокси', 'do not start the rotating proxy'))
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error(tr('--port должен быть от 0 до 65535', '--port must be between 0 and 65535'))
    from proxy_workbench.base import asked
    with _termination_request() as stopping, asked.session(args.data):
        os.umask(0o077)
        update_checked = desktop_updates.allow_startup(args.data, interactive=not args.no_browser)
        if not update_checked:
            return 1
        server = _start_gui(args)
        if server is None:
            return
        # A gateway launched without an explicit password uses the independent
        # credential saved in this data folder. LAN gets one for this launch only.
        if args.gateway_token:
            server.app.gateway_token, server.app.gateway_password_given = args.gateway_token, True
        return _serve_interface(server, args, stopping, update_checked, args.gateway_token)


def _serve_interface(server, args, stopping, update_checked, gateway_token):
    stop_requested = stopping or (lambda: False)
    if stopping:
        service_actions = getattr(server, 'service_actions', None)

        def between_requests():
            if stop_requested():
                raise _RequestedStop
            if service_actions:
                service_actions()

        server.service_actions = between_requests
    # This public identifier is independent of the GUI token and changes
    # every time the application obtains the folder lock and starts listening.
    server.gui_instance = secrets.token_hex(16)
    try:
        atomic_write(args.data/'gui-address.json', json.dumps(dict(port=server.server_port, instance=server.gui_instance)))
    except OSError as exc:
        try:
            server.app.close()
        finally:
            server.server_close()
        if startup_help.disk_full(exc):
            raise
        raise SystemExit(tr('Не удалось сохранить адрес интерфейса. Проверьте права на папку данных.',
                            'Could not save the interface address. Check access to the data folder.')) from None
    if callable(update_checked):
        update_checked()
    url = f'http://127.0.0.1:{server.server_port}/'
    first = getattr(server, 'first_page', None) or url          # A start by a click on a server link, see `DesktopHost.adopt`.
    print(tr(f'{PRODUCT_NAME} {PRODUCT_VERSION}: {url}\nНе закрывайте это окно, пока работает приложение. Ctrl+C — закрыть.', f'{PRODUCT_NAME} {PRODUCT_VERSION}: {url}\nKeep this window open while you use the application. Ctrl+C closes it.'), flush=True)
    api_server = None
    early = getattr(server.app, 'start_deferred', False) is True
    try:
        if early and not stop_requested():
            # The browser needs a moment to come up. The rest of the application is loaded in that time.
            server.serve_early()
            if not args.no_browser:
                webbrowser.open(first)
            later.load_first_screen()
            server.gate.screen.set()
            server.app.finish_start()
        if not args.no_api and not stop_requested():
            from .api import server as api
            try:
                api_server = api.make_api_server(args.data, '127.0.0.1', args.api_port, execute_jobs=True)
            except (OSError, ValueError):
                print(tr(f'Локальное API не запущено: порт {args.api_port} занят.', f'Local API not started: port {args.api_port} is busy.'), flush=True)
            else:
                server.app.api_url = f'http://127.0.0.1:{api_server.server_port}'
                server.app._api_port = api_server.server_port
                threading.Thread(target=api_server.serve_forever, daemon=True).start()
                # The old line named the deprecated `/proxies` and said nothing about
                # `/v1` or about the key that door needs, so a user who launched the
                # application without arguments was never told how to get in.
                print(tr(f'API для своих программ: {server.app.api_url}/v1 '
                         f'(ключ — на странице «Ключи» в интерфейсе, {url}#keys)',
                         f'API for your programs: {server.app.api_url}/v1 '
                         f'(get a key on the Keys page, {url}#keys)'), flush=True)
                for line in server.app.api_key_banner():
                    print(line, flush=True)
        if not args.no_gateway and not stop_requested():
            from .api import server as api
            from proxy_workbench.gateway import server as gateway
            # A saved address or environment variable is not consent to share.
            # Only the explicit --lan invocation applies for this process.
            local = api.is_loopback(args.gateway_host)
            host = args.gateway_host if local and args.gateway_host != 'localhost' else gateway.DEFAULT_HOST
            server.app.gateway_bind = dict(host=host, port=args.gateway_port)
            if not args.lan and (not local or args.gateway_interface):
                print(tr('Доступ из сети выключен. Для включения требуется --lan.',
                         'Network access is off. Use --lan to enable it.'), flush=True)
            try:
                with server.app.mutex:
                    if args.lan:
                        addresses = server.app._gateway_addresses()
                        if not addresses:
                            raise ValueError(tr('Не найден адрес частной сети.', 'No private network address is available.'))
                        interface = args.gateway_interface
                        if not interface and not local and args.gateway_host not in ('0.0.0.0', '::', ''):
                            interface = args.gateway_host
                        server.app._open_gateway(addresses, interface=interface, password=gateway_token)
                    else:
                        server.app._open_gateway()
            except (OSError, ValueError) as exc:
                print(tr(f'Ротирующий прокси не запущен: {exc}. Проверьте порт и адрес.',
                         f'Rotating proxy not started: {exc}. Check the port and bind address.'), flush=True)
            else:
                gateway_state = server.app.gateway_state()
                print(tr(f'Ротирующий прокси: {gateway_state["address"]} (HTTP и SOCKS5, только TCP)',
                         f'Rotating proxy: {gateway_state["address"]} (HTTP and SOCKS5, TCP only)'), flush=True)
                if gateway_state.get('lan'):
                    print(tr(f'Слушает на {gateway_state["listen_host"]}; доступен в локальной сети.',
                             f'Listening on {gateway_state["listen_host"]}; reachable on the local network.'), flush=True)
                if gateway_state['mobile_ready']:
                    print(tr('LAN-шлюз включён: QR содержит пароль; разрешите порт в брандмауэре.',
                             'LAN gateway enabled: the QR contains the password; allow the port in the firewall.'), flush=True)
        if not early and not args.no_browser and not stop_requested():
            webbrowser.open(first)
        if (not early or server.start_is_over()) and not stop_requested():
            server.serve_forever()
    except (KeyboardInterrupt, _RequestedStop):
        pass
    finally:
        if early:
            server.end_early()
        if api_server:
            api_server.shutdown()
            api_server.server_close()
        server.app.close()
        server.server_close()


if __name__ == '__main__':
    main()
