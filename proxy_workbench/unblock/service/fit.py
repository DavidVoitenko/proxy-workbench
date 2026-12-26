"""Two explicit requests about one site. Both require an existing connection through a server."""
from __future__ import annotations

import asyncio
import time

from ..connection import controller
from ..nodes import public_nodes
from ..nodes.model import UnblockError
from ..nodes.profile import encrypted, proven
from . import sites
from .jobs import blocking, job
from .steps import _surely


def _site(text):
    if len(text) > 2048:
        raise UnblockError('invalid_domain')
    names = sites.clean([text])
    if len(names) != 1 or not public_nodes.public_host(names[0]):
        raise UnblockError('invalid_domain')
    return names[0]


class _Through(sites.Through):
    async def _open(self, ip, port, timeout):
        # A redirect can name a local service, which has a direct rule even in all-sites mode.
        if not public_nodes.public_host(ip) or port != 443:
            return 'refused', None
        return await super()._open(ip, port, timeout)


def _current(service, *, changing):
    connection = service.connection
    if not connection.steady():
        raise UnblockError('not_running')
    settings, loaded = connection.settings, connection.extras or {}
    if (settings.get('without_server') or connection.door or settings['mode'] != 'all'
            or loaded.get('mode', 'all') != 'all' or loaded.get('direct_apps')):
        raise UnblockError('shield_on')
    if service.auto.running or service.sites.busy:
        raise UnblockError('busy')
    current = connection.session.state()['current']
    if not current:
        raise UnblockError('not_running')
    if changing:
        if (settings['chain'] or settings.get('pairs') or settings.get('only') in ('tor', 'double', 'sealed')
                or any(wish['shield'] != 'one' for wish in (settings, service.promise.options(), service.options()))
                or any(tool.node and tool.node.key[:16] == current['id'] for tool in list(service.tools.values()))):
            raise UnblockError('shield_on')
        if service.private.get('selected') or settings['strategy'] == 'manual':
            raise UnblockError('invalid_selection')
    return current


async def _finish(work):
    """Do not release the connection lock while the core still has a temporary configuration."""
    task = asyncio.ensure_future(work)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await _surely(task)
        raise


async def _ask(network, names, seconds):
    try:
        async with asyncio.timeout(seconds):
            return await sites.visits(network, names, seconds)
    except TimeoutError:
        return dict.fromkeys(names, 'site_unreachable')


def _beside(session, nodes, names, stopped):
    """Only the check can use the guest logins. No program changes its server yet."""
    async def check(rows):
        if stopped():
            return []
        answers = await asyncio.gather(*(_ask(_Through(port, (user, password)), names, 4)
                                         for _, port, user, password in rows))
        return [(way[0], found) for (way, *_), found in zip(rows, answers)]
    return session.beside([(node,) for node in nodes], lambda rows: asyncio.run(check(rows)))


def _candidates(service, previous, settings):
    connection = service.connection
    nodes = connection.candidates(settings)
    tools = {tool.node.key for tool in list(service.tools.values()) if tool.node}
    # A shared WireGuard account would take the running server's replies away.
    used = {controller._wg_key(previous)} - {None}
    for node in nodes:
        if node.key == previous.key or node.key in tools or controller._wg_key(node) in used:
            continue
        if node.source != 'personal' and (not settings['allow_public'] or not settings.get('once')
                                           and not service.options()['allow_public']
                                           or previous.source == 'personal' and not service.guard.may()):
            continue
        if previous.source == 'personal' or encrypted(previous):
            if node.source != 'personal' and not encrypted(node):
                continue
        if key := controller._wg_key(node):
            used.add(key)
        yield node


