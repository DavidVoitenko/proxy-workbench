"""A file that brings the program and fresh servers without internet: look at it, then take what is wanted."""
from __future__ import annotations

import os

from ...nodes.model import UnblockError
from ..files import _folder, _receive
from ..jobs import blocking, job
from ..tools import local_path


def _source(service, path, upload):
    if (path is None) == (upload is None):
        raise UnblockError('invalid_request')
    return service.uploads.path(upload) if upload else local_path(path)


def _telling(job, source):
    """The position in the file. It is half a gigabyte, and a slow disk reads that for a while."""
    size = os.path.getsize(source) if os.path.isfile(source) else 0

    def tell(position):
        if job.stopped():
            raise UnblockError('cancelled')
        job.progress(position, size)
    return tell


@job('kit.look', wait=True, key='handoff', path=(str, None), upload=(str, None), password=(str, None))
async def kit_look(service, job, path, upload, password):
    """Whether the file is real, how old it is and for which systems. Nothing is kept."""
    from ...sharing import open_kit
    source = _source(service, path, upload)
    return await blocking(open_kit.look, source, service.data, password=password, tell=_telling(job, source))


@job('kit.take', wait=True, key='handoff', path=(str, None), upload=(str, None), password=(str, None), files=(list, []),
     servers=(bool, False), allow_unverified=(bool, False))
async def kit_take(service, job, path, upload, password, files, servers, allow_unverified):
    """Save the chosen installers and add the servers. The same upload serves every look, and no installer is started."""
    from ...sharing import open_kit
    if not all(type(name) is str for name in files):
        raise UnblockError('invalid_request')
    source = _source(service, path, upload)
    report, saved, nodes = await blocking(
        open_kit.take, source, service.data, _folder(service, 'received'), names=files, servers=servers, password=password,
        allow_unverified=allow_unverified, tell=_telling(job, source))
    kept = await _receive(service, nodes, made=report['made']) if nodes else dict(added=0, duplicates=0, reserve=0)
    return dict(kept, version=report['version'], saved=saved)
