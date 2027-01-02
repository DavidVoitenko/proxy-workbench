"""Own one desktop instance and the lifetime of its loopback browser GUI.

The host binds the active profile to the running executable, coordinates the
GUI, tray and platform observers, and forwards a second launch to the owner.
The command line and platform implementations share this public module with
the GUI, source launchers and packaging tools.
"""
from __future__ import annotations

from pathlib import Path
import sys

import argparse as argparse
import contextlib
from contextlib import closing as closing
from dataclasses import dataclass as dataclass, field as field
import hashlib as hashlib
import json as json
import os
import plistlib as plistlib
import re as re
import secrets
import shutil as shutil
import signal as signal
import sqlite3 as sqlite3
import subprocess as subprocess
import tempfile as tempfile
import threading
import time

# Keep the original desktop names available to callers and packaging tools.
from . import control as desktop_control, profile as desktop_profile
from proxy_workbench.base import i18n, startup_help
from .control import (
    CONTROL_MAX_LINE as CONTROL_MAX_LINE,
    CONTROL_SOCKET_NAME as CONTROL_SOCKET_NAME,
    CONTROL_TIMEOUT_S as CONTROL_TIMEOUT_S,
    INSTANCE_LOCK_NAME as INSTANCE_LOCK_NAME,
    QUIT_WAIT_S as QUIT_WAIT_S,
    ControlServer,
    Instance,
    InstanceLock,
    _load_json,
    _parse_control_address as _parse_control_address,
    _restrict as _restrict,
    control_request,
    instance_lock_path as instance_lock_path,
    interface_holder,
    read_instance,
)
from .tray import (
    TRAY_HELPER_NAME as TRAY_HELPER_NAME,
    TRAY_HELPER_SOURCE as TRAY_HELPER_SOURCE,
    TRAY_READY_TIMEOUT_S as TRAY_READY_TIMEOUT_S,
    Tray,
    _headline,
    _terminate as _terminate,
    ensure_tray_helper as ensure_tray_helper,
    stop_process as stop_process,
    tray_helper_source_digest as tray_helper_source_digest,
    tray_helper_target as tray_helper_target,
    clock,
    connection_state,
    tray_menu,
)
from .wake import (
    PLATFORM_POLL_S as PLATFORM_POLL_S,
    WAKE_GAP_S as WAKE_GAP_S,
    PlatformObserver,
    _data_connection as _data_connection,
    close_job_sleeps,
    mark_jobs_suspended,
    open_schedule_engine,
    wake_tick,
)
from .profile import (
    BACKUP_PREFIX as BACKUP_PREFIX,
    CACHE_ENV, DATA_ENV, LOGS_ENV,
    JOURNAL_MAX_RECORDS as JOURNAL_MAX_RECORDS,
    JOURNAL_NAME as JOURNAL_NAME,
    PORTABLE_ENV as PORTABLE_ENV,
    PORTABLE_MARKER_NAME, PORTABLE_PROFILE_ID,
    PREFERENCES_NAME as PREFERENCES_NAME,
    READ_CHUNK as READ_CHUNK,
    DesktopError, Layout, LayoutError, MigrationPlan, MigrationResult,
    _backup_path as _backup_path,
    _copy_tree as _copy_tree,
    _fingerprint as _fingerprint,
    _is_checkout as _is_checkout,
    _per_user_bases as _per_user_bases,
    _portable_layout as _portable_layout,
    _portable_requested as _portable_requested,
    _preferences_lock as _preferences_lock,
    _same_content as _same_content,
    _separate_profile as _separate_profile,
    _snapshot_database as _snapshot_database,
    _trim_journal as _trim_journal,
    _unlink as _unlink,
    _write_json as _write_json,
    apply_migration, child_cwd, child_environment, ensure_layout, is_portable, is_writable_dir,
    journal, journal_path as journal_path, legacy_data_roots, plan_migration, portable_marker,
    preferences_path as preferences_path, read_journal, read_preferences, run_startup_migration,
    save_preferences as save_preferences, sha256_file as sha256_file, update_preferences as update_preferences,
    write_portable_marker,
)
from .autostart import (
    AUTOSTART_DESKTOP_NAME as AUTOSTART_DESKTOP_NAME,
    AUTOSTART_ID as AUTOSTART_ID,
    AUTOSTART_VALUE as AUTOSTART_VALUE,
    WINDOWS_RUN_KEY as WINDOWS_RUN_KEY,
    AutostartStatus,
    _home as _home,
    _launch_agent_plist as _launch_agent_plist,
    _linux_exec as _linux_exec,
    _login_environment as _login_environment,
    _set_windows_login as _set_windows_login,
    _windows_login_status as _windows_login_status,
    _windows_programs as _windows_programs,
    _windows_run_change as _windows_run_change,
    _windows_run_value as _windows_run_value,
    _write_text as _write_text,
    _write_windows_run as _write_windows_run,
    autostart_command as autostart_command,
    autostart_path as autostart_path,
    autostart_status, disable_autostart, enable_autostart,
)
from .artifacts import (
    FALLBACK_SCHEMA_VERSION as FALLBACK_SCHEMA_VERSION,
    UPDATE_MANIFEST_ENV as UPDATE_MANIFEST_ENV, UPDATE_STATE_NAME as UPDATE_STATE_NAME,
    NotarizationStatus, SchemaCompatibility, SignatureInfo, SigningStatus,
    UpdateError, UpdateManifest, UpdateNotice, UpdatePlan, UpdateResult, Verification,
    _VERSION_PART as _VERSION_PART,
    _authority as _authority,
    _backup_digest as _backup_digest,
    _check_saved_data as _check_saved_data,
    _isolated_file as _isolated_file,
    _optional_int as _optional_int,
    _output as _output,
    _restore_program as _restore_program,
    _run as _run,
    _update_fields as _update_fields,
    _which as _which,
    apply_update, compare_versions, data_schema_version, find_update, notarization_status,
    plan_update, publish_label, read_manifest, rollback as rollback, schema_compatible,
    signature_of, signing_status, supported_schema_version, verify_artifact,
)
from .commands import (
    _host_command as _host_command,
    _quit_running as _quit_running,
    choose_gui_port as choose_gui_port,
    main,
)
from proxy_workbench.base.branding import PROJECT_URL
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.offers import built, offer, seen
from proxy_workbench.base.paths import PACKAGE
from .tray_texts import LANGUAGES, words

# Login items of every release start this file by its path on Linux and Windows.
LOGIN_SCRIPT = str(PACKAGE / 'desktop.py')  # layout: keep

#: Flags this host consumes; everything else is passed on to the interface.
HOST_FLAGS = ('--background', '--no-tray')
#: How long a second launch waits for the first one to answer.
START_WAIT_S = 15.0
# Only a packaged launcher's in-process choice can pin the active profile.
# A worker starts at the same launcher and recomputes it from its own location.
_portable_session = None

