"""Update the published files of old versions to a new one, as a person does, and compare everything he would miss.

    python packaging/upgrade/computer.py choices --new dist/FILE --out report.json 4.3.0 4.5.0 4.6.1 4.7.0
    python packaging/upgrade/computer.py kit --new dist/KIT.zip --out report.json 4.3.0 4.7.0
    python packaging/upgrade/computer.py connection --new dist/FILE --out report.json 4.7.0
    python packaging/upgrade/computer.py own --out report.json 4.3.0 4.6.1

choices     each old version is installed from its published file and used by `person.py`. Then the new file takes its place,
            the same person looks again, makes the choices that are new, and goes back to the old version and forward again.
kit         the same with the portable kit for Windows, which has its data in its own folder.
connection  the same while the old version is connected to a server of our own, with the protections on.
lock        on a Mac: the lock for keys, and a next version that the keychain does not know yet.
own         the old version updates itself from GitHub to the newest published release, by one press on its page.

Only for the machines of GitHub, which are deleted afterwards: it installs programs, writes into the real data folder of the
account, the start at login and the key store. Nothing here speaks to a server of somebody else, except GitHub itself.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, suppress
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
from types import SimpleNamespace
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging'), str(ROOT / 'packaging' / 'native_checks'), str(Path(__file__).resolve().parent)]

import person  # noqa: E402
from proxy_workbench.base.held import remove_tree  # noqa: E402

RELEASES = 'https://github.com/DavidVoitenko/proxy-workbench/releases/download'
STARTS = 120                    # seconds for a page to appear. A first start unpacks itself.
SYSTEM = {'win32': 'windows', 'darwin': 'macos'}.get(sys.platform, 'linux')


class Lost(Exception):
    """Something that has to work after an update does not."""


def require(ok, message):
    if not ok:
        raise Lost(message)


def say(text):
    print(time.strftime('%H:%M:%S'), text, flush=True)


def wait(probe, message, seconds=60, pause=.5):
    end = time.monotonic() + seconds
    while True:
        if found := probe():
            return found
        require(time.monotonic() < end, message)
        time.sleep(pause)


def run(*command, seconds=300, check=True, env=None):
    done = subprocess.run([str(part) for part in command], capture_output=True, text=True, encoding='utf-8', errors='replace',
                          timeout=seconds, stdin=subprocess.DEVNULL, env=env)
    require(not check or not done.returncode, f'{Path(str(command[0])).name} ended with {done.returncode}: '
                                              f'{(done.stdout + done.stderr)[-800:]}')
    return done


# -- the published files -----------------------------------------------------

def published(version, folder, kit=False):
    """The file of this system from the release, after its checksum."""
    if kit:
        name = f'proxy-workbench-{version}-windows-x64-portable-kit.zip'
        return fetched(version, name, folder, name + '.sha256')
    arch = {'amd64': 'x86_64', 'aarch64': 'arm64'}.get(platform.machine().lower(), platform.machine().lower())
    name = {'windows': f'proxy-workbench-{version}-windows-x64-setup.exe', 'macos': f'proxy-workbench-{version}-macos-{arch}.dmg',
            'linux': f'proxy-workbench-{version}-linux-{arch}.AppImage'}[SYSTEM]
    return fetched(version, name, folder, f'SHA256SUMS-macos-{arch}' if SYSTEM == 'macos' else name + '.sha256')


def fetched(version, name, folder, sums):
    file = Path(folder) / name
    if not file.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        for attempt in range(4):
            try:
                with urllib.request.urlopen(f'{RELEASES}/v{version}/{name}', timeout=60) as reply, file.open('wb') as output:
                    shutil.copyfileobj(reply, output)
                with urllib.request.urlopen(f'{RELEASES}/v{version}/{sums}', timeout=60) as reply:
                    rows = [line.split() for line in reply.read().decode('ascii').splitlines()]
                break
            except OSError:
                file.unlink(missing_ok=True)
                if attempt == 3:
                    raise
                time.sleep(10)
        wanted = next(row[0] for row in rows if row and row[-1].lstrip('*').endswith(name))
        with file.open('rb') as source:
            require(hashlib.file_digest(source, 'sha256').hexdigest() == wanted, f'{name} has another checksum')
        say(f'{name}: {file.stat().st_size} bytes, the checksum is right')
    return file


# -- how a person installs and starts it -------------------------------------

class Place:
    """The program on this computer. `put` installs a file over whatever is there, as a person does."""

    kit = False
    apart = False               # Each version has its own copy of the data, and a start at login does not exist.

    def __init__(self, work):
        self.work, self.home = Path(work), Path.home()
        self.process = None

    @property
    def data(self):
        return {'windows': Path(os.environ.get('LOCALAPPDATA', '')) / 'proxy-workbench',
                'macos': self.home / 'Library/Application Support/proxy-workbench'}[SYSTEM]

    def environment(self, **more):
        env = {key: value for key, value in os.environ.items() if not key.startswith(('PROXY_WORKBENCH_', 'PYTHON'))}
        return dict(env, PROXY_WORKBENCH_UPDATES='off', PROXY_WORKBENCH_LANG='en', BROWSER='true', **more)

    def version(self):
        return run(self.terminal, '--version', seconds=180, env=self.environment()).stdout.strip().split()[-1]

    def start(self, *arguments, program=None, env=None):
        """Open it and wait for its page. Returns the page.

        Now and then a start of a version before 4.8 ends with the error below, see `web/documents.py`. A person opens the
        program once more, and so does this. Version 4.8 has to come up the first time.
        """
        try:
            return self._start(*arguments, program=program, env=env)
        except Lost as exc:
            if "has no attribute 'atomic'" not in str(exc) or tuple(map(int, self.version().split('.'))) >= (4, 8):
                raise
            say('the old version ended with its known error at the start; once more')
            with suppress(Lost):                    # Its other parts end a moment later, and nobody is faster than that.
                wait(lambda: not self.running(), 'it does not end', 20)
            self.kill()
            return self._start(*arguments, program=program, env=env)

    def _start(self, *arguments, program=None, env=None):
        require(not self.running(), 'the program of before is still running')
        address = self.data / 'gui-address.json'
        before = address.read_bytes() if address.is_file() else b''
        log = (self.work / 'program.log').open('wb')
        began = time.monotonic()
        self.process = subprocess.Popen([str(program or self.program), '--no-browser', *arguments], stdin=subprocess.DEVNULL, stdout=log,
                                        stderr=log, env=self.environment() if env is None else env, cwd=self.home)
        page = self.page(before, refusing=self.process)
        say(f'the page is there after {time.monotonic() - began:.1f} s on port {page.port}')
        return page

    def page(self, before=b'', seconds=STARTS, refusing=None):
        address = self.data / 'gui-address.json'

        def ready():
            with suppress(OSError, ValueError, KeyError, person.Refused):
                raw = address.read_bytes()
                if raw != before:
                    page = person.Page(json.loads(raw)['port']).open()
                    page.state()
                    return page
            code = refusing.poll() if refusing is not None else None
            require(not code, f'the program ended with {code}:\n' + self.tail())
        try:
            return wait(ready, 'the page did not appear', seconds)
        except Lost as exc:                         # The words of the program are there only now.
            raise Lost(f'{exc}\n{self.tail()}') from None

    def tail(self):
        with suppress(OSError):
            return (self.work / 'program.log').read_text('utf-8', 'replace')[-1500:]
        return ''

    def running(self):
        """Whether the lock of the data folder is held by a program that lives."""
        from proxy_workbench.desktop import host
        layout = SimpleNamespace(data=self.data, portable=False)
        if not self.data.is_dir():
            return False
        # The record of a program that was killed stays in the file, and the next start has to cope with it. So only the locks count.
        lock = host.InstanceLock(layout)
        if not lock.acquire():
            return True
        lock.handle.close()
        return host.interface_holder(layout)

    def quit(self):
        run(self.terminal, '--quit', seconds=120, env=self.environment())
        wait(lambda: not self.running(), 'the program does not end', 60)
        if self.process is not None:
            with suppress(subprocess.TimeoutExpired):
                self.process.wait(30)
            self.process = None

    def kill(self):
        """As the battery does it."""
        if self.process is not None:
            if SYSTEM == 'windows':
                run('taskkill', '/F', '/T', '/PID', self.process.pid, check=False)
            else:
                with suppress(OSError):
                    self.process.send_signal(signal.SIGKILL)
            self.process.wait(30)
            self.process = None

    def programs(self):
        """Everything of ours that runs now, for the log."""
        if SYSTEM == 'windows':
            return run('powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "
                       "'proxy-workbench|mihomo|core.exe' } | ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId) $($_.CommandLine)\" }",
                       check=False).stdout[-1500:]
        return '\n'.join(line for line in run('ps', '-axo', 'pid=,ppid=,command=').stdout.splitlines()
                         if 'roxy-workbench' in line or 'roxy Workbench' in line or 'mihomo' in line)[-1500:]

    def clean(self):
        """A computer that has never seen the program."""
        self.leave()
        for folder in (self.data, self.home / 'Library/Caches/proxy-workbench', self.home / 'Library/Logs/proxy-workbench'):
            try:
                wait(lambda: remove_tree(folder, ignore_errors=True) or not folder.exists(), f'{folder} stays', 30)
            except Lost as exc:
                raise Lost(f'{exc}: {[path.relative_to(folder).as_posix() for path in folder.rglob("*")][:12]}; programs: '
                           + self.programs()) from None


class Windows(Place):
    SILENT = ('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')

    def __init__(self, work):
        super().__init__(work)
        self.folder = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Proxy Workbench'
        self.program, self.terminal = (self.folder / f'proxy-workbench-{kind}.exe' for kind in ('gui', 'cli'))

    def put(self, file, *, over_running=False):
        run(file, *self.SILENT, *(['/PWBQUIT=1'] if over_running else []), seconds=600)

    def login(self):
        """The command that Windows runs after the login, or None."""
        import winreg
        with suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run') as key:
            return winreg.QueryValueEx(key, 'ProxyWorkbench')[0]

    def leave(self):
        if (self.folder / 'unins000.exe').is_file():
            run(self.folder / 'unins000.exe', *self.SILENT, seconds=300)
            wait(lambda: not self.program.exists(), 'the program stays after its removal', 60)
        import winreg
        with suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run', 0,
                                               winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, 'ProxyWorkbench')


class Kit(Windows):
    """The folder that "Extract all" makes out of the ZIP, with the data inside."""

    kit = apart = True

    def __init__(self, work):
        Place.__init__(self, work)
        self.shelf = self.home / 'Downloads'
        self.program = self.terminal = None

    @property
    def data(self):
        return self.program.parent / 'data'

    def put(self, file, *, over_running=False):
        folder = self.shelf / file.stem
        with zipfile.ZipFile(file) as archive:
            archive.extractall(folder)
        self.program, = folder.glob('*/proxy-workbench-gui.exe')
        self.terminal = self.program.with_name('proxy-workbench-cli.exe')

    def login(self):
        return None

    def clean(self):
        for folder in [*self.shelf.glob('proxy-workbench-*'), *self.shelf.glob('.proxy-workbench-*')]:
            remove_tree(folder)


class Mac(Place):
    def __init__(self, work):
        super().__init__(work)
        self.app = Path('/Applications/Proxy Workbench.app')
        self.program = self.terminal = self.app / 'Contents/MacOS/Proxy Workbench'

    def put(self, file, *, over_running=False):
        """Drag it out of the window of the disk image. The Finder asks to close a running program first."""
        if over_running:
            self.quit()
        room = Path(tempfile.mkdtemp(prefix='image-', dir=self.work))
        run('hdiutil', 'attach', '-nobrowse', '-readonly', '-mountpoint', room, file)
        try:
            shutil.rmtree(self.app, ignore_errors=True)
            run('ditto', room / 'Proxy Workbench.app', self.app)
        finally:
            run('hdiutil', 'detach', '-force', room, check=False)

    def login(self):
        import plistlib
        file = self.home / 'Library/LaunchAgents/com.proxy-workbench.desktop.plist'
        return plistlib.loads(file.read_bytes())['ProgramArguments'] if file.is_file() else None

    def leave(self):
        shutil.rmtree(self.app, ignore_errors=True)
        (self.home / 'Library/LaunchAgents/com.proxy-workbench.desktop.plist').unlink(missing_ok=True)


class Linux(Place):
    """Every version is a file of its own in the folder of the downloads, with a folder for its data beside it. Nobody deletes
    the old one before he has seen the new one. A start at login does not exist for such a copy.
    """

    apart = True

    def __init__(self, work):
        super().__init__(work)
        self.folder = self.home / 'Downloads'
        self.program = self.terminal = None

    @property
    def data(self):
        return self.program.with_name(self.program.name + '.profile') / 'data'

    def put(self, file, *, over_running=False):
        self.folder.mkdir(exist_ok=True)
        self.program = self.terminal = self.folder / file.name
        self.program.unlink(missing_ok=True)        # The part that mounts it can live a moment longer and holds the file.
        shutil.copyfile(file, self.program)
        self.program.chmod(0o755)

    def login(self):
        return None

    def clean(self):
        for file in [*self.folder.glob('proxy-workbench-*'), *self.folder.glob('.proxy-workbench-*')]:
            remove_tree(file) if file.is_dir() else file.unlink()


# -- the data folder itself ----------------------------------------------------

#: Written anew at every start, or about the process and not about the person.
PASSING = frozenset(('gui-address.json', 'desktop-instance.lock', 'desktop-journal.jsonl', 'gui-progress.json', 'gui-job.json',
                     'self-update.json', 'version-notice.json', 'desktop-updates.json', 'update-rollout.json', 'desktop-control.sock'))


def folder(data):
    """Every file of the person's, the numbers of rows of the database and the values of the JSON files."""
    found = {}
    for file in sorted(data.rglob('*')):
        name = file.relative_to(data).as_posix()
        if (file.is_symlink() or not file.is_file() or file.name in PASSING or file.suffix in ('.lock', '.log', '.tmp')
                or name.startswith(('cache/', 'logs/', 'Cache/', 'vpn-core/', 'backups/', 'exports/')) or name.endswith(('-wal', '-shm'))):
            continue
        if file.suffix == '.sqlite3':
            with suppress(sqlite3.Error):
                link = sqlite3.connect(f'file:{file.as_posix()}?mode=ro', uri=True)
                try:
                    found[name] = {table: link.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0] for table, in link.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()}
                finally:
                    link.close()
        elif file.suffix == '.json':
            try:
                found[name] = json.loads(file.read_text('utf-8'))
            except ValueError:
                found[name] = 'not readable'
        else:
            found[name] = 'is there'
    return found


