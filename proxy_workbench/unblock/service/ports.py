"""A separate address for each browser profile: fixed ports on this computer, each bound to one own server.

One core serves all of them beside the connection, and works also without one. A port either goes out through its
own server or refuses: there is no group and no other way in its configuration, so an account never shows a second
address. For the same reason a port that another program has taken is not replaced by a free one: it waits.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import re
import socket
import subprocess
import threading
import time

from ..connection import pins
from ..connection.local_ports import LOOPBACK, bind
from ..nodes.model import UnblockError
from .jobs import action, blocking, job, report


MOST = 20
_ANYWHERE = (('www.gstatic.com', 443), ('1.1.1.1', 443))
_FOLDER = re.compile('[0-9a-f]{1,64}')
#: Below the ports that systems give out by themselves, so that a port is still free after a restart.
NUMBERS = range(19101, 19301)
#: Without this a call page in the browser would send its packets past the proxy. Both spellings are in use.
_CALLS = ('--force-webrtc-ip-handling-policy=disable_non_proxied_udp', '--webrtc-ip-handling-policy=disable_non_proxied_udp')


def document(rows):
    """The configuration for (port, node or None) pairs. Without a node the port refuses."""
    from ..nodes.profile import with_own_dns
    named = [(f'p{number}', node) for number, node in rows]
    return {
        'mixed-port': 0, 'allow-lan': False, 'bind-address': LOOPBACK, 'mode': 'rule', 'log-level': 'silent',
        'ipv6': True, 'find-process-mode': 'off', 'geo-auto-update': False, 'tun': {'enable': False},
        'profile': {'store-selected': False, 'store-fake-ip': False}, 'dns': {'enable': False},
        'hosts': pins.table([node for _, node in rows if node]),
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
        self._silent, self._asked = frozenset(), float('-inf')

    def _rows(self, name):
        """Pairs of a server and its port. `folder` is there when the server of a profile has changed."""
        return [row for row in self._service.private.get(name, []) if type(row) is dict and type(row.get('id')) is str
                and type(row.get('port')) is int and 1024 <= row['port'] < 65536
                and all(_FOLDER.fullmatch(str(name)) for name in (row['id'], row.get('folder', '0')))]

    def saved(self):
        """The fixed pairs. They stay the same until the person changes them."""
        return self._rows('ports')[:MOST]

    def _nodes(self):
        return {public['id']: entry.node for entry, public in self._service.entries() if entry.node.source == 'personal'}

    def _own(self, ident):
        node = self._nodes().get(ident)
        if node is None:                        # An account on the server of a stranger would be a gift to him.
            raise UnblockError('unknown_node')
        # A group of the list is replaced as a whole one day. What an account uses belongs to the person from now on.
        self._service.save_nodes([node])

    # What the person asks for

    def add(self, ident):
        """Give a server its port and open it. The same server keeps the port it has, and gets it back. Blocks."""
        self._own(ident)
        with self._lock:
            rows, left = self.saved(), self._rows('ports_left')
            row = next((row for row in rows if row['id'] == ident), None)
            if row is None:
                if len(rows) >= MOST:
                    raise UnblockError('too_many_ports')
                used = {row['port'] for row in rows}
                row = next((row for row in reversed(left) if row['id'] == ident and row['port'] not in used), None)
                row = row or dict(id=ident, port=self._free(used, [row['port'] for row in left]))
                self._service.private.set(ports=[*rows, row],
                                          ports_left=[item for item in left if item['port'] != row['port']] or None)
            self._bring()
        return row

    def lend(self, ident):
        """A port for the gateway of a TV, until `give_back`. When the application is killed before, the next one does that."""
        if all(row['id'] != ident for row in self.saved()):
            self._service.private.set(ports_lent=ident)
        return self.add(ident)

    def give_back(self):
        """End a port that was only lent. One that the person had before, or has asked for since then, stays. Blocks."""
        if ident := self._service.private.get('ports_lent'):
            self._service.private.set(ports_lent=None)
            self.remove(ident)

    def left(self):
        """A port that was lent when the application before this one was killed is not opened again."""
        if ident := self._service.private.get('ports_lent'):
            self._service.private.set(ports=[row for row in self.saved() if row['id'] != ident] or None, ports_lent=None)

    def move(self, number, ident):
        """Another own server behind the same port: the one before has ended, and the profile stays as it is. Blocks."""
        self._own(ident)
        with self._lock:
            rows = self.saved()
            row = next((row for row in rows if row['port'] == number), None)
            if row is None or any(item['id'] == ident for item in rows if item is not row):
                raise UnblockError('invalid_selection')
            new = dict(id=ident, port=number, folder=row.get('folder', row['id']))
            self._service.private.set(ports=[new if item is row else item for item in rows])
            self._bring()

    def _bring(self):
        try:
            try:
                self._serve()
            except UnblockError as exc:
                if exc.code not in ('core_start_failed', 'core_timeout', 'listener_unverified'):
                    raise
                self._serve()                   # A busy computer can miss the first start.
        finally:
            self.begin()                        # And when it misses both, the next one follows by itself.

    @staticmethod
    def _free(used, left):
        """A number that no profile knows yet. Somewhere a removed one may still be set, and it would show the address
        of another account there. So they come last, the oldest first.
        """
        for number in [*(number for number in NUMBERS if number not in left), *left]:
            if number not in used:
                with suppress(UnblockError):
                    for sock in bind(number):
                        sock.close()
                    return number
        raise UnblockError('port_unavailable')

    def remove(self, ident):
        with self._lock:
            rows = self.saved()
            gone = [row for row in rows if row['id'] == ident]
            self._service.private.set(ports=[row for row in rows if row not in gone] or None,
                                      ports_left=[*self._rows('ports_left'), *gone][-len(NUMBERS):] or None)
            self._serve()

    def follow(self, changed):
        """`{old id: new id}` of lines that the person has corrected. The port of the old one now means the new one."""
        with self._lock:
            rows = self.saved()
            if not any(row['id'] in changed for row in rows):
                return
            taken, result = {row['id'] for row in rows}, []
            for row in rows:
                new = changed.get(row['id'])
                if new and new not in taken:
                    taken.add(new)
                    row = dict(id=new, port=row['port'], folder=row.get('folder', row['id']))
                result.append(row)
            lent = self._service.private.get('ports_lent')
            self._service.private.set(ports=result, ports_lent=changed.get(lent) or lent)     # `_look` brings the core to it.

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
            self._checked = self._asked = now
            self._measure(core, rows)
        elif core is not None and self._silent and now - self._asked >= self.retry:
            self._asked = now                   # What was silent may work again long before the next round.
            self._measure(core, [row for row in rows if row[0] in self._silent])

    def _wanted(self):
        nodes = self._nodes()
        return [(row['port'], nodes.get(row['id'])) for row in self.saved()]

    def _open(self):
        return [(number, node) for number, node in self._loaded or () if self._states.get(number) == 'on']

    def _serve(self):
        """Bring the core to the saved ports. The others go on without an interruption. Called with the lock."""
        from ..connection.controller import Core, Cores
        from ..nodes.profile import encode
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
            good = {node.key for node in pins.look([node for _, node in rows if node])}
            usable = [(number, node) for number, node in rows if states[number] != 'busy']
            for place, (number, node) in enumerate(usable):
                if node and node.key not in good:       # Its name leads into this network or nowhere.
                    states[number], usable[place] = 'invalid', (number, None)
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
        self._states, self._loaded, self._checked, self._silent = states, rows, float('-inf'), frozenset()

    def _drop(self):
        core, cores, self._core, self._cores = self._core, self._cores, None, None
        self._states, self._loaded = {}, None
        if core is not None:
            core.close()
        if cores is not None:
            cores.__exit__(None, None, None)

    def _measure(self, core, rows):
        """Ask every server for a page through this core, so that the row says whether its address works now."""
        from ..connection.controller import TEST_URL, expected_status, measure
        url, found = self._service.extra.get('test_url', TEST_URL), []

        def work(row):
            number, node = row
            try:
                return number, dict(id=node.key[:16], delay=core.controller.delay(f'p{number}', url, 6.0, expected_status(url)), code=None)
            except UnblockError as exc:
                return number, dict(id=node.key[:16], delay=None, code='timeout' if exc.code == 'timeout' else 'unknown')
        measure(rows, work, parallel=8, stopped=lambda: self._closed, found=found.append)
        silent = frozenset(number for number, row in found if row['code'])
        self._silent = self._silent - {number for number, _ in found} | silent
        if len(silent) < len(found) or not found or _online():     # Without internet nothing is said about a server.
            self._service.remember([row for _, row in found])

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
        folder = self._service.folder / 'browsers' / row.get('folder', ident)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        _start(command(program, folder, row['port']))


def _online():
    """Whether one of two places answers that answer everywhere where there is internet at all."""
    for address in _ANYWHERE:
        with suppress(OSError):
            socket.create_connection(address, 5).close()
            return True
    return False


def _answers(number):
    for _ in range(20):
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex((LOOPBACK, number)) == 0:
                return True
        time.sleep(.05)
    return False


def _browser():
    from proxy_workbench.gateway import launch_browser
    return next(iter(launch_browser.installed().values()), None)


def command(program, folder, number):
    """The arguments of a separate browser. Nothing in it goes past the port, not even to this computer."""
    return [program, f'--user-data-dir={folder}', f'--proxy-server=http://{LOOPBACK}:{number}',
            '--proxy-bypass-list=<-loopback>', *_CALLS, '--no-first-run', '--no-default-browser-check', 'about:blank']


def _start(argv):
    """The browser belongs to the person and stays open when the application ends."""
    from proxy_workbench.desktop.updates.self_install import clean_environment
    try:
        subprocess.Popen(argv, env=clean_environment(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError:
        raise UnblockError('browser_missing') from None


@job('port.add', wait=True, key='ports', id=str)
async def port_add(service, job, id):
    """A fixed port of this computer that always goes out through this one own server, or refuses."""
    row = await blocking(service.many.ports.add, id)
    if service.private.get('ports_lent') == id:     # From now on it is wanted for itself.
        service.private.set(ports_lent=None)
    return dict(port=row['port'], address=f'{LOOPBACK}:{row["port"]}')


@job('port.remove', wait=True, key='ports', id=str)
async def port_remove(service, job, id):
    await blocking(service.many.ports.remove, id)


@job('port.move', wait=True, key='ports', port=int, id=str)
async def port_move(service, job, port, id):
    """The same port and the same browser profile, from now on through another own server."""
    await blocking(service.many.ports.move, port, id)


@action('port.browser', id=str)
def port_browser(service, id):
    """Open a browser window of its own that uses only this port."""
    service.many.ports.open_browser(id)


