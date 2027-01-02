"""Keep the data folder of an old version for the tests of this source tree.

    python packaging/upgrade/folder.py 4.7.0 WHEEL_FOLDER tests/fixtures/old-data/4.7.0.zip

WHEEL_FOLDER holds the unpacked published wheel. The program runs from there with a home folder of its own, without an update
and without a start at login; `person.py` makes every choice that needs no key store and no desktop. The archive gets the
folder and `seen.json`, what the person saw in the old version. tests/delivery/test_old_data.py opens it with the present source
and compares. A package that changes how something is saved fails there, long before somebody updates.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import person  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
STARTS = 120
#: Not about the person, or about one run of the program only.
#: Runs with the package of the old version: people who have an access through this computer, and what was sent to them. The
#: page opens a port of the router for that, so here the program writes it without a router. With the present source the same
#: words read it again. Arguments: the data folder, `write` or `read`, and the time of the old version.
FRIENDS = r'''
import json, sys, time
from pathlib import Path
data, what, at = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3])
from proxy_workbench.unblock.servers import server
from proxy_workbench.unblock.sharing import friend
found = {}
for name, folder in (('friends', data), ('own devices at home', data / 'unblock' / 'home-exit')):
    sharing = friend.Sharing(folder, clock=lambda: at)
    if what == 'write':
        sharing.settings = friend.Settings(title='Дом', guests=('Мама', 'Брат'), limits=friend.Limits(mb_per_day=700, days=None))
        for guest in sharing.settings.guests:
            sharing.add_guest(guest)
        sharing.plan = server.create_plan('198.51.100.77', cover=sharing.settings.cover, users=list(sharing.guests), now=int(at))
        sharing._apply()
    found[name] = {row['name']: dict(links=sharing.invite(ident)['links'], megabytes=row['limits'].mb_per_day)
                   for ident, row in sharing.guests.items()}
try:
    from proxy_workbench.vpn.peers import PeerStore
except ImportError:
    pass                            # The home computer and the game with a friend came with 4.5.0.
else:
    store = PeerStore(data, clock=lambda: at)
    if what == 'write':
        for preset in ('files', 'desktop'):
            plan = store.preview(preset, label='Брат')
            store.create_invite(plan['confirm'])
    found['peers'] = sorted(json.dumps(row, sort_keys=True) for row in store.status()['peers'])
print(json.dumps(found))
'''
LEFT_OUT = ('.lock', '.log', '.sock', '-wal', '-shm', '.jsonl', 'gui-address.json', 'gui-progress.json', 'gui-job.json')


@contextmanager
def started(source, data, home):
    """The program of this source as a desktop program, on a free port of this computer. Yields its page."""
    data, home = Path(data), Path(home)
    for folder in (data, home):
        folder.mkdir(parents=True, exist_ok=True)
    env = {key: value for key, value in os.environ.items() if not key.startswith(('PROXY_WORKBENCH_', 'PYTHON', 'XDG_', 'APPIMAGE', 'APPDIR'))}
    env.update(HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home / 'Local'), APPDATA=str(home / 'Roaming'), BROWSER='true',
               PYTHONPATH=str(source), PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', PROXY_WORKBENCH_UPDATES='off', PROXY_WORKBENCH_LANG='en',
               PROXY_WORKBENCH_DATA=str(data))
    command = [sys.executable, '-P', '-m', 'proxy_workbench.desktop']
    address = data / 'gui-address.json'
    before = address.read_bytes() if address.is_file() else b''
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen([*command, '--no-browser', '--no-tray', '--no-api', '--no-gateway', '--port', '0'], stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=log, env=env, cwd=home)
        try:
            page, end = None, time.monotonic() + STARTS
            while page is None:
                if process.poll() is not None or time.monotonic() > end:
                    log.seek(0)
                    raise RuntimeError('the program did not start: ' + log.read().decode('utf-8', 'replace')[-2000:])
                time.sleep(.2)
                with suppress(OSError, ValueError, KeyError, person.Refused):
                    if (raw := address.read_bytes()) != before:
                        page = person.Page(json.loads(raw)['port']).open()
                        page.state()
            yield page
            subprocess.run([*command, '--quit'], env=env, cwd=home, timeout=90, check=True, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            process.wait(60)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(30)


def friends(source, data, what, at):
    """Write or read the accesses of other people with the package of this source."""
    env = {key: value for key, value in os.environ.items() if not key.startswith(('PROXY_WORKBENCH_', 'PYTHON'))}
    done = subprocess.run([sys.executable, '-P', '-c', FRIENDS, str(data), what, str(at)], capture_output=True, text=True, encoding='utf-8',
                          timeout=90, env=dict(env, PYTHONPATH=str(source), PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1'), cwd=data)
    if done.returncode:
        raise RuntimeError(done.stderr[-2000:])
    return json.loads(done.stdout)


def calm(page):
    """Nothing may begin by itself when a test opens this folder years later on somebody's computer: no look at his network
    that turns a VPN on, no check of proxies by the clock with a message on his screen, no timetable that is overdue.
    """
    page.act('save_options', strange_on=False, home_off=False, auto=False)
    page.act('watch.every', minutes=0, least=3)
    page.post('/api/schedules/action', action='disable', id='night')


def keep(version, source, out):
    with tempfile.TemporaryDirectory(prefix='pwb-folder-') as work:
        data, home = Path(work, 'data').resolve(), Path(work, 'home').resolve()
        with started(source, data, home) as page:
            refused = person.fill(page, real=False)
            calm(page)
        at = int(time.time())
        others = friends(source, data, 'write', at)
        with started(source, data, home) as page:
            seen = person.see(page)
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for file in sorted(data.rglob('*')):
                name = file.relative_to(data).as_posix()
                if file.is_file() and not file.is_symlink() and not name.endswith(LEFT_OUT) and not name.startswith(('cache/', 'logs/')):
                    archive.write(file, 'data/' + name)
            archive.writestr('seen.json', json.dumps(dict(version=version, at=at, refused=sorted(refused), friends=others, seen=seen), ensure_ascii=False, indent=1, sort_keys=True))
    print(f'{out}: {out.stat().st_size} bytes; not taken by {version}: {sorted(refused) or "nothing"}')


def unpack(archive, folder):
    """The folder of an old version again. Returns what the person saw."""
    with zipfile.ZipFile(archive) as source:
        source.extractall(folder)
    seen = json.loads((Path(folder) / 'seen.json').read_text(encoding='utf-8'))
    shutil.move(Path(folder) / 'seen.json', Path(folder) / 'seen-before.json')
    return seen


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('version')
    parser.add_argument('source', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args(argv)
    keep(args.version, args.source.resolve(), args.out.resolve())


if __name__ == '__main__':
    main()
