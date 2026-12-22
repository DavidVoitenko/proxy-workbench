"""Proxies: the ones the application finds and checks, and the person's own. They become nodes of the connection.

Finding is the ordinary quick check of the application: the same worker, sources, limits and rules. This module
starts it, reads its newest publication and lets the real core try the result. The owner of a stranger's proxy
sees which sites are opened and can read and change pages without HTTPS, so every step here takes a consent,
and nothing is searched again without a click.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import datetime
import json
import re
import threading
import time

from .model import MAX_NAME, Node, UnblockError
from .proxy_lines import Unreadable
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


def _useful(sources):
    """The lists without those of SOCKS4: the core cannot use it, and twenty of them would end the search."""
    return [spec for spec in sources if not re.match(r'socks4a?\s', spec)
            and not re.search(r'(?:protocol=|/)socks4a?(?:[&./_]|$)', spec)] or sources


def _begin(app, sites, country, want, seconds=180, kind='all'):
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
    targets = [dict(name=site, url=f'https://{site}/', statuses=OPENED) for site in sites] or [
        dict(name='HTTPS', url=controller.TEST_URL, statuses=[204])]
    targets = [dict(target, method='GET', headers={}) for target in targets]
    settings.update(QUICK, targets=targets, countries=country or '', want=want, top=want, protocol=kind,
                    sources=_useful(settings['sources']),
                    source_timeout=min(15, settings['source_timeout']))
    try:
        return app.start(dict(action='run', settings=settings, quick_start=True, quick_deadline=seconds))['id']
    except ValueError:
        raise UnblockError('busy' if app.running() else 'no_sources') from None


async def search(service, sites, country, want, stopped, progress=lambda done, total: None, seconds=180):
    """Run the quick search to its end and return how many proxies can be used. Ends early when `stopped()`.

    After `seconds` it publishes what it has found by then.
    """
    from ..gui_documents import read_json

    def work(kind='all'):
        with _application(service) as app:
            ident, asked = _begin(app, sites, country, want, seconds, kind), False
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
        code, usable = await blocking(work), []
        if not code:
            rows, usable, _ = await blocking(service.proxies.rows)
            if len(usable) < min(want, FEW) and len(rows) > len(usable) and not stopped():
                code = await blocking(work, 'http')     # Mixed lists gave SOCKS4 instead of what was needed.
                _, usable, _ = await blocking(service.proxies.rows)
    finally:
        service.proxies.finding = False
    if code:
        raise UnblockError('check_failed')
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
    results = await explain(service, await _test(service, nodes, job), job.stopped)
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
    """A pasted proxy as a node. `kind` is `socks5`, `http` or `https`."""
    options = given(dict(username=row.username, password=row.password, tls=True if kind == 'https' else None))
    if kind != 'socks5' and row.username and not row.password:
        # The core leaves a login without a password out, but sellers with one long key use exactly that.
        token = base64.b64encode(f'{row.username}:'.encode()).decode()
        options['headers'] = {'Proxy-Authorization': f'Basic {token}'}
    label = f'[{row.host}]' if ':' in row.host else row.host
    label = f'{row.country} · {label}:{row.port}' if row.country else f'{label}:{row.port}'
    return Node.build(dict(type='http' if kind == 'https' else kind, server=row.host, port=row.port, **options),
                      label[:MAX_NAME], 'personal')


def _found_out(row):
    """The node of one pasted proxy, asked from the proxy itself. Blocks. Raises the reason a person can fix."""
    from .proxy_check import kind_of
    if row.kind not in (None, 'https'):
        return plain_node(row, row.kind)
    try:
        kind = kind_of(row, likely=row.kind)
    except UnblockError:
        if row.other is None:
            if row.kind:                        # The line says what it is, so it is saved for a better day.
                return plain_node(row, row.kind)
            raise
        kind = None
    if kind == 'socks4':
        raise Unreadable('socks4_unsupported')
    if kind:
        return plain_node(row, kind)
    if row.other is not None:                   # "john.doe:8080" was the address and not the login.
        return _found_out(row.other)
    raise UnblockError('proxy_kind_needed')


def promised(service, rows):
    """Remember the country that the seller named, to compare it with the real one."""
    found = {node.key[:16]: row.country for row, node in rows if row.country}
    if found:
        service.private.merge('promised', **found)


async def detect(service, job, rows):
    """Find the kind of pasted proxies and save them. What stays unclear is for the person to say."""
    gate, nodes, unknown = asyncio.Semaphore(16), [], []
    job.progress(0, len(rows))

    async def one(row):
        async with gate:
            if job.stopped():
                return
            try:
                nodes.append((row, await blocking(_found_out, row)))
            except UnblockError as exc:
                unknown.append(dict(line=row.line, code=exc.code))
            job.progress(job.done + 1)
    await asyncio.gather(*map(one, rows))
    if job.stopped():
        raise UnblockError('cancelled')
    nodes.sort(key=lambda item: item[0].line)
    ids = await blocking(service.save_nodes, [node for _, node in nodes]) if nodes else []
    await blocking(promised, service, nodes)
    service.connection.renew()
    return dict(added=len(set(ids)), ids=list(dict.fromkeys(ids)), unknown=sorted(unknown, key=lambda item: item['line']))


# Why a proxy does not work ----------------------------------------------------

async def _examine(service, nodes, progress=lambda: None, stopped=lambda: False):
    """`proxy_check.examine` for many nodes, a few at a time, so a seller with a limit is not flooded."""
    from . import proxy_check
    gate, found = asyncio.Semaphore(8), {}

    async def one(node):
        async with gate:
            if not stopped():
                found[node.key] = await blocking(proxy_check.examine, node)
                progress()
    await asyncio.gather(*map(one, nodes))
    return found


async def explain(service, results, stopped=lambda: False, most=30):
    """Results of the core with the exact reason for the first own proxies that failed. Others stay as they are.

    The reasons say what to ask the seller for. Nobody sells a stranger's proxy, so it is simply not used.
    """
    tools = {tool.node.key for tool in list(service.tools.values()) if tool.node}
    failed = [row.node for row in results if row.code not in (None, 'not_checked', 'invalid') and row.node.source == 'personal'
              and row.node.kind in ('http', 'socks5') and row.node.key not in tools][:most]
    found = await _examine(service, failed, stopped=stopped)
    return [replace(row, code=found[row.node.key].code) if row.node.key in found and found[row.node.key].code else row
            for row in results]


@job('proxies.check', ids=(list, None))
async def proxies_check(service, job, ids):
    """Ask own proxies one by one: do they work, why not, and which country do sites see? Without ids, all of them.

    `mine` is the address of this computer, only when a proxy refuses it: the seller has to know that address.
    """
    nodes = [service.find(ident) for ident in ids] if ids else [
        entry.node for entry, _ in service.entries() if entry.enabled and entry.node.source == 'personal']
    nodes = [node for node in nodes if node.kind in ('http', 'socks5')]
    if not nodes:
        raise UnblockError('no_nodes')
    job.progress(0, len(nodes))
    found = await _examine(service, nodes, lambda: job.progress(job.done + 1), job.stopped)
    if job.stopped():
        raise UnblockError('cancelled')
    wanted, rows, mine = service.private.get('promised', {}), [], None
    for node in nodes:
        report, ident = found[node.key], node.key[:16]
        rows.append(dict(id=ident, name=node.name, port=node.port, ok=report.code is None, code=report.code, latency_ms=report.ms,
                         kind=report.kind, address=report.address, country=report.country, promised=wanted.get(ident),
                         other_country=bool(report.country and wanted.get(ident) and report.country != wanted[ident])))
    if any(row['code'] in ('proxy_address_refused', 'proxy_closed') for row in rows):
        from .service_auto import exit_address
        mine = await exit_address()
    await blocking(service.remember, [dict(id=row['id'], delay=row['latency_ms'], code=row['code']) for row in rows])
    return dict(rows=rows, working=sum(row['ok'] for row in rows), mine=mine)


@action('proxies.addresses', source=(str, 'found'), with_logins=(bool, False))
def proxies_addresses(service, source, with_logins):
    """Addresses to paste into another program, the working ones first and without the ones that have failed.

    A proxy with a login is left out unless the person asks for the logins: without them it would not work there.
    """
    from .proxy_check import address
    if source not in ('found', 'own') or with_logins and source != 'own':
        raise UnblockError('invalid_request')
    wanted = 'personal' if source == 'own' else 'public'
    rows = [entry for entry, _ in service.entries() if entry.enabled and entry.node.source == wanted
            and entry.node.kind in ('http', 'socks5') and not (entry.check and not entry.check['ok'])]
    rows.sort(key=lambda entry: entry.check is None)
    secret = [entry for entry in rows if entry.node.options.get('username')]
    shown = rows if with_logins else [entry for entry in rows if entry not in secret]
    return dict(addresses=[address(entry.node).replace('socks5h:', 'socks5:', 1) for entry in shown],
                with_login=0 if with_logins else len(secret))


#: What to tell a person: the reason and what to do about it.
TEXT = {
    'proxy_silent': ('Прокси не отвечает. Проверьте адрес и порт; возможно, срок закончился.',
                     'The proxy does not answer. Check the address and the port; it may have expired.'),
    'proxy_closed': ('Прокси сразу обрывает связь. Обычно закончился срок или ваш адрес не добавлен у продавца.',
                     'The proxy hangs up at once. Usually it has expired, or your address is not on the seller\'s list.'),
    'proxy_login_needed': ('Прокси просит логин и пароль. Вставьте строку вместе с ними.',
                           'The proxy asks for a login and a password. Paste the line together with them.'),
    'proxy_login_wrong': ('Прокси не принял логин или пароль. Скопируйте их у продавца заново.',
                          'The proxy did not accept the login or the password. Copy them from the seller again.'),
    'proxy_address_refused': ('Прокси не пускает этот компьютер. Добавьте свой адрес в кабинете продавца.',
                              'The proxy does not let this computer in. Add your address in the account of the seller.'),
    'proxy_paid_out': ('Срок или трафик прокси закончились. Продлите у продавца.',
                       'The term or the traffic of the proxy is used up. Renew it with the seller.'),
    'proxy_busy': ('Слишком много соединений сразу. Подождите или закройте другие программы с этим прокси.',
                   'Too many connections at once. Wait, or close other programs that use this proxy.'),
    'proxy_no_https': ('Прокси открывает только страницы без HTTPS. Для сайтов он не подходит.',
                       'The proxy opens only pages without HTTPS. It is no use for today\'s sites.'),
    'proxy_forbids': ('Прокси запрещает открывать этот сайт.', 'The proxy forbids this site.'),
    'proxy_no_way': ('Прокси отвечает, но сам не выходит в интернет. Возьмите другой.',
                     'The proxy answers but has no way to the internet itself. Take another one.'),
    'proxy_other_kind': ('Прокси другого вида, чем указано. Удалите его и вставьте строку без http:// или socks5://.',
                         'The proxy is of another kind than written. Delete it and paste the line without http:// or socks5://.'),
    'proxy_certificate': ('Сертификат самого прокси не подходит. Спросите у продавца адрес без шифрования.',
                          'The certificate of the proxy itself is wrong. Ask the seller for an address without encryption.'),
    'proxy_kind_needed': ('Непонятно, какой это прокси. Повторите с --kind socks5 или --kind http.',
                          'It is unclear what kind of proxy this is. Repeat with --kind socks5 or --kind http.'),
    'socks4_unsupported': ('Это SOCKS4, он здесь не работает. Попросите у продавца SOCKS5 или HTTP.',
                           'This is SOCKS4, it does not work here. Ask the seller for SOCKS5 or HTTP.'),
    'telegram_proxy': ('Это прокси только для Telegram. Откройте ссылку в самом Telegram.',
                       'This is a proxy only for Telegram. Open the link in Telegram itself.'),
    'ipv6_brackets': ('Адрес IPv6 возьмите в скобки: [2001:db8::1]:1080.',
                      'Put the IPv6 address in brackets: [2001:db8::1]:1080.'),
    'no_own_proxies': ('Своих прокси пока нет. Добавить: unblock add', 'There are no proxies of your own yet. Add them: unblock add'),
    'no_proxies_there': ('Рабочих прокси этой страны сейчас не нашлось. Попробуйте без --country.',
                         'No working proxies of this country were found now. Try without --country.'),
    'invalid_minutes': ('Для --change-every укажите минуты от 0.05 до 1440, без --node и --chain.',
                        'Give --change-every minutes from 0.05 to 1440, without --node and --chain.'),
    'chain_unknown_node': ('В --chain есть id, которого нет в списке. Посмотрите id: unblock list',
                           '--chain has an id that is not in the list. See the ids: unblock list'),
    'chain_too_short': ('Для --chain нужны хотя бы два id через запятую.', '--chain needs at least two ids with a comma between them.'),
    'chain_repeats': ('Один сервер стоит в --chain дважды.', 'One server is in --chain twice.'),
    'chain_local_not_first': ('Сервер на этом компьютере может быть только первым.', 'A server on this computer can only be the first.'),
    'chain_needs_udp': ('Этому ключу нужен UDP, а сервер перед ним его не передаёт. Поставьте ключ первым.',
                        'This key needs UDP, and the server before it does not carry it. Put the key first.'),
    'other_country': ('Страна не та, что указана', 'The country is not the promised one'),
}
