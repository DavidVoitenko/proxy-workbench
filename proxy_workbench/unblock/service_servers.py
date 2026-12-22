"""Actions for servers of the person: a CDN in front, the installation, a new address, and sharing with guests."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import replace

from .model import MAX_NAME, UnblockError
from .service_jobs import action, blocking, job
from .service_tools import Tool, local_path, stopper


# An own node behind a CDN -----------------------------------------------------

@job('cdn.scan', id=str, count=(int, 200), reveal_name=(bool, False))
async def cdn_scan(service, job, id, count, reveal_name):
    """Look for other addresses of the CDN. A node that hides its domain needs `reveal_name`: a probe shows it."""
    from . import cdn
    node = service.find(id)
    if not cdn.eligible(node):
        raise UnblockError('cdn_not_eligible')
    if cdn.reveals_name(node) and not reveal_name:
        raise UnblockError('cdn_reveals_name')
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
                 firewall=tr('изменить правила файрвола', 'change the firewall'))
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
    saved = dict(host=host, user=user, port=ssh_port, identity=str(local_path(identity)), host_key=host_key,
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
    result = await module.install(access, plan, confirm=digest, archive=archive and local_path(archive),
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


# A new address for a cloud server ---------------------------------------------

def _guard(service):
    from .cloud_ip import Guard
    return Guard(service.folder / 'cloud-ip.json')


def _cloud(provider, place):
    """A client of the provider. `place` is the region of Lightsail or the zone of Scaleway."""
    from . import cloud_ip
    option = {'lightsail': 'region', 'scaleway': 'zone'}.get(provider)
    if place is not None and option is None:
        raise UnblockError('invalid_request')
    return cloud_ip.connect(provider, **({option: place} if place else {}))


@action('cloud.save_token', provider=str, token=str, key_id=(str, None), session=(str, None))
def cloud_save_token(service, provider, token, key_id, session):
    """Keep the access key in the keychain of the system. It never comes back."""
    from . import cloud_ip
    from .cloud_providers import Secret
    cloud_ip.save_secret(provider, Secret(token.strip(), key_id, session))


@action('cloud.forget_token', provider=str)
def cloud_forget_token(service, provider):
    from . import cloud_ip
    if not cloud_ip.forget_secret(provider):
        raise UnblockError('not_found')


@job('cloud.preview', wait=True, key='cloud', provider=str, server=str, address=(str, None), place=(str, None),
     keep_old=(bool, False), max_tries=(int, 3))
async def cloud_preview(service, job, provider, server, address, place, keep_old, max_tries):
    """What will be created, billed and deleted. The access key comes from the environment or the keychain."""
    from . import cloud_ip
    cloud = await blocking(_cloud, provider, place)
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
    ports = [node.port for node in own if not node.over_udp] or [22]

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
            guard=_guard(service), on_step=lambda *_: job.progress(job.done + 1))
    finally:
        await plan.cloud.close()
    if own and result.active and result.active != plan.old.ip:
        # Also after a failure: a provider may keep the server on the new address without a way back.
        await blocking(service.save_nodes, cloud_ip.rebind(own, plan.old.ip, result.active))
        await blocking(service.store.enable, *[node.key for node in own], enabled=False)
        service.connection.renew()
    return result.public()


@job('cloud.recover', key='cloud', provider=str, place=(str, None))
async def cloud_recover(service, job, provider, place):
    """Finish changes of an address that a crash or a lost connection interrupted."""
    from . import cloud_ip
    cloud = await blocking(_cloud, provider, place)
    try:
        results = await cloud_ip.recover(cloud, _guard(service), on_step=lambda *_: job.progress(job.done + 1))
    finally:
        await cloud.close()
    return dict(results=[item.public() for item in results])


@action('cloud.unfinished')
def cloud_unfinished(service):
    """Interrupted changes. An address in them may still cost money."""
    return dict(records=[dict(id=row['id'], provider=row['provider'], at=int(row['at'])) for row in
                         _guard(service).unfinished()])


@action('cloud.forget', id=str)
def cloud_forget(service, id):
    """Close a record that `cloud.recover` cannot finish, for example of a deleted server."""
    _guard(service).forget(id)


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
                    notes=found['notes'], events=found['events'][-10:],
                    list=[dict(id=row['id'], name=row['name'], used=row['used_total'], expires=row['expires'],
                               status=row['status'], outdated=row['invite_outdated']) for row in found['guests']])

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
    await service.hold('sharing', Tool(view, close))
    job.answer = dict(invite=text, invites=[dict(id=row['guest'], name=row['name'], links=row['links'],
                                                 expires=row['expires']) for row in rows])
    return dict(guests=len(rows))


stopper('sharing')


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
