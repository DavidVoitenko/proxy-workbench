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

from .model import UnblockError
from .service_jobs import action, blocking, job
from .service_tools import Tool, agreed, local_path, stopper, through


# To a phone -------------------------------------------------------------------

PHONE = 'workbench-vpn'                         # the Android application of this project
#: What `OpenNodes.java` accepts.
_PHONE_KINDS = ('anytls', 'hysteria2', 'ss', 'trojan', 'tuic', 'vless', 'vmess', 'wireguard')
_CODES_RESERVE = 15                             # more would be a series of codes that nobody scans to the end


def phone_app():
    """Our application as a row of the list. It is installed from the file of the current release."""
    from .. import branding
    name = f'workbench-vpn-{branding.PRODUCT_VERSION}-android-arm64.apk'
    return dict(id=PHONE, name='Workbench VPN', platform='android', format='pwbpool', kinds=list(_PHONE_KINDS),
                install_url=f'{branding.PROJECT_URL}/releases/download/v{branding.PRODUCT_VERSION}/{name}',
                source=branding.PROJECT_URL, one_tap=False)


@lru_cache(maxsize=64)
def _install_qr(address):
    from . import share
    return share.qr_svg(address) if share.qr_fits(address) else None


@action('share.clients')
def share_clients(service):
    """One row per application and system, ours first. An application of several systems gets `name@system` as its id.

    `install_qr` is a code of the download page for the camera of the phone.
    """
    from . import share
    rows = [phone_app(), *share.clients()]
    several = {row['id'] for row in rows if sum(other['id'] == row['id'] for other in rows) > 1}
    return dict(clients=[dict(row, id=f'{row["id"]}@{row["platform"]}' if row['id'] in several else row['id'],
                              install_qr=_install_qr(row['install_url'])) for row in rows])


def _chosen(service, ids, spare=()):
    """What to hand over, `spare` servers included, and the keys left out as `share` names them.

    A running Tor or tunnel answers only on this computer. Alone it is refused, unless something else goes along.
    """
    from .profile import is_local
    nodes = [service.find(ident) for ident in dict.fromkeys(ids)]
    local = [node for node in nodes if is_local(node.server)]
    if local and len(local) == len(nodes) and not spare:
        raise UnblockError('local_only', local[0].key[:16])
    return ([node for node in nodes if not is_local(node.server)] + list(spare),
            [dict(id=node.key[:16], code='local_only') for node in local])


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
    from . import handoff, profile, share
    allowed, nodes, skipped = service.options()['allow_public'], [], []
    for node in (service.find(ident) for ident in dict.fromkeys(ids)):
        code = ('public_nodes_need_consent' if node.source == 'public' and not allowed else
                'local_only' if profile.is_local(node.server) else
                None if node.kind in _PHONE_KINDS else 'unsupported_node')
        if code:
            skipped.append(dict(id=node.key[:16], code=code))
        else:
            nodes.append(node)
    nodes += _reserved(service, reserve, _CODES_RESERVE)
    codes = [share.qr_svg(text) for text in handoff.qr_chunks(handoff.pack_nodes(nodes))] if nodes else []
    return dict(client=PHONE, format='pwbpool', count=len(nodes), links=None, deeplink=None, file=None, skipped=skipped,
                qr_svg=codes[0] if len(codes) == 1 else None, codes=codes if len(codes) > 1 else None)


def _export(service, ids, client):
    from . import share
    nodes, client = [service.find(ident) for ident in dict.fromkeys(ids)], client.partition('@')[0]
    if not nodes:
        raise UnblockError('no_nodes')
    return nodes, share.export(nodes, client, allow_public=service.options()['allow_public'])


@action('share', ids=(list, []), client=str, reserve=(bool, False))
def share_nodes(service, ids, client, reserve):
    """Keys for one application on a phone. The reply holds them, because the person asked for exactly that."""
    from . import share
    if client.partition('@')[0] == PHONE:
        return _for_phone(service, ids, reserve)
    if reserve:
        raise UnblockError('invalid_request')   # Other applications could not say whose servers these are.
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
    await service.hold('page', Tool(view, close))
    return dict(address=page.address, code=page.code, url=page.url, qr_svg=page.qr_svg(),
                fingerprint=page.fingerprint)


@action('share.page', ids=list, client=str, minutes=(int, 10))
def share_page(service, ids, client, minutes):
    """Hand the keys to one phone over a short-lived page with a code."""
    from .share_page import SharePage
    page = SharePage(_export(service, ids, client)[1], minutes=minutes)
    return service.loop.run(_show(service, page), 20)


