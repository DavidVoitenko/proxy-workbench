"""One part of a long day in one process: the queue with its API, an open page, the proxy port and the desktop session.

Everything is local. The servers are fixtures on loopback, and the folder is handed over from part to part.
"""
import asyncio
from collections import defaultdict
from contextlib import ExitStack, closing, contextmanager, suppress
import json
import socket
import statistics
import sys
import threading
import time
from unittest.mock import patch

from proxy_workbench.desktop import profile
from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.checks import engine
from proxy_workbench.web.events import EVENTS_FILE
from tests.support import soak_api, soak_week, web_support, workbench_support
from tests.support.gateway_support import export_row, write_export
from tests.support.web_support import ServerFixture, build_data, measurement

TIMES = ('job_ms', 'api_ms', 'page_ms', 'port_ms', 'desktop_ms')
STATE = 'soak-part.json'                # What the next part has to know about the ones before.
DESKTOP_S = 10                          # One change of the network, sleep and return in so many seconds.
ROWS = 300                              # Results on the page. All of them are measured again every minute.
FRESH = 20                              # Addresses in the list of the proxy port that are new in every minute.


class Meter:
    """The times of the last minute, and totals."""

    def __init__(self):
        self._lock, self._times, self.totals = threading.Lock(), defaultdict(list), defaultdict(int)

    def note(self, name, value):
        with self._lock:
            if name.endswith('_ms'):
                self._times[name].append(value)
            else:
                self.totals[name] += value

    def minute(self):
        with self._lock:
            times, self._times = self._times, defaultdict(list)
            row = dict(self.totals)
        # None: nothing of this kind has ended in this minute. A silent workload must not look like a fast one.
        return row | {name: round(statistics.median(times[name]), 2) if times[name] else None for name in TIMES}


def sizes(home):
    """Bytes on the disk by what they are: databases, the largest log of changes not merged yet, journals, all of it."""
    found = dict(database_bytes=0, wal_bytes=0, journal_bytes=0, folder_bytes=0)
    for path in home.rglob('*'):
        with suppress(FileNotFoundError):
            if path.is_symlink() or not path.is_file():
                continue
            size = path.stat().st_size
            found['folder_bytes'] += size
            if path.name.endswith('-wal'):
                found['wal_bytes'] = max(found['wal_bytes'], size)
            elif path.suffix == '.sqlite3':
                found['database_bytes'] += size
            elif path.name in (profile.JOURNAL_NAME, EVENTS_FILE):
                found['journal_bytes'] += size
    return found


@contextmanager
def upstreams(count=4):
    """Fake proxies that send everything back which they get for the other side."""
    async def echo(reader, writer):
        with suppress(OSError, asyncio.IncompleteReadError):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            while data := await reader.read(65536):
                writer.write(data)
                await writer.drain()
        writer.close()

    async def listen():
        return [await asyncio.start_server(echo, '127.0.0.1', 0) for _ in range(count)]

    async def leave():
        for server in servers:
            server.close()
        others = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        for task in others:
            task.cancel()
        await asyncio.gather(*others, return_exceptions=True)

    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, name='soak-upstreams', daemon=True)
    thread.start()
    servers = asyncio.run_coroutine_threadsafe(listen(), loop).result(30)
    try:
        yield [f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}' for server in servers]
    finally:
        asyncio.run_coroutine_threadsafe(leave(), loop).result(30)
        loop.call_soon_threadsafe(loop.stop)
        thread.join(30)
        loop.close()


def tunnel(port):
    """A connection through the proxy port, as a browser opens one."""
    link = socket.create_connection(('127.0.0.1', port), timeout=30)
    try:
        link.sendall(b'CONNECT 203.0.113.5:443 HTTP/1.1\r\nHost: 203.0.113.5:443\r\n\r\n')
        head = b''
        while b'\r\n\r\n' not in head:
            part = link.recv(4096)
            if not part:
                raise ConnectionError('the port closed the connection')
            head += part
        if b' 200' not in head.split(b'\r\n')[0]:
            raise ConnectionError(head[:80])
        return link
    except BaseException:
        link.close()
        raise


def ask(link, text=b'still here'):
    link.sendall(text)
    got = b''
    while len(got) < len(text):
        part = link.recv(4096)
        if not part:
            raise ConnectionError('an open connection was cut')
        got += part


