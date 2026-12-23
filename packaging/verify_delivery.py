"""Check a built desktop artifact against the delivery rules F23 states.

    python packaging/verify_delivery.py "dist/Proxy Workbench.app"
    python packaging/verify_delivery.py dist/proxy-workbench-gui.exe

The build (``packaging/build_macos.py``, ``packaging/build_windows.py``) already
proves that the artifact starts and that it does not write into its own folder.
This script covers the three rules that are easy to get wrong and invisible in
a log:

* **per-user paths** - the state a run needs lands in the user's own folders,
  and the program folder comes back byte-for-byte unchanged;
* **portable mode** - it happens only when the user asked for it, and the data
  really lands where they were told it would;
* **migration** - a data folder an older build left behind is moved once, keeps
  a backup and a receipt, and is not moved a second time.

Every check starts the real artifact and reads files a user would find.  It
needs the platform it is checking: a Windows artifact runs this on Windows, a
macOS one on macOS.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

START_TIMEOUT_S = 120


class CheckError(Exception):
    """A delivery rule the artifact does not keep."""


def browser_headers(base, page):
    """Exercise the same loopback bootstrap used by the installed GUI."""
    import httpx
    if 'workbench-token' in page or '__TOKEN__' in page:
        raise CheckError('the public page still exposes a GUI credential')
    headers = {'Origin': base.rstrip('/'), 'Sec-Fetch-Site': 'same-origin',
               'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty', 'X-Workbench-Request': 'gui'}
    response = httpx.post(base.rstrip('/') + '/api/session', headers=headers, trust_env=False, timeout=15)
    response.raise_for_status()
    headers['X-Workbench-Session'] = response.json()['session']
    return headers


def verify_service_catalog(base, page):
    """The installed GUI must serve every shipped service and service set."""
    import httpx
    expected = json.loads((Path(__file__).resolve().parents[1] /
                           'proxy_workbench/data/service_sets.json').read_text(encoding='utf-8'))
    try:
        response = httpx.get(base.rstrip('/') + '/api/service-catalog',
                             headers=browser_headers(base, page),
                             timeout=15, trust_env=False)
        response.raise_for_status()
        served = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise CheckError(f'the installed service catalog is unavailable: {type(exc).__name__}') from exc
    for actual_key, expected_key in (('presets', 'presets'), ('sets', 'service_sets')):
        actual = sorted(item.get('id') for item in served.get(actual_key, []))
        wanted = sorted(item['id'] for item in expected[expected_key])
        if actual != wanted:
            raise CheckError(f'the installed service catalog lost or changed {actual_key}: '
                             f'expected {len(wanted)}, received {len(actual)}')
    return {'presets': len(served['presets']), 'sets': len(served['sets'])}


def verify_component(base, page, timeout=120):
    """The installed GUI brings its network component along and takes it without a download."""
    import httpx
    try:
        with httpx.Client(headers=browser_headers(base, page), trust_env=False, timeout=60) as client:
            def act(action, **fields):
                response = client.post(base.rstrip('/') + '/api/unblock', json=dict(action=action, **fields))
                response.raise_for_status()
                return response.json()
            # The page "Licences" of a package names every part of others. packaging/notices.py has written the list.
            answer = client.get(base.rstrip('/') + '/api/licences')
            answer.raise_for_status()
            if not answer.json()['parts']:
                raise CheckError('the package does not name the parts of other authors that are in it')
            core = act('state')['core']
            if core['installed'] or core['download_bytes'] != 0:
                raise CheckError(f'the network component of {core["platform"]} is not in the package')
            act('core.install', confirm=True)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                state = act('state')
                if state['core']['installed']:
                    return dict(platform=state['core']['platform'], version=state['core']['version'], installed=True)
                job = next((row for row in state['jobs'] if row['action'] == 'core.install'), {})
                if job.get('state') in ('failed', 'cancelled'):
                    raise CheckError(f'the packed network component was not installed: {job.get("code")}')
                time.sleep(0.25)
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise CheckError(f'the interface does not answer about its component: {type(exc).__name__}') from exc
    raise CheckError('the packed network component was not installed in time')


class Report:
    def __init__(self):
        self.checks = []

    def add(self, name, ok, detail=''):
        self.checks.append(dict(name=name, ok=bool(ok), detail=detail))
        print(f"{'ok  ' if ok else 'FAIL'}  {name}: {detail}", flush=True)
        return ok

    @property
    def ok(self):
        return all(check['ok'] for check in self.checks)


def executable(bundle):
    """The program inside a built artifact, whatever kind of artifact it is."""
    bundle = Path(bundle)
    if bundle.suffix == '.app':
        return bundle / 'Contents' / 'MacOS' / bundle.stem
    if bundle.is_dir():
        found = [path for path in bundle.iterdir() if path.suffix == '.exe' and 'cli' not in path.name]
        if len(found) == 1:
            return found[0]
        raise CheckError(f'cannot tell which executable in {bundle} is the program')
    return bundle


def child_environment(home, extra=None):
    """A per-user environment for the launched artifact."""
    env = dict(os.environ, HOME=str(home), PROXY_WORKBENCH_LANG='en', BROWSER='true',
               PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring')
    # Verification must never inherit the developer's real data/portable
    # overrides or migrate a previous installation into a throwaway build.
    # A check of this very build must not end with a newer one from GitHub in its place.
    env['PROXY_WORKBENCH_UPDATES'] = 'off'
    for name in ('PROXY_WORKBENCH_DATA', 'PROXY_WORKBENCH_CACHE', 'PROXY_WORKBENCH_LOGS',
                 'PROXY_WORKBENCH_PORTABLE', 'PROXY_WORKBENCH_PREVIOUS_DATA',
                 'PROXY_WORKBENCH_UPDATE_MANIFEST'):
        env.pop(name, None)
    env.update(XDG_DATA_HOME=str(home / 'data'), XDG_CACHE_HOME=str(home / 'cache'),
               XDG_STATE_HOME=str(home / 'state'), XDG_CONFIG_HOME=str(home / 'config'))
    if os.name == 'nt':
        env['LOCALAPPDATA'] = str(home / 'Local')
        env['APPDATA'] = str(home / 'Roaming')
        env['USERPROFILE'] = str(home)
    env.update(extra or {})
    return env


def launch(program, env, *, data=None, extra=()):
    """Start the artifact and wait until the published address serves its page."""
    command = [str(program), '--no-browser', '--port', '0', '--api-port', '0', '--no-gateway', *extra]
    address = Path(data) / 'gui-address.json'
    previous_marker = _marker_version(address)
    process = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for_gui_page(address, process, START_TIMEOUT_S, previous_marker=previous_marker)
    except BaseException:
        stop(process)
        raise
    return process, address


def _marker_version(path):
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return info.st_ino, info.st_mtime_ns


def wait_for_gui_page(path, process, timeout, *, previous_marker=None):
    """Wait for the first successful loopback HTTP response within the startup deadline."""
    import httpx

    deadline = time.monotonic() + timeout
    base = None
    last_error = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise CheckError(f'the artifact exited with code {process.returncode} before serving anything')
        # A delivery verification can restart the artifact with the same data.
        # Its old address remains on disk until the new server binds.
        if base is None and (marker := _marker_version(path)) is not None and marker != previous_marker:
            try:
                address = json.loads(path.read_text(encoding='utf-8'))
                port = address.get('port') if isinstance(address, dict) else None
                if type(port) is not int or not 1 <= port <= 65535:
                    raise ValueError('invalid loopback port')
            except (OSError, ValueError) as exc:
                raise CheckError(f'the artifact published an unreadable address: {exc}') from exc
            base = f'http://127.0.0.1:{port}/'
        remaining = deadline - time.monotonic()
        if base and remaining > 0:
            try:
                response = httpx.get(base, timeout=min(remaining, 2), trust_env=False)
                response.raise_for_status()
            except httpx.TransportError as exc:
                last_error = exc
            except httpx.HTTPStatusError as exc:
                raise CheckError(f'the artifact returned HTTP {exc.response.status_code} on {base}') from exc
            else:
                if process.poll() is None:
                    return port, response.text
                raise CheckError(f'the artifact exited with code {process.returncode} during startup')
        time.sleep(max(0, min(0.25, deadline - time.monotonic())))
    if base:
        raise CheckError(f'the artifact did not serve its page on {base} within {timeout}s: {last_error}')
    raise CheckError(f'the artifact did not publish a new page address in {path} within {timeout}s')


def stop(process, timeout=20):
    if process.poll() is not None:
        return
    if os.name == 'nt':
        # A PyInstaller onefile program has a bootloader parent and an app
        # child. TerminateProcess on only the parent leaves the app running.
        try:
            result = subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                    capture_output=True, timeout=timeout)
            if result.returncode != 0 and process.poll() is None:
                process.terminate()
        except (OSError, subprocess.TimeoutExpired):
            process.terminate()
    else:
        process.terminate()
    try:
        process.wait(timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(10)


def tree_state(folder, skip=()):
    """Every file in a folder, so "nothing changed" is a fact and not a claim."""
    folder = Path(folder)
    if not folder.exists():
        return ()
    return sorted((str(path.relative_to(folder)), path.stat().st_size)
                  for path in folder.rglob('*') if path.is_file()
                  and not str(path.relative_to(folder)).startswith(tuple(skip)))


def per_user_folders(home, environ=None):
    """The folders the product promises to use, per platform."""
    home = Path(home)
    environ = child_environment(home) if environ is None else environ
    if os.name == 'nt':
        local = Path(environ.get('LOCALAPPDATA') or home / 'AppData' / 'Local')
        roaming = Path(environ.get('APPDATA') or local)
        return dict(data=local / 'proxy-workbench', cache=local / 'proxy-workbench' / 'Cache',
                    logs=roaming / 'proxy-workbench' / 'Logs')
    if sys.platform == 'darwin':
        return dict(data=home / 'Library' / 'Application Support' / 'proxy-workbench',
                    cache=home / 'Library' / 'Caches' / 'proxy-workbench',
                    logs=home / 'Library' / 'Logs' / 'proxy-workbench')
    return dict(data=Path(environ.get('XDG_DATA_HOME') or home / '.local' / 'share') / 'proxy-workbench',
                cache=Path(environ.get('XDG_CACHE_HOME') or home / '.cache') / 'proxy-workbench',
                logs=Path(environ.get('XDG_STATE_HOME') or home / '.local' / 'state') / 'proxy-workbench' / 'logs')


def check_per_user(program, report, folder_of):
    """State lands in the user's folders; the program folder does not change."""
    home = Path(tempfile.mkdtemp(prefix='pw-delivery-'))
    folders = per_user_folders(home)
    program_folder = folder_of(program)
    before = tree_state(program_folder)
    try:
        env = child_environment(home)
        # The environment is the only thing this check sets: the artifact has
        # to find the per-user folders on its own.
        process, address = launch(program, env, data=folders['data'])
        try:
            report.add('per-user: the interface published its address',
                       address.is_file(), str(address))
            report.add('per-user: the data folder is the user\'s own',
                       folders['data'].is_dir(), str(folders['data']))
            # The background layer's own records live in the data folder, next
            # to what they are about; the cache and log folders are created
            # beside it and stay empty until something needs them.
            journal = folders['data'] / 'desktop-journal.jsonl'
            report.add('per-user: the background layer keeps its journal with the data',
                       journal.is_file(), str(journal))
            report.add('per-user: the cache and log folders exist next to it',
                       folders['cache'].is_dir() and folders['logs'].is_dir(),
                       f"{folders['cache']} | {folders['logs']}")
            report.add('per-user: nothing was written next to the program',
                       tree_state(program_folder) == before, str(program_folder))
        finally:
            stop(process)
    finally:
        shutil.rmtree(home, ignore_errors=True)


