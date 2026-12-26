"""Actions about the network around: another address, encrypted DNS, the entry wizard and reports."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from functools import partial
import threading
import time

from ..nodes.model import UnblockError
from .jobs import action, blocking, code_of, job
from .tools import Tool, local_path, through


EXTERNAL_IP = 'https://api64.ipify.org'


# Another external address -----------------------------------------------------

async def _external_ip(service, direct=False):
    """The address sites see now: through the connection, or past it for a modem that lies below it."""
    import httpx
    from proxy_workbench.base import tls
    proxy = None if direct else through(service)
    async with httpx.AsyncClient(proxy=proxy, verify=tls.default_context(), trust_env=False, timeout=15) as client:
        return (await client.get(EXTERNAL_IP)).text.strip()


@action('address.save_link', url=str, method=(str, 'GET'), interval=(int, 60), allow_http=(bool, False))
def address_save_link(service, url, method, interval, allow_http):
    """Keep the provider's link that changes the address of a mobile proxy. The link is a password."""
    saved = dict(url=url, method=method, min_interval=interval, allow_http=allow_http)
    _rotator(service, saved)
    service.private.set(mobile=saved)


@action('address.forget_link')
def address_forget_link(service):
    service.private.set(mobile=None)
    service.rotator = None


def _rotator(service, saved):
    from proxy_workbench.gateway.rotation import mobile as rotation_mobile
    options = {name: value for name, value in saved.items() if name != 'url'}
    service.rotator = rotation_mobile.MobileRotator(saved['url'], check=partial(_external_ip, service), **options)
    return service.rotator


@job('address.change', key='address')
async def address_change(service, job):
    saved = service.private.get('mobile')
    if not saved:
        raise UnblockError('rotation_link')
    # The same object keeps the pause that the provider requires.
    return (await (service.rotator or _rotator(service, saved)).rotate()).as_dict()


_MODEM_OPTIONS = frozenset(
    ('modem', 'serial', 'url', 'username', 'password', 'interface', 'method', 'min_interval', 'hold'))


@job('modem.preview', wait=True, key='address', kind=str, options=(dict, {}), allow_main=(bool, False))
async def modem_preview(service, job, kind, options, allow_main):
    """What will be interrupted while an own modem or router reconnects."""
    from proxy_workbench.gateway.rotation import modem as rotation_modem
    if options.keys() - _MODEM_OPTIONS:
        raise UnblockError('invalid_request')       # Programs, hooks and pauses are not for a request.
    # The address of the connection would stay the same whatever the modem does.
    probe = partial(_external_ip, service, direct=True)
    try:
        modem = rotation_modem.modem(kind, probe=probe, allow_main=allow_main, **options)
    except TypeError:
        raise UnblockError('modem_options') from None
    shown = await modem.preview()
    job.answer = dict(confirm=service.confirm.issue('modem', modem))
    return dict(shown)


@job('modem.change', key='address', confirm=(str, None))
async def modem_change(service, job, confirm):
    """Reconnect it. Whatever happens, the connection is brought back, and the application waits for that."""
    modem = service.confirm.take('modem', confirm)
    task = asyncio.current_task()
    service.essential.add(task)
    try:
        return (await modem.rotate()).as_dict()
    finally:
        service.essential.discard(task)
        if modem.public()['error'] == 'modem_left_offline':
            service.event('modem_left_offline')     # A cancelled job cannot tell it.


# Encrypted DNS of the computer ------------------------------------------------

def _dns_switch(service):
    from proxy_workbench.network.dns.system_apply import Switch
    return (service.dns_switch or Switch)()


def dns_left(service):
    """Whether an interrupted change of the computer's DNS waits for `dns.restore`. Blocks for a moment."""
    from proxy_workbench.network.dns import system_apply as system_dns_apply
    record = system_dns_apply.default_dir() / 'system-dns-recovery.json'
    if service.dns_switch is None and not record.exists():
        return False
    return _dns_switch(service).status()['state'] == 'recovery'


