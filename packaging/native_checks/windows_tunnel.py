"""Exercise the Windows tunnel service, Wintun and WFP on a disposable GitHub machine.

Installs the real service through the Service Control Manager, lets it raise
Wintun and load the persistent guard, then checks that direct traffic is
refused, stays refused after the service is killed, that a restart accepts the
saved registration, and that only a release restores direct traffic. The core
needs a public HTTPS server to connect to, not a working proxy.

The guard also cuts this machine off from GitHub. A scheduled task running as
SYSTEM removes it three minutes after each arming, whatever happens to this
process. The task is rehearsed on a provider without filters first.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import ctypes as c
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from typing import NamedTuple
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'native' / 'windows-tun'
SERVICE = 'ProxyWorkbenchTunnel'
TASK = 'ProxyWorkbenchGuardRescue'
CORE = 'mihomo.exe'
RESCUE_SECONDS = 180
CYCLE_SECONDS = 150  # leaves the rescue task a margin over our own cleanup
START_SECONDS = 75
PROBE_SECONDS = 4
#: Public HTTPS servers with literal addresses. The first reachable one plays the exit.
EXITS = ('1.1.1.1', '8.8.8.8', '9.9.9.9')
#: No LAN exception exists in the guard, so the platform's own address must close too.
PLATFORM = ('168.63.129.16', 80)

# Object numbers of guard_windows.go: guardID(n).
PROVIDER, SUBLAYER = 1, 2
BLOCKS = (3, 4)
FAMILIES = ('ipv4', 'ipv6')  # of the two blocks
SESSION = (5, 6, 7, 8, 9)
ACTION_BLOCK = 0x1001

FILTER_MISSING = 0x80320003
PROVIDER_MISSING = 0x80320005
SUBLAYER_MISSING = 0x80320007
ACCESS_REFUSED = 10013  # WSAEACCES, the ALE verdict for connect()
CRASHED, SERVICE_ERROR = 1067, 1066

_SYSTEM32 = 0x800
_DWORD = c.c_uint32
_ESTABLISHED = range(5, 12)  # MIB_TCP_STATE_ESTAB through TIME_WAIT


class Refused(Exception):
    """The machine is not one that this check may cut off."""


class CheckError(Exception):
    """A failed expectation. The guard is always removed before it is reported."""


def require_disposable(environ=None, platform=None):
    environ = os.environ if environ is None else environ
    if environ.get('GITHUB_ACTIONS') != 'true' or environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise Refused('requires a disposable GitHub-hosted machine')
    if (platform or sys.platform) != 'win32':
        raise Refused('requires Windows')


class Report:
    """Print every result at once. The log survives even if the machine does not."""

    def __init__(self, out=lambda line: print(line, flush=True)):
        self.rows = []
        self.out = out

    def note(self, name, **detail):
        self._add(dict(check=name, **detail))

    def check(self, name, ok, **detail):
        self._add(dict(check=name, ok=bool(ok), **detail))
        if not ok:
            raise CheckError(name)

    def _add(self, row):
        self.rows.append(row)
        self.out(json.dumps(row, sort_keys=True))


# Filtering engine


def object_key(number):
    return uuid.UUID(f'9fe5f78b-891c-4384-ad56-8ae654465d{number:02x}')


class _Blob(c.Structure):
    _fields_ = [('size', _DWORD), ('data', c.c_void_p)]


class _Value(c.Structure):
    _fields_ = [('kind', _DWORD), ('value', c.c_uint64)]


class _Provider(c.Structure):
    """FWPM_PROVIDER0."""
    _fields_ = [('key', c.c_ubyte * 16), ('name', c.c_wchar_p), ('description', c.c_wchar_p),
                ('flags', _DWORD), ('data', _Blob), ('service', c.c_wchar_p)]


class _Filter(c.Structure):
    """FWPM_FILTER0 on 64-bit Windows."""
    _fields_ = [
        ('key', c.c_ubyte * 16), ('name', c.c_void_p), ('description', c.c_void_p), ('flags', _DWORD),
        ('provider', c.c_void_p), ('data', _Blob), ('layer', c.c_ubyte * 16), ('sublayer', c.c_ubyte * 16),
        ('weight', _Value), ('condition_count', _DWORD), ('conditions', c.c_void_p),
        ('action', _DWORD), ('callout', c.c_ubyte * 16), ('context', c.c_uint64 * 2),
        ('reserved', c.c_void_p), ('id', c.c_uint64), ('effective_weight', _Value),
    ]


class Guard(NamedTuple):
    """What the engine holds under the project's fixed keys."""
    registration: bytes | None = None
    blocks: tuple = ()  # IDs of persistent block filters
    session: int = 0  # temporary exceptions of a live service
    damaged: bool = False  # one of the two blocks is missing, not persistent or not a block


