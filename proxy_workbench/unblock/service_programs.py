"""Actions that run programs of the person: Tor, WARP keys, TURN, DNS tunnels, Psiphon and Snowflake."""
from __future__ import annotations

import asyncio
from functools import partial
from pathlib import Path
import threading

from .model import MAX_NAME, UnblockError
from .service_jobs import action, blocking, code_of, job
from .service_tools import Tool, agreed, local_path, stopper, through


# Tor --------------------------------------------------------------------------

def _installation(service, path, approve, cancel):
    """The Tor that was approved, still the same files, or the one the person starts for the first time.

    A program that has changed since then is not run until the person says so.
    """
    from . import tor
    saved = service.private.get('tor')
    if saved and path is None and not approve:
        known = tor.Installation.from_dict(saved)
        if Path(known.path).is_file():
            known.verify()
            return known
    places = [str(local_path(path))] if path else tor.find()
    if not places:
        raise UnblockError('tor_missing')
    found = tor.connect(places[0], cancel=cancel)
    service.private.set(tor=found.to_dict())
    return found


@action('tor.start', country=(str, None), bridges=(str, None), path=(str, None), approve=(bool, False))
def tor_start(service, country, bridges, path, approve):
    """Start the installed Tor. The progress is in the state, and the ready client joins the list of nodes.

    After an update of Tor the event is `tor_changed`: with `approve` the new files are accepted.
    """
    from . import tor, tor_bridges
    if 'tor' in service.tools:
        raise UnblockError('already_running')
    if bridges == 'saved':
        bridges = '\n'.join(service.private.get('bridges', ()))
    lines = tor_bridges.parse_many(bridges) if bridges and bridges.strip() else ()
    if path is None and not tor.find() and not service.private.get('tor'):
        raise UnblockError('tor_missing')
    holder, cancel = dict(client=None, view=dict(progress=0, status='starting')), threading.Event()
    way = 'tor_' + (lines[0].transport if lines else 'vanilla')

    def refresh():
        if holder['client'] is not None:
            found = holder['client'].state()
            holder['view'] = {key: found[key] for key in ('status', 'progress', 'reason', 'warnings', 'version')}

    async def close():
        cancel.set()                        # The first check of a program may take minutes.
        task.cancel()
        if holder['client'] is not None:
            await blocking(holder['client'].stop)

    async def run():
        try:
            installation = await blocking(_installation, service, path, approve, cancel)
            client = holder['client'] = tor.Tor(installation, service.folder / 'tor', lines,
                                                [country.lower()] if country else ())
            await blocking(client.start)
            await blocking(client.wait_ready)
            await blocking(refresh)
            tool.node = client.to_node()
            service.tried(way, True)
            service.event('tor_ready')
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            code, reason = code_of(exc, 'tor.start')
            if code == 'tor_bootstrap_timeout':     # The program works and the network does not let it out.
                service.tried(way, False)
            service.event(code if code.startswith('tor') else 'tor_failed', reason=reason or code)
            if service.tools.get('tor') is tool:
                del service.tools['tor']
            if holder['client'] is not None:
                await blocking(holder['client'].stop)

    async def begin():
        nonlocal task
        await service.hold('tor', tool)
        task = asyncio.ensure_future(run())

    task, tool = None, Tool(lambda: holder['view'], close, refresh=refresh)
    tool.holder = holder
    service.loop.run(begin())


stopper('tor')


@job('tor.identity')
async def tor_identity(service, job):
    """Other circuits, usually with another exit address."""
    tool = service.tools.get('tor')
    if tool is None or tool.node is None:
        raise UnblockError('tor_not_running')
    await blocking(tool.holder['client'].new_identity, wait=True)


@job('tor.bridges', country=(str, None))
async def tor_bridges_find(service, job, country):
    """Ask the Tor Project for bridges. They stay private and are used by `tor.start` with `"bridges": "saved"`.

    Its address is often blocked as well. Then the request goes the way Tor Browser uses, through a
    large content network, with the transport program of the installed Tor.
    """
    from . import tor, tor_bridges
    proxy, cancel = through(service), threading.Event()

    def ask():
        installation = None
        if tor.find() or service.private.get('tor'):
            try:
                installation = _installation(service, None, False, cancel)
            except UnblockError:            # Bridges are useful for another computer too.
                if cancel.is_set():
                    raise
        # Without the list the answer may name bridges for which there is no program.
        kinds = (*installation.transports, 'vanilla') if installation else ()
        try:
            return tor_bridges.recommend(tor_bridges.fetcher(proxy), country, kinds)
        except UnblockError as exc:
            plugin = installation and installation.plugin('meek_lite')
            if exc.code != 'moat_unavailable' or not plugin:
                raise
        with tor_bridges.Front(plugin.path, plugin.sha256, cancel=cancel) as front:
            return tor_bridges.recommend(front.fetch, country, kinds)
    try:
        advice = await blocking(ask)
    except asyncio.CancelledError:
        cancel.set()
        raise
    if not advice.bridges:
        raise UnblockError('no_bridges')
    service.private.set(bridges=[bridge.line for bridge in advice.bridges])
    return dict(count=len(advice.bridges), transports=sorted({bridge.transport for bridge in advice.bridges}))


