"""Proxies: the ones the application finds and checks, and the person's own. They become nodes of the connection.

Finding is the ordinary quick check of the application: the same worker, sources, limits and rules. This module
starts it, reads its newest publication and lets the real core try the result. The owner of a stranger's proxy
sees which sites are opened and can read and change pages without HTTPS, so every step here takes a consent,
and nothing is searched again without a click.
"""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, contextmanager, suppress
from datetime import datetime
import json
import re
import selectors
import socket
import threading
import time

from .. import ai_services
from ..servicecatalog import build_targets
from .model import MAX_NAME, Node, UnblockError
from .service_jobs import action, blocking, job
from .service_tools import agreed, given


#: What the Quick start button of the application sets.
QUICK = dict(attempts=1, timeout=5, connect_timeout=2, workers=256, prefilter=1024, fail_fast=True, watch=0,
             min_anonymity='any', anonymity=dict(judge_url=''), speedtest=dict(url=''), protocol='all')
OPENED = [200, 201, 202, 203, 204, 206, 301, 302, 303, 307, 308]
KINDS = {'http': 'http', 'https': 'http', 'socks5': 'socks5', 'socks5h': 'socks5'}
FEW = 3
_LOOK, _FOLLOW = 5.0, 30.0


class Found:
    """The active publication of the proxy part, as the open-internet page needs it."""

    def __init__(self, service):
        self._service, self._pool, self._lock = service, None, threading.Lock()
        self._counts, self._read, self._reading = dict(fresh=0, usable=0, checked_at=None), 0.0, None
        self.finding = self.low = False
        self._followed, self._tried = 0.0, None

    def rows(self):
        """Working rows, the newest first, without what the rules and the quarantine of the proxy part hold back.

        Accounts are never in a publication; a row that claims one is left out all the same. Blocks.
        """
        from ..gateway_pool import Pool
        with self._lock:
            self._pool = self._pool or Pool(self._service.data)
            self._pool.refresh()
            status = self._pool.status or {}
            secure = any(str(target.get('url', '')).startswith('https://') for target in status.get('targets') or ())
            rows = [row for row in self._pool.rows if not row.get('access_id') and not row.get('credentials')]
            rows.sort(key=lambda row: (-(row.get('checked_at') or 0), row.get('latency_ms') or 1e9))
            # An HTTP proxy that was only tried with plain pages may refuse the tunnel that HTTPS needs.
            usable = [row for row in rows if (kind := KINDS.get(row['protocol'])) and (secure or kind == 'socks5')]
            self._counts = dict(fresh=len(rows), usable=len(usable), checked_at=_moment(status.get('generated_at')))
            self._read = time.monotonic()
            return rows, usable, self._pool.generation

    def view(self):
        """Counts for the page. An old answer is renewed in the background: a long list takes a moment to read."""
        service = self._service
        if not (service.data / 'exports').is_dir():
            self._counts = dict(fresh=0, usable=0, checked_at=None)
        elif time.monotonic() - self._read > _LOOK and (self._reading is None or self._reading.done()):
            self._read = time.monotonic()
            self._reading = service.loop.submit(self._quietly())
            with suppress(Exception):
                self._reading.result(.4)
        used = sum('found' in entry.groups for entry, _ in service.entries())
        return dict(self._counts, used=used, finding=self.finding, low=self.low and bool(used))

    def _left(self, mine):
        """How many found proxies have passed their check and have not failed since.

        A session names only a few nodes, and at its start hardly any of them has a result, so it cannot be asked alone.
        """
        service, needed = self._service, self._service.sites.wanted(self._service.connection.settings)
        failed = {ident for ident, row in service.connection.health().items() if row['code'] is not None}
        return sum(ident not in failed and entry.enabled and (
            service.sites.passed(entry.node) if needed else bool(entry.check and entry.check['ok']))
            for ident, entry in mine.items())

    async def _quietly(self):
        with suppress(Exception):
            await blocking(self.rows)

    async def tick(self):
        """Few of the found proxies are left: take newer ones from the last publication, or say that they run out."""
        service = self._service
        view, now = service.connection.view(), time.monotonic()
        current = view['current'] and view['current']['id']
        mine = {public['id']: entry for entry, public in service.entries() if 'found' in entry.groups}
        if view['phase'] not in ('connected', 'reconnecting') or not mine or now < self._followed:
            return
        self._followed = now + _FOLLOW
        if view['phase'] == 'connected' and current not in mine:
            return
        if self._left(mine) >= FEW:
            self.low = False
            return
        _, _, generation = await blocking(self.rows)
        if generation and generation != self._tried and generation != service.private.get('found'):
            self._tried = generation            # The person agreed to found proxies. A newer list is no other thing.
            with suppress(UnblockError):
                await take(service, None, 50)
                return
        if not self.low:
            self.low = True
            service.event('proxies_running_low')


