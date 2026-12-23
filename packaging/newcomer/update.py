"""The application updates itself on a disposable GitHub machine: the real programs, an imitated release on this machine.

    python packaging/newcomer/update.py --kind setup|portable|appimage --builds DIR --out DIR

`--builds` holds the files of four versions that packaging/newcomer/imitate.py has prepared: 4.0.0, 4.0.1, 4.0.2, which crashes
at its start, and 4.0.3, which stays alive without ever showing its page. Two people live through them. One presses the button, the other only quits the application and starts it again.
Both are connected through a proxy of their own, so that the real system proxy is a part of it. See walk.py for the rest.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

import psutil
from playwright.sync_api import sync_playwright

import walk as w
from walk import WIN, check, run, say

FIRST, NEXT, BROKEN, STUCK = ALL = '4.0.0', '4.0.1', '4.0.2', '4.0.3'
NAMES = {'setup': 'proxy-workbench-{}-windows-x64-setup.exe', 'portable': 'proxy-workbench-{}-windows-x64-portable.zip',
         'appimage': 'proxy-workbench-{}-linux-x86_64.AppImage'}
STARTED = []
UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1'


def inspect(pid):
    """What a process of Windows is waiting for: its windows, its threads and their native stacks."""
    if not WIN:
        return
    import ctypes as c
    from ctypes import wintypes as t
    user, windows = c.WinDLL('user32'), []

    def look(window, _):
        owner = t.DWORD()
        user.GetWindowThreadProcessId(t.HWND(window), c.byref(owner))
        if owner.value == pid:
            text, kind = c.create_unicode_buffer(300), c.create_unicode_buffer(80)
            user.GetWindowTextW(t.HWND(window), text, 300)
            user.GetClassNameW(t.HWND(window), kind, 80)
            windows.append((kind.value, text.value, bool(user.IsWindowVisible(t.HWND(window)))))
        return True
    user.EnumWindows(c.WINFUNCTYPE(t.BOOL, t.HWND, t.LPARAM)(look), 0)
    with contextlib.suppress(psutil.Error):
        item = psutil.Process(pid)
        print('PROCESS', pid, item.exe(), item.cpu_times()[:2], 'windows', windows, 'threads', item.num_threads(), 'parent', item.ppid(), flush=True)
    debugger = Path(r'C:\Program Files (x86)\Windows Kits\10\Debuggers\x64\cdb.exe')
    if debugger.exists():
        text = run(debugger, '-pv', '-p', pid, '-c', '~*k 25;q', timeout=120)[1]
        print('\n'.join(line for line in text.splitlines() if '!' in line or 'Id:' in line)[:6000], flush=True)


class GitHub(ThreadingHTTPServer):
    """The answers of GitHub at the address that imitate.py has put into the builds."""
    daemon_threads = True

    def __init__(self, files):
        self.files, self.version, self.wrong, self.log = files, FIRST, False, []
        self.sums = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
        super().__init__(('127.0.0.1', 8123), Answers)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def handle_error(self, *_):
        pass


class Answers(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def reply(self, code, body=b'', **headers):
        self.send_response(code)
        for key, value in {'Content-Length': str(len(body)), **headers}.items():
            self.send_header(key.replace('_', '-'), value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        hub, name = self.server, self.path.rsplit('/', 1)[1]
        hub.log.append((round(time.time() - w.START, 1), self.path, self.headers.get('Range')))
        if self.path == '/api/latest':
            return self.reply(200, json.dumps(dict(tag_name='v' + hub.version, draft=False, prerelease=False, body='What is new')).encode())
        if name == 'SHA256SUMS':
            return self.reply(200, ''.join(f'{"0" * 64 if hub.wrong else digest}  {file}\n' for file, digest in hub.sums.items() if hub.version in file).encode())
        file = next((path for path in hub.files if path.name == name), None)
        if file is None:
            return self.reply(404)
        if self.path.startswith('/releases/'):
            return self.reply(302, Location=f'http://127.0.0.1:8123/store/{name}')
        start = int((self.headers.get('Range') or 'bytes=0-')[6:-1])
        size = file.stat().st_size
        self.send_response(206 if start else 200)
        self.send_header('Content-Length', str(size - start))
        if start:
            self.send_header('Content-Range', f'bytes {start}-{size - 1}/{size}')
        self.end_headers()
        with file.open('rb') as stream:
            stream.seek(start)
            with contextlib.suppress(OSError):
                shutil.copyfileobj(stream, self.wfile, 1 << 20)


class Copy(w.App):
    """One installed copy of the application."""

    def __init__(self, kind, files, folder):
        self.kind, self.files = kind, {version: next(path for path in files if version in path.name) for version in ALL if any(version in path.name for path in files)}
        self.folder = folder
        if kind == 'setup':
            self.program, self.cli = folder / 'proxy-workbench-gui.exe', folder / 'proxy-workbench-cli.exe'
            data = Path(os.environ['LOCALAPPDATA']) / 'proxy-workbench'
        elif kind == 'portable':
            self.program, self.cli = folder / 'proxy-workbench-gui.exe', folder / 'proxy-workbench-cli.exe'
            data = folder / 'data'
        else:
            self.program = self.cli = folder / self.files[FIRST].name      # As it was downloaded, with the version in the name.
            data = folder / (self.program.name + '.profile') / 'data'
        super().__init__([self.program], data)

    def install(self):
        shutil.rmtree(self.folder, ignore_errors=True)
        shutil.rmtree(self.data, ignore_errors=True)
        file = self.files[FIRST]
        if self.kind == 'setup':
            code, _, error = run(file, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={self.folder}', timeout=300)
        elif self.kind == 'portable':
            self.folder.mkdir(parents=True)
            with zipfile.ZipFile(file) as archive:
                archive.extractall(self.folder)
            code, _, error = run(self.cli, '--portable', timeout=120)
        else:
            self.folder.mkdir(parents=True)
            shutil.copyfile(file, self.program)
            self.program.chmod(0o755)
            code, error = 0, ''
        return check(f'{self.kind}: {FIRST} is installed', code == 0 and self.version() == FIRST, f'{code} {error[-200:]} {self.listing()}')

    def version(self):
        text = run(self.cli, '--version', timeout=120)[1]
        return next((version for version in ALL if version in text), text[-80:])

    def listing(self):
        return sorted(path.name for path in self.folder.iterdir()) if self.folder.exists() else []

    def clean(self, name, later=False):
        """Nothing of an exchange is left beside the program. What an update leaves goes with the start after it."""
        left = [item for item in self.listing() if item.startswith('.') or item.endswith(('.old', '.new', '.tmp', '.part'))]
        if WIN and not later:               # The old program still runs while the new one shows its page, so its file goes with the next start.
            left = [item for item in left if item != f'.{self.program.name}.update']
        more = sorted(path.name for path in (self.data / 'cache/self-update').glob('*')) if (self.data / 'cache/self-update').exists() else []
        return check(f'{name}: the program folder is tidy', not left, f'{self.listing()}, cache {more}')

    def gone(self, seconds):
        begun = time.time()
        for item in STARTED:                    # One that has ended waits here for its parent.
            item.poll()
        while (left := self.family()) and time.time() - begun < seconds:
            for item in STARTED:
                item.poll()
            time.sleep(.3)
        rows = []
        for item in left:
            with contextlib.suppress(psutil.Error):
                rows.append((item.pid, item.ppid(), item.status(), round(time.time() - item.create_time()), ' '.join(item.cmdline())[-120:]))
        return rows, time.time() - begun

    def quit(self, name):
        begun = time.time()
        code, text, error = run(*self.command, '--quit', timeout=300, env=self.env)
        left, _ = self.gone(100)
        if not check(f'{name}: the application ends', not left, f'{code}, {time.time() - begun:.1f} s, left {left}'):
            w.desktop_picture('stays-' + name.replace(' ', '-'))
            for pid, *_ in left:
                inspect(pid)


class Page(w.Page):
    """Also learns what the application says about its version."""

    def __init__(self, app):
        self.own = {}
        super().__init__(app)

    def learn(self, response):
        super().learn(response)
        if response.url.endswith('/api/version-notice'):
            with contextlib.suppress(Exception):
                own = response.json().get('own')
                if not own:
                    return
                if (own.get('phase'), own.get('version'), own.get('code')) != (self.own.get('phase'), self.own.get('version'), self.own.get('code')):
                    say('       update:', {key: own.get(key) for key in ('kind', 'current', 'phase', 'version', 'code', 'auto', 'updated')})
                self.own = own

    def until(self, test, seconds):
        begun = time.time()
        while time.time() - begun < seconds:
            with contextlib.suppress(Exception):
                if test():
                    return time.time() - begun
            with contextlib.suppress(Exception):
                self.page.wait_for_timeout(200)
        return None

    def ask(self):
        """The page asks for the state of the update when its settings are opened."""
        with contextlib.suppress(Exception):
            self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")

    def offered(self, seconds, *phases):
        def there():
            if time.time() - self.asked > 1.5:
                self.asked = time.time()
                self.ask()
            return self.own.get('phase') in phases
        self.asked = 0
        return self.until(there, seconds)


def instance(url):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(url, method='HEAD'), timeout=2) as reply:
            return reply.headers.get('X-Workbench-Instance')
    except Exception:
        return None


def settings(page):
    options = dict(page.state.get('options') or {})
    return options, sorted(node['name'] for node in page.state.get('nodes', []) if node['source'] != 'public')


def database(copy):
    with contextlib.closing(sqlite3.connect((copy.data / 'proxies.sqlite3').as_uri() + '?mode=ro', uri=True)) as base:
        return base.execute('pragma quick_check').fetchone()[0], base.execute('pragma user_version').fetchone()[0]


def alive(copy, page, name, version, kept):
    """The connection that was on is on again, in this version, with the same data at the same address."""
    if not page.connected(f'{name}', 90, 1, ('connected',)):
        return
    check(f'{name}: the page belongs to {version}', page.own.get('current') == version and copy.version() == version, f'page {page.own.get("current")}, program {copy.version()}')
    check(f'{name}: the system proxy points to it', w.system.port(w.system.read()) == page.state['session'].get('port'), f'{w.system.port(w.system.read())}')
    served = w.SELLER.served
    w.programs(w.at_home, name)
    check(f'{name}: the programs go through the own proxy', w.SELLER.served > served, f'{w.SELLER.served - served} connections')
    now = settings(page)
    check(f'{name}: settings and proxies are kept', now == kept, 'the same' if now == kept else f'{w.difference(kept[0], now[0])} {kept[1]} {now[1]}')
    check(f'{name}: the database is whole', database(copy)[0] == 'ok', database(copy))


def begin(copy, name):
    """A copy with a proxy of the person, connected."""
    if not copy.install() or not copy.start('--no-browser'):
        return None
    page = Page(copy)
    page.open()
    page.click('#first-run-unblock', 1.5)
    w.paste(page, f'127.0.0.1:{w.SELLER.port}:buyer:good-pass')
    if not page.connected(f'{name}: at first', 180, 1):
        return None
    return page


def press(copy, page, name, version, expected, kept):
    """One press of the button. `version` is what is offered, `expected` what has to run afterwards."""
    page.offered(5, 'ready', 'available')
    header = page.page.locator('#version-notice button')
    say('       button at the top:', header.inner_text() if header.count() and header.is_visible() else 'not visible')
    page.page.goto(copy.url + '#help')
    page.page.wait_for_timeout(1000)
    button = page.page.locator('#version-settings button', has_text='Обновить сейчас')
    page.shot(f'{name}-before-the-press')
    if not check(f'{name}: the button is there', button.count() and button.is_visible(), page.text('#version-settings')[:300]):
        return
    before, begun, old = instance(copy.url), time.time(), copy.process
    marks = {}

    def look():
        now = instance(copy.url)
        if now != before:
            marks.setdefault('down', time.time() - begun)
        if now and now != before:
            marks.setdefault('up', time.time() - begun)
        return 'up' in marks
    button.click()
    page.page.wait_for_timeout(600)
    page.shot(f'{name}-while-it-works')
    say('       the page says:', page.text('#version-details')[:200], '|', page.text('#self-update-status')[:200])
    took = page.until(look, 600)
    if not check(f'{name}: the application is back at the same address', took is not None, f'closed after {marks.get("down", 0):.1f} s, open again after {marks.get("up", 0):.1f} s, {copy.url}'):
        say('       processes', [item.info['name'] for item in copy.family()], copy.version(), copy.listing())
        w.desktop_picture(name)
        return
    page.until(lambda: page.own.get('current') == expected and page.page.locator('#version-settings').count(), 40)
    page.ask()
    page.page.wait_for_timeout(1500)
    say('       told once:', page.text('#pw-toaster')[:200])
    page.shot(f'{name}-after')
    say('       the page says:', page.text('#self-update-status')[:300])
    with contextlib.suppress(subprocess.TimeoutExpired):
        old.wait(120)
    check(f'{name}: the old process has ended', old.poll() is not None, f'code {old.poll()}')
    page.page.goto(copy.url + '#unblock')
    page.page.wait_for_timeout(1500)
    alive(copy, page, name, expected, kept)
    say(f'       connected again {time.time() - begun:.1f} s after the press')
    copy.clean(name)


@w.stage('A person who presses the button')
def presses(copy, github):
    github.version, github.wrong = NEXT, True
    page = begin(copy, 'press')
    if page is None:
        return None
    kept = settings(page)
    took = page.offered(90, 'available', 'ready')
    page.until(lambda: page.offered(2, 'available') is not None and page.own.get('code'), 90)
    say('       asked', github.log[-6:])
    check('a wrong checksum is refused', page.own.get('code') == 'wrong_checksum' and page.own.get('phase') == 'available' and copy.version() == FIRST, f'{took and round(took, 1)} s: {page.own}')
    check('the refused file is deleted', not [path for path in copy.data.rglob('proxy-workbench-4*')] and not [path for path in (copy.data.parent / 'cache').rglob('proxy-workbench-4*')])
    page.page.goto(copy.url + '#help')
    page.page.wait_for_timeout(1500)
    say('       the page says:', page.text('#self-update-status')[:300])
    page.shot('press-wrong-checksum')
    github.wrong = False
    press(copy, page, 'the press', NEXT, NEXT, kept)
    copies = sorted(path.name for path in (copy.data / 'backups').glob('*')) if (copy.data / 'backups').exists() else []
    check('a copy of the data was made before', any(f'before-update-{FIRST}' in name for name in copies), copies)

    for version, title in ((BROKEN, 'A new version that crashes'), (STUCK, 'A new version that lives and never shows its page')):
        say('=====', title)
        name = 'the crash' if version == BROKEN else 'the stuck one'
        github.version = version
        page.page.goto(copy.url + '#help')
        page.page.wait_for_timeout(1500)
        button = page.page.locator('#version-settings button', has_text='Проверить сейчас')
        if button.count():
            button.click()
        page.offered(30, 'available')
        press(copy, page, name, version, NEXT, kept)
        page.ask()
        page.page.wait_for_timeout(1000)
        check(f'{name}: the page says that it did not start', page.own.get('code') == 'does_not_start', page.own)
        page.page.goto(copy.url + '#help')
        page.page.wait_for_timeout(1500)
        say('       the page says:', page.text('#self-update-status')[:300])
        page.shot(f'press-{version}-help')
    return page


@w.stage('The end of that copy')
def leave(copy, page):
    page.page.goto(copy.url + '#unblock')
    page.page.wait_for_timeout(1000)
    page.off()
    copy.quit('the end')
    w.restored('at the end the settings are as before', 15)
    if copy.kind == 'setup':
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as key:
            check('Windows lists one program, with its new version', winreg.QueryValueEx(key, 'DisplayVersion')[0] == copy.version(), winreg.QueryValueEx(key, 'DisplayVersion')[0])
        code, _, _ = run(copy.folder / 'unins000.exe', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', timeout=300)
        begun = time.time()
        while copy.folder.exists() and time.time() - begun < 90:
            time.sleep(.5)
        check('uninstalled: the folder is gone', code == 0 and not copy.folder.exists(), f'{code}, {time.time() - begun:.1f} s, {copy.listing()}')
        listed = True
        try:
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL).Close()
        except FileNotFoundError:
            listed = False
        check('uninstalled: Windows no longer lists it', not listed)
        shortcuts = [str(path) for path in (Path(os.environ['APPDATA']) / 'Microsoft/Windows/Start Menu/Programs').rglob('*Proxy Workbench*')]
        check('uninstalled: no shortcut is left', not shortcuts, shortcuts)
        w.restored('uninstalled: the settings are as before', 5)
    else:
        copy.clean('the end')


@w.stage('A person who only quits the application')
def quits(copy, github):
    github.version, github.wrong = NEXT, False
    page = begin(copy, 'quit')
    if page is None:
        return
    kept, served = settings(page), w.SELLER.served
    took = page.offered(180, 'ready')
    check('found and downloaded in the background', took is not None, f'{took and round(took, 1)} s, {w.SELLER.served - served} connections through the own proxy, {github.log[-4:]}')
    page.page.goto(copy.url + '#help')
    page.page.wait_for_timeout(1500)
    say('       the page says:', page.text('#self-update-status')[:300])
    page.shot('quit-ready')
    address = copy.url
    copy.quit('the quit')
    check('installed by the quit', copy.version() == NEXT, f'{copy.version()} {copy.listing()}')
    w.restored('after the quit the settings are as before', 15)

    # The next question comes after a day. This day is over.
    state = copy.data / 'self-update.json'
    row = json.loads(state.read_text('utf-8'))
    row['checked_at'] = int(time.time()) - 2 * 86400
    state.write_text(json.dumps(row), 'utf-8')
    github.version = BROKEN
    copy.start('--no-browser')
    check('the same address as before the update', copy.url == address, f'{address} {copy.url}')
    page.open()
    alive(copy, page, 'started again', NEXT, kept)
    copy.clean('started again', later=True)

    say('=====', 'A broken version, installed by a quit')
    took = page.offered(180, 'ready')
    check('the broken version is downloaded', took is not None, page.own)
    copy.quit('the quit with the broken version')
    check('the broken version is installed', copy.version() == BROKEN, copy.version())
    begun = time.time()
    for attempt in range(1, 6):
        process = subprocess.Popen([str(copy.program), '--no-browser'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=copy.env)
        STARTED.append(process)
        copy.process, up, once = process, None, time.time()
        while time.time() - once < 60 and not (up := instance(copy.url)):
            time.sleep(.25)
        say(f'       start {attempt}: page {bool(up)}, program ended with {process.poll()}, {time.time() - once:.1f} s')
        if up:
            break
        if process.poll() is None:
            w.desktop_picture(f'broken-start-{attempt}')
            say('       still there:', [item.info['name'] for item in copy.family()])
            for item in copy.family():                          # A person closes the window of the error.
                with contextlib.suppress(psutil.Error):
                    item.kill()
    check('the old version is back after one start', bool(up) and copy.version() == NEXT and attempt == 1, f'start {attempt}, {time.time() - begun:.1f} s, {copy.version()}')
    page.open()
    page.ask()
    alive(copy, page, 'the old version', NEXT, kept)
    check('the page says why', page.own.get('code') == 'does_not_start', page.own)
    page.off()
    copy.quit('the end of the second person')
    w.restored('the second person: the settings are as before', 15)


@w.stage('A computer that is switched off without a quit')
def login(copy, github):
    github.version, github.wrong = NEXT, False
    page = begin(copy, 'login')
    if page is None:
        return
    kept = settings(page)
    took = page.offered(180, 'ready')
    check('login: downloaded', took is not None, page.own)
    w.power_cut(copy)
    begun, before = time.time(), copy.url
    STARTED.append(subprocess.Popen([str(copy.program), '--background', '--no-browser'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=copy.env))
    up = page.until(lambda: instance(before), 300)
    check('login: the new version starts instead of the old one', up is not None and copy.version() == NEXT, f'{time.time() - begun:.1f} s, {copy.version()}')
    page.open()
    alive(copy, page, 'login', NEXT, kept)
    page.off()
    copy.quit('the end of the third person')
    w.restored('the third person: the settings are as before', 15)
    copy.start('--no-browser')
    copy.clean('the third person', later=True)
    copy.quit('the very end')


def busy():
    """Who takes the processor, once in five seconds."""
    psutil.cpu_percent()
    before = {}
    while True:
        time.sleep(5)
        now, rows = {}, []
        for item in psutil.process_iter(['pid', 'name', 'cpu_times']):
            times = item.info['cpu_times']
            if times and item.info['pid']:
                key = item.info['pid'], item.info['name']
                now[key] = times.user + times.system
                if key in before and now[key] - before[key] > .25:
                    rows.append((round((now[key] - before[key]) / 5, 2), *key))
        before = now
        say('       cpu', psutil.cpu_percent(), 'memory', psutil.virtual_memory().percent, sorted(rows, reverse=True)[:6])


if __name__ == '__main__':
    threading.Thread(target=busy, daemon=True).start()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--kind', choices=NAMES, required=True)
    parser.add_argument('--builds', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--only', choices=('presses', 'quits', 'login'), help='one of the three people')
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        parser.error('This changes the proxy settings of the user. Only for disposable GitHub machines.')
    w.OUT = args.out.resolve()
    w.OUT.mkdir(parents=True, exist_ok=True)
    found = {version: next(args.builds.resolve().rglob(NAMES[args.kind].format(version)), None) for version in ALL}
    files = [found[version] or found[NEXT] for version in ALL] if args.only else list(found.values())
    say('builds', [(path.name, path.stat().st_size) for path in files])
    w.system = (w.Windows if WIN else w.Linux)()
    w.BEFORE, w.SELLER = w.system.read(), w.Seller()
    w.SELLER.start()
    github = GitHub(files)
    home = Path(os.environ['LOCALAPPDATA']) / 'Programs' if WIN else Path.home() / 'Applications'
    with sync_playwright() as playwright:
        w.playwright = playwright
        w.HOME = w.direct()
        copy = Copy(args.kind, files, home / 'Proxy Workbench')
        if args.only in (None, 'presses') and (page := presses(copy, github)) is not None:
            leave(copy, page)
        for index, story in enumerate((quits, login)):
            if args.only not in (None, story.__name__):
                continue
            for item in copy.family():
                with contextlib.suppress(psutil.Error):
                    item.kill()
            time.sleep(1)
            copy = Copy(args.kind, files, home / f'Proxy Workbench {index + 2}')
            story(copy, github)
            if copy.kind == 'setup' and (copy.folder / 'unins000.exe').exists():
                with contextlib.suppress(Exception):
                    copy.quit('before the uninstaller')
                    run(copy.folder / 'unins000.exe', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', timeout=300)
                    time.sleep(5)
    for name in ('self-update.json',):
        with contextlib.suppress(OSError):
            shutil.copy(copy.data / name, w.OUT)
    bad = [row for row in w.checks if not row['ok']]
    (w.OUT / 'checks.json').write_text(json.dumps(w.checks, ensure_ascii=False, indent=1), 'utf-8')
    say(f'===== {len(w.checks) - len(bad)} good, {len(bad)} bad')
    for row in bad:
        say('BAD', row['name'], '|', row['detail'][:400])
    sys.stdout.flush()
    os._exit(1 if bad else 0)