@contextmanager
def port_clients(home, note):
    """The proxy port with a list that changes every minute, as free lists do."""
    home.mkdir(parents=True, exist_ok=True)
    with upstreams() as live, ExitStack() as stack:
        turn = 0

        def publish(minute):
            fresh = ()
            if sys.platform == 'linux':                 # Only there every address of 127.0.0.0/8 is this computer.
                first = minute * FRESH + 65536
                fresh = [f'http://127.{n >> 16}.{n >> 8 & 255}.{n & 255}:9' for n in range(first, first + FRESH)]
            # The new ones are dead, and the port gives up after eight. So the live ones stand in two pairs: the round goes
            # past every dead one between them, it cannot step over a pair, and each connection has to find its way.
            pair, half = len(live) // 2, len(fresh) // 2
            write_export(home, (), generation=f'.generation-soak000{minute % 2}', profile=f'p{minute % 2}',
                         rows=[export_row(proxy) for proxy in (*live[:pair], *fresh[:half], *live[pair:], *fresh[half:])])

        publish(0)
        front = gateway.Background(home, port=0)
        stack.callback(front.close)
        held = []
        stack.callback(lambda: [link.close() for link in held])

        def step(minute):
            nonlocal turn
            if minute != turn:
                turn = minute
                publish(minute)
            before = time.monotonic()
            try:
                link = tunnel(front.port)
                ask(link)
            except OSError:
                return note('port_failed', 1)
            note('port_ms', 1000 * (time.monotonic() - before))
            note('port_connections', 1)
            # Some stay open for a while, like a chat or a download.
            held.append(link)
            for old in held:
                ask(old)
            while len(held) > 8:
                held.pop(0).close()

        yield step


@contextmanager
def page(home, note):
    """An open page that follows the results while all of them are measured again and again."""
    proxies = [f'http://192.0.2.{n % 250 + 1}:{8000 + n}' for n in range(ROWS)]
    now = time.time()
    if not (home / 'proxies.sqlite3').is_file():
        home.mkdir(parents=True, exist_ok=True)
        with patch.object(web_support.tempfile, 'mkdtemp', lambda **_: str(home)):
            build_data([measurement(proxy, now=now) for proxy in proxies], now=now)
    fixture = ServerFixture(home)
    turn, reads, cursor = 0, 0, '0'
    try:
        def step(minute):
            nonlocal turn, reads, cursor
            if minute != turn:
                turn = minute
                again(home, proxies)
            path = ('/api/state', '/api/events?limit=1000&after=' + cursor, '/api/results?limit=50')[reads % 3]
            reads += 1
            before = time.monotonic()
            answer = fixture.client.get(path)
            note('page_ms', 1000 * (time.monotonic() - before))
            if answer.status_code != 200:
                raise RuntimeError(f'{path} answered {answer.status_code}')
            if '/api/events' in path:
                cursor = answer.json()['cursor']

        yield step
    finally:
        fixture.close()


def again(home, proxies):
    """The same addresses with a new measurement each."""
    now = time.time()
    with closing(engine.open_db(home / 'proxies.sqlite3')) as conn, conn:
        for n, proxy in enumerate(proxies):
            body = measurement(proxy, checked_at=now - (len(proxies) - n) / 1000, latency=100 + n % 50)
            workbench_support.store_result(conn, (body['profile_id'], proxy, json.dumps(body)))


@contextmanager
def session(home, note, ahead):
    home.mkdir(parents=True, exist_ok=True)
    with soak_week.desktop(home, ahead) as (cycle, _idle):
        last, virtual = float('-inf'), 0

        def step(_minute):
            nonlocal last, virtual
            if time.monotonic() - last < DESKTOP_S:
                return
            last = time.monotonic()
            virtual = cycle()
            note('desktop_ms', 1000 * (time.monotonic() - last))

        step.virtual = lambda: virtual
        yield step


def read_state(home):
    try:
        return json.loads((home / STATE).read_text('utf-8'))
    except FileNotFoundError:
        return dict(part=0, seconds=0, virtual=0)


def run(home, seconds, note):
    """All four for so many seconds. The first error of any of them ends the part."""
    before, stop, errors = read_state(home), threading.Event(), []
    began = time.monotonic()

    def repeat(step, pause):
        try:
            while not stop.is_set():
                step(int((before['seconds'] + time.monotonic() - began) // 60))
                stop.wait(pause)
        except Exception as exc:
            errors.append(exc)
            stop.set()
            raise

    def told(name, value):
        if errors:                      # A broken neighbour does not wait for the end of the part.
            raise errors[0]
        note(name, value)

    with ExitStack() as stack:
        # First the desktop: it exchanges the clock of its own modules before anything else is running.
        desktop = stack.enter_context(session(home / 'desktop', note, before['virtual']))
        steps = [(desktop, .5), (stack.enter_context(port_clients(home / 'port', note)), .5),
                 (stack.enter_context(page(home / 'page', note)), 1)]
        threads = [threading.Thread(target=repeat, args=row, name=f'soak-{n}', daemon=True) for n, row in enumerate(steps)]
        for thread in threads:
            thread.start()
        try:
            (home / 'api').mkdir(parents=True, exist_ok=True)
            soak_api.exercise(home / 'api', seconds, told)
        finally:
            stop.set()
            for thread in threads:
                thread.join(60)
        if errors:
            raise errors[0]
        if any(thread.is_alive() for thread in threads):
            raise RuntimeError('a workload does not end')
        after = dict(part=before['part'] + 1, seconds=before['seconds'] + seconds,
                     virtual=before['virtual'] + desktop.virtual() + soak_week.CYCLE_SECONDS)
    after['checks'] = soak_api.checks(home / 'api')
    (home / STATE).write_text(json.dumps(after), 'utf-8')
    return after
