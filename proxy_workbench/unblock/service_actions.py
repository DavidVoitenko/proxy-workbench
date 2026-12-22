"""Every action of `POST /api/unblock` and of the command line, with the fields it accepts.

A plain action answers at once. A job runs on the loop of the service and the
answer is its id. A few jobs keep the answer in the reply, because it is private
or because the page needs it to go on: these hold the request, are visible and
can be cancelled in the list of jobs. With `"async": true` they return the id as
well, and `answer` gives the private part once.

Imports are written inside the functions: a module loads when it is first used,
and a packaged application still finds every name.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
import secrets
import threading
import time

from .model import MAX_NAME, UnblockError
from .service_jobs import action, answer, blocking, code_of, job


EXTERNAL_IP = 'https://api64.ipify.org'


def _agreed(value, code='consent_required'):
    if value is not True:
        raise UnblockError(code)


# State, keys and subscriptions ------------------------------------------------

@action('state')
def state(service):
    return service.state()


@action('add', local=True, text=str)
def add(service, text):
    from . import formats       # noqa: F401  (`public_nodes` loads it by name, which a packager does not see)
    found = service.store.add_text(text)
    repeated = [item for item in found.skipped if item.code == 'duplicate']
    service.connection.renew()
    return dict(added=found.added, duplicates=found.known + len(repeated), subscriptions=list(found.subscriptions),
                skipped=[dict(line=item.line, code=item.code) for item in found.skipped if item not in repeated])


async def _refresh(service, only):
    rows = await service.store.refresh(service.fetch(), only=only)
    if any(row.added or row.removed for row in rows):
        service.connection.renew()
    return rows


@job('subscribe', url=str)
async def subscribe(service, job, url):
    ident = await blocking(service.store.add_subscription, url)
    row, = await _refresh(service, [ident])
    if row.state == 'failed':
        raise UnblockError(row.code)
    return dict(id=ident, added=row.added, total=row.total)


@job('refresh', id=(str, None))
async def refresh(service, job, id):
    rows = await _refresh(service, None if id is None else [id])
    failed = [dict(id=row.id, code=row.code) for row in rows if row.state == 'failed']
    if failed and len(failed) == len(rows):
        raise UnblockError(failed[0]['code'])
    return dict(updated=len(rows) - len(failed), failed=failed, added=sum(row.added for row in rows),
                removed=sum(row.removed for row in rows))


@action('remove', ids=(list, None), subscription=(str, None))
def remove(service, ids, subscription):
    if (ids is None) == (subscription is None):
        raise UnblockError('invalid_request')
    count = service.store.remove(*([subscription] if ids is None else ids))
    kept = {public['id'] for _, public in service.entries()}
    names = {ident: name for ident, name in service.private.get('names', {}).items() if ident in kept}
    service.private.set(names=names)
    service.connection.renew()
    return dict(removed=count)


@action('enable', ids=list, enabled=bool)
def enable(service, ids, enabled):
    service.store.enable(*ids, enabled=enabled)
    service.connection.renew()


@action('rename', id=str, name=str)
def rename(service, id, name):
    service.find(id)
    label = ' '.join(''.join(c if c.isprintable() else ' ' for c in name).split())[:MAX_NAME]
    if not label:
        raise UnblockError('invalid_name')
    service.private.set(names={**service.private.get('names', {}), id: label})
    service.connection.renew()


@job('test', ids=(list, None))
async def test(service, job, ids):
    """Measure nodes with temporary cores. The results reach the list while the job runs."""
    from . import controller
    nodes = service.usable(True) if ids is None else [service.find(ident) for ident in ids]
    if not nodes:
        raise UnblockError('no_nodes')
    job.progress(0, len(nodes))
    lock, fresh = threading.Lock(), []

    def found(row):
        with lock:
            fresh.append(row)
        job.progress(job.done + 1)

    def flush():
        with lock:
            rows, fresh[:] = list(fresh), []
        service.remember(rows)

    options = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
    task = asyncio.ensure_future(blocking(controller.check, service.data, nodes, on_result=found,
                                          cancelled=job.stopped, **options))
    try:
        while not (await asyncio.wait({task}, timeout=1))[0]:
            await blocking(flush)
        rows = task.result()
    finally:
        task.cancel()
        await blocking(flush)
    return dict(ok=sum(row.ok for row in rows), failed=sum(not row.ok for row in rows))


# The connection ---------------------------------------------------------------

@job('core.install', confirm=(bool, False), archive=(str, None))
async def core_install(service, job, confirm, archive):
    """Download the pinned core, or take it from a file. Nothing is installed after a cancellation."""
    from .. import vpn_distribution
    _agreed(confirm, 'confirm_required')

    def guard(pin):
        if job.stopped():
            raise UnblockError('cancelled')

    source = dict(archive=Path(archive).expanduser()) if archive else dict(download=True)
    result = await blocking(vpn_distribution.install, service.data, guard=guard, **source)
    if not result['ok']:
        raise UnblockError(result['code'])
    return dict(version=result['version'])


_SETTINGS = dict(mode=(str, None), strategy=(str, None), domains=(list, None), direct_domains=(list, None),
                 chain=(list, None), system_proxy=(bool, None), kill_switch=(bool, None), allow_public=(bool, None),
                 use_desync=(bool, None))


def _given(changes):
    return {name: value for name, value in changes.items() if value is not None}


@action('start', remember=(bool, True), **_SETTINGS)
def start(service, remember, **changes):
    """Connect, or replace the settings of a running connection.

    With `"remember": false` the values are for this time only, and the settings of the
    computer change only by an explicit `system_proxy` or by a choice saved earlier.
    """
    changes = _given(changes)
    if not remember and 'system_proxy' not in {**service.private.get('options', {}), **changes}:
        changes['system_proxy'] = False
    service.connection.start({**service.options(), **changes}, changes if remember else None)


@action('save_options', **_SETTINGS)
def save_options(service, **changes):
    service.save_options(_given(changes))


@action('stop')
def stop(service):
    if service.loop.soon(_stopped(service)) is None:
        return dict(stopping=True)


async def _stopped(service):
    await service.connection.stop()
    return True


@action('select', id=str)
def select(service, id):
    if id != 'auto':
        service.find(id)
        if service.connection.health().get(id, {}).get('code') == 'invalid':
            raise UnblockError('invalid_node')      # The core refused this key. The earlier choice stays.
    service.connection.select(None if id == 'auto' else id)


@action('cancel', job=str)
def cancel(service, job):
    service.jobs.cancel(job)


@action('answer', job=str)
def job_answer(service, job):
    """The private part of a job that was started with `"async": true`: a confirmation, an invitation, a password."""
    return answer(service.jobs.get(job))


@job('recover', keep=(bool, False))
async def recover(service, job, keep):
    """Give the system settings back, when the automatic attempt did not manage.

    Settings that somebody else has changed stay as they are, and the next start works again.
    If our own address is still in use there, that takes `keep`: the person sees to it.
    """
    try:
        return dict(state=await service.give_back(confirmed=True, keep=keep))
    finally:
        await service.close_ports()


# Why a site does not open -----------------------------------------------------

@job('diagnose', host=str, country=(str, None))
async def diagnose(service, job, host, country):
    """`country` is a two-letter code. Without it only the Russian list of approved sites is tried."""
    from . import diagnose as module
    report = await module.diagnose(host, country=country)
    service.finding = time.monotonic(), report
    server = service.private.get('server')
    advice = module.advise(report, has_nodes=bool(service.usable(True)), has_own_server=bool(server),
                           has_domain=bool(server and server.get('domain')))
    return dict(report.public(), advice=[item.public() for item in advice])


@job('whitelist.check', country=(str, None))
async def whitelist_check(service, job, country):
    from . import diagnose as module
    report = await module.whitelist(country=country)
    if report.active is None:
        # Nothing answered at all, or too little to say either way. "No list here" would be a guess, and so
        # would "offline" in a country whose approved sites are not known: nobody has asked them.
        unclear = report.names or report.addresses or not module.approved(country)
        raise UnblockError('whitelist_unclear' if unclear else 'offline')
    service.finding = time.monotonic(), report
    return report.public()


# Without a server -------------------------------------------------------------

def _strategy(value):
    from .desync import DEFAULTS, Strategy
    if type(value) is str:
        found = next((item for item in DEFAULTS if item.name == value), None)
        if found is None:
            raise UnblockError('invalid_strategy')
        return found
    return Strategy.from_dict(value)


@job('desync.find', host=str)
async def desync_find(service, job, host):
    from . import desync
    result = await desync.find(host)
    if result.strategy is not None:
        from .field_report import Attempt, desync_method
        service.private.set(desync=result.strategy.to_dict())
        if (method := desync_method(result.strategy)) is not None:
            service.attempts.append(Attempt(method, True, target=host))
    return dict(code=result.code, strategy=result.strategy and result.strategy.name, trials=[dict(
        strategy=trial.strategy and trial.strategy.name, ok=trial.ok, code=trial.code, ms=trial.ms)
        for trial in result.trials])


@action('desync.start', strategy=(str, None))
def desync_start(service, strategy):
    from . import desync
    chosen = _strategy(strategy) if strategy else service.strategy()

    async def run():
        running = service.tools.get('desync')
        if running is not None:
            running.proxy.use(chosen)
            return running.proxy.port
        proxy = desync.Proxy(chosen)
        port = await proxy.start()
        tool = _tool(lambda: dict(port=proxy.port, strategy=proxy.state()['strategy'].get('name')), proxy.close)
        tool.proxy = proxy
        await service.hold('desync', tool)
        _telegram_way(service)
        return port
    port = service.loop.run(run())
    service.private.set(desync=chosen.to_dict())
    return dict(port=port, strategy=chosen.name)


def _tool(view, close, **options):
    from .service import Tool
    return Tool(view, close, **options)


def _stopper(tool, name=None):
    @action(name or f'{tool}.stop')
    def stop_tool(service):
        service.loop.soon(service.drop(tool), 5)
    return stop_tool


@action('desync.stop')
def desync_stop(service):
    async def run():
        await service.drop('desync')
        _telegram_way(service)
        return True
    service.loop.soon(run(), 5)


def _bypass(service):
    """The port of a running DPI bypass, started by itself or together with the connection."""
    tool, helper = service.tools.get('desync'), service.connection._helper
    return tool.proxy.port if tool is not None else helper[1] if helper is not None else None


def _telegram_way(service):
    """Send the web entry of Telegram through the bypass while one runs. Asked again for each connection."""
    from . import telegram_ws

    async def connect(host, port):
        bypass = _bypass(service)
        way = telegram_ws.through_socks(f'socks5://127.0.0.1:{bypass}') if bypass else telegram_ws._open
        return await way(host, port)

    running = service.tools.get('telegram')
    if running is not None:
        running.bypass = _bypass(service)
        running.proxy.connect = connect         # The routes that failed on the other way are tried again.
    return connect


def _telegram_follow(service):
    """Once a second: the bypass of the connection starts and ends without an action of its own."""
    running = service.tools.get('telegram')
    if running is not None and running.bypass != _bypass(service):
        async def renew():
            _telegram_way(service)
        service.loop.run(renew())


@action('telegram.start')
def telegram_start(service):
    """The reply holds the link with the proxy secret, because the person asked for it."""
    from . import telegram_ws

    async def run():
        running = service.tools.get('telegram')
        if running is None:
            view = service.connection.view()
            upstream = f'socks5://127.0.0.1:{view["port"]}' if view['phase'] == 'connected' else None
            proxy = telegram_ws.TelegramProxy(service.folder, connect=_telegram_way(service), upstream=upstream)
            await proxy.start()
            running = _tool(lambda: dict(port=proxy.port), proxy.close, refresh=lambda: _telegram_follow(service))
            running.proxy, running.bypass = proxy, _bypass(service)
            await service.hold('telegram', running)
        return dict(link=running.proxy.link(), socks_link=running.proxy.socks_link(), port=running.proxy.port)
    return service.loop.run(run())


_stopper('telegram')


@action('public.risks')
def public_risks(service):
    from . import public_nodes
    return dict(risks=public_nodes.warning(), sources=[item.public() for item in public_nodes.catalog()])


@job('public.collect', consent=(bool, False), restore=(bool, False))
async def public_collect(service, job, consent, restore):
    """Servers the person removed stay away, and `removed` tells how many. `restore` brings them back."""
    from . import public_nodes
    _agreed(consent)
    away = frozenset() if restore else await blocking(service.store.unwanted)
    found = await public_nodes.collect(service.fetch(), consent=True, exclude=away)
    # A list that did not answer today must not take away its servers from yesterday.
    saved = await blocking(service.store.save_public, found.nodes, replace=found.complete, restore=restore)
    removed = found.removed + await blocking(service.store.removed, found.nodes)    # Also during the download.
    service.connection.renew()
    return dict(found.public(), nodes=saved, removed=removed)


@action('tor.start', country=(str, None), bridges=(str, None), path=(str, None))
def tor_start(service, country, bridges, path):
    """Start the installed Tor. The progress is in the state, and the ready client joins the list of nodes."""
    from . import tor, tor_bridges
    if 'tor' in service.tools:
        raise UnblockError('already_running')
    if bridges == 'saved':
        bridges = '\n'.join(service.private.get('bridges', ()))
    lines = tor_bridges.parse_many(bridges) if bridges and bridges.strip() else ()
    places = [path] if path else tor.find()
    if not places:
        raise UnblockError('tor_missing')
    holder = dict(client=None, view=dict(progress=0, status='starting'))

    def refresh():
        if holder['client'] is not None:
            found = holder['client'].state()
            holder['view'] = {key: found[key] for key in ('status', 'progress', 'reason', 'warnings', 'version')}

    async def close():
        task.cancel()
        if holder['client'] is not None:
            await blocking(holder['client'].stop)

    async def run():
        try:
            installation = await blocking(tor.connect, places[0])
            client = holder['client'] = tor.Tor(installation, service.folder / 'tor', lines,
                                                [country.lower()] if country else ())
            await blocking(client.start)
            await blocking(client.wait_ready)
            await blocking(refresh)
            tool.node = client.to_node()
            service.event('tor_ready')
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            code, reason = code_of(exc, 'tor.start')
            service.event(code if code.startswith('tor') else 'tor_failed', reason=reason or code)
            if service.tools.get('tor') is tool:
                del service.tools['tor']
            if holder['client'] is not None:
                await blocking(holder['client'].stop)

    async def begin():
        nonlocal task
        await service.hold('tor', tool)
        task = asyncio.ensure_future(run())

    task, tool = None, _tool(lambda: holder['view'], close, refresh=refresh)
    tool.holder = holder
    service.loop.run(begin())


_stopper('tor')


@job('tor.identity')
async def tor_identity(service, job):
    """Other circuits, usually with another exit address."""
    tool = service.tools.get('tor')
    if tool is None or tool.node is None:
        raise UnblockError('tor_not_running')
    await blocking(tool.holder['client'].new_identity, wait=True)


@job('tor.bridges', country=(str, None))
async def tor_bridges_find(service, job, country):
    """Ask the Tor Project for bridges. They stay private and are used by `tor.start` with `"bridges": "saved"`."""
    from . import tor_bridges
    view = service.connection.view()
    proxy = f'http://127.0.0.1:{view["port"]}' if view['phase'] == 'connected' else None
    advice = await blocking(tor_bridges.recommend, tor_bridges.fetcher(proxy), country)
    if not advice.bridges:
        raise UnblockError('no_bridges')
    service.private.set(bridges=[bridge.line for bridge in advice.bridges])
    return dict(count=len(advice.bridges), transports=sorted({bridge.transport for bridge in advice.bridges}))


@job('warp.register', accept_terms=(bool, False))
async def warp_register(service, job, accept_terms):
    from functools import partial
    from . import warp
    _agreed(accept_terms, 'terms_required')
    path, view = service.folder / 'warp.json', service.connection.view()
    account = await blocking(warp.load, path)
    if account is None:
        proxy = f'http://127.0.0.1:{view["port"]}' if view['phase'] == 'connected' else None
        account = await warp.register(partial(warp.http_fetch, proxy=proxy), accept_terms=True)
        await blocking(warp.save, account, path)
    # Networks that know WARP often drop the plain handshake and let the disguised one pass.
    for shape in (None, True):
        try:
            endpoint = await warp.find_endpoint(account, amnezia=shape, progress=lambda tried, _: job.progress(tried))
            break
        except UnblockError as exc:
            if exc.code != 'warp_no_endpoint' or shape:
                raise
    ids = await blocking(service.save_nodes, [warp.node(account, endpoint, amnezia=shape)])
    return dict(id=ids[0], disguised=bool(shape), **account.public())


@job('warp.forget')
async def warp_forget(service, job):
    """Delete the registration at Cloudflare and the account file. Its keys stop working."""
    from . import warp
    path = service.folder / 'warp.json'
    account = await blocking(warp.load, path)
    if account is None:
        raise UnblockError('not_found')
    await warp.remove(account)
    path.unlink(missing_ok=True)


# An own node behind a CDN -----------------------------------------------------

@job('cdn.scan', id=str, count=(int, 200))
async def cdn_scan(service, job, id, count):
    from . import cdn
    node = service.find(id)
    if not cdn.eligible(node):
        raise UnblockError('cdn_not_eligible')
    if not 1 <= count <= cdn.MAX_ADDRESSES:
        raise UnblockError('invalid_limit')
    from ..local_network import route_addresses
    ranges = _provider(node)
    addresses = cdn.sample(ranges if any(':' in item for item in route_addresses()) else ranges.v4, count)
    job.progress(0, len(addresses))
    found = await cdn.scan(node, addresses, on_progress=lambda done, total, _: job.progress(done, total))
    good = [edge for edge in found if edge.ok]
    service.edges[id] = {edge.address: edge for edge in good}
    return dict(provider=ranges.provider, edges=[dict(
        address=edge.address, latency_ms=None if edge.latency_ms is None else round(edge.latency_ms), loss=edge.loss,
        code=edge.code) for edge in good])


def _provider(node):
    """The CDN of a node by its literal address, or the most common one."""
    import ipaddress
    from . import cdn
    with suppress(ValueError):
        address = ipaddress.ip_address(node.server)
        for ranges in cdn.BUILTIN.values():
            if any(address in ipaddress.ip_network(item) for item in ranges.family(address.version)):
                return ranges
    return cdn.BUILTIN['cloudflare']


@action('cdn.apply', id=str, address=str)
def cdn_apply(service, id, address):
    """Add the same node at an address of the last scan. The original stays in the list."""
    from . import cdn
    edge = service.edges.get(id, {}).get(address)
    if edge is None:
        raise UnblockError('cdn_edge_not_verified')
    node = service.find(id)
    ident, = service.save_nodes([cdn.apply(node, edge).replace(name=f'{node.name} · {address}'[:MAX_NAME])])
    service.connection.renew()
    return dict(id=ident)


# An own server ----------------------------------------------------------------

def _change(row):
    """One line about a change on the server, for a person."""
    from ..i18n import tr
    texts = dict(create_user=tr('создать учётную запись', 'create the account'),
                 install_core=tr('установить программу', 'install the program'),
                 backup=tr('сохранить прежние файлы', 'keep the previous files'),
                 replace=tr('заменить файл', 'replace the file'),
                 create=tr('создать файл', 'create the file'),
                 enable_service=tr('включить службу', 'enable the service'),
                 start_service=tr('запустить службу', 'start the service'),
                 restart_service=tr('перезапустить службу', 'restart the service'),
                 firewall=tr('открыть порт', 'open the port'))
    detail = row.get('command') or row.get('path') or row.get('name') or ''
    ports = ', '.join(row.get('ports', ()))
    return ' '.join(filter(None, (texts.get(row['action'], row['action']), detail, ports)))


def _detail(row):
    """The same change for an interface with its own languages: a closed code and its parameters."""
    return dict(code=row['action'], params={name: value for name, value in row.items() if name != 'action'},
                text=_change(row))


def _server(service):
    from . import server
    saved = service.private.get('server')
    if not saved:
        raise UnblockError('plan_not_found')
    return _access(saved), server.load_plan(service.folder / 'server.json')


def _access(saved):
    from .server_install import Access
    return Access(saved['host'], saved['user'], saved['identity'], saved['host_key'], saved['port'])


@job('server.host_key', key='server', host=str, ssh_port=(int, 22))
async def server_host_key(service, job, host, ssh_port):
    """The key the server shows now. It proves nothing until the person compares the fingerprint."""
    from . import server_install
    return await server_install.scan_host_key(host, ssh_port)


@job('server.preview', wait=True, key='server', host=str, user=str, ssh_port=(int, 22), identity=str, host_key=str,
      cover=str, domain=(str, None), hysteria=(bool, True))
async def server_preview(service, job, host, user, ssh_port, identity, host_key, cover, domain, hysteria):
    from . import server, server_install
    saved = dict(host=host, user=user, port=ssh_port, identity=str(Path(identity).expanduser()), host_key=host_key,
                 domain=domain or None)
    access, plan = _access(saved), None
    for name in ('server-next.json', 'server.json'):
        # The same questions must lead to the same keys, or every repeat would break the links given out.
        with suppress(UnblockError):
            known = server.load_plan(service.folder / name)
            if (known.address, known.cover, known.domain, known.hysteria_port is not None) == (
                    access.server, cover.lower(), domain or None, hysteria):
                plan = known
                break
    if plan is None:
        checked = await server.check_cover(cover)
        problems = [item for item in checked.problems if item not in ('unreachable', 'no_answer')]
        if problems:
            raise UnblockError('cover_unsuitable', ', '.join(problems))
        plan = server.create_plan(host, cover=cover, hysteria=hysteria, domain=domain or None)
    review = await server_install.preview(access, plan)
    job.answer = dict(confirm=service.confirm.issue('server', (saved, access, plan, review.confirm)))
    return dict(changes=[_change(row) for row in review.changes], details=[_detail(row) for row in review.changes],
                warnings=list(review.warnings),
                fingerprint=review.host_fingerprint)


@job('server.install', key='server', confirm=(str, None), archive=(str, None))
async def server_install(service, job, confirm, archive):
    from . import server, server_install as module
    saved, access, plan, digest = service.confirm.take('server', confirm)
    waiting = service.folder / 'server-next.json'
    await blocking(server.save_plan, waiting, plan)     # First, or a crash would lose the keys of a paid server.

    def progress(step, done, total):
        job.progress(done or 0, total)
    result = await module.install(access, plan, confirm=digest, archive=archive and Path(archive).expanduser(),
                                  on_progress=progress)
    await blocking(waiting.replace, service.folder / 'server.json')
    service.private.set(server=saved)
    nodes = server.client_nodes(plan)
    await blocking(service.save_nodes, nodes)
    service.connection.renew()
    return dict(nodes=len(nodes), state=result['state'], warnings=result['warnings'], outside=result.get('outside'))


@job('server.status', key='server')
async def server_status(service, job):
    from . import server_install
    access, plan = await blocking(_server, service)
    result = await server_install.status(access, plan)
    if not result['active']:
        raise UnblockError('server_unavailable')
    return result


@job('server.remove', key='server')
async def server_remove(service, job):
    """Remove what `server.install` made. The keys stay in the list, switched off."""
    from . import server, server_install
    access, plan = await blocking(_server, service)
    result = await server_install.uninstall(access)
    known = {public['id'] for _, public in service.entries()}
    ids = [node.key[:16] for node in server.client_nodes(plan) if node.key[:16] in known]
    if ids:
        await blocking(service.store.enable, *ids, enabled=False)
        service.connection.renew()
    service.private.set(server=None)
    return result


# Help someone close -----------------------------------------------------------

@action('sharing.preview', limit_mb=(int, 5000), days=(int, 30), guests=(int, 1))
def sharing_preview(service, limit_mb, days, guests):
    from .friend import MAX_GUESTS, Limits, Settings
    if not 1 <= guests <= MAX_GUESTS:
        raise UnblockError('invalid_limits')
    limits, friend = Limits(mb_per_day=limit_mb, days=days), service.friend()
    before = friend.settings
    settings = replace(before or Settings(), limits=limits, guests=tuple(f'Guest {n + 1}' for n in range(guests)))
    shown = friend.preview(settings)
    token = service.confirm.issue('sharing', (shown['confirm'], limits, guests))
    ports = [f'{row["port"]}/{row["protocol"]}' for row in shown['ports'] if row['port']]
    return dict(ports=list(dict.fromkeys(ports)), warnings=shown['warnings'], sees=shown['sees'],
                blocked=shown['blocked'], confirm=token)


def _invites(friend):
    rows = [friend.invite(ident) for ident in list(friend.guests)]
    if len(rows) == 1:
        return rows, '\n'.join(rows[0]['links'])
    return rows, '\n\n'.join('\n'.join([row['name'], *row['links']]) for row in rows)


@job('sharing.start', wait=True, key='sharing', confirm=(str, None))
async def sharing_start(service, job, confirm):
    offer, limits, guests = service.confirm.take('sharing', confirm)
    friend = service.friend()

    def run():
        service.marks.set(sharing=True)
        try:
            friend.start(offer)
            for ident, row in list(friend.guests.items()):
                if row['limits'] != limits:
                    friend.set_limits(ident, limits)
            while len(friend.guests) < guests:
                friend.add_guest(f'Guest {len(friend.guests) + 1}')
            return _invites(friend)
        except BaseException:
            friend.stop()
            service.marks.set(sharing=None)
            raise

    def view():
        found = friend.state()
        return dict(guests=len(found['guests']), online=found['online'], used=found['used'], phase=found['phase'],
                    list=[dict(id=row['id'], name=row['name'], used=row['used_total'], expires=row['expires'],
                               status=row['status']) for row in found['guests']])

    async def close():
        await blocking(friend.stop)
        service.marks.set(sharing=None)

    task = asyncio.ensure_future(blocking(run))
    try:
        rows, text = await asyncio.shield(task)
    except asyncio.CancelledError:
        friend.cancel()                     # The router may keep the thread busy for some seconds more.
        task.add_done_callback(lambda done: done.cancelled() or done.exception() or asyncio.ensure_future(close()))
        raise
    await service.hold('sharing', _tool(view, close))
    job.answer = dict(invite=text, invites=[dict(id=row['guest'], name=row['name'], links=row['links'],
                                                 expires=row['expires']) for row in rows])
    return dict(guests=len(rows))


_stopper('sharing')


@action('sharing.invite', guest=str)
def sharing_invite(service, guest):
    row = service.friend().invite(guest)
    return dict(invite='\n'.join(row['links']), expires=row['expires'])


@action('sharing.revoke', guest=str)
def sharing_revoke(service, guest):
    async def run():
        await blocking(service.friend().revoke, guest)
        return True
    service.loop.soon(run(), 5)


# To a phone -------------------------------------------------------------------

@action('share.clients')
def share_clients(service):
    """One row per application and system. An application of several systems gets `name@system` as its id."""
    from . import share
    rows = share.clients()
    several = {row['id'] for row in rows if sum(other['id'] == row['id'] for other in rows) > 1}
    return dict(clients=[dict(row, id=f'{row["id"]}@{row["platform"]}' if row['id'] in several else row['id'])
                         for row in rows])


def _export(service, ids, client):
    from . import share
    nodes, client = [service.find(ident) for ident in dict.fromkeys(ids)], client.partition('@')[0]
    if not nodes:
        raise UnblockError('no_nodes')
    return nodes, share.export(nodes, client, allow_public=service.options()['allow_public'])


@action('share', ids=list, client=str)
def share_nodes(service, ids, client):
    """Keys for one application on a phone. The reply holds them, because the person asked for exactly that."""
    from . import share
    try:
        return _export(service, ids, client)[1].as_dict()
    except UnblockError as exc:
        if exc.code != 'nothing_supported':
            raise
        item, allowed = share.client(client.partition('@')[0]), service.options()['allow_public']
        skipped = []
        for node in (service.find(ident) for ident in dict.fromkeys(ids)):
            hidden = node.source == 'public' and not allowed
            code = 'public_nodes_need_consent' if hidden else share.refusal(item, node) or exc.detail
            skipped.append(dict(id=node.key[:16], code=code or 'unsupported_node'))
        return dict(client=item.id, format=item.format, count=0, links=None, deeplink=None, qr_svg=None, file=None,
                    skipped=skipped)


async def _show(service, page):
    """Open a page in the home network. It closes after the delivery or by its own clock."""
    await blocking(page.start)

    async def close():
        await blocking(page.close)

    def view():
        found = page.status()
        return dict(found, running=found['state'] in ('waiting', 'opened'))
    await service.hold('page', _tool(view, close))
    return dict(address=page.address, code=page.code, url=page.url, qr_svg=page.qr_svg(),
                fingerprint=page.fingerprint)


@action('share.page', ids=list, client=str, minutes=(int, 10))
def share_page(service, ids, client, minutes):
    """Hand the keys to one phone over a short-lived page with a code."""
    from .share_page import SharePage
    page = SharePage(_export(service, ids, client)[1], minutes=minutes)
    return service.loop.run(_show(service, page), 20)


_stopper('page', 'share.page_stop')


@action('share.dns_profile', resolver=(str, 'cloudflare'))
def share_dns_profile(service, resolver):
    """Encrypted DNS for an iPhone as a configuration profile, and the steps to install it."""
    from . import ios_profile
    body = ios_profile.dns_profile(resolver)
    return dict(file=dict(name='encrypted-dns.mobileconfig', content=body.decode('utf-8')),
                steps=ios_profile.profile_steps())


# Another external address -----------------------------------------------------

def _through(service):
    """The local port as a proxy address, or None while there is no connection."""
    view = service.connection.view()
    return f'http://127.0.0.1:{view["port"]}' if view['phase'] == 'connected' else None


async def _external_ip(service):
    """The address sites see now: through the connection when there is one."""
    import httpx
    from .. import tls
    async with httpx.AsyncClient(proxy=_through(service), verify=tls.default_context(), trust_env=False,
                                 timeout=15) as client:
        return (await client.get(EXTERNAL_IP)).text.strip()


@action('address.save_link', url=str, method=(str, 'GET'), interval=(int, 60), allow_http=(bool, False))
def address_save_link(service, url, method, interval, allow_http):
    """Keep the provider's link that changes the address of a mobile proxy. The link is a password."""
    saved = dict(url=url, method=method, min_interval=interval, allow_http=allow_http)
    _rotator(service, saved)
    service.private.set(mobile=saved)


