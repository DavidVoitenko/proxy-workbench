"""A file from a USB stick that brings the program and fresh servers to a place without internet.

Two kinds are opened here. A `.pwpack` has the installers of one version for all systems and the list of public servers
in one file, and one signature of the project covers all of it. The travel kit of `trip_kit` is a ZIP or a folder that
somebody has made with this program: its lists carry the signature of the project themselves, and its installers count
as genuine only with the signed note inside or with a checksum that this copy knows already. A `.pwopen` file from a
friend stays with `handoff`.

`look` reads every byte and says what is inside, how old it is and for which systems. Nothing is kept. `take` reads
again and keeps what the person has chosen. Nothing is started here and nothing is asked in the network.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
import errno
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import time
import zipfile

from ..nodes import signed_list
from ..nodes.model import UnblockError, unique

PACK, TRIP = 'pack', 'trip'
RESERVE = 256 << 20                     # bytes that stay free on the disk
#: The signed beginning of a `.pwpack`, kept next to its installers. With it another part of the program can prove them.
SEAL = 'kit-{}.signed'
_SYSTEM = re.compile(r'-(windows|macos|linux|android)-(x64|x86_64|arm64|armv7)[.-]')

# What is wrong in one of three words. Nothing was kept in any of these cases.
_FOREIGN = frozenset(('invalid_pack_signature', 'invalid_list_signature', 'file_altered'))
_DAMAGED = frozenset(('incomplete_pack', 'file_mismatch', 'invalid_pack_size', 'bundle_damaged'))
_STORAGE = frozenset(('unsafe_permissions', 'unsafe_storage', 'storage_error', 'invalid_history', 'changed_history', 'destination_unavailable',
                      'destination_exists', 'changed_file'))
_SAID = frozenset(('password_required', 'wrong_password', 'unsupported_version', 'disk_full', 'file_unreadable', 'cancelled',
                   'file_changed', 'file_unwritable', 'unverified', 'withdrawn', 'untrusted_version', 'storage_failed', 'clock_wrong'))


def _code(code):
    return ('invalid_pack_signature' if code in _FOREIGN else 'incomplete_pack' if code in _DAMAGED
            else 'storage_failed' if code in _STORAGE else code if code in _SAID else 'invalid_kit')


@contextmanager
def _words():
    """Every refusal leaves as one of a few codes, and the page has a sentence for each of them."""
    from proxy_workbench.base.maintenance import DataBusy
    from proxy_workbench.delivery import spare_note, update_preflight
    from proxy_workbench.vpn.exits import VpnError

    try:
        yield
    except UnblockError as exc:
        raise UnblockError(_code(exc.code), getattr(exc, 'detail', None)) from None
    except VpnError as exc:
        raise UnblockError(_code(exc.code)) from None
    except DataBusy:
        raise UnblockError('storage_failed') from None
    except OSError as exc:
        raise UnblockError('disk_full' if exc.errno in (errno.ENOSPC, getattr(errno, 'EDQUOT', errno.ENOSPC)) else 'file_unreadable') from None
    except (update_preflight.Refusal, spare_note.Refused, zipfile.BadZipFile, ValueError, TypeError, RecursionError):
        raise UnblockError('invalid_kit') from None


def kind(path):
    """By the first bytes and not by the name: a browser and a messenger change names."""
    from . import trip_kit

    path = Path(path)
    if path.is_dir():
        if (path / trip_kit.MANIFEST).is_file():
            return TRIP
        raise UnblockError('invalid_kit')
    with open(path, 'rb') as stream:
        head = stream.read(64)
    if head.startswith(b'{"expires":'):
        return PACK
    if head.startswith(b'PK\x03\x04'):
        with suppress(zipfile.BadZipFile, ValueError), zipfile.ZipFile(path) as archive:
            if trip_kit.MANIFEST in archive.namelist():
                return TRIP
    raise UnblockError('invalid_kit')


def _machine():
    """The processor of this computer. A program for Intel on a new Mac is still on a new Mac."""
    machine = os.environ.get('PROCESSOR_ARCHITEW6432') or os.environ.get('PROCESSOR_ARCHITECTURE', '') if os.name == 'nt' else os.uname().machine
    if sys.platform == 'darwin' and machine == 'x86_64':
        from proxy_workbench.vpn.wireguard.port_guard import mac_translation
        if mac_translation() is True:
            return 'arm64'
    return 'arm64' if machine.lower() in ('arm64', 'aarch64') else 'x86_64'


def system_of(name):
    """`windows-x64`, `macos-arm64`, … out of the name of an installer, or an empty text."""
    found = _SYSTEM.search(name)
    return f'{found[1]}-{found[2]}' if found else ''


def _for_here(names):
    """The installer that fits this computer. Windows on ARM also runs the one for Intel."""
    machine = _machine()
    wanted = {'win32': (['windows-arm64'] if machine == 'arm64' else []) + ['windows-x64'],
              'darwin': [f'macos-{machine}'], 'linux': [f'linux-{machine}']}.get(sys.platform, [])
    return next((name for system in wanted for name in names if system_of(name) == system), None)


def _relation(version):
    from proxy_workbench.base.branding import PRODUCT_VERSION
    from proxy_workbench.desktop.host import compare_versions

    order = compare_versions(version, PRODUCT_VERSION)
    return 'newer' if order > 0 else 'older' if order < 0 else 'same'


def _report(what, data, version, made, now, servers, rows, **more):
    """`apps` and `list`: why the installers or the servers are of no use, or an empty text."""
    from proxy_workbench.delivery import rollout

    relation, expires, here = _relation(version), made + signed_list.FRESH, _for_here([row['name'] for row in rows])
    apps = 'withdrawn' if rollout.stopped(data, version) else 'older' if relation == 'older' else ''
    return dict(kind=what, version=version, relation=relation, made=made, expires=expires, servers=servers, apps=apps,
                list='' if now < expires else 'expired',
                files=[dict(row, system=system_of(row['name']), here=row['name'] == here) for row in rows], **more)


# One file of the project --------------------------------------------------------

def _pack(path, data, now, destination=None, only=None, tell=None):
    """The report of a `.pwpack` and its servers. An older version and an old list can be looked at, not used."""
    from proxy_workbench.delivery import offline_pack as pack
    from proxy_workbench.delivery.update_preflight import Refusal
    from proxy_workbench.vpn.exits import VpnError

    found, nodes = pack._read_pack(path, pack._keys(None), destination, oldest='0.0.0', stale=True, only=only, tell=tell)
    rows = [dict(name=name, size=row['size'], genuine=True) for name, row in found['files'].items() if name != pack._FRESH]
    report = _report(PACK, data, found['version'], found['expires'] - signed_list.FRESH, now, len(nodes), rows)
    with pack._history(Path(data)) as (history, state):
        behind = None
        if not report['apps']:
            try:
                behind = pack._advance(state, data=Path(data), version=found['version'], sums={
                    name: row['sha256'] for name, row in found['files'].items() if name != pack._FRESH})
            except (VpnError, Refusal) as exc:      # A newer one was here before, or two files with one number.
                if getattr(exc, 'code', '') == 'release_changed':
                    raise VpnError('invalid_pack_signature') from None
                report['apps'] = 'older'
        if not report['list']:
            try:
                behind = pack._advance(behind or state, stamp=report['made'], digest=found['files'][pack._FRESH]['sha256'])
            except VpnError:
                report['list'] = 'older'
        if only is not None and behind is not None:
            pack._remember(history, behind)
    return report, nodes, found['files']


def _take_pack(path, data, folder, names, servers, now, tell):
    from proxy_workbench.base.held import patiently
    from proxy_workbench.delivery import offline_pack as pack

    room = folder / f'.kit-{secrets.token_hex(6)}'
    with open(path, 'rb') as stream:
        document, seal, _ = pack.head(stream, pack._keys(None), oldest='0.0.0')
    if shutil.disk_usage(folder).free < sum(row['size'] for name, row in document['files'].items() if name in names) + RESERVE:
        raise UnblockError('disk_full')
    try:
        with pack._stage(room) as destination:
            report, nodes, _ = _pack(path, data, now, destination, frozenset(names), tell)
            _useful(report, names, servers)
        for name in names:
            patiently(lambda name=name: os.replace(room / name, folder / name))
        if names:
            _keep_seal(folder / SEAL.format(report['version']), seal)
    finally:
        shutil.rmtree(room, ignore_errors=True)
    return report, nodes if servers else []


def _keep_seal(path, raw):
    temporary = path.with_name(f'.{path.name}-{secrets.token_hex(6)}')
    try:
        with os.fdopen(os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600), 'wb') as stream:
            stream.write(raw)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def sealed(folder, version):
    """{name: SHA-256} of the installers of this version, from a signature that `take` has kept. Checked again here."""
    from proxy_workbench.delivery import offline_pack as pack

    with _words():
        with open(Path(folder) / SEAL.format(version), 'rb') as stream:
            document, _, _ = pack.head(stream, pack._keys(None))
        if document['version'] != version:
            raise UnblockError('invalid_kit')
        return {name: row['sha256'] for name, row in document['files'].items() if name != pack._FRESH}


# A travel kit --------------------------------------------------------------------

def _trip(path, data, now, password):
    from . import trip_kit

    found = trip_kit.open_kit(path, password=password, clock=lambda: now)
    rows = [dict(name=item.name, size=item.size, genuine=item.verdict.verified) for item in found.installers]
    return _report(TRIP, data, found.version, found.made, now, len(found.nodes), rows, country=found.country,
                   format=found.format, iphone=found.iphone), found


def _take_trip(path, data, folder, names, servers, now, password, allow_unverified):
    from . import handoff

    report, found = _trip(path, data, now, password)
    _useful(report, names, servers)
    for item in found.installers:
        if item.name in names:
            handoff.save(item, folder, allow_unverified=allow_unverified)
    return report, found.nodes if servers else []


def _useful(report, names, servers):
    """What a person has chosen has to be usable. The page does not offer anything else."""
    if names and report['apps']:
        raise UnblockError('withdrawn' if report['apps'] == 'withdrawn' else 'untrusted_version')
    if servers and report['list'] or not set(names) <= {row['name'] for row in report['files']} or not names and not servers:
        raise UnblockError('invalid_kit')


# Both ------------------------------------------------------------------------------

def look(path, data, *, password=None, now=None, tell=None):
    """What is inside. Raises for a file that is not ours, was changed or is not complete."""
    now = int(time.time() if now is None else now)
    with _words():
        return (_pack(path, data, now, tell=tell)[0] if kind(path) == PACK else _trip(path, data, now, password)[0])


def take(path, data, folder, *, names=(), servers=False, password=None, allow_unverified=False, now=None, tell=None):
    """Save the chosen installers into `folder` and return the report, their paths and the servers."""
    now, folder, names = int(time.time() if now is None else now), Path(folder), tuple(dict.fromkeys(names))
    with _words():
        if kind(path) == PACK:
            report, nodes = _take_pack(path, data, folder, names, servers, now, tell)
        else:
            report, nodes = _take_trip(path, data, folder, names, servers, now, password, allow_unverified)
    return report, [str(folder / name) for name in names], unique(nodes)
