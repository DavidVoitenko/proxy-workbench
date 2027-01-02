"""The lasting helper: the whole computer through the VPN without a question at every start.

It replaces only the question of `elevated`. After an explicit yes and one last question of the system a copy of this
program lies in a folder of the administrator, and the system itself starts it when the account that agreed connects:
launchd on macOS, systemd on Linux, the service manager on Windows. Every start is one conversation and mostly one
session, the same `elevated_host.converse` as after a question. Between two sessions nothing of it runs.

Who may speak is told by the kernel: the socket or pipe admits one account, and its number is compared again. A text or
a token opens nothing. What may be said is a word out of three, then the requests of `elevated_host`. None of them has a
path, a command or a free text. Installing and renewing are no words of the helper: they always need the question.

The border is the account. A program of the same person can start the VPN too, as the person can. It can do nothing else
with it, and the window says so.

Standard library only, see `elevated_host`.
"""
from __future__ import annotations

from contextlib import contextmanager, nullcontext, suppress
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time

from proxy_workbench.base.branding import PRODUCT_VERSION
from . import elevated_host as host
from ..nodes import profile
from ..nodes.model import UnblockError


NAME, LABEL = 'proxy-workbench-helper', 'org.proxyworkbench.helper'
RECORD, TEMP, LOG = 'helper.json', 'temp', 'helper.log'
#: The first words of `--wireguard-guard device`. The first is said by the system, the others after a question of it.
START, STAY, LEAVE, CHECK = 'helper', 'stay', 'leave', 'check'
WORDS = (START, STAY, LEAVE, CHECK)
#: One more whenever a fault in the part with administrator's rights is repaired. A helper of an earlier one is never used again,
#: not even by a start with nobody in front of the computer. It is sent away when the repaired program starts, see `retire`,
#: and by the first question that somebody allows, see `clear_away`.
GENERATION = 4
#: With it every conversation with the helper begins. It never changes, so that a later program can always send this one away.
GREETING = '1'
#: What the account may ask for.
SESSION, LOOK = 'session', 'look'
#: Seconds for the first words, for a program that starts, and for copying it.
HELLO, WAKE, COPY = 10.0, 45.0, 180.0
_MOST_FILES, _MOST_BYTES, _LONGEST_LOG = 50_000, 2 << 30, 1 << 16
#: This program without its page and what a copy of it from a checkout or from pipx does not need.
_PACKAGE = Path(__file__).resolve().parents[2]
_NOT_COPIED = frozenset(('ui', 'core', '__pycache__'))
_STARTER = b'''import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from proxy_workbench.unblock.connection.elevated_host import run
run(sys.argv[1:])
'''


def contract():
    """What both sides have to agree about: the requests, the settings of a connection and of a server, and the cores."""
    agreed = [GENERATION, host.PROTOCOL, list(host.PARTS), sorted(host.pins()), sorted(profile.Options.__dataclass_fields__),
              sorted(host.limits.OPTIONS)]
    return hashlib.sha256(json.dumps(agreed).encode()).hexdigest()


_LEGACY_FACTS = ('owner', 'version', 'contract')
_FACTS = ('owner', 'version', 'contract', 'generation')
_OPTIONAL = ('install',)
_LOCK = threading.Lock()


def _record(owner):
    return json.dumps(dict(owner=owner, version=PRODUCT_VERSION, contract=contract(), generation=str(GENERATION),
                           install=secrets.token_hex(16))).encode()


def _read_record(raw):
    """The record facts, or None for anything unexpected.

    A three-field record from revisions before generation numbers is read strictly as generation `'0'` so it can be
    recognized as outdated and retired safely; it can never open a session. Any later helper may tell more than the core facts.
    """
    try:
        found = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if type(found) is not dict or len(found) > 20 or not all(type(value) is str and len(value) <= 200 for value in found.values()):
        return None
    if found.keys() == set(_LEGACY_FACTS):
        return {**found, 'generation': '0'}
    record = {name: found.get(name) for name in _FACTS}
    if None in record.values() or not re.fullmatch('[1-9][0-9]{0,5}', record['generation'], re.A):
        return None
    for name in _OPTIONAL:
        if name in found:
            record[name] = found[name]
    return record


def closed(path, root=0):
    """Whether only the administrator can change this file or folder, its name and everything above it.

    The bits of the group count for every group: on Linux an access list for one more account shows there and nowhere else.
    """
    path = Path(os.path.realpath(path))
    for place in (path, *path.parents):
        info = os.lstat(place)
        if info.st_uid not in (0, root) or info.st_mode & 0o022 or stat.S_ISLNK(info.st_mode):
            return False
    return True


# A copy of a folder that belongs to the person. Other programs of this account may change it at any moment, so nothing here
# follows a name twice: each folder and file is opened from the folder before it, and the open one is judged.

#: No link is followed, and a pipe in the place of a file does not hold anybody.
_READ = os.O_RDONLY | sum(getattr(os, name, 0) for name in ('O_NOFOLLOW', 'O_NONBLOCK', 'O_BINARY', 'O_CLOEXEC'))
#: A folder on the way to them. Linux lets everybody pass through one whose names he may not read.
_WAY = getattr(os, 'O_PATH', os.O_RDONLY) | sum(getattr(os, name, 0) for name in ('O_NOFOLLOW', 'O_DIRECTORY', 'O_CLOEXEC'))


def _bad(why):
    return UnblockError('helper_copy_failed', why)


