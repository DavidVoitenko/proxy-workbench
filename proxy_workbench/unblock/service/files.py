"""Actions that hand keys and files over: a phone, a file without internet, uploads and the core itself."""
from __future__ import annotations

import asyncio
import base64
from contextlib import contextmanager, suppress
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from proxy_workbench.base.held import BRIEF, patiently
from proxy_workbench.base.startup_help import disk_full
from ..nodes.model import UnblockError, unique
from .jobs import Reported, action, blocking, code_of, job
from .tools import Tool, agreed, local_path, stopper, through


# To a phone -------------------------------------------------------------------

PHONE = 'workbench-vpn'                         # the Android application of this project
#: What `OpenNodes.java` accepts. A proxy does not encrypt, so the phone takes `_PROXY_KINDS` only from the person.
_PHONE_KINDS = ('anytls', 'http', 'hysteria2', 'openvpn', 'shadowquic', 'socks5', 'ss', 'sudoku', 'trojan', 'trusttunnel', 'tuic',
                'vless', 'vmess', 'wireguard')
_PROXY_KINDS = ('http', 'socks5')
_CODES_RESERVE = 15                             # more would be a series of codes that nobody scans to the end


def phone_app():
    """Our application as a row of the list. It is installed from the file of the current release."""
    from proxy_workbench.base import branding
    name = f'workbench-vpn-{branding.PRODUCT_VERSION}-android-arm64.apk'
    return dict(id=PHONE, name='Workbench VPN', platform='android', format='pwbpool', kinds=list(_PHONE_KINDS),
                install_url=f'{branding.PROJECT_URL}/releases/download/v{branding.PRODUCT_VERSION}/{name}',
                source=branding.PROJECT_URL, one_tap=False)


@lru_cache(maxsize=64)
def _install_qr(address):
    from ..sharing import share
    return share.qr_svg(address) if share.qr_fits(address) else None


@action('share.clients')
def share_clients(service):
    """One row per application and system, ours first. An application of several systems gets `name@system` as its id.

    `install_qr` is a code of the download page for the camera of the phone. `proof` says which version has opened a page
    with a key of ours, and when.
    """
    from ..sharing import app_proof, share
    rows = [phone_app(), *share.clients()]
    several = {row['id'] for row in rows if sum(other['id'] == row['id'] for other in rows) > 1}
    return dict(clients=[dict(row, id=f'{row["id"]}@{row["platform"]}' if row['id'] in several else row['id'],
                              install_qr=_install_qr(row['install_url']), proof=app_proof.of(row['id'], row['platform'])) for row in rows])


def _asked(service, ids):
    """The servers with these ids that may leave this computer now."""
    nodes = [service.find(ident) for ident in dict.fromkeys(ids)]
    if nodes and not (nodes := service.shield.unseen(nodes)):
        raise UnblockError('shield_on')
    return nodes


def _chosen(service, ids, spare=()):
    """What to hand over, `spare` servers included, and the keys left out as `share` names them.

    A running Tor or tunnel answers only on this computer. Alone it is refused, unless something else goes along.
    """
    from ..nodes.profile import is_local
    nodes = _asked(service, ids)
    local = [node for node in nodes if is_local(node.server)]
    if local and len(local) == len(nodes) and not spare:
        raise UnblockError('local_only', local[0].key[:16])
    return ([node for node in nodes if not is_local(node.server)] + list(spare),
            [dict(id=node.key[:16], code='local_only') for node in local])


def _strangers(service):
    """Whether the person agreed to servers of strangers: for everything, or with `share.agree` for a phone only."""
    return service.options()['allow_public'] or service.private.get('phone_public') is True


@action('share.agree', consent=(bool, False))
def share_agree(service, consent):
    """The yes to servers and proxies of strangers on a phone.

    The option `allow_public` stays as it is: with it the computer itself, which may have a key of its own,
    would begin to connect through strangers.
    """
    agreed(consent)
    service.private.set(phone_public=True)


def _reserved(service, wanted, limit=None):
    """Servers of the reserve for somebody else. They are strangers' servers there too, and are marked as such."""
    if not wanted:
        return []
    agreed(service.options()['allow_public'])
    nodes = service.reserve.nodes()[:limit]
    if not nodes:
        raise UnblockError('reserve_empty')
    return nodes


def _for_phone(service, ids, reserve):
    """Codes that our Android application joins. They are readable keys: only for a screen shown face to face."""
    from ..sharing import handoff, share
    from ..nodes import profile
    allowed, nodes, skipped = _strangers(service), [], []
    for node in _asked(service, ids):
        code = ('public_nodes_need_consent' if node.source == 'public' and not allowed else
                'local_only' if profile.is_local(node.server) else
                'unsupported_node' if node.kind not in _PHONE_KINDS or node.source == 'public' and node.kind in _PROXY_KINDS
                else None)
        if code:
            skipped.append(dict(id=node.key[:16], code=code))
        else:
            nodes.append(node)
    nodes += _reserved(service, reserve, _CODES_RESERVE)
    codes = [share.qr_svg(text) for text in handoff.qr_chunks(handoff.pack_nodes(nodes))] if nodes else []
    return dict(client=PHONE, format='pwbpool', count=len(nodes), links=None, deeplink=None, file=None, skipped=skipped,
                qr_svg=codes[0] if len(codes) == 1 else None, codes=codes if len(codes) > 1 else None)


