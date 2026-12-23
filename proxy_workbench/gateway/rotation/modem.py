"""A new address from your own modem, phone or router: reconnect it, no provider link needed.

Every way follows the same steps. Read the device without changing it, refuse when the computer would lose its
only connection, disconnect, wait, connect again, compare the external address before and after. The connection
is brought back after an error, a timeout and a cancellation. The same address again is reported as `same_ip`.
Sources of the device calls: mmcli(1), nmcli(1), Salamek/huawei-lte-api, the ZTE clients ha-zte-dongle
and ZTE-MC-Home-assistant-repo, AOSP, the Keenetic manual with two RCI clients, netifd, rpcd and LuCI.
"""
from __future__ import annotations

import asyncio
from base64 import b64decode, b64encode
from collections import namedtuple
from contextlib import suppress
import hashlib
import hmac
import html
import inspect
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlencode, urljoin, urlsplit

import httpx

from proxy_workbench.base import tls
from .mobile import HEADERS, MAX_INTERVAL, Result, _private_call, address
from proxy_workbench.unblock.nodes.model import UnblockError

CALL_TIMEOUT = 15.0
MAX_REPLY = 2 * 1024 * 1024
_HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
#: What `describe()['loses']` means.
LOSSES = {
    'connections': 'downloads, calls and other open connections through this modem break',
    'internet': 'no internet through this modem until it reconnects',
    'everyone': 'the other devices behind this modem or router lose it too',
    'phone': 'the phone takes no calls and messages, and its Wi-Fi, Bluetooth and hotspot turn off',
    'modem': 'the modem restarts and its own page is away',
}
#: The device refused before anything changed, so there is nothing to bring back.
UNTOUCHED = ('modem_permission', 'modem_password', 'modem_unsupported', 'modem_tool_missing')
#: Why the computer may lose its only connection. Each needs an explicit `allow_main`.
BLOCKED = {'only': 'modem_only_exit', 'behind': 'modem_exit_unknown', 'unknown': 'modem_exit_unknown'}

#: One default IPv4 route. On Windows `interface` is the address of the adapter.
Route = namedtuple('Route', 'interface gateway')
#: A tunnel needs another connection below it, so it is never a spare one.
_TUNNEL = re.compile(r'utun|tun|tap|wg|wireguard|openvpn|opkgtun|ipsec|ike|l2tp|pptp|sstp|proxy|zerotier|zt|tailscale|'
                     r'nordlynx|proton|gre|ipip|eoip|sit|gif|stf|6in4', re.I)
_WINDOWS_ROUTE = re.compile(r'^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\S.*?)\s+(\d+\.\d+\.\d+\.\d+)\s+\d+\s*$', re.M)


def default_routes():
    """Default IPv4 routes of this computer, or None when they cannot be read."""
    system, tool = sys.platform, Path(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'route.exe')
    commands = dict(win32=[tool, 'PRINT', '-4', '0.0.0.0'], darwin=['/usr/sbin/netstat', '-rn', '-f', 'inet'])
    with suppress(OSError, LookupError, ValueError, subprocess.SubprocessError):
        if system == 'linux':
            return parse_routes(system, Path('/proc/net/route').read_text('ascii'))
        done = subprocess.run(commands[system], stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=True,
                              creationflags=_HIDDEN)
        return parse_routes(system, done.stdout.decode('utf-8', 'replace'))


def parse_routes(system, text):
    if system == 'win32':
        return [Route(adapter, address(gateway)) for gateway, adapter in _WINDOWS_ROUTE.findall(text)]
    rows = [line.split() for line in text.splitlines() if line.strip()]
    if system == 'darwin':
        return [Route(row[3], address(row[1])) for row in rows if row[0] == 'default']
    # Destination and mask are zero. Flag 1 is an active route, 0x200 is a reject rule.
    return [Route(row[0], address(socket.inet_ntoa(bytes.fromhex(row[2])[::-1])) if int(row[2], 16) else None)
            for row in rows[1:] if int(row[1], 16) == int(row[7], 16) == 0 and int(row[3], 16) & 0x201 == 1]