def missing_files(before, after):
    """Files, tables and the first two levels of the saved values that are gone. A changed value is the matter of `person`."""
    lost = []
    for name, value in before.items():
        if name not in after:
            lost.append(f'{name}: gone')
        elif type(value) is dict and type(after[name]) is dict:
            if name.endswith('.sqlite3'):
                lost += [f'{name}/{table}: {rows} rows, now {after[name].get(table)}' for table, rows in value.items()
                         if (after[name].get(table) or 0) < rows]
                continue
            for key, inner in value.items():
                if key not in after[name]:
                    lost.append(f'{name}/{key}: gone')
                elif type(inner) is dict and type(after[name][key]) is dict:
                    lost += [f'{name}/{key}/{deep}: gone' for deep in inner if deep not in after[name][key]]
    return lost


# -- the three ways ------------------------------------------------------------

def new_choices(page):
    """The person tries everything in the new version: each saved file is written by it, with the switches that are new."""
    person.fill(page)
    page.act('save_options', must_open=['https://forum.example.com/', 'https://new.example.com/'])
    page.act('add', text=f'vless://{person.UUID}@203.0.113.40:443?security=tls&sni=new.example.com&type=tcp#Added later')
    page.post('/api/settings', **dict(page.get('/api/settings'), attempts=5))