class Wfp:
    """Independent of the Go service, so a broken service can neither hide nor keep a guard."""

    def __init__(self):
        api = c.WinDLL('fwpuclnt.dll', winmode=_SYSTEM32)
        handle, key, out = c.c_void_p, c.c_void_p, c.c_void_p
        for name, args in (
                ('FwpmEngineOpen0', [c.c_wchar_p, _DWORD, c.c_void_p, c.c_void_p, c.POINTER(c.c_void_p)]),
                ('FwpmEngineClose0', [handle]),
                ('FwpmFilterGetByKey0', [handle, key, out]), ('FwpmFilterDeleteByKey0', [handle, key]),
                ('FwpmProviderGetByKey0', [handle, key, out]), ('FwpmProviderDeleteByKey0', [handle, key]),
                ('FwpmSubLayerDeleteByKey0', [handle, key]),
                ('FwpmProviderAdd0', [handle, c.POINTER(_Provider), c.c_void_p])):
            function = getattr(api, name)
            function.argtypes, function.restype = args, _DWORD
        api.FwpmFreeMemory0.argtypes, api.FwpmFreeMemory0.restype = [c.c_void_p], None
        self.api = api
        self.engine = c.c_void_p()

    def __enter__(self):
        code = self.api.FwpmEngineOpen0(None, 10, None, None, c.byref(self.engine))  # RPC_C_AUTHN_WINNT
        if code:
            raise CheckError(f'engine_open_{code:08x}')
        return self

    def __exit__(self, *_):
        self.api.FwpmEngineClose0(self.engine)

    def _get(self, function, number, kind, missing, read):
        pointer = c.POINTER(kind)()
        code = function(self.engine, _guid(number), c.byref(pointer))
        if code == missing:
            return None
        if code:
            raise CheckError(f'engine_read_{code:08x}')
        try:
            return read(pointer.contents)
        finally:
            self.api.FwpmFreeMemory0(c.byref(pointer))

    def filter(self, number):
        return self._get(self.api.FwpmFilterGetByKey0, number, _Filter, FILTER_MISSING,
                         lambda row: (row.id, bool(row.flags & 1), row.action))

    def registration(self):
        return self._get(self.api.FwpmProviderGetByKey0, PROVIDER, _Provider, PROVIDER_MISSING,
                         lambda row: c.string_at(row.data.data, row.data.size) if row.data.size else b'')

    def read(self):
        return describe(self.registration(), [self.filter(n) for n in BLOCKS], [self.filter(n) for n in SESSION])

    def plant(self):
        """A provider alone matches no packets. It only proves that the rescue task works."""
        row = _Provider(_guid(PROVIDER), 'Proxy Workbench rescue rehearsal', None, 0, _Blob(), None)
        code = self.api.FwpmProviderAdd0(self.engine, c.byref(row), None)
        if code:
            raise CheckError(f'engine_add_{code:08x}')

    def remove(self):
        """Lift the blocks first, each in its own implicit transaction. Return the failures."""
        steps = [(self.api.FwpmFilterDeleteByKey0, n, FILTER_MISSING) for n in BLOCKS + SESSION]
        steps += [(self.api.FwpmSubLayerDeleteByKey0, SUBLAYER, SUBLAYER_MISSING),
                  (self.api.FwpmProviderDeleteByKey0, PROVIDER, PROVIDER_MISSING)]
        codes = {number: function(self.engine, _guid(number)) for function, number, missing in steps}
        missing = {number: code for _, number, code in steps}
        return {n: f'{code:08x}' for n, code in codes.items() if code not in (0, missing[n])}


def _guid(number):
    return (c.c_ubyte * 16).from_buffer_copy(object_key(number).bytes_le)


