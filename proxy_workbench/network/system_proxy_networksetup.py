"""Write the HTTP and HTTPS proxy of one macOS service with /usr/sbin/networksetup.

An ordinary process cannot take the SystemConfiguration preferences lock.
Apple entitles networksetup to do so, and it writes for an administrator
without a password. What it guarantees, read from version 1.8.4:

* `-setwebproxy` stores the address and turns the proxy on in one commit,
  `-setwebproxystate` stores only the switch. No option removes a key.
* The service is found by its name, ignoring case. macOS translates default
  names such as "Wi-Fi" for each program, but not for this one, so a name read
  elsewhere can be unknown here. Only `-listnetworkserviceorder` has the right one.
* Status 14 comes before any access to the settings. It means that the account
  is not an administrator or that macOS asks for a password every time.

One route takes at least two runs, so the pair is not atomic. Each run follows
a fresh comparison, and a private file keeps a mark of the exchange in progress.
Only that mark lets recovery finish a half-written pair. The file is also
locked, and every run inherits the lock: a command that outlived a killed
process is waited for before the settings are read again.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from proxy_workbench.base.file_vault import _durable_file
from .system_proxy import ProxyError
from .system_proxy_macos_service import folded


TOOL = '/usr/sbin/networksetup'
LOCK = 'system-proxy-networksetup.lock'
OPTIONS = {'HTTP': '-setwebproxy', 'HTTPS': '-setsecurewebproxy'}
_ROW = re.compile(r'^\((\d+|\*)\) (.+)\n\(Hardware Port: .*, Device: (.*)\)$', re.M)
_ENVIRONMENT = {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LC_ALL': 'C'}
_ADMINISTRATOR_REQUIRED = 14
_RUN_SECONDS = 10
_LOCK_SECONDS = 3
_SETTLE = (0, 0.05, 0.1, 0.2, 0.4, 0.8, 0.8)


class Refused(ProxyError):
    """networksetup does not write for this account. Nothing was changed."""


class _Changed(ProxyError):
    """Somebody else changed the settings or the network."""


@dataclass(frozen=True)
class View:
    """One observation: the saved fields and the routes in use now."""
    scope: str
    name: str
    stored: dict
    live: dict


def canonical(fields):
    """Spell equal settings one way. A missing switch is off, an empty address is absent."""
    result = {}
    for scheme in OPTIONS:
        result[scheme + 'Enable'] = fields.get(scheme + 'Enable', 0)
        for key in (scheme + 'Proxy', scheme + 'Port'):
            if key in fields and fields[key] != '' and (type(fields[key]) is not int or fields[key] != 0):
                result[key] = fields[key]
    return result


def active(fields):
    """The routes applications get. macOS ignores a proxy without an address."""
    return {scheme: (fields[scheme + 'Proxy'], fields[scheme + 'Port']) for scheme in OPTIONS
            if fields.get(scheme + 'Enable') and {scheme + 'Proxy', scheme + 'Port'} <= fields.keys()}


def _part(fields, scheme):
    return tuple(fields.get(scheme + key) for key in ('Enable', 'Proxy', 'Port'))


def _merge(fields, scheme, part):
    changed = {k: v for k, v in fields.items() if k not in {scheme + key for key in ('Enable', 'Proxy', 'Port')}}
    changed.update((scheme + key, value) for key, value in zip(('Enable', 'Proxy', 'Port'), part) if value is not None)
    return changed


def _moves(scheme, name, start, goal):
    """Commands for one protocol, each with the fields it leaves behind."""
    option = OPTIONS[scheme]
    enabled, host, port = goal
    if start != goal and (enabled or start[1:] != goal[1:]):
        start = (1, host, port)
        yield [option, name, host or 'Empty', str(port or 0)], start
    if start != goal:
        yield [option + 'state', name, 'off'], goal


def _plan(view, goal):
    stored, result = view.stored, []
    for scheme in OPTIONS:
        for command, part in _moves(scheme, view.name, _part(stored, scheme), _part(goal, scheme)):
            stored = _merge(stored, scheme, part)
            result.append((command, stored))
    if not result and view.live != active(goal):
        # The right fields are saved but not in use. Saving the same value
        # again makes macOS apply the file.
        enabled, host, port = _part(goal, 'HTTP')
        command = ([OPTIONS['HTTP'], view.name, host, str(port)] if enabled
                   else [OPTIONS['HTTP'] + 'state', view.name, 'off'])
        result.append((command, stored))
    return result


class Trail:
    """Every state that an exchange between two settings can leave behind."""

    def __init__(self, one, other):
        self.parts = {}
        for scheme in OPTIONS:
            a, b = _part(one, scheme), _part(other, scheme)
            # The tool reads this word as an empty address.
            if any(type(part[1]) is str and part[1].lower() == 'empty' for part in (a, b)):
                raise ProxyError('unsupported_settings')
            self.parts[scheme] = {a, b} | {part for ends in ((a, b), (b, a))
                                           for _, part in _moves(scheme, '', *ends)}
        self.pair = sorted(json.dumps(fields, sort_keys=True) for fields in (one, other))

    def mark(self, scope):
        return hashlib.sha256(json.dumps([scope, *self.pair]).encode('utf-8')).hexdigest().encode('ascii')

    def covers(self, view):
        for scheme, parts in self.parts.items():
            routes = {active(_merge({}, scheme, part)).get(scheme) for part in parts}
            if _part(view.stored, scheme) not in parts or view.live.get(scheme) not in routes:
                return False
        return True


class _Guard:
    """The locked private file. Its only content is the mark of an unfinished exchange."""

    def __init__(self, fd):
        self.fd = fd
        self.earlier = b''

    def holds(self, mark):
        return os.pread(self.fd, len(mark) + 1, 0) == mark

    def start(self, mark):
        self.earlier = os.pread(self.fd, len(mark), 0)
        self.write(mark)

    def cancel(self):
        """No command ran. An older unfinished exchange stays unfinished."""
        self.write(self.earlier)

    def write(self, mark):
        os.ftruncate(self.fd, 0)
        os.pwrite(self.fd, mark, 0)
        _durable_file(self.fd)


class NetworkSetup:
    """Construction performs no I/O."""

    def __init__(self, directory, tool=TOOL):
        self.directory = Path(directory)
        self.tool = tool
        self._known = None, ''

    @contextmanager
    def exclusive(self):
        import fcntl
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.directory / LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            deadline = time.monotonic() + _LOCK_SECONDS
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise ProxyError('session_busy') from None
                    time.sleep(0.05)
            yield _Guard(fd)
        finally:
            os.close(fd)

    def _start(self, command, **options):
        # A new session keeps a terminal's Ctrl+C away from a running write.
        return subprocess.run([self.tool, *command], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=_RUN_SECONDS, cwd='/', env=_ENVIRONMENT, start_new_session=True, **options)

    def service(self, own, every, interface):
        """The tool's name for the service of this interface.

        `own` are the names that this process knows for it, `every` all names of
        the current set. The tool is asked again only after one of them changed.
        """
        key = own, every, interface
        if self._known[0] != key:
            found = self._find(own, interface)
            # A localised default may differ, but a name belonging to another service is never ours.
            if folded(found) not in map(folded, own) and folded(found) in map(folded, every):
                raise ProxyError('ambiguous_service')
            self._known = key, found
        return self._known[1]

    def _find(self, own, interface):
        try:
            done = self._start(['-listnetworkserviceorder'], stdout=subprocess.PIPE)
        except (FileNotFoundError, PermissionError):
            return own[0]  # Writing is refused too, and the password window needs no name.
        except subprocess.TimeoutExpired:
            raise ProxyError('read_failed') from None
        if done.returncode or len(done.stdout) > 1024 * 1024:
            raise ProxyError('ambiguous_service')
        try:
            listing = done.stdout.decode('utf-8').replace('\r\n', '\n')
        except UnicodeError:
            raise ProxyError('read_failed') from None
        rows = _ROW.findall(listing)
        if len(rows) > 512 or len(rows) != len(re.findall(r'^\([0-9*]', listing, re.M)):
            raise ProxyError('ambiguous_service')
        found = [name for number, name, device in rows if device == interface and number != '*']
        if len(found) > 1:
            names = {folded(name) for name in own}
            found = [name for name in found if folded(name) in names]
        if len(found) != 1 or [folded(name) for _, name, _ in rows].count(folded(found[0])) != 1:
            raise ProxyError('ambiguous_service')
        return found[0]

    def _run(self, command, guard):
        try:
            done = self._start(command, stdout=subprocess.DEVNULL, pass_fds=(guard.fd,))
        except (FileNotFoundError, PermissionError):
            raise Refused('write_failed') from None
        except subprocess.TimeoutExpired:
            raise ProxyError('write_failed') from None
        if done.returncode == _ADMINISTRATOR_REQUIRED:
            raise Refused('write_failed')
        if done.returncode:
            raise ProxyError('write_failed')

    def exchange(self, guard, observe, view, goal, trail):
        """Bring the saved fields from an accepted view to the goal and wait until they are in use.

        False means that somebody else changed the settings first. After that and
        after Refused no command ran. Any other error leaves the mark, because some
        of the commands may have run.
        """
        def check(stored):
            now = observe()
            if (now is None or (now.scope, now.name, now.stored) != (view.scope, view.name, stored)
                    or not trail.covers(now)):
                raise _Changed('settings_changed')
            return now

        stored = view.stored
        guard.start(trail.mark(view.scope))
        for number, (command, after) in enumerate(_plan(view, goal)):
            try:
                check(stored)
                self._run(command, guard)
            except (Refused, _Changed) as error:
                if number:
                    raise ProxyError('write_failed') from None
                guard.cancel()
                if type(error) is Refused:
                    raise
                return False
            stored = after
        for delay in _SETTLE:
            if delay:
                time.sleep(delay)
            if check(goal).live == active(goal):
                guard.write(b'')
                return True
        raise ProxyError('write_unverified')
