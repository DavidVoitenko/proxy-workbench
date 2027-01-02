"""Opt-in system tray for Windows and Linux, driven by the DesktopHost protocol.

macOS keeps its own native menu bar helper (``desktop.Tray``); this module never
replaces it and refuses to run on ``darwin``.  On Windows and Linux the tray is
an in-process icon built with the optional ``pystray`` package, and its image is
decoded by the optional ``Pillow`` package from a file that already exists:
the operator's own icon (``--tray-icon PATH``) or the packaged
``tray/tray-icon.*`` resource.  No image is drawn here.

The tray holds no product knowledge.  It talks to the running instance over the
same authenticated control channel the macOS helper and a second launch use
(``desktop.ControlServer`` / ``desktop.control_request``): it asks for
``status`` and renders ``status['menu']`` (built by ``desktop.tray_menu``), and
every click sends the item's ``action`` (``activate``, ``pause``, ``resume``,
``autostart``, ``version``, ``quit``) and renders the answer.  When the channel
stops answering, the icon removes itself instead of outliving the application.

Nothing happens on import: ``pystray`` and ``Pillow`` are imported only when a
tray is actually started, and a missing backend, display or icon is reported as
a reason in ``status()`` - never as a tray that claims to be running.

Integration contract (``desktop.DesktopHost.start_platform``), see
``docs/program/platform-tray.md``::

    options, argv = platform_tray.options_from(argv, layout=layout)
    if options.wanted(platform):
        tray = platform_tray.PlatformTray(layout, control.address, token,
                                          options=options, on_event=tray_event,
                                          platform=platform)
        tray.start()

``PlatformTray`` exposes the same surface as ``desktop.Tray``: ``start()``,
``stop()``, ``status()``, ``reap(previous)``, ``event(name, body)`` and a
``process`` attribute (always ``None``: there is no helper process).
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
import os
from pathlib import Path
import sys
import threading
import time

from . import host as desktop
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.paths import PACKAGE

#: Command line flag that opts in to the Windows/Linux tray.
TRAY_FLAG = '--platform-tray'
#: Command line flag with the operator's own icon file.
ICON_FLAG = '--tray-icon'
#: Environment opt-in (``1``/``true``/``yes``/``on``) and icon path.
TRAY_ENV = 'PROXY_WORKBENCH_PLATFORM_TRAY'
ICON_ENV = 'PROXY_WORKBENCH_TRAY_ICON'
#: Key in ``desktop-preferences.json``: ``{"enabled": bool, "icon": str|None}``.
#: A login item started with ``--background`` reads it, so the tray comes up at
#: login without changing the login item itself.
PREFERENCE_KEY = 'platform_tray'
SUPPORTED_PLATFORMS = ('win32', 'linux')
#: Packaged resources looked up via ``desktop.resource_path('tray', name)``.
PACKAGED_ICONS = ('tray-icon.png', 'tray-icon.ico')
#: The same resource beside the modules, where wheels and frozen programs keep it.
PACKAGE_ICON = PACKAGE / 'tray' / 'tray-icon.png'
ICON_SIZE = 64
#: NOTIFYICONDATAW.szTip holds 128 UTF-16 code units, including the terminator.
TITLE_MAX = 127
POLL_S = desktop.PLATFORM_POLL_S
BUSY_POLL_S = 1.0
#: Consecutive unanswered status requests after which the instance is gone.
LOST_AFTER = 3
READY_TIMEOUT_S = 15.0

__all__ = [
    'TRAY_FLAG', 'ICON_FLAG', 'TRAY_ENV', 'ICON_ENV', 'PREFERENCE_KEY',
    'TrayUnavailable', 'TrayOptions', 'options_from', 'remember',
    'resolve_icon', 'normalize_menu', 'tray_title', 'PystrayBackend', 'PlatformTray',
]

_TRUE = ('1', 'true', 'yes', 'on')


class TrayUnavailable(Exception):
    """The tray cannot be shown here; the message says why and what to do."""


# -- options --------------------------------------------------------------

@dataclass(frozen=True)
class TrayOptions:
    """Whether the operator asked for the tray, and with which icon."""

    requested: bool = False
    icon: Path | None = None
    disabled: bool = False
    source: str = ''

    def wanted(self, platform=None):
        platform = sys.platform if platform is None else platform
        return self.requested and not self.disabled and platform in SUPPORTED_PLATFORMS


def options_from(argv=(), environ=None, *, layout=None):
    """Read the opt-in and return ``(TrayOptions, argv without the tray flags)``.

    Precedence: command line, then environment, then the stored preference.
    ``--no-tray`` (a ``desktop.HOST_FLAGS`` flag) always wins and is left in the
    returned argv for the host to consume.
    """
    environ = os.environ if environ is None else environ
    rest, requested, icon, source = [], False, None, ''
    items = list(argv)
    index = 0
    while index < len(items):
        item = items[index]
        if item == TRAY_FLAG:
            requested, source = True, 'argv'
        elif item == ICON_FLAG:
            if index + 1 >= len(items):
                raise ValueError(f'{ICON_FLAG} needs a file path')
            icon = items[index + 1]
            index += 1
        elif item.startswith(ICON_FLAG + '='):
            icon = item.split('=', 1)[1]
        else:
            rest.append(item)
        index += 1
    if not requested and str(environ.get(TRAY_ENV) or '').strip().lower() in _TRUE:
        requested, source = True, 'env'
    if icon is None and environ.get(ICON_ENV):
        icon = environ.get(ICON_ENV)
    if layout is not None:
        stored = desktop.read_preferences(layout).get(PREFERENCE_KEY)
        stored = stored if isinstance(stored, dict) else {}
        if not requested and stored.get('enabled') is True:
            requested, source = True, 'preferences'
        if icon is None and isinstance(stored.get('icon'), str) and stored['icon']:
            icon = stored['icon']
    return (TrayOptions(requested=requested,
                        icon=Path(icon).expanduser() if icon else None,
                        disabled='--no-tray' in rest, source=source),
            rest)


def remember(layout, enabled, icon=None):
    """Store the opt-in in this installation's data folder (not the OS).

    A login item for this data folder sees the same preference. Changing
    the tray alone never changes the login item.
    """
    entry = dict(enabled=bool(enabled), icon=str(Path(icon).expanduser()) if icon else None,
                 changed_at=time.time())
    desktop.update_preferences(layout, **{PREFERENCE_KEY: entry})
    desktop.journal(layout, 'platform_tray.preference', enabled=entry['enabled'],
                    icon=entry['icon'])
    return entry


def resolve_icon(explicit=None):
    """The icon file to decode, or ``TrayUnavailable`` saying how to supply one."""
    if explicit is not None:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise TrayUnavailable(tr(f'файл значка не найден: {path}',
                                     f'the tray icon file does not exist: {path}'))
        return path
    candidates = []
    for name in PACKAGED_ICONS:
        try:
            candidates.append(desktop.resource_path('tray', name))
        except OSError:
            continue
    candidates.append(PACKAGE_ICON)
    for path in candidates:
        if path.is_file():
            return path
    raise TrayUnavailable(tr(f'в этой сборке нет значка для трея; укажите свой файл: '
                             f'{ICON_FLAG} PATH или {ICON_ENV}=PATH',
                             f'this build has no tray icon; give your own file with '
                             f'{ICON_FLAG} PATH or {ICON_ENV}=PATH'))


# -- what the host says, as the tray shows it ------------------------------

def normalize_menu(menu):
    """``desktop.tray_menu`` items, checked and reduced to what a tray can draw.

    Unknown keys are dropped; an item without a label is dropped; separators at
    the edges and repeated separators are dropped.  The ``activate`` item is the
    default (a left click on Windows opens the interface).
    """
    result = []
    for raw in menu or ():
        if not isinstance(raw, dict):
            continue
        if raw.get('separator'):
            if result and not result[-1]['separator']:
                result.append(dict(separator=True, label='', action='', enabled=False,
                                   checked=None, default=False))
            continue
        label = str(raw.get('label') or '').strip()
        if not label:
            continue
        action = str(raw.get('action') or '')
        checked = raw.get('checked')
        below = normalize_menu(raw['items']) if isinstance(raw.get('items'), (list, tuple)) else []
        result.append(dict(separator=False, label=label, action='' if below else action,
                           enabled=bool(raw.get('enabled', True)) and bool(below or action),
                           checked=bool(checked) if checked is not None and not below else None,
                           default=action == 'activate', **(dict(items=below) if below else {})))
    # Informational lines carry no action, so they are shown disabled, the way
    # the macOS helper renders them.
    while result and result[-1]['separator']:
        result.pop()
    return result


def tray_title(status):
    """Tooltip: product, headline and the pool badge, within the Windows limit."""
    status = status if isinstance(status, dict) else {}
    parts = ['Proxy Workbench']
    if tip := str(status.get('tip') or '').strip():
        parts[0] += ': ' + tip
    headline = str(status.get('headline') or '').strip()
    badge = str(status.get('badge') or '').strip()
    if headline:
        parts.append(headline)
    if badge and badge != '—':
        parts.append(f'[{badge}]')
    text = ' — '.join(parts[:2]) + (f' {parts[2]}' if len(parts) > 2 else '')
    encoded = text.encode('utf-16-le', errors='replace')
    if len(encoded) <= TITLE_MAX * 2:
        return encoded.decode('utf-16-le')
    # A non-BMP character can straddle the truncation boundary.
    return encoded[:(TITLE_MAX - 1) * 2].decode('utf-16-le', errors='ignore') + '…'


def _marked(image, state):
    """The same picture with a sign in the corner: a full dot when connected, a ring with a gap when that is lost.

    The shape says it and not only the colour, which some people do not see.
    """
    from PIL import Image, ImageDraw
    side, scale = image.size[0], 4
    large = image.resize((side * scale, side * scale))
    draw, end = ImageDraw.Draw(large), side * scale - 1
    size = round(end * .5)
    box = (end - size, end - size, end, end)
    draw.ellipse(box, fill='#0b1220')
    edge = round(size * .16)
    inner = tuple(value + shift for value, shift in zip(box, (edge, edge, -edge, -edge)))
    if state == 'online':
        draw.ellipse(inner, fill='#ffffff')
    else:
        draw.arc(inner, 80, 370, fill='#fbbf24', width=round(size * .14))
    return large.resize((side, side), Image.LANCZOS)


# -- backend --------------------------------------------------------------

class PystrayBackend:
    """``pystray`` + ``Pillow``.  Imported lazily; every failure is a reason.

    A backend has four calls: ``probe()`` returns ``''`` or why it cannot work,
    ``load_icon(path)`` returns a decoded image, ``run(image, title, items,
    dispatch, ready)`` blocks in the tray thread until ``stop()``, and
    ``update(title, items)`` redraws.  Tests substitute a fake with the same
    four calls.
    """

    name = 'pystray'

    def __init__(self, platform=None, environ=None):
        self.platform = sys.platform if platform is None else platform
        self.environ = os.environ if environ is None else environ
        self._pystray = None
        self._icon = None
        self.registered = None  # Set by the Windows shell or native Wayland watcher.
        self._windows = None
        self._stopping = threading.Event()
        self._images = {}
        self._indicator = 'idle'
        self._items = []
        self._dispatch = None
        self._on_registration = None
        self._lock = threading.Lock()

    def _import_pystray(self):
        try:
            import pystray
        except ValueError as exc:
            # pystray 0.19.5 only falls back on ImportError. PyGObject raises
            # ValueError on a GTK desktop without the AppIndicator typelib.
            if (self.platform != 'linux' or 'PYSTRAY_BACKEND' in os.environ
                    or str(exc) != 'Namespace AyatanaAppIndicator3 not available'):
                raise
            os.environ['PYSTRAY_BACKEND'] = 'gtk'
            try:
                import pystray
            finally:
                os.environ.pop('PYSTRAY_BACKEND', None)
        return pystray

    def probe(self):
        if self.platform not in SUPPORTED_PLATFORMS:
            return tr('системный трей этого модуля работает только в Windows и Linux',
                      'this tray works on Windows and Linux only')
        if self.platform == 'linux' and not (self.environ.get('DISPLAY')
                                             or self.environ.get('WAYLAND_DISPLAY')):
            # Importing pystray without a display fails inside Xlib; say it plainly.
            return tr('нет графического сеанса (DISPLAY/WAYLAND_DISPLAY не заданы)',
                      'there is no graphical session (DISPLAY/WAYLAND_DISPLAY are not set)')
        try:
            pystray = self._import_pystray()
        except Exception as exc:  # ImportError, or a backend failing to load
            return tr(f'необязательный пакет pystray недоступен: {type(exc).__name__}: {exc}',
                      f'the optional pystray package is unavailable: {type(exc).__name__}: {exc}')
        if not getattr(pystray.Icon, 'HAS_MENU', True):
            return tr('бэкенд pystray этой системы не умеет меню (нужен AppIndicator или GTK)',
                      "this system's pystray backend has no menu (AppIndicator or GTK is needed)")
        if (self.platform == 'linux' and self.environ.get('WAYLAND_DISPLAY')
                and pystray.Icon.__module__ in ('pystray._gtk', 'pystray._appindicator')):
            # DISPLAY may also be set for XWayland. Check GTK's actual display.
            from gi.repository import Gdk
            display = Gdk.Display.get_default()
            if display is None:
                return tr('GTK не удалось открыть дисплей', 'GTK could not open a display')
            if display.__gtype__.name == 'GdkWaylandDisplay':
                if pystray.Icon.__module__ == 'pystray._gtk':
                    return tr('для Wayland нужен AppIndicator и панель с поддержкой StatusNotifier',
                              'Wayland needs AppIndicator and a panel with StatusNotifier support')
                self.registered = False
        self._pystray = pystray
        return ''

    def load_icon(self, path):
        try:
            from PIL import Image
        except Exception as exc:
            raise TrayUnavailable(tr(f'необязательный пакет Pillow недоступен: {exc}',
                                     f'the optional Pillow package is unavailable: {exc}')) from exc
        try:
            with Image.open(path) as source:
                source.load()
                image = source.convert('RGBA')
        except Exception as exc:
            raise TrayUnavailable(tr(f'файл значка не читается: {path}: {exc}',
                                     f'the tray icon cannot be decoded: {path}: {exc}')) from exc
        width, height = image.size
        if width != height:
            side = min(width, height)
            left, top = (width - side) // 2, (height - side) // 2
            image = image.crop((left, top, left + side, top + side))
        if image.size[0] > ICON_SIZE:
            image = image.resize((ICON_SIZE, ICON_SIZE))
        self._images = {'idle': image}
        return image

    def set_indicator(self, state):
        """Apply the interface's status tint to the existing icon in memory."""
        if state == self._indicator or not self._images:
            return
        if state in ('online', 'lost') and state not in self._images:
            self._images[state] = _marked(self._images['idle'], state)
        elif state not in self._images:
            from PIL import ImageOps
            tones = {'gateway': '#10b981', 'checking': '#f59e0b', 'error': '#f43f5e'}
            base = self._images['idle']
            tinted = ImageOps.colorize(base.convert('L'), '#111827', '#ffffff',
                                       mid=tones[state], midpoint=100)
            tinted.putalpha(base.getchannel('A'))
            self._images[state] = tinted
        if self._icon is not None:
            self._icon.icon = self._images[state]
        self._indicator = state

    def _callback(self, action):
        # pystray validates the callback's positional argument count.
        def clicked(icon, item):
            self._dispatch(action)
        return clicked

    def _menu_items(self):
        with self._lock:
            items = list(self._items)
        return self._built(items)

    def _built(self, items):
        pystray, built = self._pystray, []
        for item in items:
            if item['separator']:
                built.append(pystray.Menu.SEPARATOR)
                continue
            if item.get('items'):
                built.append(pystray.MenuItem(item['label'], pystray.Menu(*self._built(item['items'])), enabled=item['enabled']))
                continue
            action = item['action']
            checked = item['checked']
            built.append(pystray.MenuItem(
                item['label'],
                self._callback(action) if action else None,
                enabled=item['enabled'],
                checked=(lambda menu_item, value=checked: value) if checked is not None else None,
                default=item['default']))
        return built

    def run(self, image, title, items, dispatch, ready):
        if self._pystray is None:
            raise TrayUnavailable(self.probe() or 'pystray was not probed')
        pystray = self._pystray
        self._dispatch = dispatch
        with self._lock:
            self._items = list(items)
        icon = pystray.Icon('proxy-workbench', self._images.get(self._indicator, image), title,
                            menu=pystray.Menu(self._menu_items))
        self._icon = icon

        report = dict(status_item=True, backend=self.name,
                      backend_module=type(icon).__module__, items=len(items))
        announced = False

        def connection_changed(connected):
            nonlocal announced
            previous = self.registered
            self.registered = bool(connected)
            if connected and not announced and not self._stopping.is_set():
                announced = True
                ready(report)
            callback = self._on_registration
            if callback is not None and previous != self.registered:
                callback(self.registered)

        if self.platform == 'win32' and type(icon).__module__ == 'pystray._win32':
            from .tray_windows import WindowsRegistration
            self.registered = False
            self._windows = WindowsRegistration(icon)
        elif self.registered is not None:
            # Wayland visibility is asynchronous. Wait for the watcher.
            icon._appindicator.connect('connection-changed',
                                       lambda indicator, connected: connection_changed(connected))

        def setup(created):
            if self._stopping.is_set():
                created.stop()
                return
            created.visible = True
            if self._windows is not None:
                self._windows.observe(connection_changed)
            elif self.registered is None:
                ready(report)

        try:
            icon.run(setup=setup)
        finally:
            if self._windows is not None:
                self._windows.close()

    def update(self, title, items):
        with self._lock:
            self._items = list(items)
        icon = self._icon
        if icon is None:
            return
        icon.title = title
        icon.update_menu()

    def check_registration(self):
        if self._windows is not None:
            self._windows.check_registration()

    def stop(self):
        self._stopping.set()
        if self._windows is not None:
            self._windows.close()
        icon = self._icon
        if icon is not None:
            icon.stop()