@job('dns.check', key='dns', region=(str, 'default'))
async def dns_check(service, job, region):
    """Which public resolvers of a country's list work here and tell the truth."""
    from proxy_workbench.network.dns import system as system_dns
    service.picked = await system_dns.pick(region, system_dns.Prober(service.data))
    return service.picked.public()


@job('dns.preview', wait=True, key='dns', method=(str, None), resolver=(str, None), region=(str, 'default'))
async def dns_preview(service, job, method, resolver, region):
    from proxy_workbench.network.dns import system as system_dns, system_apply as system_dns_apply
    if service.picked is None or service.picked.region != region:
        service.picked = await system_dns.pick(region, system_dns.Prober(service.data))
    switch = await blocking(_dns_switch, service)
    methods = {name: item for name, item in switch.backends.items() if method in (None, name)}
    if resolver is None:
        name, choice = system_dns_apply.suggest(service.picked, methods)
    else:
        found = ((name, choice) for name, item in methods.items() for choice in service.picked.choices(*item.protocols)
                 if choice.resolver.id == resolver and item.problem() is None)
        name, choice = next(found, (None, None))
        if name is None:
            raise UnblockError('no_working_resolver')
    plan = await blocking(switch.preview, choice, name)
    job.answer = dict(confirm=service.confirm.issue('dns', (switch, plan)))
    return plan.public()