def describe(registration, blocks, session):
    found = [row for row in blocks if row]
    whole = [row[0] for row in found if row[1] and row[2] == ACTION_BLOCK]
    damaged = bool(found or registration) and len(whole) != len(BLOCKS)
    return Guard(registration, tuple(whole), sum(row is not None for row in session), damaged)


def remove_guard(attempts=10, pause=time.sleep, engine=Wfp):
    """Repeat, because a dying service can still hold the sublayer for a moment."""
    failures = {}
    for attempt in range(attempts):
        if attempt:
            pause(1)
        try:
            with engine() as session:
                failures = session.remove()
                if session.read() == Guard() and not failures:
                    return {}
        except CheckError as error:  # the engine can be busy with the service's own transaction
            failures = {0: str(error)}
    return failures or {0: 'still_present'}


def rescue(folder, *, run=subprocess.run, remove=remove_guard):
    """Entry point of the scheduled task. It has no runner environment, only the marker of
    an accepted run, and can remove nothing except this project's service and guard."""
    if not (folder / 'armed').is_file():
        raise Refused('no accepted run left a marker')
    row = {}
    try:
        run(_kill(*_OUR_SERVICE), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as error:
        row['kill'] = type(error).__name__  # the block must go even if the service cannot be stopped
    failures = remove()
    with (folder / 'rescue.log').open('a', encoding='utf-8') as log:
        log.write(json.dumps(dict(row, at=round(time.time()), failures=failures)) + '\n')
    return 1 if failures else 0


# Observations


class Row(NamedTuple):
    state: int
    local: tuple
    remote: tuple
    pid: int


def tcp_rows(raw):
    """MIB_TCPTABLE_OWNER_PID. Ports keep network order in the low 16 bits."""
    def end(address, port):
        return socket.inet_ntoa(struct.pack('<I', address)), socket.ntohs(port & 0xffff)

    count, = struct.unpack_from('<I', raw)
    rows = (struct.unpack_from('<6I', raw, 4 + 24 * i) for i in range(count))
    return [Row(state, end(a, p), end(b, q), pid) for state, a, p, b, q, pid in rows]


def core_connection(rows, known, exit_, pids):
    """A completed handshake of the core with the exit. TIME_WAIT rows no longer name a process,
    so ignore local ports that already existed. A SYN alone never counts."""
    return any(row.remote == exit_ and row.state in _ESTABLISHED and row.local not in known
               and (row.pid in pids or (row.pid == 0 and row.state == 11)) for row in rows)


def dns_query(number):
    return struct.pack('>6H', number, 0x100, 1, 0, 0, 0) + b'\x07example\x03com\0' + struct.pack('>2H', 1, 1)


def probe(kind, source, host, port, timeout=PROBE_SECONDS):
    """'open', 'timeout' or the socket error. A source address selects its interface on Windows."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM if kind == 'udp' else socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            if source:
                s.bind((source, 0))
            s.connect((host, port))
            if kind == 'udp':
                query = dns_query(os.getpid() & 0xffff)
                s.send(query)
                if s.recv(512)[:2] != query[:2]:
                    return 'mismatch'
    except TimeoutError as error:
        return error.errno or 'timeout'
    except OSError as error:
        return getattr(error, 'winerror', None) or error.errno or 'error'
    return 'open'


def loopback():
    with socket.create_server(('127.0.0.1', 0)) as server:
        return probe('tcp', None, *server.getsockname()[:2]) == 'open'


def offer_ipv6():
    """One multicast datagram per interface. A hosted machine has no IPv6 route to test with,
    so the drop counter below is the only trace of what the IPv6 block did."""
    for index, _ in socket.if_nameindex():
        try:
            with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as s:
                s.sendto(b'pwb', ('ff02::1', 9, 0, index))
        except OSError:
            pass  # no IPv6 here, or the verdict itself


def attributed_drops(raw, filters):
    """Count packets that Windows itself says our filters dropped, by address family."""
    counts = dict.fromkeys(FAMILIES, 0)
    try:
        for event in ET.fromstring(raw).iter('classifyDrop'):
            family = filters.get(int(event.findtext('filterId') or 0))
            if family:
                counts[family] += 1
    except (ET.ParseError, ValueError):
        return None
    return counts


# Installation inputs


def profile_bytes(host, resolver, port=443):
    """The project's own export for one HTTPS exit, exactly as an owner would approve it."""
    from proxy_workbench.vpn import core as vpn_core
    from proxy_workbench.vpn.exits import Source, parse_exit

    access = parse_exit(f'https://{host}:{port}', source=Source.OWNER_APPROVED)
    return vpn_core.default_route_document([access], resolver, target='windows').to_bytes()


def core_bytes(arch, archive=None):
    from proxy_workbench.vpn import distribution as dist

    pin = next(iter(dist._pins('windows-' + arch).values()))
    with (dist._local_archive(archive, pin) if archive else dist._download(pin)) as packed, io.BytesIO() as out:
        dist._unpack(packed, pin, out)
        return pin, out.getvalue()


def installation(service, pin, core, profile):
    from proxy_workbench.vpn.windows import service as vpn_windows_service

    approval = vpn_windows_service.approval_bytes(hashlib.sha256(profile).hexdigest(), pin)
    return {'service.exe': service, CORE: core, 'profile.json': profile,
            'profile.sha256': approval, 'guard.approval': b'pwb-wfp-v1 ' + approval}


def select_arch():
    from proxy_workbench.vpn import distribution as dist

    native = dist._windows_machine()
    if native == 'amd64' and dist._avx2() is False:
        return 'amd64-compatible'
    if native not in ('amd64', 'arm64'):
        raise CheckError('unsupported_architecture')
    return native


def build_service(arch, output):
    env = dict(os.environ, GOOS='windows', GOARCH=arch.removesuffix('-compatible'), GOAMD64='v1',
               CGO_ENABLED='0', GOTOOLCHAIN='local')
    subprocess.run(['go', 'build', '-mod=readonly', '-trimpath', '-buildvcs=false', '-o', str(output), '.'],
                   cwd=SOURCE, env=env, check=True, timeout=600)
    return output.read_bytes()


# The machine


def _tool(name):
    return str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / name)