__all__ = [
    'DesktopError', 'LayoutError', 'UpdateError',
    'Layout', 'resolve_layout', 'ensure_layout', 'is_writable_dir',
    'PORTABLE_MARKER_NAME', 'PORTABLE_PROFILE_ID', 'portable_marker', 'is_portable',
    'write_portable_marker', 'activate_portable',
    'frozen', 'app_root', 'portable_root', 'macos_bundle', 'resource_root', 'resource_path',
    'worker_command', 'child_environment', 'child_cwd', 'describe_environment',
    'MigrationPlan', 'MigrationResult', 'legacy_data_roots', 'plan_migration', 'apply_migration',
    'UpdateManifest', 'UpdateNotice', 'Verification', 'SchemaCompatibility', 'UpdatePlan',
    'UpdateResult', 'compare_versions', 'read_manifest', 'find_update', 'data_schema_version',
    'supported_schema_version', 'schema_compatible', 'verify_artifact', 'plan_update', 'apply_update',
    'SigningStatus', 'NotarizationStatus', 'SignatureInfo', 'signing_status', 'notarization_status',
    'signature_of', 'publish_label',
    'Instance', 'ControlServer', 'control_request', 'read_instance', 'InstanceLock',
    'AutostartStatus', 'autostart_status', 'enable_autostart', 'disable_autostart',
    'PlatformObserver', 'network_fingerprint', 'mark_jobs_suspended', 'close_job_sleeps',
    'journal', 'read_journal', 'read_preferences', 'interface_holder', 'published_url',
    'open_schedule_engine', 'wake_tick', 'run_startup_migration', 'DesktopHost', 'main',
]


# --------------------------------------------------------------------------
# platform facts
# --------------------------------------------------------------------------

def frozen():
    """True inside a PyInstaller bundle, where the package lives in a temp dir."""
    return bool(getattr(sys, 'frozen', False))


def macos_bundle(executable=None):
    """The ``.app`` directory containing the executable, or None off macOS bundles.

    The path inside a bundle is ``…/App.app/Contents/MacOS/App``, so the bundle
    is two levels above the executable's directory, not one.
    """
    path = Path(executable or sys.executable).resolve()
    binaries = path.parent
    if binaries.name != 'MacOS':
        return None
    contents = binaries.parent
    return contents.parent if contents.name == 'Contents' and contents.parent.name.endswith('.app') else None


def app_root(executable=None):
    """Directory that holds the running executable - usually not writable."""
    return Path(executable or sys.executable).resolve().parent


def portable_root(executable=None):
    """The unit a user moves to a USB stick: the ``.app`` bundle, else the program folder."""
    return macos_bundle(executable) or app_root(executable)


def resource_root():
    """Read-only root of packaged resources (UI, sources.json).

    PyInstaller unpacks bundled data into ``sys._MEIPASS``; a source checkout
    reads straight from the package.  Nothing here ever writes to this path.
    """
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        return Path(meipass)
    return PACKAGE


def resource_path(*parts):
    """Absolute path of one packaged resource; missing resources raise OSError."""
    return resource_root().joinpath(*parts)


def resolve_layout(environ=None, *, frozen_=None, executable=None, platform=None,
                   home=None, package=None):
    """Resolve data, cache and logs for this launch.

    A packaged portable launcher pins its profile before dispatch. For other
    launches and explicit layout calculations the order is:

    1. ``PROXY_WORKBENCH_DATA`` - an explicit path, per launch;
    2. ``PROXY_WORKBENCH_PORTABLE=1`` - portable for this launch only;
    3. a marker file next to the program - a durable portable decision;
    4. an installed build (frozen, or a folder that is not writable) - per-user;
    5. a source checkout - the ``data/`` folder the project has always used;
    6. anything else - per-user.

    Rule 5 keeps ``Start.bat``/``run.sh``/pipx behaviour identical to today.
    Rule 4 is the change F23 asks for: a frozen build no longer writes next to
    its executable, because that place is read-only on macOS and in Program
    Files.
    """
    if executable is None and (environ is None or environ is os.environ):
        if _portable_session is None and sys.platform == 'win32' and frozen():
            from .updates.portable_profile import prepare_windows
            result = prepare_windows(sys.argv[1:])
            if result is not None:
                raise SystemExit(result)
        if _portable_session is not None:
            return _portable_session
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    is_frozen = frozen() if frozen_ is None else bool(frozen_)
    home = Path(home) if home is not None else None
    package = Path(package) if package is not None else PACKAGE
    program = Path(executable) if executable is not None else Path(sys.executable)
    return desktop_profile.select_layout(environ, platform=platform, is_frozen=is_frozen,
                                         home=home, package=package, root=portable_root(program))


def activate_portable(layout):
    """Keep the CLI, host, GUI and subprocess defaults on one prepared profile."""
    global _portable_session
    if not layout.portable:
        raise LayoutError('A portable profile is required.')
    _portable_session = layout
    os.environ.update({DATA_ENV: str(layout.data), CACHE_ENV: str(layout.cache), LOGS_ENV: str(layout.logs)})


# --------------------------------------------------------------------------
# worker command and diagnostics
# --------------------------------------------------------------------------

def worker_command(*args, executable=None):
    """Command line that runs the CLI in a child process, frozen or not.

    Frozen, the executable is the program itself, so arguments must be CLI
    arguments - ``gui`` has already been consumed.  Not frozen, the module
    entry point is used so an editable checkout keeps working.
    """
    program = str(Path(executable) if executable is not None else sys.executable)
    if frozen():
        return [program, *args]
    return [program, '-u', '-m', 'proxy_workbench', *args]


def describe_environment(layout=None):
    """Everything a diagnostic bundle needs to explain where files went."""
    layout = layout or resolve_layout()
    return dict(layout=layout.as_dict(), frozen=frozen(), executable=str(Path(sys.executable).resolve()),
                resource_root=str(resource_root()), portable_root=str(layout.root if layout.portable else portable_root()),
                writable=is_writable_dir(layout.data), python=sys.version.split()[0])


def set_autostart(layout, enabled, **kwargs):
    """One entry point so a menu click and a future API cannot disagree."""
    if enabled:
        return enable_autostart(layout, **kwargs)
    return disable_autostart(layout, **kwargs)


def network_fingerprint():
    """A cheap identity of the current network path, with no dependencies.

    It is the addresses this machine holds, which change when the user moves
    between a home network, a phone hotspot and a VPN.  It is deliberately not
    a route table: parsing one is a portability bug waiting to happen, and the
    native observer reports the real path where one exists.
    """
    from proxy_workbench.base.local_network import route_addresses
    return route_addresses()


def published_url(layout):
    """Reuse a running GUI only while its lock and public launch identifier match."""
    return desktop_control.published_url(layout, interface_holder=interface_holder)


def unverified_gui():
    return tr('Proxy Workbench уже запущен, но не отвечает.\nПодождите минуту и откройте программу снова. '
              'Если не помогло, перезагрузите компьютер.',
              'Proxy Workbench is already running but does not answer.\nWait a minute and open it again. '
              'If that does not help, restart the computer.')


def forbidden_file(path):
    """A start with sudo or a copied folder leaves files of another owner. Nobody runs then, and waiting changes nothing."""
    return tr(f'Программа не может записывать в файл {path}.\nВозможно, его создал другой пользователь или запуск '
              f'с sudo. Верните себе доступ к папке {path.parent}. Другую папку для данных задаёт переменная {DATA_ENV}.',
              f'The application cannot write to the file {path}.\nAnother user or a start with sudo may have created it. '
              f'Give yourself access to the folder {path.parent}. The variable {DATA_ENV} sets another folder for the '
              f'data.')


# --------------------------------------------------------------------------
# the host: one process, one instance, one lifecycle
# --------------------------------------------------------------------------

#: What the menu may ask of the page "Internet". `pause` and `country` name their value after a colon.
INTERNET_ACTIONS = frozenset(('start', 'stop', 'other', 'back', 'pause', 'resume', 'later', 'later-off', 'country', 'countries', 'forget'))