def known_to(before, later):
    """What the new version shows now, as far as the old one has such a thing."""
    if type(before) is not dict or type(later) is not dict:
        return later
    rows = [row for row in before.values() if type(row) is dict]
    like = rows[0] if rows and len(rows) == len(before) else None       # a list of things, such as servers or timetables
    return {name: known_to(before.get(name, like), value) for name, value in later.items()
            if name in before and not (type(before[name]) is str and type(value) is dict) or like is not None and type(value) is dict}


def same_program(place, command):
    """Whether the start at login opens the program that the person uses now."""
    text = command if type(command) is str else ' '.join(command)
    return str(place.program).casefold() in text.casefold()


def check_login(place, seconds=STARTS):
    """Start what the system would start after a login, and see that it comes up with the same data."""
    command = place.login()
    require(command, 'the start at login is gone')
    require(same_program(place, command), f'the start at login opens another program: {command}')
    before = (place.data / 'gui-address.json').read_bytes()
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               env=place.environment(), cwd=place.home)
    place.process = process
    page = place.page(before, seconds)
    place.quit()
    return page.port


def choices(place, new, version, files):
    """One old version: weeks of use, the update, the way back and forward again."""
    report = dict(version=version, lost=[])
    place.clean()
    place.put(published(version, files, place.kit))
    require(place.version() == version, f'the published file says {place.version()}')
    page = place.start()
    try:
        page.act('core.install', confirm=True)
    except person.Refused as exc:
        report['component'] = str(exc)
    report['not_taken'] = person.fill(page)
    place.quit()
    page = place.start()
    before, port = person.see(page), page.port
    place.quit()
    kept = folder(place.data)
    login = place.login()
    say(f'{version}: {len(before["servers"])} servers, start at login: {bool(login)}, {len(kept)} files; '
        f'not taken: {sorted(report["not_taken"]) or "nothing"}')

    place.put(new)
    report['new'] = place.version()
    page = place.start()
    after = person.see(page)
    report['lost'] += ['after the update: ' + line for line in person.lost(before, after)]
    if page.port != port:
        report['lost'].append(f'the page has another address ({port}, now {page.port}), so the browser forgets language and theme')
    place.quit()
    report['lost'] += ['in the folder: ' + line for line in missing_files(kept, folder(place.data))]
    if login:
        try:
            check_login(place)
        except Lost as exc:
            report['lost'].append(f'start at login: {exc}')

    page = place.start()
    new_choices(page)
    later = person.see(page)
    # As the guide says: a version before 4.6 cannot open the lock for keys, on a Mac none before 4.8. Who forgets that finds
    # the servers after the next update, and on Windows this check forgets it.
    early = tuple(map(int, version.split('.'))) < (4, 6)
    forgotten = SYSTEM == 'windows' and early and later['locks'].get('enabled')
    if later['locks'].get('enabled') and not forgotten and (SYSTEM == 'macos' or early):
        page.act('vault.disable')
        later = person.see(page)
    place.quit()
    place.put(published(version, files, place.kit))
    page = place.start()
    back = person.see(page)
    place.quit()
    # An AppImage and a kit have their own data, as they were when the new one came.
    report['lost'] += [f'back in {version}: ' + line for line in person.lost(before if place.apart else known_to(before, later), back)
                       if not (forgotten and line.startswith(('/servers', '/clock/ports')))]
    place.put(new)
    page = place.start()
    report['lost'] += ['forward again: ' + line for line in person.lost(later, person.see(page))]
    place.quit()
    return report