def _kill(*target):
    return [_tool('taskkill.exe'), '/F', *target]


_OUR_SERVICE = '/FI', f'SERVICES eq {SERVICE}', '/IM', '*'


# The values come from the environment, so no path is ever interpolated into the script.
_ARM = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$run = '-I -B "{0}" --rescue "{1}"' -f $env:PWB_SCRIPT, $env:PWB_FOLDER
$action = New-ScheduledTaskAction -Execute $env:PWB_PYTHON -Argument $run
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds([int]$env:PWB_SECONDS) `
    -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Minutes 20)
$principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$null = Register-ScheduledTask -TaskName $env:PWB_TASK -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force
$next = (Get-ScheduledTaskInfo -TaskName $env:PWB_TASK).NextRunTime
[int]($next - (Get-Date)).TotalSeconds
'''


class State(NamedTuple):
    name: str  # stopped, transition, active, unknown
    pid: int = 0
    error: int = 0
    specific: int = 0


class Machine:
    """All changes to the machine. Every method here is reversible by `restore`."""

    def __init__(self, files, exit_, targets, uplink, folder):
        self.files, self.exit, self.targets, self.uplink, self.folder = files, exit_, targets, uplink, folder
        self.filters = {}
        self.until = float('inf')
        self.root = None
        self.installed = self.armed = False

    # Control

    def _run(self, *command, codes=(0,), env=None, timeout=60):
        result = subprocess.run(command, capture_output=True, env=env, timeout=timeout, stdin=subprocess.DEVNULL)
        if codes and result.returncode not in codes:
            text = (result.stdout + result.stderr).decode('utf-8', 'replace').strip()[-400:]
            raise CheckError(f'{Path(command[0]).stem}_{result.returncode}: {text}')
        return result

    def absent(self):
        return self._run(_tool('sc.exe'), 'query', SERVICE, codes=()).returncode == 1060

    def install(self):
        from proxy_workbench.vpn.windows import service as control

        path = control._service_path()
        self.root = Path(path.strip('"')).parent
        self.root.mkdir()
        self.installed = True
        system, admins = '*S-1-5-18', '*S-1-5-32-544'
        self._run(_tool('icacls.exe'), str(self.root), '/inheritance:r', '/grant:r', system + ':(OI)(CI)F',
                  '/grant:r', admins + ':(OI)(CI)F')
        for name, data in self.files.items():
            (self.root / name).write_bytes(data)
        self._run(_tool('icacls.exe'), str(self.root), '/setowner', admins, '/T')
        self._run(_tool('sc.exe'), 'create', SERVICE, 'binPath=', path, 'type=', 'own', 'start=', 'demand',
                  'obj=', 'LocalSystem')

    def _control(self, use):
        """The same SCM calls as Desktop, which only an ordinary user may make through the panel."""
        from proxy_workbench.vpn.windows import service as control

        api = control._bind()
        manager = api.OpenSCManagerW(None, None, 1)
        handle = manager and api.OpenServiceW(manager, SERVICE, control._QUERY | 0x30)
        try:
            if not handle:
                raise CheckError('service_unavailable')
            return use(control, api, handle)
        finally:
            for opened in (handle, manager):
                if opened:
                    api.CloseServiceHandle(opened)

    def start(self, resume=False):
        self._control(lambda control, api, handle: control._request(api, handle, 'start', resume=resume))

    def stop(self):
        self._control(lambda control, api, handle: control._request(api, handle, 'stop'))

    def crash(self):
        pid = self.service().pid
        if pid <= 4:
            raise CheckError('no_service_process')
        self._run(*_kill('/PID', str(pid)))

    def console_release(self):
        return self._run(str(self.root / 'service.exe'), '--release-guard', '--allow-direct', codes=()).returncode

    # Rescue

    def arm(self):
        """Register the task again, which restarts its countdown. Never call this while blocked."""
        self.folder.mkdir(exist_ok=True)
        (self.folder / 'armed').write_text('1')
        self.armed = True
        # A workflow step runs under PowerShell 7. Its module path, inherited through Python,
        # would keep Windows PowerShell from loading Get-Date and New-TimeSpan.
        env = {name: value for name, value in os.environ.items() if name.upper() != 'PSMODULEPATH'}
        env.update(PWB_PYTHON=sys.executable, PWB_SCRIPT=str(Path(__file__).resolve()),
                   PWB_FOLDER=str(self.folder), PWB_TASK=TASK, PWB_SECONDS=str(RESCUE_SECONDS))
        shell = _tool(r'WindowsPowerShell\v1.0\powershell.exe')
        script = base64.b64encode(_ARM.encode('utf-16-le')).decode('ascii')
        result = self._run(shell, '-NoProfile', '-NonInteractive', '-EncodedCommand', script, env=env, timeout=90)
        left = int(result.stdout.split()[-1])
        self.until = time.monotonic() + CYCLE_SECONDS
        return left

    def rescue_now(self):
        self._run(_tool('schtasks.exe'), '/Run', '/TN', TASK)

    def rescue_log(self):
        log = self.folder / 'rescue.log'
        complete = log.read_text(encoding='utf-8').split('\n')[:-1] if log.is_file() else []
        return [json.loads(line) for line in complete]

    def plant(self):
        with Wfp() as engine:
            engine.plant()

    # Observations

    def left(self):
        return self.until - time.monotonic()

    def service(self):
        from proxy_workbench.vpn.exits import VpnError

        try:
            name, pid, _, error, specific, _ = self._control(
                lambda control, api, handle: control._observe(api, handle))
        except VpnError as error:
            if error.code == 'untrusted_installation':
                raise CheckError(error.code) from None
            return State('unknown')  # a process between two states
        return State(name, pid, error, specific)

    def guard(self):
        with Wfp() as engine:
            found = engine.read()
        if not found.damaged:
            self.filters.update(zip(found.blocks, FAMILIES))
        return found

    def network(self):
        """State of pwbtun0 and whether it carries each sample route."""
        from proxy_workbench.vpn.windows import status as vpn_windows_status

        adapter, ipv4, ipv6, _ = vpn_windows_status._read()
        return adapter, ipv4, ipv6

    def attached(self):
        """Whether the network of Windows has pwbtun0. Its list of all adapters keeps a removed one as not present."""
        return any(b'pwbtun0' in self._run(_tool('netsh.exe'), 'interface', family, 'show', 'interfaces').stdout.lower()
                   for family in FAMILIES)

    def core_pids(self):
        text = self._run(_tool('tasklist.exe'), '/FI', f'IMAGENAME eq {CORE}', '/FO', 'CSV', '/NH').stdout
        rows = (line.split('","') for line in text.decode('utf-8', 'replace').splitlines() if CORE in line)
        return {int(row[1]) for row in rows}

    def direct(self):
        offer_ipv6()
        with ThreadPoolExecutor(len(self.targets)) as pool:
            results = pool.map(lambda target: probe(target[0], self.uplink, *target[1:]), self.targets)
            return {f'{kind}:{host}:{port}': result for (kind, host, port), result in zip(self.targets, results)}

    def foreign_exit(self):
        """Another program connecting to the one endpoint the core may reach."""
        return probe('tcp', self.uplink, *self.exit)

    def loopback(self):
        return loopback()

    def _tcp(self):
        table = c.WinDLL('iphlpapi.dll', winmode=_SYSTEM32).GetExtendedTcpTable
        table.argtypes = [c.c_void_p, c.POINTER(_DWORD), c.c_int, _DWORD, c.c_int, _DWORD]
        table.restype = _DWORD
        size = _DWORD(1 << 16)
        for _ in range(5):
            raw = c.create_string_buffer(size.value)
            code = table(raw, c.byref(size), 0, socket.AF_INET, 5, 0)  # TCP_TABLE_OWNER_PID_ALL
            if code == 0:
                return tcp_rows(raw)
            if code != 122:  # ERROR_INSUFFICIENT_BUFFER
                break
        raise CheckError(f'tcp_table_{code}')

    def core_exit(self, seconds=10):
        """Ask for a connection through the tunnel and watch the core reach the exit itself."""
        known = {row.local for row in self._tcp()}
        pids = self.core_pids()
        done = threading.Event()

        def ask():
            inside = next(host for host in EXITS if host != self.exit[0])
            while not done.is_set():
                probe('tcp', None, inside, 443, 1)
                done.wait(0.2)

        worker = threading.Thread(target=ask, daemon=True)
        worker.start()
        try:
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                if core_connection(self._tcp(), known, self.exit, pids):
                    return True
                time.sleep(0.01)
            return False
        finally:
            done.set()
            worker.join(3)

    def at_console(self):
        api = c.WinDLL('kernel32.dll', winmode=_SYSTEM32)
        api.WTSGetActiveConsoleSessionId.restype = _DWORD
        session = _DWORD()
        if not api.ProcessIdToSessionId(os.getpid(), c.byref(session)):
            return False
        return session.value != 0 and session.value == api.WTSGetActiveConsoleSessionId()

    def drops(self):
        """Kernel evidence only. Event collection is a machine setting, so its absence proves nothing."""
        output = self.folder / 'netevents.xml'
        try:
            output.unlink(missing_ok=True)  # never count the previous cycle again
            self._run(_tool('netsh.exe'), 'wfp', 'show', 'netevents', f'file={output}', codes=(), timeout=60)
            return attributed_drops(output.read_bytes(), self.filters)
        except (OSError, subprocess.SubprocessError):
            return None

    # Recovery

    def restore(self):
        """Return the names of steps that failed. Keep the rescue task while a guard may remain."""
        failed = []

        def attempt(name, action):
            try:
                return action()
            except Exception as error:  # every later step must still run
                failed.append(f'{name}: {type(error).__name__}: {error}'[:300])

        if self.installed:
            attempt('kill', lambda: subprocess.run(_kill(*_OUR_SERVICE), capture_output=True, timeout=30))
        left = attempt('guard', remove_guard)
        if left:
            failed.append(f'guard: {left}')
        released = left == {}
        if self.installed:
            attempt('service', lambda: self._run(_tool('sc.exe'), 'delete', SERVICE, codes=(0, 1060)))
            attempt('files', self._remove_files)
        if self.armed and released:
            attempt('task', lambda: self._run(_tool('schtasks.exe'), '/Delete', '/TN', TASK, '/F'))
            attempt('marker', lambda: (self.folder / 'armed').unlink(missing_ok=True))
        return failed

    def _remove_files(self):
        for last in (False,) * 9 + (True,):
            try:
                return shutil.rmtree(self.root)
            except FileNotFoundError:
                return None
            except OSError:
                if last:
                    raise
                time.sleep(1)


# The scenario


def until(machine, ready, seconds, pause=time.sleep):
    """Poll within the current cycle. Return the last value, true or not."""
    end = time.monotonic() + min(seconds, machine.left())
    while True:
        value = ready()
        if value or time.monotonic() >= end:
            return value
        pause(0.25)


def settled(machine, target, seconds):
    """Wait for a service state. A start that already failed is not worth waiting for."""
    def look():
        state = machine.service()
        return state if state.name in (target, 'stopped') else None

    return until(machine, look, seconds) or machine.service()


def closed(results):
    return bool(results) and 'open' not in results.values()


def running(machine, report, label):
    state = settled(machine, 'active', START_SECONDS)
    report.check(f'{label}: service runs', state.name == 'active', state=state._asdict(), network=machine.network())
    guard = machine.guard()
    report.check(f'{label}: persistent blocks and temporary exceptions',
                 not guard.damaged and len(guard.blocks) == 2 and guard.session == len(SESSION),
                 blocks=len(guard.blocks), session=guard.session)
    carried = 'up', 'adapter', 'adapter'
    until(machine, lambda: machine.network() == carried, 5)
    network = machine.network()
    report.check(f'{label}: both families use pwbtun0', network == carried, network=network)
    direct = machine.direct()
    report.check(f'{label}: direct traffic is refused', closed(direct), direct=direct)
    foreign = machine.foreign_exit()
    report.check(f'{label}: other programs cannot use the exit', foreign == ACCESS_REFUSED, result=foreign)
    report.check(f'{label}: loopback works', machine.loopback())
    report.check(f'{label}: the core reaches the exit', machine.core_exit())
    return guard.registration


def crashed(machine, report, label, registration):
    """Kill the service. Only the persistent blocks may outlive it."""
    machine.crash()
    state = settled(machine, 'stopped', 20)
    report.check(f'{label}: Windows reports the crash', state.name == 'stopped' and state.error == CRASHED,
                 state=state._asdict())
    gone = until(machine, lambda: not machine.attached() and not machine.core_pids(), 20)
    report.check(f'{label}: core and adapter are gone', gone, network=machine.network())
    until(machine, lambda: not machine.guard().session, 10)
    guard = machine.guard()
    report.check(f'{label}: only the guard outlives the process', not guard.session and not guard.damaged
                 and len(guard.blocks) == 2 and guard.registration == registration,
                 blocks=len(guard.blocks), session=guard.session)
    direct = machine.direct()
    foreign = machine.foreign_exit()
    report.check(f'{label}: direct traffic stays refused', closed(direct) and foreign != 'open',
                 direct=direct, exit=foreign)
    report.check(f'{label}: loopback works', machine.loopback())


def released(machine, report, label):
    report.check(f'{label}: no guard remains', until(machine, lambda: machine.guard() == Guard(), 30))
    results = {}

    def back():
        results.update(machine.direct())
        return set(results.values()) == {'open'}

    report.check(f'{label}: direct traffic returns', until(machine, back, 45), direct=results)
    report.note(f'{label}: drops attributed to our filters', count=machine.drops())


def armed(machine, report, label):
    left = machine.arm()
    # A machine without a network for minutes corrects its clock meanwhile: 14 seconds have been seen.
    report.check(f'{label}: rescue is scheduled', 0 < left <= RESCUE_SECONDS + 60, seconds=left)


def rescued(machine, report, label):
    """Run the scheduled task early and wait for its own record, not just for its effect."""
    before = len(machine.rescue_log())
    machine.rescue_now()
    until(machine, lambda: len(machine.rescue_log()) > before, 60)
    log = machine.rescue_log()[before:]
    report.check(f'{label}: the SYSTEM task reports a release', bool(log) and not log[-1]['failures'], log=log)


def exercise(machine, report):
    report.check('clean machine', machine.absent() and machine.guard() == Guard()
                 and machine.network()[0] == 'missing')
    machine.install()

    armed(machine, report, 'rehearsal')
    machine.plant()
    report.check('rehearsal: a provider without filters is present', machine.guard() == Guard(registration=b''))
    rescued(machine, report, 'rehearsal')
    report.check('rehearsal: the provider is gone', machine.guard() == Guard())

    # Without a saved registration a resume request must stop before any filter appears.
    armed(machine, report, 'first cycle')
    machine.start(resume=True)
    state = settled(machine, 'stopped', 30)
    report.check('resume without a guard is refused', state[2:] == (SERVICE_ERROR, 8)
                 and machine.guard() == Guard(), state=state._asdict())

    machine.start()
    registration = running(machine, report, 'start')
    crashed(machine, report, 'crash', registration)
    machine.start(resume=True)
    report.check('resume: the registration is unchanged', running(machine, report, 'resume') == registration)
    machine.stop()
    state = settled(machine, 'stopped', 30)
    report.check('stop: clean exit', state == State('stopped'), state=state._asdict())
    report.check('stop: adapter is gone', until(machine, lambda: not machine.attached(), 15))
    released(machine, report, 'stop')

    # A console administrator and the rescue task each lift a guard left by a crash.
    console = machine.at_console()
    for way in (('console', 'rescue') if console else ('rescue',)):
        armed(machine, report, way)
        machine.start()
        crashed(machine, report, way, running(machine, report, way))
        if way == 'console':
            code = machine.console_release()
            report.check('console: release accepted', code == 0, code=code)
        else:
            if not console:
                code = machine.console_release()
                report.check('remote session cannot release the guard',
                             code == 2 and len(machine.guard().blocks) == 2, code=code)
            rescued(machine, report, way)
        released(machine, report, way)


def run(machine, report):
    """Always restore the network, then report. A failed restoration is a failure of its own."""
    error = None
    try:
        exercise(machine, report)
    except BaseException as caught:
        error = caught
    failed = machine.restore()
    report.note('restored', failures=failed, rescue=machine.rescue_log())
    if error is not None:
        raise error
    if failed:
        raise CheckError('restore')


def survey(uplink=None):
    """Destinations that work now, so a later refusal is the guard's doing."""
    if uplink is None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((EXITS[0], 53))  # selects a route, sends nothing
            uplink = s.getsockname()[0]
    wanted = [('tcp', host, 443) for host in EXITS] + [('udp', host, 53) for host in EXITS] + [('tcp', *PLATFORM)]
    with ThreadPoolExecutor(len(wanted)) as pool:
        works = [target for target, result in
                 zip(wanted, pool.map(lambda t: probe(t[0], uplink, *t[1:]), wanted)) if result == 'open']
    exits = [target[1:] for target in works if target in wanted[:len(EXITS)]]
    targets = [target for target in works if target[1:] != exits[0]] if exits else []
    if not targets:
        raise CheckError('no_baseline_connectivity')
    return uplink, exits[0], targets


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--service', type=Path, help='use this service.exe instead of building one')
    parser.add_argument('--archive', type=Path, help='use this pinned Mihomo ZIP instead of downloading it')
    parser.add_argument('--arch', choices=('amd64', 'amd64-compatible', 'arm64'))
    parser.add_argument('--rescue', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.rescue:
            return rescue(args.rescue)
        require_disposable()
        if not c.WinDLL('shell32.dll', winmode=_SYSTEM32).IsUserAnAdmin():
            raise Refused('requires an elevated session')
    except Refused as error:
        print(error, file=sys.stderr)
        return 2
    sys.path.insert(0, str(ROOT))
    report = Report()
    work = Path(os.environ['RUNNER_TEMP']).resolve() / f'pwb-tunnel-{os.getpid()}'
    work.mkdir()
    try:
        arch = args.arch or select_arch()
        uplink, exit_, targets = survey()
        report.note('survey', arch=arch, exit=exit_, targets=targets)
        service = args.service.read_bytes() if args.service else build_service(arch, work / 'service.exe')
        pin, core = core_bytes(arch, args.archive)
        resolver = next(host for host in EXITS if host != exit_[0])
        files = installation(service, pin, core, profile_bytes(exit_[0], resolver, exit_[1]))
        run(Machine(files, exit_, targets, uplink, work / 'rescue'), report)
    except (CheckError, OSError, subprocess.SubprocessError) as error:
        print(f'FAILED {type(error).__name__}: {error}', file=sys.stderr)
        return 1
    print(f'{sum("ok" in row for row in report.rows)} native Windows tunnel checks passed')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