def _plain(info, owners, asker=None):
    """Refuse an open file that somebody else may have lent to this folder.

    The copy is open to everybody. A second name, a third owner or a file that is closed to the one who asks can mean
    something that only the administrator may read.
    """
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise _bad('neither a file nor a folder')
    need = 0o005 if stat.S_ISDIR(info.st_mode) else 0o004
    if info.st_uid not in owners or info.st_uid != asker and info.st_mode & need != need:
        raise _bad('a file of another account')
    if info.st_nlink != 1 and not stat.S_ISDIR(info.st_mode):
        raise _bad('a file with a second name')


def _sign(info):
    """What is never the same again after somebody has changed a file or put another one in its place. A folder is judged by
    the names in it: a program that runs writes down there what Python has compiled."""
    first = info.st_dev, info.st_ino, info.st_uid, stat.S_IFMT(info.st_mode)
    return first if stat.S_ISDIR(info.st_mode) else (*first, info.st_mode, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _tree(folder, owners, asker, skip=(), way=''):
    """(path, facts, descriptor) of everything below an open folder. A link has its text in place of both."""
    for name in sorted(os.listdir(folder)):
        if name == '__pycache__' or name in skip:
            continue
        if stat.S_ISLNK(os.stat(name, dir_fd=folder, follow_symlinks=False).st_mode):
            yield way + name, os.readlink(name, dir_fd=folder), None
            continue
        descriptor = os.open(name, _READ, dir_fd=folder)
        try:
            info = os.fstat(descriptor)
            _plain(info, owners, asker)
            yield way + name, info, descriptor
            if stat.S_ISDIR(info.st_mode):
                yield from _tree(descriptor, owners, asker, way=f'{way}{name}/')
        finally:
            os.close(descriptor)


@contextmanager
def _opened(path, asker):
    """What lies at this path, reached step by step without a link, and the accounts that may own it: the administrator, who asks
    and who has installed it. The way may not go through a folder that is closed to the one who asks."""
    path = os.path.abspath(path)
    if os.name == 'nt':                             # Windows opens no folders this way, and nobody can write to a running program.
        folder, steps = None, [path]
    else:
        folder, steps = os.open('/', _WAY), [name for name in path.split('/') if name]
    if not steps:
        raise _bad('invalid path')
    try:
        for name in steps[:-1]:
            deeper = os.open(name, _WAY, dir_fd=folder)
            os.close(folder)
            folder, info = deeper, os.fstat(deeper)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != asker and not info.st_mode & 0o001:
                raise _bad('a folder of another account')
        descriptor = os.open(steps[-1], _READ, dir_fd=folder)
        try:
            info = os.fstat(descriptor)
            owners = {0, info.st_uid, *(() if asker is None else (asker,))}
            _plain(info, owners, asker)
            yield descriptor, owners
        finally:
            os.close(descriptor)
    finally:
        if folder is not None:
            os.close(folder)


def _pour(descriptor, there, mode):
    """Write a new file out of an open one. Returns the digest of what was read."""
    digest = hashlib.sha256()
    new = os.open(there, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0), 0o600)
    with os.fdopen(new, 'wb') as target:
        while block := os.read(descriptor, 1 << 20):
            digest.update(block)
            target.write(block)
        target.flush()
        os.fsync(target.fileno())
    os.chmod(there, mode)
    return digest.hexdigest()


def _digest(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _copy(source, target, skip=(), asker=None):
    """A copy that belongs to this process alone. It holds the source as it was at one moment, or there is none.

    Links may only lead to places inside the copy. After the last file the source is looked at once more: each file has to be
    the one that was read, untouched. Then the copy is read from the disk and compared with what was read.
    """
    if os.path.islink(source):                      # It would publish what only the administrator can read.
        raise _bad('a link that leads away')
    target, seen, digests, size = str(target), {}, {}, 0
    try:
        with _opened(os.path.realpath(source), asker) as (top, owners):
            os.mkdir(target, 0o700)
            os.chmod(target, 0o755)
            for place, info, descriptor in _tree(top, owners, asker, skip):
                there = os.path.join(target, place)
                seen[place] = info if descriptor is None else _sign(info)
                if len(seen) > _MOST_FILES:
                    raise _bad('too many files')
                if descriptor is None:
                    os.symlink(info, there)
                elif stat.S_ISDIR(info.st_mode):
                    os.mkdir(there, 0o700)
                    os.chmod(there, 0o755)
                else:
                    size += info.st_size
                    if size > _MOST_BYTES:
                        raise _bad('too large')
                    digests[place] = _pour(descriptor, there, 0o755 if info.st_mode & 0o111 else 0o644)
            if seen != {place: info if descriptor is None else _sign(info) for place, info, descriptor in _tree(
                    top, owners, asker, skip)}:
                raise _bad('the program changed while it was read')
    except OSError as exc:                          # Also a name that has become a link or has gone meanwhile.
        raise _bad(f'{type(exc).__name__} {exc.errno}') from None
    _compared(target, seen, digests)


def _compared(target, seen, digests):
    """Look at the finished copy, which nobody else can change, and refuse it unless it is exactly what was read."""
    found = {os.path.relpath(os.path.join(here, name), target).replace(os.sep, '/')
             for here, folders, names in os.walk(target) for name in (*folders, *names)}
    if found != set(seen):
        raise _bad('the copy is not complete')
    for place in found:
        path = os.path.join(target, place)
        if type(seen[place]) is str:
            if os.readlink(path) != seen[place] or os.path.isabs(seen[place]) or not os.path.realpath(path).startswith(
                    os.path.realpath(target) + os.sep):
                raise _bad('a link that leads away')
        elif place in digests and _digest(path) != digests[place]:
            raise _bad('the copy differs')


def _copy_file(here, there, mode, asker=None):
    """One finished program, with the same rules."""
    try:
        with _opened(here, asker) as (descriptor, _):
            before = os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode):
                raise _bad('not a file')
            digest = _pour(descriptor, there, mode)
            if _sign(os.fstat(descriptor)) != _sign(before):
                raise _bad('the program changed while it was read')
        if _digest(there) != digest:
            raise _bad('the copy differs')
    except OSError as exc:
        raise _bad(f'{type(exc).__name__} {exc.errno}') from None