def _rotator(service, saved):
    from functools import partial
    from .. import rotation_mobile
    options = {name: value for name, value in saved.items() if name != 'url'}
    service.rotator = rotation_mobile.MobileRotator(saved['url'], check=partial(_external_ip, service), **options)
    return service.rotator


@job('address.change', key='address')
async def address_change(service, job):
    saved = service.private.get('mobile')
    if not saved:
        raise UnblockError('rotation_link')
    # The same object keeps the pause that the provider requires.
    return (await (service.rotator or _rotator(service, saved)).rotate()).as_dict()


@job('modem.preview', wait=True, key='address', kind=str, options=(dict, {}), allow_main=(bool, False))
async def modem_preview(service, job, kind, options, allow_main):
    """What will be interrupted while an own modem or router reconnects."""
    from functools import partial
    from .. import rotation_modem
    if {'probe', 'allow_main', 'routes', 'clock', 'adb', 'mmcli', 'nmcli'} & options.keys():
        raise UnblockError('invalid_request')       # Programs and hooks are not for a request.
    try:
        modem = rotation_modem.modem(kind, probe=partial(_external_ip, service), allow_main=allow_main, **options)
    except TypeError:
        raise UnblockError('modem_options') from None
    shown = await modem.preview()
    job.answer = dict(confirm=service.confirm.issue('modem', modem))
    return dict(shown)


