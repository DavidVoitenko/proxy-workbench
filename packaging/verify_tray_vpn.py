"""Click through the VPN part of the real menu next to the clock, in four languages, and take pictures of it.

    python packaging/verify_tray_vpn.py --pictures FOLDER                 # Windows, in a session with a desktop
    python packaging/verify_tray_vpn.py --pictures FOLDER --panel macos   # macOS, System Events presses the entries
    python packaging/verify_tray_vpn.py --pictures FOLDER --panel x11     # Linux: Xvfb, trayer, xdotool, GTK 3
    python packaging/verify_tray_vpn.py --pictures FOLDER --panel wayland # Linux: Sway, Waybar, grim, AppIndicator

On a disposable machine only. The icon, the menu, the clicks, the desktop host and the service of the VPN are real. The server
behind it is imitated by `tests/support/desk_app.py`, so nothing is connected. On Windows and X11 the pointer or the keyboard
chooses an entry of the open menu. A Windows session without an input device gets the messages that they would cause. On Wayland
the entry is pressed over the DBusMenu interface of the panel, and the only picture shows the icon.
"""
from __future__ import annotations

import argparse
import ctypes as ct
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
for place in (str(ROOT), str(ROOT / 'packaging')):
    if place not in sys.path:
        sys.path.insert(0, place)

LANGUAGES = ('en', 'ar', 'hi', 'ja')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def wait(message, probe, seconds=25):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := probe():
            return result
        time.sleep(.1)
    raise RuntimeError(message)


# -- the three kinds of menus -------------------------------------------------------

