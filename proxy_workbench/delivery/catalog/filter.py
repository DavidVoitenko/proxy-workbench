"""Private, forward-only selection of one signed domain blocklist for explicit offline use."""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

from cryptography.exceptions import UnsupportedAlgorithm

from . import releases as catalog, bundles, geoip as country
from proxy_workbench.base import local_files as files
from proxy_workbench.proxies.sources import domain_blocklist
from .. import offline_kit as kit
from proxy_workbench.vpn import distribution as dist
from .geoip import _replace, _stamp
from ..offline_delivery import _read_bounded
from ..pipx_update import _json, _require, _sha
from proxy_workbench.vpn.exits import VpnError


_FORMAT = 'proxy-workbench/signed-filter/v1'
_BAD = 'invalid_filter_selection'


def _locations(data):
    cache, key, _ = bundles._locations(data)
    return cache, key, cache.parent / 'signed-filter.json'


def _active(path, public):
    if not _stamp(path):
        return None
    dist._safe(path.lstat())
    raw = _read_bounded(path, 2048, _BAD)
    try:
        state = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
        _require(type(state) is dict and state.keys() == {'format', 'publisher', 'active'}
                 and state['format'] == _FORMAT and bundles._release(state['active']) and _json(state) == raw, _BAD)
        _require(state['publisher'] == _sha(public), 'publisher_changed')
        return state['active']
    except VpnError:
        raise
    except (ValueError, RecursionError):
        raise VpnError(_BAD) from None


def _state(public, active):
    return _json(dict(format=_FORMAT, publisher=_sha(public), active=active))


def _floor(data, public, active, *, reading=False):
    """Retain the four-file floor across a restore or subsequent three-file updates."""
    _, history = country._paths(data)
    highest = country._history_version(history)
    if not highest:
        return 0
    version = max((int(p.name[1:]) for p in history.iterdir()
                   if p.name.startswith('v') and _stamp(p / 'set-filter')), default=0)
    if version:
        folder = history / f'v{version}'
        _require(active is not None, 'filter_history_missing')
        if active['version'] <= version:
            digest = country._filter_plan(folder)
            doc = catalog._catalog(folder, public, version, current=False)
            if _stamp(folder / 'set-restored'):
                _require(_read_bounded(folder / 'set-restore', 64, 'set_history_mismatch') == digest,
                         'set_history_mismatch')
                plan, saved = bundles._checkpoint(data / 'signed-bundles.json', public, folder / 'set-plan.json',
                                                  digest.decode(), _sha(_json(doc)))
                _require(saved and active == saved['active'] == plan.get('filter_before'), 'filter_selection_changed')
            else:
                _require(_read_bounded(folder / 'set-applied', 64, 'set_update_pending') == digest
                         and active == dict(version=version, catalog_sha256=_sha(_json(doc))),
                         'filter_selection_changed')
        if reading and version == highest:
            from .restore import check_active
            state = bundles._read(data / 'signed-bundles.json', public)
            _require(state, 'bundle_history_missing')
            check_active(data, public, state)
    return version


def select(args, public, doc, unchanged):
    _require('filter' in doc['assets'], 'filter_unavailable')
    cache, key, path = _locations(args.filter)
    root = cache / f'v{args.version}'
    _require(dist._local(args.directory) == root and (
        args.public_key_file is None or dist._local(args.public_key_file) == key),
             'filter_location_mismatch')
    identity = _stamp(path.parent, folder=True)
    before = _stamp(path)
    current = _active(path, public)
    floor = _floor(path.parent, public, current)
    candidate = dict(version=args.version, catalog_sha256=args.confirm_sha256)
    state = dict(format=_FORMAT, publisher=_sha(public), active=candidate)

    def recheck():
        _require(_locations(path.parent) == (cache, key, path) and _stamp(path.parent, folder=True) == identity
                 and before == _stamp(path) and current == _active(path, public)
                 and _floor(path.parent, public, current) == floor, 'changed_file')
        dist._safe(dist._local(root).lstat(), directory=True)
        catalog._history(cache, public, args.version, allow_current=True)
        unchanged()

    recheck()
    if args.preview and current == candidate:
        return dict(code='filter_current', applied=False, current=current)
    _require(args.version > floor and (current is None or args.version > current['version']), 'version_not_newer')
    pin = _sha(_json(dict(directory=str(path.parent), identity=identity, stamp=before, old=current, new=state)))
    if args.preview:
        return dict(code='filter_selection_planned', applied=False, current=current, select_sha256=pin)
    _require(args.select_filter == pin, 'install_plan_mismatch')
    with dist._writer(cache), files._directory(path.parent) as fd:
        if fd is not None:
            _require(os.path.samestat(os.fstat(fd), path.parent.lstat()), 'changed_file')
        _replace((fd, identity), path, _json(state), before, recheck)
    return dict(code='filter_selected', applied=True, current=candidate, select_sha256=pin)


def read(data, *, confirm_sha256=None):
    """Consume the parsed filter from the authenticated bytes without reopening a file."""
    try:
        with kit._errors('file_unavailable'):
            cache, key, path = _locations(data)
            public = catalog._key(cache, key)
            active = _active(path, public)
            _require(active is not None, 'filter_unselected')
            root = cache / f"v{active['version']}"

            def guard():
                _floor(path.parent, public, active, reading=True)
                _require(_locations(path.parent) == (cache, key, path) and _active(path, public) == active,
                         'filter_selection_changed')
                dist._safe(dist._local(root).lstat(), directory=True)

            guard()
            args = SimpleNamespace(command='verify', version=active['version'], public_key_file=key,
                                   confirm_sha256=active['catalog_sha256'], preview=False, data=None, db=None)
            verified = {}
            report = catalog._verify(root, public, args, guard=guard, verified_filter=verified)
            _require('filter' in verified, 'filter_unavailable')
            if confirm_sha256 is not None:
                _require(bundles._digest(confirm_sha256), 'invalid_digest')
                _require(confirm_sha256 == report['assets']['filter']['sha256'], 'preview_changed')
            return verified['filter']
    except VpnError as exc:
        raise domain_blocklist.BlocklistError(exc.code) from None
    except UnsupportedAlgorithm:
        raise domain_blocklist.BlocklistError('signature_check_unavailable') from None