def _source(target):
    """The local address used to reach `target`. Nothing is sent."""
    with suppress(OSError, ValueError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect((target, 9))
        return probe.getsockname()[0]


def exit_of(routes, addresses=(), interfaces=(), device=None, source=_source):
    """Whether this computer needs the modem, which has these addresses and interfaces and its page on `device`."""
    if routes is None:
        return 'unknown'
    mine = [route for route in routes if route.interface in interfaces or route.gateway in addresses]
    other = [route for route in routes if route not in mine and route.gateway and not _TUNNEL.match(route.interface)]
    if mine or device is None:
        return 'separate' if not mine else 'backup' if other else 'only'
    here = source(device) if device else None
    if here is None or here.startswith('127.'):
        return 'unknown'
    # A page next to the main gateway may belong to the modem of that very gateway.
    near = [route for route in other if source(route.gateway) == here]
    if near and len(near) < len(other):
        return 'backup'
    # The page and the internet may share one way that is no route here, such as a tunnel.
    return 'behind' if near or here == source('192.0.2.1') else 'separate'


def _need(condition, code):
    if not condition:
        raise UnblockError(code)


def _key(ip):
    """What identifies a subscriber: an IPv4 address or an IPv6 /64, whose other half changes by itself."""
    ip = ipaddress.ip_address(ip) if ip else None
    return ip and (ip.version, int(ip) >> (64 if ip.version == 6 else 0))


async def _probe(check, timeout=20.0):
    """The external address, or None. A probe fails while the modem is offline."""
    if check is not None:
        with suppress(Exception):
            async with asyncio.timeout(timeout):
                value = check() if inspect.iscoroutinefunction(check) else await asyncio.to_thread(check)
                return address(await value if inspect.isawaitable(value) else value)


async def _through(work):
    """Finish `work()` even when the caller is cancelled, and only then pass the cancellation on."""
    task = cancelled = None
    while task is None or task.cancelled():  # A closing loop cancels every task, so this one too. It starts again.
        task = asyncio.ensure_future(work())
        while not task.done():
            try:
                await asyncio.wait({task})
            except asyncio.CancelledError as exc:
                cancelled = exc
    task.result()
    if cancelled is not None:
        raise cancelled


#: What mmcli, nmcli and adb say when they fail.
_SAID = {'more than one': 'modem_adb_many', 'authorized': 'modem_permission', "couldn't find": 'modem_missing',
         'no devices': 'modem_missing', 'not found': 'modem_missing', 'offline': 'modem_missing'}


def _program(name):
    """The full path of a program. A desktop app has a short PATH, and Windows would try the current folder first."""
    sdk = dict(darwin='~/Library/Android/sdk', win32=r'~\AppData\Local\Android\Sdk').get(sys.platform, '~/Android/Sdk')
    folders = [*os.get_exec_path(), '/opt/homebrew/bin', '/usr/local/bin', os.path.expanduser(sdk) + '/platform-tools']
    places = [os.path.join(folder, name + '.exe' * (os.name == 'nt')) for folder in folders if os.path.isabs(folder)]
    return name if os.path.isabs(name) else next(filter(os.path.isfile, places), places[-1])


async def _run(name, *argv, output=True, timeout=100.0):
    """Run one program without a shell. Returns its text."""
    sink = subprocess.PIPE if output else subprocess.DEVNULL
    try:
        process = await asyncio.create_subprocess_exec(
            _program(name), *argv, stdin=subprocess.DEVNULL, stdout=sink, stderr=sink, creationflags=_HIDDEN,
            env=dict(os.environ, LC_ALL='C'))
    except (OSError, ValueError):
        raise UnblockError('modem_tool_missing', Path(name).name) from None
    try:
        async with asyncio.timeout(timeout):
            text, errors = ((part or b'').decode('utf-8', 'replace').strip() for part in await process.communicate())
    except TimeoutError:
        raise UnblockError('modem_timeout') from None
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.wait()
    if process.returncode:
        said = f'{errors}\n{text}'.lower()
        raise UnblockError(next((code for words, code in _SAID.items() if words in said), 'modem_refused'))
    return text  # Without the warnings of the program, such as the one of nmcli after an upgrade.


class _Web:
    """Requests to the page of one device. Keeps its cookies, and none of its headers reach the log."""

    def __init__(self, url):
        valid = False
        with suppress(TypeError, AttributeError, ValueError):
            parts = urlsplit(url)
            self.host, port = parts.hostname, parts.port
            # A password must not cross the internet in clear text.
            private = (ip := address(self.host)) and not ipaddress.ip_address(ip).is_global
            valid = (parts.scheme == 'https' and self.host or parts.scheme == 'http' and private) and (
                url.isprintable() and port != 0 and '@' not in url and url.rstrip('/').count('/') == 2)
        _need(valid, 'modem_address')
        self.base, self.cookies = f'{parts.scheme}://{parts.netloc}', {}
        self._verify = tls.default_context() if parts.scheme == 'https' else False  # Without TLS nothing to verify.

    async def call(self, path, body=None, headers=None, hops=3):
        """GET, or POST with `body`. Returns the status, the headers and the bytes."""
        sent = dict(HEADERS, Referer=self.base + '/index.html', **(headers or {}))
        if self.cookies:
            sent['Cookie'] = '; '.join(f'{name}={value}' for name, value in self.cookies.items())
        # The transport skips the proxies of the environment and the address log of httpx.
        transport, quiet = httpx.AsyncHTTPTransport(verify=self._verify), _private_call.set(True)
        try:
            async with asyncio.timeout(CALL_TIMEOUT), transport:
                request = httpx.Request('GET' if body is None else 'POST', self.base + path, headers=sent, content=body)
                response = await transport.handle_async_request(request)
                data = b''
                try:
                    async for part in response.aiter_bytes():
                        data += part
                        _need(len(data) <= MAX_REPLY, 'modem_reply')
                finally:
                    await response.aclose()
        except (OSError, httpx.HTTPError, httpx.InvalidURL, httpx.StreamError, ValueError):
            raise UnblockError('modem_unreachable') from None
        finally:
            _private_call.reset(quiet)
        for line in response.headers.get_list('set-cookie'):
            name, _, value = line.partition(';')[0].strip().partition('=')
            self.cookies[name] = value.strip('"')
        if response.status_code in (301, 302, 303, 307, 308):
            target = urljoin(self.base + path, response.headers.get('location', ''))
            _need(body is None and hops and target.startswith(self.base + '/'), 'modem_redirect')
            return await self.call(target[len(self.base):], None, headers, hops - 1)
        return response.status_code, response.headers, data


def _hex(text, kind='sha256'):
    return hashlib.new(kind, text.encode(), usedforsecurity=False).hexdigest()


def _object(data):
    with suppress(ValueError, RecursionError):
        if type(doc := json.loads(data)) is dict:
            return doc
    raise UnblockError('modem_reply')


class Modem:
    """One way to reconnect. A subclass reads in `_read` and acts in `_switch(on)`.

    Its `methods` map a method to its steps, losses and usual seconds offline, and `_id` names the device.
    `probe` returns the external address seen through this very modem. It may be a coroutine function and may fail
    while the modem is offline. The states of a `Result` are changed, same_ip, other_exit (the probe answered while
    the modem was offline, so it does not use it), unverified, wait and busy. All the rest raises `UnblockError`.
    """

    #: The end of the pause and the lock of every device, because several objects and threads may use one.
    _due, _locks = {}, {}

    def __init__(self, method=None, *, probe=None, min_interval=60, hold=5, change_timeout=120, settle=10,
                 allow_main=False, restore_timeout=120, poll=3, routes=default_routes, clock=time.monotonic):
        self.method = method or next(iter(self.methods))
        _need(self.method in self.methods, 'modem_method')
        times = min_interval, change_timeout, restore_timeout, settle, poll, hold
        _need(all(type(value) in (int, float) and 0 <= value <= MAX_INTERVAL for value in times) and hold <= 120,
              'modem_interval')
        _need(probe is None or callable(probe), 'modem_probe')
        self.probe, self.min_interval, self.hold, self.allow_main = probe, min_interval, hold, allow_main is True
        self._change_timeout, self._settle, self._poll = change_timeout, settle, poll
        self._restore_timeout, self._routes, self._clock = restore_timeout, routes, clock
        self._old = self._elsewhere = self._error = self.last = None

    @property
    def _lock(self):
        return self._locks.setdefault((self.kind, self._id), threading.Lock())

    @property
    def wait(self):
        due = self._due.get((self.kind, self._id))
        return 0 if due is None else max(0, math.ceil(due - self._clock()))

    def describe(self):
        """The plan as closed codes, without touching the device."""
        steps, loses, seconds = self.methods[self.method]
        return dict(kind=self.kind, method=self.method, steps=list(steps), loses=list(loses), seconds=list(seconds),
                    hold=self.hold, min_interval=self.min_interval)

    def public(self):
        return dict(self.describe(), wait=self.wait, verified=self.probe is not None, error=self._error,
                    last=self.last.as_dict() if self.last else None)

    async def preview(self, probe=None):
        """What will be interrupted, read from the device and the routing table. Changes nothing."""
        _need(self._lock.acquire(blocking=False), 'modem_busy')
        try:
            found = await self._inspect()
            return dict(self.describe(), exit=found, needs_allow_main=found in BLOCKED, wait=self.wait,
                        address=await _probe(probe or self.probe))
        finally:
            await self._release()

    async def rotate(self, probe=None, *, allow_main=None):
        """Reconnect once and compare the address. `allow_main` permits losing the only connection."""
        probe = probe or self.probe
        if not self._lock.acquire(blocking=False):
            return Result('busy', retry_after=self.wait)
        try:
            if self.wait:
                return Result('wait', retry_after=self.wait)
            self._error = self._elsewhere = self._old = None
            found = await self._inspect()
            if not (self.allow_main if allow_main is None else allow_main is True):
                _need(found not in BLOCKED, BLOCKED.get(found))
            started = self._clock()
            self._old = await _probe(probe)
            self._patience = min(10, 3 * (self._clock() - started)) if self._old else 0  # A slow probe stays slow.
            try:
                await self._cycle(probe)
                self.last = await self.wait_changed(probe, self._old)
            finally:
                self._due[self.kind, self._id] = self._clock() + self.min_interval
            return self.last
        except UnblockError as exc:
            self._error = exc.code
            raise
        finally:
            await self._release()

    async def _release(self):
        try:
            await self._leave()
        finally:
            self._lock.release()  # A second cancellation may come during the sign-out.

    async def wait_changed(self, probe=None, old=None):
        """Read the external address until it differs from the old one, or is clearly the same again."""
        probe, old = probe or self.probe, address(old) or self._old
        if probe is None:
            return Result('unverified', old)
        before, seen, same, deadline = _key(old), None, None, self._clock() + self._change_timeout
        while True:
            now = await _probe(probe)
            key, seen = _key(now), now or seen
            if now is None:
                same = None
            elif before is None:
                break
            elif key == before:
                same = self._clock() if same is None else same
                if self._clock() - same >= self._settle:
                    break
            elif key[0] == before[0] and key != self._elsewhere:  # IPv4 and IPv6 are never compared.
                return Result('changed', old, now)
            if self._clock() >= deadline:
                break
            await asyncio.sleep(self._poll)
        if seen and _key(seen) == self._elsewhere:
            return Result('other_exit', old, seen)
        return Result('same_ip' if seen and _key(seen) == before else 'unverified', old, seen)

    async def _inspect(self):
        self._addresses, self._interfaces, self._device, self._spare = set(), set(), None, False
        await self._enter()
        await self._read()
        found = exit_of(await asyncio.to_thread(self._routes), self._addresses, self._interfaces, self._device)
        return 'backup' if self._spare and found in BLOCKED else found  # The router itself reported another line.

    async def _cycle(self, probe):
        self._begun = untouched = False  # A `_switch` of several commands sets it after the first one worked.
        try:
            await self._switch(False)
            await asyncio.sleep(self.hold / 2)
            started = self._clock()
            # An answer in the second half of the pause came another way, unless only the network type changes.
            silent = 'network_change' not in self.methods[self.method][0]
            self._elsewhere = _key(await _probe(probe if silent else None, max(self.hold / 2, self._patience)))
            await asyncio.sleep(max(0, self.hold / 2 - (self._clock() - started)))
        except UnblockError as exc:
            untouched = exc.code in UNTOUCHED and not self._begun
            raise
        finally:
            # Any other failed or cancelled step may have reached the modem, so it is connected again.
            if not untouched:
                await _through(self._restore)

    async def _restore(self):
        """Connect again. Repeats, because a router page may stay away for half a minute."""
        deadline = self._clock() + self._restore_timeout
        while True:
            try:
                return await self._switch(True)
            except Exception:  # Whatever a half awake device says, giving up would leave it offline.
                _need(self._clock() < deadline, 'modem_left_offline')
            await asyncio.sleep(self._poll)
            with suppress(Exception):
                await self._enter()

    async def _enter(self):
        """Sign in. Repeated after a failure, so it must not read the state to restore."""

    async def _leave(self):
        """Sign out, so that the owner can open the page of the device."""


_CONNECTION = (('disconnect', 'connect'), ('connections', 'internet'), (10, 60))
_ROUTER = dict(data=(_CONNECTION[0], ('connections', 'internet', 'everyone'), (10, 60)))


class ModemManager(Modem):
    """A modem under ModemManager on Linux. NetworkManager reconnects it when it owns the connection."""

    kind = 'modemmanager'
    methods = dict(data=_CONNECTION, airplane=(('disconnect', 'radio_off', 'radio_on', 'connect'),
                                               ('connections', 'internet'), (20, 90)))

    def __init__(self, modem='any', method=None, *, mmcli='mmcli', nmcli='nmcli', **options):
        super().__init__(method, **options)
        _need(type(modem) is str and re.fullmatch(r'any|\d{1,6}|/org/freedesktop/ModemManager1/Modem/\d{1,9}', modem),
              'modem_name')
        self._modem, self._mmcli, self._nmcli, self._id = modem, mmcli, nmcli, modem

    async def _show(self, flag, path, *keys):
        found = _object(await _run(self._mmcli, flag, path, '--output-json'))
        for key in keys:
            found = found.get(key) or {}
        return found

    async def _read(self):
        modem = await self._show('-m', self._modem, 'modem')
        state = modem.get('generic') or {}
        self._path, self._port = modem.get('dbus-path'), state.get('primary-port')
        _need(type(self._path) is str and type(self._port) is str, 'modem_reply')
        _need(state.get('state') == 'connected', 'modem_data_off')
        self._interfaces = {name.partition(' ')[0] for name in state.get('ports') or () if name.endswith('(net)')}
        self._bearers = []
        for path in state.get('bearers') or ():
            link = await self._show('-b', path, 'bearer', 'status')
            if link.get('connected') == 'yes':
                self._bearers.append(path)
                self._interfaces.add(link.get('interface'))  # A serial modem has only ppp0, and only here.
        self._profile = None
        with suppress(UnblockError):  # Not installed, or this modem is not under NetworkManager.
            found = await _run(self._nmcli, '--get-values', 'GENERAL.CON-UUID', 'device', 'show', self._port)
            self._profile = found if re.fullmatch(r'[0-9a-f-]{36}', found) else None
        _need(self._profile or self._bearers, 'modem_data_off')

    async def _switch(self, on):
        if on and self.method == 'airplane':
            await _run(self._mmcli, '-m', self._path, '--enable')
        if self._profile:
            # NetworkManager also sets the address and the routes, which ModemManager alone does not.
            command = ['connection', 'up' if on else 'down', 'uuid', self._profile]
            await _run(self._nmcli, '--wait', '90', *command, *(('ifname', self._port) if on else ()))
        for path in () if self._profile else self._bearers:
            link = await self._show('-b', path, 'bearer', 'status')
            if (link.get('connected') == 'yes') != on:
                await _run(self._mmcli, '-b', path, '--connect' if on else '--disconnect')
        self._begun = True
        if not on and self.method == 'airplane':
            await _run(self._mmcli, '-m', self._path, '--disable')  # Also puts the radio in low power mode.


class AndroidPhone(Modem):
    """A phone with USB debugging. Without a serial number the only USB phone is used."""

    kind = 'android'
    methods = dict(data=_CONNECTION, airplane=(('airplane_on', 'airplane_off'),
                                               ('connections', 'internet', 'phone'), (15, 60)))

    def __init__(self, serial=None, method=None, *, adb='adb', **options):
        super().__init__(method, **options)
        _need(serial is None or type(serial) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,126}', serial),
              'modem_name')
        # Airplane mode would cut a wireless adb connection, and nothing could turn the mode off again.
        wireless = serial is not None and (':' in serial or '_adb-tls-' in serial)
        _need(self.method != 'airplane' or not wireless, 'modem_adb_wireless')
        self._id, self._adb = serial, [adb, *(('-s', serial) if serial else ('-d',))]

    async def _shell(self, command):
        return await _run(*self._adb, 'shell', command)

    async def _airplane(self):
        state = await self._shell('cmd connectivity airplane-mode || true')  # Exists since Android 10.
        _need(state in ('enabled', 'disabled'), 'modem_unsupported')
        return state == 'enabled'

    async def _read(self):
        # The first call may start the adb server, which must not inherit a pipe read here.
        await _run(self._adb[0], 'start-server', output=False)
        _need(await _run(*self._adb, 'get-state') == 'device', 'modem_missing')
        _need(self.method != 'airplane' or not await self._airplane(), 'modem_data_off')
        # With two SIM cards each has its own switch, for example mobile_data1.
        found = await self._shell('settings list global')
        sim = re.search(r'^multi_sim_data_call=(\d+)', found, re.M)  # The only one that `svc data` switches.
        switches = sim and re.findall(rf'^mobile_data{sim[1]}=(\d)', found, re.M) or re.findall(
            r'^mobile_data\d*=(\d)', found, re.M)
        _need(not switches or '1' in switches, 'modem_data_off')
        # USB tethering and the hotspot make one of these addresses the gateway of the computer.
        found = await self._shell('ip -o -4 addr show')
        self._addresses = set(re.findall(r'\binet (\d+\.\d+\.\d+\.\d+)', found)) - {'127.0.0.1'}

    async def _switch(self, on):
        if self.method == 'data':
            return await self._shell('svc data ' + ('enable' if on else 'disable'))
        await self._shell('cmd connectivity airplane-mode ' + ('disable' if on else 'enable'))
        self._begun = True
        _need(await self._airplane() != on, 'modem_refused')


