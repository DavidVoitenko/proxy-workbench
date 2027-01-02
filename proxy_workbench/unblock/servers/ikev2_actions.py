"""Service actions and jobs for a personal Linux strongSwan IKEv2 VPN server.

Keeps its own state in `ikev2.json` and `private['ikev2']`, separate from Mihomo `server.json`.
"""
from __future__ import annotations

from contextlib import suppress

from proxy_workbench.base.i18n import tr
from ..nodes.model import UnblockError
from ..service.jobs import action, blocking, job
from ..service.tools import local_path


PLAN_FILE = 'ikev2.json'
NEXT_PLAN_FILE = 'ikev2-next.json'


def _access(saved):
    from .install import Access
    return Access(saved['host'], saved['user'], saved['identity'], saved['host_key'], saved['port'])


def _saved(service):
    from . import ikev2
    saved = service.private.get('ikev2')
    if not saved:
        raise UnblockError('plan_not_found')
    return _access(saved), ikev2.load_plan(service.folder / PLAN_FILE)


def _change(row):
    texts = dict(
        install_packages=tr('установить пакеты системы', 'install system packages'),
        issue_certificate=tr('выпустить сертификат Let\'s Encrypt', 'issue a Let\'s Encrypt certificate'),
        backup=tr('сохранить прежние файлы', 'keep the previous files'),
        replace=tr('заменить файл', 'replace the file'),
        create=tr('создать файл', 'create the file'),
        enable_forwarding=tr('включить пересылку пакетов', 'enable packet forwarding'),
        enable_service=tr('включить службу', 'enable the service'),
        start_service=tr('запустить службу', 'start the service'),
        restart_service=tr('перезапустить службу', 'restart the service'),
        firewall=tr('изменить правила файрвола', 'change the firewall'),
    )
    if row['action'] == 'install_packages':
        detail = ', '.join(row.get('packages') or ())
    else:
        detail = row.get('command') or row.get('path') or row.get('domain') or row.get('setting') or row.get('name') or ''
    ports = ', '.join(row.get('ports') or ())
    return ' '.join(filter(None, (texts.get(row['action'], row['action']), detail, ports)))


def _detail(row):
    return dict(
        code=row['action'],
        params={key: value for key, value in row.items() if key != 'action'},
        text=_change(row),
    )


def _load_or_create_plan(service, host, domain, cert_mode, device, platform):
    from . import ikev2

    clean_domain = (domain or '').lower().strip() or None
    for name in (NEXT_PLAN_FILE, PLAN_FILE):
        with suppress(UnblockError):
            known = ikev2.load_plan(service.folder / name)
            if (known.address, known.domain, known.cert_mode) == (host, clean_domain, cert_mode):
                days = ikev2.days_left(known)
                return known if days is None or days > ikev2.RENEW_DAYS else ikev2.renew_certificate(known)
    return ikev2.create_plan(
        host,
        domain=clean_domain,
        cert_mode=cert_mode,
        devices=((device, platform),),
    )


@job('ikev2.preview', wait=True, key='ikev2', host=str, user=(str, 'root'), ssh_port=(int, 22),
     identity=str, host_key=str, domain=(str, None), cert_mode=(str, 'ca'),
     device=(str, 'iPhone'), platform=(str, 'iphone'))
async def ikev2_preview(service, job, host, user, ssh_port, identity, host_key,
                        domain, cert_mode, device, platform):
    from . import ikev2_install

    saved = dict(
        host=host, user=user, port=ssh_port,
        identity=str(local_path(identity)), host_key=host_key,
    )
    access = _access(saved)
    plan = await blocking(_load_or_create_plan, service, access.server, domain, cert_mode, device, platform)
    review = await ikev2_install.preview(access, plan)
    token = service.confirm.issue('ikev2', (saved, access, plan, review.confirm))
    job.answer = dict(confirm=token)
    return dict(
        changes=[_change(row) for row in review.changes],
        details=[_detail(row) for row in review.changes],
        warnings=list(review.warnings),
        packages=list(review.packages),
        fingerprint=review.host_fingerprint,
        plan=plan.public(),
    )


@job('ikev2.install', key='ikev2', confirm=(str, None))
async def ikev2_install_job(service, job, confirm):
    from . import ikev2, ikev2_install

    saved, access, plan, digest = service.confirm.take('ikev2', confirm)
    waiting = service.folder / NEXT_PLAN_FILE
    await blocking(ikev2.save_plan, waiting, plan)

    def progress(step, done, total):
        job.progress(done or 0, total)

    result = await ikev2_install.install(access, plan, confirm=digest, on_progress=progress)
    await blocking(waiting.replace, service.folder / PLAN_FILE)
    service.private.set(ikev2=saved)
    return dict(
        state=result['state'],
        changes=result['changes'],
        warnings=result['warnings'],
        plan=plan.public(),
    )


