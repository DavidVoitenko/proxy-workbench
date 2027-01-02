"""An update by the program itself that goes wrong: a full disk, and a computer that goes off in the middle.

    python packaging/upgrade/broken.py --new dist/FILE --out broken.json 4.3.0 4.7.0 new

The published program of an old version is installed and used by `person.py`. Its own updater, taken from the published wheel
of the same version, then puts the new file in its place. Here the file comes from this machine instead of GitHub, and that is
the only difference. `new` stands for the updater of this source tree: it will bring the version after the next one.

    whole       nothing disturbs it, and the time is taken
    off         the updater and everything that it has started are killed at several moments of that time
    no room     the disk with the data, then the one with the program has no room left (Linux: a small disk in the memory,
                Windows: a small virtual disk)

After each of them the person opens the program in the usual way. It has to start, as the old or as the new version, and every
choice has to be there.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))

from computer import (  # noqa: E402
    ROOT, SYSTEM, Linux, Lost, Windows, fetched, published, remove_tree, require, run, say, wait,
)
import person  # noqa: E402

MOMENTS = (.03, .12, .25, .4, .55, .7, .82, .93)
#: Runs with the package of the old version alone. The state is the one of a finished download, and the press follows.
DRIVER = r'''
import hashlib, shutil, sys, time
from pathlib import Path
data, cache, kind, target, suffix, new, version, current = sys.argv[1:9]
from proxy_workbench.desktop.updates import self_install, self_update
place = self_install.Installation(kind, Path(target), suffix)
updater = self_update.SelfUpdate(Path(data), Path(cache), place=place, current=current)
name = place.file(version)
updater.folder.mkdir(parents=True, exist_ok=True)
shutil.copyfile(new, updater.folder / name)
digest = hashlib.sha256((updater.folder / name).read_bytes()).hexdigest()
updater._save(ready=dict(version=version, file=name, digest=digest, by_hand=False), version=version)
updater._now = True
if not updater.hold():
    sys.exit('the updater does not want to')
print('ready', flush=True)
sys.stdin.readline()
updater.finish(['--no-browser'])
print('done', (updater._state.get('failed') or {}).get('code', ''), flush=True)
'''


def source_of(version, work):
    """The folder from which the updater is taken."""
    if version == 'new':
        return ROOT
    folder = work / f'package-{version}'
    if not folder.is_dir():
        name = f'proxy_workbench-{version}-py3-none-any.whl'
        with zipfile.ZipFile(fetched(version, name, work / 'files', name + '.sha256')) as wheel:
            wheel.extractall(folder)
    return folder


class Updater:
    """The old updater in a process of its own. `meanwhile` runs when the download is complete and nothing is replaced yet."""

    def __init__(self, place, source, new, version, current, meanwhile=lambda: None):
        kind, suffix = ('windows-setup', 'windows-x64-setup.exe') if SYSTEM == 'windows' else (
            'appimage', 'linux-x86_64.AppImage' if os.uname().machine == 'x86_64' else 'linux-arm64.AppImage')
        cache = place.data / ('Cache' if SYSTEM == 'windows' else 'cache')
        self.place, self.meanwhile = place, meanwhile
        self.command = [sys.executable, '-P', '-c', DRIVER, place.data, cache, kind, place.program, suffix, new, version, current]
        self.env = dict(place.environment(), PYTHONPATH=str(source), PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')

    def __enter__(self):
        self.log = (self.place.work / 'updater.log').open('wb')
        self.process = subprocess.Popen([str(part) for part in self.command], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=self.log, env=self.env, cwd=self.place.work, text=True,
                                        start_new_session=SYSTEM != 'windows')
        line = self.process.stdout.readline()
        require(line == 'ready\n', 'the updater does not begin: ' + self.said())
        self.meanwhile()
        self.process.stdin.write('\n')
        self.process.stdin.close()
        self.process.stdin = None                   # `communicate` would write to it once more.
        self.began = time.monotonic()
        return self

    def said(self):
        return (self.place.work / 'updater.log').read_text('utf-8', 'replace')[-1200:]

    def rest(self):
        """To its end. Returns the reason why it gave up, empty after an update."""
        out = self.process.communicate(timeout=600)[0]
        require(self.process.returncode == 0 and 'done' in out, f'the updater ended with {self.process.returncode}: {self.said()}')
        return out.split('done', 1)[1].strip()

    def off(self):
        """The power goes. Everything that it has started goes with it."""
        if SYSTEM == 'windows':
            run('taskkill', '/F', '/T', '/PID', self.process.pid, check=False)
        else:
            with suppress(OSError):
                os.killpg(self.process.pid, signal.SIGKILL)
        # A program that was being started at this very moment shows itself a little later.
        quiet, end = 0, time.monotonic() + 30
        while quiet < 4 and time.monotonic() < end:
            quiet = 0 if self.sweep() else quiet + 1
            time.sleep(.5)
        with suppress(subprocess.TimeoutExpired):
            self.process.wait(30)

    def sweep(self):
        """Kill what runs of ours. Returns whether there was anything."""
        if SYSTEM == 'windows':
            names = {line.split('"')[1] for line in run('tasklist', '/NH', '/FO', 'CSV').stdout.splitlines() if line.startswith('"proxy-workbench-')}
            for name in names:
                run('taskkill', '/F', '/T', '/IM', name, check=False)
            return bool(names)
        # The file that mounts itself, and the program in there. Their words do not say it, the file that runs does.
        found = []
        for process in Path('/proc').glob('[0-9]*'):
            with suppress(OSError):
                if os.readlink(process / 'exe').startswith((str(self.place.program.parent), '/tmp/.mount_')):
                    found.append(int(process.name))
                    os.kill(found[-1], signal.SIGKILL)
        return bool(found)

    def __exit__(self, *_):
        self.process.stdout.close()
        self.log.close()


def looks_right(place, before, versions, lost, when):
    """The person opens the program. Returns the version that has come up."""
    try:
        require(place.program.is_file(), f'the program is gone: {[path.name for path in place.program.parent.iterdir()]}')
        now = place.version()
        require(now in versions, f'it says {now!r}')
        page = place.start()
        lost += [f'{when}: {line}' for line in person.lost(before, person.see(page))]
        place.quit()
        return now
    except (Lost, OSError, subprocess.SubprocessError) as exc:
        lost.append(f'{when}: {exc}')
        place.kill()
        return 'nothing'


def used(place, version, files):
    """The published program after weeks of use. Returns what the person sees and a copy of the folder."""
    place.clean()
    place.put(published(version, files))
    page = place.start()
    with suppress(person.Refused):
        page.act('core.install', confirm=True)
    person.fill(page)
    place.quit()
    page = place.start()
    before = person.see(page)
    place.quit()
    copy = place.work / 'folder-of-before'
    remove_tree(copy, ignore_errors=True)
    shutil.copytree(place.data, copy, symlinks=True)
    return before, copy


def again(place, version, files, copy):
    """The same computer as before the update."""
    place.put(published(version, files))
    for item in list(place.data.iterdir()):
        remove_tree(item) if item.is_dir() and not item.is_symlink() else item.unlink()
    shutil.copytree(copy, place.data, symlinks=True, dirs_exist_ok=True)


@contextmanager
def small_disk(folder, megabytes):
    """`folder` lies on a disk of its own with this much room. What was in it is there again."""
    kept = Path(tempfile.mkdtemp(prefix='kept-'))
    shutil.copytree(folder, kept / 'it', symlinks=True)
    for item in list(folder.iterdir()):
        remove_tree(item) if item.is_dir() and not item.is_symlink() else item.unlink()
    if SYSTEM == 'windows':
        disk = kept / 'small.vhdx'
        script = kept / 'on.txt'
        script.write_text(f'create vdisk file="{disk}" maximum={megabytes} type=fixed\nselect vdisk file="{disk}"\nattach vdisk\n'
                          f'create partition primary\nformat fs=ntfs quick\nassign mount="{folder}"\n', encoding='mbcs')
        run('diskpart', '/s', script)
    else:
        run('sudo', 'mount', '-t', 'tmpfs', '-o', f'size={megabytes}m,uid={os.getuid()},gid={os.getgid()},mode=700', 'tmpfs', folder)
    try:
        shutil.copytree(kept / 'it', folder, symlinks=True, dirs_exist_ok=True)
        yield
        remove_tree(kept / 'it')
        shutil.copytree(folder, kept / 'it', symlinks=True, ignore=shutil.ignore_patterns('System Volume Information', '$RECYCLE.BIN', 'filler'))
    finally:
        if SYSTEM == 'windows':
            script = kept / 'off.txt'
            script.write_text(f'select vdisk file="{disk}"\ndetach vdisk\n', encoding='mbcs')
            run('diskpart', '/s', script, check=False)
            with suppress(OSError):
                folder.rmdir()
            folder.mkdir(exist_ok=True)
        else:
            run('sudo', 'umount', '--lazy', folder)
        shutil.copytree(kept / 'it', folder, symlinks=True, dirs_exist_ok=True)


def megabytes(path):
    files = [path] if path.is_file() else [item for item in path.rglob('*') if item.is_file() and not item.is_symlink()]
    return sum(item.stat().st_size for item in files) // 2 ** 20 + 1


def fill_up(folder, leave=0):
    """Take all the room that is left on this disk, except for so many bytes."""
    filler = folder / 'filler'
    free = shutil.disk_usage(folder).free - leave
    with filler.open('wb') as output:
        for size in (2 ** 20, 4096, 1):
            with suppress(OSError):
                while free >= size:
                    output.write(b'\0' * size)
                    output.flush()
                    free -= size
    return filler


def one(version, new, place, work):
    files, report = work / 'files', dict(version=version, lost=[], off={})
    lost = report['lost']
    old = '4.7.0' if version == 'new' else version
    source = source_of(version, work)
    before, copy = used(place, old, files)
    shelf = place.program
    target = run_version(new, place)
    say(f'the updater of {version} brings {target} over {old}; {len(before["servers"])} servers')

    with Updater(place, source, new, target, old) as updater:
        report['gave_up'] = updater.rest()
        took = time.monotonic() - updater.began
    report['seconds'] = round(took, 1)
    if report['gave_up']:
        lost.append(f'whole: the updater gave up: {report["gave_up"]}')
    with suppress(Lost):
        page = place.page(seconds=30)
        lost += [f'whole: {line}' for line in person.lost(before, person.see(page))]
        place.quit()
    report['whole'] = looks_right(place, before, (target,), lost, 'whole')

    for moment in MOMENTS:
        again(place, old, files, copy)
        place.program = shelf
        with Updater(place, source, new, target, old) as updater:
            time.sleep(took * moment)
            updater.off()
        report['off'][f'{took * moment:.1f} s'] = looks_right(place, before, (old, target), lost, f'off after {took * moment:.1f} s')

    again(place, old, files, copy)
    # The download lies in the folder of the data too, so it was there before the room ended.
    with small_disk(place.data, megabytes(copy) + megabytes(new) + 24):
        with Updater(place, source, new, target, old, lambda: fill_up(place.data, 2 ** 20)) as updater:
            report['no_room_for_data'] = updater.rest()
        time.sleep(5)
        with suppress(Lost):
            place.quit()
        (place.data / 'filler').unlink()
        report['after_it'] = looks_right(place, before, (old, target), lost, 'no room for the data')
    if SYSTEM != 'windows':
        again(place, old, files, copy)
        # Here the data lie beside the program, so this disk has the download too, but no room for the new file in its place.
        with small_disk(place.program.parent, megabytes(place.program.parent) + megabytes(new) + 30):
            with Updater(place, source, new, target, old) as updater:
                report['no_room_for_program'] = updater.rest()
            time.sleep(5)
            with suppress(Lost):
                place.quit()
            report['after_that'] = looks_right(place, before, (old,), lost, 'no room for the program')

    # The new version itself on a disk without any room: it may refuse to start, but it must not spoil anything.
    again(place, old, files, copy)
    if SYSTEM == 'linux':
        # As after its own update: the new program under the name of the old file, so it has its data.
        place.program.unlink()
        shutil.copyfile(new, place.program)
        place.program.chmod(0o755)
    else:
        place.put(new)
    say('so far: ' + json.dumps({key: value for key, value in report.items() if key != 'lost'}, ensure_ascii=False))
    with small_disk(place.data, megabytes(copy) + 24):
        filler = fill_up(place.data)
        (place.work / 'program.log').write_bytes(b'')
        try:
            page = place.start(may_refuse=True)
            report['start_without_room'] = 'the page is there'
            with suppress(person.Refused, OSError):
                page.act('save_options', tell_lost=True)
            lost += [f'without room: {line}' for line in person.lost(before, person.see(page)) if 'tell_lost' not in line]
            place.quit()
        except Lost as exc:
            report['start_without_room'] = str(exc)[-700:]
            place.kill()
        filler.unlink()
        now = dict(before, connection={key: value for key, value in before['connection'].items() if key != 'tell_lost'})
        looks_right(place, now, (target,), lost, 'after room was made')
    return report


def run_version(new, place):
    """The number of the new file. On Windows only the installed program says it."""
    if SYSTEM == 'linux':
        file = place.work / 'new.AppImage'
        shutil.copyfile(new, file)
        file.chmod(0o755)
        return run(file, '--version', env=place.environment()).stdout.strip().split()[-1]
    return new.name.split('-')[2]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('versions', nargs='+')
    parser.add_argument('--new', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    from split_tun import disposable
    disposable(('win32', 'linux'))
    work = Path(tempfile.mkdtemp(prefix='pwb-broken-'))
    rows = []
    for version in args.versions:
        place = (Windows if SYSTEM == 'windows' else Linux)(work)
        say(f'== the updater of {version}')
        try:
            row = one(version, args.new.resolve(), place, work)
        except Exception as exc:
            traceback.print_exc()
            row = dict(version=version, lost=[f'{type(exc).__name__}: {exc}'])
            place.kill()
        rows.append(row)
        for line in row['lost']:
            say('LOST ' + line)
        say(json.dumps({key: value for key, value in row.items() if key != 'lost'}, ensure_ascii=False))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(dict(system=SYSTEM, way='broken', rows=rows), ensure_ascii=False, indent=1), encoding='utf-8')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a', encoding='utf-8') as output:
            output.write(f'### Interrupted updates on {SYSTEM}\n\n')
            for row in rows:
                output.write(f'- updater of {row["version"]}: {"nothing is lost" if not row["lost"] else ""} `{json.dumps(row.get("off", {}))}`\n')
                output.writelines(f'  - {line}\n' for line in row['lost'])
    return int(any(row['lost'] for row in rows))


if __name__ == '__main__':
    raise SystemExit(main())