def proxy_of_the_system():
    """The proxy that the browsers of this computer use now, or None."""
    import urllib.request as web
    found = web.getproxies() if SYSTEM != 'linux' else {}
    return found.get('http')


@contextmanager
def server():
    """A server of our own on this machine, with the component that the program itself uses."""
    import release_start
    with release_start.server() as own:
        yield own


def connected(page, seconds=120):
    def probe():
        state = page.state()['session']
        return state if state['phase'] == 'connected' and state['port'] else None
    return wait(probe, 'it does not connect: ' + json.dumps(page.state()['session'])[:600], seconds)


def through(state, own):
    """The page of our server, through the port of the connection."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({'http': f'http://127.0.0.1:{state["port"]}'}))
    with opener.open(own.page, timeout=20) as reply:
        return reply.read(100) == own.text.encode('ascii')


def connection(place, new, version, files):
    """The update comes while the connection runs and its protections are on."""
    report = dict(version=version, lost=[])
    place.clean()
    place.put(published(version, files))
    usual = proxy_of_the_system()
    with server() as own:
        page = place.start()
        page.act('core.install', confirm=True)
        page.act('add', text=own.key('127.0.0.1'))
        page.act('save_options', kill_switch=True, allow_public=False)
        page.act('start', system_proxy=SYSTEM != 'linux')
        state = connected(page)
        require(through(state, own), 'the old version brings another page')
        report['proxy_before'] = proxy_of_the_system()
        began = time.monotonic()
        before = (place.data / 'gui-address.json').read_bytes()
        place.put(new, over_running=True)
        if SYSTEM == 'windows':
            wait(lambda: not place.running(), 'the setup has not closed the program', 60)
        log = (place.work / 'program.log').open('ab')
        old_process = place.process
        place.process = subprocess.Popen([str(place.program), '--no-browser'], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                         env=place.environment(), cwd=place.home)
        page = place.page(before)
        report['page_seconds'] = round(time.monotonic() - began, 1)
        state = connected(page)
        report['connected_seconds'] = round(time.monotonic() - began, 1)
        if old_process is not None:
            old_process.wait(60)
        if not through(state, own):
            report['lost'].append('the connection after the update brings another page')
        if page.state()['options']['kill_switch'] is not True:
            report['lost'].append('the protection against a break is off')
        now = proxy_of_the_system()
        if report['proxy_before'] and now != f'http://127.0.0.1:{state["port"]}':
            report['lost'].append(f'the system uses {now}, the connection has port {state["port"]}')
        page.act('stop')
        wait(lambda: page.state()['session']['phase'] == 'stopped', 'it does not stop', 60)
        if proxy_of_the_system() != usual:
            report['lost'].append(f'the proxy of the system stays {proxy_of_the_system()}, it was {usual}')
        place.quit()
    return report


def own(place, _, version, files):
    """One press on the page of the old version, and GitHub brings the newest release. Only where it replaces itself."""
    report = dict(version=version, lost=[])
    place.clean()
    place.put(published(version, files))
    page = place.start()
    person.fill(page)
    page.post('/api/version-notice', action='self-configure', enabled=True)
    # With a hidden address the program asks GitHub only through its connection, and here is none.
    for wish in (dict(shield='one'), dict(strict_network=False), dict(hide_address=False), dict(kill_switch=False)):
        with suppress(person.Refused):
            page.act('save_options', **wish)
    place.quit()
    env = place.environment()
    env.pop('PROXY_WORKBENCH_UPDATES')
    page = place.start(env=env)
    before = person.see(page)
    address = (place.data / 'gui-address.json').read_bytes()
    with suppress(person.Refused):                  # It may have found the version by itself already.
        page.post('/api/version-notice', action='self-check')

    def ready():
        own_ = page.get('/api/version-notice')['own']
        return own_ if own_['phase'] in ('ready', 'available', 'by_hand') else None
    found = wait(ready, 'it finds no new version: ' + json.dumps(page.get('/api/version-notice')['own']), 180)
    report['found'] = found['version']
    began = time.monotonic()
    page.post('/api/version-notice', action='self-install')
    page = place.page(address, 600)
    status = page.get('/api/version-notice')['own']
    report.update(seconds=round(time.monotonic() - began, 1), now=status['current'], updated=status['updated'])
    require(status['current'] == found['version'], f'it is still {status["current"]}: {status}')
    after = person.see(page)
    report['lost'] += ['after the update by itself: ' + line for line in person.lost(before, after)]
    place.process = None
    place.quit()
    if place.login():
        try:
            check_login(place)
        except Lost as exc:
            report['lost'].append(f'start at login: {exc}')
    return report


def lock(place, new, version, files):
    """Keys that are locked with the keychain of a Mac, and the next version, which the keychain does not know.

    Nobody can answer the question of the system here. So the page has to come up without it, the servers have to stay in their
    file, and they have to be there again for a program that the keychain knows.
    """
    report = dict(version=version, lost=[])
    place.clean()
    place.put(new)
    page = place.start()
    person.add_keys(page)
    report['on'] = page.act('vault.enable')
    require(report['on']['state'] == 'ok', f'the lock does not go on: {report["on"]}')
    place.quit()
    page = place.start()
    before = person.by_name(page)
    require(len(before) == len(person.KEYS.splitlines()), f'{len(before)} servers after a start with the lock')
    place.quit()
    file = place.data / 'unblock/nodes.json'
    sealed = file.read_bytes()
    require(b'vless' not in sealed and b'203.0.113' not in sealed, 'the list is not locked')
    (place.app / 'Contents/Resources/another-build.txt').write_text('x')
    run('codesign', '--force', '--deep', '--sign', '-', place.app)
    began = time.monotonic()
    page = place.start()
    report['page_seconds'] = round(time.monotonic() - began, 1)
    report['after_an_update'] = page.act('vault.status')
    require(time.monotonic() - began < 60, 'the question of the system stops the start')
    if report['after_an_update']['state'] != 'locked':
        report['lost'].append(f'the lock says {report["after_an_update"]}')
    place.quit()
    if file.read_bytes() != sealed:
        report['lost'].append('the locked list was written anew')
    place.put(new)
    page = place.start()
    if (after := person.by_name(page)).keys() != before.keys():
        report['lost'].append(f'servers: {sorted(before)} -> {sorted(after)}')
    report['off'] = page.act('vault.disable')
    if person.by_name(page).keys() != before.keys() or b'vless' not in file.read_bytes():
        report['lost'].append('the list is not open again after the lock went off')
    place.quit()
    return report


WAYS = dict(choices=choices, kit=choices, connection=connection, own=own, lock=lock)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('way', choices=WAYS)
    parser.add_argument('versions', nargs='+')
    parser.add_argument('--new', type=Path, help='the finished file of the new version, or the number of a published one')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    from split_tun import disposable
    disposable(('win32', 'darwin', 'linux'))
    work = Path(tempfile.mkdtemp(prefix='pwb-upgrade-'))
    files = work / 'files'
    new = args.new
    if new is not None and not new.is_file():
        new = published(str(new), files)
    rows = []
    for version in args.versions:
        place = {'windows': Kit if args.way == 'kit' else Windows, 'macos': Mac, 'linux': Linux}[SYSTEM](work)
        say(f'== {args.way}: {version}')
        try:
            row = WAYS[args.way](place, new, version, files)
        except Exception as exc:
            traceback.print_exc()
            row = dict(version=version, lost=[f'{type(exc).__name__}: {exc}'])
            with suppress(Exception):
                print(place.tail())
            with suppress(Exception):
                place.quit()
            place.kill()
        rows.append(row)
        for line in row['lost']:
            say('LOST ' + line)
        times = ', '.join(f'{key.removesuffix("_seconds")} after {row[key]} s' for key in ('page_seconds', 'connected_seconds') if key in row)
        say(f'{version}: {"nothing is lost" if not row["lost"] else str(len(row["lost"])) + " lines"}{times and "; " + times}')
    args.out.write_text(json.dumps(dict(system=SYSTEM, way=args.way, rows=rows), ensure_ascii=False, indent=1), encoding='utf-8')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a', encoding='utf-8') as output:
            output.write(f'### {args.way} on {SYSTEM}\n\n')
            for row in rows:
                output.write(f'- {row["version"]}: {"nothing is lost" if not row["lost"] else ""}\n')
                output.writelines(f'  - {line}\n' for line in row['lost'])
    return int(any(row['lost'] for row in rows))


if __name__ == '__main__':
    raise SystemExit(main())