# Whose servers a phone can get. `strangers` are the next three together, the best first.
GROUPS = ('own', 'strangers', 'servers', 'proxies', 'reserve')
_FIXED, _RENEWED = 15, 40                       # servers in one tap, and in a list that an application downloads
_HOUR = 3600                                    # servers of strangers die fast: an older test says little


def _title():
    """Karing and Clash Mi refuse a second list with the name of the first."""
    return time.strftime('Workbench %d.%m %H:%M')


def _group(service, group):
    """Nodes of one group, the best first. Strangers' servers only after the consent, and only those that answered."""
    if group not in GROUPS:
        raise UnblockError('invalid_request')
    if group == 'own':
        nodes = service.usable(False, ordered=False)
        if not nodes:
            raise UnblockError('no_nodes')
        return nodes
    agreed(_strangers(service), 'public_nodes_need_consent')
    live, current, now = [], (service.connection.view()['current'] or {}).get('id'), time.time()
    for row in service.rows() if group != 'reserve' else ():
        if (row['source'] == 'public' and row['enabled'] and row['last'] and row['last']['ok']
                and group in ('strangers', 'proxies' if row['group'] == 'found' else 'servers')):
            live.append((row['id'] != current, now - row['last']['at'] > _HOUR, row['last']['latency_ms'] or 1e9,
                         row['id']))
    nodes = [service.find(ident) for *_, ident in sorted(live)]
    if group in ('strangers', 'reserve'):
        nodes += service.reserve.nodes()
    nodes = service.shield.unseen(nodes)
    if not nodes:
        raise UnblockError({'proxies': 'no_free_proxies', 'reserve': 'reserve_empty'}.get(group, 'no_working_node'))
    return unique(nodes)                        # A server that has worked is in the reserve too.


def _advice(nodes, system='ios', country=None):
    """Applications for these nodes, the best first. For several nodes that is one that takes them with one tap."""
    from ..sharing import ios_profile, share
    nodes = nodes[:_FIXED]

    def slow(row):
        item = share.client(row['id'])
        return not (item.many and sum(share.tappable(item, node) if item.taps else True for node in nodes) > 1)
    rows = ios_profile.recommend(nodes, system, country=country)
    return sorted(rows, key=slow) if len(nodes) > 1 else rows


def _best(nodes, country=None, takes=lambda item: True):
    """The application to begin with on an iPhone."""
    from ..sharing import share
    for row in _advice(nodes, country=country):
        if takes(share.client(row['id'])):
            return row['id']
    raise UnblockError('nothing_supported')


def _taken(item, nodes, limit):
    """The first servers that the application can use, or the first ones when it can use none, for the reason."""
    from ..sharing import share
    found = [node for node in nodes if share.refusal(item, node) is None][:limit] or nodes[:limit]
    if item.taps and limit == _FIXED:       # Fewer servers with one tap are worth more than a file with all of them.
        links = [node for node in nodes if share.tappable(item, node)]
        for size in range(min(limit, len(links)), max(0, min(2, len(links) - 1)), -1):
            if share.export(links[:size], item.id, allow_public=True).deeplink:
                return links[:size]
    return found


def _export(service, ids, client, *, group=None, subscription=None, country=None, limit=_FIXED, version=None):
    """The chosen nodes and what one application needs: keys by id, a group, or the address of a subscription."""
    from ..sharing import share
    if bool(ids) + (group is not None) + (subscription is not None) > 1:
        raise UnblockError('invalid_request')
    if subscription is not None:
        address = service.store.secret_url(subscription)
        nodes = service.store.nodes(subscription=subscription)
        name = client.partition('@')[0] if client else _best(nodes, country, share.reads_any_list)
        return nodes, share.export_address(address, name, title=_title(), count=len(nodes))
    nodes = _group(service, group) if group else _asked(service, ids)
    if not nodes:
        raise UnblockError('no_nodes')
    name = client.partition('@')[0] if client else _best(nodes, country)
    if group and name in share.CLIENTS:
        nodes = _taken(share.client(name), nodes, limit) if group != 'own' else nodes
    return nodes, share.export(nodes, name, allow_public=_strangers(service), title=_title(), version=version)


