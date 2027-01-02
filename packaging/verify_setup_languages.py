"""Open the finished Windows setup in each of its languages, look at every page, and install it in every language.

    python packaging/verify_setup_languages.py SETUP.exe PICTURES

The wizard is a real one. Its texts are read from its windows and compared with the file of that language, our own
sentences with the dictionaries of the application, and each page is photographed for a person who reads the language.
Nothing is installed from there. Then the setup installs silently in every language, one over the other, and the last time
without a word about the language: it has to take the one of Windows again and not the one of the time before.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, suppress
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'native_checks'))

from split_tun import disposable, finish, require, wait, windows_tool  # noqa: E402
from windows_setup import SILENT  # noqa: E402

KEY = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1'
_TEXT, _LENGTH, _CLICK = 0x0D, 0x0E, 0xF5          # WM_GETTEXT, WM_GETTEXTLENGTH, BM_CLICK


def official(path):
    """The messages of a file of Inno Setup. Older ones are in the code page that they name."""
    raw = path.read_bytes()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp' + re.search(rb'^LanguageCodePage=(\d+)', raw, re.M)[1].decode())
    return dict(re.findall(r'^(\w+)=(.*?)\r?$', text, re.M))


def windows(pid=None, name=None, parent=None):
    user, found = c.WinDLL('user32', use_last_error=True), []
    callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def each(window, _):
        kind, owner = c.create_unicode_buffer(256), w.DWORD()
        user.GetClassNameW(w.HWND(window), kind, 256)
        user.GetWindowThreadProcessId(w.HWND(window), c.byref(owner))
        if (pid is None or owner.value in pid) and (name is None or kind.value == name) and user.IsWindowVisible(w.HWND(window)):
            found.append((window, kind.value))
        return True

    user.EnumChildWindows.argtypes = [w.HWND, callback, w.LPARAM]
    user.EnumWindows.argtypes = [callback, w.LPARAM]
    if parent is None:
        user.EnumWindows(callback(each), 0)
    else:
        user.EnumChildWindows(parent, callback(each), 0)
    return found


def send(window, message, first=0, second=None):
    user, answer = c.WinDLL('user32', use_last_error=True), c.c_size_t()
    user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, c.c_void_p, w.UINT, w.UINT, c.POINTER(c.c_size_t)]
    user.SendMessageTimeoutW(window, message, first, second, 2, 5000, c.byref(answer))
    return answer.value


def text_of(window):
    size = send(window, _LENGTH) + 1
    buffer = c.create_unicode_buffer(size)
    send(window, _TEXT, size, c.cast(buffer, c.c_void_p))
    return buffer.value


def family(pid):
    """Setup starts a second program of itself, and that one has the window."""
    from proxy_workbench.unblock.connection.elevated_windows import _parents
    parents, found = _parents(), {pid}
    for _ in range(3):
        found |= {child for child, parent in parents.items() if parent in found}
    return found


@contextmanager
def wizard(setup, language, folder):
    process = subprocess.Popen([setup, f'/LANG={language}', f'/DIR={folder}', '/NOICONS', '/NORESTART'])
    try:
        form, _ = wait(lambda: next(iter(windows(family(process.pid), 'TWizardForm')), None), f'no_window_{language}', 60, .2)
        yield process, form
    finally:
        for pid in sorted(family(process.pid), reverse=True):
            subprocess.run([windows_tool('taskkill.exe'), '/F', '/PID', str(pid)], capture_output=True, timeout=30)
        with suppress(subprocess.TimeoutExpired):
            process.wait(20)


def photograph(form, path):
    """A picture helps a person to judge the letters. The window draws itself, so nothing in front of it can hide it."""
    from PIL import Image
    user, gdi, box = c.WinDLL('user32'), c.WinDLL('gdi32'), w.RECT()
    for library, name, arguments in ((user, 'GetWindowRect', [w.HWND, c.c_void_p]), (user, 'GetWindowDC', [w.HWND]),
                                     (user, 'PrintWindow', [w.HWND, w.HDC, w.UINT]), (user, 'ReleaseDC', [w.HWND, w.HDC]),
                                     (gdi, 'CreateCompatibleDC', [w.HDC]), (gdi, 'CreateCompatibleBitmap', [w.HDC, c.c_int, c.c_int]),
                                     (gdi, 'SelectObject', [w.HDC, w.HANDLE]), (gdi, 'DeleteObject', [w.HANDLE]), (gdi, 'DeleteDC', [w.HDC]),
                                     (gdi, 'GetDIBits', [w.HDC, w.HANDLE, w.UINT, w.UINT, c.c_void_p, c.c_void_p, w.UINT])):
        getattr(library, name).argtypes = arguments
    for function in (user.GetWindowDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, gdi.SelectObject):
        function.restype = w.HANDLE
    user.GetWindowRect(form, c.byref(box))
    width, height = box.right - box.left, box.bottom - box.top
    screen = user.GetWindowDC(form)
    memory, bitmap = gdi.CreateCompatibleDC(screen), gdi.CreateCompatibleBitmap(screen, width, height)
    before = gdi.SelectObject(memory, bitmap)
    user.PrintWindow(form, memory, 2)                                   # PW_RENDERFULLCONTENT
    gdi.SelectObject(memory, before)
    header = struct.pack('<IiiHHIIiiII', 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)       # BITMAPINFOHEADER, from the top down
    pixels = c.create_string_buffer(width * height * 4)
    gdi.GetDIBits(screen, bitmap, 0, height, pixels, c.create_string_buffer(header, 44), 0)
    gdi.DeleteObject(bitmap)
    gdi.DeleteDC(memory)
    user.ReleaseDC(form, screen)
    Image.frombuffer('RGB', (width, height), pixels, 'raw', 'BGRX', 0, 1).save(path)


def page(form):
    """All visible windows of the page with their texts."""
    return [(window, text) for window, _ in windows(parent=form) if (text := text_of(window))]


def check_wizard(setup, language, messages, words, folder, pictures):
    """Three pages: the folder, the tasks and the summary. Returns what the person reads on the last one."""
    def press(form, label):
        for window, text in page(form):
            if text == label.removesuffix(' >'):       # Newer versions of Inno Setup leave out the arrows of old files.
                send(window, _CLICK)
                return True
        return False

    def title(key):
        return messages[key].replace('[name]', 'Proxy Workbench')

    with wizard(setup, language, folder) as (_, form):
        for number, heading in enumerate(('WizardSelectDir', 'WizardSelectTasks', 'WizardReady')):
            found = wait(lambda: (texts := [text for _, text in page(form)]) and title(heading) in texts and texts, f'page_missing_{language}_{heading}', 20, .2)
            photograph(form, pictures / f'{language}-{number + 1}.png')
            require(messages['ButtonCancel'] in found, f'cancel_missing_{language}', repr(found))
            if heading != 'WizardReady':
                require(press(form, messages['ButtonNext']), f'next_missing_{language}', f'{messages["ButtonNext"]!r} is not in {found!r}')
        summary = next((text for text in found if str(folder) in text), '')
    for expected in (messages['ReadyMemoDir'], messages['ReadyMemoTasks'], words['AddPath'], words['PathGroup']):
        require(expected.rstrip(':：').strip() in summary, f'not_translated_{language}', f'{expected!r} is not in {summary!r}')
    return summary


def installed():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return winreg.QueryValueEx(key, 'Inno Setup: Language')[0]
    except FileNotFoundError:
        return None


def check(setup, pictures):
    disposable(('win32',))
    from build_windows import ISCC_HINTS
    import locale_coverage
    import windows_languages as languages
    require(installed() is None, 'installed_already')
    pictures.mkdir(parents=True, exist_ok=True)
    home = next(Path(hint).parent for hint in ISCC_HINTS if Path(hint).is_file())
    catalogs = {code: values for code, (values, _) in locale_coverage.catalogs(include_partial=True).items()}
    words, english = languages.sentences(catalogs), official(home / 'Default.isl')
    done = []
    with tempfile.TemporaryDirectory(prefix='pwb-lang-', ignore_cleanup_errors=True) as temp:
        app = Path(temp).resolve() / 'Программа'
        for name, code, source in languages.LANGUAGES:
            path = home / source if source == 'Default.isl' else home / 'Languages' / source if source else languages.OWN / f'{code}.isl'
            require(path.is_file(), f'language_missing_{name}', f'This Inno Setup has no {source}')
            check_wizard(setup, name, {**english, **official(path)}, words[code], app, pictures)
            done.append(name)
            print('wizard:', name, file=sys.stderr, flush=True)
        install = [setup, *SILENT, f'/DIR={app}', '/NOICONS', '/MERGETASKS=!addtopath,!desktopicon']
        try:
            for name, _, _ in languages.LANGUAGES[::-1]:
                subprocess.run([*install, f'/LANG={name}'], check=True, timeout=240)
                require(installed() == name, f'installed_in_another_language_{name}', repr(installed()))
                print('installed:', name, file=sys.stderr, flush=True)
            # As the program updates itself. The machines of GitHub have an English Windows.
            subprocess.run([setup, *SILENT, f'/DIR={app}', '/NOICONS', '/LANG=ru'], check=True, timeout=240)
            subprocess.run([*install, '/NOCLOSEAPPLICATIONS', '/NOCANCEL', '/PWBUPDATE=1'], check=True, timeout=240)
            require(installed() == 'en', 'language_of_the_last_time', repr(installed()))
        finally:
            if (app / 'unins000.exe').is_file():
                subprocess.run([app / 'unins000.exe', *SILENT], check=True, timeout=240)
                wait(lambda: not app.exists(), 'program_folder_left', 90)
    require(installed() is None, 'registration_left')
    return dict(ok=True, languages=done, pictures=len(list(pictures.glob('*.png'))), silent_update_language='en')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('setup', type=Path)
    parser.add_argument('pictures', type=Path)
    args = parser.parse_args(argv)
    return finish('Languages of the Windows setup', lambda: check(args.setup.resolve(), args.pictures.resolve()))


if __name__ == '__main__':
    raise SystemExit(main())
