"""A voluntary Tor Snowflake bridge: help a stranger behind censorship reach Tor.

The person chooses an installed `snowflake-proxy`; the application never downloads
it. The file is pinned by SHA-256 and a private copy of it is what runs. Nothing
starts without the token of a preview that was shown, and the bridge pauses on
battery, on a metered connection, outside the chosen hours and at the daily limit.

Options and log lines follow snowflake-proxy 2.15.5 (`proxy/main.go`,
`common/event/interface.go`).
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import hmac
import os
from pathlib import Path
from queue import SimpleQueue
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time

from ..nodes.model import UnblockError
from ..servers.portmap import load_private, save_private


_MAX_BINARY = 256 * 1024 * 1024
_VERSION = re.compile(rb'snowflake-proxy v?([0-9]+\.[0-9]+(?:\.[0-9]+)?)')
_STATS = re.compile(r'there were (\d{1,9}) (?:completed )?(?:successful )?connections\. '
                    r'Traffic Relayed \u2193 (\d{1,15}) KB(?: \([^)]*\))?, \u2191 (\d{1,15}) KB')
# 2.15 reports open, moderate and strict, earlier releases unrestricted and restricted.
_NAT = re.compile(r'NAT type: (open|moderate|strict|unrestricted|restricted|unknown)\s*$')
_HOURS = re.compile(r'([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)')
_POLL = 15.0
_COST = 60.0                        # On Windows the question about the connection starts a process.
_RETRY = (30, 3600)


@dataclass(frozen=True)
class Settings:
    """`hours` is local time, 'HH:MM-HH:MM', and may cross midnight. None means all day."""

    capacity: int = 5
    hours: str | None = None
    daily_mb: int | None = None
    on_battery: bool = False
    on_metered: bool = False

    def __post_init__(self):
        if (type(self.capacity) is not int or not 1 <= self.capacity <= 100
                or self.daily_mb is not None and (type(self.daily_mb) is not int or self.daily_mb < 1)
                or type(self.on_battery) is not bool or type(self.on_metered) is not bool
                or self.hours is not None and (type(self.hours) is not str or not _HOURS.fullmatch(self.hours))):
            raise UnblockError('invalid_settings')

    def open_at(self, moment):
        if self.hours is None:
            return True
        numbers = list(map(int, _HOURS.fullmatch(self.hours).groups()))
        start, end = numbers[0] * 60 + numbers[1], numbers[2] * 60 + numbers[3]
        now = moment.hour * 60 + moment.minute
        return start <= now < end if start < end else now >= start or now < end


# Starting an external program that may not outlive the application.

def stage(source, directory, digest=None):
    """Copy a chosen program into a private folder and return (path, SHA-256).

    The copy is what runs, so replacing the original later changes nothing.
    """
    target = Path(directory) / ('program.exe' if os.name == 'nt' else 'program')
    computed, size = hashlib.sha256(), 0
    try:
        if not os.path.isfile(source):          # Opening a named pipe would wait for its writer.
            raise ValueError
        with open(source, 'rb') as stream, open(target, 'xb') as copy:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise UnblockError('not_a_program')
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > _MAX_BINARY:
                    raise UnblockError('not_a_program')
                computed.update(block)
                copy.write(block)
        if os.name != 'nt':         # There it only makes the copy read-only, and Windows does not delete such a file.
            target.chmod(0o500)
    except (OSError, ValueError, TypeError):
        raise UnblockError('program_not_found') from None
    if digest is not None and not hmac.compare_digest(computed.hexdigest(), digest):
        raise UnblockError('program_changed')
    return target, computed.hexdigest()


def spawn(args, directory, **options):
    """Popen without a shell or inherited settings. On Windows a job ends it together with us."""
    environment = {key: str(directory) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME')}
    if os.name != 'nt':
        return subprocess.Popen(args, cwd=directory, env=environment, close_fds=True, umask=0o077,
                                start_new_session=True, **options)
    environment.update({key: str(directory) for key in ('USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP')})
    environment['SystemRoot'] = os.environ.get('SystemRoot', r'C:\Windows')
    child = subprocess.Popen(args, cwd=directory, env=environment, close_fds=True,
                             creationflags=subprocess.CREATE_NO_WINDOW, **options)
    try:
        child.job = _windows_job(child)
    except BaseException:
        end(child)
        raise
    return child


def _windows_job(child):
    """A kill-on-close job. The handle is closed by the system when this process ends."""
    import ctypes

    from proxy_workbench.vpn.wireguard import port_job as native
    kernel = native._kernel()
    assign = kernel.AssignProcessToJobObject
    assign.argtypes, assign.restype = [ctypes.c_void_p, ctypes.c_void_p], ctypes.c_int
    job = kernel.CreateJobObjectW(None, None)
    limits = native._Limits(flags=0x2000)       # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if (not job or not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            or not assign(job, int(child._handle))):
        if job:
            kernel.CloseHandle(job)
        raise UnblockError('program_start_failed')
    return kernel, job


def end(child, grace=3.0):
    """Stop our own child and wait for it."""
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(grace)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(5)
    job = getattr(child, 'job', None)
    if job is not None:
        child.job = None
        job[0].CloseHandle(job[1])


def ask(child, limit=4096, timeout=15.0):
    """The beginning of a short answer. A wrong program may print without end or never stop."""
    found = []
    reader = threading.Thread(target=lambda: found.append(child.stdout.read(limit)), daemon=True)
    reader.start()
    reader.join(timeout)
    end(child)
    reader.join(1)
    if reader.is_alive():                       # Something it started keeps the pipe open.
        return b''
    child.stdout.close()
    return found[0] if found else b''


# What the computer says about power and the price of traffic.

def _output(*args):
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return done.stdout if done.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ''


def metered(platform=sys.platform, run=_output):
    """True or False when the system knows that the current connection is paid by volume, else None."""
    if platform == 'darwin':
        device = re.search(r'interface: (\S+)', run('/sbin/route', '-n', 'get', 'default'))
        flags = device and run('/sbin/ifconfig', '-v', device[1])
        # The kernel marks a phone hotspot as expensive and Low Data Mode as constrained.
        return bool(re.search(r'flags=[0-9a-f]+<[^>]*\b(?:EXPENSIVE|CONSTRAINED)\b', flags)) if flags else None
    if platform == 'win32':
        shell = Path(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'WindowsPowerShell', 'v1.0',
                     'powershell.exe')
        value = run(str(shell), '-NoProfile', '-NonInteractive', '-Command',
                    '[void][Windows.Networking.Connectivity.NetworkInformation,Windows,ContentType=WindowsRuntime];'
                    '[Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile()'
                    '.GetConnectionCost().NetworkCostType').strip()
        return {'Unrestricted': False, 'Fixed': True, 'Variable': True}.get(value)
    # NMMetered: yes 1, no 2, guessed yes 3, guessed no 4.
    value = run('busctl', '--system', 'get-property', 'org.freedesktop.NetworkManager',
                '/org/freedesktop/NetworkManager', 'org.freedesktop.NetworkManager', 'Metered').split()
    return {'1': True, '3': True, '2': False, '4': False}.get(value[1]) if len(value) == 2 else None


def on_battery():
    from proxy_workbench.proxies.jobs.schedule import read_system_signal
    return read_system_signal().on_battery


class Volunteer:
    """One bridge. `start` follows the saved choice, `enable` needs the token of a shown preview."""

    def __init__(self, data, *, clock=time.time, battery=on_battery, paid=metered, arguments=()):
        self.path = Path(data) / 'unblock' / 'volunteer.json'
        self.clock, self.battery, self.paid = clock, battery, paid
        self._arguments = tuple(arguments)      # Extra options of the program, for a private broker.
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._closing = False
        self._thread = self._child = self._folder = self._reader = None
        self._offer = None
        self._phase, self._nat, self._since = 'off', None, None
        self._failures, self._retry_at = 0, 0.0
        self._cost, self._reports = (None, -_COST), SimpleQueue()
        self._saved = self._load()

    def _load(self):
        saved = load_private(self.path, {})
        try:
            settings = Settings(**saved.get('settings', {}))
            program = saved.get('program')
            if program is not None and (not re.fullmatch('[0-9a-f]{64}', program['sha256'])
                                        or type(program['path']) is not str or type(program['version']) is not str):
                raise ValueError
            count = {key: int(saved.get('count', {}).get(key, 0))
                     for key in ('people', 'kb', 'seconds', 'day', 'day_kb')}
        except (AttributeError, KeyError, TypeError, ValueError, UnblockError):
            raise UnblockError('storage_failed') from None
        return dict(enabled=saved.get('enabled') is True and program is not None, settings=settings,
                    program=program, count=count)

    def _save(self, **changes):
        """Store the state. A choice that could not be stored is not made."""
        saved = dict(self._saved, **changes)
        save_private(self.path, dict(saved, settings=asdict(saved['settings'])))
        self._saved = saved

    def connect(self, path, sha256=None):
        """Pin one installed snowflake-proxy. `sha256` is optional and compared when given."""
        if sha256 is not None and not re.fullmatch('[0-9a-fA-F]{64}', str(sha256)):
            raise UnblockError('invalid_hash')
        path = Path(path).expanduser()
        if not path.is_absolute():
            raise UnblockError('program_not_found')
        with tempfile.TemporaryDirectory(prefix='pwb-snow-', ignore_cleanup_errors=True) as folder:
            program, digest = stage(path, folder, sha256 and sha256.lower())
            try:
                output = ask(spawn([str(program), '-version'], folder, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
            except (OSError, subprocess.SubprocessError):
                raise UnblockError('not_a_snowflake_proxy') from None
        match = _VERSION.search(output)
        if match is None:
            raise UnblockError('not_a_snowflake_proxy')
        with self._lock:
            if self._saved['enabled'] and digest != self._saved['program']['sha256']:
                raise UnblockError('stop_first')
            self._save(program=dict(path=str(path), sha256=digest, version=match[1].decode()))
            return dict(sha256=digest, version=match[1].decode())

    def preview(self, settings=None):
        """Everything a person should know before saying yes. Codes, the interface has the words."""
        settings = settings or Settings()
        with self._lock:
            if self._saved['program'] is None:
                raise UnblockError('program_not_connected')
            # The token belongs to this answer only: another preview replaces it.
            self._offer = settings, secrets.token_urlsafe(24)
            return dict(
                confirm=self._offer[1],
                program=dict(version=self._saved['program']['version'], sha256=self._saved['program']['sha256']),
                settings=asdict(settings),
                ports=[],                       # WebRTC goes out through NAT. The router opens nothing.
                contacts=['snowflake-broker.torproject.net', 'snowflake.torproject.net', 'stun_servers'],
                sees=[dict(who='person_helped', sees=['your_ip']),
                      dict(who='tor_broker', sees=['your_ip', 'nat_type']),
                      dict(who='tor_bridge', sees=['your_ip']),
                      dict(who='your_provider', sees=['webrtc_traffic', 'traffic_volume']),
                      dict(who='you', sees=['person_ip', 'traffic_volume']),
                      dict(who='websites', sees=[])],
                warnings=['strangers_traffic', 'encrypted_not_readable', 'not_an_exit', 'upload_is_used',
                          'starts_with_application'])

    def enable(self, confirm):
        """Turn on what the last preview showed. The answer survives a restart until `disable`."""
        with self._lock:
            offer, self._offer = self._offer, None
            if offer is None or confirm != offer[1]:
                raise UnblockError('confirmation_required')
            self._save(enabled=True, settings=offer[0])
            self._failures, self._retry_at = 0, 0.0
            self._halt()                        # New settings need a new process.
        self.start()

    def disable(self):
        with self._lock:
            self._saved['enabled'] = False
            self._halt()                        # First of all, a full disk must not keep the bridge running.
            self._phase = 'off'
            self._save()

    def start(self):
        """Follow the saved choice in the background. Does nothing for a person who never agreed."""
        with self._lock:
            if not self._saved['enabled']:
                return
            self._closing = False
            if self._thread is not None and self._thread.is_alive():
                self._wake.set()                # `_run` leaves only under the lock, so it will see this.
                return
            self._thread = threading.Thread(target=self._run, name='unblock-volunteer', daemon=True)
            self._thread.start()

    def close(self):
        """Stop the program and the thread, keep the choice for the next start."""
        self._closing = True
        self._wake.set()
        thread = self._thread
        if thread is not None:
            thread.join(15)
        with self._lock:
            self._halt()
            self._phase = 'off'

    def _run(self):
        while True:
            self._wake.clear()
            with suppress(Exception):           # The pauses and limits depend on this thread.
                self.tick()
            with self._lock:
                if self._closing or not self._saved['enabled']:
                    self._thread = None
                    return
            self._wake.wait(_POLL)

    def _blocked(self):
        """Why the bridge must not run now, or None."""
        settings, count, now = self._saved['settings'], self._saved['count'], self.clock()
        if not settings.open_at(datetime.fromtimestamp(now)):
            return 'schedule'
        if settings.daily_mb is not None and count['day'] == self._today() and (
                count['day_kb'] >= settings.daily_mb * 1000):
            return 'daily_limit'
        if not settings.on_battery and self.battery():
            return 'battery'
        if not settings.on_metered:
            if time.monotonic() - self._cost[1] >= _COST:
                self._cost = self.paid(), time.monotonic()
            if self._cost[0]:
                return 'metered'
        return 'waiting' if now < self._retry_at else None

    def _today(self):
        return datetime.fromtimestamp(self.clock()).toordinal()

    def tick(self):
        """Compare the rules with the process once. Returns `state()`."""
        with self._lock:
            self._add_up()
            enabled = self._saved['enabled'] and not self._closing
        reason = self._blocked() if enabled else 'off'     # System commands run outside the lock.
        with self._lock:
            if not self._saved['enabled'] or self._closing:
                reason = 'off'
            if self._child is not None and self._child.poll() is not None:
                self._halt()
                self._failures += 1
                self._retry_at = self.clock() + min(_RETRY[0] * 2 ** (self._failures - 1), _RETRY[1])
                reason = reason or 'waiting'
            if reason is not None:
                self._halt()
                self._phase = reason
            elif self._child is None:
                try:
                    self._launch()
                    self._phase = 'running'
                except UnblockError as exc:
                    self._phase = exc.code      # 'program_changed' needs a new `connect`.
            elif self.clock() - self._since > 600:
                self._failures = 0
            return self.state()

    def _launch(self):
        program = self._saved['program']
        self._folder = self.path.parent / 'snowflake'       # A fixed place, so a crash leaves no pile of copies.
        shutil.rmtree(self._folder, ignore_errors=True)
        try:
            self._folder.mkdir(mode=0o700)
            copy, _ = stage(program['path'], self._folder, program['sha256'])
            # A summary each minute feeds the counter. It also ends an orphan on Unix:
            # a Go program that writes to a closed stderr is stopped by SIGPIPE.
            self._child = spawn([str(copy), '-capacity', str(self._saved['settings'].capacity),
                                 '-summary-interval', '1m', *self._arguments], self._folder,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except (OSError, UnblockError) as exc:
            self._discard()
            raise exc if isinstance(exc, UnblockError) else UnblockError('program_start_failed') from None
        self._since, self._nat = self.clock(), None
        self._reader = threading.Thread(target=self._read, args=(self._child,), daemon=True)
        self._reader.start()

    def _read(self, child):
        """Two known lines are used. Nothing of the program's log is kept."""
        while line := child.stderr.readline(4096):
            text = line.decode('utf-8', 'replace')
            stats, nat = _STATS.search(text), _NAT.search(text)
            if stats:
                self._reports.put(tuple(map(int, stats.groups())))
                self._wake.set()            # The daily limit may be reached.
            elif nat:
                self._nat = nat[1]

    def _add_up(self):
        count, changed = self._saved['count'], False
        while not self._reports.empty():
            people, inbound, outbound = self._reports.get()
            if count['day'] != self._today():
                count.update(day=self._today(), day_kb=0)
            # Each relayed byte is received once and sent once by this computer.
            line, changed = 2 * (inbound + outbound), True
            count.update(people=count['people'] + people, kb=count['kb'] + line,
                         day_kb=count['day_kb'] + line, seconds=count['seconds'] + 60)
        if changed:
            with suppress(UnblockError):
                self._save()

    def _halt(self):
        child, self._child = self._child, None
        if child is not None:
            end(child)
            self._reader.join(2)
            child.stderr.close()
            self._since = None
            self._add_up()
        self._discard()

    def _discard(self):
        folder, self._folder = self._folder, None
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)

    def state(self):
        """`phase` is 'running', 'off' or the reason for a pause. The counters never hold an address."""
        with self._lock:
            self._add_up()
            count, program = self._saved['count'], self._saved['program']
            return dict(enabled=self._saved['enabled'], phase=self._phase, nat=self._nat, since=self._since,
                        version=program and program['version'], settings=asdict(self._saved['settings']),
                        people=count['people'], traffic_mb=count['kb'] // 1000, minutes=count['seconds'] // 60,
                        today_mb=count['day_kb'] // 1000 if count['day'] == self._today() else 0)
