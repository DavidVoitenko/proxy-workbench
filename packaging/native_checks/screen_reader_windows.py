"""Go through the page with NVDA and Chrome on a disposable Windows machine, and compare what is spoken.

    python packaging/native_checks/screen_reader_windows.py --out FOLDER

The official installer of NVDA unpacks a portable copy. Nothing is installed. Its log holds every utterance, and the
voice is the silent one. The keys are real ones and go through Windows.
"""
from __future__ import annotations

import argparse
import ast
from contextlib import suppress
import ctypes as c
from ctypes import wintypes as w
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))

import screen_reader
from split_tun import CheckFailed, disposable, finish, require, wait

VERSION = '2026.3.3'
URL = f'https://github.com/nvaccess/nvda/releases/download/release-{VERSION}/nvda_{VERSION}.exe'
SHA256 = '30825468ff67afa161c7be0ba28560faa5a93a16a99f7e374a0f966612aeeb8e'
KEYS = dict(tab=0x09, enter=0x0D, escape=0x1B)
SETTINGS = '''schemaVersion = 13
[general]
	language = {language}
	saveConfigurationOnExit = False
	askToExit = False
	playStartAndExitSounds = False
	showWelcomeDialogAtStartup = False
	loggingLevel = IO
[update]
	autoCheck = False
	askedAllowUsageStats = True
[speech]
	synth = silence
'''
_TEXT = re.compile(r"""(?:^\[|, )('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")(?=, |\]$)""")


def utterance(line):
    """The words of one line of the log: `Speaking ['Connect  button', LangChangeCommand ('en')]`."""
    found = re.match(r'Speaking (\[.*\])\s*$', line)
    return ' '.join(ast.literal_eval(text) for text in _TEXT.findall(found[1])).strip() if found else ''


class Nvda:
    def __init__(self, program, folder, language):
        self.log, self.at, self.button = folder / 'nvda.log', 0, screen_reader.BUTTON[language]
        settings = folder / 'settings'
        settings.mkdir()
        (settings / 'nvda.ini').write_text(SETTINGS.format(language=language), 'utf-8')
        self.process = subprocess.Popen([str(program), '--log-file', str(self.log), '--log-level', '12', '-c', str(settings),
                                         '--lang', language, '--disable-addons'])

    def ready(self):
        wait(lambda: self.log.is_file() and 'NVDA initialized' in self.log.read_text('utf-8', 'replace'), 'nvda_not_ready', 90, .5)

    def _read(self):
        with self.log.open('rb') as stream:
            stream.seek(self.at)
            raw = stream.read()
        raw = raw[:raw.rfind(b'\n') + 1]
        self.at += len(raw)
        return [text for line in raw.decode('utf-8', 'replace').splitlines() if (text := utterance(line))]

    def heard(self, seconds):
        return screen_reader.quiet(self._read, seconds)

    def press(self, key):
        user = c.WinDLL('user32', use_last_error=True)
        for flags in (0, 2):                    # Down and up.
            user.keybd_event(KEYS[key], user.MapVirtualKeyW(KEYS[key], 0), flags, 0)
            time.sleep(.04)

    def close(self):
        self.process.terminate()
        self.process.wait(15)


def nvda(folder):
    """A portable copy from the official installer."""
    installer = folder / 'nvda.exe'
    with urllib.request.urlopen(URL, timeout=120) as reply, installer.open('wb') as stream:
        shutil.copyfileobj(reply, stream)
    require(hashlib.sha256(installer.read_bytes()).hexdigest() == SHA256, 'nvda_changed')
    target = folder / 'portable'
    subprocess.run([str(installer), '--create-portable-silent', '--portable-path', str(target), '--minimal'], timeout=180)
    program = target / 'nvda.exe'
    wait(program.is_file, 'nvda_not_unpacked', 60, .5)
    return program


def chrome():
    for base in ('ProgramFiles', 'ProgramFiles(x86)'):
        path = Path(os.environ.get(base, '')) / 'Google/Chrome/Application/chrome.exe'
        if path.is_file():
            return path
    raise CheckFailed('chrome_missing')


def front(title):
    """Bring the window of the browser to the front. Windows lets only a process that has just got a key do this."""
    user, found = c.WinDLL('user32', use_last_error=True), []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(window, _):
        text = c.create_unicode_buffer(300)
        user.GetWindowTextW(window, text, 300)
        if user.IsWindowVisible(window) and title in text.value:
            found.append(window)
        return True
    user.EnumWindows(look, 0)
    if not found:
        return False
    if user.GetForegroundWindow() != found[0]:
        for flags in (0, 2):                # F15 does nothing anywhere. Alt would open the menu of the browser.
            user.keybd_event(0x7E, 0, flags, 0)
        user.SetForegroundWindow(found[0])
    return user.GetForegroundWindow() == found[0]


def listen(program, language, folder):
    from tests.support.spoken_way import Way
    with tempfile.TemporaryDirectory(prefix='pwb-reader-', ignore_cleanup_errors=True) as work, Way(language) as way:
        work = Path(work)
        reader = Nvda(program, work, language)
        browser = None
        try:
            reader.ready()
            browser = subprocess.Popen([str(chrome()), f'--user-data-dir={work / "chrome"}', '--no-first-run', '--no-default-browser-check',
                                        '--disable-sync', '--disable-background-networking', '--disable-component-update',
                                        f'--lang={language}', '--window-size=1280,900', '--no-proxy-server', f'--app={way.url}'])
            wait(lambda: front('Proxy Workbench'), 'browser_not_in_front', 60, .5)
            time.sleep(3)
            return screen_reader.go(reader, way, language)
        except BaseException:
            shot = str(folder / f'screen-{language}.png').replace("'", "''")
            picture = ('Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[Windows.Forms.SystemInformation]::VirtualScreen;'
                       '$p=New-Object Drawing.Bitmap $b.Width,$b.Height; [Drawing.Graphics]::FromImage($p).CopyFromScreen($b.Location,'
                       f"[Drawing.Point]::Empty,$b.Size); $p.Save('{shot}')")
            subprocess.run(['powershell.exe', '-NoProfile', '-Command', picture], capture_output=True, timeout=60)
            raise
        finally:
            if browser:
                with suppress(OSError, subprocess.SubprocessError):
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(browser.pid)], capture_output=True, timeout=30)
            with suppress(OSError, subprocess.SubprocessError):
                reader.close()
            if reader.log.is_file():
                with suppress(OSError):
                    shutil.copyfile(reader.log, folder / f'nvda-{language}.log')


def run(out):
    disposable(('win32',))
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pwb-nvda-', ignore_cleanup_errors=True) as folder:
        program = nvda(Path(folder))
        records = [listen(program, language, out) for language in screen_reader.LANGUAGES]
    wrong = screen_reader.report(records, out)
    print((out / 'heard.md').read_text('utf-8'), file=sys.stderr)
    require(not wrong, 'not_as_expected', '\n'.join(wrong))
    return dict(ok=True, reader=f'NVDA {VERSION}', languages=list(screen_reader.LANGUAGES), steps=sum(len(record.steps) for record in records))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', type=Path, default=Path(tempfile.gettempdir()) / 'pwb-heard')
    args = parser.parse_args(argv)
    return finish('The page with NVDA', lambda: run(args.out.resolve()))


if __name__ == '__main__':
    raise SystemExit(main())
