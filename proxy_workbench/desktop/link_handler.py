"""Links of servers that open in this program by a click: the entry in the system and the way of one link to the page.

Nothing is registered until the person asks for it, and only for this account: the registry of the user on Windows, one
`.desktop` file and lines of `mimeapps.list` on Linux, a small bundle in the data folder on macOS. A kind of link that another
program opens already stays with it. Taking the entry out leaves everything that is not ours.

A link comes from a web page or a chat, so it is text of a stranger. It is one argument at the end of the command line and
never chooses a command, it is kept in memory only, no journal and no output repeats it, and the page asks before anything
of it is saved.
"""
from __future__ import annotations

import contextlib
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
import threading
import time

FLAG = '--open-link'
ACTION = 'open-link'
#: Kinds of links that hold a server. Links of other applications and of subscriptions are not among them.
SCHEMES = ('vless', 'vmess', 'trojan', 'ss', 'ssr', 'hysteria2', 'hy2', 'hysteria', 'tuic', 'anytls', 'mierus', 'tt', 'vpn')
MAX_LINK = 32 * 1024            # The control channel and the command line of Windows hold no more.
KEEP = 600.0                    # A link nobody looks at is forgotten after this many seconds.
TAB_PAUSE = 3.0                 # A page that sends link after link does not fill the browser with tabs.
HAND_OVER = 10.0
START = 120.0                   # The first start after an update takes long on an old Mac.
MARK = 'ProxyWorkbenchLinks'    # Our name inside an entry of the registry or a `.desktop` file.
DESKTOP_NAME = 'proxy-workbench-links.desktop'
LINKS_ID = 'org.proxyworkbench.links'
HELPER_FOLDER, HELPER_NAME = 'server-links', 'server-links'
_REGISTER = '/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister'
_LINK = re.compile(rf'(?:{"|".join(SCHEMES)})://[\x21-\x7e\u00a0-\ud7ff\ue000-\U0010ffff ]+', re.I)


# --- One link ---------------------------------------------------------------

def split(argv):
    """(the arguments of our own entry, the link or None). Text after the first word of the link is not an argument of ours."""
    argv = list(argv)
    if FLAG not in argv:
        return argv, None
    at = argv.index(FLAG)
    rest = argv[at + 1:]
    return argv[:at], clean(rest[0]) if len(rest) == 1 else None


def clean(text):
    """A link that this program may look at, or None."""
    if type(text) is not str or len(text) > MAX_LINK:
        return None
    text = text.strip()
    return text if _LINK.fullmatch(text) else None


class Waiting:
    """The last link that was opened, until the page shows it. Never written anywhere."""

    def __init__(self, clock=time.monotonic):
        self._clock, self._lock = clock, threading.Lock()
        self._number, self._link, self._until, self._told, self._tab = 0, None, 0.0, False, -TAB_PAUSE

    def put(self, link, told):
        """`told`: a page is opened for it. Otherwise the page that starts with the program takes it."""
        with self._lock:
            now = self._clock()
            opening = told or (self._link is not None and self._told and now < self._until)
            self._number += 1
            self._link, self._until, self._told = link, now + KEEP, opening
            return self._number

    def unopened(self, number):
        """The page could not be opened for this link, so an already open page should pick it up."""
        with self._lock:
            if self._number == number:
                self._told = False

    def tab(self):
        """Whether a new page may be opened now."""
        with self._lock:
            now = self._clock()
            free = now - self._tab >= TAB_PAUSE
            self._tab = now if free else self._tab
            return free

    def look(self):
        """What the page may know: a number, and whether it has to open the question by itself."""
        with self._lock:
            if self._link is None or self._clock() >= self._until:
                self._link = None
                return None
            return dict(id=self._number, open=not self._told)

    def take(self):
        with self._lock:
            link, self._link, self._told = (self._link if self._clock() < self._until else None), None, False
            return link


WAITING = Waiting()