@job('share.find', key='proxies', consent=(bool, False), want=(int, _FIXED))
async def share_find(service, job, consent, want):
    """Working servers of strangers for a phone, when the person has no key. What was tested lately is enough."""
    from .actions import public_collect
    agreed(consent)
    if not 1 <= want <= 100:
        raise UnblockError('invalid_limit')
    share_agree(service, consent)
    if (fresh := _fresh(service, _HOUR // 2)) >= want:
        return dict(count=fresh)
    if service.limits():                    # Nothing new can be downloaded here. The reserve is for this network.
        if not service.reserve.nodes():
            raise UnblockError('whitelist_only')
        return dict(count=len(service.reserve.nodes()))
    if not service.core()['installed']:
        await blocking(install_core, service, job)
    await public_collect(service, job, True, False)
    if not (count := await _tested(service, job, want)):
        raise UnblockError('no_working_node')
    return dict(count=count)


def _fresh(service, seconds):
    """How many servers of strangers have answered lately."""
    return sum(entry.node.source == 'public' and entry.enabled and bool(entry.check) and entry.check['ok']
               and time.time() - entry.check['at'] < seconds for entry, _ in service.entries())


async def _tested(service, job, want, only='public'):
    """Test the saved servers of strangers, those that worked before first, until `want` of them work."""
    from ..connection import controller
    nodes = await blocking(service.usable, True, ordered=False, only=only)
    job.progress(0, len(nodes))
    url = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
    spoken = {}
    try:
        rows = await blocking(controller.check, service.data, nodes, want=want, cancelled=job.stopped,
                              on_result=lambda row: job.progress(job.done + 1), spoken=spoken, **url)
    finally:
        await blocking(service.shield.met.ask, list(spoken.values()))
    await blocking(service.remember, [row for row in rows if row.ok or row.code != 'not_checked'])
    return sum(row.ok for row in rows)


def _keep_fresh(service, tool):
    """An address alone renews nothing, so the servers behind it are tested every hour while the list is on."""
    from .actions import public_collect
    if time.monotonic() < tool.due or service.connection.captured() or service.limits():
        return

    async def again(job):
        count = await _tested(service, job, _RENEWED, 'found')      # Free proxies are found by another search.
        if service.usable(True, only='public'):
            servers = await _tested(service, job, _RENEWED)
            if servers < _FIXED:                # The saved ones have died out.
                await public_collect(service, job, True, False)
                servers = await _tested(service, job, _RENEWED)
            count += servers
        tool.due = time.monotonic() + _HOUR
        return dict(count=count)
    tool.due = time.monotonic() + _HOUR // 6    # for a failure and for another search that runs now
    with suppress(UnblockError):
        service.jobs.start('share.find', again, key='proxies')


@action('share.advise', ids=(list, []), group=(str, None), system=(str, 'ios'), country=(str, None))
def share_advise(service, ids, group, system, country):
    """Applications for these keys, the best first. `country` is the store of the phone, two letters."""
    from ..sharing import ios_profile
    if system not in ('ios', 'android', 'desktop') or country is not None and not (len(country) == 2 and country.isalpha()):
        raise UnblockError('invalid_request')
    nodes = _group(service, group) if group else _asked(service, ids)
    if not nodes:
        raise UnblockError('no_nodes')
    return dict(clients=[dict(row, install_qr=_install_qr(row['url']), updates=ios_profile.renews(row['id']))
                         for row in _advice(nodes, system, country)])


@action('share', ids=(list, []), client=(str, None), reserve=(bool, False), group=(str, None), subscription=(str, None),
        country=(str, None))
def share_nodes(service, ids, client, reserve, group, subscription, country):
    """Keys for one application on a phone. The reply holds them, because the person asked for exactly that.

    `subscription` gives the address itself: the phone then renews the keys without this computer.
    """
    from ..sharing import share
    if client and client.partition('@')[0] == PHONE:
        if group is not None or subscription is not None:
            raise UnblockError('invalid_request')
        return _for_phone(service, ids, reserve)
    if reserve:
        raise UnblockError('invalid_request')   # Use `group`, which says whose servers these are.
    try:
        nodes, export = _export(service, ids, client, group=group, subscription=subscription, country=country)
        return dict(export.as_dict(), strangers=any(node.source == 'public' for node in nodes))
    except UnblockError as exc:
        if exc.code != 'nothing_supported' or not ids or not client:
            raise
        item, allowed = share.client(client.partition('@')[0]), _strangers(service)
        skipped = []
        for node in (service.find(ident) for ident in dict.fromkeys(ids)):
            hidden = node.source == 'public' and not allowed
            code = 'public_nodes_need_consent' if hidden else share.refusal(item, node) or exc.detail
            skipped.append(dict(id=node.key[:16], code=code or 'unsupported_node'))
        return dict(client=item.id, format=item.format, count=0, links=None, deeplink=None, qr_svg=None, file=None,
                    skipped=skipped, strangers=False)


async def _show(service, page):
    """Open a page in the home network. It closes after the delivery or by its own clock."""
    await blocking(page.start)

    async def close():
        await blocking(page.close)

    def view():
        found = page.status()
        return dict(found, running=found['state'] in ('waiting', 'opened'))
    await service.hold('page', Tool(view, close))
    return dict(address=page.address, code=page.code, url=page.url, qr_svg=page.qr_svg(),
                fingerprint=page.fingerprint)


def _place(accept_public):
    """The home network to listen in. A network that strangers share needs a decision first."""
    from ..sharing import share_page
    from ..sharing.handoff_page import network_state
    found = share_page.addresses()
    if not found:
        raise UnblockError('no_home_network')
    state = network_state(found[0]['host'], found[0]['network'], found[0]['name'])
    if state['kind'] == 'public' and not accept_public:
        raise UnblockError('public_network', ', '.join(state['reasons']))
    return dict(host=found[0]['host'], network=found[0]['network'])


async def _renewing(service, place):
    """The address of the list that renews itself. It stays the same for the next time."""
    from ..sharing.share_home import Feed
    tool = service.tools.get('feed')
    if tool is not None and tool.feed.open and tool.feed.host == place['host']:
        return tool.feed

    def make(client, group, version=None):
        if group not in GROUPS[1:]:
            raise UnblockError('invalid_request')       # The person's own keys never travel without TLS.
        return _export(service, [], client, group=group, limit=_RENEWED, version=version)[1]
    saved = service.private.get('feed', {})
    port = saved.get('port') if type(saved.get('port')) is int and 1024 <= saved['port'] <= 65535 else 0
    feed = Feed(make, token=saved.get('token'), port=port, **place)
    await service.drop('feed')
    await feed.start()
    service.private.set(feed=dict(token=feed.token, port=feed.port))
    tool = Tool(feed.view, feed.close, refresh=lambda: _keep_fresh(service, tool))
    tool.feed, tool.due = feed, time.monotonic() + (_HOUR if _fresh(service, _HOUR) else 0)
    await service.hold('feed', tool)
    return feed


@action('share.page', ids=(list, []), client=(str, None), minutes=(int, 10), group=(str, None), subscription=(str, None),
        country=(str, None), updates=(bool, False), accept_public=(bool, False))
def share_page(service, ids, client, minutes, group, subscription, country, updates, accept_public):
    """Hand the keys to one phone over a short-lived page with a code.

    With `updates` the application takes an address instead of the servers, and renews them while this
    computer is on. Only strangers' servers may travel that way: the address has no TLS.
    """
    from ..sharing import ios_profile
    from ..sharing.share_page import SharePage
    place = _place(accept_public) if updates or accept_public or group else {}
    if updates and group not in GROUPS[1:]:
        raise UnblockError('invalid_request')
    if updates and not client:
        client = _best(_group(service, group), country, lambda item: ios_profile.renews(item.id))
    nodes, export = _export(service, ids, client, group=group, subscription=subscription, country=country)
    if updates and not ios_profile.renews(export.client.id):
        raise UnblockError('no_subscription')
    feed = service.loop.run(_renewing(service, place), 20).url(export.client.id, group) if updates else None
    page = SharePage(export, minutes=minutes, title=_title(), feed=feed,
                     strangers=any(node.source == 'public' for node in nodes), **place)
    return dict(service.loop.run(_show(service, page), 20), client=export.client.id, name=export.client.name,
                count=export.count, updates=updates, skipped=[dict(id=item.id, code=item.code) for item in export.skipped],
                strangers=any(node.source == 'public' for node in nodes))


stopper('page', 'share.page_stop')
stopper('feed', 'share.updates_stop')


@action('share.dns_profile', resolver=(str, 'cloudflare'))
def share_dns_profile(service, resolver):
    """Encrypted DNS for an iPhone as a configuration profile, and the steps to install it."""
    from ..sharing import ios_profile
    body = ios_profile.dns_profile(resolver)
    return dict(file=dict(name='encrypted-dns.mobileconfig', content=body.decode('utf-8')),
                steps=ios_profile.profile_steps())


@action('share.dns_page', resolver=(str, 'cloudflare'), minutes=(int, 10))
def share_dns_page(service, resolver, minutes):
    """The same profile on a page that the iPhone opens with its camera, because only Safari installs it."""
    from ..sharing import ios_profile
    from ..sharing.share_page import SharePage
    file = ios_profile.as_file(ios_profile.dns_profile(resolver), 'encrypted dns')
    page = SharePage(files=[file], minutes=minutes, title=f'{ios_profile.RESOLVERS[resolver]["name"]} DNS')
    return dict(service.loop.run(_show(service, page), 20), steps=ios_profile.profile_steps())


# Files from the page ----------------------------------------------------------

class Uploads:
    """One file that the page sends in parts. It exists only until it is used, replaced or forgotten.

    The name the page gives is shown and never becomes a path. The file is private and lies in the
    data folder, so a crash leaves it where the next start removes it.
    """

    PART, IDLE, RESERVE = 4 << 20, 900, 256 << 20      # bytes, seconds without a part, bytes that stay free
    LIMIT = 2 << 30                                     # a file with the installers of all systems, see `open_kit`

    def __init__(self, folder, clock=time.monotonic):
        self.folder, self._clock, self._lock = Path(folder) / 'uploads', clock, threading.Lock()
        self._id = self._path = None
        self._size = self._done = 0
        self._seen = 0.0

    def begin(self, size):
        if not 0 < size <= self.LIMIT:
            raise UnblockError('file_too_large' if size > 0 else 'empty_file')
        with self._lock:
            self._drop()
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if shutil.disk_usage(self.folder).free < size + self.RESERVE:
                raise UnblockError('disk_full')
            handle, self._path = tempfile.mkstemp(prefix='part-', dir=self.folder)      # mode 0600
            os.close(handle)
            self._id, self._size, self._done, self._seen = secrets.token_hex(16), size, 0, self._clock()
            return self._id

    def part(self, ident, offset, data):
        """Append one part. Parts come in order; a repeated or a missing one is refused, not guessed."""
        try:
            raw = base64.b64decode(data, validate=True)
        except ValueError:
            raise UnblockError('upload_damaged') from None
        with self._lock:
            self._known(ident)
            if offset != self._done:
                raise UnblockError('upload_out_of_order')
            if not 0 < len(raw) <= self.PART or self._done + len(raw) > self._size:
                raise UnblockError('file_too_large')
            try:
                with open(self._path, 'ab') as stream:
                    stream.write(raw)
            except OSError as exc:
                self._drop()                # The end of the file is unknown now.
                raise UnblockError('disk_full' if disk_full(exc) else 'storage_failed') from None
            self._done, self._seen = self._done + len(raw), self._clock()
            return self._done

    def path(self, ident):
        """The finished file. It stays for a second look."""
        with self._lock:
            self._known(ident)
            if self._done != self._size:
                raise UnblockError('upload_incomplete')
            self._seen = self._clock()
            return Path(self._path)

    def drop(self, ident=None):
        with self._lock:
            if ident is not None:
                self._known(ident)
            self._drop()

    def expire(self):
        """Forget a file nobody asked for in a while. True while there is one to watch."""
        with self._lock:
            if self._id is not None and self._clock() - self._seen >= self.IDLE:
                self._drop()
            return self._id is not None

    def sweep(self):
        """Remove what a crash left. Only at the start, before any upload."""
        with self._lock:
            for path in self.folder.glob('part-*') if self.folder.is_dir() else ():
                with suppress(OSError):
                    path.unlink()

    def _known(self, ident):
        if self._id is None or not secrets.compare_digest(self._id.encode(), ident.encode()):
            raise UnblockError('upload_missing')

    def _drop(self):
        if self._path is not None:
            with suppress(OSError):
                patiently(lambda: os.unlink(self._path), BRIEF)
        self._id = self._path = None


@action('upload.begin', name=str, size=int)
def upload_begin(service, name, size):
    ident = service.uploads.begin(size)

    async def watch():
        while service.uploads.expire():
            await asyncio.sleep(30)
    service.loop.submit(watch())
    return dict(upload=ident)


@action('upload.part', upload=str, offset=int, data=str)
def upload_part(service, upload, offset, data):
    return dict(received=service.uploads.part(upload, offset, data))


@action('upload.cancel', upload=str)
def upload_cancel(service, upload):
    service.uploads.drop(upload)


# The core ---------------------------------------------------------------------

def _pins():
    """The archives that `vpn_distribution.install` takes on this computer: SHA-256 -> (pin, CPU build)."""
    from proxy_workbench.vpn import distribution as vpn_distribution
    target, found = vpn_distribution._target(), {}
    for cpu, name in (('standard', target), ('compatible', f'{target}-compatible')):
        if cpu == 'standard' or name in vpn_distribution.compatible_targets():
            pin = next(iter(vpn_distribution._pins(name).values()))
            found[pin.archive_sha256] = pin, cpu
    return found


def component(path, folder):
    """Copy the pinned core out of an archive or a `.pwopen` bundle. Only its SHA-256 decides.

    The copy also makes a link or a file that somebody changes meanwhile harmless.
    """
    pins, target = _pins(), Path(folder) / 'core'
    sizes = {pin.archive_size for pin, _ in pins.values()}

    def matches(stream):
        raw = stream.read(max(sizes) + 1)
        found = pins.get(hashlib.sha256(raw).hexdigest())
        if found is not None:
            target.write_bytes(raw)
        return found

    try:
        if path.stat().st_size in sizes:
            with open(path, 'rb') as stream:
                if (found := matches(stream)) is not None:
                    return target, found[1]
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()[:64]
            for entry in entries:
                if entry.file_size in sizes:
                    with archive.open(entry) as stream:
                        if (found := matches(stream)) is not None:
                            return target, found[1]
            bundle = any(entry.filename == 'manifest.json' for entry in entries)
    except OSError:
        raise UnblockError('file_unreadable') from None
    except Exception:                       # Whatever is wrong with a file from anywhere, it is not the core.
        bundle = False
    raise UnblockError('component_not_in_file' if bundle else 'archive_mismatch')


@job('core.install', key='core', confirm=(bool, False), archive=(str, None), upload=(str, None), password=(str, None))
async def core_install(service, job, confirm, archive, upload, password):
    """Download the pinned core, or take it from a file. Nothing is installed after a cancellation.

    A bundle needs no password for this: the core is not a secret, and its SHA-256 proves it.
    """
    agreed(confirm, 'confirm_required')
    if archive is not None and upload is not None:
        raise UnblockError('invalid_request')
    path = service.uploads.path(upload) if upload else local_path(archive) if archive is not None else None
    try:
        version = await blocking(install_core, service, job, path)
    except UnblockError as exc:
        code = code_of(exc, 'core.install')[0]
        if path is None and 'download' in code and await service.truth.clock():
            raise Reported(code, 'clock_wrong') from None
        raise
    if upload:
        service.uploads.drop()
    return dict(version=version)


@contextmanager
def _detours(service, forms=None):
    """Ways to a download where the network blocks its host by name: the bypass that opens sites without a server."""
    from ..ways import desync
    started = []

    def way(strategy):
        def port():
            if not started:
                proxy = desync.Proxy(strategy)
                service.loop.run(proxy.start())
                started.append(proxy)
            started[0].use(strategy)
            return started[0].port
        return port
    try:
        yield [way(item) for item in forms or list(dict.fromkeys((service.strategy(), *desync.DEFAULTS[::2])))[:4]]
    finally:
        for proxy in started:
            with suppress(UnblockError):
                service.loop.run(proxy.close())


def install_core(service, job, path=None):
    """Install the pinned core from GitHub or from a file, and return its version. Blocks."""
    from proxy_workbench.vpn import distribution as vpn_distribution

    def guard(pin):
        if job.stopped():
            raise UnblockError('cancelled')

    def progress(done, total):
        guard(None)             # A cancelled download ends at the next piece of it.
        job.progress(done, total)
    guard(None)                 # A job that was cancelled before it began contacts nobody.
    if path is None:
        with _detours(service) as detours:
            result = vpn_distribution.install(service.data, guard=guard, download=True, progress=progress,
                                              detours=detours)
    else:
        service.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='core-', dir=service.folder) as folder:
            source, cpu = component(path, folder)
            result = vpn_distribution.install(service.data, guard=guard, archive=source.resolve(), cpu=cpu)
    if not result['ok']:
        raise UnblockError(result['code'])
    if job.action != 'core.install':
        job.done, job.total = 0, None       # The bytes are not the progress of what comes after them.
    return result['version']


# Without internet: files and codes --------------------------------------------

def _folder(service, name):
    path = service.folder / name
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


@action('handoff.platforms')
def handoff_platforms(service):
    """Computers for which a bundle can carry the core, this one first."""
    from proxy_workbench.vpn import distribution as vpn_distribution
    manifest, here = vpn_distribution._manifest(), service.core().get('platform')
    return dict(platforms=[dict(id=name, bytes=row['archive_size']) for name, row in sorted(
        manifest['targets'].items(), key=lambda item: (item[0] != here, item[0]))])


def _components(folder, platforms):
    """The pinned core archives: that of this package, others downloaded once. Each is checked at each use."""
    from proxy_workbench.vpn import distribution as vpn_distribution
    result = []
    for name in dict.fromkeys(platforms):
        if name not in vpn_distribution._manifest()['targets']:
            raise UnblockError('unsupported_platform')
        pin = next(iter(vpn_distribution._pins(name).values()))
        path = folder / pin.archive
        for ready in filter(None, (vpn_distribution.packed(pin.archive), path)):
            with suppress(OSError):
                if hashlib.sha256(ready.read_bytes()).hexdigest() == pin.archive_sha256:
                    result.append(ready)
                    break
        else:
            result.append(_fetched(pin, path))
    return result


def _fetched(pin, path):
    from proxy_workbench.vpn import distribution as vpn_distribution
    raw = vpn_distribution._download(pin).getvalue()
    handle, temporary = tempfile.mkstemp(prefix='.core-', dir=path.parent)
    with os.fdopen(handle, 'wb') as stream:
        stream.write(raw)
    patiently(lambda: os.replace(temporary, path))
    return path


@job('handoff.inspect', wait=True, key='handoff', files=list)
async def handoff_inspect(service, job, files):
    """What is known about installers: `release`, `signed`, `core`, `listed`, `altered` or `unverified`."""
    from ..sharing import handoff
    found = await blocking(handoff.inspect_files, [local_path(item) for item in files])
    return dict(files=[item.public() for item in found])


@job('handoff.create', wait=True, key='handoff', ids=(list, []), files=(list, []), components=(list, []),
     days=(int, None), reserve=(bool, False))
async def handoff_create(service, job, ids, files, components, days, reserve):
    """One file with the application, the core for other computers and the keys.

    With `components` a receiver whose application lacks the core connects without GitHub. An installer that has it
    inside does not get it a second time. With `reserve` there are public servers for a network that lets only
    approved sites through. The password is only in this reply.
    """
    from ..sharing import handoff
    nodes, skipped = _chosen(service, ids, _reserved(service, reserve))
    password = handoff.new_password() if nodes else None

    def make():
        inside = {handoff.brings(Path(item).name) for item in files}
        sources = [local_path(item) for item in files] + _components(
            _folder(service, 'components'), [name for name in components if name not in inside])
        data = handoff.bundle(nodes, sources, password=password,
                              expires=int(time.time()) + days * 86400 if days else None)
        path = _folder(service, 'handoff') / f'workbench-{secrets.token_hex(4)}{handoff.SUFFIX}'
        return handoff.save_bundle(data, path), len(data)
    path, size = await blocking(make)
    job.answer = dict(password=password)
    return dict(path=str(path), size=size, nodes=len(nodes), skipped=skipped)


async def _receive(service, nodes, *, made=None):
    """Add the keys somebody gave. The same file or codes may come twice, and then nothing is new.

    Servers of strangers go to the reserve and stay strangers' servers: they are used only after a consent. `made`: the time
    of the list of the project that they come from, so they go before older ones and are not called newer than they are.
    """
    strangers = [node for node in nodes if node.source == 'public']
    reserve = await blocking(service.reserve.merge, strangers, made or time.time(), first=made is not None) if strangers else 0
    nodes = [node for node in nodes if node.source != 'public']
    if not nodes:
        return dict(added=0, duplicates=0, reserve=reserve)
    known = {node.key for node in await blocking(lambda: service.store.nodes(enabled=None))}
    ids = await blocking(service.save_nodes, nodes)
    service.connection.renew()
    added = len({node.key for node in nodes} - known)
    return dict(added=added, duplicates=len(ids) - added, reserve=reserve)


@job('handoff.open', wait=True, key='handoff', path=(str, None), upload=(str, None), password=(str, None),
     keep=(bool, False), allow_unverified=(bool, False), mine=(bool, False))
async def handoff_open(service, job, path, upload, password, keep, allow_unverified, mine):
    """Check a received file, given by its path or as an upload. Nothing is ever started.

    `keep` adds its keys and saves its installers. The same upload serves both looks. With `mine` the person has
    said that the file is from his own old computer: then its settings and subscriptions are taken too.
    """
    from ..sharing import handoff
    if (path is None) == (upload is None):
        raise UnblockError('invalid_request')
    source = service.uploads.path(upload) if upload else local_path(path)
    found = await blocking(handoff.open_bundle, source, password)
    result = found.public()
    if keep:
        folder = _folder(service, 'received')
        saved = [str(await blocking(handoff.save, item, folder, allow_unverified=allow_unverified))
                 for item in found.files]
        if mine and found.moving:           # It holds the same servers, and also which subscription each is from.
            from .moving import take
            moved = await blocking(take, service, found.moving)
            result.update(saved=saved, moved=moved, added=moved['servers'], duplicates=0, reserve=0)
        else:
            result.update(saved=saved, **await _receive(service, found.nodes))
        if upload:
            service.uploads.drop()
    return result


@job('handoff.codes', wait=True, key='handoff', ids=list, password=(bool, False))
async def handoff_codes(service, job, ids, password):
    """Keys as a series of QR codes. With `password` other people may see the screen."""
    from ..sharing import handoff, share
    (nodes, skipped), secret = _chosen(service, ids), handoff.new_password() if password else None
    texts = await blocking(lambda: handoff.qr_chunks(handoff.pack_nodes(nodes, secret)))
    job.answer = dict(codes=await blocking(lambda: [share.qr_svg(text) for text in texts]), texts=texts,
                      password=secret)
    return dict(skipped=skipped)


@job('handoff.join', wait=True, key='handoff', texts=list, password=(str, None))
async def handoff_join(service, job, texts, password):
    from ..sharing import handoff
    found = await blocking(lambda: handoff.unpack_nodes(handoff.join_chunks(texts), password))
    return dict(await _receive(service, found.nodes), skipped=found.skipped)


@job('handoff.page', wait=True, key='handoff', ids=(list, []), client=(str, None), files=(list, []),
     minutes=(int, 15), people=(int, 1), accept_public=(bool, False), reserve=(bool, False))
async def handoff_page(service, job, ids, client, files, minutes, people, accept_public, reserve):
    """Give installers and keys to devices in the same Wi-Fi or behind a phone's hotspot.

    With keys the page also has `pool.pwb`, which the Android application of this project opens
    with the password of the reply. `skipped` are the keys that `client` will not get.
    """
    from ..sharing import handoff, share
    from ..sharing.handoff_page import HandoffPage
    spare = _reserved(service, reserve)
    nodes, skipped = _chosen(service, ids, spare)
    export = password = None
    if len(nodes) > len(spare):
        export = _export(service, ids, client or 'hiddify')[1]
        skipped = export.as_dict()['skipped']

    def make():
        nonlocal password
        sources = [local_path(item) for item in files]
        if nodes:
            password = handoff.new_password()
            packed = handoff.pack_nodes(nodes, password)
            sources.append(share.File(handoff.KEYS, handoff.MIME, packed))
        return HandoffPage(sources, export=export, minutes=minutes, people=people, accept_public=accept_public)
    page = await blocking(make)             # It reads every installer to the end.
    if 'public_network' in page.warnings and not accept_public:
        raise UnblockError('public_network', ', '.join(page.network['reasons']))
    job.answer = dict(await _show(service, page), password=password)
    return dict(warnings=list(page.warnings), skipped=skipped)


@job('handoff.download', key='handoff', name=str, version=(str, None), gitlab=(str, None), archive=(str, None),
     own=(list, []), ipfs_gateway=(str, None), ipfs_folder=(str, None), sha256=(str, None))
async def handoff_download(service, job, name, version, gitlab, archive, own, ipfs_gateway, ipfs_folder, sha256):
    """One file of a release from the first mirror with the right bytes."""
    from ..sharing import handoff
    sources = handoff.mirrors(version, gitlab=gitlab, archive=archive, own=tuple(own),
                              ipfs=(ipfs_gateway, ipfs_folder) if ipfs_gateway and ipfs_folder else None)
    found = await handoff.download(name, sources, handoff.fetcher(through(service)), sha256=sha256)
    path = await blocking(handoff.save, found.item, _folder(service, 'received'))
    return dict(found.item.public(), path=str(path), mirror=found.mirror, failures=found.failures)


async def _head_size(proxy, url):
    """Best-effort Content-Length probe with the same SSRF/HTTPS/redirect bounds as `public_nodes.fetcher`."""
    import httpx
    from proxy_workbench.delivery import offline_pack as pack
    from proxy_workbench.network import pace
    from ..nodes import public_nodes

    token = public_nodes._quiet.set(True)
    try:
        current = httpx.URL(public_nodes.clean_url(url))
        async with pace.paced(httpx.AsyncClient(
            proxy=proxy,
            verify=public_nodes._tls(),
            trust_env=False,
            follow_redirects=False,
            timeout=public_nodes.CONNECT_TIMEOUT,
        )) as client:
            for _ in range(public_nodes.MAX_REDIRECTS + 1):
                host = current.raw_host.decode('ascii')
                clean_host = host.strip('[]')
                req_headers = {'User-Agent': public_nodes.USER_AGENT}
                if proxy:
                    if not public_nodes.public_host(clean_host):
                        return None
                    response = await client.head(current, headers=req_headers)
                else:
                    addresses = await public_nodes._resolve(clean_host, current.port or 443, False)
                    response = None
                    for idx, address in enumerate(addresses, 1):
                        try:
                            response = await client.head(
                                current.copy_with(host=address),
                                headers={**req_headers, 'Host': current.netloc.decode('ascii')},
                                extensions={'sni_hostname': host},
                            )
                            break
                        except (httpx.ConnectError, httpx.ConnectTimeout):
                            if idx == len(addresses):
                                raise
                if response is None:
                    return None
                if response.status_code in (301, 302, 303, 307, 308) and response.headers.get('location'):
                    current = httpx.URL(public_nodes.clean_url(str(current.join(response.headers['location']))))
                    continue
                if response.status_code == 200:
                    length = response.headers.get('content-length', '')
                    if length.isdigit():
                        value = int(length)
                        if 0 < value <= pack.MAX_APP:
                            return value
                return None
    except Exception:
        return None
    finally:
        public_nodes._quiet.reset(token)
    return None


@job('tripkit.plan', wait=True, key='tripkit', country=str, platforms=(list, []), iphone=(bool, True),
     format=(str, 'zip'), language=(str, 'en'), own_ids=(list, []), pack=(str, None), probe=(bool, True))
async def tripkit_plan(service, job, country, platforms, iphone, format, language, own_ids, pack, probe):
    """Preview travel kit contents and sizes before downloading anything."""
    from ..sharing import handoff, trip_kit
    proxy = through(service)
    pack_path = local_path(pack) if pack else None
    allow_probe = probe and not pack_path and not service.limits()
    return await trip_kit.plan(
        country,
        platforms=platforms,
        include_iphone=iphone,
        output_format=format,
        language=language,
        cache_dir=_folder(service, 'received'),
        pack_path=pack_path,
        fetch=handoff.fetcher(proxy) if allow_probe else None,
        head_fetch=(lambda url: _head_size(proxy, url)) if allow_probe else None,
        sources=handoff.mirrors(),
    )


@job('tripkit.build', wait=True, key='tripkit', country=str, platforms=(list, []), iphone=(bool, True),
     format=(str, 'zip'), language=(str, 'en'), own_ids=(list, []), pack=(str, None), consent=(bool, False))
async def tripkit_build(service, job, country, platforms, iphone, format, language, own_ids, pack, consent):
    """Build and verify a one-click travel kit as a folder or ZIP archive."""
    from ..sharing import handoff, trip_kit
    agreed(consent)
    cc = trip_kit.clean_country(country)
    fmt = trip_kit.clean_format(format)
    own_nodes = _chosen(service, own_ids)[0] if own_ids else ()
    pack_path = local_path(pack) if pack else None
    suffix = '.zip' if fmt == 'zip' else ''
    destination = _folder(service, 'handoff') / f'trip-kit-{cc.lower()}-{secrets.token_hex(4)}{suffix}'
    built = await trip_kit.build(
        cc,
        destination,
        platforms=platforms,
        include_iphone=iphone,
        output_format=fmt,
        language=language,
        cache_dir=_folder(service, 'received'),
        pack_path=pack_path,
        fetch=None if pack_path else handoff.fetcher(through(service)),
        sources=handoff.mirrors(),
        own_nodes=own_nodes,
    )
    built.pop('ok', None)
    job.answer = dict(password=built.pop('password'))
    return built


@job('tripkit.verify', wait=True, key='tripkit', path=str, password=(str, None))
async def tripkit_verify(service, job, path, password):
    """Verify a travel kit folder or ZIP archive offline."""
    from ..sharing import trip_kit
    verified = await blocking(trip_kit.verify_kit, local_path(path), password=password)
    verified.pop('ok', None)
    return verified


@action('handoff.reveal', path=str)
def handoff_reveal(service, path):
    """Show a file or travel kit folder in the file manager: only one this service made or received."""
    raw_path = local_path(path)
    if raw_path.is_symlink():
        raise UnblockError('not_allowed')
    try:
        found = raw_path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise UnblockError('not_found') from None
    handoff_dir = (service.folder / 'handoff').resolve()
    received_dir = (service.folder / 'received').resolve()
    is_file_ok = found.is_file() and found.parent in (handoff_dir, received_dir)
    is_tripkit_dir = found.is_dir() and found.parent == handoff_dir and found.name.startswith('trip-kit-')
    if not (is_file_ok or is_tripkit_dir):
        raise UnblockError('not_allowed')
    _reveal(found)


def _reveal(path):
    """Start the file manager with a list of arguments. It never opens the file itself."""
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if sys.platform == 'darwin':
            done = subprocess.run(['/usr/bin/open', '-R', str(path)], timeout=10, check=False, **quiet)
        elif sys.platform == 'win32':
            explorer = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'explorer.exe'
            subprocess.Popen([str(explorer), '/select,', str(path)], **quiet)
            return                          # Explorer answers 1 even when it has opened the folder.
        else:
            # Only this call selects the file. Without such a service the folder is opened.
            done = subprocess.run(['gdbus', 'call', '--session', '--dest', 'org.freedesktop.FileManager1',
                                   '--object-path', '/org/freedesktop/FileManager1', '--method',
                                   'org.freedesktop.FileManager1.ShowItems', f"['{path.as_uri()}']", ''],
                                  timeout=10, check=False, **quiet) if shutil.which('gdbus') else None
            if done is None or done.returncode:
                done = subprocess.run(['xdg-open', str(path.parent)], timeout=10, check=False, **quiet)
    except (OSError, subprocess.SubprocessError):
        done = None
    if done is None or done.returncode:
        raise UnblockError('file_manager_failed')
