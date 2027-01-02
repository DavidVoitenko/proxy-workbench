"""Put a checked download in the place of the running program, or give the old one back.

Every way ends with the same promise: the program folder holds either the old version or the new one that has
answered with its version number. The exchange itself is a rename. The administrator, the keychain and the
settings of the computer take no part.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
import ctypes
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import plistlib
import re
import secrets
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import sysconfig
import tempfile
import time
import zipfile

from .. import host as desktop
from . import portable_profile, self_release as release
from proxy_workbench.base.branding import PRODUCT_NAME, PROJECT_URL
from proxy_workbench.base.held import patiently
from proxy_workbench.base import paths
from .self_release import Problem

GUI, CLI, NOTE = 'proxy-workbench-gui.exe', 'proxy-workbench-cli.exe', 'portable-README.txt'
#: The network component beside the programs on Windows: the archive of its authors, its licence, its source.
CORE = re.compile(r'mihomo-[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.(?:zip|txt)')
APP = PRODUCT_NAME + '.app'
#: Where Windows lists the program. The number is the AppId of packaging/windows-installer.iss.
UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1'
OLD, LEFT = 'old', 'left'
SEAL = 'portable-sha256.json'
SMOKE_SECONDS, SETUP_SECONDS = 120, 900
#: Set for the first start of a new version by the update. It reports a crash by its end and not with a window.
QUIET = 'PWB_STARTED_BY_UPDATE'
_HIDDEN = 0x08000000                    # CREATE_NO_WINDOW
_MAC = {'PATH': '/usr/bin:/usr/sbin:/bin:/sbin', 'LC_ALL': 'C'}


@dataclass(frozen=True)
class Installation:
    """How this copy got onto the computer. Without a `target` only the person can update it."""

    kind: str                           # windows-setup, windows-portable, appimage, deb, rpm, macos-app, pip, pipx, docker, other
    target: Path | None = None          # the program file, or the bundle on a Mac
    suffix: str = ''                    # the end of the file name in a release
    spare: str = ''                     # the end of another file that runs here too, for a place without the first one

    def file(self, version):
        return f'proxy-workbench-{version}-{self.suffix}'

    def files(self, version):
        """The files of a release that fit this computer, the best one first."""
        return [f'proxy-workbench-{version}-{suffix}' for suffix in (self.suffix, self.spare) if suffix]

    def command(self, version):
        """What a person types to update a copy that belongs to another tool."""
        wheel = f'{PROJECT_URL}/releases/download/v{version}/proxy_workbench-{version}-py3-none-any.whl'
        return {'docker': 'docker compose pull && docker compose up -d',
                'pipx': f'pipx install --force {wheel}',
                'pip': f'{_python()} -m pip install --upgrade {wheel}',
                'source': 'git pull',
                'scoop': 'scoop update proxy-workbench'}.get(self.kind, '')


class DebPackage(Installation):
    """Debian writes its names in another order."""

    def file(self, version):
        return f'proxy-workbench_{version}_{self.suffix}'

    def files(self, version):
        return [self.file(version)]


#: Written into the folder of the program by packaging/linux_packages/build.py. Its first word names the kind.
PACKAGE = 'usr/share/proxy-workbench/installed-package'


def _package(program):
    """A copy that the package manager of Linux has installed. Only it may change the files, so the person opens the next one."""
    with suppress(OSError, IndexError):
        kind = (program.parents[2] / PACKAGE).read_text(encoding='ascii').split()[0]
        machine = os.uname().machine
        if kind == 'deb' and machine in ('x86_64', 'aarch64'):
            return DebPackage(kind, program, {'x86_64': 'amd64', 'aarch64': 'arm64'}[machine] + '.deb')
        if kind == 'rpm' and machine in ('x86_64', 'aarch64'):
            return Installation(kind, program, f'1.{machine}.rpm')
        return Installation('other')            # Built at home from PKGBUILD.
    return None


def _python():
    return 'py' if os.name == 'nt' else 'python3'


def _windows(kind, target, ending):
    """On a computer with an ARM processor also the x64 copy moves to the programs that are made for it, as on a Mac.

    One with the mark of a portable copy does not. It travels on a stick, and the next computer may have another processor.
    """
    from proxy_workbench.vpn.distribution import _windows_machine
    x64 = f'windows-x64-{ending}'
    if _windows_machine() == 'arm64' and (sysconfig.get_platform() == 'win-arm64' or not desktop.is_portable(target.parent)):
        return Installation(kind, target, f'windows-arm64-{ending}', x64)
    return Installation(kind, target, x64)


def detect():
    """The installation of the running process. A copy with files we did not publish stays with its owner."""
    if not desktop.frozen():
        if (Path(sys.executable).parent / SEAL).is_file() or (desktop.PACKAGE.parent / SEAL).is_file():
            return Installation('other')        # A sealed folder refuses to start after any change.
        if os.path.exists('/.dockerenv') or os.path.exists('/run/.containerenv'):
            return Installation('docker')
        if desktop.desktop_profile._is_checkout(desktop.PACKAGE):
            return Installation('source')
        return Installation('pipx' if 'pipx' in Path(sys.prefix).parts else 'pip')
    program = Path(sys.executable).resolve()
    if sys.platform == 'win32':
        if 'scoop' in {part.casefold() for part in program.parts}:
            return Installation('scoop')
        if program.name.casefold() not in (GUI, CLI) or (program.parent / 'proxy-workbench-install.json').exists():
            return Installation('other')
        target = program.with_name(GUI)
        if (program.parent / 'unins000.exe').is_file():
            return _windows('windows-setup', target, 'setup.exe')
        return _windows('windows-portable', target, 'portable.zip')
    if sys.platform == 'darwin':
        bundle = desktop.macos_bundle()
        arch = {'arm64': 'arm64', 'x86_64': 'x86_64'}.get(os.uname().machine)
        if arch == 'x86_64':
            from proxy_workbench.vpn.wireguard.port_guard import mac_translation
            if mac_translation() is True:
                arch = 'arm64'
        if bundle is None or bundle.name != APP or arch is None:
            return Installation('other')
        return Installation('macos-app', bundle, f'macos-{arch}.dmg')
    if package := _package(program):
        return package
    from proxy_workbench.unblock.connection.elevated import _image
    image, arch = _image(), {'x86_64': 'x86_64', 'aarch64': 'arm64'}.get(os.uname().machine)
    if image and arch:
        return Installation('appimage', Path(image).resolve(), f'linux-{arch}.AppImage')
    return Installation('other')


# -- running other programs ------------------------------------------------

def clean_environment(base=None):
    """What a program of its own gets: nothing of our unpacked copy, and the libraries of the system."""
    env = {key: value for key, value in (os.environ if base is None else base).items()
           if not key.startswith(('_PYI_', '_MEI', 'APPIMAGE', 'APPDIR', 'ARGV0', 'OWD'))}
    for name in ('LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH'):
        saved = env.pop(name + '_ORIG', None)
        if saved:
            env[name] = saved
        elif desktop.frozen():
            env.pop(name, None)
    for name, value in portable_profile.login.items():      # The home of an AppImage is inside of its own profile.
        env.pop(name, None)
        if value is not None:
            env[name] = value
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    return env


def _run(command, *, timeout=SMOKE_SECONDS, env=None, cwd=None):
    try:
        return subprocess.run([str(item) for item in command], stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=timeout, check=False, env=clean_environment() if env is None else env, cwd=cwd,
                              creationflags=_HIDDEN if sys.platform == 'win32' else 0)
    except (OSError, subprocess.SubprocessError):
        return None                     # The system did not let it start, or it never ended.


@contextmanager
def without_windows(wanted):
    """What starts here inherits that Windows itself shows no window about a missing file or a crash."""
    kernel = ctypes.windll.kernel32 if wanted and sys.platform == 'win32' else None
    before = kernel.SetErrorMode(0x8003) if kernel else 0
    try:
        yield
    finally:
        if kernel:
            kernel.SetErrorMode(before)


def end(child, place):
    """End a new version that never came up, with everything it has started. It may wait behind a window forever."""
    if sys.platform == 'win32':
        if child is not None and child.poll() is None:
            folder = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32')
            _run([os.path.join(folder, 'taskkill.exe'), '/F', '/T', '/PID', child.pid], timeout=30)
    elif place.kind == 'macos-app':             # `open` has started it and is long gone.
        done = _run(['/bin/ps', '-axo', 'pid=,comm='], env=_MAC, timeout=30)
        for line in done.stdout.decode('utf-8', 'replace').splitlines() if done else ():
            pid, _, program = line.strip().partition(' ')
            if program.strip().startswith(f'{place.target}/') and int(pid) not in (os.getpid(), os.getppid()):
                with suppress(OSError):
                    os.kill(int(pid), signal.SIGKILL)
    elif child is not None and child.poll() is None:
        with suppress(OSError):                 # It was started as the head of a group of its own.
            os.killpg(child.pid, signal.SIGKILL)
    if child is not None:
        with suppress(subprocess.TimeoutExpired):
            child.wait(timeout=20)


def answers(program, version):
    """Whether this very file starts here and is the version it should be."""
    done = _run([program, '--version'])
    return done is not None and not done.returncode and re.search(
        rb'(?<![0-9.])' + re.escape(version.encode()) + rb'(?![0-9.])', done.stdout) is not None


def _folder(parent, name):
    """A new private folder beside the program. A rename within one disk cannot stop in the middle.

    Windows does not delete a program that still runs, but it lets go of its name. Such a leftover moves aside.
    """
    folder = parent / name
    shutil.rmtree(folder, ignore_errors=True)
    if folder.is_dir():
        aside = folder / LEFT
        aside.mkdir(exist_ok=True)
        for item in [item for item in folder.rglob('*') if item.is_file() and aside not in item.parents]:
            with suppress(OSError):
                os.replace(item, aside / f'{secrets.token_hex(4)}-{item.name}')
        for item in folder.iterdir():
            if item != aside:
                shutil.rmtree(item, ignore_errors=True)
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def _component(folder):
    with suppress(OSError):
        return sorted(path.name for path in folder.iterdir() if CORE.fullmatch(path.name) and path.is_file())
    return []


# -- the old program, after the new one has shown its page -----------------

def _process(ident):
    """(when it was started, its program) of a running process of Windows, else None. A number alone is used again."""
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype, kernel.OpenProcess.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)
    handle = kernel.OpenProcess(0x1000 | 0x100000, False, ident)       # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
    if not handle:
        return None
    try:
        times, path, size = [w.FILETIME() for _ in range(4)], ctypes.create_unicode_buffer(32768), w.DWORD(32768)
        kernel.WaitForSingleObject.argtypes = w.HANDLE, w.DWORD
        kernel.GetProcessTimes.argtypes = w.HANDLE, *[ctypes.POINTER(w.FILETIME)] * 4
        kernel.QueryFullProcessImageNameW.argtypes = w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)
        if (not kernel.WaitForSingleObject(handle, 0) or not kernel.GetProcessTimes(handle, *map(ctypes.byref, times))
                or not kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))):
            return None                         # It has ended, and somebody only still holds its handle.
        return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime, path.value
    finally:
        kernel.CloseHandle.argtypes = (w.HANDLE,)
        kernel.CloseHandle(handle)


def myself():
    """This process and the shell of the packed program around it, as rows of (number, start, program)."""
    if sys.platform != 'win32':
        return []                               # Elsewhere a file can be deleted while its program runs.
    me = _process(os.getpid())
    around = _process(os.getppid()) if me else None
    rows = [[os.getpid(), *me]] if me else []
    if around and os.path.normcase(around[1]) == os.path.normcase(me[1]):
        rows.append([os.getppid(), *around])
    return rows


def end_old(rows):
    """End exactly these processes, if they still live. Same number, same start and same program, or it is somebody else."""
    ended = 0
    for ident, started, program in rows:
        found = _process(ident) if sys.platform == 'win32' and ident != os.getpid() else None
        if found and found[0] == started and os.path.normcase(found[1]) == os.path.normcase(program):
            with suppress(OSError):
                os.kill(ident, signal.SIGTERM)  # On Windows that is TerminateProcess.
                ended += 1
    return ended


def _patiently(move, source, target):
    """On Windows a virus scanner holds a new program for a moment."""
    for pause in (.3, 1, 3, 6) if sys.platform == 'win32' else ():
        with suppress(PermissionError):
            return move(source, target)
        time.sleep(pause)
    return move(source, target)


# -- the exchange of each kind ---------------------------------------------

class Exchange:
    """One replacement of the program. `apply` leaves the new version, `undo` the old one."""

    def __init__(self, place, version):
        self.place, self.version, self.done = place, version, []
        self.stage = place.target.parent / f'.{place.target.name}.update'

    def _stage_verified(self, download, target, expected_digest=None):
        """Copy download into our private stage directory without following symlinks, verifying SHA-256."""
        from proxy_workbench.base import local_files

        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        out_flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
        digest, total = hashlib.sha256(), 0
        target_path = Path(target)
        try:
            checked = local_files.local_path(download)
            before = checked.lstat()
            if not paths.regular_file(before) or before.st_nlink != 1 or before.st_size > release.MAX_FILE:
                raise Problem('wrong_checksum')
            src_fd = os.open(checked, flags)
        except (OSError, ValueError):
            raise Problem('wrong_checksum') from None
        try:
            with os.fdopen(src_fd, 'rb') as source:
                info = os.fstat(source.fileno())
                if (not paths.regular_file(info) or info.st_nlink != 1
                        or not os.path.samestat(before, info) or info.st_size > release.MAX_FILE):
                    raise Problem('wrong_checksum')
                dst_fd = os.open(target_path, out_flags, 0o600)
                with os.fdopen(dst_fd, 'wb') as output:
                    while block := source.read(desktop.READ_CHUNK):
                        total += len(block)
                        if total > release.MAX_FILE:
                            raise Problem('wrong_checksum')
                        digest.update(block)
                        output.write(block)
                    output.flush()
                    os.fsync(output.fileno())
            if expected_digest is not None and digest.hexdigest() != expected_digest:
                raise Problem('wrong_checksum')
        except BaseException:
            with suppress(OSError):
                target_path.unlink(missing_ok=True)
            raise

    def apply(self, download, *, expected_digest=None):
        try:
            if not os.access(self.place.target.parent, os.W_OK | os.X_OK):
                raise Problem('not_writable')
            _folder(self.stage.parent, self.stage.name)
            (self.stage / OLD).mkdir(exist_ok=True)
            if self.place.kind == 'appimage':
                self._appimage(download, expected_digest=expected_digest)
            elif expected_digest is not None:
                staged = self.stage / ('verified-' + Path(download).name)
                try:
                    self._stage_verified(download, staged, expected_digest)
                    {'windows-setup': self._setup, 'windows-portable': self._portable,
                     'macos-app': self._mac}[self.place.kind](staged)
                finally:
                    staged.unlink(missing_ok=True)
            else:
                {'windows-setup': self._setup, 'windows-portable': self._portable,
                 'macos-app': self._mac}[self.place.kind](download)
        except Problem:
            self.undo()
            raise
        except Exception as exc:        # Whatever it was, the old files go back first.
            self.undo()
            raise Problem('no_space' if isinstance(exc, OSError) and release._full(exc) else 'in_use') from None

    def undo(self):
        """Put the old files back. Repeating it, or calling it before anything happened, changes nothing."""
        left = False
        while self.done:
            try:
                self.done.pop()()
            except OSError:             # The other files go back all the same, and this one stays in the stage.
                left = True
        if not left:
            self.forget()

    def restore(self):
        """The same from another process, after a new version that never came up."""
        target, old = self.place.target, self.stage / OLD
        try:
            if self.place.kind == 'macos-app':
                if not (self.stage / APP).is_dir():
                    return False
                _exchange(self.stage / APP, target)
                return True
            names = [GUI, CLI, NOTE, *_component(old)] if sys.platform == 'win32' else [target.name]
            found = [name for name in names if (old / name).is_file()]
            for name in found:
                aside = self.stage / (name + '.new')
                patiently(lambda: aside.unlink(missing_ok=True))
                if sys.platform == 'win32':         # The running program can be renamed, not replaced.
                    with suppress(FileNotFoundError):
                        _patiently(os.rename, target.with_name(name), aside)
                _patiently(os.replace, old / name, target.with_name(name))
            return target.name in found
        except OSError:
            return False

    def forget(self):
        shutil.rmtree(self.stage, ignore_errors=True)       # A running program on Windows goes with the next start.

    def _swap(self, new, target):
        """`new` takes the name of `target`. The old file stays in the stage, where a running program goes on."""
        old = self.stage / OLD / target.name
        existed = os.path.lexists(target)
        if existed:
            _patiently(os.rename, target, old)

        def back():
            if existed:
                with suppress(FileNotFoundError):
                    _patiently(os.replace, target, new)
                _patiently(os.rename, old, target)
            else:
                patiently(lambda: target.unlink(missing_ok=True))
        self.done.append(back)
        _patiently(os.rename, new, target)

    def _portable(self, download):
        with zipfile.ZipFile(download) as archive:
            entries = {item.filename: item for item in archive.infolist()}
            names = (GUI, CLI, NOTE, *(name for name in entries if CORE.fullmatch(name)))
            if set(entries) != set(names) or len(archive.infolist()) != len(names) or len(names) > 6 or any(
                    item.file_size > 512 * 1024 ** 2 for item in entries.values()):
                raise Problem('bad_release')
            for name in names:
                with archive.open(name) as source, (self.stage / name).open('xb') as output:
                    shutil.copyfileobj(source, output, desktop.READ_CHUNK)
                    output.flush()
                    os.fsync(output.fileno())
        if not answers(self.stage / CLI, self.version):
            raise Problem('does_not_start')
        folder = self.place.target.parent
        for name in names:
            self._swap(self.stage / name, folder / name)
        for name in _component(folder):
            if name not in names:               # The component of the old version has another name.
                old = self.stage / OLD / name
                _patiently(os.rename, folder / name, old)
                self.done.append(lambda name=name, old=old: _patiently(os.rename, old, folder / name))

    def _setup(self, download):
        """The installer cannot overwrite a running program, so a copy takes its name for the time of the setup."""
        folder = self.place.target.parent
        for name in (GUI, CLI, *_component(folder)):    # The installer also takes the old component away.
            if (folder / name).is_file():
                shutil.copy2(folder / name, self.stage / name)
                self._swap(self.stage / name, folder / name)
        done = _run([download, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/NOCLOSEAPPLICATIONS', '/NOCANCEL',
                     f'/DIR={folder}', '/PWBUPDATE=1'], timeout=SETUP_SECONDS)
        if done is None:
            raise Problem('system_refuses')
        if done.returncode:
            raise Problem('in_use')
        if not answers(folder / CLI, self.version):
            raise Problem('does_not_start')

    def _appimage(self, download, *, expected_digest=None):
        target = self.place.target
        new = self.stage / target.name
        if expected_digest is not None:
            self._stage_verified(download, new, expected_digest)
        else:
            with Path(download).open('rb') as source, new.open('wb') as output:
                shutil.copyfileobj(source, output, desktop.READ_CHUNK)
                output.flush()
                os.fsync(output.fileno())
        new.chmod(stat.S_IMODE(target.stat().st_mode) | stat.S_IXUSR)
        if not answers(new, self.version):
            raise Problem('does_not_start')
        # One step instead of two: the name of the program exists at every moment.
        os.link(target, self.stage / OLD / target.name)
        self.done.append(lambda: os.replace(self.stage / OLD / target.name, target))
        os.replace(new, target)

    def _mac(self, download):
        new, target = self.stage / APP, self.place.target
        unpack(download, new, self.version)
        if not mac_accepts(new, target):
            raise Problem('system_refuses')
        # The first start belongs to the person: the system may have a question about a downloaded program.
        _exchange(new, target)
        self.done.append(lambda: _exchange(new, target))


def list_version(place, version):
    """The list of programs in Windows still names the version whose installer ran last. Put the right number back."""
    if place.kind != 'windows-setup' or sys.platform != 'win32' or not version:
        return
    import winreg
    with suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL, 0,
                                           winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        if os.path.samefile(winreg.QueryValueEx(key, 'InstallLocation')[0], place.target.parent):
            winreg.SetValueEx(key, 'DisplayVersion', 0, winreg.REG_SZ, version)
            winreg.SetValueEx(key, 'DisplayName', 0, winreg.REG_SZ, f'{PRODUCT_NAME} {version}')


# -- macOS -----------------------------------------------------------------

def _tool(*command):
    done = _run(command, env=_MAC, cwd='/')
    return done if done is not None and not done.returncode else None


def quarantine(file):
    """The mark that a browser gives to a download. Without it the system would skip its own check."""
    _tool('/usr/bin/xattr', '-w', 'com.apple.quarantine', f'0081;{int(time.time()):x};{PRODUCT_NAME};', file)


def unpack(image, target, version):
    """Copy the application out of the disk image, without a window of the Finder."""
    with tempfile.TemporaryDirectory(prefix='pwb-update-', dir='/private/tmp') as folder:
        mount = Path(folder) / 'image'
        mount.mkdir()
        if _tool('/usr/bin/hdiutil', 'attach', '-nobrowse', '-readonly', '-noautoopen', '-mountpoint', mount, image) is None:
            raise Problem('bad_release')
        try:
            if _tool('/usr/bin/ditto', mount / APP, target) is None:
                raise Problem('no_space')
        finally:
            for extra in ((), ('-force',)):
                if _tool('/usr/bin/hdiutil', 'detach', mount, *extra) is not None:
                    break
    try:
        facts = plistlib.loads((target / 'Contents/Info.plist').read_bytes())
    except (OSError, ValueError, plistlib.InvalidFileException):
        raise Problem('bad_release') from None
    if (facts.get('CFBundleIdentifier'), facts.get('CFBundleShortVersionString')) != ('org.proxyworkbench.app', version):
        raise Problem('bad_release')


def _team(app):
    done = _tool('/usr/bin/codesign', '--display', '--verbose=4', app)
    found = re.search(rb'^TeamIdentifier=([A-Z0-9]{10})$', done.stderr, re.M) if done else None
    return found[1] if found else None


def mac_accepts(new, current):
    """Ask Gatekeeper itself. A signed program is followed only by one of the same developer."""
    if _tool('/usr/bin/codesign', '--verify', '--deep', '--strict', new) is None or _tool(
            '/usr/sbin/spctl', '--assess', '--type', 'execute', new) is None:
        return False
    team = _team(current)
    return team is None or _team(new) == team


def mac_ready(image, place, version):
    """Whether the exchange can work, found out while the old version still runs."""
    parent = place.target.parent
    if '/AppTranslocation/' in str(place.target) or not os.access(parent, os.W_OK | os.X_OK):
        return False
    with tempfile.TemporaryDirectory(prefix='pwb-update-', dir='/private/tmp') as folder:
        new = Path(folder) / APP
        unpack(image, new, version)
        return mac_accepts(new, place.target)


def _exchange(first, second):
    rename = getattr(ctypes.CDLL(None, use_errno=True), 'renamex_np', None)
    if rename is None or rename(os.fsencode(first), os.fsencode(second), ctypes.c_uint(2)):     # RENAME_SWAP
        raise OSError(ctypes.get_errno(), 'exchange')


# -- the data --------------------------------------------------------------

def copy_data(data, version):
    """A copy of the database and the settings before the new version sees them. Two such copies are kept."""
    from proxy_workbench.base import vault as os_vault
    from proxy_workbench.base.storage import db
    data = Path(data)
    folder, reason = data / db.BACKUP_DIRNAME, f'before-update-{version}'
    try:
        os_vault.ensure_private_dir(folder, 0o700)
        manifest = None
        if (data / db.DB_FILENAME).is_file():
            manifest = db.create_backup(data / db.DB_FILENAME, folder, reason=reason, app_version=version, verify=True,
                                        stays=True)
        settings = folder / f'settings-{reason}'
        excluded = {'gateway-password.json', 'unblock/owner.json'}
        files = [item for item in (*data.glob('*.json'), data / 'denylist.txt', *(data / 'unblock').glob('*.json'))
                 if item.is_file() and not item.is_symlink() and item.stat().st_size < 16 * 1024 ** 2
                 and item.relative_to(data).as_posix() not in excluded]
        shutil.rmtree(settings, ignore_errors=True)
        os_vault.ensure_private_dir(settings, 0o700)
        for item in files:
            copy = settings / item.relative_to(data)
            os_vault.ensure_private_dir(copy.parent, 0o700)
            shutil.copyfile(item, copy)
            os_vault.restrict_path(copy, 0o600)
    except (db.DbError, OSError, sqlite3.Error) as exc:
        full = isinstance(exc, OSError) and release._full(exc) or 'disk space' in str(exc)
        raise Problem('no_space' if full else 'backup_failed') from None
    _keep_two(folder, manifest)
    return str(manifest.path) if manifest else ''


def _keep_two(folder, made):
    from proxy_workbench.base.storage import db
    with suppress(OSError, ValueError):
        # The copy of this moment counts as the newest, also when the clock of the computer has gone back.
        rows = sorted((item for item in db.list_backups(folder, local_only=True) if item.reason.startswith('before-update-')),
                      key=lambda row: (made is not None and Path(row.path).name == Path(made.path).name, row.created_at))
        kept = {item.reason for item in rows[-2:]}
        for item in rows[:-2]:
            Path(item.path).unlink(missing_ok=True)
            db.manifest_path(item.path).unlink(missing_ok=True)
            if item.reason not in kept:         # A second try of the same version has written its settings there.
                shutil.rmtree(folder / f'settings-{item.reason}', ignore_errors=True)
        # A computer that was switched off in the middle of a copy leaves one without a manifest, as large as the database.
        for item in folder.glob('*.before-update-*.bak'):
            if not db.manifest_path(item).exists():
                item.unlink(missing_ok=True)


def give_data_back(data, backup):
    """The old version cannot read a database that the new one has converted. The converted one is kept aside.

    The old version does this after a press, and the new one itself after an update in silence. So the copy says what the
    old version reads, and not the program that runs here.
    """
    from proxy_workbench.base.storage import db
    data = Path(data)
    live = data / db.DB_FILENAME
    with suppress(OSError, ValueError, KeyError, TypeError, sqlite3.Error, desktop.UpdateError, db.DbError):
        if not backup or not live.is_file():
            return
        saved = db.as_manifest(backup)
        if (desktop.data_schema_version(data) or 0) <= saved.schema_version or not db.verify_backup(saved):
            return
        fresh, moved = live.with_name(live.name + '.back'), []
        try:                                    # A full disk shows here, before anything has moved.
            shutil.copyfile(saved.path, fresh)
            fresh.chmod(0o600)
            for suffix in ('', '-wal', '-shm'):
                part = live.with_name(live.name + suffix)
                if part.exists():
                    aside = part.with_name(part.name + '.newer')
                    patiently(lambda: os.replace(part, aside))
                    moved.append((aside, part))
            patiently(lambda: os.replace(fresh, live))
        except OSError:
            for aside, part in reversed(moved):
                patiently(lambda: os.replace(aside, part))
            raise
        finally:
            fresh.unlink(missing_ok=True)