def _page(url, name):
    return url.partition('#')[0].partition('?')[0] + f'?ob={name}#unblock'


def first_page(url):
    """Where the first page of a start by a click opens, or None for the usual one. That may be a page that never asks."""
    return _page(url, 'open-link') if WAITING.look() else None


def hand_over(layout, link, *, send=None, read=None, wait=HAND_OVER, first=False):
    """Give the link to the program that runs already. False when none takes it. `first`: its first page is still to come."""
    from .host import control_request, read_instance
    send, read, end = send or control_request, read or read_instance, time.monotonic() + wait
    while True:
        running = read(layout)
        answer = send(running.control, running.token, dict(action=ACTION, link=link, first=first)) if running is not None else {}
        if answer.get('ok'):
            return True
        if answer.get('error') == 'closing' or time.monotonic() >= end:
            return False
        time.sleep(.2)                          # It is starting or closing.


def received(host, link, told=True):
    """A link has reached the running program. It opens the page, which shows the server and asks.

    `told` is false while the first page of this start is still to come: it finds the link by itself.
    """
    link = clean(link)
    if link is None:
        return dict(ok=False, error='link')
    if host._quitting or told and not host.url:
        return dict(ok=False, error='closing' if host._quitting else 'starting')
    on = enabled(host.layout)
    told = told or bool(host.url)               # That took a moment, and the first page may have opened without the link.
    open_tab = told and WAITING.tab()
    number = WAITING.put(link, open_tab) if on else None
    if open_tab:
        opened = host.open_interface(_page(host.url, 'open-link' if on else 'links'))
        if on and isinstance(opened, dict) and opened.get('opened') is False:
            WAITING.unopened(number)
    return dict(ok=True)


# --- The entry in the system ------------------------------------------------

#: Besides a system that refuses: a list in an unknown spelling, and a system without the registry.
_BROKEN = (OSError, ValueError, ImportError, AttributeError)


def command(layout):
    """What the system starts. The link is the last argument and stands alone."""
    from .autostart import autostart_command
    parts = tuple(part for part in autostart_command(platform=_platform(), layout=layout) if part != '--background')
    # Always with the folder: the page and the host know the same one under two modes, and both compare this text.
    return (*parts, *(() if '--data' in parts else ('--data', str(layout.data.resolve()))), FLAG)


def _platform():
    from .host import sys
    return sys.platform


def status(layout, *, platform=None):
    """dict(supported, on, stale, other, reason). `other`: kinds of links that belong to another program."""
    platform = platform or _platform()
    if layout is None or layout.portable:
        return dict(supported=False, on=False, stale=False, other=[], reason='portable')
    try:
        if platform == 'win32':
            return _windows_status(layout)
        if platform == 'darwin':
            return _macos_status(layout)
        if platform.startswith('linux'):
            return _linux_status(layout)
    except (OSError, ImportError, AttributeError, ValueError):
        return dict(supported=False, on=False, stale=False, other=[], reason='unreadable')
    return dict(supported=False, on=False, stale=False, other=[], reason='system')


def enabled(layout):
    return status(layout)['on']


def turn(layout, on, *, platform=None):
    """Write or remove the entry of this account. Returns the new status."""
    platform = platform or _platform()
    if on and (not (now := status(layout, platform=platform))['supported'] or not {*SCHEMES} - {*now['other']}):
        return now                              # Nothing is left for an entry when other programs open every kind.
    write, remove = ((_windows_on, _windows_off) if platform == 'win32' else (_macos_on, _macos_off) if platform == 'darwin'
                     else (_linux_on, _linux_off))
    try:
        (write if on else remove)(layout)
    except _BROKEN as exc:
        if on:                                  # Half of an entry would open links although the switch says "off".
            with contextlib.suppress(*_BROKEN):
                remove(layout)
        raise OSError(type(exc).__name__) from None
    return status(layout, platform=platform)