@job('modem.change', key='address', confirm=(str, None))
async def modem_change(service, job, confirm):
    return (await service.confirm.take('modem', confirm).rotate()).as_dict()


@job('cloud.preview', wait=True, key='cloud', provider=str, server=str, address=(str, None), keep_old=(bool, False),
     max_tries=(int, 3))
async def cloud_preview(service, job, provider, server, address, keep_old, max_tries):
    """A new public address for an own cloud server. The access key comes from the environment or the keychain."""
    from . import cloud_ip
    cloud = await blocking(cloud_ip.connect, provider)
    try:
        plan = await cloud_ip.plan(cloud, server, address=address)
    except BaseException:
        await cloud.close()
        raise
    plan = replace(plan, keep_old=keep_old, max_tries=max_tries)
    job.answer = dict(confirm=service.confirm.issue('cloud', plan))
    return plan.public()


@job('cloud.rotate', key='cloud', confirm=(str, None))
async def cloud_rotate(service, job, confirm):
    from . import cloud_ip
    plan = service.confirm.take('cloud', confirm)
    own = [entry.node for entry, _ in service.entries() if entry.node.server == plan.old.ip]
    ports = [node.port for node in own if node.transport not in ('quic', 'udp')] or [22]

    async def probe(ip):
        for number in ports:
            with suppress(OSError):
                async with asyncio.timeout(5):
                    _, writer = await asyncio.open_connection(ip, number)
                writer.close()
                return True
        return False

    try:
        result = await cloud_ip.rotate(
            plan, confirm=lambda _: True, probe=probe, keep_old=plan.keep_old, max_tries=plan.max_tries,
            guard=cloud_ip.Guard(service.folder / 'cloud-ip.json'), on_step=lambda *_: job.progress(job.done + 1))
    finally:
        await plan.cloud.close()
    if result.ok and own:
        await blocking(service.save_nodes, cloud_ip.rebind(own, plan.old.ip, result.active))
        await blocking(service.store.enable, *[node.key for node in own], enabled=False)
        service.connection.renew()
    return result.public()


