"""Actions for the other devices at home: several iPhones, a television, a console, a router.

They use the connection of this computer over `share_home.WifiProxy`. It stays on until the person turns it off
and comes back with the application, because nobody wants to type an address on a television every evening.
A router takes a file instead, see `ROUTERS` in `share`, and needs no computer afterwards.
"""
from __future__ import annotations

from contextlib import suppress

from ..nodes.model import UnblockError
from .files import _place
from .jobs import action, blocking, job
from .tools import Tool, through


def _upstream(service):
    """What `WifiProxy` lends: the local port, and whether every site goes through a server."""
    view = service.shield.shown(service.connection.view())
    return (view['port'], view['mode'] == 'all' and view['way'] != 'without_server') if (
        view['phase'] == 'connected' and view['port']) else None


def _running(service):
    tool = service.tools.get('wifi')
    return tool.proxy if tool is not None and tool.view()['running'] else None


def _make(service, saved, minutes, place, accepted):
    from ..sharing import apple_actions
    from ..sharing.share_home import PORTS, WifiProxy

    def fits():
        """The same address in a network of strangers is not this home."""
        with suppress(UnblockError):
            return _place(accepted)['host'] == place['host']
        return False

    def changed():
        if minutes is None:
            with suppress(UnblockError):        # A full disk must not cost the phone its answer.
                service.private.set(home=dict(proxy.memory(), on=True, accepted=accepted))
    port = saved.get('port')
    ports = (port, *PORTS) if type(port) is int and 1024 <= port <= 65535 else PORTS
    proxy = WifiProxy(lambda: _upstream(service), minutes=minutes, ports=ports, saved=saved, changed=changed,
                      fits=fits, **place)
    # A restored profile has the same consent bit, but the live protection may have changed.
    proxy.profile_direct = lambda: apple_actions._direct_allowed(service)
    proxy.accepted = accepted
    return proxy


async def _keep(service, proxy, wait=False):
    await service.drop('wifi')          # It may hold the very port that the devices know.
    await proxy.start(wait)
    tool = Tool(proxy.view, proxy.close)
    tool.proxy = proxy
    await service.hold('wifi', tool)


def _open(service, minutes, accept_public):
    """The running proxy, or a new one that knows the devices of the last time."""
    if not 0 <= minutes <= 720:
        raise UnblockError('invalid_lifetime')
    if _upstream(service) is None:
        raise UnblockError('not_running')
    proxy = _running(service)
    accept_public = accept_public or proxy is not None and proxy.accepted
    place = _place(accept_public)
    if proxy is not None and proxy.open and proxy.host == place['host'] and not minutes:
        return proxy
    saved = proxy.memory() if proxy is not None else service.private.get('home', {})
    if (saved.get('host'), saved.get('network')) != (place['host'], place['network']):
        # Another network, even one with the same numbers: its addresses belong to other devices. Everybody asks again.
        saved = dict(port=saved.get('port'))
    proxy = _make(service, saved, minutes or None, place, accept_public)
    service.loop.run(_keep(service, proxy), 20)
    return proxy


@action('share.wifi', minutes=(int, 0), accept_public=(bool, False))
def share_wifi(service, minutes, accept_public):
    """Lend the connection of this computer to one more iPhone, without an application on it.

    Each phone has a code of its own, and those that came earlier stay. Without `minutes` it lasts until it is
    turned off.
    """
    from ..sharing import share
    proxy = _open(service, minutes, accept_public)

    async def invite():
        return proxy.invite()
    url = service.loop.run(invite(), 5)
    return dict(url=url, qr_svg=share.qr_svg(url), minutes=minutes, address=f'{proxy.host}:{proxy.port}')


@action('share.home', accept_public=(bool, False))
def share_home(service, accept_public):
    """The same for a console or a television: it takes an address and a port, and asks by itself."""
    proxy = _open(service, 0, accept_public)
    return dict(host=proxy.host, port=proxy.port)


def _with(service, change):
    proxy = _running(service)
    if proxy is None:
        raise UnblockError('not_running')
    service.loop.run(change(proxy), 10)


@action('share.allow', address=str)
def share_allow(service, address):
    """Let in the device that has asked from this address."""
    async def change(proxy):
        proxy.allow(address)
    _with(service, change)


@action('share.forget', address=str)
def share_forget(service, address):
    """Take the access away again, or answer no to a device that has asked."""
    _with(service, lambda proxy: proxy.remove(address))


@action('share.wifi_stop')
def share_wifi_stop(service):
    """Turn it off for every device. The number of the port is kept, the devices are forgotten."""
    port = service.private.get('home', {}).get('port')
    service.private.set(home=dict(port=port) if port else None)
    service.loop.soon(service.drop('wifi'), 5)


async def come_back(service):
    """After a restart of the application the devices at home go on without a new setup, once it is connected."""
    saved = service.private.get('home', {})
    if not saved.get('on') or not (saved.get('devices') or saved.get('codes')):
        return
    with suppress(UnblockError, KeyError, TypeError, ValueError):
        place = dict(host=saved['host'], network=saved['network'])
        proxy = await blocking(_make, service, saved, None, place, saved.get('accepted') is True)
        if 'wifi' not in service.tools:
            await _keep(service, proxy, wait=True)


# Install Workbench VPN on an Android phone by cable --------------------------

def _clear_cable_confirm(service):
    service._cable_confirm = None
    with service.confirm._lock:
        service.confirm._plans.pop('cable', None)


@action('cable.status')
def cable_status(service):
    """Inspect a connected USB Android phone without downloading anything."""
    from proxy_workbench.vpn.devices import cable_install

    result = cable_install.probe()
    if result.state != 'ready' or result.plan is None:
        _clear_cable_confirm(service)
        return result.public()
    signature = result.plan.signature
    cached = getattr(service, '_cable_confirm', None)
    token = None
    if cached and cached[0] == signature:
        with service.confirm._lock:
            saved = service.confirm._plans.get('cable')
            if saved is not None and saved[0] == cached[1] and service.confirm._clock() < saved[1]:
                token = cached[1]
    if token is None:
        token = service.confirm.issue('cable', result.plan)
        service._cable_confirm = (signature, token)
    return dict(result.public(), confirm=token)


@job('cable.install', key='cable', confirm=(str, None))
async def cable_install_job(service, job, confirm):
    """Download, verify and install the matching release APK on the confirmed USB phone."""
    from proxy_workbench.vpn.devices import cable_install
    from ..sharing import handoff

    plan = service.confirm.take('cable', confirm)
    service._cable_confirm = None
    job.progress(1, 4)
    if job.stopped():
        raise UnblockError('cancelled')
    sources = handoff.mirrors(plan.version)
    found = await handoff.download(plan.apk_name, sources, handoff.fetcher(through(service)))
    if job.stopped():
        raise UnblockError('cancelled')
    apk_bytes = await blocking(found.item.read)
    job.progress(2, 4)
    await blocking(cable_install.verify_apk_bytes, apk_bytes, abi=plan.abi)
    if job.stopped():
        raise UnblockError('cancelled')
    return await blocking(cable_install.install_apk, plan, apk_bytes,
                          progress=lambda done: job.progress(done, 4))