stopper('page', 'share.page_stop')


@action('share.dns_profile', resolver=(str, 'cloudflare'))
def share_dns_profile(service, resolver):
    """Encrypted DNS for an iPhone as a configuration profile, and the steps to install it."""
    from . import ios_profile
    body = ios_profile.dns_profile(resolver)
    return dict(file=dict(name='encrypted-dns.mobileconfig', content=body.decode('utf-8')),
                steps=ios_profile.profile_steps())


# Files from the page ----------------------------------------------------------

class Uploads:
    """One file that the page sends in parts. It exists only until it is used, replaced or forgotten.

    The name the page gives is shown and never becomes a path. The file is private and lies in the
    data folder, so a crash leaves it where the next start removes it.
    """

    PART, IDLE, RESERVE = 4 << 20, 900, 256 << 20      # bytes, seconds without a part, bytes that stay free

    def __init__(self, folder, clock=time.monotonic):
        self.folder, self._clock, self._lock = Path(folder) / 'uploads', clock, threading.Lock()
        self._id = self._path = None
        self._size = self._done = 0
        self._seen = 0.0

    def begin(self, size):
        from .handoff import MAX_BUNDLE
        if not 0 < size <= MAX_BUNDLE:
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
            except OSError:
                self._drop()                # The end of the file is unknown now.
                raise UnblockError('disk_full') from None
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
                os.unlink(self._path)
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
    from .. import vpn_distribution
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
    version = await blocking(install_core, service, job, path)
    if upload:
        service.uploads.drop()
    return dict(version=version)


@contextmanager
def _detours(service):
    """Ways to a download where the network blocks its host by name: the bypass that opens sites without a server."""
    from . import desync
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
        yield [way(item) for item in dict.fromkeys((service.strategy(), *desync.DEFAULTS[::2]))][:4]
    finally:
        for proxy in started:
            with suppress(UnblockError):
                service.loop.run(proxy.close())


def install_core(service, job, path=None):
    """Install the pinned core from GitHub or from a file, and return its version. Blocks."""
    from .. import vpn_distribution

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
    from .. import vpn_distribution
    manifest, here = vpn_distribution._manifest(), service.core().get('platform')
    return dict(platforms=[dict(id=name, bytes=row['archive_size']) for name, row in sorted(
        manifest['targets'].items(), key=lambda item: (item[0] != here, item[0]))])


def _components(folder, platforms):
    """The pinned core archives for other computers, downloaded once and checked at each use."""
    from .. import vpn_distribution
    result = []
    for name in dict.fromkeys(platforms):
        if name not in vpn_distribution._manifest()['targets']:
            raise UnblockError('unsupported_platform')
        pin = next(iter(vpn_distribution._pins(name).values()))
        path = folder / pin.archive
        with suppress(OSError):
            if hashlib.sha256(path.read_bytes()).hexdigest() == pin.archive_sha256:
                result.append(path)
                continue
        raw = vpn_distribution._download(pin).getvalue()
        handle, temporary = tempfile.mkstemp(prefix='.core-', dir=folder)
        with os.fdopen(handle, 'wb') as stream:
            stream.write(raw)
        os.replace(temporary, path)
        result.append(path)
    return result


@job('handoff.inspect', wait=True, key='handoff', files=list)
async def handoff_inspect(service, job, files):
    """What is known about installers: `release`, `signed`, `core`, `altered` or `unverified`."""
    from . import handoff
    found = await blocking(handoff.inspect_files, [local_path(item) for item in files])
    return dict(files=[item.public() for item in found])


@job('handoff.create', wait=True, key='handoff', ids=(list, []), files=(list, []), components=(list, []),
     days=(int, None), reserve=(bool, False))
async def handoff_create(service, job, ids, files, components, days, reserve):
    """One file with the application, the core for other computers and the keys.

    With `components` the receiver connects the first time without GitHub, and with `reserve` there are public
    servers for a network that lets only approved sites through. The password is only in this reply.
    """
    from . import handoff
    nodes, skipped = _chosen(service, ids, _reserved(service, reserve))
    password = handoff.new_password() if nodes else None

    def make():
        sources = [local_path(item) for item in files] + _components(_folder(service, 'components'), components)
        data = handoff.bundle(nodes, sources, password=password,
                              expires=int(time.time()) + days * 86400 if days else None)
        path = _folder(service, 'handoff') / f'workbench-{secrets.token_hex(4)}{handoff.SUFFIX}'
        return handoff.save_bundle(data, path), len(data)
    path, size = await blocking(make)
    job.answer = dict(password=password)
    return dict(path=str(path), size=size, nodes=len(nodes), skipped=skipped)


