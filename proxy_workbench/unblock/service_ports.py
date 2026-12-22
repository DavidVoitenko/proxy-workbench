"""A separate address for each browser profile: fixed ports on this computer, each bound to one own server.

One core serves all of them beside the connection, and works also without one. A port either goes out through its
own server or refuses: there is no group and no other way in its configuration, so an account never shows a second
address. For the same reason a port that another program has taken is not replaced by a free one: it waits.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import socket
import subprocess
import threading
import time

from .local_ports import LOOPBACK, bind
from .model import UnblockError
from .service_jobs import action, blocking, job, report


MOST = 20
#: Below the ports that systems give out by themselves, so that a port is still free after a restart.
NUMBERS = range(19101, 19301)
#: Without this a call page in the browser would send its packets past the proxy. Both spellings are in use.
_CALLS = ('--force-webrtc-ip-handling-policy=disable_non_proxied_udp', '--webrtc-ip-handling-policy=disable_non_proxied_udp')


def document(rows):
    """The configuration for (port, node or None) pairs. Without a node the port refuses."""
    from .profile import with_own_dns
    named = [(f'p{number}', node) for number, node in rows]
    return {
        'mixed-port': 0, 'allow-lan': False, 'bind-address': LOOPBACK, 'mode': 'rule', 'log-level': 'silent',
        'ipv6': True, 'find-process-mode': 'off', 'geo-auto-update': False, 'tun': {'enable': False},
        'profile': {'store-selected': False, 'store-fake-ip': False}, 'dns': {'enable': False},
        'listeners': [{'name': f'p{number}', 'type': 'mixed', 'listen': LOOPBACK, 'port': number, 'udp': False}
                      for number, _ in rows],
        'proxies': [with_own_dns(node.outbound(name)) for name, node in named if node],
        'rules': [*(f'IN-NAME,{name},{name}' for name, node in named if node), 'MATCH,REJECT'],
    }


class Ports:
    """The ports of one service. `state` of a row: on, busy, gone, invalid or off."""

    look, check, retry = 5.0, 600.0, 60.0       # seconds: is the core alive, do the servers answer, a taken port

    def __init__(self, service):
        self._service, self._lock = service, threading.Lock()
        self._cores = self._core = None
        self._states, self._loaded, self._going, self._closed = {}, None, False, False
        self._checked, self._tried, self._pause = float('-inf'), float('-inf'), self.look

    def saved(self):
        """The fixed pairs of a server and its port. They stay the same until the person removes one."""
        return [row for row in self._service.private.get('ports', []) if type(row) is dict
                and type(row.get('id')) is str and type(row.get('port')) is int and 1024 <= row['port'] < 65536][:MOST]

    def _nodes(self):
        return {public['id']: entry.node for entry, public in self._service.entries() if entry.node.source == 'personal'}

    # What the person asks for

    def add(self, ident):
        """Give a server its port and open it. The same server keeps the port it has. Blocks."""
        node = self._nodes().get(ident)
        if node is None:                        # An account on the server of a stranger would be a gift to him.
            raise UnblockError('unknown_node')
        with self._lock:
            rows = self.saved()
            row = next((row for row in rows if row['id'] == ident), None)
            if row is None:
                if len(rows) >= MOST:
                    raise UnblockError('too_many_ports')
                row = dict(id=ident, port=self._free({row['port'] for row in rows}))
                self._service.private.set(ports=[*rows, row])
            try:
                self._serve()
            finally:
                self.begin()                    # A busy computer can miss the first start. The next one follows by itself.
        return row

    @staticmethod
    def _free(used):
        for number in NUMBERS:
            if number not in used:
                with suppress(UnblockError):
                    for sock in bind(number):
                        sock.close()
                    return number
        raise UnblockError('port_unavailable')

    def remove(self, ident):
        with self._lock:
            self._service.private.set(ports=[row for row in self.saved() if row['id'] != ident] or None)
            self._serve()

    # The core

    def begin(self):
        """Keep the ports open from now on, also after the core has ended by itself."""
        if self.saved() and not self._going and not self._closed:
            self._going = True
            self._service.loop.submit(self._keep())

    async def _keep(self):
        try:
            while self.saved() and not self._closed:
                try:
                    await blocking(self._look)
                except Exception as exc:
                    report(exc, 'ports')
                await asyncio.sleep(self.look)
        finally:
            self._going = False

    def _look(self):
        with self._lock:
            if self._closed:
                return
            now, alive = time.monotonic(), self._core is not None and self._core.alive()
            again = 'busy' in self._states.values() and now - self._tried >= self.retry
            if again or alive and self._wanted() != self._loaded or not alive and now - self._tried >= self._pause:
                self._pause = min(self.retry, self._pause * 2)      # Without the component every attempt fails.
                self._serve()
                self._pause = self.look
            core, rows = self._core, self._open()
        if core is not None and now - self._checked >= self.check:
            self._checked = now
            self._measure(core, rows)

    def _wanted(self):
        nodes = self._nodes()
        return [(row['port'], nodes.get(row['id'])) for row in self.saved()]

    def _open(self):
        return [(number, node) for number, node in self._loaded or () if self._states.get(number) == 'on']

    def _serve(self):
        """Bring the core to the saved ports. The others go on without an interruption. Called with the lock."""
        from .controller import Core, Cores
        from .profile import encode
        self._tried, rows = time.monotonic(), self._wanted()
        if not rows or self._closed:
            return self._drop()
        try:
            if self._core is not None and not self._core.alive():
                self._drop()
            if self._core is None:
                self._states = {}
                self._cores = Cores(self._service.data)
                self._cores.__enter__()
                self._core = Core(self._cores)
            states = {}
            for number, node in rows:
                states[number] = 'on' if node else 'gone'
                if self._states.get(number) in (None, 'busy'):      # The core would only write about it into its log.
                    try:
                        for sock in bind(number):
                            sock.close()
                    except UnblockError:
                        states[number] = 'busy'
            usable = [(number, node) for number, node in rows if states[number] != 'busy']
            while True:
                try:
                    self._core.controller.load(encode(document(usable)))
                    break
                except UnblockError as exc:
                    with_node = [index for index, (_, node) in enumerate(usable) if node]
                    if exc.code != 'invalid_node' or not 0 <= exc.detail < len(with_node):
                        raise
                    number = usable[with_node[exc.detail]][0]
                    states[number], usable[with_node[exc.detail]] = 'invalid', (number, None)
            for number, _ in usable:
                if not _answers(number):
                    states[number] = 'busy'
        except UnblockError:
            self._drop()
            raise
        self._states, self._loaded, self._checked = states, rows, float('-inf')

    def _drop(self):
        core, cores, self._core, self._cores = self._core, self._cores, None, None
        self._states, self._loaded = {}, None
        if core is not None:
            core.close()
        if cores is not None:
            cores.__exit__(None, None, None)

    def _measure(self, core, rows):
        """Ask every server for a page through this core, so that the row says whether its address works now."""
        from .controller import TEST_URL, expected_status, measure
        url, found = self._service.extra.get('test_url', TEST_URL), []

        def work(row):
            number, node = row
            try:
                return dict(id=node.key[:16], delay=core.controller.delay(f'p{number}', url, 6.0, expected_status(url)), code=None)
            except UnblockError as exc:
                return dict(id=node.key[:16], delay=None, code='timeout' if exc.code == 'timeout' else 'unknown')
        measure(rows, work, parallel=8, stopped=lambda: self._closed, found=found.append)
        self._service.remember(found)

    async def close(self):
        self._closed = True

        def end():
            with self._lock:
                self._drop()
        await blocking(end)

    # What the interface shows

    def view(self):
        nodes = {public['id']: (entry, public) for entry, public in self._service.entries()} if (saved := self.saved()) else {}
        seen, rows = self._service.private.get('seen', {}) if saved else {}, []
        for row in saved:
            entry, public = nodes.get(row['id'], (None, None))
            check = entry and entry.check
            rows.append(dict(id=row['id'], port=row['port'], address=f'{LOOPBACK}:{row["port"]}',
                             name=public['name'] if public else None, country=seen.get(row['id']),
                             state='gone' if public is None else self._states.get(row['port'], 'off'),
                             ok=check['ok'] if check else None))
        return dict(rows=rows, most=MOST, browser=_browser() is not None)

    def open_browser(self, ident):
        """An own window with its own folder, so that its accounts and cookies stay apart. Blocks."""
        row = next((row for row in self.saved() if row['id'] == ident), None)
        program = _browser()
        if row is None or program is None:
            raise UnblockError('unknown_node' if row is None else 'browser_missing')
        if self._states.get(row['port']) != 'on':       # The window would only show an error.
            raise UnblockError('port_unavailable')
        folder = self._service.folder / 'browsers' / ident
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        _start(command(program, folder, row['port']))


def _answers(number):
    for _ in range(20):
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex((LOOPBACK, number)) == 0:
                return True
        time.sleep(.05)
    return False


def _browser():
    from .. import launch_browser
    return next(iter(launch_browser.installed().values()), None)


def command(program, folder, number):
    """The arguments of a separate browser. Nothing in it goes past the port, not even to this computer."""
    return [program, f'--user-data-dir={folder}', f'--proxy-server=http://{LOOPBACK}:{number}',
            '--proxy-bypass-list=<-loopback>', *_CALLS, '--no-first-run', '--no-default-browser-check', 'about:blank']


def _start(argv):
    """The browser belongs to the person and stays open when the application ends."""
    from ..self_update_install import clean_environment
    try:
        subprocess.Popen(argv, env=clean_environment(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError:
        raise UnblockError('browser_missing') from None


@job('port.add', wait=True, key='ports', id=str)
async def port_add(service, job, id):
    """A fixed port of this computer that always goes out through this one own server, or refuses."""
    row = await blocking(service.many.ports.add, id)
    return dict(port=row['port'], address=f'{LOOPBACK}:{row["port"]}')


@job('port.remove', wait=True, key='ports', id=str)
async def port_remove(service, job, id):
    await blocking(service.many.ports.remove, id)


@action('port.browser', id=str)
def port_browser(service, id):
    """Open a browser window of its own that uses only this port."""
    service.many.ports.open_browser(id)


