"""Actions of the Apple section of Phone and other devices."""
from __future__ import annotations

import asyncio
import secrets

from ..nodes.model import UnblockError
from ..service.jobs import ACTIONS, action, perform, read


def _singbox(url):
    from . import iphone_profiles, share

    link = iphone_profiles.singbox_import_url(url)
    return dict(url=url, qr_svg=share.qr_svg(link))


@action('share.apple', local=True)
def apple_options(service):
    """No connection, network probe, public-server consent or listener just for opening the card."""
    from ..nodes.public_nodes import FRESH_URL

    result = _singbox(FRESH_URL.rsplit('/', 1)[0] + '/iphone.json')
    result['devices'] = []
    if 'ikev2.devices' in ACTIONS and 'ikev2.profile' in ACTIONS:
        try:
            rows = perform(service, *read(dict(action='ikev2.devices')))['devices']
        except UnblockError:
            return result  # The optional server has no saved plan yet.
        result['devices'] = [row['name'] for row in rows if row['platform'] in ('iphone', 'ipad', 'mac')]
    return result


def _direct_allowed(service):
    from ..service.promise import DIRECT, may_be_open

    view = service.connection.view()
    return (may_be_open(service.promise.options(), DIRECT, False) and not view['kill_switch']
            and view['way'] not in ('double', 'sealed', 'chain') and (view['current'] or {}).get('tool') != 'tor')


def _check_connection(service, direct):
    from ..service.devices import _upstream

    # Protection itself may have paused the upstream while it looks for another server.
    if direct and not _direct_allowed(service):
        raise UnblockError('shield_on')
    upstream = _upstream(service)
    if not upstream:
        raise UnblockError('not_running')
    if not upstream[1]:
        raise UnblockError('invalid_mode')


def _offer(service, file, place, prepare=None):
    from ..service.jobs import blocking
    from ..service.tools import Tool
    from .apple import ProfilePage

    def ensure_current():
        if service.tools.get('apple') is not tool or page.status()['state'] != 'opened':
            raise UnblockError('cancelled')

    def check(peer, original):
        from ..service.files import _place

        if _place(False) != place:
            raise UnblockError('address_changed')
        # The window may have withdrawn the code while the OS was looking up the network.
        ensure_current()
        return prepare(peer, page, ensure_current) if prepare else original

    page = ProfilePage(file, prepare=check, **place)
    expiry = None

    async def close():
        if expiry:
            expiry.cancel()
        await blocking(page.close)

    def view():
        status = page.status()
        return dict(delivery=page.delivery, state=status['state'], seconds=status['seconds'],
                    running=status['state'] in ('waiting', 'opened'))

    async def hold():
        nonlocal expiry
        # Another window can replace the tool while its predecessor is shutting down.
        while 'apple' in service.tools:
            await service.drop('apple')
        await service.hold('apple', tool)
        # An abandoned window cannot keep the service awake after the listener expires.
        loop = asyncio.get_running_loop()
        expiry = loop.call_later(view()['seconds'] + 10, lambda: loop.create_task(_close(service, page.delivery)))

    tool = Tool(view, close)
    try:
        page.start()
        result = dict(delivery=page.delivery, qr_svg=page.qr_svg(), fingerprint=page.fingerprint,
                      address=page.address, seconds=view()['seconds'])
        service.loop.run(hold(), 10)
        return result
    except BaseException:
        page.close()
        raise


async def _close(service, delivery):
    """A late response from a closed panel must never cancel a newer QR."""
    tool = service.tools.get('apple')
    if tool and tool.view()['delivery'] == delivery:
        await service.drop('apple')
        return tool.view()['state']
    return 'expired'


@action('share.apple_close', delivery=str)
def apple_close(service, delivery):
    return dict(state=service.loop.run(_close(service, delivery), 10))


@action('share.apple_wifi', ssid=str, password=str, direct=(bool, False))
def apple_wifi(service, ssid, password, direct):
    from ..service import devices, files
    from . import apple, ios_profile

    apple.check_wifi(ssid, password)
    _check_connection(service, direct)
    place = files._place(False)
    existing = devices._running(service)

    def prepare(peer, page, ensure_current):
        # A cancelled or expired code must not start sharing or leave a saved invitation.
        _check_connection(service, direct)
        if devices._running(service) is not existing:
            raise UnblockError('address_changed')
        ensure_current()
        previous = service.private.get('home')
        proxy = devices._open(service, 0, False)
        code = f'wifi{int(direct)}_' + secrets.token_urlsafe(24)

        async def finish(whole):
            if devices._running(service) is not proxy:
                raise UnblockError('not_running')
            try:
                if whole:
                    _check_connection(service, direct)
                    proxy.admit_profile(code, peer)
                    proxy.profile_direct = lambda: _direct_allowed(service)
            finally:
                # Only undo an unused listener created for this transfer.
                if existing is None and not (proxy.devices or proxy.token or proxy.asking):
                    try:
                        service.private.set(home=previous)
                    finally:
                        await service.drop('wifi')

        # A failed write must leave the previous PAC registration intact.
        page.complete = lambda whole: service.loop.run(finish(whole), 5)
        ensure_current()
        _check_connection(service, direct)
        if proxy.host != place['host']:
            raise UnblockError('address_changed')
        if peer not in proxy.devices:
            proxy._full()
        body = apple.wifi_profile(ssid, password, f'{proxy.address}/{code}.pac', direct=direct)
        return ios_profile.as_file(body, 'wifi')

    return _offer(service, ios_profile.as_file(b'', 'wifi'), place, prepare)


@action('share.apple_ikev2', profile=(str, None), device=(str, None))
def apple_ikev2(service, profile, device):
    from ..service.files import _place
    from .apple import ikev2_file

    if (profile is None) == (device is None):
        raise UnblockError('invalid_request')
    if device is not None:
        if 'ikev2.profile' not in ACTIONS or not 1 <= len(device) <= 128:
            raise UnblockError('invalid_selection')
        # Keep the optional server's credentials out of the desktop response.
        request = dict(action='ikev2.profile', device=device, always=False, all_traffic=True)
        profile = perform(service, *read(request))['file']['content']
    return _offer(service, ikev2_file(profile), _place(False))