def _proxy_allows_gateway(proxy):
    # Manager reports recovery while a journal remains, including after a
    # failed restore. A gateway error alone can outlive a *completed* session.
    return (proxy.get('state') == 'off'
            or (proxy.get('state') == 'error' and proxy.get('code') in ('gateway_unavailable', 'gateway_changed')))


class DesktopHost:
    """Everything that has to be true for the product to work as a desktop app.

    It holds no product state.  It reads what the interface publishes, asks the
    interface to act, and is answerable for the things only this process can
    know: that the data folder an earlier build left behind was moved, that the
    machine slept, and that a second launch must not become a second copy.
    """

    def __init__(self, layout, argv=(), *, platform=None, tray=True):
        self.layout = layout
        self.platform = sys.platform if platform is None else platform
        self.platform_options = None
        if self.platform in ('linux', 'win32') or any(
                item.split('=', 1)[0] in ('--tray-icon', '--platform-tray') for item in argv):
            from . import platform_tray
            self.platform_options, argv = platform_tray.options_from(argv, layout=layout)
        self.argv = [item for item in argv if item not in HOST_FLAGS]
        self.background = '--background' in argv
        self.tray_requested = bool(tray) and '--no-tray' not in argv
        self.started_at = time.time()
        self.token = secrets.token_hex(16)
        self.lock = InstanceLock(layout)
        self.server = None
        self.app = None
        self.instance = None
        self.previous = None
        self.control = None
        self.tray = None
        self.observer = None
        self.url = ''
        self.notice = None
        self.platform_state = dict(last_wake=None, last_sleep=None, slept_s=0.0,
                                   network=list(network_fingerprint()), network_changed_at=None,
                                   network_state='')
        self._quitting = False
        self._quit_lock = threading.Lock()
        self._open_on_ready = False
        self.quit_reason, self.updater = '', None
        self._handover_lease = None
        self._pending_adoption = None
        self.farewell = None                    # `removal.Farewell`: delete the data after the end
        self._spoken = {}
        language = read_preferences(layout).get('language')
        self.language = language if language in LANGUAGES else None
        self._network_reports = 0
        self._wake_lock = threading.Lock()
        self.tray_lock = threading.RLock()
        self._defer_gateway = False
        self._released = threading.Event()

    def gui_arguments(self):
        """A silent Windows/Linux login has no API or shared listener."""
        passed = list(self.argv)
        if not self.background:
            return passed
        if '--no-browser' not in passed:
            passed.insert(0, '--no-browser')
        if self.platform in ('win32', 'linux'):
            if '--no-api' not in passed:
                passed.append('--no-api')
            # Never derive LAN consent from a preference or an environment
            # variable. Explicit command-line LAN launches remain separate.
            if '--no-gateway' not in passed and '--lan' not in passed:
                auto = read_preferences(self.layout)['autostart']
                if (auto.get('enabled') is True and auto.get('gateway') is True
                        and auto.get('platform') == self.platform
                        and autostart_status(self.layout, platform=self.platform).enabled):
                    passed.extend(['--gateway-host', '127.0.0.1'])
                else:
                    self._defer_gateway = True
                    passed.append('--no-gateway')
        return passed

    # -- the instance ------------------------------------------------------

    def claim(self) -> bool:
        """Become the application, or report that one is already running."""
        if not self.lock.acquire():
            return False
        # Read before publishing: whatever is in the file now belongs to a
        # process that is gone, and may have left a menu bar item behind.
        self.previous = read_instance(self.layout)
        self.control = ControlServer(self.layout, self.handle, platform=self.platform, token=self.token)
        address = self.control.start()
        self.instance = self.lock.publish(Instance(
            pid=os.getpid(), control=address, token=self.token, url='',
            started_at=self.started_at, version=_product_version(), platform=self.platform))
        journal(self.layout, 'instance.claimed', pid=os.getpid(), control=address)
        return True

    def running_instance(self):
        return read_instance(self.layout)

    def forward(self) -> int:
        """A second launch reaches the first one and leaves immediately.

        It never becomes a second copy: the lock is held by a live process, and
        a process that exits right after forwarding cannot become an orphan.
        When the control channel is not answering, the page address the first
        instance published is still the honest answer - better than starting a
        rival that would fight over the same database.

        Returns -1 when the first one has closed meanwhile and this launch took
        its place: a person quits and opens the application again at once, or
        opens a newer version while the old one is still running.
        """
        from .updates import newer_copy
        if newer_copy.take_over(self):
            return -1
        deadline, closing = time.monotonic() + START_WAIT_S, False
        while True:
            running = self.running_instance()
            if running is not None:
                url = desktop_control.activate_instance(running, self.argv, background=self.background,
                                                        send=control_request)
                if isinstance(url, str):
                    address = f': {url}' if url else '.'
                    print(tr(f'Приложение уже запущено{address}',
                             f'The application is already running{address}'), flush=True)
                    journal(self.layout, 'instance.forwarded', pid=running.pid, url=url)
                    return 0
                closing = closing or url is False
            # The page of a closing copy still answers for a moment. Nobody should be sent there.
            url = '' if closing else published_url(self.layout)
            if url or self.lock.denied or time.monotonic() >= deadline:
                break
            time.sleep(.2)                  # A second click came while the first copy is starting or closing.
            if self.claim():
                return -1
        if not url:
            startup_help.tell(forbidden_file(self.lock.path) if self.lock.denied else unverified_gui(),
                              quiet=self.background)
            return 2
        if not self.background and '--no-browser' not in self.argv:
            self.open_interface(url)
        print(tr(f'Приложение уже запущено{": " + url if url else ""}; повторный запуск ничего не изменил.',
                 f'The application is already running{": " + url if url else ""}; this launch changed nothing.'),
              flush=True)
        journal(self.layout, 'instance.forwarded', pid=(running.pid if running else 0), url=url,
                control=False)
        return 0

    def defer_to_interface(self) -> int:
        """Stand down for an instance that was started before this host existed.

        A standalone GUI can hold this folder without the desktop control
        channel. Verify its launch identifier before opening the browser.
        """
        if not interface_holder(self.layout):
            return -1
        url = published_url(self.layout)
        if not url:
            startup_help.tell(unverified_gui(), quiet=self.background)
            return 2
        if not self.background and '--no-browser' not in self.argv:
            self.open_interface(url)
        print(tr(f'Приложение уже запущено{": " + url if url else ""} (эта копия закрыта, данные те же).',
                 f'The application is already running{": " + url if url else ""} '
                 f'(this copy closed itself, same data).'), flush=True)
        journal(self.layout, 'instance.deferred', url=url)
        return 0

    def release(self):
        if self._pending_adoption is not None:
            pending, self._pending_adoption = self._pending_adoption, None
            pending.reject('startup_aborted')
        if self.tray is not None:
            self.tray.stop()
        if self.observer is not None:
            self.observer.stop()
        if self.control is not None:
            self.control.stop()
        self.lock.release()
        journal(self.layout, 'instance.released', pid=os.getpid())
        self._released.set()

    def keep_updated(self):
        """The part that keeps this application up to date. It asks nothing before the page is up."""
        from .updates.self_update import SelfUpdate, connection_port
        self.updater = SelfUpdate(self.layout.data, self.layout.cache, port=lambda: connection_port(self.app),
                                  leave=lambda: self.quit(reason='update'))
        return self.updater

    # -- the interface -----------------------------------------------------

    @contextlib.contextmanager
    def gui_handle(self):
        """Run the interface and keep the handle its own ``main`` would hide.

        ``gui.main`` blocks and owns the shutdown of its listeners, which is
        exactly the behaviour that has to survive.  What it does not return is
        the server, and without the server this process cannot show a status,
        stop a run or shut down in bounded time.  One narrow substitution gets
        the handle without touching a line of the interface, and it is undone
        before the interface returns.
        """
        from proxy_workbench.web import app as gui
        original = gui.make_server

        def capture(data, port=0, **options):
            # A saved remote catalog can start a request as soon as the GUI is built.
            defer = getattr(self, 'updater', None) is not None
            if defer:
                options['defer_updates'] = True
                if getattr(self.updater, 'on_trial', False):
                    # A version that has just been installed proves itself with everything loaded, or the old one returns.
                    options['defer_start'] = False
            server = original(data, port, **options)
            try:
                server.app._speak = self.speak      # The page names its language with each request.
                self.adopt(server)
                if defer:
                    server.app.version_notice.start()
            except BaseException:
                server.server_close()
                server.app.close()
                raise
            return server

        gui.make_server = capture
        try:
            yield
        finally:
            gui.make_server = original

    def _enable_vpn_session(self):
        """Opt in for this Desktop process, without activating a listener or tunnel."""
        from proxy_workbench.network import trust_panel as network_trust_panel
        from proxy_workbench.vpn.preview import Preview
        observer, app = self.observer, self.app
        if observer is None or app is None or 'PROXY_WORKBENCH_VPN_PREVIEW' in os.environ:
            return False
        with observer._native_lock:
            if self._quitting or observer._native_sleeping or app.personal.closed:
                return False
            if app.vpn_preview is not None:
                return not app.vpn_preview.closed
            preview = Preview(app.personal)
            try:
                preview.delivery.set_network_state(
                    route_available=bool(self.platform_state['network']),
                    network_state=self.platform_state['network_state'] or None)
                # A session opt-in never starts an environment-configured network watcher.
                network_trust_panel.attach_session(app, preview)
            except Exception:
                preview.close()
                raise
            app.vpn_preview = preview
            return True

    def adopt(self, server):
        with self._quit_lock:
            self.server = server
            already_quitting = self._quitting
        if already_quitting:
            threading.Thread(target=_shutdown, args=(server,), name='desktop-shutdown', daemon=True).start()
        # start_platform precedes GUI startup. Apply the baseline and any
        # outstanding native sleep before accepting a subsequent wake.
        with self.observer._native_lock if self.observer is not None else contextlib.nullcontext():
            self.app = getattr(server, 'app', None)
            if (self.observer is not None and hasattr(self.app, '_vpn_session_lock')
                    and 'PROXY_WORKBENCH_VPN_PREVIEW' not in os.environ):
                self.app._vpn_session_start = self._enable_vpn_session
            if (self.observer is not None and hasattr(self.app, '_vpn_session_lock')
                    and self.platform == sys.platform and sys.platform in ('linux', 'win32', 'darwin')
                    and not self.layout.portable and 'PROXY_WORKBENCH_HOST_VPN' not in os.environ):
                from .tun_session import Session
                self.app._tun_session = Session(self)
            preview = getattr(self.app, 'vpn_preview', None)
            if self.observer is not None and preview is not None:
                preview.delivery.set_network_state(
                    route_available=bool(self.platform_state['network']),
                    network_state=self.platform_state['network_state'] or None)
            if self.observer is not None and self.observer._native_sleeping:
                from proxy_workbench.vpn import host_vpn_panel, wake as vpn_wake
                vpn_wake.interrupt(self.app, 'sleep')
                host_vpn_panel.power(self.app, 'sleep')
        if self.app is not None and self.platform in ('darwin', 'linux') and self.platform == sys.platform:
            offer(self.app, '_wireguard_port', self, _wireguard_panel)
            if self.platform == 'darwin' and os.getenv('PROXY_WORKBENCH_HOST_VPN') == '1':
                from proxy_workbench.vpn.macos.status_panel import Panel as MacTunPanel
                self.app._macos_tun_panel = MacTunPanel(self)
            if self.platform == 'darwin' and frozen() and macos_bundle() and not self.layout.portable:
                self.app.version_notice.catalog.bind_installer(self)
        if self.app is not None and self.platform in ('darwin', 'linux', 'win32') and self.platform == sys.platform:
            offer(self.app, '_node_port', self, _node_panel)
            offer(self.app, '_ssh_port', self, _ssh_panel)
            from proxy_workbench.delivery import handover as delivery_handover
            pending = None
            if self.layout is not None and os.path.lexists(self.layout.data / delivery_handover.TICKET_NAME):
                from .updates import handover as update_handover
                pending = update_handover.prepare_receive(self.layout.data, version=_product_version())
            if pending is not None:
                self._pending_adoption = pending
                self.app._unblock = update_handover.attach_panel(self, pending)
            else:
                offer(self.app, '_unblock', self, _unblock_panel)
        if self.app is not None and self.platform in ('win32', 'linux'):
            self.app._desktop_host = self
            if self.platform == 'linux' and sys.platform == 'linux' and os.getenv('PROXY_WORKBENCH_HOST_VPN') == '1':
                from proxy_workbench.vpn.linux.controls import Panel as LinuxTunPanel
                self.app._linux_tun_panel = LinuxTunPanel()
            if self.platform == 'win32' and sys.platform == 'win32' and os.getenv('PROXY_WORKBENCH_HOST_VPN') == '1':
                from proxy_workbench.vpn.windows.service import Panel as WindowsTunPanel
                self.app._windows_tun_panel = WindowsTunPanel()
            if self.platform == 'win32' and frozen() and not self.layout.portable:
                self.app.version_notice.catalog.bind_installer(self)
            if self._defer_gateway:
                # The login preference skips opening the listener. Unlike
                # explicit --no-gateway it permits a later manual local start.
                from proxy_workbench.gateway import server as gateway
                self.app.gateway_bind = dict(host='127.0.0.1', port=gateway.DEFAULT_PORT)
        if self.updater is not None and self.app is not None:
            self.app.version_notice.bind(self.updater)
        if getattr(self, '_pending_adoption', None) is not None:
            pending, self._pending_adoption = self._pending_adoption, None
            pending.confirm()
            journal(self.layout, 'update.handover.adopted', pid=pending.core_pid)
        url = f'http://127.0.0.1:{server.server_port}/'
        self.url = url
        from .link_handler import first_page
        server.first_page = first_page(url)
        if self.instance is not None:
            self.instance = self.lock.publish(Instance(
                pid=self.instance.pid, control=self.instance.control, token=self.token, url=url,
                started_at=self.started_at, tray_pid=(self.tray.process.pid if self.tray and self.tray.process else 0),
                version=self.instance.version, platform=self.platform))
        journal(self.layout, 'instance.address', url=url)
        if self._quitting:
            if os.name == 'posix' and signal.getsignal(signal.SIGTERM) not in (signal.SIG_DFL, signal.SIG_IGN):
                os.kill(os.getpid(), signal.SIGTERM)
        elif self._open_on_ready:
            self._open_on_ready = False
            self.open_interface(server.first_page)
        _refresh_tray(self)
        if getattr(self.app, 'start_deferred', False) is True:
            self.app.when_started = lambda: _refresh_tray(self)

    # -- status ------------------------------------------------------------

    def describe_run(self):
        """What the interface itself says is happening, read defensively.

        Every read here can fail - the folder may be mid-write, the database may
        be locked by a check, the secret store may be locked by the OS - and a
        background status line may never be the reason the background work
        stops.  So each source is isolated and a failure becomes a message.
        """
        state = {}
        if self.app is not None:
            try:
                state = self.app.state() or {}
            except Exception as exc:
                state = dict(error=f'{type(exc).__name__}: {exc}')
        progress = dict(state.get('progress') or {})
        job = dict(state.get('job') or {})
        export = dict(state.get('export') or {})
        if not progress and self.app is None:
            progress = _load_json(self.layout.data / 'gui-progress.json', {})
            job = _load_json(self.layout.data / 'gui-job.json', {})
        running = bool(state['running']) if 'running' in state else bool(progress.get('pid'))
        phase = str(progress.get('phase') or ('running' if running else 'idle'))
        if job.get('stopping'):
            phase = 'stopping'
        if not running and job.get('exit_code') not in (0, 130, None):
            phase = 'error'
        run = dict(running=running, phase=phase, job=job, progress=progress, export=export,
                   gateway=state.get('gateway'), error=state.get('error'))
        recovery = state.get('gateway_recovery') or {}
        run['gateway_failed'] = recovery.get('code') in ('failed', 'occupied', 'stalled')
        proxy = state.get('system_proxy')
        if isinstance(proxy, dict):
            # Keep system settings, paths and diagnostic text off the helper channel.
            run['proxy_allows_gateway'] = _proxy_allows_gateway(proxy)
            proxy_state = proxy.get('state')
            port = proxy.get('port')
            run['system_proxy'] = dict(
                state=proxy_state if proxy_state in ('off', 'starting', 'active', 'stopping', 'recovery') else 'error',
                port=port if type(port) is int and 1 <= port <= 65535 else None,
                personal=proxy.get('personal') is True)
        return run

    def describe_vault(self):
        """Can the secret store be read right now, and what does the user do?

        A locked keychain must never take the background down, so this only
        reports.  ``action`` is the text the secret layer itself carries: the
        fix is a user action, not a retry.
        """
        from proxy_workbench.base import secrets as secretstore
        try:
            vault = secretstore.open_vault('auto')
        except secretstore.SecretError as exc:
            return dict(state='unavailable', reason=exc.describe(), action=exc.action or '')
        except Exception as exc:
            return dict(state='unavailable', reason=f'{type(exc).__name__}: {exc}', action='')
        name = getattr(vault, 'name', 'unknown')
        if name == 'os-vault':
            try:
                refs = vault.refs()
            except secretstore.SecretError as exc:
                return dict(state='locked', reason=exc.describe(), action=exc.action or '')
            except Exception as exc:
                return dict(state='unavailable', reason=f'{type(exc).__name__}: {exc}', action='')
            return dict(state='ready', reason=tr('системное хранилище доступно',
                                                'the system secret store is available'),
                        references=len(refs))
        return dict(state='session', reason=tr('секреты только на время сеанса',
                                               'secrets live only for this session'),
                    references=len(getattr(vault, 'refs', lambda: [])() or []))

    def status(self):
        run = self.describe_run()
        export = run['export'] or {}
        available = int(export.get('available') or 0)
        total = int(export.get('rows_total') or 0)
        gateway = run.get('gateway') or {}
        lan = bool(gateway.get('lan') or getattr(getattr(self.app, 'gateway', None), 'lan', False))
        language = self.language or i18n.LANG
        say = words(language)
        headline = _headline(run, available, say)
        autostart = autostart_status(self.layout, platform=self.platform)
        result = dict(
            ok=True,
            badge=('LAN · ' if lan else '') + (str(available) if available else '—'),
            headline=headline,
            language=language,
            url=self.url,
            pid=os.getpid(),
            started_at=self.started_at,
            run=dict(running=run['running'], phase=run['phase'], job=run['job'],
                     progress=run['progress'], error=run.get('error')),
            pool=dict(available=available, total=total,
                      in_use=int(gateway.get('in_use') or 0),
                      expired=int(export.get('expired_count') or 0),
                      stale=bool(export.get('stale')), published=bool(export.get('published')),
                      state=export.get('state') or ('missing' if not export else 'ok')),
            gateway=dict(running=bool(gateway), lan=lan, address=gateway.get('address') or '',
                         in_use=int(gateway.get('in_use') or 0),
                         mobile_ready=bool(gateway.get('mobile_ready'))),
            vault=self.describe_vault(),
            platform=dict(self.platform_state),
            autostart=autostart.as_dict(),
            tray=(self.tray.status() if self.tray is not None
                  else dict(supported=False, running=False, reason=tr('меню-бар не запрошен',
                                                                      'the menu bar was not requested'))),
            migration=self.notice,
            layout=self.layout.as_dict(),
        )
        proxy = run.get('system_proxy')
        if self.platform in ('linux', 'win32'):
            failed = (run.get('error') or run['phase'] == 'error' or run.get('gateway_failed')
                      or (proxy or {}).get('state') in ('recovery', 'error'))
            result['indicator'] = ('error' if failed else 'checking' if run['running']
                                   else 'gateway' if gateway else 'idle')
            if run.get('gateway_failed'):
                result['headline'] = say('gatewayError')
            elif gateway and not failed and not run['running']:
                result['headline'] = say('gatewayOn') + ' · ' + headline
            bind = getattr(self.app, 'gateway_bind', None) or {}
            result['gateway']['controllable'] = bool(
                not self._quitting and not lan and not run.get('error')
                and bind.get('host') in ('127.0.0.1', '::1')
                and (proxy is None or run['proxy_allows_gateway']))
        if proxy:
            result['system_proxy'] = proxy
            if proxy['state'] != 'off':
                suffix = {'active': '', 'starting': '…', 'stopping': '…'}.get(proxy['state'], '!')
                result['badge'] = say('proxy') + suffix + ' · ' + result['badge']
        # Only the version number crosses the helper channel. Notes and
        # download links stay in the local GUI, which owns the check.
        notice = getattr(self.app, 'version_notice', None)
        if notice is not None and self.url:
            with contextlib.suppress(Exception):
                release = notice.status()
                local, own = release.get('catalog') or {}, release.get('own')
                if own:
                    result['available_version'] = own['version']
                    result['update_ready'] = own['phase'] == 'ready'
                elif local.get('available'):
                    result['available_version'] = local['version']
                elif release.get('available'):
                    result['available_version'] = release['version']
        opened = built(self.app, '_unblock')
        if opened is not None:
            with contextlib.suppress(Exception):
                result['open_internet'] = opened.brief()
        result['connection'] = connection_state(result.get('open_internet'))
        if result['connection']:
            result['tip'] = say({'on': 'tipOn', 'off': 'tipOff', 'lost': 'tipLost'}[result['connection']])
        if (opened := result.get('open_internet') or {}).get('phase') == 'paused':
            result['tip'] = say('tipPaused', time=clock((opened.get('pause') or {}).get('until')))
        if self.platform == 'darwin':
            opened = result.get('open_internet') or {}
            result['menu_busy'] = bool(run['running'] or opened.get('phase') not in (None, 'stopped')
                                       or (proxy or {}).get('state') in ('starting', 'active', 'stopping'))
        result['menu'] = tray_menu(result)
        return result

    def speak(self, tab, language):
        """The menu follows the language of the page, also after a restart.

        Only a change in one tab counts: two tabs may show two languages, and each asks every few seconds.
        """
        if language not in LANGUAGES or self._spoken.get(tab) == language:
            return
        if len(self._spoken) >= 64:
            self._spoken.clear()
        self._spoken[tab] = language
        if language != self.language:
            self.language = language
            with contextlib.suppress(OSError, DesktopError):
                update_preferences(self.layout, language=language)

    # -- actions the menu bar and a second launch can ask for ---------------

    def handle(self, request) -> dict:
        """One control request in, one answer out.  Never raises."""
        event = str(request.get('event') or '')
        if event:
            # A line the menu bar helper sent because the system told it
            # something: a lid closed, a machine woke, a network path changed.
            self.tray_event(event, request)
            return self.status()
        action = str(request.get('action') or 'status')
        if action == 'hello' and self.platform == 'darwin' and request.get('menu_bar') is True:
            return dict(self.status(), menu_bar=True)
        if action in ('status', 'hello'):
            return self.status()
        if action == 'activate':
            if self._quitting or getattr(seen(self.app, '_unblock'), 'closed', False):
                return dict(ok=False, error='closing')      # The new launch takes over, see `forward`.
            if request.get('open_browser', True):
                self.open_interface()
            return dict(self.status(), bye=False)
        if action == 'open-link':
            from . import link_handler              # Not with every start: most people never turn that on.
            return link_handler.received(self, request.get('link'), told=bool(self.url) or request.get('first') is not True)
        if action == 'version':
            if self.url and self.app is not None:
                self.open_interface(self.url + '?notice=version#help')
            return self.status()
        if action == 'project':
            opened = self.open_interface(PROJECT_URL)
            return dict(self.status(), ok=opened['opened'], **({} if opened['opened'] else {'error': opened['reason']}))
        if action == 'update':
            with contextlib.suppress(ValueError):       # The menu was out of date.
                self.updater.install()
            return self.status()
        if action in ('pause', 'stop'):
            outcome = self.pause_run()
            return dict(self.status(), **outcome)
        if action in ('resume', 'start'):
            outcome = self.resume_run()
            return dict(self.status(), **outcome)
        if action in ('gateway-pause', 'gateway-resume') and self.platform in ('linux', 'win32'):
            return self.gateway_action(action)
        if action == 'gateway-password':
            if self.app is None or self._quitting:
                return dict(ok=False, error=tr('Интерфейс ещё не запущен.', 'The interface is not up yet.'))
            try:
                self.app.new_gateway_password()
            except Exception as exc:
                return dict(ok=False, error=str(exc))
            journal(self.layout, 'gateway.password')
            return self.status()
        if action == 'system-proxy-stop':
            # A menu click can arrive after another client stopped the proxy.
            # Never turn a stale click into a recovery or forward caller options.
            if self._quitting or self.describe_run().get('system_proxy', {}).get('state') != 'active':
                return self.status()
            try:
                self.app.system_proxy_action({'action': 'stop'})
            except Exception:
                reply = self.status()
                reply['menu'].insert(1, dict(
                    label=tr('Не удалось отключить системный прокси. Откройте интерфейс.',
                             'Could not turn off the system proxy. Open the interface.'), enabled=False))
                return reply
            return self.status()
        if action.startswith('open-internet-'):
            return self.open_internet_action(action)
        if action == 'autostart':
            with self.tray_lock:
                if 'enabled' not in request:
                    wanted = not autostart_status(self.layout, platform=self.platform).enabled
                elif type(request['enabled']) is bool:
                    wanted = request['enabled']
                else:
                    return dict(ok=False, error='invalid autostart setting')
                outcome = self.set_autostart(wanted)
            return dict(self.status(), **outcome)
        if action == 'quit':
            self.quit(str(request.get('reason') or 'menu'))
            return dict(ok=True, url=self.url, bye=True)    # At once. The whole status would wait for what ends now.
        if action == 'state':
            return self.status()
        return dict(ok=False, error=f'unknown action: {action}')

    def open_internet_action(self, action):
        """Connect, stop, pause or change the server from the menu. The page opens when a click is not enough: it knows the
        reason, and it can ask.
        """
        name, _, value = action.removeprefix('open-internet-').partition(':')
        opened = getattr(self.app, '_unblock', None)
        state = opened.brief() if opened is not None and not self._quitting else None
        run, page = None, ''
        if state is None:
            return self.status() if name in INTERNET_ACTIONS else dict(ok=False, error=f'unknown action: {action}')
        pause = state.get('pause') or {}
        # Whatever does not fit the state came from a menu that was out of date.
        if name in ('start', 'stop'):
            on = name == 'start'
            run = (lambda: opened.switch(on)) if on == (state['phase'] == 'stopped') else None
        elif name == 'other':
            run = opened.other if state.get('other') and not state.get('moving') else None
        elif name == 'back':
            run = opened.back if state.get('previous') and not state.get('moving') else None
        elif name == 'pause' and value in ('5', '15', '60'):
            run, page = (lambda: opened.rest(int(value))) if pause.get('can') else None, f'?ob=pause-{value}'
        elif name == 'resume':
            run = (lambda: opened.rest(0)) if pause.get('kind') == 'pause' else None
        elif name == 'later':
            run = (lambda: opened.rest(60, later=True)) if pause.get('can') and not pause.get('kind') else None
        elif name == 'later-off':
            run = (lambda: opened.rest(0, later=True)) if pause.get('kind') == 'off' else None
        elif name == 'country' and (value == '' or re.fullmatch('[A-Z]{2}', value)):
            run, page = (lambda: opened.go(value)) if state.get('places') else None, '?ob=countries'
        elif name == 'countries':
            self.open_interface(self.url + '?ob=countries#unblock' if self.url else None)
        elif name == 'forget':
            run = (lambda: opened.service.act(dict(action='countries.forget'))) if (state.get('places') or {}).get('recent') else None
        elif name not in INTERNET_ACTIONS:
            return dict(ok=False, error=f'unknown action: {action}')
        if run is None:
            return self.status()
        if name == 'back':                      # The question to that server may take longer than a menu waits.
            threading.Thread(target=run, name='desktop-previous-server', daemon=True).start()
        elif not run()['ok'] and self.url:
            self.open_interface(self.url + page + '#unblock')
        return self.status()

    def reopened(self):
        """Somebody opened the running application once more: in the Dock, the Finder, Launchpad or Spotlight."""
        journal(self.layout, 'instance.reopened', quitting=self._quitting)
        if not self._quitting:
            if not self.url and (self.background or '--no-browser' in self.argv):
                self._open_on_ready = True
            return self.open_interface()        # Without an address the page is about to open by itself.
        if self.quit_reason not in ('menu', 'command', 'system') or not (bundle := macos_bundle()):
            return None                         # After an update the page returns, after a removal nothing should.
        # The system told a process that is about to end. A new one waits for that end, see `forward`.
        from .updates.self_install import clean_environment
        environment = clean_environment()
        if self.layout.mode != 'environment':   # `main` has set these for its own child processes.
            for name in (DATA_ENV, CACHE_ENV, LOGS_ENV):
                environment.pop(name, None)
        return subprocess.Popen(['/usr/bin/open', '-n', str(bundle)], stdin=subprocess.DEVNULL, env=environment,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    def quit_by_system(self):
        """Quit in the Dock, a logout or a restart. macOS waits for the end of this process."""
        self.quit('system')
        if (self.server is None and os.name == 'posix'
                and signal.getsignal(signal.SIGTERM) not in (signal.SIG_DFL, signal.SIG_IGN)):
            os.kill(os.getpid(), signal.SIGTERM)

    def gateway_action(self, action):
        """A stale click can never switch direction or restore a LAN listener."""
        app = self.app
        denied = dict(ok=False, error=tr('Откройте интерфейс и проверьте состояние шлюза.',
                                        'Open the interface and check the gateway status.'))
        if app is None or self._quitting:
            return denied
        try:
            with app.mutex:
                listener = getattr(app, 'gateway', None)
                bind = getattr(app, 'gateway_bind', None) or {}
                proxy = getattr(app, 'system_proxy', None)
                if (self._quitting or getattr(app, '_gateway_closing', False)
                        or getattr(listener, 'lan', False)
                        or bind.get('host') not in ('127.0.0.1', '::1')
                        or (proxy is not None and not _proxy_allows_gateway(proxy.status()))):
                    return denied
                if action == 'gateway-pause' and listener is not None:
                    app.stop_gateway()
                elif action == 'gateway-resume' and listener is None:
                    app.start_gateway()
                else:
                    return denied
        except Exception:
            return denied
        journal(self.layout, 'tray.gateway', action=action)
        return self.status()

    def open_interface(self, url=None):
        """Show the page.  This is not what starts or stops anything."""
        import webbrowser
        target = url or self.url
        if not target:
            return dict(opened=False, reason=tr('интерфейс ещё не запущен',
                                                'the interface is not up yet'))
        try:
            webbrowser.open(target)
        except Exception as exc:
            return dict(opened=False, reason=f'{type(exc).__name__}: {exc}')
        return dict(opened=True, url=target)

    def pause_run(self):
        """Stop the check that is running; the application stays up."""
        if self.app is None:
            return dict(paused=False, reason=tr('интерфейс ещё не запущен',
                                                'the interface is not up yet'))
        try:
            answer = self.app.stop()
        except Exception as exc:
            return dict(paused=False, reason=f'{type(exc).__name__}: {exc}')
        journal(self.layout, 'run.paused', stopping=bool(answer.get('stopping')))
        return dict(paused=bool(answer.get('stopping')), reason='')

    def resume_run(self):
        """Start a check with the settings the user last chose."""
        if self.app is None:
            return dict(resumed=False, reason=tr('интерфейс ещё не запущен',
                                                 'the interface is not up yet'))
        try:
            job = self.app.start({'action': 'run'})
        except Exception as exc:
            return dict(resumed=False, reason=f'{type(exc).__name__}: {exc}')
        journal(self.layout, 'run.resumed', job=job.get('id') if isinstance(job, dict) else None)
        return dict(resumed=True, reason='')

    def set_autostart(self, enabled):
        try:
            status = set_autostart(self.layout, enabled, platform=self.platform)
        except DesktopError as exc:
            return dict(autostart=None, reason=str(exc))
        except OSError as exc:
            return dict(autostart=None, reason=f'{type(exc).__name__}: {exc}')
        return dict(autostart=status.as_dict(), reason=status.reason)

    def quit(self, reason='menu'):
        """Say who is still connected, stop the listeners, let the interface return.

        The bounded shutdown of the API, the rotating proxy and the worker stays
        where it already is - inside the interface's own ``finally``.  All this
        has to do is count the clients that are about to lose their connection
        and ask the server to stop serving.
        """
        with self._quit_lock:
            if self._quitting:
                return False
            self._quitting, self.quit_reason = True, reason
        if (reason == 'update' and self.updater is not None and self.updater.keep_connection
                and self.updater.wanted()):
            session = getattr(getattr(getattr(built(self.app, '_unblock'), 'service', None),
                                      'connection', None), 'session', None)
            if session is not None:
                elig = session.handover_eligibility()
                if elig['supported']:
                    try:
                        self._handover_lease = session.prepare_handover()
                        self.updater.attach_handover(self._handover_lease)
                        journal(self.layout, 'update.handover.prepared', pid=self._handover_lease.core_pid)
                    except Exception:
                        self._handover_lease = None
                        journal(self.layout, 'update.handover.skipped', code='prepare_failed')
                else:
                    journal(self.layout, 'update.handover.skipped', code=elig['code'])
        if self.updater is not None:
            self.updater.close()
        clients = self.connected_clients()
        journal(self.layout, 'instance.quit', reason=reason, url=self.url, **clients)
        print(tr(f'Выход. Подключено клиентов: {clients["clients"]}. '
                 f'Останавливаю слушатели…',
                 f'Quit. Connected clients: {clients["clients"]}. Stopping the listeners…'),
              flush=True)
        if self.tray is not None:
            self.tray.stop()
        with self._quit_lock:
            server = self.server
        if server is None:
            return True
        threading.Thread(target=_shutdown, args=(server,), name='desktop-shutdown', daemon=True).start()
        return True

    def session_over(self, seconds):
        """Windows signs the person out or turns off: the ordinary exit, as far as it gets in this time."""
        threading.Thread(target=self.quit, args=('session',), name='desktop-session-over', daemon=True).start()
        self._released.wait(seconds)

    def connected_clients(self):
        """Who is talking to the application right now, before it goes away.

        A user who quits with a phone on the rotating proxy deserves to be told
        that the phone is about to be cut off.  Both numbers come from state the
        product already keeps, so nothing here can fail for a new reason.
        """
        gateway, in_use = None, 0
        try:
            run = self.describe_run()
            gateway = run.get('gateway') or None
            in_use = int((gateway or {}).get('in_use') or 0)
        except Exception as exc:
            gateway = {'error': f'{type(exc).__name__}: {exc}'}
        return dict(clients=in_use, gateway_running=bool(gateway),
                    gateway_address=(gateway or {}).get('address') or '',
                    workers=1 if (self.app is not None and self.app.running()) else 0)

    # -- sleep, wake, network ---------------------------------------------

    def start_platform(self):
        """Watch the machine and put the menu bar up."""
        self.observer = PlatformObserver(self.on_sleep, self.on_wake, self.on_network,
                                         platform=self.platform, initial_network=self.platform_state['network'])
        self.observer.start()
        if self.platform == sys.platform == 'win32':
            from proxy_workbench.network.session_end_windows import SESSION
            SESSION.watch(self.session_over)
        if self.platform == sys.platform == 'darwin' and frozen() and macos_bundle():
            from .macos_events import listen
            listen(dict(reopen=self.reopened, quit=self.quit_by_system))
            from .link_handler import renew
            renew(self.layout)
        if self.tray_requested:
            address = self.control.address if self.control else ''
            if self.platform in ('linux', 'win32'):
                self.sync_platform_tray()
            else:
                self.tray = Tray(self.layout, address, self.token, on_event=self.tray_event,
                                 on_spawn=self.tray_spawned, on_observing=self.observer.menu_observing)
                self.tray.reap(self.previous)
                self.tray.start()
        return self

    def sync_platform_tray(self):
        """Apply a saved tray preference without changing this launch's overrides."""
        from .platform_tray import PlatformTray, TrayOptions
        with self.tray_lock:
            options = self.platform_options
            if options is None or not self.tray_requested or self._quitting:
                return
            stored = read_preferences(self.layout).get('platform_tray')
            if options.source not in ('argv', 'env'):
                enabled = isinstance(stored, dict) and stored.get('enabled') is True
                options = TrayOptions(enabled, options.icon, options.disabled, 'preferences')
                self.platform_options = options
            if not options.wanted(self.platform):
                if self.tray is not None:
                    self.tray.stop()
                    self.tray = None
                return
            if self.tray is not None:
                state = self.tray.status()
                if state['running'] or state.get('starting'):
                    return
                self.tray.stop()
            self.tray = PlatformTray(self.layout, self.control.address if self.control else '',
                                     self.token, options=options, platform=self.platform,
                                     on_event=self.tray_event)
            self.tray.start()

    def tray_spawned(self, pid):
        """Publish the helper's pid, so a later launch can reap it if we die."""
        if self.instance is None:
            return
        self.instance = self.lock.publish(Instance(
            pid=self.instance.pid, control=self.instance.control, token=self.token,
            url=self.url, started_at=self.started_at, tray_pid=int(pid or 0),
            version=self.instance.version, platform=self.platform))
        journal(self.layout, 'tray.spawned', pid=pid)
    def tray_event(self, name, body):
        if self.observer is not None:
            if self.platform == 'darwin':
                # Only the three NWPath statuses belong to this helper. An
                # unknown report cannot offer another platform's access hint.
                body = body or {}
                if name == 'network' and body.get('status') not in ('satisfied', 'offline', 'requires_connection'):
                    body = {'status': 'network_unsettled'}
                # Serialize with route polling and session adoption. Refresh
                # routes under the sleep hold and on a positive NWPath.
                self.observer._platform_event(name, body)
            else:
                self.observer.native_event(name, body)

    def on_sleep(self, source='clock'):
        from proxy_workbench.vpn.wake import interrupt
        interrupt(self.app, 'sleep')
        from proxy_workbench.vpn import host_vpn_panel
        host_vpn_panel.power(self.app, 'sleep')
        with self._wake_lock:
            self.platform_state['last_sleep'] = time.time()
            marked = mark_jobs_suspended(self.layout)
        journal(self.layout, 'platform.sleep', source=source, jobs=len(marked['jobs']),
                errors=marked['errors'])
        return marked

    def on_wake(self, slept_s=0.0, source='clock'):
        """The resume, told to the two layers that have to hear about it."""
        from proxy_workbench.gateway.recovery import recover_current
        from proxy_workbench.vpn.wake import interrupt
        interrupt(self.app, 'wake')
        from proxy_workbench.vpn import host_vpn_panel
        host_vpn_panel.power(self.app, 'wake')
        with contextlib.suppress(Exception):
            from proxy_workbench.unblock.service import wake as unblock_wake
            unblock_wake.on_desktop_event(self.app, 'wake', source=source, slept_s=slept_s)
        listener = getattr(self.app, 'gateway', None)
        with self._wake_lock:
            self.platform_state['last_wake'] = time.time()
            self.platform_state['slept_s'] = round(
                float(self.platform_state.get('slept_s') or 0.0) + max(0.0, float(slept_s or 0.0)), 3)
            recover_current(self.app, listener, getattr(self.app, 'gateway_woke', None))
            jobs_report = close_job_sleeps(self.layout)
            tick_report = self.tick_after_wake()
        record = dict(source=source, slept_s=float(slept_s or 0.0), jobs=jobs_report,
                      schedules=tick_report, network_changed_at=self.platform_state.get('network_changed_at'))
        journal(self.layout, 'platform.wake', **record)
        return record

    def tick_after_wake(self):
        """Coalesce missed intervals and submit them through the same runner."""
        try:
            return self.schedule_tick(woke=True)
        except Exception as exc:
            return dict(error=f'{type(exc).__name__}: {exc}')

    def schedule_tick(self, *, woke=False):
        """Wake and headless timers share one durable dispatcher."""
        from proxy_workbench.proxies.jobs.schedule_runtime import runtime_for
        return runtime_for(self.layout.data).tick(woke=woke)

    def on_network(self, previous=None, current=None, status='', source='address'):
        """A new network path: measurements from the old one are not this one.

        Stored results remain unchanged. A result is a fact about
        the network that produced it, so the change is recorded next to the data
        and shown in the menu; rewriting the history here would destroy the very
        evidence that says which network a row came from.

        The first report a platform observer makes is its current state, not a
        change, so it is recorded and does not raise a "the network changed"
        alarm on every start.
        """
        from proxy_workbench.gateway.recovery import recover_current
        listener = getattr(self.app, 'gateway', None)
        initial = source == 'system' and self._network_reports == 0
        if source == 'system':
            self._network_reports += 1
        changed = current is not None and list(current) != list(self.platform_state.get('network') or [])
        if current is not None:
            self.platform_state['network'] = list(current)
        if status:
            self.platform_state['network_state'] = str(status)
        network_state = str(status) if status and source == 'system' else None
        if initial and network_state and not changed:
            preview = getattr(self.app, 'vpn_preview', None)
            if preview is not None:
                preview.delivery.set_network_state(network_state=network_state,
                                                   route_available=bool(current) if current is not None else None)
        if changed or source == 'path' or (not initial and status and source == 'system'):
            from proxy_workbench.vpn.wake import interrupt
            try:
                interrupt(self.app, 'network', network_state=network_state,
                          route_available=bool(current) if current is not None else None)
            finally:
                # An independent LAN grant still needs revocation on a failed stop.
                self.platform_state['network_changed_at'] = time.time()
                with contextlib.suppress(ValueError, OSError):
                    recover_current(self.app, listener, getattr(self.app, 'gateway_network_changed', None))
                with contextlib.suppress(Exception):
                    from proxy_workbench.unblock.service import wake as unblock_wake
                    unblock_wake.on_desktop_event(
                        self.app, 'network', status=status, source=source,
                        online=bool(current) if current is not None else None)
        # Store only cardinality. A route change must not copy local IPs into the journal.
        journal(self.layout, 'platform.network', source=source, status=status, initial=initial,
                previous_count=len(previous or ()), current_count=len(current or ()))
        return self.platform_state

    # -- startup -----------------------------------------------------------

    def announce_migration(self):
        """Move an old data folder once, and tell the user it happened."""
        try:
            report = run_startup_migration(self.layout, package=None)
        except Exception as exc:
            report = dict(applied=False, reason=f'{type(exc).__name__}: {exc}')
        if not report.get('applied'):
            return report
        self.notice = dict(at=time.time(), reason=report['reason'], moved=report['moved'])
        for item in report['moved']:
            print(tr(f'Данные перенесены из {item["source"]}: файлов {item["files"]}, '
                     f'резервная копия {item["backup"] or "не создана"}.',
                     f'Data moved from {item["source"]}: {item["files"]} files, '
                     f'backup {item["backup"] or "not created"}.'), flush=True)
        if report['moved'][0]['conflicts']:
            print(tr('Файлы, которые уже отличались в новой папке, оставлены как есть.',
                     'Files that already differed in the new folder were left alone.'), flush=True)
        return report


# The parts of the application that wait until its page is open, see `web.later`. A test replaces the class where it stands.

def _wireguard_panel(host):
    from proxy_workbench.vpn.wireguard.port_panel import Panel
    return Panel(host)


def _node_panel(host):
    from proxy_workbench.vpn.clients.node_port_panel import Panel
    return Panel(host)


def _ssh_panel(host):
    from proxy_workbench.vpn.ssh.port_panel import Panel
    return Panel(host)


def _unblock_panel(host):
    from proxy_workbench.unblock.service.service import Panel
    return Panel(host)


def _refresh_tray(host):
    if host.platform in ('linux', 'win32') and host.tray is not None:
        host.tray.request_refresh()


def _shutdown(server):
    """Ask an HTTP server to stop, from a thread that is not serving it."""
    with contextlib.suppress(Exception):
        server.shutdown()


def _product_version():
    try:
        from proxy_workbench.base.branding import PRODUCT_VERSION
        return PRODUCT_VERSION
    except ImportError:
        return ''