class SetFilter:
    """Bind the additional selection to the same GeoIP reservation and writer locks."""

    def _installed(self, before):
        if before and before['active'] == self.candidate:
            return before
        return dict(format=bundles._FORMAT, publisher=_sha(self.public), highest=self.candidate['version'],
                    active=self.candidate, previous=before and before['active'])

    def __init__(self, args, public, doc, selection, folder):
        _require('filter' in doc['assets'], 'filter_unavailable')
        self.public = public
        self.folder = folder
        self.selection = selection
        self.path = selection.parent / 'signed-filter.json'
        self.identity = _stamp(selection.parent, folder=True)
        self.stamp = _stamp(self.path)
        self.selection_stamp = _stamp(selection)
        self.candidate = dict(version=args.version, catalog_sha256=args.confirm_sha256)
        self.original = country._filter_plan(folder)
        self.pending = bool(self.original and not _stamp(folder / 'set-applied'))
        self.rebuild = False
        recovery = args.recover_set
        if recovery:
            _require(self.pending, 'set_recovery_unavailable')
            _require(recovery.encode() == self.original, 'set_history_mismatch')
        if self.original:
            plan, saved = bundles._checkpoint(selection, public, folder / 'set-plan.json',
                                              self.original.decode(), args.confirm_sha256)
            _require(plan['action'] == 'update-set-v3', 'set_history_mismatch')
            prior = plan['filter_before']
        else:
            _require(not _stamp(folder, folder=True), 'version_not_newer')
            catalog._history(args.directory.parent, public, args.version, allow_current=True)

        def load(reader, path, invalid):
            try:
                return reader(path, public)
            except VpnError as exc:
                if not recovery or exc.code != invalid:
                    raise
                return None

        self.before = load(bundles._read, selection, bundles._BAD)
        self.current = load(_active, self.path, _BAD)
        self.change = self.current != self.candidate
        if self.original:
            installed = self._installed(saved)
            if self.pending:
                if recovery:
                    _require(self.before is None or self.current is None, 'set_recovery_unavailable')
                    self.rebuild = self.before is None and saved == installed
                    self.before = self.before or saved
                    self.current = self.current or prior
                _require(self.before == installed or self.before == saved, 'bundle_selection_changed')
                _require(self.current in (prior, self.candidate), 'filter_selection_changed')
            else:
                _require(self.before == installed and self.current == self.candidate, 'set_selection_changed')
        else:
            _floor(selection.parent, public, self.current)
        _require(self.current is None or self.current == self.candidate or args.version > self.current['version'],
                 'version_not_newer')
        if self.current and self.current != self.candidate:
            previous = dist._local(args.directory.parent / f"v{self.current['version']}")
            dist._safe(previous.lstat(), directory=True)
            prior_doc = catalog._catalog(previous, public, self.current['version'], current=False)
            catalog._confirm(prior_doc, self.current['catalog_sha256'])
            _require('filter' in prior_doc['assets'], 'filter_unavailable')
        self.report = dict(code='filter_selection_planned' if self.change else 'filter_current',
                           applied=False, current=self.current, sha256=doc['assets']['filter']['sha256'])
        self.installed = self._installed(self.before)
        self.fields = dict(filter_before=self.current, filter_stamp=self.stamp,
                           original=self.original.decode() if self.original else None)
        self.guard()

    def guard(self):
        _require(self.identity == _stamp(self.path.parent, folder=True) and self.stamp == _stamp(self.path),
                 'changed_file')

    def load(self, path, public):
        self.guard()
        _require(public == self.public and path == self.selection and self.selection_stamp == _stamp(path),
                 'changed_file')
        return self.before

    def finish(self, pin, writer, still_installed):
        expected = self.original or pin.encode()
        self.guard()

        def recheck():
            still_installed()
            state = bundles._read(self.selection, self.public)
            _require(state == self.installed and country._filter_plan(self.folder) == expected, 'changed_file')

        with files._directory(self.path.parent) as data_fd, files._directory(self.folder) as history_fd:
            if self.rebuild:
                _replace((data_fd, self.identity), self.selection, _json(self.installed), self.selection_stamp,
                         still_installed)
            if self.change:
                _replace((data_fd, self.identity), self.path, _state(self.public, self.candidate), self.stamp, recheck)
                self.stamp = _stamp(self.path)
                self.report.update(code='filter_selected', applied=True, current=self.candidate)
            if history_fd is not None:
                for fd in (writer[0], data_fd, history_fd):
                    os.fsync(fd)
            target, _ = country._paths(self.path.parent)
            state = bundles._read(self.selection, self.public)
            from .restore import _installed_digest
            digest = _installed_digest(target, self.folder, self.public, state)
            _require(country._snapshot(target)[0]['sha256'] == digest, 'geoip_changed')
            recheck()
            _require(_active(self.path, self.public) == self.candidate, 'filter_selection_changed')
            files.publish_private_file(self.folder / 'set-applied', expected)
            if history_fd is not None:
                os.fsync(history_fd)
