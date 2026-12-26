"""Actions of the Apple section of Phone and other devices."""
from __future__ import annotations

import secrets

from ..nodes.model import UnblockError
from ..service.jobs import action


def _singbox(url):
    from . import iphone_profiles, share

    link = iphone_profiles.singbox_import_url(url)
    return dict(url=url, qr_svg=share.qr_svg(link))


@action('share.apple', local=True)
def apple_options(service):
    """No connection, network probe, public-server consent or listener just for opening the card."""
    from ..nodes.public_nodes import FRESH_URL

    return _singbox(FRESH_URL.rsplit('/', 1)[0] + '/iphone.json')


@action('share.apple_local')
def apple_local(service):
    """Use the same checked public pool and renewable address as the other phone clients."""
    from ..service import files

    place = files._place(False)
    _, export = files._export(service, [], 'sing-box', group='strangers', limit=files._RENEWED)
    if export.count < 2:
        raise UnblockError('no_working_node')
    feed = service.loop.run(files._renewing(service, place), 20)
    return _singbox(feed.url('sing-box'))


def _direct_allowed(service):
    from ..service.promise import DIRECT, may_be_open

    view = service.connection.view()
    return (may_be_open(service.promise.options(), DIRECT, False) and not view['kill_switch']
            and view['way'] not in ('double', 'sealed') and (view['current'] or {}).get('tool') != 'tor')


def _check_connection(service, direct):
    from ..service.devices import _upstream

    upstream = _upstream(service)
    if not upstream:
        raise UnblockError('not_running')
    if not upstream[1]:
        raise UnblockError('invalid_mode')
    if direct and not _direct_allowed(service):
        raise UnblockError('shield_on')


def _offer(service, file, place, admit=None):
    from ..service.jobs import blocking
    from ..service.tools import Tool
    from .apple import ProfilePage

    def check(peer):
        from ..service.files import _place

        if _place(False) != place:
            raise UnblockError('address_changed')
        if admit:
            admit(peer)

    page = ProfilePage(file, admit=check, **place)

    async def close():
        await blocking(page.close)

    def view():
        status = page.status()
        return dict(delivery=page.delivery, state=status['state'], seconds=status['seconds'],
                    running=status['state'] in ('waiting', 'opened'))

    page.start()
    try:
        result = dict(delivery=page.delivery, qr_svg=page.qr_svg(), fingerprint=page.fingerprint,
                      address=page.address, seconds=view()['seconds'])
        service.loop.run(service.hold('apple', Tool(view, close)), 10)
        return result
    except BaseException:
        page.close()
        raise


@action('share.apple_close', delivery=str)
def apple_close(service, delivery):
    """A late response from a closed panel must never cancel a newer QR."""
    async def close():
        tool = service.tools.get('apple')
        if tool and tool.view()['delivery'] == delivery:
            await service.drop('apple')

    service.loop.run(close(), 10)


@action('share.apple_wifi', ssid=str, password=str, direct=(bool, False))
def apple_wifi(service, ssid, password, direct):
    from ..service import devices, files
    from . import apple, ios_profile

    apple.check_wifi(ssid, password)
    _check_connection(service, direct)
    place = files._place(False)
    proxy = devices._open(service, 0, False)
    if proxy.host != place['host']:
        raise UnblockError('address_changed')
    code = f'wifi{int(direct)}_' + secrets.token_urlsafe(24)
    body = apple.wifi_profile(ssid, password, f'{proxy.address}/{code}.pac', direct=direct)

    def admit(peer):
        async def pair():
            _check_connection(service, direct)
            if devices._running(service) is not proxy:
                raise UnblockError('not_running')
            proxy.profile_direct = lambda: _direct_allowed(service)
            proxy.admit_profile(code, peer)

        service.loop.run(pair(), 5)

    return _offer(service, ios_profile.as_file(body, 'wifi'), place, admit)


@action('share.apple_ikev2', profile=str)
def apple_ikev2(service, profile):
    from ..service.files import _place
    from .apple import ikev2_file

    return _offer(service, ikev2_file(profile), _place(False))