@job('sites.retry', key='sites', site=str)
async def retry(service, job, site):
    """Try another permitted server for one site, without changing the person's list or saved choice."""
    site, connection = _site(site), service.connection
    previous = _current(service, changing=True)
    session, generation, here = connection.session, connection.generation, service.exits.here()
    settings = dict(connection.settings)
    old = service.find(previous['id'])
    names = tuple(dict.fromkeys((site, *service.sites.wanted(settings))))

    def changed():
        if (job.stopped() or generation != connection.generation or session is not connection.session
                or here != service.exits.here() or settings != connection.settings or service.auto.running
                or service.private.get('selected') or service.promise.options()['shield'] != 'one'
                or (session.state()['current'] or {}).get('id') != previous['id']):
            raise UnblockError('cancelled')

    async with connection._turn:
        changed()
        before = await _ask(_Through(session.port, session.credentials()), [site], 4)
        changed()
        service.sites.note(old, before)
        result = dict(site=site, previous=previous['id'], before=before[site], current=previous['id'],
                      changed=False, code='no_other_server')
        nodes = list(_candidates(service, old, settings))
        nodes.sort(key=lambda node: (node.source != 'personal', not proven(node)))
        nodes = service.sites._nearest(nodes, settings['country'], sites=names)[:18]
        end = time.monotonic() + 15
        for start in range(0, len(nodes), 6):
            changed()
            if time.monotonic() >= end:
                break
            part = nodes[start:start + 6]
            if service.exits.needed(settings):
                if service.auto.known_address() is None:
                    raise UnblockError('address_unknown')
                part = await connection._proven(part, connection.options(settings, connection.bypass_port(), part))
            await blocking(service.shield.met.ask, part)
            changed()
            answers = await _finish(blocking(_beside, session, part, names, job.stopped))
            changed()
            if answers is None:
                raise UnblockError('cancelled')
            for node, found in answers:
                service.sites.note(node, found)
            await blocking(service.opened.learn, answers)
            good = [node for node, found in answers if all(name in found and found[name] is None for name in names)]
            if not good:
                continue
            changed()
            eligible = {node.key for node in _candidates(service, old, settings)}
            good = [node for node in good if node.key in eligible]
            if not good:
                continue
            state = await _finish(connection.swap(good, settings, changed))
            result.update(current=state['id'], changed=True, code=None)
            return result
        return result


class _SampleStream(sites.diagnose_net._Stream):
    """Limit TLS as well as HTTP, including a peer that never finishes its handshake."""

    async def _receive(self):
        if self.total >= 192 * 1024:             # One read adds at most 64 KiB.
            raise ConnectionResetError
        return await super()._receive()

    async def _write(self, data):
        if self.total + len(data) > 256 * 1024:
            raise ConnectionResetError
        await super()._write(data)


class _Sample(_Through):
    stream = _SampleStream


async def _sample(network, site, request):
    start, status, code = time.monotonic(), 0, 'site_unreachable'
    try:
        async with asyncio.timeout(4):
            seen = await network.visit(site, 443, site, timeout=3, ask=request)
            code = sites.judge(seen)
            if seen.http is not None:
                status = seen.http.status
                if request is sites._SEARCH and seen.http.found and seen.tls == 'ok':
                    code = 'site_captcha'
    except OSError:
        pass
    return round((time.monotonic() - start) * 1000), status, code


def _peers(service, ident):
    """Recent successful checks on this network. Different ports of a single host count once."""
    now, peers = time.time(), {}
    current = service.find(ident)
    for entry, _ in service.entries():
        row = entry.check
        if (entry.enabled and entry.node.server != current.server and row and row['ok']
                and 0 <= now - row['at'] <= 120 and type(row['delay']) is int and 0 <= row['delay'] <= 60000):
            peers[entry.node.server] = row['delay']
    return list(peers.values())


def _cause(target, reference, peers):
    """Only a slow reference shared by other servers points to the local network."""
    elapsed, _, code = target
    control, _, failed = reference
    if code in sites.blocked_sites.REFUSALS or code == 'site_error':
        return 'site'
    if not failed and (code or elapsed > max(750, 2 * control)):
        return 'site'
    if failed and not code and elapsed < 750:
        return 'unknown'
    if failed or control >= 750:
        if peers and min(peers) < 500:
            return 'server'
        if len(peers) >= 2 and min(peers) >= 750:
            return 'network'
    return 'unknown'


@job('sites.slow', key='sites', site=str)
async def slow(service, job, site):
    """One small sample of the site and one reference through the same connection. No redirects or retries."""
    site, connection = _site(site), service.connection
    current = _current(service, changing=False)
    ident, session, generation = current['id'], connection.session, connection.generation
    here = service.exits.here()
    async with connection._turn:
        network = _Sample(session.port, session.credentials())
        request = sites._SEARCH if sites._site_id(site) == 'google_search' else sites.diagnose_net.Ask()
        control = ('www.gstatic.com', '/generate_204') if site != 'www.gstatic.com' else ('www.cloudflare.com', '/')
        async with asyncio.TaskGroup() as group:
            target = group.create_task(_sample(network, site, request))
            reference = group.create_task(_sample(network, control[0], sites.diagnose_net.Ask(control[1], 'HEAD')))
        if (connection.generation != generation or service.exits.here() != here
                or (session.state()['current'] or {}).get('id') != ident):
            raise UnblockError('cancelled')
        peers = [] if connection.settings.get('pairs') or connection.settings['chain'] else await blocking(
            _peers, service, ident)
        measured, baseline = target.result(), reference.result()
        return dict(code=_cause(measured, baseline, peers), site_ms=measured[0], status=measured[1],
                    reference_ms=baseline[0], other_ms=min(peers, default=-1), peers=len(peers))