def _moment(value):
    if type(value) in (int, float):
        return int(value)
    with suppress(TypeError, ValueError):
        return int(datetime.fromisoformat(value).timestamp())
    return None


def public_address(name):
    """A list from the internet must not point the core at this computer or its network."""
    from .public_nodes import public_host
    return public_host(name)


def _node(row):
    scheme, options = row['protocol'], {}
    if scheme == 'https':
        options = {'tls': True}                 # Its certificate is checked like any other.
    label = f'{row["country"]} · {row["host"]}' if row.get('country') else row['host']
    options.update(type=KINDS[scheme], server=row['host'], port=row['port'])
    return Node.build(options, label[:MAX_NAME], 'public')


def _nodes(rows):
    """Nodes of the rows, their countries and how many were left out for which reason."""
    nodes, countries, skipped = [], {}, {}
    for row in rows:
        code = None
        if row['protocol'] not in KINDS:
            code = 'socks4'
        elif not public_address(row['host']):
            code = 'local_server'
        if code is None:
            try:
                node = _node(row)
            except UnblockError as exc:
                code = exc.code
            else:
                nodes.append(node)
                if row.get('country'):
                    countries[node.key[:16]] = row['country']
        if code:
            skipped[code] = skipped.get(code, 0) + 1
    return nodes, countries, skipped


async def _test(service, nodes, job):
    """Results of the real core over HTTPS. The site has to prove itself with its certificate."""
    from . import controller
    url = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
    if job is not None:
        job.progress(0, len(nodes))
    return await blocking(controller.check, service.data, nodes, timeout=8.0,
                          on_result=None if job is None else lambda row: job.progress(job.done + 1),
                          cancelled=None if job is None else job.stopped, **url)


async def take(service, job, limit, tested=True):
    """Replace the group of found proxies by the newest working rows. Without `tested` somebody else tests them."""
    rows, usable, generation = await blocking(service.proxies.rows)
    nodes, countries, skipped = _nodes([row for row in rows if row['protocol'] not in KINDS] + usable[:limit])
    if not nodes:
        raise UnblockError('no_free_proxies')
    if not tested:
        await blocking(service.store.save_group, 'found', nodes)
        return service.private.set(countries=countries, found=generation)
    results = await _test(service, nodes, job)
    if job is not None and job.stopped():
        raise UnblockError('cancelled')
    good = [row.node for row in results if row.ok]
    good.sort(key=lambda node: next(row.delay for row in results if row.node is node))
    saved = await blocking(service.store.save_group, 'found', [*good, *(row.node for row in results if not row.ok)])
    service.private.set(countries=countries, found=generation)
    await blocking(service.remember, results)
    service.proxies.low = False
    service.connection.renew()
    return dict(added=saved, tested=len(nodes), working=len(good), skipped=skipped)


# Finding ----------------------------------------------------------------------

@contextmanager
def _application(service):
    """The proxy part of the application: the one that is open, or one just for this search in a terminal."""
    if service.application is not None:
        yield service.application
        return
    from .. import gui
    try:
        found = gui.App(service.data)
    except OSError:
        raise UnblockError('busy') from None
    try:
        yield found
    finally:
        found.close()


def _targets(site):
    """What a found proxy has to pass for this site. An AI service has its own questions in the service catalog."""
    preset = ai_services.service(site)
    if preset is not None:
        return build_targets([preset])
    return [dict(name=site, url=f'https://{site}/', statuses=OPENED, method='GET', headers={})]