@job('dns.apply', key='dns', confirm=(str, None))
async def dns_apply(service, job, confirm):
    """Change the DNS settings that were shown. A `local` method lasts while the application runs."""
    switch, plan = service.confirm.take('dns', confirm)
    if plan.method != 'local':
        return dict(state=await blocking(switch.apply, plan, confirmed=True))
    stop, ready = threading.Event(), asyncio.Event()
    loop = asyncio.get_running_loop()
    work = asyncio.ensure_future(blocking(
        switch.run, plan, service.data, stop, confirmed=True, on_active=lambda: loop.call_soon_threadsafe(ready.set)))

    async def close():
        stop.set()
        await work

    opened = asyncio.ensure_future(ready.wait())
    try:
        await asyncio.wait({work, opened}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        stop.set()                          # The thread puts the previous settings back by itself.
        raise
    finally:
        opened.cancel()
    if work.done():
        work.result()
        raise UnblockError('not_applied')
    await service.hold('dns', Tool(lambda: dict(running=not work.done(), method=plan.method, port=plan.port,
                                                 resolver=plan.choice.resolver.id), close))
    return dict(state='on')


@job('dns.restore', key='dns')
async def dns_restore(service, job):
    if await service.drop('dns'):
        return dict(state='off')
    result = await blocking((await blocking(_dns_switch, service)).restore, confirmed=True)
    service.dns_recovery = False
    return dict(state=result['state'], kept=result['kept'])


@job('dns.status', wait=True)
async def dns_status(service, job):
    return await blocking(lambda: _dns_switch(service).status())


# Lists for antidetect browsers ------------------------------------------------

@action('antidetect.formats')
def antidetect_formats(service):
    from proxy_workbench.proxies.export import antidetect
    return dict(formats=[item.public() for item in antidetect.FORMATS.values()])


@action('antidetect.export', format=str, ids=(list, None), include_credentials=(bool, False), scheme=(str, None))
def antidetect_export(service, format, ids, include_credentials, scheme):
    """HTTP and SOCKS5 nodes for the import dialog of a browser. Without ids: the local port of the connection."""
    from proxy_workbench.proxies.export import antidetect
    if ids is None:
        view = service.connection.view()
        if view['phase'] != 'connected':
            raise UnblockError('not_running')
        rows, names = [antidetect.local_row(view['port'], scheme=scheme or 'socks5', label='Workbench')], ['']
    else:
        nodes = [node for node in map(service.find, dict.fromkeys(ids)) if node.kind in ('http', 'socks5')]
        if not nodes:
            raise UnblockError('unsupported_node')
        names = [node.key[:16] for node in nodes]
        rows = [antidetect.Row.of(dict(
            scheme='https' if node.kind == 'http' and node.security == 'tls' else node.kind, host=node.server,
            port=node.port, username=node.options.get('username', ''), password=node.options.get('password', ''),
            label=node.name)) for node in nodes]
    found = antidetect.export(rows, format, include_credentials=include_credentials, scheme=scheme)
    skipped = [dict(id=names[row['index']], code=row['reason']) for row in found.skipped]
    return dict(found.public(), skipped=skipped, file=dict(name=found.filename, content=found.content.decode()))


# An entry inside a country with an approved list ------------------------------

def _wizard(service):
    from ..ways import whitelist, whitelist_relay    # noqa: F401  (the wizard loads them by name, see `add`)
    from ..servers.entry_wizard import Wizard
    if service.wizard is None:
        service.wizard = Wizard(service.data)
    return service.wizard


@action('entry.state')
def entry_state(service):
    return dict(entry=_wizard(service).public())


@job('entry.act', key='entry', step=str, values=(dict, {}))
async def entry_act(service, job, step, values):
    """Press one button of the wizard. The result is the next screen; a refusal is in its `problem`."""
    wizard, values = _wizard(service), dict(values)
    if step == 'set_exit' and 'id' in values:
        values['link'] = service.find(values.pop('id'))
    if step == 'install':
        if values.get('archive') is not None:
            values['archive'] = local_path(str(values['archive']))
        values['on_progress'] = lambda name, done, total: job.progress(done or 0, total)
    elif 'on_progress' in values:
        raise UnblockError('invalid_request')
    screen = await wizard.act(step, **values)
    if screen['problem']:
        problem, reason = code_of(UnblockError(screen['problem']), 'entry.act')
        screen = dict(screen, problem=problem, reason=reason)
    return screen


@action('entry.task', task=str)
def entry_task(service, task):
    """What a task from somebody else would contact. Show `target` before `entry.answer_task`."""
    from ..servers import entry_wizard
    found = entry_wizard.read_task(task)
    return dict(target=found['target'], sites=found['sites'], control=[name for _, name in found['control']])


@job('entry.answer_task', key='entry-task', task=str)
async def entry_answer_task(service, job, task):
    """Help somebody else: measure from this network and return the answer as a link."""
    from ..servers import entry_wizard
    # With our own connection on, the answer would tell about that connection and not about the network.
    return dict(answer=await entry_wizard.run_task(task, vpn=True if through(service) else None))


async def entry_follow(service):
    """While the traffic goes through the entry, look whether the network still lets it through.

    Not with a TUN: every look would go through the connection itself and find it healthy.
    """
    chain = service.connection.settings['chain']
    if not chain:                           # Back on one server: what the entry does says nothing about it.
        await service.drop('entry')
    if ('entry' in service.tools or not chain or service.extra.get('tun')
            or not (service.folder / 'entry.json').exists()):
        return
    try:
        wizard = await blocking(_wizard, service)
        if not {node.key[:16] for node in wizard.connection()[0]} & set(chain):
            return
    except UnblockError:                    # Not installed yet, or the file is damaged: its own screen tells.
        return
    from ..servers.entry_wizard import FAILURES
    seen = dict(code=None, at=None)

    async def look():
        async for screen in wizard.watch():
            code, before = screen['found'], seen['code']
            seen.update(code=code, at=int(time.time()))
            if code in FAILURES or code == 'whitelist_off' or code == 'ready' and before is not None:
                service.event(code)

    async def close():
        task.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await task

    task = asyncio.ensure_future(look())
    await service.hold('entry', Tool(lambda: dict(seen, running=not task.done()), close))


@action('entry.use')
def entry_use(service):
    """Put both servers into the list and choose the settings that lead through them."""
    nodes, options = _wizard(service).connection()
    ids = service.save_nodes(nodes)
    service.save_options(dict(mode=options.mode, chain=list(options.chain),
                              direct_domains=list(options.direct_domains)))
    return dict(ids=ids)


# A voluntary report -----------------------------------------------------------

@action('report.choices')
def report_choices(service):
    from ..diagnosis import field_report
    return field_report.choices()


def _report(service, operator, region, network):
    """Only what was measured in this very network this week, and nothing after a look that says too little."""
    from ..diagnosis import field_report
    found = service.recent()
    if getattr(found, 'code', None) == 'offline':
        raise UnblockError('offline')
    if getattr(found, 'via_tunnel', False):
        raise UnblockError('vpn_is_on')     # The finding describes the VPN, not the operator.
    collected = field_report.collect([entry for entry, _ in service.entries()])
    report = field_report.build([*collected.attempts, *service.tries()], operator=operator, region=region,
                                network=network, whitelist=service.limits())
    return report, collected.skipped


@action('report.preview', operator=str, region=(str, None), network=str)
def report_preview(service, operator, region, network):
    """The exact text that may leave the computer. Nothing is sent: the person chooses the way."""
    from ..diagnosis import field_report
    report, skipped = _report(service, operator, region, network)
    return dict(field_report.preview(report), skipped=skipped)


@action('report.save', operator=str, region=(str, None), network=str)
def report_save(service, operator, region, network):
    from ..diagnosis import field_report
    folder = service.folder / 'reports'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return dict(path=str(field_report.save(_report(service, operator, region, network)[0], folder)))


@job('report.refresh')
async def report_refresh(service, job):
    """Download the published summary. It is the same for everybody, so the request tells nothing."""
    from ..diagnosis import field_data
    return (await field_data.refresh(service.fetch(), service.folder)).public()


@action('report.suggest', operator=str, region=(str, None), network=(str, 'mobile'))
def report_suggest(service, operator, region, network):
    """The order in which to try the ways, from published reports. An empty list means that nobody knows yet."""
    from ..diagnosis import field_data
    return field_data.suggest(operator, region, network, whitelist=service.limits(),
                              summary=field_data.read(service.folder)).public()


@action('network.suggest')
def suggest(service):
    """Claim a suggestion once. No network request, and only the person changes a setting."""
    from ..connection.runtime import Timing
    from ..diagnosis.diagnose_net import SAMPLE
    from .sites import PERIOD, WEAK_PERIOD

    def hourly(weak):
        checks = int(3600 / (WEAK_PERIOD if weak else PERIOD))
        return {'probes': int(3600 / Timing().for_link(weak).probe), 'site_checks': checks, 'sample_bytes': checks * SAMPLE}

    connection, auto = service.connection, service.auto
    suggestion = None
    with service._life:
        saved = service.private.get('options', {})
        session = connection.session
        if session is not None and connection.steady():
            if ('weak_link' not in saved and not connection.settings.get('weak_link')
                    and not service.private.get('weak_offered', False) and session.weak_line()):
                service.private.set(weak_offered=True)
                suggestion = 'weak_link'
        elif not (auto.running or connection.starting or connection.stopping):
            silent = connection.code in ('no_working_node', 'node_unavailable', 'own_silent') or (
                auto.code in ('nothing_worked', 'entry_needed', 'own_silent') and auto.network != 'offline'
                and any(row['way'] in ('own', 'public', 'reserve') and row['state'] == 'failed' and
                        row['code'] in ('timeout', 'no_working_node', 'sites_not_open') for row in auto.steps))
            if (silent and connection.reason in (None, 'timeout', 'refused', 'tls', 'unknown')
                    and not connection.settings.get('strict_network') and 'strict_network' not in saved
                    and not service.private.get('strict_offered', False) and service.options()['shield'] == 'one'):
                service.private.set(strict_offered=True)
                suggestion = 'strict_network'
    return {'suggestion': suggestion, 'hourly': {'normal': hourly(False), 'weak_link': hourly(True)}}