class WindowsMenu:
    """The popup menu of the icon. The pointer moves and presses like that of a person."""

    def __init__(self, pid, pictures):
        from ctypes import wintypes as wt
        self.wt, self.u32, self.pictures = wt, ct.WinDLL('user32.dll', winmode=0x800, use_last_error=True), pictures
        u32 = self.u32
        u32.SetProcessDPIAware()
        for name, args, answer in (
                ('FindWindowExW', [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR], wt.HWND),
                ('SendMessageTimeoutW', [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT, ct.POINTER(ct.c_size_t)], ct.c_ssize_t),
                ('PostMessageW', [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM], wt.BOOL), ('GetMenuItemCount', [wt.HMENU], ct.c_int),
                ('GetMenuStringW', [wt.HMENU, wt.UINT, wt.LPWSTR, ct.c_int, wt.UINT], ct.c_int),
                ('GetMenuItemRect', [wt.HWND, wt.HMENU, wt.UINT, ct.POINTER(wt.RECT)], wt.BOOL), ('GetSubMenu', [wt.HMENU, ct.c_int], wt.HMENU),
                ('GetMenuState', [wt.HMENU, wt.UINT, wt.UINT], wt.UINT), ('GetWindowThreadProcessId', [wt.HWND, ct.POINTER(wt.DWORD)], wt.DWORD), ('GetClassNameW', [wt.HWND, wt.LPWSTR, ct.c_int], ct.c_int),
                ('IsWindowVisible', [wt.HWND], wt.BOOL), ('GetDlgItem', [wt.HWND, ct.c_int], wt.HWND),
                ('GetWindowTextW', [wt.HWND, wt.LPWSTR, ct.c_int], ct.c_int), ('SetCursorPos', [ct.c_int, ct.c_int], wt.BOOL),
                ('GetForegroundWindow', [], wt.HWND), ('keybd_event', [ct.c_ubyte, ct.c_ubyte, wt.DWORD, ct.c_size_t], None),
                ('mouse_event', [wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ct.c_size_t], None)):
            function = getattr(u32, name)
            function.argtypes, function.restype = args, answer
        from pystray._util import win32
        self.notify, self.pid, self.ways = win32.WM_NOTIFY, pid, set()
        wait('no window of the icon', lambda: self.windows('SystemTrayIcon'))

    def window(self, name):
        return next(iter(self.windows(name)), None)

    def windows(self, name):
        """The windows of our program, popup menus among them, by a part of their class."""
        found, hwnd = [], None
        while hwnd := self.u32.FindWindowExW(None, hwnd, None, None):
            text, owner = ct.create_unicode_buffer(256), self.wt.DWORD()
            self.u32.GetClassNameW(hwnd, text, 256)
            self.u32.GetWindowThreadProcessId(hwnd, ct.byref(owner))
            if name in text.value and owner.value == self.pid:
                found.append(hwnd)
        return found

    def popups(self):
        """{handle of a menu: its window} for every menu that is open now."""
        found, menu = {}, ct.c_size_t()
        for hwnd in self.windows('#32768'):
            if self.u32.IsWindowVisible(hwnd) and self.u32.SendMessageTimeoutW(hwnd, 0x01E1, 0, 0, 2, 2000, ct.byref(menu)) and menu.value:
                found[menu.value] = hwnd
        return found

    def rows(self, menu):
        text = ct.create_unicode_buffer(512)
        return [text.value if self.u32.GetMenuStringW(menu, place, text, 512, 0x400) else '' for place in range(self.u32.GetMenuItemCount(menu))]

    def open(self):
        require(not self.popups(), 'a menu is open already')
        front = ct.create_unicode_buffer(256)
        self.u32.GetClassNameW(self.u32.GetForegroundWindow(), front, 256)
        if front.value == 'Windows.UI.Core.CoreWindow':     # The Start menu of a fresh Windows lies over the menus of other programs.
            for up in (0, 2):
                self.u32.keybd_event(0x1B, 0, up, 0)
            time.sleep(1)
        self.u32.SetCursorPos(700, 700)
        # What the shell sends for a right click on the icon. There are two windows of this class, and only that of the icon listens.
        for hwnd in self.windows('SystemTrayIcon'):
            self.u32.PostMessageW(hwnd, self.notify, 0, 0x0205)
        return next(iter(wait('the menu did not open', self.popups, 10)))

    def point(self, menu, place):
        """Lead to one entry: with the pointer where this session has one, else with the message that the pointer causes."""
        rect = self.wt.RECT()
        require(self.u32.GetMenuItemRect(None, menu, place, ct.byref(rect)), 'the place of an entry is unknown')
        self.u32.SetCursorPos((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
        self.u32.mouse_event(0x0001, 1, 0, 0, 0)
        time.sleep(.3)
        lit = lambda: self.u32.GetMenuState(menu, place, 0x400) & 0x80          # noqa: E731
        if lit():
            self.ways.add('pointer')
            return True
        self.ways.add('messages')
        self.u32.PostMessageW(self.popups()[menu], 0x01E5, place, 0)            # MN_SELECTITEM
        wait('the entry was not selected', lit, 5)
        return False

    def press(self, menu, place, key):
        if self.point(menu, place):
            for button in (0x0002, 0x0004):
                self.u32.mouse_event(button, 0, 0, 0, 0)
                time.sleep(.05)
        else:
            self.u32.PostMessageW(self.popups()[menu], 0x0100, key, 0)

    def choose(self, *path, picture=None):
        menu = self.open()
        for label in path[:-1]:
            rows = self.rows(menu)
            require(label in rows, f'{label!r} is not in {rows}')
            below = self.u32.GetSubMenu(menu, rows.index(label))
            require(below, f'{label!r} has no menu of its own')
            self.press(menu, rows.index(label), 0x27)       # The arrow to the right opens it, as a click does.
            wait('the second menu did not open', lambda below=below: below in self.popups(), 5)
            time.sleep(.4)
            menu = below
        rows = self.rows(menu)
        require(path[-1] in rows, f'{path[-1]!r} is not in {rows}')
        if picture:
            self.point(menu, rows.index(path[-1]))
            time.sleep(.4)
            self.shoot(picture)
        self.press(menu, rows.index(path[-1]), 0x0D)
        try:
            wait('the menu stayed open', lambda: not self.popups(), 10)
        except RuntimeError:
            self.shoot('windows-stayed-open')
            raise

    def shoot(self, name):
        from PIL import ImageGrab
        ImageGrab.grab().save(self.pictures / f'{name}.png')

    def button(self, text):
        """The small window that stands in for an icon which the shell refuses."""
        window = wait('no window instead of the icon', lambda: self.window('ProxyWorkbenchStatusWindow'))
        item = self.u32.GetDlgItem(window, 105)
        shown = ct.create_unicode_buffer(256)
        wait(f'the button does not say {text!r}', lambda: self.u32.GetWindowTextW(item, shown, 256) and shown.value == text)
        self.u32.PostMessageW(item, 0x00F5, 0, 0)       # BM_CLICK


class GtkMenu:
    """The GTK menu of an icon in an XEmbed panel. The pointer opens it, the keyboard walks through it."""

    def __init__(self, pictures, status):
        from Xlib import display
        self.pictures, self.status, self.root = pictures, status, display.Display().screen().root

    def popups(self):
        from Xlib import X
        found = 0
        for window in self.root.query_tree().children:
            try:
                rect, state = window.get_geometry(), window.get_attributes().map_state
            except Exception:                   # It was closed a moment ago.
                continue
            found += rect.height > 60 and rect.width > 60 and state == X.IsViewable
        return found

    def keys(self, *names):
        for name in names:
            subprocess.run(['xdotool', 'key', name], check=True, timeout=10)
            time.sleep(.08)

    def choose(self, *path, picture=None):
        items = [item for item in self.status()['menu']]
        subprocess.run(['xdotool', 'mousemove', '15', '16', 'click', '3'], check=True, timeout=10)
        wait('the menu did not open', lambda: self.popups() >= 1, 10)
        time.sleep(.3)
        rtl = self.status()['language'] in ('ar', 'fa', 'ur')
        for depth, label in enumerate(path):
            usable = [item for item in items if not item.get('separator') and item.get('enabled', True) and (item.get('action') or item.get('items'))]
            place = next((number for number, item in enumerate(usable) if item['label'] == label), None)
            require(place is not None, f'{label!r} is not in {[item["label"] for item in usable]}')
            self.keys('Home', *['Down'] * place)
            if depth < len(path) - 1:
                before = self.popups()
                self.keys('Right')
                if rtl and self.popups() == before:
                    self.keys('Left')
                wait('the second menu did not open', lambda before=before: self.popups() > before, 10)
                time.sleep(.3)
                items = usable[place]['items']
        if picture:
            self.shoot(picture)
        self.keys('Return')
        wait('the menu stayed open', lambda: self.popups() == 0, 10)

    def shoot(self, name):
        from PIL import ImageGrab
        ImageGrab.grab(xdisplay=os.environ['DISPLAY']).save(self.pictures / f'{name}.png')


class DbusMenu:
    """The menu that Waybar draws for the StatusNotifier item."""

    def __init__(self, pictures):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib, self.pictures = Gio, GLib, pictures
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        items = wait('the panel has no item', lambda: self.call(
            'org.kde.StatusNotifierWatcher', '/StatusNotifierWatcher', 'org.freedesktop.DBus.Properties', 'Get', '(ss)',
            'org.kde.StatusNotifierWatcher', 'RegisteredStatusNotifierItems')[0])
        require(len(items) == 1, f'expected one item: {items}')
        self.name, path = items[0].split('/', 1)
        self.menu = self.call(self.name, '/' + path, 'org.freedesktop.DBus.Properties', 'GetAll', '(s)', 'org.kde.StatusNotifierItem')[0]['Menu']

    def call(self, name, path, interface, method, signature, *args):
        return self.bus.call_sync(name, path, interface, method, self.GLib.Variant(signature, args), None,
                                  self.Gio.DBusCallFlags.NONE, 5000, None).unpack()

    def choose(self, *path, picture=None):
        def find():
            _, (_, _, rows) = self.call(self.name, self.menu, 'com.canonical.dbusmenu', 'GetLayout', '(iias)', 0, -1, [])
            for depth, label in enumerate(path):
                row = next((row for row in rows if row[1].get('label') == label and row[1].get('enabled', True)), None)
                if row is None:
                    return None
                rows = row[2]
            return row[0]
        number = wait(f'{path} is not in the menu', find)
        if picture and not any(self.pictures.glob('*.png')):        # Without an input device no menu opens here. This is the icon.
            subprocess.run(['grim', str(self.pictures / 'wayland-icon.png')], check=True, timeout=10)
        self.call(self.name, self.menu, 'com.canonical.dbusmenu', 'Event', '(isvu)', number, 'clicked', self.GLib.Variant('i', 0), 0)


class MacMenu:
    """The item in the menu bar of macOS, pressed by System Events as a screen reader does."""

    def __init__(self, pid, pictures):
        self.pid, self.pictures = pid, pictures
        self.item = 'menu bar item 1 of menu bar (count of menu bars)'
        wait('System Events does not see the item', lambda: self.ask(f'count of menu items of menu 1 of {self.item}', quiet=True), 40)

    def ask(self, script, quiet=False):
        done = subprocess.run(['osascript', '-e', f'tell application "System Events" to tell (first process whose unix id is {self.pid}) to {script}'],
                              capture_output=True, text=True, timeout=40)
        require(quiet or done.returncode == 0, done.stderr.strip())
        return done.stdout.strip() if done.returncode == 0 else None

    def choose(self, *path, picture=None):
        names = [label.replace('\\', '\\\\').replace('"', '\\"') for label in path]
        place = f'menu 1 of {self.item}'
        for name in names[:-1]:
            place = f'menu 1 of menu item "{name}" of {place}'
        wait(f'{path} is not in the menu', lambda: self.ask(f'exists menu item "{names[-1]}" of {place}', quiet=True) == 'true')
        # Opening it by a click holds the script until the menu is closed again, so that runs beside.
        opened = subprocess.Popen(['osascript', '-e', f'tell application "System Events" to tell (first process whose unix id is {self.pid}) to '
                                   f'click {self.item}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        if len(names) > 1:
            self.ask(f'click menu item "{names[0]}" of menu 1 of {self.item}')
            time.sleep(.7)
        if picture:
            subprocess.run(['screencapture', '-x', str(self.pictures / f'{picture}.png')], check=False, timeout=20)
        self.ask(f'click menu item "{names[-1]}" of {place}')
        opened.wait(30)


# -- the application ----------------------------------------------------------------

class App:
    def __init__(self, folder, language, *, skew=0):
        from proxy_workbench.desktop import host as desktop, platform_tray
        self.desktop = desktop
        self.layout = desktop.resolve_layout({desktop.DATA_ENV: str(folder)})
        desktop.ensure_layout(self.layout)
        desktop.update_preferences(self.layout, language=language)
        platform_tray.remember(self.layout, True)
        environment = dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='0', PROXY_WORKBENCH_UPDATES='off', PWB_PAUSE_SKEW=str(skew),
                           PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring', PYTHONDONTWRITEBYTECODE='1', PROXY_WORKBENCH_LANG='en')
        self.log = (Path(folder) / 'app.log').open('ab')
        self.child = subprocess.Popen([sys.executable, '-m', 'tests.support.desk_app', '--data', str(self.layout.data), '--platform-tray',
                                       '--background'], cwd=ROOT, env=environment, stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log)

    def status(self):
        require(self.child.poll() is None, 'the application has ended: ' + Path(self.log.name).read_text('utf-8', 'replace')[-3000:])
        instance = self.desktop.read_instance(self.layout)
        found = self.desktop.control_request(instance.control, instance.token, dict(action='status')) if instance else {}
        return found if found.get('ok') else {}

    def phase(self, wanted, **more):
        def right():
            state = self.status().get('open_internet') or {}
            return state.get('phase') == wanted and all(state.get(name) == value for name, value in more.items()) and state
        try:
            return wait(f'not {wanted} {more}', right)
        except RuntimeError as exc:
            raise RuntimeError(f'{exc}: {self.status().get("open_internet")}') from None

    def quit(self):
        instance = self.desktop.read_instance(self.layout)
        if instance:
            self.desktop.control_request(instance.control, instance.token, dict(action='quit'))
        try:
            self.child.wait(20)
        except subprocess.TimeoutExpired:
            self.child.kill()
        self.log.close()


def settle():
    """The icon asks the application every five seconds. What a click has started is drawn by then."""
    from proxy_workbench.desktop.platform_tray import POLL_S
    time.sleep(POLL_S + .7)


def story(app, menu, language, prefix):
    """What a person does in the menu in a day. Only the first language goes the whole way."""
    from proxy_workbench.desktop.tray import clock
    from proxy_workbench.desktop.tray_texts import country_name, words
    say, place = words(language), lambda code: country_name(code, language)
    app.phase('stopped')
    menu.choose(say('internetConnect'))
    here = app.phase('connected')['country']
    wait('the countries were not counted', lambda: len((app.status()['open_internet']['places'] or {}).get('others', ())) == 3)
    settle()
    menu.choose(say('country'), place('NL'), picture=f'{prefix}-country')
    app.phase('connected', country='NL')
    state = app.phase('connected', previous=True) if here != 'NL' else None
    settle()
    menu.choose(say('pause'), say('pause15'), picture=f'{prefix}-pause')
    state = app.phase('paused')
    require(840 < state['pause']['until'] - time.time() <= 900, f'wrong end of the pause: {state}')
    settle()
    labels = [row.get('label') for row in app.status()['menu']]
    require(say('pausedUntil', time=clock(state['pause']['until'])) in labels, f'the menu does not name the end: {labels}')
    if prefix and language == 'en':
        menu.choose(say('resume'), picture=f'{prefix}-paused')
    else:
        menu.choose(say('resume'))
    app.phase('connected', country='NL')
    settle()
    if language == 'en':
        if here != 'NL':
            menu.choose(say('previous'))
            app.phase('connected', country=here, previous=False)
            settle()
        menu.choose(say('internetOther'))
        other = app.phase('connected', previous=True)['country']
        require(other != here, 'the same server')
        settle()
        menu.choose(say('previous'))
        app.phase('connected', country=here)
        settle()
        menu.choose(say('pause'), say('offHour'))
        wait('no end after an hour', lambda: app.status()['open_internet']['pause']['kind'] == 'off')
        settle()
        menu.choose(say('pause'), say('offCancel'))
        wait('the end stayed', lambda: app.status()['open_internet']['pause']['kind'] is None)
        settle()
        menu.choose(say('country'), say('countryForget'))
        wait('the last countries stayed', lambda: not app.status()['open_internet']['places']['recent'])
        settle()
        menu.choose(say('country'), say('countryFastest'))
        wait('the country stayed', lambda: app.status()['open_internet']['places']['chosen'] == '')
        app.phase('connected')
        settle()
    menu.choose(say('internetDisconnect'))
    app.phase('stopped')
    print(f'{language}{" by " + " and ".join(sorted(menu.ways)) if getattr(menu, "ways", None) else ""}: connect, country, pause, turn on now{", previous, other, off in an hour, forget, fastest" if language == "en" else ""}, disconnect')


def restart(folder, make):
    """The application ends in the middle of a pause and starts again. Then the same with the pause over."""
    from proxy_workbench.desktop.tray_texts import words
    say = words('en')
    app = App(folder, 'en')
    try:
        menu = make(app)
        menu.choose(say('internetConnect'))
        app.phase('connected')
        settle()
        menu.choose(say('pause'), say('pause60'))
        app.phase('paused')
    finally:
        app.quit()
    app = App(folder, 'en')
    try:
        menu = make(app)
        app.phase('paused')
    finally:
        app.quit()
    app = App(folder, 'en', skew=3700)
    try:
        app.phase('connected')
        menu = make(app)
        settle()
        menu.choose(say('internetDisconnect'))
        app.phase('stopped')
    finally:
        app.quit()
    print('restart: the pause went on, and after its end the connection came back by itself')


def settled(app, panel):
    """What the application says about its icon as soon as that is there or refused. macOS first compiles its helper."""
    def found():
        tray = app.status().get('tray')
        return tray and not tray.get('starting') and (panel != 'macos' or tray['running'] and tray['ready']) and tray
    return wait('the icon did not settle', found, 120 if panel == 'macos' else 40)


def run(pictures, make, panel, languages=LANGUAGES):
    for number, language in enumerate(languages):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            app = App(folder, language)
            try:
                wait('the application did not start', lambda: app.status().get('url'), 60)
                tray = settled(app, panel)
                print('icon', panel, language, {key: tray.get(key) for key in ('running', 'reason', 'issue')})
                require(tray['running'] or panel == 'windows' and tray['issue'] == 'explorer', f'no icon: {tray}')
                menu = make(app)
                if not tray['running']:
                    from proxy_workbench.desktop.tray_texts import words
                    menu.button(words(language)('internetConnect'))
                    app.phase('connected')
                    menu.shoot(f'{panel}-{language}-window')
                    menu.button(words(language)('internetDisconnect'))
                    app.phase('stopped')
                    print(f'{language}: the small window connects and disconnects')
                story(app, menu, language, f'{panel}-{language}')
            finally:
                app.quit()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        restart(folder, lambda app: (wait('the application did not start', lambda: app.status().get('url'), 60),
                                     settled(app, panel), make(app))[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--pictures', type=Path, required=True)
    parser.add_argument('--panel', choices=('windows', 'macos', 'x11', 'wayland'), default='windows')
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        parser.error('a disposable machine of GitHub is required')
    args.pictures.mkdir(parents=True, exist_ok=True)
    pictures = args.pictures.resolve()
    if args.panel == 'windows':
        run(pictures, lambda app: WindowsMenu(app.child.pid, pictures), 'windows')
    elif args.panel == 'macos':
        run(pictures, lambda app: MacMenu(app.status()['tray']['pid'], pictures), 'macos')
    else:
        from verify_tray_linux import process
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            os.environ.update(HOME=tmp, XDG_CONFIG_HOME=str(home / '.config'), XDG_DATA_HOME=str(home / 'data'), XDG_CACHE_HOME=str(home / 'cache'))
            if args.panel == 'x11':
                os.environ['PYSTRAY_BACKEND'] = 'gtk'
                with process('Xvfb', '-displayfd', '1', '-nolisten', 'tcp', '-screen', '0', '1024x768x24') as x:
                    os.environ['DISPLAY'] = f':{int(x.stdout.readline())}'
                    with process('trayer', '--edge', 'top', '--align', 'left', '--widthtype', 'pixel', '--width', '42', '--height', '36'):
                        run(pictures, lambda app: GtkMenu(pictures, app.status), 'x11')
            else:
                os.environ.update(GDK_BACKEND='wayland', WLR_BACKENDS='headless', WLR_RENDERER='pixman', XDG_SESSION_TYPE='wayland',
                                  WLR_LIBINPUT_NO_DEVICES='1', XDG_RUNTIME_DIR=tmp)
                os.environ.pop('DISPLAY', None)
                (home / 'sway').write_text('xwayland disable\noutput * mode 1024x768\n')
                (home / 'waybar').write_text('{"height":40,"modules-left":["tray"],"tray":{"icon-size":32}}')
                with process('sway', '-c', str(home / 'sway')):
                    display = wait('no Wayland display', lambda: next((p for p in home.glob('wayland-*') if p.is_socket()), None))
                    os.environ['WAYLAND_DISPLAY'] = display.name
                    with process('waybar', '-c', str(home / 'waybar')):
                        run(pictures, lambda app: DbusMenu(pictures), 'wayland')
    print('pictures', sorted(re.sub(r'\.png$', '', item.name) for item in pictures.glob('*.png')))
    print('VPN_TRAY_PASS')


if __name__ == '__main__':
    main()
