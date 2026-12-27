"""Review and authorise a three-entrance installation without putting transfers in job history."""
from __future__ import annotations

import hashlib
import secrets
import shutil
from types import SimpleNamespace

from ..diagnosis.choices import direct
from ..nodes.model import UnblockError
from ..service.jobs import action, blocking, job
from ..service.tools import agreed, local_path


def ready():
    if not shutil.which('go'):
        raise UnblockError('program_missing')
    from . import strong
    strong.sources()


@action('strong.status')
def status(service):
    ready()
    return dict(available=True)


@job('strong.preview', key='server', wait=True, host=str, user=str, ssh_port=(int, 22), identity=str,
     host_key=(str, ''), cover=(str, ''), agree=(bool, False))
async def preview(service, job, host, user, ssh_port, identity, host_key, cover, agree):
    agreed(agree)
    ready()
    from . import install, server
    service.confirm.discard('strong')
    if len(identity) > 1024 or len(host_key) > 2048 or len(user) > 64 or len(host) > 253 or len(cover) > 253:
        raise UnblockError('invalid_request')
    direct(service, job)
    place = service.place()
    if not host_key:
        host_key = (await install.scan_host_key(host, ssh_port))['host_key']
    access = install.Access(host, user, str(local_path(identity)), host_key, ssh_port)
    direct(service, job)
    if cover:
        checked = await server.check_cover(cover)
        if not checked.ok:
            raise UnblockError('cover_unsuitable')
        cover = checked.host
    else:
        cover = await server.suggest_cover()
    direct(service, job)
    if place != service.place():
        raise UnblockError('busy')
    # No login, even for inspection, until the person has verified the host fingerprint.
    args = SimpleNamespace(action='install', address=access.server, cover=cover, port=443, awg_port=51820)
    job.answer = dict(confirm=service.confirm.issue('strong', (access, args, place)))
    return dict(fingerprint=access.fingerprint, cover=cover, version=server.core_version(),
                port=args.port, awg_port=args.awg_port)


@job('strong.install', key='server', confirm=str, agree=(bool, False))
async def install_three(service, job, confirm, agree):
    agreed(agree)
    ready()
    from . import install, strong, strong_worker
    access, args, place = service.confirm.take('strong', confirm)

    def verify():
        direct(service, job)
        if place != service.place():
            raise UnblockError('settings_changed')

    job.progress(0, 4)
    program = strong_worker.program()
    verify()
    facts = await install._remote(access, dict(action='inspect'), program=program)
    request, item, _ = await blocking(strong.prepare, args, facts)
    verify()
    job.progress(1)
    blob = await strong.build_awg(request['target'])
    request.update(awg_sha256=hashlib.sha256(blob).hexdigest(), worker=program.decode('ascii'))
    verify()
    job.progress(2)
    output = service.folder / ('pwb-strong-' + secrets.token_hex(6))
    kits = await blocking(strong._save, item, output)
    verify()
    job.progress(3)
    done = await install._remote(access, request, program=program, blob=blob, timeout=900)
    if done.get('applied') is not True:
        raise UnblockError('invalid_answer')
    job.progress(4)
    job.answer = dict(kits=kits, folder=str(output))