class _WebModem(Modem):
    """A device with a page on the local network. A subclass has `_sign_in`, `_state` and `_switch`."""

    url = username = ''

    def __init__(self, url=None, password=None, method=None, *, username=None, **options):
        super().__init__(method, **options)
        self._url, self._signed = url or self.url, False
        self._password, self._username = password or '', username or self.username
        self._id = _Web(self._url).base  # A wrong address is refused here, before anything happens.
        for value in (self._password, self._username):
            _need(type(value) is str and len(value) <= 256 and value.isprintable(), 'modem_password')

    async def _enter(self):
        self._web, self._signed = _Web(self._url), False
        await self._sign_in()

    async def _leave(self):
        if self._signed:
            self._signed = False
            with suppress(UnblockError):
                await self._sign_out()

    async def _read(self):
        self._device = ''  # Not found out, which is not the same as harmless.
        with suppress(OSError):
            self._device = await asyncio.to_thread(socket.gethostbyname, self._web.host)
        self._addresses = {self._device}
        await self._state()


_HUAWEI = {100002: 'modem_unsupported', 100003: 'modem_password', 100004: 'modem_busy', 108001: 'modem_password_wrong',
           108002: 'modem_password_wrong', 108003: 'modem_busy', 108006: 'modem_password_wrong',
           108007: 'modem_locked', 115002: 'modem_password_change'}