def _whole(source, skip=()):
    """Whether this folder can be copied by the rules above, asked before the offer is shown. Reads no file."""
    asker = os.getuid()
    with suppress(OSError, UnblockError), _opened(os.path.realpath(source), asker) as (top, owners):
        return all(descriptor is not None or not os.path.isabs(info) for _, info, descriptor in _tree(top, owners, asker, skip))
    return False


def _write(path, data, mode=0o644):
    """A new file under a name of its own, then in one step under the right one."""
    fresh = path.with_name(f'.{path.name}-{secrets.token_hex(8)}')
    with os.fdopen(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
        stream.write(data)
    os.chmod(fresh, mode)
    os.replace(fresh, path)


def _library():
    """The folders with the library of Python. In a virtual environment, as of pipx, the usual answer would be a folder of
    the person that holds no library at all."""
    import sysconfig
    own = dict(base=sys.base_prefix, platbase=sys.base_exec_prefix)
    return {os.path.realpath(sysconfig.get_path(name, vars=own)) for name in ('stdlib', 'platstdlib')}


def _system_python():
    """The Python of a Linux system, when nobody but the administrator can change it or one file of its library.

    pyenv, Homebrew, conda and the ready Pythons of build machines belong to the person: with one of them any program of
    this account could write itself into the administrator's part.
    """
    program = os.path.realpath(sys.executable)
    try:
        if not re.fullmatch(r'/[\w./+-]{1,200}', program, re.A) or not closed(program):
            return None
        for folder in _library():
            if not closed(folder):
                return None
            for here, folders, names in os.walk(folder):
                folders[:] = [name for name in folders if name not in ('site-packages', 'dist-packages', 'test')]
                for name in (*folders, *names):
                    path = os.path.join(here, name)
                    info = os.lstat(path)
                    if info.st_uid or info.st_mode & 0o022 and not stat.S_ISLNK(info.st_mode):
                        return None
    except (OSError, TypeError):
        return None
    return program


# -- where it lies ---------------------------------------------------------

class Place:
    """The steps that are the same on every system: a new copy is made and tried beside the old one."""

    folder, stopping, asker = None, False, None
    #: What an administrator types to take it away without this program.
    commands = ()

    def _staging(self, keep=None):
        """Unfinished installation folders beside the helper folder."""
        with suppress(OSError, AttributeError):
            return [path for path in self.folder.parent.glob(f'.{self.folder.name}-new-*') if path != keep]
        return []

    def _installed(self):
        """Whether an installed helper or its system registration exists (excluding staging leftovers)."""
        return False

    def installing(self, keep=None):
        """True only while a live installer holds the staging/install lock."""
        return any(self._staging_locked(path) for path in self._staging(keep))

    @contextmanager
    def _hold_staging(self, fresh):
        yield

    def _staging_locked(self, path):
        return False

    @contextmanager
    def reserved(self):
        yield

    def install(self, owner):
        """Only when the new one starts does the old one go, and a failure leaves nothing half done."""
        if self.installing():
            raise UnblockError('device_busy')
        had_existing = self._installed()
        with self.reserved() if had_existing else nullcontext():
            self.asker, before = owner, self.record()
            if before is not None and int(before['generation']) > GENERATION:
                raise UnblockError('helper_newer')      # It knows about faults that this program still has.
            parent = self._parent()
            fresh = parent / f'.{self.folder.name}-new-{secrets.token_hex(8)}'
            self._closed_folder(fresh)
            entered = False
            try:
                with self._hold_staging(fresh):
                    entered = True
                    try:
                        words = self.fill(fresh)
                        with suppress(FileExistsError):
                            os.mkdir(fresh / TEMP, 0o700)
                        _write(fresh / RECORD, _record(owner))
                        os.chmod(fresh, 0o755)
                        self._tidy(fresh)
                        self._try([word.replace(str(self.folder), str(fresh)) for word in words], fresh)
                        self.remove(keep=fresh, locked=True, own_install=True)
                        self._rename(fresh)
                    except BaseException:
                        self._delete(fresh)
                        raise
                    try:
                        self._tidy(self.folder)
                        self.register(owner, words)
                    except BaseException:
                        with suppress(Exception):
                            self.remove(locked=True, own_install=True)
                        raise
            except BaseException:
                if not entered:
                    self._delete(fresh)
                raise

    def _rename(self, fresh):
        os.rename(fresh, self.folder)

    def _delete(self, folder):
        shutil.rmtree(folder, ignore_errors=True)

    def _leftovers(self, keep=None, *, own_install=False):
        """Of an attempt that was killed. Never touches a directory held by a live installer."""
        for rest in self.folder.parent.glob(f'.{self.folder.name}-*'):
            if rest != keep and not self._staging_locked(rest):
                self._delete(rest)

    def _tidy(self, folder):
        """What this system attaches to files besides their owner and mode."""

    def _variables(self, folder):
        """The whole environment of the helper. Nothing of the person is in it."""
        raise NotImplementedError

    def _try(self, words, fresh):
        """The copy has to start as the system will start it."""
        try:
            done = subprocess.run([*words, CHECK], cwd=self.folder.anchor, timeout=120, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self._variables(fresh))
        except (OSError, subprocess.SubprocessError) as exc:
            raise UnblockError('helper_does_not_start', type(exc).__name__) from None
        if done.returncode:
            raise UnblockError('helper_does_not_start', f'exit {done.returncode}')

    def complain(self, where):
        """One line about a fault of the helper itself: the time, the version and the place in the program, or a code. Nobody
        reads the exit code of this process. Nothing of a request is in it, and everybody may read the file."""
        with suppress(OSError):
            if self.sound():                        # Nothing is written into a folder that somebody else can change.
                descriptor = os.open(self.folder / LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0), 0o644)
                with os.fdopen(descriptor, 'ab') as stream:
                    if stream.tell() > _LONGEST_LOG:
                        stream.truncate(0)
                    stream.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {PRODUCT_VERSION} {where}\n'.encode())
                os.chmod(self.folder / LOG, 0o644)

    def _sweep_temp(self):
        """A packed program unpacks itself here. What a killed one has left is taken away by the next."""
        own = os.path.realpath(sys._MEIPASS) if hasattr(sys, '_MEIPASS') else None
        with suppress(OSError, UnblockError):
            for item in (self.folder / TEMP).iterdir() if self.idle() else ():
                if os.path.realpath(item) != own and time.time() - os.lstat(item).st_mtime > 120:
                    shutil.rmtree(item, ignore_errors=True)