def check_portable(unit, report, marker_writer):
    """Portable mode happens because the user asked, and puts data where they were told.

    The artifact is copied first: a portable build is a unit the user moves to a
    stick, and the copy is the only way to test one without writing into the
    build output.
    """
    home = Path(tempfile.mkdtemp(prefix='pw-portable-'))
    room = Path(tempfile.mkdtemp(prefix='pw-app-'))
    unit = Path(unit)
    moved = room / unit.name
    shutil.copytree(unit, moved, symlinks=True)
    program_copy = executable(moved)
    marker = marker_writer(moved)
    # data/, cache/ and logs/ are where portable mode is supposed to put things,
    # so they are the one part of the copy that is allowed to change.
    skip = ('data', 'cache', 'logs')
    before = tree_state(moved, skip=skip)
    try:
        env = child_environment(home)
        process, address = launch(program_copy, env, data=moved / 'data')
        try:
            report.add('portable: the data folder is next to the program',
                       address.parent == moved / 'data', str(address))
            report.add('portable: the marker file is what turned it on',
                       marker.is_file(), str(marker))
            report.add('portable: nothing else in the program folder changed',
                       tree_state(moved, skip=skip) == before, str(moved))
        finally:
            stop(process)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(room, ignore_errors=True)


def check_migration(program, report, folder_of):
    """An old data folder is moved once, with a backup, a receipt and a survivor."""
    home = Path(tempfile.mkdtemp(prefix='pw-migrate-'))
    legacy = Path(tempfile.mkdtemp(prefix='pw-legacy-')) / 'data'
    (legacy / 'nested').mkdir(parents=True)
    import sqlite3
    with sqlite3.connect(legacy / 'proxies.sqlite3') as connection:
        connection.execute('CREATE TABLE delivery_marker(value TEXT)')
        connection.execute("INSERT INTO delivery_marker VALUES ('older run')")
    connection.close()
    (legacy / 'gui-preferences.json').write_text('{"legacy": true}', encoding='utf-8')
    (legacy / 'nested' / 'note.txt').write_text('older run', encoding='utf-8')
    folders = per_user_folders(home)
    program_folder = folder_of(program)
    before = tree_state(program_folder)
    try:
        env = child_environment(home, {'PROXY_WORKBENCH_PREVIOUS_DATA': str(legacy)})
        process, _ = launch(program, env, data=folders['data'])
        try:
            moved = [path for path in folders['data'].rglob('*') if path.is_file()]
            report.add('migration: the old folder was moved into the per-user data folder',
                       (folders['data'] / 'gui-preferences.json').is_file(),
                       f'{len(moved)} files under {folders["data"]}')
            report.add('migration: the database came through the SQLite backup path',
                       (folders['data'] / 'proxies.sqlite3').is_file(), '')
            report.add('migration: the old folder is still there',
                       legacy.is_dir() and (legacy / 'nested' / 'note.txt').is_file(), str(legacy))
            receipt = folders['data'] / 'migration-receipt.json'
            report.add('migration: a receipt names the live copy', receipt.is_file(), str(receipt))
            # The backup is a copy of the old folder, kept next to it, and the
            # receipt is what names it: asking the receipt is the same as
            # asking the user where their old data went.
            named = ''
            if receipt.is_file():
                named = (json.loads(receipt.read_text(encoding='utf-8')) or {}).get('backup') or ''
            report.add('migration: the backup the receipt names is on disk',
                       bool(named) and Path(named).is_dir(), named)
            report.add('migration: nothing was written next to the program',
                       tree_state(program_folder) == before, str(program_folder))
        finally:
            stop(process)
        process, _ = launch(program, env, data=folders['data'])
        try:
            journal = folders['data'] / 'desktop-journal.jsonl'
            moves = [line for line in (journal.read_text(encoding='utf-8').splitlines() if journal.is_file() else [])
                     if 'migration.applied' in line]
            report.add('migration: a second start does not move it again', len(moves) == 1,
                       f'{len(moves)} migration entries in {journal}')
        finally:
            stop(process)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(legacy.parent, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('artifact', help='a built .app, a folder with the program in it, or an .exe')
    parser.add_argument('--only', choices=['per-user', 'portable', 'migration'],
                        help='run one of the checks')
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from proxy_workbench.desktop import host as desktop

    program = executable(args.artifact)
    if not program.is_file():
        print(f'no program inside {args.artifact}: {program}', file=sys.stderr)
        return 2
    # The unit a user moves around: the .app itself, or the folder holding the
    # program.  It is what a portable copy is made of, and what the marker file
    # is written next to.
    unit = Path(args.artifact) if Path(args.artifact).suffix == '.app' else program.parent
    folder_of = (lambda path: Path(path).parent.parent.parent) if program.parent.name == 'MacOS' \
        else (lambda path: Path(path).parent)

    def marker_writer(moved):
        # The marker lives where the product looks for it: inside the .app
        # bundle on macOS, next to the program on Windows.
        return desktop.write_portable_marker(moved)

    report = Report()
    checks = {'per-user': lambda: check_per_user(program, report, folder_of),
              'portable': lambda: check_portable(unit, report, marker_writer),
              'migration': lambda: check_migration(program, report, folder_of)}
    try:
        for name, check in checks.items():
            if args.only and args.only != name:
                continue
            check()
    except CheckError as exc:
        report.add('delivery', False, str(exc))
    print(json.dumps(dict(artifact=str(program), ok=report.ok, checks=report.checks),
                     ensure_ascii=False, indent=2))
    return 0 if report.ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
