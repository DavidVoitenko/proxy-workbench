"""What this network blocks, and reports about it."""

from ..nodes.model import UnblockError
from ..service.jobs import job
from . import choices  # noqa: F401


@job('stealth.find', key='check', wait=True, agree=(bool, False), id=(str, None), offer=(bool, False))
async def find_stealth(service, job, agree, id, offer):
    """One explicit comparison. Does not connect the computer or edit any saved key."""
    from .stealth import check
    return await check(service, job, agree, id, offer=offer)


@job('stealth.forget', key='check', wait=True)
async def forget_stealth(service, job):
    """Drop this network's hint, keeping ordinary check results."""
    service.confirm.discard('stealth')
    if service.passing.known('stealth') is not None:
        service.passing.note(stealth=None)
        if service.passing.known('stealth') is not None:
            raise UnblockError('storage_failed')


@job('check.vpn', key='check', wait=True, agree=(bool, False), before=(dict, None), show=(bool, False))
async def check_vpn(service, job, agree, before, show):
    """Keep even the optional addresses out of the job history."""
    from ..service.tools import through
    from .vpn_check import check

    connection = service.connection
    proxy, generation = through(service), connection.generation
    current = (connection.view().get('current') or {}).get('id')

    def guard():
        if job.stopped():
            raise UnblockError('cancelled')
        if service.promise.closed_wish() or service.guard.holds:
            raise UnblockError('address_visible')
        view = connection.view()
        if (view['phase'] != ('connected' if proxy else 'stopped') or through(service) != proxy
                or connection.generation != generation or (view.get('current') or {}).get('id') != current
                or connection.starting or connection.stopping
                or service.restoring or service.coming or service.returning or service.dns_recovery
                or not proxy and (not service.promise.disconnected or service.marks.get('system_proxy'))):
            raise UnblockError('busy')

    if proxy and before is None and agree and (own := service.auto.known_address()):
        before = {'ipv6' if ':' in own else 'ipv4': [str(own)]}
    job.answer = await check(agree=agree, before=before, show=show, proxy=proxy, guard=guard)