class Unix(Place):
    """The common part of macOS and Linux: one closed folder, one socket for one account, one process per connection."""

    root, places = 0, ()

    # What everybody may see.

    def record(self):
        """What the helper on this computer says about itself, or None. Only a file of the administrator counts."""
        try:
            descriptor = os.open(self.folder / RECORD, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(descriptor, 'rb') as stream:
                info = os.fstat(descriptor)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != self.root or info.st_mode & 0o022:
                    return None
                return _read_record(stream.read(4096))
        except OSError:
            return None

    def user(self):
        return str(os.getuid())

    def number(self):
        """The account that asks for the installation."""
        return None if self.asker is None else int(self.asker)

    def _installed(self):
        return any(os.path.lexists(path) for path in (self.folder, *self.places))

    def exists(self, keep=None):
        return self._installed() or bool(self._staging(keep))

    def installing(self, keep=None):
        """True while a live installer holds flock on a staging dir or on the renamed target folder."""
        if any(self._staging_locked(path) for path in self._staging(keep)):
            return True
        return keep is None and os.path.lexists(self.folder) and self._staging_locked(self.folder)

    def listening(self):
        """Whether the system holds the socket of the helper."""
        return os.path.lexists(self.socket)

    def registered(self):
        return all(os.path.lexists(path) for path in self.places) and self.listening()

    def knock(self, _seconds=WAKE, cancelled=None):
        """A connection to the helper. The system answers it, so the other end has to be the administrator."""
        if cancelled and cancelled():
            raise UnblockError('interrupted')
        sock = socket.socket(socket.AF_UNIX)
        try:
            sock.settimeout(5)
            sock.connect(str(self.socket))
            if cancelled and cancelled():
                raise UnblockError('interrupted')
            if host.peer(sock) != self.root:
                raise UnblockError('helper_silent', 'another listener')
        except OSError as exc:
            sock.close()
            raise UnblockError('helper_silent', type(exc).__name__) from None
        except BaseException:
            sock.close()
            raise
        return host.unix_channel(sock, host.MAX_ANSWER)

    # What only the administrator does.

    def _parent(self):
        """The folder around ours. Nothing is put below a place that somebody else can change."""
        parent = self.folder.parent
        with suppress(FileExistsError):
            os.mkdir(parent)
            os.chmod(parent, 0o755)                 # This process makes everything for itself alone.
        if not parent.is_dir() or not closed(parent, self.root):
            raise UnblockError('helper_folder_unavailable')
        return parent

    @staticmethod
    def _closed_folder(path):
        os.mkdir(path, 0o700)

    @staticmethod
    def _folder(path):
        """Everybody may look what runs here with rights. Only the administrator may change it."""
        os.mkdir(path)
        os.chmod(path, 0o755)

    def _variables(self, folder):
        return dict(PATH=host.PATH, LC_ALL='C', TMPDIR=str(folder / TEMP))

    @staticmethod
    def session_folder():
        return host.Posix()._place()

    def idle(self):
        """Whether no session uses the administrator's folder of `elevated_host` at this moment."""
        import fcntl
        try:
            descriptor = os.open(self.session_folder(), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return True
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False
        finally:
            os.close(descriptor)

    @contextmanager
    def reserved(self):
        """Hold the place of a session, so that none runs and none begins. Nothing of it stays."""
        import fcntl
        folder, descriptor = self.session_folder(), None
        try:
            for _ in range(20):                     # The last session may just be taking its folder away.
                with suppress(FileExistsError):
                    os.mkdir(folder, 0o700)
                with suppress(FileNotFoundError):
                    descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if os.path.samestat(os.fstat(descriptor), os.lstat(folder)):
                        break
                if descriptor is not None:
                    os.close(descriptor)
                    descriptor = None
            else:
                raise UnblockError('device_busy')
        except BlockingIOError:
            os.close(descriptor)
            raise UnblockError('device_busy') from None
        try:
            yield
        finally:
            with suppress(OSError):                 # What a killed session has left there is for the next one.
                os.rmdir(folder)
            os.close(descriptor)

    @contextmanager
    def _hold_staging(self, fresh):
        """Mark the staging directory as owned by a live installer using a private 0o700 directory so others cannot block removal."""
        import fcntl
        lock_dir = fresh / TEMP
        with suppress(FileExistsError):
            os.mkdir(lock_dir, 0o700)
        descriptor = os.open(lock_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(descriptor)
            if info.st_uid != self.root or info.st_mode & 0o077:
                raise UnblockError('helper_folder_unavailable')
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        except BlockingIOError:
            raise UnblockError('device_busy') from None
        finally:
            os.close(descriptor)

    def _staging_locked(self, path):
        """Probe the private 0o700 lock directory with LOCK_SH so concurrent probes never block each other."""
        import fcntl
        try:
            descriptor = os.open(path / TEMP, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except OSError:
            return False
        try:
            info = os.fstat(descriptor)
            if info.st_uid != self.root or info.st_mode & 0o077:
                return False
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True
        finally:
            os.close(descriptor)

    def remove(self, keep=None, *, locked=False, expected=None, own_install=False):
        """Take it away and look again. The last step may end this very process, when the helper itself does it.

        Whoever has connected before finds no record any more when his session wants to begin, see `_talk`.
        """
        def other_installing():
            return any(self._staging_locked(path) for path in self._staging(keep)) if own_install else self.installing(keep)

        if other_installing():
            raise UnblockError('device_busy')
        guard = nullcontext() if locked else self.reserved() if self.exists(keep) or expected is not None else nullcontext()
        with guard:   # Without a helper the session belongs to a question.
            if other_installing():
                raise UnblockError('device_busy')
            if expected is not None and self.record() != expected:
                raise UnblockError('not_allowed')
            with suppress(OSError):
                os.unlink(self.folder / RECORD)
            self._delete(self.folder)
            self._leftovers(keep, own_install=own_install)
        self.unregister()
        if self.exists(keep) or self.listening():
            raise UnblockError('helper_left')

    # The conversation.

    def sound(self):
        """Whether this copy still belongs to the administrator alone."""
        try:
            return closed(self.folder, self.root) and all(
                info.st_uid == self.root and not info.st_mode & 0o022
                for info in (os.lstat(self.folder / name) for name in os.listdir(self.folder)))
        except OSError:
            return False

    def serve(self, talk):
        """The system hands the connection over as the first of the open files."""
        return talk(host.Posix())

    def arrived(self, session, owner):
        sock = socket.socket(fileno=os.dup(0))
        if sock.family != socket.AF_UNIX or host.peer(sock) != int(owner):
            raise UnblockError('not_allowed')
        session.prepare(owner)                      # Also closes the other copies of the connection.
        self._sweep_temp()
        return host.unix_channel(sock, host.MAX_REQUEST)

    def same(self, _channel, _owner):
        """The kernel has already named the account of this very connection."""
        return True


class Mac(Unix):
    folder = Path('/Library/PrivilegedHelperTools') / LABEL
    plist = Path('/Library/LaunchDaemons') / f'{LABEL}.plist'
    socket = Path('/private/var/run') / f'{LABEL}.sock'
    places = (plist,)
    commands = f'sudo launchctl bootout system/{LABEL}', f'sudo rm -rf {plist} {folder}'
    _TOOL = '/bin/launchctl'

    def problem(self):
        if not getattr(sys, 'frozen', False) or self._bundle() is None:
            return 'helper_needs_app'
        return None

    @staticmethod
    def _bundle():
        parents = Path(os.path.realpath(sys.executable)).parents
        return parents[2] if len(parents) > 2 and parents[2].suffix == '.app' else None

    def fill(self, fresh):
        bundle = self._bundle()
        if bundle is None:
            raise UnblockError('helper_needs_app')
        program = Path(os.path.realpath(sys.executable)).relative_to(bundle)
        _copy(bundle, fresh / 'Helper.app', asker=self.number())
        return [str(self.folder / 'Helper.app' / program), '--wireguard-guard', 'device']

    def _tidy(self, folder):
        host._run(['/bin/chmod', '-RN', str(folder)])       # An inherited access list would not show in the mode.

    def settings(self, owner, words):
        """launchd listens itself and starts one process for each connection. Nothing runs at the start of the computer."""
        return plistlib.dumps(dict(
            Label=LABEL, ProgramArguments=[*words, START], AssociatedBundleIdentifiers='org.proxyworkbench.app',
            Sockets=dict(Listener=dict(SockPathName=str(self.socket), SockPathOwner=int(owner), SockPathMode=0o600)),
            inetdCompatibility=dict(Wait=False), RunAtLoad=False, Umask=0o077, WorkingDirectory='/',
            EnvironmentVariables=self._variables(self.folder),
            # The second process of a session cleans up after a kill of the first one. launchd would end it as well.
            AbandonProcessGroup=True, ExitTimeOut=30, ProcessType='Interactive',
            HardResourceLimits=dict(Core=0), SoftResourceLimits=dict(Core=0)))

    def register(self, owner, words):
        if not closed(self.plist.parent, self.root):
            raise UnblockError('helper_folder_unavailable')
        _write(self.plist, self.settings(owner, words))
        for attempt in range(20):                   # An old one may need a moment to disappear.
            status, text = host._run([self._TOOL, 'bootstrap', 'system', str(self.plist)])
            if not status:
                return
            if attempt == 1:                        # Somebody has switched it off once. Only then: launchd never forgets this word.
                host._run([self._TOOL, 'enable', f'system/{LABEL}'])
            time.sleep(.5)
        raise UnblockError('helper_not_registered', f'launchctl {status}')

    def unregister(self):
        for path in (self.plist, self.socket):
            path.unlink(missing_ok=True)
        with suppress(OSError):                     # A new Mac has no such folder. It goes only when it is empty.
            self.folder.parent.rmdir()
        host._run([self._TOOL, 'bootout', f'system/{LABEL}'])


class Linux(Unix):
    folder = Path('/opt') / NAME
    units = Path('/etc/systemd/system')
    socket = Path('/run') / f'{NAME}.sock'
    places = (units / f'{NAME}.socket', units / f'{NAME}@.service')
    commands = f'sudo systemctl disable --now {NAME}.socket', f'sudo rm -rf {places[0]} {places[1]} {folder}'
    _TOOLS = ('/usr/bin', '/bin', '/usr/sbin', '/sbin')

    @classmethod
    def _tool(cls, name):
        return next((path for folder in cls._TOOLS if os.access(path := f'{folder}/{name}', os.X_OK)), None)

    def problem(self):
        # NixOS and others build this folder themselves, and a file of ours would vanish or could not be written.
        if not Path('/run/systemd/system').is_dir() or self.units.is_symlink() or not self.units.is_dir() or not self._tool(
                'systemctl'):
            return 'helper_needs_systemd'
        # Some installers, such as uv, share each file with a folder of their own by a second name. Nobody can tell that from a
        # file that was lent, so such an installation is not offered the helper.
        if not getattr(sys, 'frozen', False) and (_system_python() is None or not _whole(_PACKAGE, _NOT_COPIED)):
            return 'helper_needs_app'
        return None

    def fill(self, fresh):
        if getattr(sys, 'frozen', False):
            self._folder(fresh / 'bin')
            _copy_file(os.path.realpath(sys.executable), fresh / 'bin' / 'proxy-workbench', 0o755, self.number())
            return [str(self.folder / 'bin' / 'proxy-workbench'), '--wireguard-guard', 'device']
        python = _system_python()
        if python is None:
            raise UnblockError('helper_needs_app')
        self._folder(fresh / 'lib')
        _copy(_PACKAGE, fresh / 'lib' / _PACKAGE.name, _NOT_COPIED, self.number())
        _write(fresh / 'lib' / 'start.py', _STARTER)
        return [python, '-I', '-S', '-B', str(self.folder / 'lib' / 'start.py')]

    def _tidy(self, folder):
        if tool := self._tool('restorecon'):        # SELinux: a program below /opt/.../bin may be started by the system.
            host._run([tool, '-RF', str(folder)])

    def settings(self, owner, words):
        """systemd listens itself and starts one process for each connection: `(socket, service)`."""
        if any(not re.fullmatch(r'[\w./+-]{1,200}', word, re.A) for word in words):
            raise UnblockError('helper_needs_app')
        about = 'Description=Proxy Workbench: the VPN for the whole computer without a question each time'
        door = ('[Unit]', about, '', '[Socket]', f'ListenStream={self.socket}', f'SocketUser={int(owner)}',
                'SocketMode=0600', 'Accept=yes', 'MaxConnections=4', 'RemoveOnStop=yes', '', '[Install]',
                'WantedBy=sockets.target', '')
        # Only the first process is ended by systemd: it brings the network back, and its second process does the same after a kill.
        # Without a slice of its own, which systemd would keep after the helper is gone.
        work = ('[Unit]', about, 'CollectMode=inactive-or-failed', '', '[Service]', 'Slice=system.slice', f'ExecStart={" ".join((*words, START))}',
                'StandardInput=socket', 'StandardOutput=null', 'StandardError=null', 'KillMode=process',
                'TimeoutStopSec=30', 'LimitCORE=0', 'UMask=0077', 'WorkingDirectory=/',
                'Environment=' + ' '.join(f'{name}={value}' for name, value in self._variables(self.folder).items()),
                'ProtectHome=yes', 'RestrictSUIDSGID=yes', 'LockPersonality=yes', 'RestrictRealtime=yes', '')
        return '\n'.join(door).encode(), '\n'.join(work).encode()

    def _systemctl(self, *words):
        return host._run([self._tool('systemctl') or '/usr/bin/systemctl', '--no-ask-password', *words])[0]

    def register(self, owner, words):
        if not closed(self.units, self.root):
            raise UnblockError('helper_folder_unavailable')
        for path, text in zip(self.places, self.settings(owner, words)):
            _write(path, text)
            self._tidy(path)
        self._systemctl('daemon-reload')
        if status := self._systemctl('enable', '--now', f'{NAME}.socket'):
            raise UnblockError('helper_not_registered', f'systemctl {status}')

    def unregister(self):
        self._systemctl('stop', f'{NAME}.socket')       # It may still listen when its file has disappeared.
        self._systemctl('disable', f'{NAME}.socket')
        for path in (*self.places, self.units / 'sockets.target.wants' / f'{NAME}.socket', self.socket):
            path.unlink(missing_ok=True)
        self._systemctl('daemon-reload')
        self._systemctl('reset-failed', f'{NAME}.socket')


def place():
    """The helper of this system."""
    if sys.platform == 'win32':
        from .elevated_helper_windows import Windows
        return Windows()
    return Mac() if sys.platform == 'darwin' else Linux()


# -- what the application asks ---------------------------------------------

#: What the helper on this computer has answered to this process: its record, whether it has answered, and when that was.
_heard = [None, None, 0.0]


def _note(answered):
    _heard[:] = place().record(), answered, time.monotonic()


def asked_ago():
    """Seconds since somebody has last tried to speak to it."""
    return time.monotonic() - _heard[2]


def state():
    """What this computer has, without a question and without starting anything.

    `absent`; `ready`, and it has answered this process; `unsure`, everything is in its place, but nobody has spoken to it yet;
    `silent`, it did not answer; `old`, of another version, and `works` tells whether it understands this one; `newer`, of a
    program that knows more about its faults than this one; `other`, allowed by another account; `broken`, when parts of it are
    missing.
    """
    here = place()
    if not here.exists():
        return dict(state='absent', works=False)
    found = here.record()
    if found is None:
        return dict(state='broken', works=False)
    if found['owner'] != here.user():
        return dict(state='other', works=False)
    if not here.registered():
        return dict(state='broken', works=False)
    if int(found['generation']) > GENERATION:
        return dict(state='newer', works=False)
    works = found['contract'] == contract() and int(found['generation']) == GENERATION
    if not works or found['version'] != PRODUCT_VERSION:
        return dict(state='old', works=works)
    answered = _heard[1] if _heard[0] == found else None
    return dict(state='unsure' if answered is None else 'ready' if answered else 'silent', works=works)


@contextmanager
def _lifecycle():
    """Serialize in-process install, revoke and retire operations."""
    if not _LOCK.acquire(blocking=False):
        raise UnblockError('device_busy')
    try:
        yield
    finally:
        _LOCK.release()


def busy():
    """Whether an install, revoke or retire is currently in progress or staged."""
    return _LOCK.locked() or place().installing()


def outdated(here=None):
    """Whether a helper of an earlier generation lies here, one with a fault that this program knows about."""
    found = (here or place()).record()
    return found is not None and int(found['generation']) < GENERATION


def outdated_mine(here=None):
    """Whether an outdated helper belonging to this account is still on the computer."""
    here = here or place()
    found = here.record()
    return found is not None and int(found['generation']) < GENERATION and found['owner'] == here.user()


_retire_busy = False


def retire_busy():
    """Whether the last `retire()` call hit `device_busy` (so retrying later can succeed)."""
    return _retire_busy


def _allowed():
    """Single switch controlling whether the lasting helper feature is enabled."""
    try:
        from ..service import stay
        return bool(stay.ALLOWED)
    except ImportError:
        import ast
        try:
            source = (Path(__file__).resolve().parents[1] / 'service' / 'stay.py').read_text('utf-8')
            for node in ast.parse(source).body:
                if isinstance(node, ast.Assign) and any(
                        isinstance(target, ast.Name) and target.id == 'ALLOWED' for target in node.targets):
                    return bool(ast.literal_eval(node.value))
        except (OSError, SyntaxError, ValueError):
            pass
        return False


def problem():
    """Why the helper cannot be offered here, as a code, or None."""
    if not _allowed():
        return 'helper_not_needed'
    from . import elevated
    if (found := elevated.available()) is None or found['how'] == 'direct':
        return 'helper_not_needed'
    return place().problem()


def call(word, seconds=WAKE, *, cancelled=None):
    """Start the helper by speaking to it. Returns the channel after the first word, before the first answer."""
    here = place()
    channel = here.knock(seconds) if cancelled is None else here.knock(seconds, cancelled=cancelled)
    if cancelled and cancelled():
        channel.close()
        raise UnblockError('interrupted')
    try:
        channel.send(dict(helper=GREETING, do=word))
    except EOFError:
        channel.close()
        raise UnblockError('helper_silent', 'greeting') from None
    return channel


def heard(channel, word, seconds, silent='helper_silent'):
    """The answer with this word, or a refusal as an error."""
    try:
        answer = channel.receive(seconds)
    except (EOFError, TimeoutError, ValueError, RecursionError) as exc:
        raise UnblockError(silent, type(exc).__name__) from None
    if type(answer) is not dict or answer.get(word) != host.PROTOCOL:
        answer = answer if type(answer) is dict else {}
        code = answer.get('fatal')
        raise UnblockError(code if type(code) is str and re.fullmatch('[a-z_]{1,64}', code) else silent, answer.get('detail'))
    return answer


@contextmanager
def spoken(word, answer, seconds, *, check=None, cancelled=None):
    """One conversation with the helper: its channel and its first answer. Whether it has answered is remembered for `state`."""
    try:
        channel = call(word, seconds) if cancelled is None else call(word, seconds, cancelled=cancelled)
        try:
            first = heard(channel, answer, seconds)
        except BaseException:
            channel.close()
            raise
    except UnblockError as exc:
        if exc.code in ('helper_silent', 'not_allowed'):
            _note(False)
        raise
    ok = True if check is None else bool(check(first))
    _note(ok)
    yield channel, first


def session(cancelled=None):
    """The channel of a session that the helper has opened."""
    with spoken(SESSION, 'open', WAKE, cancelled=cancelled) as (channel, _):
        return channel


def answers(seconds=WAKE):
    """Whether the helper really starts and answers this account."""
    with suppress(UnblockError), spoken(LOOK, 'open', seconds,
                                        check=lambda first: first.get('contract') == contract()) as (channel, first):
        channel.close()
        return first.get('contract') == contract()
    return False


def allow(cancelled=lambda: False, ask=None):
    """Install or renew it. The system asks the person, and nothing has changed until then."""
    if not _allowed():
        raise UnblockError('helper_not_needed')
    from . import elevated
    if code := problem():
        raise UnblockError(code)
    with _lifecycle():
        if state()['state'] == 'newer':
            raise UnblockError('helper_newer')
        elevated.errand(STAY, cancelled, ask)
        if not answers():
            raise UnblockError('helper_silent')


def _leaves():
    """Ask the helper to take itself away. The account that has agreed needs no question for that: it only gives rights back.
    Returns whether it has gone. Does not wait 20 s if the helper never answered the connection.
    """
    try:
        channel = call(LEAVE, COPY)
    except UnblockError as exc:
        if exc.code == 'device_busy':
            raise
        if exc.code in ('helper_silent', 'not_allowed'):
            _note(False)
        return False
    try:
        heard(channel, 'done', COPY)
    except UnblockError as exc:
        if exc.code == 'device_busy':
            raise
        if exc.code == 'not_allowed':
            _note(False)
            return False
    finally:
        channel.close()
    end = time.monotonic() + 20                     # On macOS and Windows the last step ends the process that answers.
    while time.monotonic() < end:
        if state()['state'] == 'absent':
            return True
        time.sleep(.2)
    return False


def forget(cancelled=lambda: False, ask=None):
    """Take it away, with a question only when it does not go by itself."""
    from . import elevated
    with _lifecycle():
        here = place()
        if here.installing():
            raise UnblockError('device_busy')
        if (found := state()['state']) == 'absent' or found not in ('other', 'broken') and _leaves():
            return
        elevated.errand(LEAVE, cancelled, ask)
        if state()['state'] != 'absent' or here.installing():
            raise UnblockError('helper_left')


def retire():
    """Send a helper with a known fault away as soon as the repaired program runs, without a question and without waiting for
    the next connection. Returns whether it has gone. That of another account goes with the next question, see `clear_away`.
    """
    global _retire_busy
    if not _LOCK.acquire(blocking=False):
        _retire_busy = True
        return False
    try:
        here = place()
        found = here.record()
        if not outdated(here) or found['owner'] != here.user():
            _retire_busy = False
            return False
        try:
            gone = _leaves()
        except UnblockError as exc:
            _retire_busy = exc.code == 'device_busy'
            return False
        _retire_busy = False
        return gone
    finally:
        _LOCK.release()


def clear_away(here=None):
    """The same with the rights that somebody has just given to a session, for the helper of any account."""
    here = here or place()
    with suppress(Exception):                       # The session is what the person has asked for.
        if outdated(here):
            here.remove()


def by_hand():
    """The commands that take it away without this program, for an administrator. The guide has the same ones."""
    return list(place().commands)


# -- the administrator's process -------------------------------------------

def _change(word, argv, session, here):
    """Install or remove it for the application that has asked, after the question of the system."""
    met = host.meet(argv, session)
    if type(met) is int:
        return met
    code = 0
    try:
        met.send(dict(open=host.PROTOCOL))
        if word == STAY:
            here.install(argv[2])
        else:
            here.remove()
        met.send(dict(done=host.PROTOCOL))
    except UnblockError as exc:
        code = 4
        with suppress(EOFError):
            met.send(dict(fatal=exc.code, detail=exc.detail if type(exc.detail) is str else None))
    except Exception as exc:
        code = 4
        with suppress(EOFError):
            met.send(dict(fatal='helper_failed', detail=host._place_of(exc)))
    finally:
        met.end()
    return code


def _talk(session, here):
    """One conversation with the account that agreed."""
    found = here.record()
    if found is None or not here.sound():
        return 3
    try:
        channel = here.arrived(session, found['owner'])
        with host.limited(channel, HELLO):
            first = channel.receive(HELLO)
        if (type(first) is not dict or first.keys() != {'helper', 'do'} or first['helper'] != GREETING
                or first['do'] not in (SESSION, LOOK, LEAVE) or not here.same(channel, found['owner'])):
            return 3
    except (EOFError, TimeoutError, ValueError, RecursionError):
        return 6
    except UnblockError:
        return 3
    if first['do'] == SESSION:
        if int(found['generation']) != GENERATION or found['contract'] != contract():
            with suppress(EOFError):
                channel.send(dict(fatal='not_allowed'))
            channel.end()
            return 3
        return host.converse(session, channel, lambda: here.record() == found)
    try:
        if first['do'] == LEAVE:
            here.remove(expected=found)
            channel.send(dict(done=host.PROTOCOL))
        else:
            channel.send(dict(open=host.PROTOCOL, contract=contract()))
    except UnblockError as exc:
        with suppress(EOFError):
            channel.send(dict(fatal=exc.code))
        return 4
    except EOFError:
        return 6
    finally:
        channel.end()
    return 0


def main(argv, session=None, here=None):
    """`helper` from the system, `stay` or `leave` with the words of `elevated_host.main`, `check` after copying."""
    here, (word, *rest) = here or place(), argv
    if word == STAY and not _allowed():
        return 3
    if word in (STAY, LEAVE):
        return _change(word, rest, session or host._host(), here)
    if rest:
        return 2
    if word == CHECK:                               # Everything that a session needs is there.
        contract()
        if sys.platform == 'linux':
            from . import elevated_linux, nearby     # noqa: F401
        host._parts()
        return 0
    host.report = here.complain
    try:
        return here.serve(lambda opened: _talk(session or opened, here))
    except Exception as exc:
        here.complain(host._place_of(exc))
        raise