def written(layout=None):
    """Names of our entries that are in the system now, also of those that a moved program has left there."""
    platform = _platform()
    if platform == 'win32':
        return [f'HKCU\\{_CLASSES}\\{name}' for name, _ in _windows_ours()]
    if platform == 'darwin':
        from .host import resolve_layout
        return [str(path) for path in _macos_paths(layout or resolve_layout()) if os.path.lexists(path)]
    if not platform.startswith('linux'):
        return []
    entry, chosen = _linux_paths()
    found = [str(entry)] if os.path.lexists(entry) else []
    with contextlib.suppress(OSError):
        if DESKTOP_NAME.encode() in chosen.read_bytes():
            found.append(str(chosen))
    return found


def left_over(layout=None):
    """For the removal of the program: take our entries out and name those that stayed."""
    from .host import resolve_layout
    platform = _platform()
    try:
        if platform == 'win32':
            _windows_off(layout)
        elif platform == 'darwin':
            _macos_off(layout or resolve_layout())
        elif platform.startswith('linux'):
            _linux_off(layout)
        return written(layout)
    except _BROKEN:
        return ['links']


# Windows

_CLASSES = r'Software\Classes'
_CHOICES = r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations'


def _windows_text(layout):
    return subprocess.list2cmdline(command(layout)) + ' "%1"'


def _windows_value(root, path, name=''):
    import winreg
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_QUERY_VALUE) as key:
            return winreg.QueryValueEx(key, name)[0]
    except FileNotFoundError:
        return None


def _windows_ours():
    """(kind, command) of the entries that this program has written for this account."""
    import winreg
    for name in SCHEMES:
        path = rf'{_CLASSES}\{name}'
        if _windows_value(winreg.HKEY_CURRENT_USER, path, MARK) is not None:
            yield name, _windows_value(winreg.HKEY_CURRENT_USER, path + r'\shell\open\command')


def _windows_opener(name):
    """The command that opens this kind of link now, or ''. What the person chose in the settings of Windows comes first."""
    import winreg
    for owner in (_windows_value(winreg.HKEY_CURRENT_USER, rf'{_CHOICES}\{name}\UserChoice', 'ProgId'), name):
        for value in ('', 'DelegateExecute') if owner else ():      # An app of the store has only the second one.
            if text := _windows_value(winreg.HKEY_CLASSES_ROOT, rf'{owner}\shell\open\command', value):
                return text
    return ''


def _windows_status(layout):
    wanted, ours = _windows_text(layout), dict(_windows_ours())
    openers = {name: _windows_opener(name) for name in SCHEMES}
    other = [name for name, text in openers.items() if text and FLAG not in text]
    mine = [name for name, text in ours.items() if text == wanted and name not in other]
    return dict(supported=True, on=bool(mine), stale=bool(ours) and not mine and any(name not in other for name in ours),
                other=other, reason='')


def _windows_told():
    """The shell reads the kinds again. Without it the browser asks the old program until the next sign-in."""
    import ctypes
    with contextlib.suppress(OSError, AttributeError):
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)


def _windows_on(layout):
    import winreg
    taken, text = set(_windows_status(layout)['other']), _windows_text(layout)
    for name in SCHEMES:
        if name in taken:
            continue
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, rf'{_CLASSES}\{name}', 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, '', 0, winreg.REG_SZ, f'URL:{name}')
            winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
            winreg.SetValueEx(key, MARK, 0, winreg.REG_SZ, '1')
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, rf'{_CLASSES}\{name}\shell\open\command', 0,
                                winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, '', 0, winreg.REG_SZ, text)
    _windows_told()


def _windows_off(_layout):
    import winreg
    for name, text in [*_windows_ours()]:
        path = rf'{_CLASSES}\{name}'
        if text is not None and FLAG not in text:       # Another program has taken it over since. Only our mark goes.
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, MARK)
            continue
        for part in (r'\shell\open\command', r'\shell\open', r'\shell', ''):
            with contextlib.suppress(FileNotFoundError, PermissionError):     # A key with other keys below it stays.
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path + part)
        with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, MARK)
    _windows_told()