def huawei_proof(password, salt, iterations, first, final):
    """The answer of newer Huawei pages and of the device: SCRAM with the key and message of HMAC swapped."""
    message = f'{first},{final},{final}'.encode()
    salted = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, iterations, 32)
    client = hmac.digest(b'Client Key', salted, 'sha256')
    mask = hmac.digest(message, hashlib.sha256(client).digest(), 'sha256')
    server = hmac.digest(message, hmac.digest(b'Server Key', salted, 'sha256'), 'sha256')
    return bytes(a ^ b for a, b in zip(client, mask)).hex(), server.hex()


class HiLink(_WebModem):
    """Huawei sticks and routers with the HiLink page, such as E3372h, E8372 and B5xx."""

    kind, url, username = 'hilink', 'http://192.168.8.1', 'admin'
    methods = dict(data=_CONNECTION, network=(('network_change', 'network_back'), ('connections', 'internet'),
                                              (15, 90)))
    _tokens = ()

    async def _ask(self, path, fields=None, again=True):
        """One API call. Every POST spends a token and usually brings the next one."""
        headers, body, used = {}, None, list(self._tokens)
        if used and (fields is not None or len(used) == 1):  # A question must not spend one of several tokens.
            headers['__RequestVerificationToken'] = used[0]
        if fields is not None:
            headers['Content-Type'] = 'application/xml'
            body = '<?xml version="1.0" encoding="UTF-8"?><request>' + ''.join(
                f'<{name}>{html.escape(str(value), False)}</{name}>' for name, value in fields.items()) + '</request>'
        status, reply, data = await self._web.call('/api/' + path, body, headers)
        _need(status == 200, 'modem_unsupported' if status == 404 else 'modem_refused')
        if fields is not None:
            fresh = [reply[name] for name in ('__RequestVerificationTokenone', '__RequestVerificationTokentwo')
                     if name in reply] or reply.get_list('__RequestVerificationToken')
            if path.startswith('user/'):
                self._tokens = fresh  # A new session, or a refusal that spent the token.
            elif fresh or len(used) > 1:
                self._tokens = used[1:] + fresh
        text = data.decode('utf-8', 'replace')
        row = {name: html.unescape(value) for name, value in re.findall(r'<([\w-]+)>([^<]*)</\1>', text)}
        if '<error>' in text:
            code = int(row['code']) if row.get('code', '').isdigit() else 0
            if code in (125001, 125002, 125003) and again:  # A stale token.
                await self._token()
                return await self._ask(path, fields, False)
            raise UnblockError(_HUAWEI.get(code, 'modem_refused'))
        return row

    async def _maybe(self, path, fields=None, pauses=()):
        """An optional call. Empty when this firmware does not have it."""
        try:
            return await self._ask(path, fields, False)
        except UnblockError as exc:
            if pauses and exc.code == 'modem_unreachable':  # Some models hang up right after they gave a token.
                await asyncio.sleep(pauses[0])
                return await self._maybe(path, fields, pauses[1:])
            # A refused GET tells nothing. After a refused sign-in no other attempt may follow.
            absent = exc.code in ('modem_unsupported', 'modem_password')
            if not absent and (fields or exc.code == 'modem_unreachable'):
                raise
            return {}

    async def _token(self):
        """The first token, from the place this firmware has it. Old sticks have none."""
        self._tokens = []
        row = await self._maybe('webserver/SesTokInfo')
        if row.get('SesInfo'):
            name, _, value = row['SesInfo'].partition('=')
            self._web.cookies = {name: value} if value else {'SessionID': name}
        if not row.get('TokInfo'):
            with suppress(UnblockError):  # The page starts a session. The oldest lead to a name such as m.hilink.
                _, _, page = await self._web.call('/')
                self._tokens = re.findall(r'name="csrf_token"\s+content="(\S+?)"', page.decode('utf-8', 'replace'))
            row = {} if self._tokens else await self._maybe('webserver/token')
        self._tokens += filter(None, (row.get('TokInfo') or row.get('token'),))

    async def _sign_in(self):
        await self._token()
        state = await self._maybe('user/state-login', pauses=(.2, .4)) if self._password else {}
        if not state:
            return  # Most sticks need no password, and the oldest have no accounts.
        kind, extern = state.get('password_type', '0'), state.get('extern_password_type')
        newer = extern == '1' if extern is not None else kind == '4'
        if not (newer and await self._scram()):
            if not self._tokens:
                await self._token()
            name, secret = self._username, self._password
            if kind == '4':
                inner = b64encode(_hex(secret).encode()).decode()
                secret = _hex(name + inner + ''.join(self._tokens[:1]))
            secret = b64encode(secret.encode()).decode()
            # Not repeated with a new token: the token is part of the hash and failures are counted.
            await self._ask('user/login', dict(Username=name, Password=secret, password_type=kind), False)
        self._signed = True

    async def _scram(self):
        """The newer sign-in. False when this firmware does not have it."""
        first = secrets.token_hex(32)
        row = await self._maybe('user/challenge_login', dict(username=self._username, firstnonce=first, mode=1))
        try:
            salt, rounds, final = bytes.fromhex(row['salt']), int(row['iterations']), row['servernonce']
        except (KeyError, ValueError):
            return False
        _need(0 < rounds <= 1_000_000, 'modem_reply')
        proof, expected = await asyncio.to_thread(huawei_proof, self._password, salt, rounds, first, final)
        row = await self._ask('user/authentication_login', dict(clientproof=proof, finalnonce=final), False)
        _need(hmac.compare_digest(row.get('serversignature', '').encode(), expected.encode()), 'modem_reply')
        return True

    async def _sign_out(self):
        await self._ask('user/logout', dict(Logout=1))

    async def _state(self):
        _need((await self._ask('dialup/mobile-dataswitch')).get('dataswitch') != '0', 'modem_data_off')
        if self.method == 'network':
            row = await self._ask('net/net-mode')
            self._mode = {name: row.get(name) for name in ('NetworkMode', 'NetworkBand', 'LTEBand')}
            _need(all(self._mode.values()), 'modem_unsupported')

    async def _switch(self, on):
        path, fields = 'dialup/mobile-dataswitch', dict(dataswitch='1' if on else '0')
        if self.method == 'network':
            # Another network type makes the modem leave the operator and register again.
            other = '03' if self._mode['NetworkMode'] == '02' else '02'
            path, fields = 'net/net-mode', dict(self._mode, **({} if on else dict(NetworkMode=other)))
        await self._ask(path, fields)
        name = next(iter(fields))
        _need(not on or (await self._ask(path)).get(name) == fields[name], 'modem_refused')


