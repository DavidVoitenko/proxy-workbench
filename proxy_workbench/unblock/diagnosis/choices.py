"""One explicit check, and one optional connection through its winner."""
from __future__ import annotations

from proxy_workbench.network.dns import guard
from ..nodes.model import UnblockError
from ..service.jobs import action, job
from ..service.tools import agreed


def direct(service, work):
    """Do not start a direct operation while a protected route is wanted or changing."""
    if work.stopped():
        raise UnblockError('cancelled')
    options = service.options()
    if (service.promise.closed_wish() or service.guard.holds or service.game.holds or options['chain']
            or options['shield'] != 'one' or options['kill_switch'] or options['hide_address']):
        raise UnblockError('address_visible')
    if (not service.promise.disconnected or service.connection.view()['phase'] != 'stopped'
            or service.auto.running or service.restoring or service.coming or service.returning
            or service.dns_recovery or service.marks.get('system_proxy')):
        raise UnblockError('busy')
    return options


@action('dnsguard.status')
def dns_status(service):
    selected = guard.read(service.data)
    return dict(provider=selected[0] if selected else 'off')


@job('dnsguard.set', wait=True, key='dns', provider=str, agree=(bool, False))
async def dns_choice(service, job, provider, agree):
    """Only save a new choice after a bounded check of that provider. Off never needs a probe."""
    from proxy_workbench.network.dns import system
    if provider == 'off':
        guard.save(service.data)
        return dict(provider='off', checked=False)
    agreed(agree)
    if provider not in guard.SERVICES:
        raise UnblockError('invalid_dns_options')
    direct(service, job)
    place = service.place()
    catalog = system.load()
    entry = catalog.resolvers[provider]
    guard.addresses(provider, 'doh')
    for address in [ip for ip in entry.addresses if ':' not in ip][:2]:
        direct(service, job)
        if service.place() != place:
            raise UnblockError('busy')
        result = await system.check(system.Endpoint(entry, 'doh', address), catalog.questions(),
                                    system.Prober(service.data), 5)
        if result.ok:
            direct(service, job)
            if service.place() != place:
                raise UnblockError('busy')
            guard.save(service.data, provider, 'doh')
            return dict(provider=provider, checked=True, ms=result.latency_ms)
    raise UnblockError('no_working_resolver')


@job('stealth.use', wait=True, key='check', confirm=str, agree=(bool, False))
async def use(service, job, confirm, agree):
    """Run the usual connection once with the approved candidate. Nothing is added to the store."""
    agreed(agree)
    place, options, choice = service.confirm.take('stealth', confirm)
    if direct(service, job) != options or service.place() != place:
        raise UnblockError('settings_changed')
    if service.private.get('selected') not in (None, choice[0]):
        raise UnblockError('invalid_selection')
    if choice[1] == 'records' and options['mode'] == 'blocked':
        # A desync port in blocked mode would also send unlisted sites to the helper.
        raise UnblockError('invalid_mode')
    settings = dict(options, once=True, stealth=choice, use_desync=choice[1] == 'records')
    await service.auto.leave()
    if direct(service, job) != options or service.place() != place:
        raise UnblockError('settings_changed')
    service.connection.start(settings)
    return dict(applied=True)
