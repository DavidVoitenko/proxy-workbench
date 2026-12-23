"""One private, history-free Git bundle of explicitly approved live loopback ports."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time

from proxy_workbench.delivery import offline_kit
from proxy_workbench.vpn import distribution as vpn_distribution
from .events_archive import _commit_files, _digest, _git, _json
from .events_local import _plan, _prepare, _tree
from .events_repo import templates

_NAME = 'group-ports.bundle'
_BRANCH = 'refs/heads/main'
_DAY = 86400


def _build(parent, files, checked):
    """Create only generated objects, then unpack and verify in a second empty repository."""
    with tempfile.TemporaryDirectory(dir=parent) as scratch:
        root = Path(scratch)
        source, reader = root / 'source', root / 'reader'
        for repo in (source, reader):
            repo.mkdir(mode=0o700)
            _git(repo, 'init', '--bare', '--quiet', '--template=', '--initial-branch=main', '--object-format=sha1')
        tip = _commit_files(source, files, None, checked, 'Verify local group ports', bare=True)
        _git(source, 'update-ref', _BRANCH, tip, '0' * len(tip))
        expected = _git(source, 'rev-list', '--objects', '--no-object-names', tip, raw=b'').splitlines()
        # One root commit, one flat tree and one distinct blob per generated file.
        if len(expected) != len(files) + 2:
            raise ValueError
        _git(source, 'bundle', 'create', '--version=2', '../' + _NAME, _BRANCH)
        with vpn_distribution._read(root / _NAME, private=False) as (stream, info):
            if info.st_size > 256 * 1024:
                raise ValueError
            raw = stream.read()
        # Reject extra refs, prerequisites and headers. Verify the same bytes
        # that will be written, including the absence of unreachable objects.
        if not raw.startswith(f'# v2 git bundle\n{tip} {_BRANCH}\n\nPACK'.encode('ascii')):
            raise ValueError
        _git(reader, 'bundle', 'unbundle', '-', raw=raw)
        _git(reader, 'fsck', '--strict', '--no-reflogs', tip)
        actual = _git(reader, 'cat-file', '--batch-all-objects', '--batch-check=%(objectname)', raw=b'')
        if sorted(actual.splitlines()) != sorted(expected):
            raise ValueError
        return tip, raw


def bundle_ports(args):
    ports, entries, files, _ = _prepare(args.local_port)
    until = args.local_until
    start = time.time()
    if not 0 < until - start <= _DAY:
        raise ValueError
    deadline = time.monotonic() + (until - start)
    # The validation example caps its expiry at the approved deadline.
    files = templates(files, ports, _DAY, until)
    metadata = dict(json.loads(files['proxies.json']), expires_at=until)
    files['proxies.json'] = _json(metadata)
    hashes = {name: _digest(raw) for name, raw in files.items()}

    def plan():
        return _plan(args.data, args.archive, ports, hashes, schedule=dict(format='local-bundle/1', until=until))

    target, parent, token = plan()
    if args.confirm_local is None:
        return dict(result='local_bundle_preview', entries=entries, expires_at=until,
                    template_sha256=hashes, confirmation=token)
    if args.confirm_local != token:
        raise ValueError
    checked = int(start)
    files['proxies.json'] = _json(dict(metadata, checked_at=checked))
    tip, raw = _build(target.parent, files, checked)
    with offline_kit._staged_folder(target, parent, 'archive_exists') as (stage, transaction):
        offline_kit._write_new(stage / _NAME, raw, transaction)
        _tree(stage, {_NAME: raw})
        if plan()[2] != token or not start <= time.time() < until or time.monotonic() >= deadline:
            raise ValueError
    return dict(result='local_bundled', commit=tip, checked_at=checked, expires_at=until,
                bundle_sha256=_digest(raw), sha256={name: _digest(content) for name, content in files.items()})