# -- the tray -------------------------------------------------------------

class PlatformTray:
    """The Windows/Linux tray icon, with the surface of ``desktop.Tray``."""

    def __init__(self, layout, address, token, *, options=None, on_event=None, on_spawn=None,
                 platform=None, backend=None, poll_s=POLL_S, ready_timeout=READY_TIMEOUT_S,
                 request=None):
        self.layout = layout
        self.address = address
        self.token = token
        self.options = options or TrayOptions(requested=True)
        self.on_event = on_event
        self.on_spawn = on_spawn  # kept for desktop.Tray parity; no process is spawned
        self.platform = sys.platform if platform is None else platform
        self.backend = backend if backend is not None else PystrayBackend(self.platform)
        self.poll_s = float(poll_s)
        self.ready_timeout = float(ready_timeout)
        self._request = request or desktop.control_request
        self.process = None
        self.path = None
        self.reason = ''
        self.ready = {}
        self.started_at = None
        self.last_status = {}
        self.last_reply = {}
        self.items = []
        self.title = ''
        self.indicator = 'idle'
        self._running = False
        self._usable = False
        self._stopped = threading.Event()
        self._ready = threading.Event()
        self._settled = threading.Event()
        self._wake_poll = threading.Event()
        self._shown = ('', [], 'idle')
        self._lock = threading.Lock()
        self._window_lock = threading.Lock()
        self._status_window = None
        self._window_shown = None
        self._window_error = ''
        self._timed_out = False
        self._thread = None
        self._poller = None
        self._failures = 0
        self.issue = ''

    # -- channel ---------------------------------------------------------

    def ask(self, action, **fields):
        """One request to the running instance; failure is a dict, not an exception."""
        if not self.address:
            return dict(ok=False, error=tr('нет адреса канала управления',
                                           'there is no control channel address'))
        answer = self._request(self.address, self.token, dict(action=action, **fields))
        return answer if isinstance(answer, dict) else dict(ok=False, error='no answer')

    def _render(self, status, notice=''):
        """Status (``DesktopHost.status()``) to title and menu."""
        items = normalize_menu(status.get('menu'))
        if notice:
            items.insert(1 if items else 0, dict(separator=False, label=notice, action='',
                                                 enabled=False, checked=None, default=False))
        return tray_title(status), items

    def refresh(self, reply=None, notice=''):
        """Redraw from ``reply`` or a fresh ``status``; count lost answers."""
        status = reply if reply is not None else self.ask('status')
        if not status.get('ok', False) or not isinstance(status.get('menu'), list):
            self._failures += 1
            with self._lock:
                self.reason = str(status.get('error') or tr('экземпляр не ответил',
                                                            'the instance did not answer'))
            if self._failures >= LOST_AFTER:
                desktop.journal(self.layout, 'platform_tray.lost', error=self.reason)
                self.stop()
            return False
        self._failures = 0
        title, items = self._render(status, notice)
        indicator = status.get('indicator')
        if indicator not in ('gateway', 'checking', 'error'):
            indicator = 'idle'
        # The connection comes before the work on lists. An icon of the operator's own says nothing about it.
        if self.options.icon is None:
            indicator = {'on': 'online', 'lost': 'lost'}.get(status.get('connection'), indicator)
        with self._lock:
            self.last_status = status
            self.reason = ''
            changed = (title, items, indicator) != (self.title, self.items, self.indicator)
            self.title, self.items, self.indicator = title, items, indicator
        fallback_active = self._should_show_status_window()
        if changed and (self._ready.is_set() or fallback_active) and not self._stopped.is_set():
            try:
                if hasattr(self.backend, 'set_indicator'):
                    self.backend.set_indicator(indicator)
                self.backend.update(title, items)
            except Exception as exc:
                with self._lock:
                    self.reason = f'{type(exc).__name__}: {exc}'
        if (fallback_active or self._has_status_window()) and not self._stopped.is_set():
            self._sync_status_window()
        return True

    def dispatch(self, action):
        """A click: send the action off the UI thread, then show the answer."""
        thread = threading.Thread(target=self.perform, args=(action,),
                                  name=f'platform-tray-{action}', daemon=True)
        thread.start()
        return thread

    def perform(self, action):
        reply = self.ask(action)
        with self._lock:
            self.last_reply = reply
        desktop.journal(self.layout, 'platform_tray.action', action=action,
                        ok=bool(reply.get('ok')), error=reply.get('error'))
        if reply.get('bye'):
            self.stop()
            return reply
        notice = _failure_notice(action, reply)
        self.refresh(reply if reply.get('ok') else None, notice=notice)
        return reply

    # -- lifecycle -------------------------------------------------------

    def start(self, *, wait_s=0.0):
        """Bring the icon up in the background, or record why it cannot be.

        Like ``desktop.Tray.start`` this does not make the interface wait:
        importing the backend, decoding the icon and drawing it all happen in
        the tray thread.  ``wait_s`` lets a caller (or a test) block until the
        tray is up or has said why it is not.
        """
        if not self.options.wanted(self.platform):
            self.reason = (tr('трей отключён (--no-tray)', 'the tray is disabled (--no-tray)')
                           if self.options.disabled else
                           tr('системный трей Windows/Linux не включён или эта платформа не поддерживается',
                              'the Windows/Linux tray is not enabled or this platform is not supported'))
            return self.status()
        if self._thread is not None or self._stopped.is_set():
            return self.status()
        self._running = True
        self._thread = threading.Thread(target=self._bring_up, name='desktop-platform-tray',
                                        daemon=True)
        self._thread.start()
        if wait_s:
            self._settled.wait(timeout=wait_s)
        return self.status()

    def _bring_up(self):
        try:
            try:
                self.issue = 'backend'
                reason = self.backend.probe()
                if reason:
                    raise TrayUnavailable(reason)
                self.issue = 'icon'
                self.path = resolve_icon(self.options.icon)
                image = self.backend.load_icon(self.path)
                self.issue = ''
            except TrayUnavailable as exc:
                self.path = None
                with self._lock:
                    self.reason = str(exc)
                desktop.journal(self.layout, 'platform_tray.unavailable', reason=self.reason)
                return
            if not self.refresh():
                # The instance is not answering yet: show the icon with the one
                # action that is always honest, and let the poller fill it in.
                with self._lock:
                    self.title = 'Proxy Workbench'
                    self.items = normalize_menu([dict(label=self.reason, enabled=False),
                                                 dict(separator=True),
                                                 dict(label=tr('Выход', 'Quit'), action='quit')])
            with self._lock:
                self._usable = True
                self.started_at = time.time()
                self._shown = (self.title, list(self.items), self.indicator)
            self._poller = threading.Thread(target=self._poll, name='desktop-platform-tray-poll',
                                            daemon=True)
            self._poller.start()
            if self._stopped.is_set():
                return
            if hasattr(self.backend, 'set_indicator'):
                self.backend.set_indicator(self._shown[2])
            if isinstance(self.backend, PystrayBackend):
                self.backend._on_registration = self._on_registration_change
            self.backend.run(image, self._shown[0], list(self._shown[1]), self.dispatch,
                             self._on_ready)
        except Exception as exc:
            with self._lock:
                self.reason = tr(f'трей завершился с ошибкой: {type(exc).__name__}: {exc}',
                                 f'the tray failed: {type(exc).__name__}: {exc}')
            desktop.journal(self.layout, 'platform_tray.failed', reason=self.reason)
        finally:
            if (isinstance(self.backend, PystrayBackend)
                    and self.backend._on_registration == self._on_registration_change):
                self.backend._on_registration = None
            self._running = False
            self._stopped.set()
            self._wake_poll.set()
            self._settled.set()
            self._close_status_window()

    def _on_ready(self, report):
        with self._lock:
            self.ready = dict(report or {})
            current = (self.title, list(self.items), self.indicator)
            stale = current != self._shown
        self._ready.set()
        self._settled.set()
        if self._stopped.is_set():
            # A quit arrived while the icon was being created.
            with contextlib.suppress(Exception):
                self.backend.stop()
            return
        desktop.journal(self.layout, 'tray.ready', platform=self.platform,
                        **{k: v for k, v in self.ready.items() if k != 'frame'})
        if stale:
            # A refresh landed between handing the menu over and the icon
            # appearing; it was not drawn, so draw it now.
            with contextlib.suppress(Exception):
                if hasattr(self.backend, 'set_indicator'):
                    self.backend.set_indicator(current[2])
                self.backend.update(*current[:2])

    def request_refresh(self):
        # The GUI can become available during the first status request or
        # before the backend confirms the icon. Keep the wakeup in either case.
        self._wake_poll.set()

    def _should_show_status_window(self):
        return (self._running
                and not self._stopped.is_set()
                and self.platform == 'win32'
                and isinstance(self.backend, PystrayBackend)
                and getattr(self.backend, '_windows', None) is not None
                and getattr(self.backend, 'registered', None) is False
                and (self._settled.is_set() or self._timed_out))

    def _has_status_window(self):
        with self._lock:
            return self._status_window is not None

    def _on_registration_change(self, connected):
        if self.platform == 'win32' and self._settled.is_set() and (not connected or self._timed_out or self._has_status_window()):
            self._wake_poll.set()

    def _close_status_window(self):
        with self._lock:
            window = self._status_window
            self._status_window = None
            self._window_shown = None
            self._window_error = ''
        if window is not None:
            with contextlib.suppress(Exception):
                window.close()

    def _record_window_error(self, exc):
        error = f'{type(exc).__name__}: {exc}'
        with self._lock:
            if self._window_error == error:
                return
            self._window_error = error
        desktop.journal(self.layout, 'platform_tray.fallback_failed', error=error)

    def _sync_status_window(self):
        if not self._should_show_status_window():
            self._close_status_window()
            return
        with self._window_lock:
            if not self._should_show_status_window():
                self._close_status_window()
                return
            with self._lock:
                window = self._status_window
                shown = self._window_shown
                current = (self.title, [dict(item) for item in self.items])
            if window is None:
                try:
                    from .windows_status_window import StatusWindow
                    window = StatusWindow(self.dispatch)
                except Exception as exc:
                    self._record_window_error(exc)
                    return
                with self._lock:
                    if not self._should_show_status_window():
                        close_now = True
                    else:
                        self._status_window = window
                        self._window_shown = None
                        shown = None
                        close_now = False
                if close_now:
                    with contextlib.suppress(Exception):
                        window.close()
                    return
            if shown != current:
                with self._lock:
                    active = (self._status_window is window
                              and self._should_show_status_window())
                if not active:
                    if not self._should_show_status_window():
                        self._close_status_window()
                    return
                try:
                    window.update(current[0], current[1])
                except Exception as exc:
                    self._record_window_error(exc)
                else:
                    with self._lock:
                        if self._status_window is window:
                            self._window_shown = current
                            self._window_error = ''

    def _changing(self):
        """Whether the connection is on its way. Nobody should open a menu that still says "connecting" then."""
        with self._lock:
            state = self.last_status.get('open_internet') or {}
        return state.get('phase') in ('starting', 'checking') or bool(state.get('stopping') or state.get('moving'))

    def _poll(self):
        try:
            if not self._settled.wait(self.ready_timeout) and not self._stopped.is_set():
                # The panel may connect later. Its current registration state
                # supplies a reversible diagnostic in status().
                if getattr(self.backend, 'registered', None) is None:
                    with self._lock:
                        late = tr('трей не подтвердил значок за отведённое время',
                                  'the tray did not confirm its icon in time')
                        self.reason = f'{late}; {self.reason}' if self.reason else late
                self._timed_out = True
                self._sync_status_window()
                self._settled.set()
            while not self._stopped.is_set():
                self._wake_poll.wait(min(self.poll_s, BUSY_POLL_S) if self._changing() else self.poll_s)
                self._wake_poll.clear()
                if self._stopped.is_set():
                    break
                self._sync_status_window()
                if self.refresh():
                    if self.platform == 'win32' and hasattr(self.backend, 'check_registration'):
                        self.backend.check_registration()
                self._sync_status_window()
        except Exception as exc:
            with self._lock:
                self.reason = tr(f'монитор трея завершился с ошибкой: {type(exc).__name__}: {exc}',
                                 f'the tray monitor failed: {type(exc).__name__}: {exc}')
            desktop.journal(self.layout, 'platform_tray.failed', reason=self.reason)
        finally:
            self._settled.set()
            self._close_status_window()

    def reap(self, previous=None):
        """``desktop.Tray`` parity: an in-process icon leaves no helper to reap."""
        return False

    def event(self, name, body=None):
        if self.on_event is not None:
            self.on_event(name, body or {})
        return name

    def stop(self, timeout=5.0):
        was_running = self._running
        self._stopped.set()
        self._wake_poll.set()
        self._close_status_window()
        try:
            self.backend.stop()
        except Exception:
            pass
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)
        return was_running

    def status(self):
        with self._lock:
            reason, ready = self.reason, dict(self.ready)
            window = self._status_window
        running = bool(self._running and self._ready.is_set() and not self._stopped.is_set())
        issue = self.issue
        if (self._running and not self._stopped.is_set()
                and getattr(self.backend, 'registered', None) is False):
            running = False
            if self._settled.is_set():
                ready['status_item'] = False
                issue = 'explorer' if self.platform == 'win32' else 'backend'
                if self.platform == 'win32':
                    reason = tr('Проводник Windows не подтвердил значок в трее',
                                'Windows Explorer has not acknowledged the tray icon')
                else:
                    reason = tr('панель Wayland не подтвердила значок StatusNotifier',
                                'the Wayland panel has not acknowledged the StatusNotifier item')
        windows_controls = bool(not self._stopped.is_set() and _window_has_hwnd(window))
        return dict(supported=self._usable, running=running, pid=0, path=str(self.path) if self.path else None,
                    starting=bool(self._running and not running and not reason),
                    issue=issue, indicator=self.indicator,
                    backend=getattr(self.backend, 'name', type(self.backend).__name__),
                    reason=reason, ready=ready, started_at=self.started_at,
                    windows_controls=windows_controls)


def _window_has_hwnd(window):
    if window is None:
        return False
    hwnd = getattr(window, 'hwnd', 0)
    return isinstance(hwnd, int) and not isinstance(hwnd, bool) and hwnd != 0


def _failure_notice(action, reply):
    """The host's own sentence when an action did not do what it was asked."""
    if not reply.get('ok'):
        return str(reply.get('error') or tr('действие не выполнено', 'the action failed'))
    flags = dict(pause='paused', stop='paused', resume='resumed', start='resumed')
    flag = flags.get(action)
    if flag and reply.get(flag) is False:
        return str(reply.get('reason') or tr('действие не выполнено', 'the action failed'))
    if action == 'autostart' and reply.get('autostart') is None and reply.get('reason'):
        return str(reply['reason'])
    return ''
