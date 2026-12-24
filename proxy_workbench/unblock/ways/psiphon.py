"""Psiphon through the person's own copy of its console client.

psiphon-tunnel-core is GPL-3.0, so it stays a separate program: it is neither shipped
nor downloaded here. The person names a ConsoleClient file and confirms its SHA-256.
The network identifiers and server lists are issued by Psiphon Inc. and come with the
person's configuration file. Nothing of that is guessed: without them the client has
no servers to connect to.

The client reports JSON notices on stderr. Only their closed fields are used, never
the message text: it can hold addresses of the network.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
from urllib.parse import urlsplit

from proxy_workbench.base.held import BRIEF, patiently
from ..nodes.model import Node, UnblockError, port as _valid_port


SOURCE_URL = 'https://github.com/Psiphon-Labs/psiphon-tunnel-core'
BINARIES_URL = 'https://github.com/Psiphon-Labs/psiphon-tunnel-core-binaries'
LICENSE = 'GPL-3.0'

MAX_CONFIG = 8 * 1024 * 1024
MAX_NOTICE = 1024 * 1024
STOP_SECONDS = 10.0
_REQUIRED = ('PropagationChannelId', 'SponsorId')
#: Options that write outside our directory, need a TUN device or move the listeners away.
_REMOVED = frozenset(name.casefold() for name in (
    'UseNoticeFiles', 'UseUnixDomainSockets', 'LocalSocksProxyUnixPath', 'LocalHttpProxyUnixPath',
    'PacketTunnelTunFileDescriptor', 'DisableLocalSocksProxy', 'ListenInterface', 'DataRootDirectory',
    'EmitDiagnosticNetworkParameters',
    # Clients before v2.0.44 move the files of another installation away from these places.
    'DataStoreDirectory', 'RemoteServerListDownloadFilename', 'ObfuscatedServerListDownloadDirectory',
    'UpgradeDownloadFilename',
    # A sealed second configuration for tests, which replaces any option of this one.
    'AdditionalParameters',
    # Carrying the traffic of strangers through this computer, with or without an own tunnel.
    'InproxyEnableProxy', 'DisableTunnels'))
#: What the client may see of our environment: Windows sockets need the first, the rest tell the region.
_ENVIRONMENT = ('SystemRoot', 'LC_ALL', 'LC_MONETARY', 'LC_TIME', 'LC_MEASUREMENT', 'LC_PAPER', 'LC_NUMERIC',
                'LANG', 'TZ')


def fingerprint(program):
    """SHA-256 of the client file, to show to the person and to check before each start."""
    try:
        path = Path(program)
        if not path.is_file():
            raise OSError
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    except (OSError, ValueError, TypeError):
        raise UnblockError('psiphon_program_missing') from None


def read_config(source):
    """The configuration given by the person: a path, bytes or a dictionary."""
    try:
        if type(source) is dict:
            source = json.dumps(source, allow_nan=False).encode()
        elif not isinstance(source, bytes):
            with Path(source).open('rb') as stream:
                source = stream.read(MAX_CONFIG + 1)
        if len(source) > MAX_CONFIG:
            raise ValueError
        config = json.loads(source.decode('utf-8-sig'))
        if type(config) is not dict:
            raise ValueError
    except (OSError, ValueError, TypeError, RecursionError):
        raise UnblockError('psiphon_config_invalid') from None
    for name in _REQUIRED:
        if type(config.get(name)) is not str or not config[name].strip():
            raise UnblockError('psiphon_config_incomplete', name)
    return config


def prepare(config, *, socks_port=0, http_port=0, region=None, upstream=None, allow_lan=False):
    """The configuration for one run. Port 0 lets the system choose, None for HTTP disables it.

    Listeners stay on 127.0.0.1 unless `allow_lan` is True. `upstream` is an http, socks4a
    or socks5 proxy URL that all connections to Psiphon use.
    """
    own = dict(LocalSocksProxyPort=_valid_port(socks_port) if socks_port else 0,
               LocalHttpProxyPort=_valid_port(http_port) if http_port else 0,
               DisableLocalHTTPProxy=http_port is None,
               EmitDiagnosticNotices=False, EmitBytesTransferred=False,
               EnableUpgradeDownload=False, EnableFeedbackUpload=False)
    if allow_lan is True:
        own['ListenInterface'] = 'any'
    if region is not None:
        if type(region) is not str or not re.fullmatch(r'[A-Za-z]{2}|', region):
            raise UnblockError('invalid_region')
        own['EgressRegion'] = region.upper()
    if upstream is not None:
        try:
            parts = urlsplit(upstream)
            valid = parts.scheme in ('http', 'socks4a', 'socks5') and parts.hostname and parts.port
        except (ValueError, TypeError, AttributeError):
            valid = False
        if not valid:
            raise UnblockError('invalid_proxy')
        own['UpstreamProxyURL'] = upstream
    # The client is a Go program: it reads `listeninterface` as `ListenInterface`, and the last one wins.
    replaced = _REMOVED | {name.casefold() for name in own}
    return {name: value for name, value in read_config(config).items()
            if name.casefold() not in replaced and not name.casefold().startswith('migrate')} | own


class Notices:
    """Split the notice stream into `(type, data)`. Other text and oversized lines are skipped."""

    def __init__(self):
        self._tail, self._skip = b'', False

    def feed(self, chunk):
        *lines, self._tail = (self._tail + chunk).split(b'\n')
        if lines and self._skip:
            lines, self._skip = lines[1:], False
        if len(self._tail) > MAX_NOTICE:
            self._tail, self._skip = b'', True
        result = []
        for line in lines:
            try:
                notice = json.loads(line)
                kind, data = notice['noticeType'], notice.get('data')
            except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
                continue
            if type(kind) is str:
                result.append((kind, data if type(data) is dict else {}))
        return result


class Client:
    """One running ConsoleClient. `directory` must belong to it alone.

    `sha256` is the value the person confirmed. A file that changed since is not started.
    Other options are those of `prepare`.
    """

    def __init__(self, program, sha256, config, directory, **options):
        self._program, self._sha256 = Path(program), str(sha256).lower()
        self._config, self._directory = prepare(config, **options), Path(directory)
        self._process = self._reader = self._ready = self._launched = None
        self._watchdog = self._close_job = None
        self._starting = self._stopping = False
        self._reset()

    def _reset(self):
        self.socks_port = self.http_port = self.region = self.code = None
        self.tunnels = 0

    @property
    def running(self):
        return self._reader is not None and not self._reader.done()

    @property
    def connected(self):
        return self.running and self.tunnels > 0 and self.socks_port is not None

    def status(self):
        """Safe for the interface. `code` is the reason of the last failure."""
        return dict(running=self.running, connected=self.connected, tunnels=self.tunnels if self.running else 0,
                    socks_port=self.socks_port, http_port=self.http_port, region=self.region, code=self.code)

    def to_node(self, name='Psiphon'):
        """The local SOCKS5 port as a node. The client relays TCP only."""
        if not self.running or self.socks_port is None:
            raise UnblockError('psiphon_not_running')
        return Node.build({'type': 'socks5', 'server': '127.0.0.1', 'port': self.socks_port, 'udp': False}, name)

    def _write_config(self):
        from proxy_workbench.vpn.ssh.port_saved import write_private
        from proxy_workbench.vpn.exits import VpnError
        path, state = self._directory / 'run.json', self._directory / 'state'
        try:
            state.mkdir(mode=0o700, parents=True, exist_ok=True)
            write_private(path, dict(self._config, DataRootDirectory=str(state.resolve())))
        except (OSError, VpnError):
            raise UnblockError('psiphon_storage') from None
        return path.resolve()

    async def _launch(self, path):
        """Start the client in such a way that it also ends when this process crashes."""
        folder = str(path.parent)
        env = {name: os.environ[name] for name in _ENVIRONMENT if name in os.environ}
        env.update(dict.fromkeys(('HOME', 'TMPDIR', 'TEMP', 'TMP'), folder))
        options = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session': True}
        try:
            self._process = await asyncio.create_subprocess_exec(
                str(self._program.resolve()), '-config', str(path), cwd=folder, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **options)
            self._reader = asyncio.create_task(self._read(self._process))
            if os.name == 'nt':
                from .dns_tunnel import _windows_job
                self._close_job = _windows_job(self._process)
            elif os.access('/bin/sh', os.X_OK):
                # Its input closes when we are gone.
                self._watchdog = await asyncio.create_subprocess_exec(
                    '/bin/sh', '-c', 'read -r _; kill -9 -"$1"', 'psiphon-watchdog', str(self._process.pid),
                    cwd='/', env={}, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
        except (OSError, ValueError, UnblockError):
            raise UnblockError('psiphon_start_failed') from None

    async def _release(self):
        """End what ties a finished client to this process."""
        watchdog, close_job, self._watchdog, self._close_job = self._watchdog, self._close_job, None, None
        if close_job is not None:
            close_job()
        if watchdog is not None:
            with suppress(ProcessLookupError):
                watchdog.kill()
            await watchdog.wait()

    async def start(self, timeout=120.0):
        """Start the client and return after the first tunnel is up.

        A failed, stopped or cancelled start leaves nothing running and no configuration file.
        """
        if self._starting or self.running:
            raise UnblockError('already_running')
        self._starting, self._stopping, path = True, False, None
        self._process = self._reader = None
        self._reset()
        self._ready, self._launched = asyncio.get_running_loop().create_future(), asyncio.Event()
        try:
            try:
                if await asyncio.to_thread(fingerprint, self._program) != self._sha256:
                    raise UnblockError('psiphon_program_changed')
                if not self._stopping:
                    path = self._write_config()
                    await self._launch(path)
            finally:
                self._launched.set()
            if self._stopping:
                raise UnblockError('psiphon_exited')
            try:
                async with asyncio.timeout(timeout):
                    await self._ready
            except TimeoutError:
                raise UnblockError('psiphon_timeout') from None
            if not self.running:                        # it reported a tunnel and exited at once
                raise UnblockError('psiphon_exited')
        except BaseException as exc:
            code = None if self._stopping else getattr(exc, 'code', None)
            await self._end()
            self.code = code
            raise
        finally:
            self._starting = False
            if path is not None:
                with suppress(OSError):
                    patiently(lambda: path.unlink(missing_ok=True), BRIEF)        # it holds the identifiers; the client has read it

    async def _read(self, process):
        notices = Notices()
        while chunk := await process.stderr.read(65536):
            for kind, data in notices.feed(chunk):
                self._notice(kind, data)
        await process.wait()
        self.tunnels, self.socks_port, self.http_port = 0, None, None
        self._fail('psiphon_exited')
        if self._launched.is_set():
            await self._release()

    def _fail(self, code):
        if not self._stopping:
            self.code = self.code or code
        if not self._ready.done():
            self._ready.set_exception(UnblockError(self.code or code))
            self._ready.exception()                     # the start may already have been cancelled

    def _notice(self, kind, data):
        number = data.get('port')
        number = number if type(number) is int and 0 < number < 65536 else None
        if kind == 'ListeningSocksProxyPort':
            self.socks_port = number
        elif kind == 'ListeningHttpProxyPort':
            self.http_port = number
        elif kind in ('SocksProxyPortInUse', 'HttpProxyPortInUse'):
            self._fail('port_in_use')
        elif kind == 'EstablishTunnelTimeout':
            self._fail('psiphon_timeout')
        elif kind == 'ConnectedServerRegion' and type(data.get('serverRegion')) is str:
            self.region = data['serverRegion'][:2] or None
        elif kind == 'Tunnels' and type(data.get('count')) is int:
            self.tunnels = max(0, data['count'])
        if self.connected and not self._ready.done():
            self._ready.set_result(None)

    async def wait(self):
        """Return the failure code after the client exits on its own, or None after `stop`."""
        if self._reader is not None:
            await asyncio.shield(self._reader)
        return self.code

    async def stop(self):
        """Ask the client to finish and kill it after ten seconds. Safe to call twice and during a start."""
        self._stopping = True
        if self._launched is not None:
            await self._launched.wait()                 # the process may be a moment from appearing
            await self._end()

    async def _end(self):
        process, reader = self._process, self._reader
        if process is None:
            return
        self._stopping = True
        try:
            if not reader.done():
                _signal(process, 'SIGTERM')
                await asyncio.wait([reader], timeout=STOP_SECONDS)
        finally:
            if not reader.done():
                _signal(process, 'SIGKILL')
        await asyncio.wait([reader], timeout=5)
        reader.cancel()                                 # only if something else still holds the pipe
        await self._release()
        if self._process is process:
            self._process = self._reader = None
            self._reset()


def _signal(process, name):
    """To the client and to anything it has started."""
    with suppress(ProcessLookupError, PermissionError):
        if os.name == 'nt':
            process.kill()                              # Windows has nothing milder
        else:
            os.killpg(process.pid, getattr(signal, name))