# Cloudflare WARP ---------------------------------------------------------------

@job('warp.register', accept_terms=(bool, False))
async def warp_register(service, job, accept_terms):
    from . import warp
    agreed(accept_terms, 'terms_required')
    path = service.folder / 'warp.json'
    account = await blocking(warp.load, path)
    if account is None:
        account = await warp.register(partial(warp.http_fetch, proxy=through(service)), accept_terms=True)
        await blocking(warp.save, account, path)
    current = (service.connection.view()['current'] or {}).get('id')
    if any(public['id'] == current and entry.node.options.get('private-key') == account.private_key
           for entry, public in service.entries()):
        raise UnblockError('already_running')       # A probe with the same account would take its traffic away.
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


# Tunnels and programs of the person -------------------------------------------

@job('turn.start', key='turn', id=str, url=str, username=(str, ''), password=(str, ''), secret=(str, ''),
     streams=(int, 1), fingerprint=(str, None))
async def turn_start(service, job, id, url, username, password, secret, streams, fingerprint):
    """Carry the UDP of an own node through an own TURN server. The derived node joins the list."""
    from . import turn_relay
    options = dict(secret=secret, streams=streams, fingerprint=fingerprint)
    relay = turn_relay.Relay(turn_relay.Settings.from_url(url, username, password, **options))
    node = (await relay.attach(service.find(id))).replace(name=f'{service.find(id).name} · TURN'[:MAX_NAME])
    await service.hold('turn', Tool(relay.state, relay.close, node=node, way='turn'))
    return dict(id=node.key[:16])


stopper('turn')


@job('tunnel.resolvers', key='tunnel', domain=str)
async def tunnel_resolvers(service, job, domain):
    from . import dns_tunnel
    return dict(resolvers=[item.public() for item in await dns_tunnel.probe_resolvers(domain)])


@job('tunnel.start', key='tunnel', domain=str, public_key=str, resolver=str, transport=str, kind=(str, 'socks'),
     program=str, sha256=(str, None), id=(str, None))
async def tunnel_start(service, job, domain, public_key, resolver, transport, kind, program, sha256, id):
    """TCP inside DNS through the person's own dnstt client. Without `sha256` the reply asks to confirm the file."""
    from . import dns_tunnel
    path = local_path(program)
    if sha256 is None:
        return dict(started=False, sha256=await blocking(dns_tunnel.binary_sha256, path))
    settings = dns_tunnel.Settings(domain, public_key, resolver, transport, kind, str(path), sha256,
                                   upstream=service.find(id) if id else None)
    tunnel = dns_tunnel.Tunnel(settings)
    port = await tunnel.start()
    node = dns_tunnel.to_node(port, settings, 'DNS tunnel')
    await service.hold('tunnel', Tool(tunnel.state, tunnel.close, node=node, way='dns_tunnel'))
    return dict(started=True, id=node.key[:16])


stopper('tunnel')


@action('tunnel.server_plan', domain=str, address=str, kind=(str, 'ssh'))
def tunnel_server_plan(service, domain, address, kind):
    """Records, commands and files for the other end, as text. Nothing is run."""
    from . import dns_tunnel
    return dict(text=dns_tunnel.server_plan(domain, address, target_kind=kind).text())


@job('psiphon.start', key='psiphon', program=str, config=str, sha256=(str, None), region=(str, None))
async def psiphon_start(service, job, program, config, sha256, region):
    """Psiphon through the person's own console client and configuration file."""
    from . import psiphon
    path = local_path(program)
    if sha256 is None:
        return dict(started=False, sha256=await blocking(psiphon.fingerprint, path))
    client = psiphon.Client(path, sha256, local_path(config), service.folder / 'psiphon', region=region,
                            upstream=through(service))
    await client.start()
    node = client.to_node()
    await service.hold('psiphon', Tool(client.status, client.stop, node=node))
    return dict(started=True, id=node.key[:16])


stopper('psiphon')


@job('volunteer.preview', wait=True, key='volunteer', program=(str, None), capacity=(int, 5), hours=(str, None),
     daily_mb=(int, None), on_battery=(bool, False), on_metered=(bool, False))
async def volunteer_preview(service, job, program, **settings):
    """Help strangers behind censorship reach Tor: what a Snowflake bridge will do on this computer."""
    from .volunteer import Settings
    bridge = service.volunteer()
    if program is not None:
        await blocking(bridge.connect, local_path(program))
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
    return Tool(bridge.state, close)


@job('volunteer.stop', key='volunteer')
async def volunteer_stop(service, job):
    """Withdraw the consent: the bridge does not come back with the next start of the application."""
    await blocking(service.volunteer().disable)
    await service.drop('volunteer')
