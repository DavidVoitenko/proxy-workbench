"""One owner-provisioned signed DNS revision for the loopback Desktop gateway."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
import hashlib
import json
import os
import re
import secrets
import time
from types import SimpleNamespace

from . import gateway_desktop as gateway, lab as dns_lab, lab_profile as dns_lab_profile
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.integrations.proxybroker.serve import _fresh
from proxy_workbench.workspace.transfer import _stat_stamp


_MEASUREMENT = dict(rounds=2, timeout=1, qps=20)


@dataclass(frozen=True, repr=False)
class Measured:
    """A successful Desktop publication, scoped to this vault unlock."""
    unlock: object
    account: tuple
    public_key: str
    country: str
    revision: int
    release_sha256: str
    binding_sha256: str
    profile: str
    transport: str
    server: str
    ca_sha256: str
    stamp: tuple

    def approval(self):
        return dict(country=self.country, revision=self.revision, release_sha256=self.release_sha256,
                    binding_sha256=self.binding_sha256,
                    publisher_sha256=hashlib.sha256(bytes.fromhex(self.public_key)).hexdigest())


def _read(path, limit):
    with vpn_distribution._read(path) as (stream, info):
        raw = stream.read(limit + 1)
        if not 0 < len(raw) == info.st_size <= limit:
            raise ValueError
        return raw


def _snapshot(data):
    folder = dns_lab._local_path(data / 'dns-region')
    info = folder.lstat()
    vpn_distribution._safe(info, directory=True)
    names = ('approval.json', 'cases.json', 'device.yaml', 'gateway.json', 'lab-ca.pem')
    paths = [folder / name for name in names]
    stamps = [_stat_stamp(info)]
    target = data / 'dns-lab'
    folders = [target]
    if dns_lab_profile._WINDOWS:
        from . import lab_windows as dns_lab_windows
        folders.append(dns_lab_windows.pending(target))
    for directory in folders:
        if directory is not None and os.path.lexists(directory):
            info = directory.lstat()
            vpn_distribution._safe(info, directory=True)
            stamps.append((directory.name, _stat_stamp(info)))
            paths.extend(directory / name for name in ('device.yaml', 'gateway.json', 'lab-ca.pem', 'mihomo.json'))
    for path in paths:
        info = path.lstat()
        vpn_distribution._safe(info)
        stamps.append(_stat_stamp(info))
        if dns_lab_profile._WINDOWS:
            # Modification times can be restored. Bind consent to the bytes too.
            with dns_lab_windows._pin(path, directory=False) as acl:
                stamps.append((acl, hashlib.sha256(_read(path, 16 * 1024 * 1024)).digest()))
    return tuple(stamps)


def _plan(data):
    folder = data / 'dns-region'
    approval = json.loads(_read(folder / 'approval.json', 4096).decode(), object_pairs_hook=dns_lab._unique)
    hashes = {'public_key', 'release_sha256', 'binding_sha256', 'ca_sha256'}
    required = hashes | {'schema', 'country', 'revision', 'profile'}
    previous = {'previous_revision', 'previous_binding_sha256'}
    if (type(approval) is not dict or set(approval) not in (required, required | previous)
            or type(approval['schema']) is not int or approval['schema'] != 1
            or type(approval['revision']) is not int or type(approval['profile']) is not str
            or any(type(approval[k]) is not str or not re.fullmatch('[a-fA-F0-9]{64}', approval[k])
                   for k in hashes)):
        raise ValueError
    refresh = None
    if 'previous_revision' in approval:
        if type(approval['previous_revision']) is not int or type(approval['previous_binding_sha256']) is not str:
            raise ValueError
        refresh = [[str(approval['previous_revision']), approval['previous_binding_sha256']]]

    source, selection, ca = (folder / name for name in ('device.yaml', 'gateway.json', 'lab-ca.pem'))
    args = SimpleNamespace(
        command='run-region', data=data, region_preset=approval['country'], region_key=approval['public_key'],
        region_revision=approval['revision'], region_sha256=approval['release_sha256'].lower(),
        local_profile=[[approval['profile'], source, selection, approval['binding_sha256']]],
        ca_file=ca, cases=folder / 'cases.json', output=None, confirm_credentials=False,
        confirm_mihomo_ca_sha256=[approval['ca_sha256']], confirm_owner=True, confirm_region=True,
        refresh_desktop_pair=refresh, save_desktop_pair=None if refresh else [[source, data]])
    cases = dns_lab.load_cases_json(_read(args.cases, dns_lab.MAX_INPUT_BYTES))
    return args, cases, (source, selection, ca)


def _review(desk, item, args, cases, paths):
    # Both languages are from the same verified file, pinned by full digest.
    warnings = {lang: region_presets.show(args.data, args.region_preset, args.region_key, language=lang,
                                         release_sha256=args.region_sha256)['warning'] for lang in ('en', 'ru')}
    choice = dns_lab_profile.run_profile(args, cases, review_only=True, **_MEASUREMENT)
    name, _, _, binding = args.local_profile[0]
    _, details, _ = gateway._prepare(desk, item, paths, binding.lower())
    return dict(details, account=gateway._account(item), profile=name, country=args.region_preset.upper(),
                revision=args.region_revision, release_sha256=args.region_sha256, warning=warnings,
                publisher_sha256=hashlib.sha256(bytes.fromhex(args.region_key)).hexdigest(),
                previous_revision=int(args.refresh_desktop_pair[0][0]) if args.refresh_desktop_pair else None,
                binding_sha256=choice['binding_sha256'], cases=len(cases), rounds=_MEASUREMENT['rounds'])


def _account(desk, body):
    if desk.closed or desk._file is None:
        raise personal.PersonalError('unavailable')
    if desk.listener is not None or desk.running or desk.sync.busy:
        raise personal.PersonalError('busy')
    item, = desk._selected(body)
    if not _fresh(item):
        raise personal.PersonalError('check_first')
    desk._file.require_current(desk._file.unlock_id)
    return item, desk._file.unlock_id


def action(desk, body):
    with ExitStack() as storage:
        return _action(desk, body, storage)


def _action(desk, body, storage):
    applying = body['action'] == 'region-apply'
    fields = {'action', 'ids', 'expected_accesses'}
    if applying:
        fields.update(('review', 'confirm'))
    data = desk.path.parent
    try:
        with desk.lock:
            if getattr(desk, '_dns_measuring', False):
                raise personal.PersonalError('busy')
            review = getattr(desk, '_dns_review', None)
            desk._dns_review = None
            if set(body) != fields or type(body['ids']) is not list or len(body['ids']) != 1:
                raise personal.PersonalError('invalid_request')
            if applying and (body['confirm'] is not True or not review or body['review'] != review[0]
                             or time.monotonic() >= review[2]):
                raise personal.PersonalError('confirmation_required')
            item, unlock = _account(desk, body)
            if dns_lab_profile._WINDOWS:
                from . import lab_windows as dns_lab_windows
                storage.enter_context(dns_lab_windows.storage(data, desktop=True))
            stamp = _snapshot(data)
            args, cases, paths = _plan(data)
            details = _review(desk, item, args, cases, paths)
            identity = ('region', unlock, stamp, details)
            if _snapshot(data) != stamp:
                raise personal.PersonalError('preview_expired')
            if not applying:
                ticket = secrets.token_hex(16)
                desk._dns_review = (ticket, identity, time.monotonic() + 120)
                return dict(region=details, review=ticket)
            if identity != review[1] or time.monotonic() >= review[2]:
                raise personal.PersonalError('confirmation_required')
            desk._dns_measuring = True

        # Do not keep the vault locked during TLS exchanges. Reacquire its
        # lock for the final validation through atomic publication only.
        @contextmanager
        def guard():
            with desk.lock:
                current, session = _account(desk, body)
                if (session != unlock or gateway._account(current) != details['account']
                        or _snapshot(data) != stamp or time.monotonic() >= review[2]):
                    raise personal.PersonalError('preview_expired')
                yield
                # This guard exits only after a successful publication. An
                # optional subscription receipt must never mask a saved pair.
                desk._dns_measured = None
                with suppress(OSError, ValueError, NotImplementedError):
                    desk._dns_measured = Measured(
                        unlock, (current['id'], current['revision'], 'file'), args.region_key.lower(),
                        details['country'], details['revision'], details['release_sha256'],
                        details['binding_sha256'], details['profile'], details['transport'],
                        details['server'], details['ca_sha256'], _snapshot(data))

        try:
            report = dns_lab_profile.run_profile(args, cases, publication_guard=guard, **_MEASUREMENT)
            return dict(region=details, report=report)
        finally:
            with desk.lock:
                desk._dns_measuring = False
    except (ValueError, OSError, RecursionError, NotImplementedError):
        raise personal.PersonalError('invalid_lab_profile') from None