async def _receive(service, nodes):
    """Add the keys somebody gave. The same file or codes may come twice, and then nothing is new.

    Servers of strangers go to the reserve and stay strangers' servers: they are used only after a consent.
    """
    strangers = [node for node in nodes if node.source == 'public']
    reserve = await blocking(service.reserve.merge, strangers, time.time()) if strangers else 0
    nodes = [node for node in nodes if node.source != 'public']
    if not nodes:
        return dict(added=0, duplicates=0, reserve=reserve)
    known = {node.key for node in await blocking(lambda: service.store.nodes(enabled=None))}
    ids = await blocking(service.save_nodes, nodes)
    service.connection.renew()
    added = len({node.key for node in nodes} - known)
    return dict(added=added, duplicates=len(ids) - added, reserve=reserve)


@job('handoff.open', wait=True, key='handoff', path=(str, None), upload=(str, None), password=(str, None),
     keep=(bool, False), allow_unverified=(bool, False))
async def handoff_open(service, job, path, upload, password, keep, allow_unverified):
    """Check a received file, given by its path or as an upload. Nothing is ever started.

    `keep` adds its keys and saves its installers. The same upload serves both looks.
    """
    from . import handoff
    if (path is None) == (upload is None):
        raise UnblockError('invalid_request')
    source = service.uploads.path(upload) if upload else local_path(path)
    found = await blocking(handoff.open_bundle, source, password)
    result = found.public()
    if keep:
        folder = _folder(service, 'received')
        saved = [str(await blocking(handoff.save, item, folder, allow_unverified=allow_unverified))
                 for item in found.files]
        result.update(saved=saved, **await _receive(service, found.nodes))
        if upload:
            service.uploads.drop()
    return result


@job('handoff.codes', wait=True, key='handoff', ids=list, password=(bool, False))
async def handoff_codes(service, job, ids, password):
    """Keys as a series of QR codes. With `password` other people may see the screen."""
    from . import handoff, share
    (nodes, skipped), secret = _chosen(service, ids), handoff.new_password() if password else None
    texts = await blocking(lambda: handoff.qr_chunks(handoff.pack_nodes(nodes, secret)))
    job.answer = dict(codes=await blocking(lambda: [share.qr_svg(text) for text in texts]), texts=texts,
                      password=secret)
    return dict(skipped=skipped)


@job('handoff.join', wait=True, key='handoff', texts=list, password=(str, None))
async def handoff_join(service, job, texts, password):
    from . import handoff
    found = await blocking(lambda: handoff.unpack_nodes(handoff.join_chunks(texts), password))
    return dict(await _receive(service, found.nodes), skipped=found.skipped)


@job('handoff.page', wait=True, key='handoff', ids=(list, []), client=(str, None), files=(list, []),
     minutes=(int, 15), people=(int, 1), accept_public=(bool, False), reserve=(bool, False))
async def handoff_page(service, job, ids, client, files, minutes, people, accept_public, reserve):
    """Give installers and keys to devices in the same Wi-Fi or behind a phone's hotspot.

    With keys the page also has `pool.pwb`, which the Android application of this project opens
    with the password of the reply. `skipped` are the keys that `client` will not get.
    """
    from . import handoff, share
    from .handoff_page import HandoffPage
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
    from . import handoff
    sources = handoff.mirrors(version, gitlab=gitlab, archive=archive, own=tuple(own),
                              ipfs=(ipfs_gateway, ipfs_folder) if ipfs_gateway and ipfs_folder else None)
    found = await handoff.download(name, sources, handoff.fetcher(through(service)), sha256=sha256)
    path = await blocking(handoff.save, found.item, _folder(service, 'received'))
    return dict(found.item.public(), path=str(path), mirror=found.mirror, failures=found.failures)


@action('handoff.reveal', path=str)
def handoff_reveal(service, path):
    """Show a file in the file manager of the system: only one that this service made or received."""
    try:
        found = local_path(path).resolve(strict=True)
    except (OSError, RuntimeError):
        raise UnblockError('not_found') from None
    folders = [(service.folder / name).resolve() for name in ('handoff', 'received')]
    if not found.is_file() or found.parent not in folders:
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