class ZteGoform(_WebModem):
    """ZTE sticks and routers with the goform page, such as MF79U, MF833 and MC801."""

    kind, url = 'zte', 'http://192.168.0.1'
    methods = dict(data=_CONNECTION)

    async def _get(self, *names):
        query = 'isTest=false&cmd=' + '%2C'.join(names) + ('&multi_data=1' if len(names) > 1 else '')
        status, _, data = await self._web.call('/goform/goform_get_cmd_process?' + query)
        _need(status == 200, 'modem_unsupported' if status == 404 else 'modem_refused')
        row = _object(data)
        return [str(row.get(name) or '') for name in names]

    async def _post(self, name, fields=(), signed=True):
        body = dict(isTest='false', goformId=name, **dict(fields), **(await self._ad() if signed else {}))
        headers = {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'Origin': self._web.base,
                   'X-Requested-With': 'XMLHttpRequest'}
        status, _, data = await self._web.call('/goform/goform_set_cmd_process', urlencode(body), headers)
        _need(status == 200, 'modem_refused')
        return str(_object(data).get('result', '')).lower()

    async def _ad(self):
        """The token of one command: a digest of the firmware names and a fresh number. Old sticks need none."""
        fresh, = await self._get('RD')
        inner, outer = await self._get('wa_inner_version', 'cr_version') if fresh else ('', '')
        if 'MC888' in inner or 'MC889' in inner:
            return dict(AD=_hex(_hex(inner + outer).upper() + fresh).upper())
        return dict(AD=_hex(_hex(inner + outer, 'md5') + fresh, 'md5')) if fresh else {}

    async def _sign_in(self):
        if not self._password:
            return
        # Wrong passwords left before the device locks everyone out. Never spend the last one.
        left, = await self._get('psw_fail_num_str')
        _need(left not in ('0', '1'), 'modem_locked')
        user, before = dict(user=self._username) if self._username else {}, dict(self._web.cookies)
        for name in ('LOGIN_MULTI_USER', 'LOGIN') if user else ('LOGIN',):
            salt, = await self._get('LD')  # Used once. Sticks without it take plain base64.
            plain = b64encode(self._password.encode()).decode()
            secret = _hex(_hex(self._password).upper() + salt.upper()).upper() if salt else plain
            result = await self._post(name, dict(user, password=secret), name != 'LOGIN')
            _need(result not in ('3', 'password_error', 'invalid_password'), 'modem_password_wrong')
            if result in ('0', 'success', 'ok') or self._web.cookies != before:
                self._signed = True
                return
        raise UnblockError('modem_refused')

    async def _sign_out(self):
        await self._post('LOGOUT')

    async def _state(self):
        state, = await self._get('ppp_status')
        _need(state != 'ppp_disconnected', 'modem_data_off')

    async def _switch(self, on):
        result = await self._post('CONNECT_NETWORK' if on else 'DISCONNECT_NETWORK', dict(notCallback='true'))
        _need(result in ('success', '0'), 'modem_refused' if self._password else 'modem_password')
        # A command that comes while the old session still closes is accepted and lost.
        _need(not on or await self._get('ppp_status') != ['ppp_disconnected'], 'modem_refused')


