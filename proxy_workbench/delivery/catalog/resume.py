"""Private, untrusted byte checkpoints for individual objects of a signed release."""
from __future__ import annotations

from http.client import HTTPException
import io
import json
import os

from . import mirrors as asset_catalog_mirrors
from proxy_workbench.base import local_files as files
from proxy_workbench.vpn import distribution as dist
from ..pipx_update import _json, _require, _sha
from proxy_workbench.vpn.exits import VpnError


_HEADER_LIMIT = 2048


def part_name(kind):
    return f'.pwb-{kind}.part'


def _restore(path, identity, size, prefix, output):
    """Treat stale or truncated checkpoints as misses. Never forgive a path change."""
    from .bundles import _digest
    from .core import _strong

    with dist._read(path) as (stream, info):
        header = stream.readline(_HEADER_LIMIT + 1)
        offset = info.st_size - len(header)
        if not (header.endswith(b'\n') and len(header) <= _HEADER_LIMIT and 0 < offset < size):
            return
        try:
            record = json.loads(header.decode('ascii'), object_pairs_hook=dist._unique)
        except (ValueError, RecursionError):
            return
        if not (type(record) is dict and record.keys() == {'asset', 'source', 'tag', 'size', 'sha256'}
                and record['asset'] == identity and _digest(record['source'])
                and (record['tag'] is None or _strong(record['tag']))
                and type(record['size']) is int and record['size'] == offset):
            return
        raw = stream.read(offset + 1)
        if len(raw) == offset and _sha(raw) == record['sha256']:
            output.write(raw)
            prefix.source, prefix.tag = record['source'], record['tag']


def _request(source, path, until, size, prefix, output, retry):
    from .. import update_preflight_mirrors as transfer

    origin = _sha(_json([source, path]))
    # Switching mirrors starts the object from zero. Do not send a validator
    # or partial length to another origin, even for the same signed file.
    offset = output.tell() if origin == prefix.source else 0
    for full_retry in (False, True):
        if full_retry:
            retry()
        validator = prefix.tag if offset else None
        try:
            with asset_catalog_mirrors.response(source, path, until, offset=offset, if_range=validator) as response:
                if response.status == 416:
                    _require(offset and response.getheader('Content-Range') in (None, f'bytes */{size}'),
                             'asset_mismatch')
                    transfer._reset(output)
                    prefix.source = prefix.tag = None
                    offset = 0
                    continue  # One guarded full GET in the original time budget.
                _require(response.getheader('Transfer-Encoding') != '', 'asset_mismatch')
                prefix.transfer(response, output, size, until, offset, origin, validator)
                return
        except VpnError:
            raise
        except transfer.check.Refusal as exc:
            code = str(exc)
            raise VpnError(code if code in ('download_refused', 'storage_error') else 'asset_mismatch') from None
        except (OSError, HTTPException, ValueError):
            raise VpnError('download_failed') from None


def discard(part, original, stamp):
    """Remove only the inspected private checkpoint in the same unfinished release."""
    with files._directory(part.parent) as fd:
        folder = os.fstat(fd) if fd is not None else dist._local(part.parent).lstat()
        _require(os.path.samestat(original, folder) and dist._destination(part) == stamp, 'changed_file')
        os.unlink(part if fd is None else part.name, dir_fd=fd)


def download(mirrors, part, original, stamp, name, pin, release, guard):
    """Only the in-memory result can enter the normal full-object verification path."""
    from ..update_preflight_mirrors import _InstallerPrefix

    size = pin['size']
    path = f'/proxy-workbench/assets/v{mirrors.version}/{name}'
    identity = _sha(_json([release, path, pin]))
    prefix = _InstallerPrefix()
    output = io.BytesIO()
    if stamp:
        guard()
        _restore(part, identity, size, prefix, output)
        discard(part, original, stamp)

    def retry():
        guard()
        if mirrors.before_request:
            mirrors.before_request()

    def request(source, until):
        guard()
        _request(source, path, until, size, prefix, output, retry)

    try:
        mirrors.request(request)
    except (VpnError, KeyboardInterrupt) as exc:
        interrupted = isinstance(exc, KeyboardInterrupt) or exc.code in (
            'download_failed', 'download_timeout', 'download_cancelled')
        if interrupted and prefix.source and 0 < output.tell() < size:
            guard()
            raw = output.getvalue()
            header = _json(dict(asset=identity, source=prefix.source, tag=prefix.tag, size=len(raw), sha256=_sha(raw)))
            # One exclusive private file, never a release object. A killed
            # writer leaves a truncated record which fails the checks above.
            with files._directory(part.parent) as fd:
                folder = os.fstat(fd) if fd is not None else dist._local(part.parent).lstat()
                _require(os.path.samestat(original, folder), 'changed_file')
                files._write(fd, part if fd is None else part.name, header + b'\n' + raw, {})
        raise
    return output.getvalue()