# Linux

def _linux_paths(environ=None):
    """(our file, the list with the choices of this account)."""
    environ = os.environ if environ is None else environ
    home = Path(environ.get('HOME') or Path.home())
    data = Path(environ.get('XDG_DATA_HOME') or home / '.local' / 'share')
    config = Path(environ.get('XDG_CONFIG_HOME') or home / '.config')
    return data / 'applications' / DESKTOP_NAME, config / 'mimeapps.list'


def _linux_entry(layout, kinds=SCHEMES):
    from .autostart import _linux_exec
    mime_types = ''.join(f'x-scheme-handler/{name};' for name in kinds)
    return (f'[Desktop Entry]\nType=Application\nName=Proxy Workbench\nExec={_linux_exec(command(layout))} %u\n'
            f'NoDisplay=true\nTerminal=false\nStartupNotify=false\nMimeType={mime_types}\nX-{MARK}=true\n')


def _linux_choices(text):
    """The program of each kind of link in the section with the defaults."""
    part, found = '', {}
    for line in text.split('\n'):
        line = line.strip()
        if line.startswith('['):
            part = line
        elif part == '[Default Applications]' and line.startswith('x-scheme-handler/') and '=' in line:
            name, _, programs = line.partition('=')
            found.setdefault(name[17:].strip(), [item.strip() for item in programs.split(';') if item.strip()])
    return found


def _linux_text(path):
    try:
        return path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return ''


def _linux_others(choices):
    """Kinds that open in another program: by the choice of the person, or because that program offers itself."""
    found = {name for name, programs in choices.items() if name in SCHEMES and programs and programs[0] != DESKTOP_NAME}
    entry, _ = _linux_paths()
    data = os.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share'
    for folder in (entry.parent, *(Path(item) / 'applications' for item in data.split(':') if item)):
        with contextlib.suppress(OSError, UnicodeError):
            for line in (folder / 'mimeinfo.cache').read_text(encoding='utf-8').split('\n'):
                name, _, programs = line.partition('=')
                if name.startswith('x-scheme-handler/') and name[17:] in SCHEMES and any(
                        (item := raw.strip()) and item != DESKTOP_NAME for raw in programs.split(';')):
                    found.add(name[17:])
    return found


def _linux_status(layout):
    from .autostart import _linux_exec
    entry, chosen = _linux_paths()
    text, choices = _linux_text(entry), _linux_choices(_linux_text(chosen))
    ours = f'X-{MARK}=true' in text
    right = ours and f'\nExec={_linux_exec(command(layout))} %u\n' in text
    mine = [name for name, programs in choices.items() if programs[:1] == [DESKTOP_NAME]]
    return dict(supported=True, on=right and bool(mine), stale=ours and not right,
                other=[name for name in SCHEMES if name in _linux_others(choices) and name not in mine], reason='')