class Keenetic(_WebModem):
    """A modem interface of a Keenetic or Netcraze router, for example UsbLte0 or UsbQmi0."""

    kind, url, username = 'keenetic', 'http://192.168.1.1', 'admin'
    methods = dict(_ROUTER, power=(('power_cycle',), ('connections', 'internet', 'everyone', 'modem'), (30, 120)))

    def __init__(self, interface, url=None, password=None, method=None, **options):
        super().__init__(url, password, method, **options)
        _need(type(interface) is str and re.fullmatch(r'[A-Za-z][A-Za-z0-9/_.-]{0,63}', interface), 'modem_name')
        self._interface, self._id = interface, (self._id, interface)

    async def _sign_in(self):
        status, headers, _ = await self._web.call('/auth')
        if status == 200:
            return
        _need(status == 401, 'modem_unsupported')
        _need(self._password, 'modem_password')
        offer = re.search(r'x-ndw4-interactive\b.*?\bendpoint="(/[\w.~-][\w.~/-]*)"',
                          '\n'.join(headers.get_list('www-authenticate')), re.A | re.I)
        if offer:
            if await self._ndw4(offer[1]):
                return
            # A password older than KeeneticOS 5.2 is still checked the previous way.
            self._web.cookies.clear()
            _, headers, _ = await self._web.call('/auth')
        challenge = headers.get('x-ndm-challenge')
        _need(challenge, 'modem_unsupported')
        proof = _hex(challenge + _hex(f'{self._username}:{headers.get("x-ndm-realm", "")}:{self._password}', 'md5'))
        status, _, _ = await self._json('/auth', dict(login=self._username, password=proof))
        _need(status == 200, 'modem_password_wrong' if status == 401 else 'modem_refused')

    async def _json(self, path, value):
        return await self._web.call(path, json.dumps(value), {'Content-Type': 'application/json'})

    async def _ndw4(self, path):
        """The sign-in of KeeneticOS 5.2: SCRAM over Argon2id. False when the router has no such record."""
        name, first = self._username, b64encode(secrets.token_bytes(16)).decode()

        async def step(**fields):
            status, headers, _ = await self._json(path, dict(login=name, **fields))
            with suppress(ValueError):
                return status, _object(b64decode(headers.get('x-ndm-data', ''), validate=True) or b'{}')
            raise UnblockError('modem_reply')

        _, row = await step(nonce=first)
        if not row or row.get('error') or row.get('e'):
            return False
        valid = False
        with suppress(KeyError, TypeError, AttributeError, ValueError):
            nonce, salt, rounds, memory = row['nonce'], row['salt'], str(row['iter']), str(row['memcost'])
            raw = b64decode(salt, validate=True)
            valid = nonce.startswith(first) and 1 <= int(rounds) <= 64 and 8 <= int(memory) <= 262144
        _need(valid and nonce != first and len(raw) == 16, 'modem_reply')
        try:
            from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
            kdf = Argon2id(salt=raw, length=64, iterations=int(rounds), lanes=1, memory_cost=int(memory))
        except Exception:  # A build against an old OpenSSL.
            raise UnblockError('modem_unsupported') from None
        salted = await asyncio.to_thread(kdf.derive, self._password.encode())
        client, server = (hmac.digest(salted, f'NDW4 Interactive {side} Key'.encode(), 'sha3_512')
                          for side in ('Client', 'Server'))
        said = (f'login1={name},nonce1={first};iter2={rounds},memcost2={memory},nonce2={nonce},salt2={salt};'
                f'login3={name},nonce3={nonce}')

        def proof(text):
            mask = hmac.digest(hashlib.sha3_512(client).digest(), text.encode(), 'sha3_512')
            return b64encode(bytes(a ^ b for a, b in zip(client, mask))).decode()

        _, row = await step(nonce=nonce, proof=proof(said))
        _need(row.get('signature'), 'modem_reply')
        mark, expected = str(row.get('signature')), b64encode(hmac.digest(server, said.encode(), 'sha3_512'))
        # For a wrong password the router signs with its own key, which cannot match.
        _need(hmac.compare_digest(mark.encode(), expected), 'modem_password_wrong')
        status, _ = await step(**{'nonce': nonce, 'signature-proof': proof(f'{said};signature4={mark}')})
        _need(status == 200, 'modem_refused')
        return True

    async def _rci(self, path, value=None):
        path = '/rci/' + path
        status, _, data = await (self._web.call(path) if value is None else self._json(path, value))
        _need(status != 401, 'modem_password')
        # A rejected command still has HTTP status 200.
        _need(status == 200 and not re.search(rb'"status"\s*:\s*"error"', data), 'modem_refused')
        return data

    async def _state(self):
        rows = _object(await self._rci('show/interface'))
        mine = rows.pop(self._interface, None)
        _need(type(mine) is dict, 'modem_name')
        _need(self.method == 'power' or mine.get('state') != 'down', 'modem_data_off')
        self._spare = not mine.get('defaultgw') and any(
            type(row) is dict and row.get('defaultgw') is True and not _TUNNEL.match(name)
            for name, row in rows.items())

    async def _switch(self, on):
        if self.method == 'data':
            # The change is not saved, so a restart of the router undoes it too.
            await self._rci('', [dict(interface={'name': self._interface, 'up' if on else 'down': True})])
        elif not on:
            # One command: the router itself gives the power back, whatever happens here.
            pause = max(1000, round(self.hold * 1000))
            await self._rci('parse', f'interface {self._interface} usb power-cycle {pause}')