# Encrypted DNS of the computer ------------------------------------------------

def _dns_switch(service):
    from ..system_dns_apply import Switch
    return (service.dns_switch or Switch)()


@job('dns.check', key='dns', region=(str, 'default'))
async def dns_check(service, job, region):
    """Which public resolvers of a country's list work here and tell the truth."""
    from .. import system_dns
    service.picked = await system_dns.pick(region, system_dns.Prober(service.data))
    return service.picked.public()


@job('dns.preview', wait=True, key='dns', method=(str, None), resolver=(str, None), region=(str, 'default'))
async def dns_preview(service, job, method, resolver, region):
    from .. import system_dns, system_dns_apply
    if service.picked is None or service.picked.region != region:
        service.picked = await system_dns.pick(region, system_dns.Prober(service.data))
    switch = await blocking(_dns_switch, service)
    methods = {name: item for name, item in switch.backends.items() if method in (None, name)}
    if resolver is None:
        name, choice = system_dns_apply.suggest(service.picked, methods)
    else:
        found = ((name, choice) for name, item in methods.items() for choice in service.picked.choices(*item.protocols)
                 if choice.resolver.id == resolver and item.problem() is None)
        name, choice = next(found, (None, None))
        if name is None:
            raise UnblockError('no_working_resolver')
    plan = await blocking(switch.preview, choice, name)
    job.answer = dict(confirm=service.confirm.issue('dns', (switch, plan)))
    return plan.public()