def _begin(app, sites, country, want, seconds=180):
    from ..maintenance import exclusive_lock
    from . import controller
    if app.running():
        raise UnblockError('busy')
    try:
        with exclusive_lock(app.data / 'workbench.lock'):
            pass                                # A plan or a terminal may be checking in this folder.
    except RuntimeError:
        raise UnblockError('busy') from None
    settings = app.settings()
    targets = [target for site in sites for target in _targets(site)] or [
        dict(name='HTTPS', url=controller.TEST_URL, statuses=[204], method='GET', headers={})]
    settings.update(QUICK, targets=targets, countries=country or '', want=want, top=0,
                    source_timeout=min(15, settings['source_timeout']))
    try:
        # The core speaks no SOCKS4. Such a proxy would only use up the goal, also with a result from before.
        return app.start(dict(action='run', settings=settings, quick_start=True, quick_deadline=seconds,
                              quick_no_socks4=True))['id']
    except ValueError:
        raise UnblockError('busy' if app.running() else 'no_sources') from None


async def search(service, sites, country, want, stopped, progress=lambda done, total: None, seconds=180):
    """Run the quick search to its end and return how many proxies can be used. Ends early when `stopped()`.

    After `seconds` it publishes what it has found by then.
    """
    from ..gui_documents import read_json

    def work():
        with _application(service) as app:
            ident, asked = _begin(app, sites, country, want, seconds), False
            progress(0, 0)
            going = True
            while going:
                going = app.running()           # Asked before the numbers are read, so the last ones are seen too.
                if stopped() and not asked:
                    app.stop()
                    asked = True
                found = read_json(app.progress_path, {})
                checked = found.get('checked') or 0
                if checked:                     # Until then the lists are still being read.
                    progress(checked, max(checked, found.get('candidates') or 0))
                time.sleep(.25 if going else 0)
            done = app.job if app.job.get('id') == ident else {}
            return done.get('exit_code')
    service.proxies.finding = True
    try:
        code = await blocking(work)
    finally:
        service.proxies.finding = False
    if code:
        raise UnblockError('check_failed')
    _, usable, _ = await blocking(service.proxies.rows)
    if not usable:
        raise UnblockError('no_free_proxies')
    return len(usable)


@job('proxies.find', key='proxies', consent=(bool, False), site=(str, None), country=(str, None), want=(int, 20))
async def proxies_find(service, job, consent, site, country, want):
    """The quick search and check of the application, against the very sites the person needs."""
    agreed(consent)
    if not 1 <= want <= 200 or country is not None and not re.fullmatch('[A-Za-z]{2}', country):
        raise UnblockError('invalid_request')
    sites = service.sites.clean([site]) if site else service.options()['must_open']
    return dict(found=await search(service, sites, country and country.upper(), want, job.stopped, job.progress))


# Using ------------------------------------------------------------------------

@job('proxies.use', key='proxies', consent=(bool, False), source=(str, 'found'), ids=(list, None), limit=(int, 50))
async def proxies_use(service, job, consent, source, ids, limit):
    """Found proxies, or the chosen rows of "My proxies" with their saved logins, as nodes of the connection."""
    agreed(consent)
    if source not in ('found', 'own') or not 1 <= limit <= 500 or (source == 'own') != bool(ids):
        raise UnblockError('invalid_request')
    if source == 'found':
        return await take(service, job, limit)
    nodes = await blocking(_own_nodes, service, ids)
    results = await _test(service, nodes, job)
    if job.stopped():
        raise UnblockError('cancelled')
    results.sort(key=lambda row: not row.ok)
    saved = await blocking(service.store.save_group, 'own', [row.node for row in results])
    await blocking(service.remember, results)
    service.connection.renew()
    return dict(added=saved, tested=len(nodes), working=sum(row.ok for row in results), skipped={})


@action('proxies.clear', source=(str, 'found'))
def proxies_clear(service, source):
    if source not in ('found', 'own'):
        raise UnblockError('invalid_request')
    service.store.save_group(source, [])
    if source == 'found':
        service.private.set(countries=None, found=None)
        service.proxies.low = False
    service.connection.renew()