class OpenWrt(_WebModem):
    """A network interface of an OpenWrt router, for example wan or wwan. Uses the rights of LuCI."""

    kind, url, username = 'openwrt', 'http://192.168.1.1', 'root'
    methods = _ROUTER

    def __init__(self, interface='wan', url=None, password=None, method=None, **options):
        super().__init__(url, password, method, **options)
        _need(type(interface) is str and re.fullmatch(r'\w[\w.-]{0,31}', interface, re.A), 'modem_name')
        self._interface, self._id = interface, (self._id, interface)

    async def _ubus(self, name, method, **fields):
        body = json.dumps(dict(jsonrpc='2.0', id=1, method='call', params=[self._session, name, method, fields]))
        status, _, data = await self._web.call('/ubus', body, {'Content-Type': 'application/json'})
        _need(status == 200, 'modem_unsupported' if status == 404 else 'modem_refused')
        doc = _object(data)
        error, result = doc.get('error'), doc.get('result')
        if type(result) is not list:
            result = [error.get('code') if type(error) is dict else 0, result]
        wrong = 'modem_password_wrong' if self._password else 'modem_password'
        # Access denied: -32002 from the web server, 6 from ubus.
        _need(result[:1] not in ([-32002], [6]), wrong if name == 'session' else 'modem_permission')
        _need(result[:1] == [0], 'modem_refused')
        return result[1] if len(result) > 1 and type(result[1]) is dict else {}

    async def _sign_in(self):
        self._session = '0' * 32
        row = await self._ubus('session', 'login', username=self._username, password=self._password, timeout=300)
        self._session = str(row.get('ubus_rpc_session') or '')
        _need(re.fullmatch(r'[0-9a-f]{32}', self._session), 'modem_reply')

    async def _state(self):
        rows = (await self._ubus('network.interface', 'dump')).get('interface') or []
        mine = next((row for row in rows if row.get('interface') == self._interface), None)
        _need(mine is not None, 'modem_name')
        _need(mine.get('up') or mine.get('autostart'), 'modem_data_off')
        # A QMI or MBIM modem keeps its route in a child, such as wwan_4 on the same device. A tunnel is no line either.
        own = None, mine.get('l3_device'), mine.get('device')
        self._spare = any(
            row.get('up') and row.get('l3_device') not in own and not _TUNNEL.match(row['l3_device'])
            and not row.get('interface', '').startswith(self._interface + '_')
            and any(route.get('target') == '0.0.0.0' and route.get('mask') == 0 for route in row.get('route') or ())
            for row in rows)

    async def _switch(self, on):
        """LuCI may run ifup and ifdown. A narrower account may have the ubus method instead."""
        word = 'up' if on else 'down'
        try:
            row = await self._ubus('file', 'exec', command='/sbin/if' + word, params=[self._interface])
            _need(row.get('code', 0) == 0, 'modem_refused')
        except UnblockError as exc:
            if exc.code != 'modem_permission':
                raise
            await self._ubus('network.interface', word, interface=self._interface)


KINDS = {cls.kind: cls for cls in (ModemManager, HiLink, ZteGoform, AndroidPhone, Keenetic, OpenWrt)}


def modem(kind, *args, **options):
    """A modem of one of `KINDS`. Its own arguments are in the class."""
    _need(kind in KINDS, 'modem_kind')
    try:
        return KINDS[kind](*args, **options)
    except TypeError:
        raise UnblockError('modem_options') from None