@job('ikev2.status', key='ikev2')
async def ikev2_status(service, job):
    from . import ikev2, ikev2_install

    access, plan = await blocking(_saved, service)
    result = await ikev2_install.status(access, plan)
    return dict(result, plan=plan.public(), certificate_days=ikev2.days_left(plan))


@action('ikev2.devices')
def ikev2_devices(service):
    from . import ikev2

    plan = ikev2.load_plan(service.folder / PLAN_FILE)
    return dict(plan=plan.public(), devices=[item.public() for item in plan.devices])


@job('ikev2.add_device', key='ikev2', name=str, platform=(str, 'iphone'))
async def ikev2_add_device(service, job, name, platform):
    from . import ikev2, ikev2_install

    access, plan = await blocking(_saved, service)
    updated = ikev2.add_device(plan, name, platform=platform)
    waiting = service.folder / NEXT_PLAN_FILE
    await blocking(ikev2.save_plan, waiting, updated)
    result = await ikev2_install.sync(access, updated)
    await blocking(waiting.replace, service.folder / PLAN_FILE)
    return dict(
        state=result['state'],
        device=updated.device(name).public(),
        plan=updated.public(),
    )


@job('ikev2.revoke', key='ikev2', name=str)
async def ikev2_revoke(service, job, name):
    from . import ikev2, ikev2_install

    access, plan = await blocking(_saved, service)
    updated, removed = ikev2.revoke_device(plan, name)
    waiting = service.folder / NEXT_PLAN_FILE
    await blocking(ikev2.save_plan, waiting, updated)
    result = await ikev2_install.sync(access, updated, terminate=(removed.username,))
    await blocking(waiting.replace, service.folder / PLAN_FILE)
    return dict(
        state=result['state'],
        revoked=removed.name,
        terminated=result.get('terminated') or [],
        plan=updated.public(),
    )


@action('ikev2.profile', device=(str, None), always=(bool, True), all_traffic=(bool, True),
        except_wifi=(list, []), title=(str, None))
def ikev2_profile_action(service, device, always, all_traffic, except_wifi, title):
    from . import ikev2
    from ..sharing import ikev2_profile

    plan = ikev2.load_plan(service.folder / PLAN_FILE)
    if device is None:
        if not plan.devices:
            raise UnblockError('device_not_found')
        dev = plan.devices[0]
    else:
        dev = plan.device(device)
    body = ikev2_profile.build_profile(
        plan, dev, always=always, all_traffic=all_traffic, except_wifi=except_wifi, title=title,
    )
    info = ikev2_profile.validate_profile(body)
    file = ikev2_profile.profile_file(
        plan, dev, always=always, all_traffic=all_traffic, except_wifi=except_wifi, title=title,
    )
    return dict(
        file=dict(name=file.name, content=body.decode('utf-8')),
        device=dev.public(),
        summary=info,
        steps=ikev2_profile.install_steps(dev.platform, has_ca=plan.cert_mode == 'ca'),
    )


@action('ikev2.page', device=(str, None), minutes=(int, 10), always=(bool, True),
        all_traffic=(bool, True), except_wifi=(list, []))
def ikev2_page(service, device, minutes, always, all_traffic, except_wifi):
    from . import ikev2
    from ..sharing import ikev2_profile
    from ..service.files import _show

    plan = ikev2.load_plan(service.folder / PLAN_FILE)
    if device is None:
        if not plan.devices:
            raise UnblockError('device_not_found')
        dev = plan.devices[0]
    else:
        dev = plan.device(device)
    page = ikev2_profile.share_page(
        plan, dev, minutes=minutes, always=always, all_traffic=all_traffic, except_wifi=except_wifi,
    )
    return dict(
        service.loop.run(_show(service, page), 20),
        device=dev.public(),
        steps=ikev2_profile.install_steps(dev.platform, has_ca=plan.cert_mode == 'ca'),
    )


@job('ikev2.remove', key='ikev2')
async def ikev2_remove(service, job):
    from . import ikev2_install

    access, _ = await blocking(_saved, service)
    result = await ikev2_install.uninstall(access)
    service.private.set(ikev2=None)
    for name in (PLAN_FILE, NEXT_PLAN_FILE):
        with suppress(OSError):
            (service.folder / name).unlink()
    return result