@job('dns.apply', key='dns', confirm=(str, None))
async def dns_apply(service, job, confirm):
    """Change the DNS settings that were shown. A `local` method lasts while the application runs."""
    switch, plan = service.confirm.take('dns', confirm)
    if plan.method != 'local':
        return dict(state=await blocking(switch.apply, plan, confirmed=True))
    stop, ready = threading.Event(), asyncio.Event()
    loop = asyncio.get_running_loop()
    work = asyncio.ensure_future(blocking(
        switch.run, plan, service.data, stop, confirmed=True, on_active=lambda: loop.call_soon_threadsafe(ready.set)))

    async def close():
        stop.set()
        await work

    opened = asyncio.ensure_future(ready.wait())
    try:
        await asyncio.wait({work, opened}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        stop.set()                          # The thread puts the previous settings back by itself.
        raise
    finally:
        opened.cancel()
    if work.done():
        work.result()
        raise UnblockError('not_applied')
    await service.hold('dns', _tool(lambda: dict(running=not work.done(), method=plan.method, port=plan.port,
                                                 resolver=plan.choice.resolver.id), close))
    return dict(state='on')


@job('dns.restore', key='dns')
async def dns_restore(service, job):
    if await service.drop('dns'):
        return dict(state='off')
    result = await blocking((await blocking(_dns_switch, service)).restore, confirmed=True)
    return dict(state=result['state'], kept=result['kept'])


@job('dns.status', wait=True)
async def dns_status(service, job):
    return await blocking(lambda: _dns_switch(service).status())


# Lists for antidetect browsers ------------------------------------------------

@action('antidetect.formats')
def antidetect_formats(service):
    from .. import antidetect
    return dict(formats=[item.public() for item in antidetect.FORMATS.values()])


@action('antidetect.export', format=str, ids=(list, None), include_credentials=(bool, False), scheme=(str, None))
def antidetect_export(service, format, ids, include_credentials, scheme):
    """HTTP and SOCKS5 nodes for the import dialog of a browser. Without ids: the local port of the connection."""
    from .. import antidetect
    if ids is None:
        view = service.connection.view()
        if view['phase'] != 'connected':
            raise UnblockError('not_running')
        rows, names = [antidetect.local_row(view['port'], scheme=scheme or 'socks5', label='Workbench')], ['']
    else:
        nodes = [node for node in map(service.find, dict.fromkeys(ids)) if node.kind in ('http', 'socks5')]
        if not nodes:
            raise UnblockError('unsupported_node')
        names = [node.key[:16] for node in nodes]
        rows = [antidetect.Row.of(dict(
            scheme='https' if node.kind == 'http' and node.security == 'tls' else node.kind, host=node.server,
            port=node.port, username=node.options.get('username', ''), password=node.options.get('password', ''),
            label=node.name)) for node in nodes]
    found = antidetect.export(rows, format, include_credentials=include_credentials, scheme=scheme)
    skipped = [dict(id=names[row['index']], code=row['reason']) for row in found.skipped]
    return dict(found.public(), skipped=skipped, file=dict(name=found.filename, content=found.content.decode()))


# An entry inside a country with an approved list ------------------------------

def _wizard(service):
    from . import whitelist, whitelist_relay    # noqa: F401  (the wizard loads them by name, see `add`)
    from .entry_wizard import Wizard
    if service.wizard is None:
        service.wizard = Wizard(service.data)
    return service.wizard


@action('entry.state')
def entry_state(service):
    return dict(entry=_wizard(service).public())


@job('entry.act', key='entry', step=str, values=(dict, {}))
async def entry_act(service, job, step, values):
    """Press one button of the wizard. The result is the next screen; a refusal is in its `problem`."""
    wizard, values = _wizard(service), dict(values)
    if step == 'set_exit' and 'id' in values:
        values['link'] = service.find(values.pop('id'))
    if step == 'install':
        values['on_progress'] = lambda name, done, total: job.progress(done or 0, total)
    elif 'on_progress' in values:
        raise UnblockError('invalid_request')
    return await wizard.act(step, **values)


@job('entry.answer_task', key='entry-task', task=str)
async def entry_answer_task(service, job, task):
    """Help somebody else: measure from this network and return the answer as a link."""
    from . import entry_wizard
    return dict(answer=await entry_wizard.run_task(task))


@action('entry.use')
def entry_use(service):
    """Put both servers into the list and choose the settings that lead through them."""
    nodes, options = _wizard(service).connection()
    ids = service.save_nodes(nodes)
    service.save_options(dict(mode=options.mode, chain=list(options.chain),
                              direct_domains=list(options.direct_domains)))
    return dict(ids=ids)


# Without internet: files and codes --------------------------------------------

@job('handoff.inspect', wait=True, key='handoff', files=list)
async def handoff_inspect(service, job, files):
    """What is known about installers: `release`, `signed`, `core`, `altered` or `unverified`."""
    from . import handoff
    return dict(files=[item.public() for item in await blocking(handoff.inspect_files, files)])


@job('handoff.create', wait=True, key='handoff', ids=(list, []), files=(list, []), days=(int, None))
async def handoff_create(service, job, ids, files, days):
    """One file with the application and the keys. The password is only in this reply."""
    from . import handoff
    nodes = [service.find(ident) for ident in dict.fromkeys(ids)]
    password = handoff.new_password() if nodes else None
    data = await blocking(handoff.bundle, nodes, files, password=password,
                          expires=int(time.time()) + days * 86400 if days else None)
    path = service.folder / 'handoff' / f'workbench-{secrets.token_hex(4)}{handoff.SUFFIX}'
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    await blocking(handoff.save_bundle, data, path)
    job.answer = dict(password=password)
    return dict(path=str(path), size=len(data), nodes=len(nodes))


@job('handoff.open', wait=True, key='handoff', path=str, password=(str, None), keep=(bool, False),
     allow_unverified=(bool, False))
async def handoff_open(service, job, path, password, keep, allow_unverified):
    """Check a received file. `keep` adds its keys and saves its installers; nothing is ever started."""
    from . import handoff
    found = await blocking(handoff.open_bundle, Path(path).expanduser(), password)
    result = found.public()
    if keep:
        folder = service.folder / 'received'
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        saved = [str(await blocking(handoff.save, item, folder, allow_unverified=allow_unverified))
                 for item in found.files]
        if found.nodes:
            await blocking(service.save_nodes, found.nodes)
            service.connection.renew()
        result.update(saved=saved, added=len(found.nodes))
    return result


@job('handoff.codes', wait=True, key='handoff', ids=list, password=(bool, False))
async def handoff_codes(service, job, ids, password):
    """Keys as a series of QR codes. With `password` other people may see the screen."""
    from . import handoff, share
    nodes, secret = [service.find(ident) for ident in dict.fromkeys(ids)], handoff.new_password() if password else None
    texts = await blocking(lambda: handoff.qr_chunks(handoff.pack_nodes(nodes, secret)))
    job.answer = dict(codes=await blocking(lambda: [share.qr_svg(text) for text in texts]), texts=texts,
                      password=secret)


@job('handoff.join', wait=True, key='handoff', texts=list, password=(str, None))
async def handoff_join(service, job, texts, password):
    from . import handoff
    found = await blocking(lambda: handoff.unpack_nodes(handoff.join_chunks(texts), password))
    ids = await blocking(service.save_nodes, found.nodes)
    service.connection.renew()
    return dict(added=len(ids), skipped=found.skipped)


@action('handoff.page', ids=(list, []), client=(str, None), files=(list, []), minutes=(int, 15), people=(int, 1),
        accept_public=(bool, False))
def handoff_page(service, ids, client, files, minutes, people, accept_public):
    """Give installers and keys to devices in the same Wi-Fi or behind a phone's hotspot."""
    from .handoff_page import HandoffPage
    export = _export(service, ids, client or 'hiddify')[1] if ids else None
    page = HandoffPage([Path(item).expanduser() for item in files], export=export, minutes=minutes, people=people,
                       accept_public=accept_public)
    if 'public_network' in page.warnings and not accept_public:
        raise UnblockError('public_network')
    return dict(service.loop.run(_show(service, page), 30), warnings=list(page.warnings))


@job('handoff.download', key='handoff', name=str, version=(str, None), gitlab=(str, None), archive=(str, None),
     own=(list, []), ipfs_gateway=(str, None), ipfs_folder=(str, None), sha256=(str, None))
async def handoff_download(service, job, name, version, gitlab, archive, own, ipfs_gateway, ipfs_folder, sha256):
    """One file of a release from the first mirror with the right bytes."""
    from . import handoff
    sources = handoff.mirrors(version, gitlab=gitlab, archive=archive, own=tuple(own),
                              ipfs=(ipfs_gateway, ipfs_folder) if ipfs_gateway and ipfs_folder else None)
    found = await handoff.download(name, sources, handoff.fetcher(_through(service)), sha256=sha256)
    folder = service.folder / 'received'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = await blocking(handoff.save, found.item, folder)
    return dict(found.item.public(), path=str(path), mirror=found.mirror, failures=found.failures)


# A voluntary report -----------------------------------------------------------

@action('report.choices')
def report_choices(service):
    from . import field_report
    return field_report.choices()


def _report(service, operator, region, network):
    from . import diagnose as module, field_report
    collected = field_report.collect([entry for entry, _ in service.entries()])
    found = service.finding[1] if service.finding else None
    limits = found if isinstance(found, module.WhitelistReport) else found and found.whitelist
    report = field_report.build([*collected.attempts, *service.attempts], operator=operator, region=region,
                                network=network, whitelist=limits.active if limits else None)
    return report, collected.skipped


@action('report.preview', operator=str, region=(str, None), network=str)
def report_preview(service, operator, region, network):
    """The exact text that may leave the computer. Nothing is sent: the person chooses the way."""
    from . import field_report
    report, skipped = _report(service, operator, region, network)
    return dict(field_report.preview(report), skipped=skipped)


@action('report.save', operator=str, region=(str, None), network=str)
def report_save(service, operator, region, network):
    from . import field_report
    folder = service.folder / 'reports'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return dict(path=str(field_report.save(_report(service, operator, region, network)[0], folder)))


@action('report.suggest', operator=str, region=(str, None), network=(str, 'mobile'))
def report_suggest(service, operator, region, network):
    """The order in which to try the ways, from published reports. An empty list means that nobody knows yet."""
    from . import field_data
    return field_data.suggest(operator, region, network).public()


# Tunnels and programs of the person -------------------------------------------

@job('turn.start', key='turn', id=str, url=str, username=(str, ''), password=(str, ''), secret=(str, ''),
     streams=(int, 1), fingerprint=(str, None))
async def turn_start(service, job, id, url, username, password, secret, streams, fingerprint):
    """Carry the UDP of an own node through an own TURN server. The derived node joins the list."""
    from . import turn_relay
    options = dict(secret=secret, streams=streams, fingerprint=fingerprint)
    relay = turn_relay.Relay(turn_relay.Settings.from_url(url, username, password, **options))
    node = (await relay.attach(service.find(id))).replace(name=f'{service.find(id).name} · TURN'[:MAX_NAME])
    await service.hold('turn', _tool(relay.state, relay.close, node=node))
    return dict(id=node.key[:16])


_stopper('turn')


@job('tunnel.resolvers', key='tunnel', domain=str)
async def tunnel_resolvers(service, job, domain):
    from . import dns_tunnel
    return dict(resolvers=[item.public() for item in await dns_tunnel.probe_resolvers(domain)])


@job('tunnel.start', key='tunnel', domain=str, public_key=str, resolver=str, transport=str, kind=(str, 'socks'),
     program=str, sha256=(str, None), id=(str, None))
async def tunnel_start(service, job, domain, public_key, resolver, transport, kind, program, sha256, id):
    """TCP inside DNS through the person's own dnstt client. Without `sha256` the reply asks to confirm the file."""
    from . import dns_tunnel
    path = Path(program).expanduser()
    if sha256 is None:
        return dict(started=False, sha256=await blocking(dns_tunnel.binary_sha256, path))
    settings = dns_tunnel.Settings(domain, public_key, resolver, transport, kind, str(path), sha256,
                                   upstream=service.find(id) if id else None)
    tunnel = dns_tunnel.Tunnel(settings)
    port = await tunnel.start()
    node = dns_tunnel.to_node(port, settings, 'DNS tunnel')
    await service.hold('tunnel', _tool(tunnel.state, tunnel.close, node=node))
    return dict(started=True, id=node.key[:16])


_stopper('tunnel')


@action('tunnel.server_plan', domain=str, address=str, kind=(str, 'ssh'))
def tunnel_server_plan(service, domain, address, kind):
    """Records, commands and files for the other end, as text. Nothing is run."""
    from . import dns_tunnel
    return dict(text=dns_tunnel.server_plan(domain, address, target_kind=kind).text())


@job('psiphon.start', key='psiphon', program=str, config=str, sha256=(str, None), region=(str, None))
async def psiphon_start(service, job, program, config, sha256, region):
    """Psiphon through the person's own console client and configuration file."""
    from . import psiphon
    path = Path(program).expanduser()
    if sha256 is None:
        return dict(started=False, sha256=await blocking(psiphon.fingerprint, path))
    client = psiphon.Client(path, sha256, Path(config).expanduser(), service.folder / 'psiphon', region=region,
                            upstream=_through(service))
    await client.start()
    node = client.to_node()
    await service.hold('psiphon', _tool(client.status, client.stop, node=node))
    return dict(started=True, id=node.key[:16])


_stopper('psiphon')


@job('volunteer.preview', wait=True, key='volunteer', program=(str, None), capacity=(int, 5), hours=(str, None),
     daily_mb=(int, None), on_battery=(bool, False), on_metered=(bool, False))
async def volunteer_preview(service, job, program, **settings):
    """Help strangers behind censorship reach Tor: what a Snowflake bridge will do on this computer."""
    from .volunteer import Settings
    bridge = service.volunteer()
    if program is not None:
        await blocking(bridge.connect, Path(program).expanduser())
    shown = await blocking(bridge.preview, Settings(**settings))
    job.answer = dict(confirm=service.confirm.issue('volunteer', shown.pop('confirm')))
    return shown


@job('volunteer.start', key='volunteer', confirm=(str, None))
async def volunteer_start(service, job, confirm):
    bridge = service.volunteer()
    await blocking(bridge.enable, service.confirm.take('volunteer', confirm))
    await service.hold('volunteer', bridge_tool(bridge))


def bridge_tool(bridge):
    async def close():
        await blocking(bridge.close)
    return _tool(bridge.state, close)


@job('volunteer.stop', key='volunteer')
async def volunteer_stop(service, job):
    """Withdraw the consent: the bridge does not come back with the next start of the application."""
    await blocking(service.volunteer().disable)
    await service.drop('volunteer')