def _replace(path, text):
    """Another program never reads half of the file. A link to a file somewhere else stays a link."""
    path = Path(os.path.realpath(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name)
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as file:
            file.write(text)
        with contextlib.suppress(OSError):
            os.chmod(name, path.stat().st_mode & 0o777)
        os.replace(name, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(name)
        raise


def _linux_told(folder):
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(['update-desktop-database', str(folder)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=20, check=False)


def _linux_on(layout):
    entry, chosen = _linux_paths()
    text = _linux_text(chosen)
    taken = _linux_others(_linux_choices(text))
    kinds = [name for name in SCHEMES if name not in taken]
    if not kinds:
        return
    _replace(entry, _linux_entry(layout, kinds))
    rows = _without_ours(text).split('\n')
    head = '[Default Applications]'
    at = next((index for index, line in enumerate(rows) if line.strip() == head), None)
    if at is None:
        rows = [*(rows if text.strip() else ()), head]
        at = len(rows) - 1
    rows[at + 1:at + 1] = [f'x-scheme-handler/{name}={DESKTOP_NAME}' for name in kinds]
    _replace(chosen, '\n'.join(rows).rstrip('\n') + '\n')
    _linux_told(entry.parent)


def _without_ours(text):
    """The list without our file. A line with other programs keeps them."""
    rows = []
    for line in text.split('\n'):
        name, mark, programs = line.partition('=')
        if mark:
            items = [item.strip() for item in programs.split(';') if item.strip()]
            if DESKTOP_NAME in items:
                left = [item for item in items if item != DESKTOP_NAME]
                if left:
                    ending = '\r' if line.endswith('\r') else ''
                    rows.append(name + '=' + ';'.join(left) + ';' + ending)
                continue
        rows.append(line)
    return '\n'.join(rows)


def _linux_off(_layout):
    entry, chosen = _linux_paths()
    text = _linux_text(chosen)
    if (left := _without_ours(text)) != text:
        _replace(chosen, left)
    if f'X-{MARK}=true' in _linux_text(entry):
        entry.unlink()
        _linux_told(entry.parent)


# macOS

def _services():
    import ctypes as c
    core = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    services = c.CDLL('/System/Library/Frameworks/CoreServices.framework/CoreServices')
    core.CFStringCreateWithCString.argtypes, core.CFStringCreateWithCString.restype = [c.c_void_p, c.c_char_p, c.c_uint32], c.c_void_p
    core.CFStringGetCString.argtypes = [c.c_void_p, c.c_char_p, c.c_long, c.c_uint32]
    core.CFStringGetCString.restype = c.c_bool
    core.CFRelease.argtypes = [c.c_void_p]
    services.LSCopyDefaultHandlerForURLScheme.argtypes = [c.c_void_p]
    services.LSCopyDefaultHandlerForURLScheme.restype = c.c_void_p
    return core, services


@contextlib.contextmanager
def _text(core, value):
    made = core.CFStringCreateWithCString(None, value.encode(), 0x08000100)
    try:
        yield made
    finally:
        core.CFRelease(made)


def _macos_opener(name):
    """The bundle that opens this kind of link now, in small letters, or ''."""
    import ctypes as c
    core, services = _services()
    with _text(core, name) as scheme:
        found = services.LSCopyDefaultHandlerForURLScheme(scheme)
    if not found:
        return ''
    try:
        buffer = c.create_string_buffer(1024)
        return buffer.value.decode().lower() if core.CFStringGetCString(found, buffer, 1024, 0x08000100) else ''
    finally:
        core.CFRelease(found)


def _macos_paths(layout):
    """(the small bundle, the command of the program next to it)."""
    folder = layout.data / HELPER_FOLDER
    return folder / 'Proxy Workbench Links.app', folder / 'program'


def _macos_command(layout):
    return '\n'.join(command(layout)) + '\n'


def _macos_helper():
    """The program that receives the links, out of the installed application."""
    from .host import macos_bundle, resource_path
    with contextlib.suppress(OSError):
        if macos_bundle() and (path := resource_path(HELPER_FOLDER, HELPER_NAME)).is_file():
            return path
    return None


def _macos_status(layout):
    if _macos_helper() is None:
        return dict(supported=False, on=False, stale=False, other=[], reason='bundle')
    bundle, program = _macos_paths(layout)
    written = bundle.is_dir() and program.is_file()
    right = written and program.read_text('utf-8') == _macos_command(layout)
    openers = {name: _macos_opener(name) for name in SCHEMES}
    return dict(supported=True, on=right and LINKS_ID in openers.values(), stale=written and not right, reason='',
                other=[name for name, opener in openers.items() if opener not in ('', LINKS_ID)])


def _macos_told(bundle):
    """Launch Services reads the kinds of links out of the bundle. They go to it while no other program opens them."""
    import ctypes as c
    core, services = _services()
    core.CFURLCreateFromFileSystemRepresentation.argtypes = [c.c_void_p, c.c_char_p, c.c_long, c.c_ubyte]
    core.CFURLCreateFromFileSystemRepresentation.restype = c.c_void_p
    services.LSRegisterURL.argtypes, services.LSRegisterURL.restype = [c.c_void_p, c.c_ubyte], c.c_int32
    path = os.fsencode(bundle)
    place = core.CFURLCreateFromFileSystemRepresentation(None, path, len(path), True)
    try:
        if not place or services.LSRegisterURL(place, True):
            raise OSError('LSRegisterURL')
    finally:
        if place:
            core.CFRelease(place)


def _macos_on(layout):
    helper, (bundle, program) = _macos_helper(), _macos_paths(layout)
    kinds = [name for name in SCHEMES if name not in _macos_status(layout)['other']]
    _macos_off(layout)
    if not kinds:
        return
    inside = bundle / 'Contents'
    (inside / 'MacOS').mkdir(parents=True, mode=0o700)
    (inside / 'MacOS' / HELPER_NAME).write_bytes(helper.read_bytes())
    (inside / 'MacOS' / HELPER_NAME).chmod(0o700)
    (inside / 'Info.plist').write_bytes(plistlib.dumps({
        'CFBundleIdentifier': LINKS_ID, 'CFBundleName': 'Proxy Workbench', 'CFBundleDisplayName': 'Proxy Workbench',
        'CFBundleExecutable': HELPER_NAME, 'CFBundlePackageType': 'APPL', 'CFBundleVersion': '1', 'LSUIElement': True,
        'LSMinimumSystemVersion': '11.0', 'CFBundleURLTypes': [{
            'CFBundleURLName': LINKS_ID, 'CFBundleTypeRole': 'Viewer', 'LSHandlerRank': 'Alternate', 'CFBundleURLSchemes': kinds}]}))
    _replace(program, _macos_command(layout))
    _macos_told(bundle)


def _macos_off(layout):
    bundle, program = _macos_paths(layout)
    if bundle.is_dir() and not bundle.is_symlink():
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run([_REGISTER, '-u', str(bundle)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30, check=False)
        shutil.rmtree(bundle)
    program.unlink(missing_ok=True)
    with contextlib.suppress(OSError):
        program.parent.rmdir()


def renew(layout):
    """macOS, at every start: after an update or a move the small bundle has to be the one of this application."""
    try:
        bundle, program = _macos_paths(layout)
        if layout.portable or not bundle.is_dir() or (helper := _macos_helper()) is None:
            return
        bundled = bundle / 'Contents' / 'MacOS' / HELPER_NAME
        if (not program.is_file() or not bundled.is_file()
                or program.read_text('utf-8') != _macos_command(layout)
                or bundled.read_bytes() != helper.read_bytes()):
            _macos_on(layout)
    except (OSError, ValueError, AttributeError):
        pass                                    # The page says that the switch is off or belongs to another copy.


def by_helper():
    """Whether a link in the command line comes from the small program of macOS and not from the system itself."""
    return _platform() == 'darwin'


def bring(layout, link, given, environment):
    """macOS: the small program has started this process for one link. Returns the exit code.

    The link goes to the program that runs. If none does, the system starts it as from the Finder, so that the Dock and the end of
    the session reach it, and then it gets the link in the same way.
    """
    from .host import macos_bundle, read_instance, resolve_layout
    from .updates.self_install import clean_environment
    if not enabled(layout):
        return 0
    if read_instance(layout) is not None and hand_over(layout, link):
        return 0
    if not (bundle := macos_bundle()):
        return 1
    if resolve_layout(environment).data.resolve() == layout.data.resolve():
        given = []                              # Its usual folder. Then it starts as from the Finder in this respect too.
    try:
        subprocess.run(['/usr/bin/open', str(bundle), *(['--args', *given] if given else [])], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=clean_environment(environment), timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return 1
    return 0 if hand_over(layout, link, first=True, wait=START) else 1