@contextmanager
def _desk(service):
    from ..personal import PersonalDesk, PersonalError
    desk = getattr(service.application, 'personal', None)
    mine = PersonalDesk(service.data) if desk is None else None
    try:
        yield desk or mine
    except PersonalError as exc:
        code = getattr(exc, 'code', None) or str(exc)
        raise UnblockError({'vault_unavailable': 'vault_locked', 'invalid_selection': 'unknown_node'}.get(
            code, 'own_proxies_unavailable')) from None
    finally:
        if mine is not None:
            mine.close()


@job('proxies.own', wait=True)
async def proxies_own(service, job):
    """The rows of "My proxies" to choose from: no logins and no passwords."""
    def read():
        with _desk(service) as desk:
            return [dict(id=row['id'], proxy=row['proxy'], login=bool(row['auth']), status=row['status'])
                    for row in desk.listing()['items'] if row['status'] not in ('expired', 'delete_pending')]
    return dict(rows=await blocking(read))


def _own_nodes(service, ids):
    with _desk(service) as desk:
        reply = desk.handle('export', dict(ids=list(dict.fromkeys(ids)), format='clash', include_credentials=True,
                                           confirm=True))
    nodes = []
    for row in json.loads(reply['content'])['proxies']:
        name = row.pop('name')
        with suppress(UnblockError):
            nodes.append(Node.build(row, f'{row["server"]}'[:MAX_NAME] or name, 'personal'))
    if not nodes:
        raise UnblockError('no_free_proxies')
    return nodes


# Plain addresses --------------------------------------------------------------

def plain_node(row, kind):
    """A pasted `host:port` with its login as a node. `kind` is `socks5`, `http` or `https`."""
    options = given(dict(username=row.username, password=row.password, tls=True if kind == 'https' else None))
    label = f'[{row.host}]' if ':' in row.host else row.host
    return Node.build(dict(type='http' if kind == 'https' else kind, server=row.host, port=row.port, **options),
                      f'{label}:{row.port}'[:MAX_NAME], 'personal')


def kind_of(row, timeout=5.0):
    """Ask the proxy itself: a SOCKS5 greeting and an HTTP one at once. No login is sent. Returns None if unclear.

    Most HTTP proxies wait for the rest of a greeting they do not know, so asking in turn costs all of `timeout`.
    """
    connect = b'CONNECT www.gstatic.com:443 HTTP/1.1\r\nHost: www.gstatic.com:443\r\n\r\n'
    with selectors.DefaultSelector() as waiting, ExitStack() as opened:
        for kind, greeting, answer in (('socks5', b'\5\2\0\2', b'\5'), ('http', connect, b'HTTP/')):
            try:
                sock = opened.enter_context(socket.create_connection((row.host, row.port), timeout))
            except OSError:
                if not waiting.get_map():
                    raise UnblockError('proxy_silent') from None    # Nobody is there.
                continue                        # Only one connection at a time is allowed.
            sock.settimeout(timeout)
            with suppress(OSError):             # Hung up at once: reading tells it again below.
                sock.sendall(greeting)
            waiting.register(sock, selectors.EVENT_READ, (kind, answer))
        end = time.monotonic() + timeout
        while waiting.get_map() and (left := end - time.monotonic()) > 0:
            for key, _ in waiting.select(left):
                kind, answer = key.data
                waiting.unregister(key.fileobj)
                with suppress(OSError):
                    if key.fileobj.recv(5).startswith(answer):
                        return kind
    return None


async def detect(service, job, rows):
    """Find the kind of pasted proxies and save them. What stays unclear is for the person to say."""
    gate, nodes, unknown = asyncio.Semaphore(16), [], []
    job.progress(0, len(rows))

    async def one(row):
        async with gate:
            try:
                kind = await blocking(kind_of, row)
                if kind is None:
                    unknown.append(dict(line=row.line, code='proxy_kind_needed', **given(dict(last=row.last))))
                else:
                    nodes.append((row.line, plain_node(row, kind)))
            except UnblockError as exc:
                unknown.append(dict(line=row.line, code=exc.code))
            job.progress(job.done + 1)
    await asyncio.gather(*map(one, rows))
    nodes = [node for _, node in sorted(nodes, key=lambda item: item[0])]
    ids = await blocking(service.save_nodes, nodes) if nodes else []
    service.connection.renew()
    return dict(added=len(ids), unknown=sorted(unknown, key=lambda item: item['line']))
